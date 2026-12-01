import asyncio, json, re, sys, time, traceback
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
LOGS = ROOT / "logs"
SHOTS = LOGS / "screens"

FORM_URL = "https://all-catalog.ru/tg_add/"
BASE = "https://all-catalog.ru"
CAT_SEL = "select#channel-category"
AV_SEL = "form.channel-fields input[name=avatar]"
TA_SEL = "form.channel-fields textarea"

LINK = sys.argv[1] if len(sys.argv) > 1 else "https://t.me/+DoBcMR-skIRlNWMy"
CATEGORY = sys.argv[2] if len(sys.argv) > 2 else "Для взрослых (18+)"
CAT_VALUE = "7"
TITLE = "Слив шкур " + str(int(time.time()))[-4:]
DESC = "настоящий слив шкур, а также русской домашки, переходи и подписывайся"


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

MSG = r"""() => {
  const out = { red: [], green: [], lines: [] };
  for (const e of document.querySelectorAll('[style*=red],[style*=green],.error,.alert,.success,.notice')) {
    const t = (e.innerText || '').trim();
    if (!t) continue;
    const c = (e.getAttribute('style') || '') + ' ' + e.className;
    (c.includes('red') || c.includes('error') ? out.red : out.green).push(t.slice(0, 400));
  }
  const t = document.body ? document.body.innerText : '';
  const m = t.match(/[^\n]*(подписчик|недоступ|не найден|не принят|уже добавлен|оплат|принят|проверк|модерац)[^\n]*/gi);
  out.lines = (m || []).slice(0, 12);
  return out;
}"""

COUNTERS = r"""() => {
  const t = document.body ? document.body.innerText : '';
  const d = t.match(/СЕГОДНЯ\s*-\s*(\d+)/i);
  const w = t.match(/ВСЕГО\s*-\s*(\d+)/i);
  return { today: d ? +d[1] : null, total: w ? +w[1] : null };
}"""


HREF_OK = r"""() => {
  return [...document.querySelectorAll('a[href]')]
    .map(a => a.getAttribute('href') || '')
    .filter(h => h.includes('pay') || h.includes('oplat') || h.includes('tg_add'))
    .slice(0, 10);
}"""

FIELDS = r"""() => [...document.querySelectorAll('form.channel-fields input, form.channel-fields textarea')]
  .map(e => ({ name: e.name || '', type: e.type || '', tag: e.tagName }))"""


def log(*a):
    print(*a, flush=True)


async def ev(page, expr):
    try:
        return await page.evaluate(expr)
    except Exception as e:
        log("EVAL ERR:", repr(e))
        return None


async def shot(page, name, timeout=12000):
    try:
        await page.screenshot(path=str(SHOTS / f"{name}.png"), full_page=True, timeout=timeout)
        return True
    except Exception as e:
        log("SHOT FAIL", name, repr(e))
        try:
            await page.screenshot(path=str(SHOTS / f"{name}_vp.png"), timeout=timeout)
            return True
        except Exception:
            return False


async def main() -> int:
    ws = (LOGS / "last_ws.txt").read_text(encoding="utf-8").strip()
    SHOTS.mkdir(parents=True, exist_ok=True)
    log("LINK:", LINK)
    log("TITLE:", TITLE)
    log("CAT:", CATEGORY, CAT_VALUE)
    res = {"link": LINK, "title": TITLE}

    async with async_playwright() as p:
        b = await p.chromium.connect_over_cdp(ws)
        ctx = b.contexts[0]
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        posts = []
        page.on("response", lambda r: posts.append((r.status, r.url))
                if r.request.method == "POST" and "add.php" in r.url else None)
        page.on("dialog", lambda d: asyncio.ensure_future(d.accept()))

        await page.goto(FORM_URL, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_selector(CAT_SEL, timeout=30000)
        log("FIELDS:", json.dumps(await ev(page, FIELDS), ensure_ascii=False))
        log("CAT:", await page.evaluate(SET_CAT, CATEGORY))
        await page.wait_for_timeout(300)

        await page.fill("input[name=username]", LINK, timeout=30000)
        await page.fill("input[name=title]", TITLE, timeout=30000)
        await page.fill(TA_SEL, DESC, timeout=30000)
        await page.wait_for_timeout(300)

        photos = sorted([x for x in (DATA / "photos").iterdir()
                         if x.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}])
        log("FOTO v papke:", len(photos))
        if photos:
            for _ in range(5):
                el = await page.query_selector(AV_SEL)
                if el is None:
                    break
                await el.set_input_files(str(photos[0]), timeout=30000)
                await page.wait_for_timeout(400)
                n = await ev(page, "() => { const i = document.querySelector('input[name=avatar]'); return i && i.files ? i.files.length : 0; }")
                if n == 1:
                    break

        files = await ev(page, "() => { const i = document.querySelector('input[name=avatar]'); return i && i.files ? i.files.length : 0; }")
        csrf = await ev(page, "() => { const i = document.querySelector('input[name=_csrf]'); return i ? i.value.length : 0; }")
        cat = await ev(page, "() => { const s = document.querySelector('select#channel-category'); return s ? s.options[s.selectedIndex].text.trim() : ''; }")
        log("CHECK:", json.dumps({"files": files, "csrf": csrf, "cat": cat}, ensure_ascii=True))
        res["check"] = {"files": files, "csrf": csrf, "cat": cat}

        if files != 1 or not csrf or cat != CATEGORY:
            await shot(page, "rt_precheck")
            return 3

        await shot(page, "rt_before")

        nav = asyncio.create_task(page.wait_for_url(lambda u: "index.php" in u, timeout=60000))
        try:
            await page.click("input#a_card", timeout=30000)
        except Exception as e:
            log("CLICK FAIL:", repr(e))
            return 5
        try:
            await nav
            log("NAV OK:", page.url)
        except Exception as e:
            log("NAV FAIL:", repr(e))

        await page.wait_for_timeout(2000)
        m = await ev(page, MSG)
        log("SOOBSHENIYA:", json.dumps(m, ensure_ascii=False))
        res["messages"] = m
        res["hrefs"] = await ev(page, HREF_OK)
        log("HREFS:", res["hrefs"])
        await shot(page, "rt_after")
        try:
            (LOGS / "rt_after.txt").write_text(
                await page.evaluate("() => document.body.innerText") or "", encoding="utf-8")
        except Exception:
            pass

        found_at, counters = None, None
        for rnd in range(8):
            for url in (f"{BASE}/tg_category/?c={CAT_VALUE}", f"{BASE}/tg_recent/"):
                try:
                    await page.goto(url, wait_until="domcontentloaded", timeout=60000)
                except Exception as e:
                    log("GOTO ERR", repr(e))
                    continue
                await page.wait_for_timeout(1500)
                c = await ev(page, COUNTERS)
                counters = c
                txt = await page.evaluate("() => document.body.innerText") or ""
                hit = TITLE in txt or "DoBcMR" in txt
                log(f"RND {rnd} {url} {json.dumps(c)} hit={hit}")
                if hit:
                    found_at = url
                    await shot(page, "rt_found")
                    break
            if found_at:
                break
            await page.wait_for_timeout(30000)

        log("FOUND_AT:", found_at, "COUNTERS:", counters)
        res.update({"found_at": found_at, "counters": counters, "posts": posts[-10:]})
        (LOGS / "rt_result.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        (LOGS / "last_created.json").write_text(json.dumps({
            "link": LINK, "title": TITLE, "category": CATEGORY,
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
