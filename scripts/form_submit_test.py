import asyncio, json, re, sys, time, traceback
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
LOGS = ROOT / "logs"
SHOTS = LOGS / "screens"

FORM_URL = "https://all-catalog.ru/tg_add/"
FORM_CSS = "form.channel-fields"
FORM_ALT = 'form[action*="add.php"]'
CAT_SEL = "select#channel-category"
AV_SEL = "form.channel-fields input[name=avatar]"
TA_SEL = "form.channel-fields textarea"

CATEGORY = (DATA / "categories.txt").read_text(encoding="utf-8").splitlines()[0].strip()
AVATAR = DATA / "photos" / "1.png"

FIND = """
  const F = () => document.querySelector('form.channel-fields')
    || [...document.forms].find(f => (f.getAttribute('action') || '').includes('add.php'));
"""

SET_CAT = """(l) => {
  %s
  const f = F();
  if (!f) return 'no form';
  const s = f.querySelector('select#channel-category') || f.querySelector('select[name=category]');
  if (!s) return 'no select';
  const i = [...s.options].findIndex(o => o.text.trim() === l);
  if (i < 0) return 'no option';
  s.selectedIndex = i;
  s.dispatchEvent(new Event('change', { bubbles: true }));
  return 'ok ' + s.value;
}""" % FIND

GET_CAT = """() => {
  %s
  const f = F();
  if (!f) return '';
  const s = f.querySelector('select#channel-category') || f.querySelector('select[name=category]');
  if (!s || s.selectedIndex < 0) return '';
  const o = s.options[s.selectedIndex];
  return o ? o.text.trim() : '';
}""" % FIND

COUNT_FILES = """() => {
  %s
  const f = F();
  const i = f ? f.querySelector('input[name=avatar]') : null;
  if (!i) return -1;
  return i.files ? i.files.length : 0;
}""" % FIND

CSRF_LEN = """() => {
  %s
  const f = F();
  const i = f ? f.querySelector('input[name=_csrf], input[name=csrf]') : null;
  return i ? i.value.length : 0;
}""" % FIND

MARK = """() => {
  const f = document.querySelector('form.channel-fields');
  if (!f) return 'noform';
  f.setAttribute('data-cb', '1');
  return 'ok';
}"""

MARK_ALIVE = """() => {
  const f = document.querySelector('form.channel-fields');
  return !!(f && f.getAttribute('data-cb') === '1');
}"""

LIST_SCAN = """(args) => {
  const [u, t] = args;
  const bt = document.body ? document.body.innerText : '';
  const up = bt.toUpperCase();
  const anchors = [...document.querySelectorAll('a[href]')];
  const hits = anchors.filter(a => {
    const h = a.getAttribute('href') || '';
    const s = a.textContent || '';
    return (u && (h.includes(u) || s.includes(u))) || (t && s.includes(t));
  });
  const cards = hits.slice(0, 3).map(a => {
    let n = a;
    for (let i = 0; i < 6 && n.parentElement; i += 1) n = n.parentElement;
    return (n.innerText || '').slice(0, 800);
  });
  return {
    url: location.href,
    hasUser: !!u && bt.includes(u),
    hasTitle: !!t && bt.includes(t),
    denied: up.includes('NOT ACCEPTED') || bt.includes('Не принят'),
    bodyHead: bt.slice(0, 1200),
    cards
  };
}"""


def log(*a):
    print(*a, flush=True)


async def ev(page, expr):
    try:
        return await page.evaluate(expr)
    except Exception as e:
        log("EVAL ERR:", repr(e))
        return None


async def find_form(page):
    h = await page.query_selector(FORM_CSS)
    if h is None:
        h = await page.query_selector(FORM_ALT)
    return h


async def dump(page, tag):
    try:
        (LOGS / f"dump_{tag}.html").write_text(await page.content(), encoding="utf-8")
    except Exception:
        pass
    try:
        await page.screenshot(path=str(SHOTS / f"{tag}.png"), full_page=True)
    except Exception:
        pass
    log("DAMP:", tag, "url=", page.url)


async def open_form(page) -> bool:
    await page.goto(FORM_URL, wait_until="domcontentloaded", timeout=60000)
    for _ in range(60):
        if await find_form(page):
            break
        await page.wait_for_timeout(500)
    if not await find_form(page):
        return False
    await page.wait_for_selector(CAT_SEL, timeout=20000)
    await page.wait_for_timeout(400)
    return True


async def cat_now(page) -> str:
    v = await ev(page, GET_CAT)
    return v if isinstance(v, str) else ""


async def apply_category(page) -> str:
    st = ""
    for _ in range(4):
        if "/tg_add" not in page.url:
            await open_form(page)
        try:
            st = await page.evaluate(SET_CAT, CATEGORY)
        except Exception as e:
            st = "exc " + repr(e)
        if st.startswith("ok"):
            break
        await page.wait_for_timeout(1000)
    log("CAT SET:", st)
    await page.wait_for_timeout(400)
    now = await cat_now(page)
    log("CAT NOW:", repr(now))
    return now


async def wait_stable(page) -> bool:
    for i in range(8):
        await ev(page, MARK)
        await page.wait_for_timeout(700)
        if await ev(page, MARK_ALIVE) is True and await page.query_selector(AV_SEL):
            log("FORM STABLE on round", i)
            return True
    log("FORM NE STABILIZIROVALAS")
    return False


async def files_n(page) -> int:
    n = await ev(page, COUNT_FILES)
    return int(n) if isinstance(n, (int, float)) else -1


async def attach_avatar(page) -> bool:
    for attempt in range(1, 6):
        if await files_n(page) == 1:
            return True
        el = await page.query_selector(AV_SEL) or await page.query_selector("input[name=avatar]")
        if el is None:
            await page.wait_for_timeout(800)
            continue
        try:
            await el.set_input_files(str(AVATAR), timeout=30000)
        except Exception as e:
            log("AVATAR", attempt, "set fail", repr(e))
            await page.wait_for_timeout(800)
            continue
        await page.wait_for_timeout(500)
        n = await files_n(page)
        log("AVATAR", attempt, "files =", n)
        if n == 1:
            return True
    return False


def main() -> int:
    ts = str(int(time.time()))
    title = "Test kanal " + ts
    username = "testchan" + ts[-6:]
    desc = "Testovoe opisanie kanala dlya proverki formy, bez botov i VPN-servisov."

    ws_file = LOGS / "last_ws.txt"
    if not ws_file.exists() or not ws_file.read_text(encoding="utf-8").strip():
        log("NET last_ws.txt")
        return 1
    if not AVATAR.exists():
        log("NET avatara:", AVATAR)
        return 1
    ws = ws_file.read_text(encoding="utf-8").strip()
    SHOTS.mkdir(parents=True, exist_ok=True)

    async def run() -> int:
        posts = []
        async with async_playwright() as p:
            b = await p.chromium.connect_over_cdp(ws)
            ctx = b.contexts[0]
            page = ctx.pages[0] if ctx.pages else await ctx.new_page()

            page.on("response", lambda r: posts.append((r.status, r.url, r))
                    if r.request.method == "POST" and "all-catalog.ru" in r.url else None)
            page.on("dialog", lambda d: asyncio.ensure_future(d.accept()))

            if not await open_form(page):
                await dump(page, "fail_open")
                return 6

            if await apply_category(page) != CATEGORY:
                await dump(page, "fail_cat")
                return 2

            if not await wait_stable(page):
                await dump(page, "fail_unstable")
                return 10

            await page.fill("input[name=username]", username, timeout=30000)
            await page.fill("input[name=title]", title, timeout=30000)
            await page.fill(TA_SEL, desc, timeout=30000)
            await page.wait_for_timeout(300)

            if not await attach_avatar(page):
                await dump(page, "fail_avatar")
                return 7

            checks = {
                "username": await ev(page, "() => { const i = document.querySelector('input[name=username]'); return i ? i.value : ''; }"),
                "title": await ev(page, "() => { const i = document.querySelector('input[name=title]'); return i ? i.value : ''; }"),
                "desc_len": await ev(page, "() => { %s const f = F(); const i = f ? f.querySelector('textarea') : null; return i ? i.value.length : 0; }" % FIND),
                "files": await files_n(page),
                "csrf": await ev(page, CSRF_LEN),
                "category": await cat_now(page),
            }
            log("CHECK:", json.dumps(checks, ensure_ascii=True))

            good = (checks["username"] and checks["title"] and (checks["desc_len"] or 0) > 0
                    and checks["files"] == 1 and checks["csrf"]
                    and checks["category"] == CATEGORY)
            if not good:
                await dump(page, "fail_preclick")
                return 3

            await page.screenshot(path=str(SHOTS / "before_submit.png"), full_page=True)

            nav = asyncio.create_task(
                page.wait_for_url(lambda u: "index.php" in u, timeout=60000))
            try:
                await page.click("input#a_card", timeout=30000)
            except Exception as e:
                log("CLICK FAIL:", repr(e))
                await dump(page, "fail_click")
                return 5

            resp = None
            for _ in range(60):
                if posts:
                    resp = posts[-1][2]
                    break
                await page.wait_for_timeout(500)

            body = ""
            if resp is not None:
                try:
                    body = await resp.text()
                except Exception:
                    pass
                log("POST:", resp.status, resp.url)
                log("POST_BODY:", body[:400])

            navigated = False
            try:
                await nav
                navigated = True
                log("NAV OK:", page.url)
            except Exception as e:
                log("NAV FAIL:", repr(e))

            if not navigated:
                m = re.search(r'URL=([^"\'>\s]+)', body, re.I)
                tgt = m.group(1).strip() if m else ""
                log("REFRESH TARGET:", tgt)
                if tgt:
                    url = tgt if tgt.startswith("http") else "https://all-catalog.ru/tg_add/" + tgt.lstrip("/")
                    try:
                        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
                        navigated = True
                    except Exception as e:
                        log("GOTO LIST FAIL:", repr(e))

            await page.wait_for_timeout(2500)
            try:
                await page.wait_for_load_state("networkidle", timeout=15000)
            except Exception:
                pass

            await dump(page, "after_submit")
            scan = await page.evaluate(LIST_SCAN, [username, title]) or {}
            log("SCAN:", json.dumps(scan, ensure_ascii=True)[:2000])

            found = bool(scan.get("hasUser") or scan.get("hasTitle"))
            denied = bool(scan.get("denied"))
            verdict = "ACCEPTED NO" if denied else ("ACCEPTED YES" if found else "ACCEPTED NO")

            log("VERDICT:", verdict)
            log("FOUND_CARD:", found, "DENIED:", denied)
            for c in (scan.get("cards") or [])[:2]:
                log("CARD BLOCK:", c.replace("\n", " | ")[:500])

            (LOGS / "last_created.json").write_text(json.dumps({
                "username": username, "title": title, "category": CATEGORY,
                "url": page.url, "verdict": verdict, "found": found,
                "updated": int(time.time()),
            }, ensure_ascii=False, indent=2), encoding="utf-8")

            (LOGS / "submit_result.json").write_text(json.dumps({
                "verdict": verdict, "status": resp.status if resp else None,
                "body_head": body[:2000], "check": checks, "scan": scan,
                "posts": [(s, u) for s, u, _ in posts[-20:]],
            }, ensure_ascii=False, indent=2), encoding="utf-8")
            return 0 if verdict == "ACCEPTED YES" else 4

    try:
        return asyncio.run(run())
    except Exception:
        traceback.print_exc()
        return 11


if __name__ == "__main__":
    sys.exit(main())
