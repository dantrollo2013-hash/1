"""Наполнение пула. Запуск из корня проекта.

  python scripts/seed_pool.py --pure --per-key 60
  python scripts/seed_pool.py --pure --only-key "слив шкур" --per-key 5
  python scripts/seed_pool.py --check
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from modules import gen, pool  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-key", type=int, default=60)
    ap.add_argument("--bulk", type=int, default=0)
    ap.add_argument("--only-key", default=None)
    ap.add_argument("--pure", action="store_true")
    ap.add_argument("--model", action="store_true")
    ap.add_argument("--sim-body", type=float, default=gen.SIM_BODY)
    ap.add_argument("--sim-title", type=float, default=gen.SIM_TITLE)
    ap.add_argument("--attempts", type=int, default=30)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--db", default=None)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--reset", action="store_true")
    a = ap.parse_args()

    p = pool.Pool(a.db)

    if a.reset:
        with p._conn() as c:
            c.execute("DELETE FROM items")
        print("pool cleared")

    if a.check:
        r = p.check(a.sim_body)
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return 1 if (r["pairs_body"] or r["bad"] or r["banned"]) else 0

    if a.stats:
        print(json.dumps(p.stats(), ensure_ascii=False, indent=2))
        return 0

    if a.bulk:
        per, only = max(1, a.bulk // len(gen.keys())), None
    else:
        per, only = a.per_key, a.only_key

    use_model = a.model and not a.pure
    rep = p.bulk_fill(per, use_model=use_model,
                      body_limit=a.sim_body, title_limit=a.sim_title,
                      attempts_per_item=a.attempts, seed=a.seed,
                      batch="seed", only_key=only)
    out = {
        "mode": "model" if use_model else "pure",
        "per_key": per,
        "only_key": only,
        "accepted": rep.accepted,
        "rejected_body": rep.rejected_body,
        "rejected_title": rep.rejected_title,
        "rejected_validate": rep.rejected_validate,
        "attempts": rep.attempts,
        "stats": p.stats(),
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    if rep.attempts and rep.accepted < per * 0.5:
        print("НИЗКИЙ ВЫХОД: смотри rejected_validate, чаще всего это banned:*",
              file=sys.stderr)
    return 0 if rep.accepted else 2


if __name__ == "__main__":
    raise SystemExit(main())
