"""Переделывает битые и задвоенные названия в пуле.

  python scripts/fix_titles.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from modules import pool  # noqa: E402


def main() -> int:
    fixed, dups = pool.Pool().rebuild_titles()
    print(json.dumps({"titles_fixed": fixed, "titles_deduped": dups},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
