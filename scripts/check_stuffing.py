"""Проверка, что в пуле есть штампованная строка и она содержит свой ключ.

  python scripts/check_stuffing.py
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from modules import gen, pool  # noqa: E402


def main() -> int:
    p = pool.Pool()
    with p._conn() as c:
        rows = c.execute("SELECT id, key, description FROM items").fetchall()
    if not rows:
        print("ПУЛ ПУСТ", file=sys.stderr)
        return 2

    no_line = 0
    no_key = 0
    short = 0
    lens: Counter[int] = Counter()
    for r in rows:
        stuff = gen.stuffing_of(r["description"])
        words = stuff.split()
        if not stuff:
            no_line += 1
            continue
        lens[len(words)] += 1
        if r["key"].lower() not in stuff.lower():
            no_key += 1
        if len(words) < gen.STUFF_MIN:
            short += 1

    out = {
        "cards": len(rows),
        "without_stuffing": no_line,
        "stuffing_without_key": no_key,
        "stuffing_too_short": short,
        "stuff_len_min": gen.STUFF_MIN,
        "stuff_len_common": sorted(lens.items())[:10],
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 3 if (no_line or no_key or short) else 0


if __name__ == "__main__":
    raise SystemExit(main())
