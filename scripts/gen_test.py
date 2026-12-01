from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from modules import gen  # noqa: E402


def main() -> int:
    rng = random.Random(11)
    keys = gen.keys()
    titles: list[str] = []
    bad = 0
    for i in range(1, 7):
        key = keys[(i - 1) % len(keys)]
        p = gen.pure_pair(rng, key, i)
        stuff = gen.stuffing_of(p.description)
        tt = gen.title_text(p.title).lower()
        issues = gen.validate(p.description, key, p.title)
        bad += bool(issues)
        titles.append(tt)
        tags = gen.tags_of(p.description)
        print(json.dumps({
            "n": i, "key": key, "title": p.title, "title_len": len(p.title),
            "total": len(p.description), "tags": len(tags),
            "dup_tags": len(gen.dup_tags(p.description)),
            "stuff_len": len(stuff.split()), "stuff_has_key": key.lower() in stuff.lower(),
            "issues": issues,
        }, ensure_ascii=False))
        print(gen.body_of(p.description))
        print(stuff[:160])
        print()
    print("DUP_TITLES:", len(titles) - len(set(titles)))
    print("BAD:", bad)
    print("GOTOVO")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
