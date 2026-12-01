"""Почему VeePN не открывается: что установлено и как называется popup.

Запуск: .venv\\Scripts\\python.exe scripts\\diagnose_vee.py
"""

import asyncio
import json
import sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
WS_FILE = ROOT / "logs" / "last_ws.txt"
OFFICIAL = "majdfhpaihoncoakbjgbdhglocklcgno"

INSTALLED = """() => {
  const m = document.querySelector('extensions-manager');
  const l = m && m.shadowRoot
    && m.shadowRoot.querySelector('extensions-item-list');
  const items = l && l.shadowRoot
    ? l.shadowRoot.querySelectorAll('extensions-item') : [];
  const out = [];
  items.forEach(it => {
    const r = it.shadowRoot;
    const nm = r && r.querySelector('#name');
    const tg = r && r.querySelector('#enableToggle');
    out.push({ id: it.id, name: nm ? nm.textContent.trim() : '',
               enabled: tg ? tg.checked : null });
  });
  return out;
}"""


def hdrs() -> None:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass


async def main() -> int:
    hdrs()
    ws = WS_FILE.read_text("utf-8").strip() if WS_FILE.exists() else ""
    if not ws:
        print("НЕТ ws — scripts\\find_ws.py")
        return 2

    pw = await async_playwright().start()
    browser = await pw.chromium.connect_over_cdp(ws, timeout=30000)
    ctx = browser.contexts[0]

    cdp = await browser.new_browser_cdp_session()
    infos = (await cdp.send("Target.getTargets"))["targetInfos"]
    exts = sorted(
        i["url"].split("/")[2]
        for i in infos
        if i["url"].startswith("chrome-extension://")
    )
    print("TARGET_EXT_IDS", exts or "нет")
    print("URLS", [i["url"][:90] for i in infos][:12])

    page = await ctx.new_page()
    await page.goto(
        "chrome://extensions", wait_until="domcontentloaded", timeout=20000
    )
    await page.wait_for_timeout(2500)
    items = await page.evaluate(INSTALLED)
    print("INSTALLED", len(items))
    for it in items:
        print(" EXT", it["id"], "enabled=%s" % it["enabled"], it["name"][:50])

    ids = [i["id"] for i in items] or exts or [OFFICIAL]
    for eid in ids:
        try:
            await page.goto(
                f"chrome-extension://{eid}/manifest.json",
                wait_until="domcontentloaded",
                timeout=9000,
            )
            raw = (await page.locator("body").inner_text()).strip()
            m = json.loads(raw)
        except Exception as e:  # noqa: BLE001
            print("\nMANIFEST_FAIL", eid, str(e).splitlines()[0][:120])
            continue
        popup = (
            (m.get("action") or m.get("browser_action") or {}).get(
                "default_popup"
            )
            or ""
        )
        print("\nMANIFEST", eid)
        print(" name:", m.get("name"), "| v:", m.get("version"))
        print(" mv:", m.get("manifest_version"), "| popup:", popup or "НЕТ")
        print(" perms:", json.dumps(m.get("permissions") or [])[:200])
        print(" bg:", json.dumps(m.get("background") or {})[:120])
        if not popup:
            continue
        url = f"chrome-extension://{eid}/{popup}"
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=12000)
            await page.wait_for_timeout(2500)
            t = " ".join((await page.locator("body").inner_text()).split())
            print(" POPUP", url)
            print("  title:", await page.title())
            print("  text:", t[:400] or "(пусто)")
        except Exception as e:  # noqa: BLE001
            print(" POPUP_FAIL", url, str(e).splitlines()[0][:120])

    await page.close()
    await pw.stop()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
