"""Снимок счётчиков СЕГОДНЯ/ВСЕГО с /tg_recent/ — база для прогрева и отката.

  python scripts/counters.py --save logs/counters_before.json
  python scripts/counters.py --prev
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from modules import robots  # noqa: E402

# Пары «цифра/цифра» на странице идут в разметке карточек (подписчики/что-то),
# поэтому берём не первую, а самую правдоподобную пару внизу страницы.
PAIR = re.compile(r">\s*(\d[\d\s\u00a0]*)\s*/\s*(\d[\d\s\u00a0]*)\s*<")


def _num(s: str) -> int:
    return int(re.sub(r"\D", "", s)) or 0


def snapshot() -> dict:
    with robots.Robot() as rb:
        html = rb.get("/tg_recent/").text
    pairs = [(_num(a), _num(b)) for a, b in PAIR.findall(html)]
    pairs = [(a, b) for a, b in pairs if b >= a]
    if not pairs:
        return {"today": None, "total": None, "candidates": []}
    today, total = min(pairs, key=lambda p: (p[1] - p[0], p[0]))
    uniq = sorted({p for p in pairs}, reverse=True)[:5]
    return {"today": today, "total": total, "candidates": uniq}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--save", default=None)
    ap.add_argument("--prev", action="store_true")
    a = ap.parse_args()

    snap = snapshot()
    print(json.dumps(snap, ensure_ascii=False))

    if a.save:
        p = Path(a.save)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(snap, ensure_ascii=False, indent=2), "utf-8")
        print(f"сохранено: {p}")

    if a.prev:
        p = ROOT / "logs" / "counters_before.json"
        if not p.exists():
            print("нет logs/counters_before.json", file=sys.stderr)
            return 3
        before = json.loads(p.read_text("utf-8"))
        if None in (before.get("total"), snap.get("total")):
            print("в снимке нет числа, разметка не распознана", file=sys.stderr)
            return 4
        d_today = (snap["today"] or 0) - (before["today"] or 0)
        d_total = snap["total"] - before["total"]
        print(json.dumps({"delta_today": d_today, "delta_total": d_total}, ensure_ascii=False))
        return 0 if d_total > 0 else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
