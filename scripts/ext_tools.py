"""
Какие вообще есть инструменты для расширений и какие у них поля.

Запуск: .venv\\Scripts\\python.exe scripts\\ext_tools.py
"""

import asyncio
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import dolphin_mcp as dm  # noqa: E402


async def main() -> int:
    dm.console_utf8()
    token, _ = dm.read_token(None)
    if not token:
        print("НЕТ токена")
        return 2
    try:
        async with dm.MCP(token) as cli:
            for name, schema in sorted((await dm.schemas(cli)).items()):
                if "extens" not in name.lower():
                    continue
                props = schema.get("properties") or {}
                print("\n###", name)
                print(" required:", schema.get("required") or "нет")
                print(" args:", ", ".join(props) or "нет")
                for k, v in props.items():
                    print(f"  - {k}: {v.get('type')}")
    except dm.DolphinError as e:
        print("ERROR", e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
