"""
Аварийная загрузка 1clickVPN из data\\vpn_ext прямо в профиль.

Загрузка unpacked дает НОВЫЙ id (в манифесте нет поля key), поэтому
id печатается и дальше передается в ws_test --ext-id.
Загрузка живёт до перезапуска профиля — боту её надо повторять.
"""

import asyncio
import json
import sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
EXT_DIR = ROOT / "data" / "vpn_ext"
WS_FILE = ROOT / "logs" / "last_ws.txt"
MANIFEST = EXT_DIR / "manifest.json"


async def main() -> int:
    if not MANIFEST.exists():
        print("НЕТ манифеста:", EXT_DIR)
        return 1

    raw = MANIFEST.read_text("utf-8", errors="ignore")
    if '"manifest_version": 2' in raw.replace(" ", ""):
        print("ВНИМАНИЕ: manifest v2, новый Chromium его не грузит")
    try:
        manifest = json.loads(raw)
    except json.JSONDecodeError as e:
        print("манифест не разобрался:", e)
        return 1
    popup = (
        (manifest.get("action") or manifest.get("browser_action") or {}).get(
            "default_popup"
        )
        or ""
    )
    print("POPUP_FILE", popup or "нет в манифесте")

    ws = sys.argv[1] if len(sys.argv) > 1 else ""
    if not ws and WS_FILE.exists():
        ws = WS_FILE.read_text("utf-8").strip()
    if not ws:
        print("НЕТ ws_endpoint")
        return 1

    pw = await async_playwright().start()
    browser = await pw.chromium.connect_over_cdp(ws, timeout=30000)
    cdp = await browser.new_browser_cdp_session()
    try:
        res = await cdp.send("Extensions.loadUnpacked", {"path": str(EXT_DIR)})
    except Exception as e:  # noqa: BLE001
        print("LOAD_FAIL", str(e).splitlines()[0][:250])
        print("нужен Chrome/Chromium 126+")
        await pw.stop()
        return 2

    eid = (res or {}).get("id") or ""
    print("LOADED", res)
    if not eid:
        print("в ответе нет id")
        await pw.stop()
        return 2
    print("LOADED_ID", eid)
    if eid != "fcfhplploccackoneaefokcmbjfbkenj":
        print("id отличается от официального — ожидаемо для unpacked")

    if popup:
        page = await browser.contexts[0].new_page()
        try:
            await page.goto(
                f"chrome-extension://{eid}/{popup}",
                wait_until="domcontentloaded",
                timeout=12000,
            )
            await page.wait_for_timeout(1500)
            text = " ".join((await page.locator("body").inner_text()).split())
            print("POPUP_OK", "YES" if text else "NO")
            print("POPUP_TEXT", text[:300])
        except Exception as e:  # noqa: BLE001
            print("POPUP_OK NO", str(e).splitlines()[0][:160])
        finally:
            await page.close()

    await pw.stop()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
