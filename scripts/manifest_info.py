"""
Что реально лежит в data\\vpn_ext\\manifest.json: версия манифеста,
имена popup-файлов, key. И попытка открыть popup по настоящему пути.

Запуск: .venv\\Scripts\\python.exe scripts\\manifest_info.py [ws] [--open]
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data" / "vpn_ext" / "manifest.json"


def main() -> int:
    if not MANIFEST.exists():
        print("НЕТ файла", MANIFEST)
        return 1
    raw = MANIFEST.read_text("utf-8", errors="replace")
    try:
        m = json.loads(raw)
    except json.JSONDecodeError as e:
        print("JSON битый:", e)
        print(raw[:500])
        return 1

    print("manifest_version:", m.get("manifest_version"))
    print("name:", m.get("name"))
    print("version:", m.get("version"))
    print("key:", "ЕСТЬ" if m.get("key") else "нет (id зависит от пути)")

    candidates = []
    for block in ("action", "browser_action", "page_action"):
        b = m.get(block) or {}
        if b:
            print(block, "->", json.dumps(b, ensure_ascii=False)[:300])
            if b.get("default_popup"):
                candidates.append(b["default_popup"])

    html = sorted(
        p.name for p in (ROOT / "data" / "vpn_ext").rglob("*.html")
    )
    print("html в пакете:", html or "нет")
    if not candidates and html:
        print("default_popup нет — открывать придется что-то из html")

    print("кандидаты:", candidates or ("нет default_popup, взять из html"))

    print("background:", json.dumps(m.get("background") or {}, ensure_ascii=False)[:200])
    print("content_scripts:", len(m.get("content_scripts") or []))
    print("host_permissions:", json.dumps(m.get("host_permissions") or []))
    print("permissions:", json.dumps(m.get("permissions") or []))

    if "--open" in sys.argv:
        import asyncio

        from playwright.async_api import async_playwright

        ws = ""
        for a in sys.argv[1:]:
            if a.startswith("ws://"):
                ws = a
        if not ws:
            ws_file = ROOT / "logs" / "last_ws.txt"
            ws = ws_file.read_text("utf-8").strip() if ws_file.exists() else ""

        async def go() -> None:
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
            print("EXT_IDS", ids or "нет (sw может спать)")
            page = await ctx.new_page()
            for eid in ids or []:
                for c in candidates or html:
                    url = f"chrome-extension://{eid}/{c}"
                    try:
                        await page.goto(url, wait_until="domcontentloaded", timeout=10000)
                        await page.wait_for_timeout(2000)
                        text = " ".join((await page.locator("body").inner_text()).split())
                        print("URL", url)
                        print("TITLE", await page.title())
                        print("TEXT", text[:400])
                        if text:
                            await pw.stop()
                            return
                    except Exception as e:  # noqa: BLE001
                        print("FAIL", url, str(e).splitlines()[0][:120])
            await page.close()
            await pw.stop()

        asyncio.run(go())
    return 0


if __name__ == "__main__":
    sys.exit(main())
