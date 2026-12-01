"""
Открывает chrome://extensions и разбирает shadow DOM: список реально
установленных в браузере расширений и признак включённости.

Наличие здесь — единственное надёжное подтверждение загрузки.
Запуск: .venv\\Scripts\\python.exe scripts\\toolbar_ext.py [ws]
"""

import asyncio
import sys
from datetime import datetime
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "logs" / "screens"
WS_FILE = ROOT / "logs" / "last_ws.txt"

JS = """() => {
  const out = [];
  const m = document.querySelector('extensions-manager');
  const l = m && m.shadowRoot
    && m.shadowRoot.querySelector('extensions-item-list');
  const items = l && l.shadowRoot
    ? l.shadowRoot.querySelectorAll('extensions-item') : [];
  for (const it of items) {
    const r = it.shadowRoot;
    const nm = r && r.querySelector('#name');
    const toggle = r && r.querySelector('#enableToggle');
    out.push({
      id: it.id || '',
      name: nm ? nm.textContent.trim() : '',
      enabled: toggle ? toggle.checked : null,
    });
  }
  return out;
}"""


async def main() -> int:
    ws = sys.argv[1] if len(sys.argv) > 1 else ""
    if not ws and WS_FILE.exists():
        ws = WS_FILE.read_text("utf-8").strip()
    if not ws:
        print("НЕТ ws_endpoint")
        return 1

    SHOTS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    pw = await async_playwright().start()
    browser = await pw.chromium.connect_over_cdp(ws, timeout=30000)
    ctx = browser.contexts[0]
    page = await ctx.new_page()
    try:
        await page.goto(
            "chrome://extensions", wait_until="domcontentloaded", timeout=20000
        )
        await page.wait_for_timeout(2500)
        # режим разработчика нужен, чтобы видеть id и кнопки загрузки
        try:
            await page.evaluate(
                "() => { const m = document.querySelector('extensions-manager');"
                " const t = m && m.shadowRoot && "
                "m.shadowRoot.querySelector('#devMode');"
                " if (t && !t.checked) t.click(); }"
            )
            await page.wait_for_timeout(1500)
        except Exception:  # noqa: BLE001
            pass

        items = await page.evaluate(JS)
        print("INSTALLED", len(items))
        for it in items:
            print(
                " EXT",
                it.get("id"),
                "enabled=" + str(it.get("enabled")),
                it.get("name"),
            )
        if not items:
            print(" пусто: ни одного расширения в профиле")
        await page.screenshot(path=str(SHOTS / f"extpage_{stamp}.png"))
        print("SCREEN", SHOTS / f"extpage_{stamp}.png")
    except Exception as e:  # noqa: BLE001
        print("ERR", str(e).splitlines()[0][:200])
    finally:
        await page.close()

    await pw.stop()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
