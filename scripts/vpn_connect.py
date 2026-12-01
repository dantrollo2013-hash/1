"""
Принятие ToS и включение 1clickVPN с проверкой смены IP.

Порядок: найти живой id расширения → открыть index.html → принять
условия → найти Connect → клик → опрос IP.

id берётся из Target.getTargets и пробой, т.к. у unpacked-сборки он
зависит от пути и не совпадает с официальным. Найденный id пишется
в logs\\last_ext.txt.

Запуск: .venv\\Scripts\\python.exe scripts\\vpn_connect.py [--buttons]
        .venv\\Scripts\\python.exe scripts\\vpn_connect.py --accept-only

Код выхода: 0 — IP сменился (или ToS приняты при --accept-only).
"""

import argparse
import asyncio
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "logs" / "screens"
WS_FILE = ROOT / "logs" / "last_ws.txt"
EXT_FILE = ROOT / "logs" / "last_ext.txt"
POPUP = "index.html"

ACCEPT_WORDS = ("accept", "принять", "соглас", "agree")
CONNECT_WORDS = (
    "подключ",
    "включ",
    "соедин",
    "connect",
    "start",
    "turn on",
    "enable",
    "вкл",
)

DUMP = """() => {
  const out = [];
  document.querySelectorAll('button, [role=button], [role=switch], a')
    .forEach((e, i) => {
      const label = (e.innerText || e.getAttribute('aria-label') || '').trim();
      const b = e.getBoundingClientRect();
      out.push({ i, label: label.slice(0, 80), disabled: !!e.disabled,
                 visible: b.width > 0 && b.height > 0 });
    });
  return out;
}"""


def norm(s: str) -> str:
    return re.sub(r"[^a-zа-я0-9]", "", s.lower())


async def read_ip(ctx) -> str:
    page = await ctx.new_page()
    try:
        await page.goto(
            "https://api.ipify.org?format=json",
            wait_until="domcontentloaded",
            timeout=30000,
        )
        body = (await page.locator("body").inner_text()).strip()
        try:
            return json.loads(body).get("ip", body)
        except json.JSONDecodeError:
            return body
    except Exception as e:  # noqa: BLE001
        return f"IP_FAIL {str(e).splitlines()[0]}"
    finally:
        await page.close()


async def candidate_ids(browser) -> list[str]:
    cdp = await browser.new_browser_cdp_session()
    infos = (await cdp.send("Target.getTargets"))["targetInfos"]
    ids = sorted(
        {
            i["url"].split("/")[2]
            for i in infos
            if i["url"].startswith("chrome-extension://")
        }
    )
    saved = EXT_FILE.read_text("utf-8").strip() if EXT_FILE.exists() else ""
    if saved and saved not in ids:
        ids.insert(0, saved)
    return ids


async def open_popup(ctx, ids: list[str]):
    for eid in ids:
        page = await ctx.new_page()
        try:
            await page.goto(
                f"chrome-extension://{eid}/{POPUP}",
                wait_until="domcontentloaded",
                timeout=10000,
            )
            await page.wait_for_timeout(2000)
            text = " ".join((await page.locator("body").inner_text()).split())
            title = await page.title()
            if text and ("1click" in title.lower() or "vpn" in title.lower()):
                EXT_FILE.parent.mkdir(parents=True, exist_ok=True)
                EXT_FILE.write_text(eid + "\n", "utf-8")
                return page, eid, title, text
            await page.close()
        except Exception as e:  # noqa: BLE001
            print("PROBE_FAIL", eid, str(e).splitlines()[0][:90])
            await page.close()
    return None, "", "", ""


async def click_by_words(page, words, buttons) -> str:
    for b in buttons:
        if not b["visible"] or b["disabled"] or not b["label"]:
            continue
        low = b["label"].lower()
        if any(norm(w) in norm(low) for w in words):
            loc = page.locator(
                "button, [role=button], [role=switch], a"
            ).nth(b["i"])
            await loc.click(timeout=5000)
            return b["label"]
    return ""


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--buttons", action="store_true")
    ap.add_argument("--accept-only", action="store_true")
    ap.add_argument("--timeout", type=int, default=45)
    ns = ap.parse_args()

    ws = WS_FILE.read_text("utf-8").strip() if WS_FILE.exists() else ""
    if not ws:
        print("НЕТ ws_endpoint")
        return 2

    SHOTS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    pw = await async_playwright().start()
    browser = await pw.chromium.connect_over_cdp(ws, timeout=30000)
    ctx = browser.contexts[0]

    ids = await candidate_ids(browser)
    print("CANDIDATES", ids or "нет")
    page, eid, title, text = await open_popup(ctx, ids)
    if page is None:
        print("POPUP NO")
        await pw.stop()
        return 2
    print("POPUP_OK", eid, "|", title)
    print("TEXT", text[:300])

    # 1. условия
    if "accept" in text.lower() or "принять" in text.lower():
        btns = await page.evaluate(DUMP)
        label = await click_by_words(page, ACCEPT_WORDS, btns)
        print("ACCEPT", repr(label) if label else "кнопка не найдена")
        if label:
            await page.wait_for_timeout(3000)
            text = " ".join((await page.locator("body").inner_text()).split())
            print("TEXT_AFTER_ACCEPT", text[:300])

    btns = await page.evaluate(DUMP)
    for b in btns:
        print(" BTN", b["i"], "visible=%s" % b["visible"], repr(b["label"]))

    await page.screenshot(path=str(SHOTS / f"popup_{stamp}.png"))
    print("SCREEN", SHOTS / f"popup_{stamp}.png")

    if ns.buttons or ns.accept_only:
        await pw.stop()
        return 0

    before = await read_ip(ctx)
    print("IP_BEFORE", before)

    label = await click_by_words(page, CONNECT_WORDS, btns)
    print("CLICK", repr(label) if label else "Connect не найден")
    if not label:
        await pw.stop()
        return 1

    changed = False
    after = before
    for tick in range(ns.timeout // 5):
        await asyncio.sleep(5)
        after = await read_ip(ctx)
        print("POLL", tick, after)
        if after != before and not after.startswith("IP_FAIL"):
            changed = True
            break

    try:
        text = " ".join((await page.locator("body").inner_text()).split())
        print("TEXT_AFTER", text[:400])
    except Exception:  # noqa: BLE001
        pass
    print("IP_AFTER", after)
    print("IP_CHANGED", "YES" if changed else "NO")
    print("DONE")
    await pw.stop()
    return 0 if changed else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
