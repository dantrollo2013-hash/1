"""Аудит запрещённых тегов. На пустом пуле честно падает с кодом 2.

  python scripts/tags_audit.py           # отчёт
  python scripts/tags_audit.py --strip   # вычистить
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from modules import gen, pool  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strip", action="store_true")
    ap.add_argument("--db", default=None)
    a = ap.parse_args()

    p = pool.Pool(a.db)
    with p._conn() as c:
        n = c.execute("SELECT COUNT(*) t FROM items").fetchone()["t"]
    if n == 0:
        print(json.dumps({"cards": 0, "ban_file": str(Path(p.path).parent / "tags_ban.txt")},
                         ensure_ascii=False, indent=2))
        print("ПУЛ ПУСТ: аудит ничего не значит, сначала seed_pool", file=sys.stderr)
        return 2

    if a.strip:
        touched, removed = p.strip_banned_tags()
        print(json.dumps({"stripped_cards": touched, "removed_tags": removed},
                         ensure_ascii=False))

    with p._conn() as c:
        rows = c.execute("SELECT id, description FROM items").fetchall()
    counts: Counter[str] = Counter()
    bad_cards = 0
    for r in rows:
        bad = gen.bad_tags(r["description"])
        if bad:
            bad_cards += 1
            counts.update(bad)
    print(json.dumps({
        "cards": len(rows),
        "cards_with_banned": bad_cards,
        "top_banned": counts.most_common(20),
        "ban_file": str(Path(p.path).parent / "tags_ban.txt"),
    }, ensure_ascii=False, indent=2))
    return 1 if bad_cards else 0


if __name__ == "__main__":
    raise SystemExit(main())
