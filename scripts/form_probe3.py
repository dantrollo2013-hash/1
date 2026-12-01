import asyncio, json, sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / "logs"
SHOTS = LOGS / "screens"
FORM_URL = "https://all-catalog.ru/tg_add/"
CATEGORY = (ROOT / "data" / "categories.txt").read_text(encoding="utf-8").splitlines()[0].strip()

SELECTS = """() => [...document.querySelectorAll('select')].map((e, i) => {
  const f = e.closest('form');
  return {
    i, name: e.name, cls: String(e.className), opts: e.options.length,
    val: e.value, onchange: e.getAttribute('onchange') || '',
    form: f ? (f.getAttribute('action') || 'nofrm') : 'noform',
    parent: e.parentElement ? e.parentElement.tagName + '.' + String(e.parentElement.className).slice(0, 60) : '',
    vis: !!(e.offsetWidth || e.offsetHeight)
  };
})"""

FORM_SEL = """() => {
  const f = [...document.forms].find(x => (x.getAttribute('action') || '').includes('add.php'))
    || [...document.forms].find(x => x.querySelector('input[name=username]'));
  if (!f) return null;
  const s = f.querySelector('select[name=category]');
  return {
    action: f.getAttribute('action'),
    method: f.getAttribute('method'),
    hasSelect: !!s,
    selectVis: s ? !!(s.offsetWidth || s.offsetHeight) : null,
    selectCls: s ? String(s.className) : null,
    optCount: s ? s.options.length : null,
    isTarget: f.id || f.className || '',
    html: f.outerHTML.slice(0, 2500)
  };
}"""

SET_CHANGE = """(l) => {
  const f = [...document.forms].find(x => (x.getAttribute('action') || '').includes('add.php'))
    || [...document.forms].find(x => x.querySelector('input[name=username]'));
  if (!f) return 'no form';
  const s = f.querySelector('select[name=category]');
  if (!s) return 'no select';
  const i = [...s.options].findIndex(o => o.text.trim() === l);
  if (i < 0) return 'no option';
  s.selectedIndex = i;
  s.dispatchEvent(new Event('change', { bubbles: true }));
  return 'ok ' + s.value;
}"""

SET_SILENT = """(l) => {
  const f = [...document.forms].find(x => (x.getAttribute('action') || '').includes('add.php'))
    || [...document.forms].find(x => x.querySelector('input[name=username]'));
  if (!f) return 'no form';
  const s = f.querySelector('select[name=category]');
  if (!s) return 'no select';
  const i = [...s.options].findIndex(o => o.text.trim() === l);
  if (i < 0) return 'no option';
  s.selectedIndex = i;
  return 'ok ' + s.value;
}"""

SET_INPUT = """(l) => {
  const f = [...document.forms].find(x => (x.getAttribute('action') || '').includes('add.php'))
    || [...document.forms].find(x => x.querySelector('input[name=username]'));
  if (!f) return 'no form';
  const s = f.querySelector('select[name=category]');
  if (!s) return 'no select';
  const i = [...s.options].findIndex(o => o.text.trim() === l);
  if (i < 0) return 'no option';
  s.selectedIndex = i;
  s.dispatchEvent(new Event('input', { bubbles: true }));
  return 'ok ' + s.value;
}"""

STATE = """() => {
  const f = [...document.forms].find(x => (x.getAttribute('action') || '').includes('add.php'));
  const s = f ? f.querySelector('select[name=category]') : null;
  return {
    url: location.href,
    formAlive: !!f,
    userAlive: !!document.querySelector('input[name=username]'),
    val: s ? s.value : null,
    txt: s && s.selectedIndex >= 0 ? s.options[s.selectedIndex].text.trim() : null,
    sel2: document.querySelectorAll('.select2-container, .choices, .chosen-container').length
  };
}"""


def log(*a):
    print(*a, flush=True)


async def restore(page):
    await page.goto(FORM_URL, wait_until="domcontentloaded", timeout=60000)
    await page.wait_for_timeout(2000)
    await page.wait_for_selector("input[name=username]", timeout=20000)


async def probe(page, tag: str, script: str) -> dict:
    try:
        r = await page.evaluate(script, CATEGORY)
    except Exception as e:
        r = "EXC " + repr(e)
    log(tag, "RESULT:", r)
    await page.wait_for_timeout(2500)
    st = await page.evaluate(STATE)
    log(tag, "STATE:", json.dumps(st, ensure_ascii=False))
    if not st["userAlive"]:
        try:
            await page.screenshot(path=str(SHOTS / f"cat_{tag}.png"), full_page=True)
        except Exception:
            pass
    return st


async def main() -> int:
    f = LOGS / "last_ws.txt"
    if not f.exists() or not f.read_text(encoding="utf-8").strip():
        log("NET last_ws.txt")
        return 1
    ws = f.read_text(encoding="utf-8").strip()
    SHOTS.mkdir(parents=True, exist_ok=True)
    out = {}

    async with async_playwright() as p:
        b = await p.chromium.connect_over_cdp(ws)
        ctx = b.contexts[0]
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        await page.goto(FORM_URL, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(2500)

        log("CATEGORY:", CATEGORY)
        log("SELECTS:")
        sels = await page.evaluate(SELECTS)
        log(json.dumps(sels, ensure_ascii=False, indent=2))
        out["selects"] = sels

        log("FORM:")
        fd = await page.evaluate(FORM_SEL)
        log(json.dumps(fd, ensure_ascii=False, indent=2)[:3000] if fd else "FORM NE NAJDENA")
        out["form"] = fd
        if fd and fd.get("html"):
            (LOGS / "form_add.html").write_text(fd["html"], encoding="utf-8")

        try:
            await page.screenshot(path=str(SHOTS / "form_raw.png"), full_page=True)
        except Exception:
            pass

        out["A_change"] = await probe(page, "A_change", SET_CHANGE)
        await restore(page)
        out["B_silent"] = await probe(page, "B_silent", SET_SILENT)
        await restore(page)
        out["C_input"] = await probe(page, "C_input", SET_INPUT)

        log("==== ITOG ====")
        for k in ("A_change", "B_silent", "C_input"):
            s = out[k]
            log(k, "-> formAlive=", s["formAlive"], "userAlive=", s["userAlive"],
                "val=", s["val"], "url=", s["url"])

        (LOGS / "cat_probe.json").write_text(
            json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
