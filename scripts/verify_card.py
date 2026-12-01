import asyncio, json, re, sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / "logs"
SHOTS = LOGS / "screens"
LIST_URL = "https://all-catalog.ru/tg_add/index.php"

CANDIDATES = [
    "https://all-catalog.ru/tg/{u}",
    "https://all-catalog.ru/tg/{u}/",
    "https://all-catalog.ru/channel/{u}",
    "https://all-catalog.ru/tg-channel/{u}",
]

ANCHORS = """(u) => [...document.querySelectorAll('a[href]')]
  .filter(a => (a.getAttribute('href') || '').includes(u) || (a.textContent || '').includes(u))
  .map(a => ({
    href: a.getAttribute('href'),
    text: (a.textContent || '').trim().slice(0, 120),
    block: (() => { let n = a;
      for (let i = 0; i < 5 && n.parentElement; i += 1) n = n.parentElement;
      return (n.innerText || '').slice(0, 400); })()
  }))"""


def log(*a):
    print(*a, flush=True)


async def main() -> int:
    f = LOGS / "last_created.json"
    if not f.exists():
        log("NET last_created.json")
        return 1
    data = json.loads(f.read_text(encoding="utf-8"))
    u = data.get("username")
    t = data.get("title")
    if not u:
        log("V fajle net username")
        return 1
    log("PROVERYAYU:", u, "|", t)

    ws = (LOGS / "last_ws.txt").read_text(encoding="utf-8").strip()
    SHOTS.mkdir(parents=True, exist_ok=True)

    async with async_playwright() as p:
        b = await p.chromium.connect_over_cdp(ws)
        ctx = b.contexts[0]
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()

        await page.goto(LIST_URL, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(2500)
        txt = await page.evaluate("() => document.body ? document.body.innerText : ''")
        log("SPISOK: username v tekste =", u in txt, "| title v tekste =", bool(t) and t in txt)

        hits = await page.evaluate(ANCHORS, u)
        log("ANCHORY:", len(hits))
        for h in hits[:5]:
            log("  href=", h["href"], "| text=", h["text"].replace("\n", " "))
            log("  block=", h["block"].replace("\n", " | ")[:300])

        if hits:
            href = hits[0]["href"]
            url = href if href.startswith("http") else "https://all-catalog.ru" + href
            r = await page.goto(url, wait_until="domcontentloaded", timeout=60000)
            await page.wait_for_timeout(2000)
            body = await page.evaluate("() => document.body ? document.body.innerText : ''")
            log("KARTOCHKA:", r.status if r else None, page.url)
            log("username na stranice =", u in body, "| title =", bool(t) and t in body)
            await page.screenshot(path=str(SHOTS / "card_open.png"), full_page=True)
            (LOGS / "card_open.txt").write_text(body[:5000], encoding="utf-8")
            log("VERDICT:", "CARD YES" if u in body else "CARD NO")
            return 0 if u in body else 2

        # pryamye adresa
        for tpl in CANDIDATES:
            url = tpl.format(u=u)
            try:
                r = await page.goto(url, wait_until="domcontentloaded", timeout=40000)
                await page.wait_for_timeout(1200)
                body = await page.evaluate("() => document.body ? document.body.innerText : ''")
            except Exception as e:
                log("TRY", url, "EXC", repr(e))
                continue
            st = r.status if r else None
            ok = u in body
            log("TRY", st, url, "| username =", ok, "| len =", len(body))
            if ok:
                await page.screenshot(path=str(SHOTS / "card_open.png"), full_page=True)
                (LOGS / "card_open.txt").write_text(body[:5000], encoding="utf-8")
                log("VERDICT: CARD YES")
                return 0

        await page.goto(LIST_URL, wait_until="domcontentloaded", timeout=60000)
        await page.screenshot(path=str(SHOTS / "list_search.png"), full_page=True)
        log("VERDICT: CARD NO")
        return 2


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
