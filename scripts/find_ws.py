"""
Ищет CDP-порт запущенного профиля среди локальных слушателей.
Нужен, если профиль стартовал руками и ws_endpoint взять негде.

Запуск: .venv\\Scripts\\python.exe scripts\\find_ws.py
"""

import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WS_FILE = ROOT / "logs" / "last_ws.txt"
SKIP = {28771, 3001, 11434, 8000}
LINE = re.compile(r"(?:127\.0\.0\.1|\[::1\]):(\d+)\s+\S+:\d+\s+LISTENING", re.I)


def ports() -> list[int]:
    out = subprocess.run(
        ["netstat", "-ano"],
        capture_output=True,
        text=True,
        encoding="cp866",
        errors="replace",
    ).stdout
    found = set()
    for line in out.splitlines():
        if "LISTENING" not in line.upper():
            continue
        m = LINE.search(line)
        if m and int(m.group(1)) not in SKIP:
            found.add(int(m.group(1)))
    return sorted(found)


def probe(port: int):
    try:
        with urllib.request.urlopen(
            f"http://127.0.0.1:{port}/json/version", timeout=0.8
        ) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
    except (urllib.error.URLError, OSError, ValueError, TimeoutError):
        return None
    ws = data.get("webSocketDebuggerUrl") or ""
    return (ws, data.get("Browser", "")) if ws.startswith("ws://") else None


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass

    hits = []
    for p in ports():
        got = probe(p)
        if got:
            print("CDP", p, got[1][:40])
            hits.append(got[0])
    if not hits:
        print("CDP НЕ НАЙДЕН — профиль запущен?")
        return 1
    WS_FILE.parent.mkdir(parents=True, exist_ok=True)
    WS_FILE.write_text(hits[-1] + "\n", "utf-8")
    print("WS", hits[-1])
    return 0


if __name__ == "__main__":
    sys.exit(main())
