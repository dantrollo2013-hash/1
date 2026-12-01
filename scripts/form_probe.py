"""Сырые атрибуты полей формы каталога: tag, name, id, class, type.

Запуск: .venv\\Scripts\\python.exe scripts\\form_probe.py
"""

import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
WS = ROOT / "logs" / "last_ws.txt"
FORM = "https://all-catalog.ru/tg_add/"

JS = """() => [...document.querySelectorAll('input, textarea, select, button')]
  .map(e => ({
    tag: e.tagName, type: e.getAttribute('type') || '',
    name: e.getAttribute('name') || '', id: e.id || '',
    cls: (e.getAttribute('class') || '').slice(0, 60),
    ph: e.getAttribute('placeholder') || '',
    vis: e.getBoundingClientRect().width > 4,
  }))"""


async def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    ws = WS.read_text("utf-8").strip() if WS.exists() else ""
    if not ws:
        print("НЕТ ws")
        return 2
    pw = await async_playwright().start()
    br = await pw.chromium.connect_over_cdp(ws, timeout=30000)
    p = await br.contexts[0].new_page()
    r = await p.goto(FORM, wait_until="load", timeout=60000)
    print("STATUS", r.status if r else "?")
    await p.wait_for_timeout(4000)
    for f in await p.evaluate(JS):
        print(
            " F", f["tag"], "type=%s" % f["type"], "name=%s" % f["name"],
            "id=%s" % f["id"], "vis=%s" % f["vis"], "cls=%s" % f["cls"],
        )
    print("FORMS", await p.locator("form").count())
    await p.close()
    await pw.stop()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
