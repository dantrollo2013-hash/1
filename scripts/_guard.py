"""Проверка, что на диске свежие modules, а не обрывки прошлых архивов."""
from __future__ import annotations

import sys
from pathlib import Path


def need(module, attr: str, version: int, what: str) -> None:
    got = getattr(module, attr, None)
    if got is None:
        print(f"ОБРЫВОК: в {module.__name__}.py нет {attr}. "
              f"Распакуй архив с заменой ({what}).", file=sys.stderr)
        raise SystemExit(3)
    if isinstance(got, int) and got < version:
        print(f"УСТАРЕЛО: {module.__name__}.py версии {got}, нужна {version}. "
              f"Распакуй архив с заменой ({what}).", file=sys.stderr)
        raise SystemExit(3)


def files(*names: str) -> None:
    root = Path(__file__).resolve().parents[1]
    for n in names:
        p = root / n
        if not p.exists():
            print(f"НЕТ ФАЙЛА: {p}", file=sys.stderr)
            raise SystemExit(3)
