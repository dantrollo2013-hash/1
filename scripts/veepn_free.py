"""
VeePN: пройти онбординг без оплаты, включить соединение, сверить IP.

Экраны идут по порядку: Start -> Continue -> «No, thanks, continue limited»
-> основной экран с кнопкой питания. Кнопка «Start free trial» открывает
страницу тарифов и поэтому исключается из совпадений.

Запуск: .venv\\Scripts\\python.exe scripts\\veepn_free.py --dump
        .venv\\Scripts\\python.exe scripts\\veepn_free.py
        .venv\\Scripts\\python.exe scripts\\veepn_free.py --country Netherlands

Код выхода: 0 — IP сменился, 1 — не сменился, 2 — расширение не поднялось.
"""

import argparse
import asyncio
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
EXT_DIR = ROOT / "data" / "vee_ext"
SHOTS = ROOT / "logs" / "screens"
WS_FILE = ROOT / "logs" / "last_ws.txt"
EXT_FILE = ROOT / "logs" / "last_ext.txt"

# точные подписи шагов онбординга, по приоритету
STEPS = ("nothanks", "continuetolimited", "continue", "start", "gotit", "allow")
# эти подписи означают уход на страницу тарифов
SKIP = ("freetrial", "chooseveepnpremium", "premium")
POWER = ("power", "connect", "toggle", "switch", "enable", "вкл")

SCAN = """() => {
  const out = [];
  for (const e of document.querySelectorAll('body *')) {
    const b = e.getBoundingClientRect();
    if (b.width < 8 || b.height < 8) continue;
    const txt = (e.innerText || '').replace(/\\s+/g, ' ').trim();
    const aria = (e.getAttribute('aria-label') || '').trim();
    const role = (e.getAttribute('role') || '').trim();
    out.push({
      tag: e.tagName, cls: (e.className || '').toString().slice(0, 70),
      txt: txt.slice(0, 70), aria: aria.slice(0, 70), role,
      x: Math.round(b.x), y: Math.round(b.y),
      w: Math.round(b.width), h: Math.round(b.height),
      cursor: getComputedStyle(e).cursor,
      clickable: e.matches('button, a, [role=button], [role=switch]')
        || getComputedStyle(e).cursor === 'pointer',
      locked: !!e.querySelector('svg[class*=lock], [class*=lock], img[src*=lock]'),
    });
  }
  return out;
}"""


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9а-я]", "", s.lower())


async def body_text(page) -> str:
    try:
        return " ".join((await page.locator("body").inner_text()).split())
    except Exception:  # noqa: BLE001
        return ""


async def wait_text(page, need: int = 20, timeout: float = 25) -> str:
    end = time.time() + timeout
    while time.time() < end:
        text = await body_text(page)
        if len(text) >= need:
            return text
        await asyncio.sleep(0.6)
    return await body_text(page)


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


def exact(label: str) -> bool:
    n = norm(label)
    return bool(n) and n in STEPS


async def close_pricing_tabs(browser, keep) -> None:
    for p in list(browser.contexts[0].pages):
        if p is keep:
            continue
        try:
            if "veepn.com" in p.url:
                await p.close()
                print(" закрыл вкладку тарифов")
        except Exception:  # noqa: BLE001
            pass


async def click_exact(page, words) -> str:
    for row in await page.evaluate(SCAN):
        if not row["clickable"]:
            continue
        label = row["txt"] or row["aria"]
        if not label or len(label) > 60:
            continue
        n = norm(label)
        if any(n == w or n.startswith(w) for w in words):
            if any(s in n for s in SKIP):
                continue
            await page.mouse.click(row["x"] + row["w"] // 2, row["y"] + min(row["h"] // 2, 30))
            return label
    return ""


async def pass_onboarding(page) -> bool:
    moved = False
    for _ in range(10):
        text = (await body_text(page)).lower()
        onboarding = any(
            m in text
            for m in (
                "unlock all locations",
                "what you get with free",
                "free version",
                "no, thanks",
                "choose veepn premium",
            )
        )
        if not onboarding:
            return moved
        got = await click_exact(page, STEPS)
        print(" STEP", repr(got) if got else "кнопки нет", "|", text[:60])
        if not got:
            return moved
        moved = True
        await page.wait_for_timeout(2200)
    return moved


async def find_power(page):
    rows = await page.evaluate(SCAN)
    round_ = [
        r
        for r in rows
        if r["clickable"]
        and 55 <= r["w"] <= 300
        and 55 <= r["h"] <= 300
        and 0.65 <= (r["w"] / max(r["h"], 1)) <= 1.55
    ]
    for r in round_:
        blob = norm(r["aria"] + " " + r["cls"] + " " + r["role"])
        if any(p in blob for p in POWER):
            return r
    for r in rows:
        if not r["clickable"]:
            continue
        blob = norm(r["aria"] + " " + r["cls"])
        if any(p in blob for p in POWER) and r["w"] >= 40 and r["h"] >= 40:
            return r
    if round_:
        round_.sort(key=lambda r: r["w"] * r["h"], reverse=True)
        return round_[0]
    return None


async def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass

    ap = argparse.ArgumentParser()
    ap.add_argument("--country")
    ap.add_argument("--dump", action="store_true")
    ap.add_argument("--timeout", type=int, default=60)
    ns = ap.parse_args()

    mani = EXT_DIR / "manifest.json"
    if not mani.exists():
        print("НЕТ data\\vee_ext — сначала scripts\\vee_fetch.py")
        return 2
    m = json.loads(mani.read_text("utf-8", errors="replace"))
    popup = ((m.get("action") or m.get("browser_action") or {}).get(
        "default_popup"
    ) or "")

    ws = WS_FILE.read_text("utf-8").strip() if WS_FILE.exists() else ""
    if not ws:
        print("НЕТ ws — scripts\\find_ws.py")
        return 2

    SHOTS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    pw = await async_playwright().start()
    browser = await pw.chromium.connect_over_cdp(ws, timeout=30000)
    ctx = browser.contexts[0]

    cdp = await browser.new_browser_cdp_session()
    try:
        res = await cdp.send("Extensions.loadUnpacked", {"path": str(EXT_DIR)})
        eid = (res or {}).get("id") or ""
    except Exception as e:  # noqa: BLE001
        print("LOAD_FAIL", str(e).splitlines()[0][:160])
        await pw.stop()
        return 2
    print("LOADED", eid)
    if not eid:
        await pw.stop()
        return 2
    EXT_FILE.write_text(eid + "\n", "utf-8")

    page = await ctx.new_page()
    await page.goto(
        f"chrome-extension://{eid}/{popup}",
        wait_until="domcontentloaded",
        timeout=15000,
    )
    text = await wait_text(page)
    print("TEXT", text[:200] or "(пусто)")

    if await pass_onboarding(page):
        await page.wait_for_timeout(1500)
        await close_pricing_tabs(browser, page)
        if "chrome-extension" not in page.url:
            page = await ctx.new_page()
            await page.goto(
                f"chrome-extension://{eid}/{popup}",
                wait_until="domcontentloaded",
                timeout=15000,
            )

    text = await wait_text(page, need=5, timeout=10)
    print("TEXT_AFTER_STEPS", text[:300] or "(пусто)")

    rows = await page.evaluate(SCAN)
    for r in rows:
        if r["clickable"] and r["w"] >= 20:
            print(
                " CAN", r["tag"], f"{r['w']}x{r['h']}",
                "locked=%s" % r["locked"],
                repr((r["txt"] or r["aria"])[:45]),
            )
    await page.screenshot(path=str(SHOTS / f"veepn_{stamp}.png"))
    print("SCREEN", SHOTS / f"veepn_{stamp}.png")

    if ns.dump:
        await page.close()
        await pw.stop()
        return 0

    before = await read_ip(ctx)
    print("IP_BEFORE", before)

    label = ""
    if ns.country:
        for r in rows:
            if r["clickable"] and ns.country.lower() in r["txt"].lower() and r["h"] < 160:
                await page.mouse.click(r["x"] + r["w"] // 2, r["y"] + min(r["h"] // 2, 40))
                label = r["txt"][:40]
                await page.wait_for_timeout(2500)
                break

    if not label:
        power = await find_power(page)
        if power is None:
            print("КНОПКИ НЕТ")
            await page.close()
            await pw.stop()
            return 1
        print("POWER", f"{power['w']}x{power['h']}", repr(power["aria"] or power["cls"])[:70])
        await page.mouse.click(
            power["x"] + power["w"] // 2, power["y"] + power["h"] // 2
        )
        label = power["aria"] or power["cls"] or "power"

    print("CLICK", repr(label)[:60])
    await page.wait_for_timeout(4000)
    print("TEXT_AFTER_CLICK", (await body_text(page))[:250] or "(пусто)")

    changed = False
    after = before
    for tick in range(ns.timeout // 5):
        await asyncio.sleep(5)
        after = await read_ip(ctx)
        print("POLL", tick, after)
        if after != before and not after.startswith("IP_FAIL"):
            changed = True
            break

    await page.screenshot(path=str(SHOTS / f"veepn_{stamp}.png"))
    print("SCREEN", SHOTS / f"veepn_{stamp}.png")
    print("IP_AFTER", after)
    print("IP_CHANGED", "YES" if changed else "NO")
    await page.close()
    await pw.stop()
    return 0 if changed else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
