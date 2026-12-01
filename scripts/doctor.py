"""Показывает, какие модули и данные реально лежат на диске.

  python scripts/doctor.py
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

EXPECT = {
    "modules/gen.py": ["stuffing_of", "STUFF_MIN", "make_title"],
    "modules/pool.py": ["POOL_VERSION", "repair_cards"],
    "modules/robots.py": ["UA"],
    "data/tags_ban.txt": [],
    "data/keys.txt": [],
}


def main() -> int:
    bad = 0
    for rel, needles in EXPECT.items():
        p = ROOT / rel
        if not p.exists():
            print(f"НЕТ      {rel}")
            bad += 1
            continue
        text = p.read_text("utf-8", errors="ignore")
        miss = [n for n in needles if n not in text]
        h = hashlib.sha1(text.encode("utf-8", "ignore")).hexdigest()[:8]
        if miss:
            print(f"СТАРЫЙ   {rel}  нет: {','.join(miss)}  sha1={h}")
            bad += 1
        else:
            print(f"ok       {rel}  sha1={h}")
    print("ИТОГ:", "все файлы свежие" if not bad else f"проблемных {bad}")
    return 0 if not bad else 3


if __name__ == "__main__":
    raise SystemExit(main())
