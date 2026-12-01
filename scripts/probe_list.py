import asyncio, json, re, sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / "logs"
SHOTS = LOGS / "screens"
ADD_URL = "https://all-catalog.ru/tg_add/"
LIST_URL = "https://all-catalog.ru/tg_add/index.php"
CAT18 = "Для взрослых (18+)"

STRUCT = """() => {
  const txt = document.body ? document.body.innerText : '';
  const links = [...document.querySelectorAll('a[href]')];
  const prefixes = {};
  for (const a of links) {
    const h = a.getAttribute('href') || '';
    const k = h.replace(/[^/]+$/, '') || h;
    prefixes[k] = (prefixes[k] || 0) + 1;
  }
  const top = Object.entries(prefixes).sort((a, b) => b[1] - a[1]).slice(0, 15);
  return {
    url: location.href, title: document.title,
    htmlLen: document.documentElement.outerHTML.length, textLen: txt.length,
    heads: [...document.querySelectorAll('h1,h2,h3,h4')].map(e => (e.innerText || '').trim().slice(0, 80)).slice(0, 20),
    tables: document.querySelectorAll('table').length,
    rows: document.querySelectorAll('tr').length,
    links: links.length, prefixes: top,
    sample: links.slice(0, 40).map(a => ({ h: a.getAttribute('href'), t: (a.textContent || '').trim().slice(0, 50) })),
    body: txt.slice(0, 3000)
  };
}"""

FIELDS = """() => [...document.querySelectorAll('form.channel-fields input, form.channel-fields select, form.channel-fields textarea')]
  .map(e => ({ tag: e.tagName, type: e.type || '', name: e.name || '', id: e.id || '',
               required: !!e.required, opts: e.tagName === 'SELECT' ? e.options.length : null }))"""


def log(*a):
    print(*a, flush=True)


async def main() -> int:
    cfg = ROOT / "config.yaml"
    log("==== CONFIG ====")
    if cfg.exists():
        log("RAZMER:", cfg.stat().st_size)
        log(cfg.read_text(encoding="utf-8", errors="replace")[:4000])
    else:
        log("NET config.yaml")

    ws = (LOGS / "last_ws.txt").read_text(encoding="utf-8").strip()
    SHOTS.mkdir(parents=True, exist_ok=True)
    out = {}

    async with async_playwright() as p:
        b = await p.chromium.connect_over_cdp(ws)
        ctx = b.contexts[0]
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()

        log("==== SPISOK ====")
        r = await page.goto(LIST_URL, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(3000)
        log("STATUS:", r.status if r else None)
        st = await page.evaluate(STRUCT)
        out["list"] = st
        (LOGS / "list_dump.html").write_text(await page.content(), encoding="utf-8")
        await page.screenshot(path=str(SHOTS / "list_dump.png"), full_page=True)
        log("HTML_LEN:", st["htmlLen"], "TEXT_LEN:", st["textLen"], "TABLES:", st["tables"], "LINKS:", st["links"])
        log("HEADS:", json.dumps(st["heads"], ensure_ascii=False))
        log("PREFIXES:", json.dumps(st["prefixes"], ensure_ascii=False))
        log("SAMPLE:", json.dumps(st["sample"][:25], ensure_ascii=False))
        log("BODY:", st["body"][:1500].replace("\n", " | "))

        log("==== KATEGORIYA 18+ ====")
        await page.goto(ADD_URL, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_selector("select#channel-category", timeout=30000)
        res = await page.evaluate("""(l) => {
          const s = document.querySelector('select#channel-category');
          const i = [...s.options].findIndex(o => o.text.trim() === l);
          if (i < 0) return 'no option';
          s.selectedIndex = i;
          s.dispatchEvent(new Event('change', { bubbles: true }));
          return 'ok ' + s.value;
        }""", CAT18)
        log("SET:", res)
        await page.wait_for_timeout(1500)
        fields = await page.evaluate(FIELDS)
        out["fields18"] = fields
        log("FIELDS:", json.dumps(fields, ensure_ascii=False))
        await page.screenshot(path=str(SHOTS / "form18.png"), full_page=True)
        (LOGS / "form18.html").write_text(await page.content(), encoding="utf-8")

        (LOGS / "probe_list.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
