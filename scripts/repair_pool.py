"""Лечение пула: штампы, бан-теги, повторы тегов, названия.

  python scripts/repair_pool.py
  python scripts/repair_pool.py --check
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

_guard.need(pool, "POOL_VERSION", 3, "scripts/repair_pool.py")
_guard.need(gen, "stuffing_of", 0, "scripts/repair_pool.py")
_guard.files("data/tags_ban.txt", "data/keys.txt")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()

    p = pool.Pool()
    if a.check:
        r = p.check()
        print(json.dumps({
            "no_stuffing": len(r["no_stuffing"]),
            "dup_tags": len(r["dup_tags"]),
            "titles": len(r["titles"]),
            "dup_titles": len(r["dup_titles"]),
            "banned": len(r["banned"]),
        }, ensure_ascii=False))
        return 0

    print(json.dumps(p.repair_cards(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
