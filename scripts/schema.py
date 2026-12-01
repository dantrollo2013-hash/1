"""
Схемы инструментов MCP: какие поля обязательны и какие вообще допустимы.

Запуск: .venv\\Scripts\\python.exe scripts\\schema.py --all
        .venv\\Scripts\\python.exe scripts\\schema.py dolphin_profile_create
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
    tools = sys.argv[1:]
    token, _ = dm.read_token(None)
    if not token:
        print("НЕТ токена")
        return 2
    try:
        async with dm.MCP(token) as cli:
            res = await cli.rpc("tools/list", {})
    except dm.DolphinError as e:
        print("ERROR", e)
        return 1

    got = res.get("tools") or []
    want = [t for t in tools if not t.startswith("--")]
    show_all = "--all" in tools or not want
    for t in got:
        if not show_all and t["name"] not in want:
            continue
        schema = t.get("inputSchema") or {}
        props = schema.get("properties") or {}
        print("\n###", t["name"])
        print(" required:", schema.get("required") or "нет")
        if not props:
            print("  аргументов нет")
        for k, v in props.items():
            extra = []
            if v.get("enum"):
                extra.append(f"enum={v['enum']}")
            if v.get("default") is not None:
                extra.append(f"default={v['default']}")
            print(f"  - {k}: {v.get('type')} {' '.join(extra)}")
            desc = (v.get("description") or "").strip()
            if desc:
                print("  ", desc[:200])
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
