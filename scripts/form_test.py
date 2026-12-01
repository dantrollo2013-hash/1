"""
Проверка формы all-catalog.ru через VeePN. Учитывает уже включённое соединение.

Расширение повторно не грузится, если оно стоит. Состояние читается из текста
попапа: Connection is OFF — жмём, Connected — пропускаем.

Запуск: .venv\\Scripts\\python.exe scripts\\form_test.py --dump
        .venv\\Scripts\\python.exe scripts\\form_test.py --fill --submit

Код выхода: 0 — форма открыта, 1 — не открылась, 2 — VPN не поднялся.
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
FORM = "https://all-catalog.ru/tg_add/"

STEPS = ("nothanks", "continuetolimited", "continue", "start")
SKIP = ("freetrial", "chooseveepnpremium", "premium")

INSTALLED = """() => {
  const m = document.querySelector('extensions-manager');
  const l = m && m.shadowRoot
    && m.shadowRoot.querySelector('extensions-item-list');
  const items = l && l.shadowRoot
    ? l.shadowRoot.querySelectorAll('extensions-item') : [];
  return [...items].map(it => {
    const r = it.shadowRoot;
    const nm = r && r.querySelector('#name');
    const tg = r && r.querySelector('#enableToggle');
    return { id: it.id, name: nm ? nm.textContent.trim() : '',
             enabled: tg ? tg.checked : null };
  });
}"""

SCAN = """() => {
  const out = [];
  for (const e of document.querySelectorAll('body *')) {
    const b = e.getBoundingClientRect();
    if (b.width < 8 || b.height < 8) continue;
    out.push({
      tag: e.tagName, cls: (e.className || '').toString().slice(0, 70),
      txt: (e.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 70),
      aria: (e.getAttribute('aria-label') || '').trim().slice(0, 70),
      x: Math.round(b.x), y: Math.round(b.y),
      w: Math.round(b.width), h: Math.round(b.height),
      clickable: e.matches('button, a, [role=button], [role=switch]')
        || getComputedStyle(e).cursor === 'pointer',
    });
  }
  return out;
}"""

FORM_JS = """() => {
  const out = [];
  document.querySelectorAll('input, textarea, select, button').forEach(e => {
    const b = e.getBoundingClientRect();
    out.push({
      tag: e.tagName, type: e.type || '', name: e.name || '', id: e.id || '',
      ph: e.placeholder || '',
      opts: e.tagName === 'SELECT'
        ? [...e.options].map(o => o.text.trim()).slice(0, 40) : null,
      visible: b.width > 4 && b.height > 4,
      text: (e.innerText || '').trim().slice(0, 40),
    });
  });
  return out;
}"""


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9а-я]", "", s.lower())


async def body_text(page) -> str:
    try:
        return " ".join((await page.locator("body").inner_text()).split())
    except Exception:  # noqa: BLE001
        return ""


async def wait_text(page, need=20, timeout=25.0) -> str:
    end = time.time() + timeout
    while time.time() < end:
        t = await body_text(page)
        if len(t) >= need:
            return t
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


async def ensure_extension(ctx, browser) -> str | None:
    page = await ctx.new_page()
    try:
        await page.goto(
            "chrome://extensions", wait_until="domcontentloaded", timeout=20000
        )
        await page.wait_for_timeout(2000)
        for it in await page.evaluate(INSTALLED):
            if "vee" in it["name"].lower():
                print("EXT_ALREADY", it["id"], "enabled=%s" % it["enabled"])
                return it["id"]
        cdp = await browser.new_browser_cdp_session()
        res = await cdp.send("Extensions.loadUnpacked", {"path": str(EXT_DIR)})
        eid = (res or {}).get("id")
        print("EXT_LOADED", eid)
        return eid
    except Exception as e:  # noqa: BLE001
        print("EXT_FAIL", str(e).splitlines()[0][:150])
        return None
    finally:
        await page.close()


async def click_exact(page, words) -> str:
    for r in await page.evaluate(SCAN):
        if not r["clickable"]:
            continue
        label = r["txt"] or r["aria"]
        n = norm(label)
        if not n or len(label) > 60:
            continue
        if any(n == w or n.startswith(w) for w in words):
            if any(s in n for s in SKIP):
                continue
            await page.mouse.click(r["x"] + r["w"] // 2, r["y"] + min(r["h"] // 2, 30))
            return label
    return ""


async def onboarding(page) -> None:
    for _ in range(10):
        t = (await body_text(page)).lower()
        if not any(
            m in t
            for m in ("unlock all locations", "what you get with free", "no, thanks")
        ):
            return
        got = await click_exact(page, STEPS)
        print(" STEP", repr(got) if got else "нет")
        if not got:
            return
        await page.wait_for_timeout(2000)


async def find_power(page):
    rows = await page.evaluate(SCAN)
    for want in ("connect", "disconnect", "power", "toggle"):
        for r in rows:
            if r["clickable"] and norm(r["aria"]) == want:
                return r
    for r in rows:
        if (
            r["clickable"]
            and 55 <= r["w"] <= 320
            and 55 <= r["h"] <= 320
            and 0.6 <= (r["w"] / max(r["h"], 1)) <= 1.7
        ):
            return r
    return None


async def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass

    ap = argparse.ArgumentParser()
    ap.add_argument("--dump", action="store_true")
    ap.add_argument("--fill", action="store_true")
    ap.add_argument("--submit", action="store_true")
    ap.add_argument("--country")
    ns = ap.parse_args()

    mani = EXT_DIR / "manifest.json"
    if not mani.exists():
        print("НЕТ data\\vee_ext — scripts\\vee_fetch.py")
        return 2
    popup = (json.loads(mani.read_text("utf-8")).get("action") or {}).get(
        "default_popup"
    ) or ""

    ws = WS_FILE.read_text("utf-8").strip() if WS_FILE.exists() else ""
    if not ws:
        print("НЕТ ws — scripts\\find_ws.py")
        return 2

    SHOTS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    pw = await async_playwright().start()
    browser = await pw.chromium.connect_over_cdp(ws, timeout=30000)
    ctx = browser.contexts[0]

    eid = await ensure_extension(ctx, browser)
    if not eid:
        await pw.stop()
        return 2

    page = await ctx.new_page()
    await page.goto(
        f"chrome-extension://{eid}/{popup}",
        wait_until="domcontentloaded",
        timeout=15000,
    )
    await wait_text(page)
    await onboarding(page)
    text = await wait_text(page, need=5, timeout=10)
    low = text.lower()
    print("STATE", "OFF" if "connection is off" in low else (
        "ON" if "connected" in low else "НЕЯСНО"))

    if ns.country:
        got = await click_exact(page, (ns.country.lower(),))
        print("COUNTRY", got or "строка не найдена")
        await page.wait_for_timeout(2500)

    before = await read_ip(ctx)
    print("IP_BEFORE", before)

    if "connection is off" in low:
        btn = await find_power(page)
        if btn is None:
            print("КНОПКИ НЕТ")
            await page.screenshot(path=str(SHOTS / f"form_{stamp}.png"))
            await page.close()
            await pw.stop()
            return 2
        print("CLICK", f"{btn['w']}x{btn['h']}", repr(btn["aria"] or btn["cls"])[:60])
        await page.mouse.click(btn["x"] + btn["w"] // 2, btn["y"] + btn["h"] // 2)
        after = before
        for _ in range(12):
            await asyncio.sleep(5)
            after = await read_ip(ctx)
            print("POLL", after)
            if after != before and not after.startswith("IP_FAIL"):
                break
        print("IP_CHANGED", "YES" if after != before else "NO")
        if after == before:
            await page.close()
            await pw.stop()
            return 2
    else:
        print("включено, клик пропущен")

    print("IP_ACTIVE", await read_ip(ctx))

    start = time.time()
    resp = await page.goto(FORM, wait_until="domcontentloaded", timeout=60000)
    print("FORM_STATUS", resp.status if resp else "?")
    print("FORM_MS", int((time.time() - start) * 1000))
    text = await wait_text(page)
    print("FORM_TITLE", (await page.title())[:90])
    print("FORM_TEXT", text[:400])
    await page.screenshot(path=str(SHOTS / f"form_{stamp}.png"), full_page=True)
    print("SCREEN", SHOTS / f"form_{stamp}.png")

    fields = await page.evaluate(FORM_JS)
    for f in fields:
        if not f["visible"]:
            continue
        print(
            " FIELD", f["tag"], f["type"], repr(f["name"] or f["id"] or f["ph"])[:40],
            ("opts=%d" % len(f["opts"])) if f["opts"] else "",
            repr(f["text"][:25]),
        )
        if f["opts"]:
            print("   OPTIONS", f["opts"][:15])

    if ns.dump:
        await page.close()
        await pw.stop()
        return 0

    if ns.fill:
        for f in fields:
            if not f["visible"] or f["tag"] != "INPUT" or f["type"] == "file":
                continue
            sel = f"#{f['id']}" if f["id"] else f"input[name='{f['name']}']"
            try:
                await page.fill(sel, "test value")
                print(" FILLED", sel)
            except Exception as e:  # noqa: BLE001
                print(" fill fail", sel, str(e).splitlines()[0][:60])
        ta = page.locator("textarea")
        if await ta.count():
            await ta.first.fill("test description")
            print(" FILLED textarea")
        await page.screenshot(path=str(SHOTS / f"form_filled_{stamp}.png"), full_page=True)
        print("SCREEN", SHOTS / f"form_filled_{stamp}.png")

    if ns.submit:
        for sel in (
            "button:has-text('Сохранить')",
            "input[type=submit]",
            "button[type=submit]",
        ):
            try:
                await page.locator(sel).first.click(timeout=5000)
                print("SUBMIT", sel)
                break
            except Exception:  # noqa: BLE001
                continue
        await page.wait_for_timeout(6000)
        print("AFTER_SUBMIT", (await body_text(page))[:400])
        print("URL", page.url)
        await page.screenshot(path=str(SHOTS / f"form_after_{stamp}.png"), full_page=True)
        print("SCREEN", SHOTS / f"form_after_{stamp}.png")

    await page.close()
    await pw.stop()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
