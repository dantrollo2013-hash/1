"""Проверка пула. Фатал: нет штампов, дубли тегов и названий, бан-теги.

  python scripts/check_pool.py --sample 2
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import _guard  # noqa: E402
from modules import gen, pool  # noqa: E402

_guard.need(pool, "POOL_VERSION", 3, "scripts/check_pool.py")
_guard.need(gen, "stuffing_of", 0, "scripts/check_pool.py")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=None)
    ap.add_argument("--sim-body", type=float, default=gen.SIM_BODY)
    ap.add_argument("--sample", type=int, default=0)
    ap.add_argument("--max-pairs", type=int, default=5)
    a = ap.parse_args()

    p = pool.Pool(a.db)
    r = p.check(a.sim_body)
    st = p.stats()

    print(json.dumps({
        "cards": st["total"],
        "free": st["free"],
        "pairs_body_over": len(r["pairs_body"]),
        "worst_body": r["pairs_body"][:5],
        "cards_without_stuffing": len(r["no_stuffing"]),
        "cards_dup_tags": len(r["dup_tags"]),
        "dup_tags_sample": r["dup_tags"][:5],
        "titles_broken": len(r["titles"]),
        "dup_title_pairs": len(r["dup_titles"]),
        "banned_cards": len(r["banned"]),
        "by_key": st["by_key"],
    }, ensure_ascii=False, indent=2))

    if a.sample and st["total"]:
        with p._conn() as c:
            rows = c.execute(
                "SELECT key, title, description FROM items ORDER BY RANDOM() LIMIT ?",
                (a.sample,)).fetchall()
        for row in rows:
            d = row["description"]
            print("-" * 60)
            print(f"[{row['key']}] {row['title']}")
            print(gen.body_of(d))
            print(gen.stuffing_of(d)[:200])
            print(f"теги: {len(gen.tags_of(d))}, повторов: {len(gen.dup_tags(d))}")

    if st["total"] == 0:
        print("ПУЛ ПУСТ: сначала seed_pool", file=sys.stderr)
        return 2

    fatal = bool(r["bad"] or r["banned"] or r["titles"]
                 or r["dup_titles"] or r["dup_tags"] or r["no_stuffing"])
    return 1 if fatal else 0


if __name__ == "__main__":
    raise SystemExit(main())
