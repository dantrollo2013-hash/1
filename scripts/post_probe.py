import asyncio, json, re, sys, time, traceback
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
LOGS = ROOT / "logs"
SHOTS = LOGS / "screens"

FORM_URL = "https://all-catalog.ru/tg_add/"
FORM_CSS = "form.channel-fields"
CAT_SEL = "select#channel-category"
AV_SEL = "form.channel-fields input[name=avatar]"
TA_SEL = "form.channel-fields textarea"
AVATAR = DATA / "photos" / "1.png"
BASE = "https://all-catalog.ru"


def cfg_category() -> tuple[str, str]:
    p = ROOT / "config.yaml"
    name, val = "Автомобили", "24"
    if p.exists():
        t = p.read_text(encoding="utf-8", errors="replace")
        m = re.search(r'^\s*category:\s*"?([^"\n]+)"?', t, re.M)
        if m:
            name = m.group(1).strip()
        m2 = re.search(r'^\s*category_value:\s*"?(\d+)"?', t, re.M)
        if m2:
            val = m2.group(1)
    return name, val


CATEGORY, CAT_VALUE = cfg_category()

FIND = r"""
  const F = () => document.querySelector('form.channel-fields')
    || [...document.forms].find(f => (f.getAttribute('action') || '').includes('add.php'));
"""

SET_CAT = r"""(l) => {
  const f = document.querySelector('form.channel-fields');
  if (!f) return 'no form';
  const s = f.querySelector('select#channel-category');
  if (!s) return 'no select';
  const i = [...s.options].findIndex(o => o.text.trim() === l);
  if (i < 0) return 'no option';
  s.selectedIndex = i;
  s.dispatchEvent(new Event('change', { bubbles: true }));
  return 'ok ' + s.value;
}"""

COUNT_FILES = r"""() => {
  const i = document.querySelector('form.channel-fields input[name=avatar]');
  if (!i) return -1;
  return i.files ? i.files.length : 0;
}"""

CSRF_LEN = r"""() => {
  const i = document.querySelector('input[name=_csrf]');
  return i ? i.value.length : 0;
}"""

COUNTERS = r"""() => {
  const t = document.body ? document.body.innerText : '';
  const d = t.match(/СЕГОДНЯ\s*-\s*(\d+)/i);
  const w = t.match(/ВСЕГО\s*-\s*(\d+)/i);
  return { today: d ? +d[1] : null, total: w ? +w[1] : null };
}"""

CONTEXT = r"""(u) => {
  const t = document.body ? document.body.innerText : '';
  const i = t.indexOf(u);
  if (i < 0) return null;
  const a = Math.max(0, i - 500);
  const b = Math.min(t.length, i + 500);
  let el = null;
  for (const e of document.querySelectorAll('body *')) {
    if (e.children.length === 0 && (e.textContent || '').includes(u)) { el = e; break; }
  }
  return {
    window: t.slice(a, b),
    tag: el ? el.tagName : null,
    cls: el ? String(el.className) : null,
    outer: el && el.parentElement ? el.parentElement.outerHTML.slice(0, 2000) : null
  };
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


async def ev(page, expr, arg=None):
    try:
        return await page.evaluate(expr) if arg is None else await page.evaluate(expr, arg)
    except Exception as e:
        log("EVAL ERR:", repr(e))
        return None


async def submit(page, username, title, desc):
    await page.goto(FORM_URL, wait_until="domcontentloaded", timeout=60000)
    await page.wait_for_selector(CAT_SEL, timeout=30000)
    log("CAT SET:", await page.evaluate(SET_CAT, CATEGORY))
    await page.wait_for_timeout(300)

    await page.fill("input[name=username]", username, timeout=30000)
    await page.fill("input[name=title]", title, timeout=30000)
    await page.fill(TA_SEL, desc, timeout=30000)

    for i in range(5):
        if await ev(page, COUNT_FILES) == 1:
            break
        el = await page.query_selector(AV_SEL)
        if el is None:
            await page.wait_for_timeout(600)
            continue
        await el.set_input_files(str(AVATAR), timeout=30000)
        await page.wait_for_timeout(400)

    checks = {
        "files": await ev(page, COUNT_FILES),
        "csrf": await ev(page, CSRF_LEN),
        "cat": await ev(page, "() => { const s = document.querySelector('select#channel-category'); return s ? s.options[s.selectedIndex].text.trim() : ''; }"),
    }
    log("CHECK:", json.dumps(checks, ensure_ascii=True))
    if checks["files"] != 1 or not checks["csrf"] or checks["cat"] != CATEGORY:
        return False

    nav = asyncio.create_task(page.wait_for_url(lambda u: "index.php" in u, timeout=60000))
    await page.click("input#a_card", timeout=30000)
    try:
        await nav
        log("NAV OK:", page.url)
    except Exception as e:
        log("NAV FAIL:", repr(e))
        return False
    await page.wait_for_timeout(2000)
    return True


async def main() -> int:
    ts = str(int(time.time()))
    username = "autotest" + ts[-7:]
    title = "Канал автотеста " + ts
    desc = ("Свежий обзор и разбор новинок автопрома, тест-драйвы и подборки "
            "интересных моделей. Пишем коротко и по делу.")
    log("CATEGORY:", CATEGORY, "(", CAT_VALUE, ")")
    log("USERNAME:", username)

    ws = (LOGS / "last_ws.txt").read_text(encoding="utf-8").strip()
    SHOTS.mkdir(parents=True, exist_ok=True)
    result = {"username": username, "category": CATEGORY}

    async with async_playwright() as p:
        b = await p.chromium.connect_over_cdp(ws)
        ctx = b.contexts[0]
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        page.on("dialog", lambda d: asyncio.ensure_future(d.accept()))

        if not await submit(page, username, title, desc):
            await page.screenshot(path=str(SHOTS / "pp_fail.png"), full_page=True)
            return 3

        (LOGS / "pp_after_submit.html").write_text(await page.content(), encoding="utf-8")
        await page.screenshot(path=str(SHOTS / "pp_after_submit.png"), full_page=True)

        ctx_info = await ev(page, CONTEXT, username)
        log("KONTEXT:", json.dumps(ctx_info, ensure_ascii=False)[:2500] if ctx_info else None)
        result["context"] = ctx_info

        # poisk v kataloge do 3 minut
        targets = [f"{BASE}/tg_category/?c={CAT_VALUE}", f"{BASE}/tg_recent/"]
        found_at = None
        for rnd in range(6):
            for url in targets:
                try:
                    await page.goto(url, wait_until="domcontentloaded", timeout=60000)
                except Exception as e:
                    log("GOTO ERR", url, repr(e))
                    continue
                await page.wait_for_timeout(2000)
                c = await ev(page, COUNTERS)
                f = await ev(page, FOUND, username)
                log(f"RND {rnd} {url} counters={c} found={f}")
                if f and f.get("text"):
                    found_at = url
                    await page.screenshot(path=str(SHOTS / "pp_found.png"), full_page=True)
                    (LOGS / "pp_found.html").write_text(await page.content(), encoding="utf-8")
                    break
            if found_at:
                break
            await page.wait_for_timeout(28000)

        log("FOUND_AT:", found_at)
        result["found_at"] = found_at
        (LOGS / "pp_result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        (LOGS / "last_created.json").write_text(json.dumps({
            "username": username, "title": title, "category": CATEGORY,
            "verdict": "ACCEPTED YES" if found_at else "ACCEPTED NO",
            "found": bool(found_at), "updated": int(time.time()),
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        return 0 if found_at else 4


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except Exception:
        traceback.print_exc()
        sys.exit(11)
