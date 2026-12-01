"""
Быстрая проверка, что popup 1clickVPN открывается.

id берётся из Target.getTargets и пробой: официальный для unpacked-сборки
не работает. Попup = index.html из default_popup.
"""

import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
WS_FILE = ROOT / "logs" / "last_ws.txt"
EXT_FILE = ROOT / "logs" / "last_ext.txt"


async def main() -> int:
    ws = ""
    for a in sys.argv[1:]:
        if a.startswith("ws://"):
            ws = a
    if not ws and WS_FILE.exists():
        ws = WS_FILE.read_text("utf-8").strip()
    if not ws:
        print("НЕТ ws_endpoint")
        return 2

    pw = await async_playwright().start()
    browser = await pw.chromium.connect_over_cdp(ws, timeout=30000)
    ctx = browser.contexts[0]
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
    print("CANDIDATES", ids or "нет")

    page = await ctx.new_page()
    for eid in ids:
        try:
            await page.goto(
                f"chrome-extension://{eid}/index.html",
                wait_until="domcontentloaded",
                timeout=10000,
            )
            await page.wait_for_timeout(1800)
            text = " ".join((await page.locator("body").inner_text()).split())
            print("URL", eid, "| TITLE", await page.title())
            if text:
                print("EXT_LOADED YES")
                print("EXT_ID", eid)
                print("EXT_TEXT", text[:400])
                await pw.stop()
                return 0
        except Exception as e:  # noqa: BLE001
            print("FAIL", eid, str(e).splitlines()[0][:90])
    print("EXT_LOADED NO")
    await pw.stop()
    return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
