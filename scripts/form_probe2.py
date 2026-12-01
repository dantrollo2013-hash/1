import asyncio, json, sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / "logs"
SHOTS = LOGS / "screens"
FORM_URL = "https://all-catalog.ru/tg_add/"
SET_CAT = """(l) => {
  const all = [...document.querySelectorAll('select')];
  const s = document.querySelector('select.channel-category')
    || all.find(x => [...x.options].some(o => o.text.trim() === l));
  if (!s) return 'no select, total ' + all.length;
  const i = [...s.options].findIndex(o => o.text.trim() === l);
  if (i < 0) return 'no option';
  s.selectedIndex = i;
  s.dispatchEvent(new Event('change', { bubbles: true }));
  return 'ok ' + s.value;
}"""

DUMP = """() => {
  const q = (sel) => [...document.querySelectorAll(sel)].slice(0, 40).map(e => ({
    tag: e.tagName, type: e.type || '', name: e.name || '', id: e.id || '',
    cls: String(e.className).slice(0, 80),
    ph: e.placeholder || '', aria: e.getAttribute('aria-label') || '',
    opts: e.tagName === 'SELECT' ? e.options.length : null,
    vis: !!(e.offsetWidth || e.offsetHeight)
  }));
  return {
    url: location.href,
    title: document.title,
    bodyLen: document.documentElement.innerHTML.length,
    bodyText: (document.body ? document.body.innerText : '').slice(0, 1500),
    formCount: document.forms.length,
    actions: [...document.forms].map(f => f.getAttribute('action')),
    inputs: q('input'), selects: q('select'),
    texts: q('textarea'), buttons: q('button'),
    iframes: [...document.querySelectorAll('iframe')].map(f => f.src)
  };
}"""


def log(*a) -> None:
    print(*a, flush=True)


async def dump(page, tag: str) -> dict:
    try:
        d = await page.evaluate(DUMP)
    except Exception as e:
        d = {"error": repr(e)}
    try:
        html = await page.content()
        (LOGS / f"dom_{tag}.html").write_text(html, encoding="utf-8")
    except Exception:
        pass
    try:
        await page.screenshot(path=str(SHOTS / f"dom_{tag}.png"), full_page=True)
    except Exception:
        pass
    (LOGS / f"dom_{tag}.json").write_text(
        json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    log("---- DUMP", tag, "----")
    log(json.dumps(d, ensure_ascii=False, indent=2)[:4000])
    return d


async def ip(page) -> str:
    for url in ("https://api.ipify.org", "https://ifconfig.me/ip"):
        try:
            return (await page.evaluate(
                "(u) => fetch(u, {cache: 'no-store'})"
                ".then(r => r.text()).then(t => t.trim())", url))
        except Exception as e:
            log("IP ERR", url, repr(e))
    return "?"


async def main() -> int:
    ws_file = LOGS / "last_ws.txt"
    if not ws_file.exists():
        log("NET last_ws.txt")
        return 1
    ws = ws_file.read_text(encoding="utf-8").strip()
    if not ws:
        log("PUSTOJ last_ws.txt")
        return 1

    SHOTS.mkdir(parents=True, exist_ok=True)

    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(ws)
        ctx = browser.contexts[0]
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        log("CONNECTED, tabs:", len(ctx.pages))
        log("START URL:", page.url)

        ip_before = await ip(page)
        log("IP BEFORE:", ip_before)

        await page.goto(FORM_URL, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(3000)
        d1 = await dump(page, "step1_raw")
        log("IP AFTER LOAD:", await ip(page))

        cat_file = ROOT / "data" / "categories.txt"
        cat = cat_file.read_text(encoding="utf-8").splitlines()[0].strip()
        log("CATEGORY:", cat)

        res = await page.evaluate(SET_CAT, cat)
        log("SET_CAT RESULT:", res)
        await page.wait_for_timeout(4000)
        try:
            await page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass
        d2 = await dump(page, "step2_after_cat")

        log("==== SUMMARY ====")
        log("step1: inputs=%d selects=%d texts=%d forms=%d url=%s" % (
            len(d1.get("inputs", [])), len(d1.get("selects", [])),
            len(d1.get("texts", [])), d1.get("formCount", 0), d1.get("url")))
        log("step2: inputs=%d selects=%d texts=%d forms=%d url=%s" % (
            len(d2.get("inputs", [])), len(d2.get("selects", [])),
            len(d2.get("texts", [])), d2.get("formCount", 0), d2.get("url")))

    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
