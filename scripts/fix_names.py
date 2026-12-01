"""
Убирает обёртку <untrusted> перед фильтрами по имени профиля.
Проверка: сколько профилей реально на сервере и как они названы.

Запуск: .venv\\Scripts\\python.exe scripts\\fix_names.py [--delete-old]
"""

import asyncio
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
            items = await dm.list_profiles(cli)
            print("ВСЕГО", len(items))
            for i in items:
                raw = str(i.get("name", ""))
                clean = dm.clean_name(raw)
                mark = "OK" if clean.startswith("cat-") else "-"
                print(" ", i.get("id"), mark, clean[:50])
            if "--delete-old" in sys.argv:
                keep = max(
                    (int(i["id"]) for i in items if dm.clean_name(i.get("name"))), 
                    default=0,
                )
                for i in items:
                    pid = int(i["id"])
                    if pid == keep:
                        continue
                    print(" удаляю", pid, dm.clean_name(i.get("name", "")))
                    try:
                        await dm.delete_profile(cli, pid)
                    except dm.DolphinError as e:
                        print("  пропуск:", str(e)[:150])
    except dm.DolphinError as e:
        print("ERROR", e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
