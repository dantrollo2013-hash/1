"""Генерирует простой аватар 512x512 в data\\photos\\1.png без сети.

Запуск: .venv\\Scripts\\python.exe scripts\\avatar_make.py
"""

import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "photos"

HTML = """<!doctype html><meta charset=utf-8>
<div id=box style="width:512px;height:512px;margin:0;display:flex;
  align-items:center;justify-content:center;font-family:sans-serif;
  background:linear-gradient(135deg,#2f6bff,#12b8a6);">
  <span style="font-size:150px;color:#fff;font-weight:700">TG</span>
</div>"""


async def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / "1.png"
    if target.exists():
        print("уже есть", target)
        return 0

    pw = await async_playwright().start()
    br = await pw.chromium.launch()
    p = await br.new_page(viewport={"width": 512, "height": 512})
    await p.set_content(HTML)
    await p.wait_for_timeout(400)
    await p.locator("#box").screenshot(path=str(target))
    await br.close()
    await pw.stop()
    print("СОЗДАН", target, target.stat().st_size, "байт")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
