"""
Прописывает сервер dolphin в конфиг MCP Dolphin, чтобы токен жил
в переменной DOLPHIN_MCP_TOKEN и подхватывался при каждом старте.

Dolphin при инициализации обновляет токен и пишет новый в то же
окружение, поэтому mcp.json остаётся рабочим после перезапуска.

Запуск: .venv\\Scripts\\python.exe scripts\\import_mcp.py [--dst путь]
Требует переменную окружения DOLPHIN_MCP_TOKEN.
"""

import argparse
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "mcp.json"
DEFAULT_DST = Path.home() / ".dolphin" / "mcp.json"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dst", default=str(DEFAULT_DST))
    ns = ap.parse_args()
    dst = Path(ns.dst).expanduser()

    if os.getenv("DOLPHIN_MCP_TOKEN"):
        tok = os.environ["DOLPHIN_MCP_TOKEN"].strip().strip('"')
        print("DOLPHIN_MCP_TOKEN", f"set (len={len(tok)})")
    else:
        print("DOLPHIN_MCP_TOKEN НЕ задана в этом окне")
        print("mcp.json будет ссылаться на пустое значение, пока её не выставят")

    if not SRC.exists():
        print("НЕТ файла", SRC)
        return 1
    try:
        payload = json.loads(SRC.read_text("utf-8"))
    except json.JSONDecodeError as e:
        print("ПЛОХОЙ JSON в mcp.json:", e)
        return 1

    servers = payload.get("mcpServers", {})
    if "dolphin" not in servers:
        print("в mcp.json нет сервера dolphin")
        return 1

    dst.parent.mkdir(parents=True, exist_ok=True)
    merged: dict = {}
    if dst.exists():
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup = dst.with_name(dst.name + f".bak-{stamp}")
        shutil.copy2(dst, backup)
        print("BACKUP", backup)
        try:
            current = json.loads(dst.read_text("utf-8"))
            if isinstance(current, dict):
                merged = current
        except Exception:  # noqa: BLE001
            print("старый конфиг не разобрался, пишу поверх")

    merged.setdefault("mcpServers", {}).update(servers)
    dst.write_text(json.dumps(merged, indent=2, ensure_ascii=False) + "\n", "utf-8")

    print("WRITTEN", dst)
    print("серверы:", ", ".join(sorted(merged.get("mcpServers", {}))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
