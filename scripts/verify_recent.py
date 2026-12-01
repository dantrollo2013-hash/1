import asyncio, json, sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / "logs"
SHOTS = LOGS / "screens"
BASE = "https://all-catalog.ru"

COUNTERS = r"""() => {
  const t = document.body ? document.body.innerText : '';
  const d = t.match(/СЕГОДНЯ\s*-\s*(\d+)/i);
  const w = t.match(/ВСЕГО\s*-\s*(\d+)/i);
  return { today: d ? +d[1] : null, total: w ? +w[1] : null };
}"""

FOUND = r"""(u) => {
  const t = document.body ? document.body.innerText : '';
  if (!t.includes(u)) return { text: false, anchors: 0 };
  const a = [...document.querySelectorAll('a[href]')]
    .filter(x => (x.getAttribute('href') || '').includes(u) || (x.textContent || '').includes(u));
  return { text: true, anchors: a.length };
}"""


def log(*a):
    print(*a, flush=True)


async def main() -> int:
    f = LOGS / "last_created.json"
    if not f.exists():
        log("NET last_created.json")
        return 1
    d = json.loads(f.read_text(encoding="utf-8"))
    u = d.get("username")
    if not u:
        log("net username")
        return 1
    log("ISHCHU:", u)

    ws = (LOGS / "last_ws.txt").read_text(encoding="utf-8").strip()
    SHOTS.mkdir(parents=True, exist_ok=True)
    urls = [BASE + "/tg_recent/", BASE + "/tg_category/?c=7", BASE + "/tg_category/?c=24"]

    async with async_playwright() as p:
        b = await p.chromium.connect_over_cdp(ws)
        ctx = b.contexts[0]
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()

        for url in urls:
            try:
                r = await page.goto(url, wait_until="domcontentloaded", timeout=60000)
            except Exception as e:
                log("EXC", url, repr(e))
                continue
            await page.wait_for_timeout(2200)
            c = await page.evaluate(COUNTERS)
            fnd = await page.evaluate(FOUND, u)
            name = url.rstrip("/").rsplit("/", 1)[-1].replace("?c=", "cat")
            await page.screenshot(path=str(SHOTS / f"chk_{name}.png"), full_page=True)
            log("URL:", url, "| status:", r.status if r else None, "| counters:", json.dumps(c), "| found:", json.dumps(fnd))
            if fnd.get("text"):
                log("NAJDENO:", url)
                (LOGS / "card_found.json").write_text(json.dumps(
                    {"url": url, "username": u}, ensure_ascii=False, indent=2), encoding="utf-8")
                return 0

        log("NE NAJDENO")
        return 2


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
