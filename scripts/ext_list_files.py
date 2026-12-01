"""Полный список файлов в data\\vpn_ext — чтобы найти настоящий popup."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "vpn_ext"

for p in sorted(D.rglob("*")):
    if p.is_file():
        print(f"{p.relative_to(D)}\t{p.stat().st_size}")
