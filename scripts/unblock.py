"""
Цепочка разблокировки 1clickVPN по реальным схемам MCP.

profile_create: platform + client_request_id (обязательны), имя — через
profile_update. extensions_add: массив urls. operation_id — строка.
"""

import argparse
import asyncio
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import dolphin_mcp as dm  # noqa: E402

OLD_ID = 907139328
TOTAL = 9


def step(n: int, text: str) -> None:
    print(f"\n[{n}/{TOTAL}] {text}")


def sub(script: str, *args: str) -> str:
    p = subprocess.run(
        [sys.executable, str(HERE / script), *args],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return (p.stdout or "") + (p.stderr or "")


async def tagged(cli: dm.MCP) -> list[dict]:
    r = await cli.call("dolphin_extensions_list", {"query": "1click"})
    out = []
    for i in r.get("items") or []:
        tag = i.get("main_website") or i.get("mainWebsite") or []
        if "all" in tag:
            out.append(i)
    return out


async def main() -> int:
    dm.console_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--token")
    ns = ap.parse_args()

    token, src = dm.read_token(ns.token)
    if not token:
        print("НЕТ токена")
        return 2
    print("TOKEN", dm.mask(token), "из", src)

    try:
        async with dm.MCP(token) as cli:
            step(1, "whoami")
            r = await cli.call("dolphin_whoami")
            data = r.get("structuredContent") or r
            print(" role:", (data.get("user") or {}).get("role"))

            step(2, "mcp.json")
            print(sub("import_mcp.py").strip())

            step(3, "расширение в библиотеке")
            have = await tagged(cli)
            if have:
                print(
                    " уже есть, id",
                    have[0].get("id"),
                    "тег",
                    have[0].get("main_website"),
                )
            else:
                r = await cli.call(
                    "dolphin_extension_add",
                    {"url": dm.EXT_URL, "main_website": ["all"]},
                )
                ext = (r.get("structuredContent") or r).get("extension") or {}
                print(" добавлено, id", ext.get("id"), "тег", ext.get("main_website"))
                have = await tagged(cli)
            if not have:
                print(" ! тег all не подтвердился")

            step(4, "удаление старых cat- профилей")
            try:
                items = await dm.list_profiles(cli)
            except dm.DolphinError as e:
                print(" список недоступен:", str(e)[:160])
                items = []
            targets = [
                i
                for i in items
                if i.get("id") == OLD_ID
                or str(i.get("name", "")).startswith("cat-")
            ]
            for t in targets:
                print(" удаляю", t.get("id"), dm.clean_name(t.get("name", "")))
                try:
                    await dm.delete_profile(cli, t.get("id"))
                except dm.DolphinError as e:
                    print("  пропуск:", str(e)[:200])
            if not targets:
                print(" чистить нечего")

            step(5, "новый профиль")
            try:
                pid = await dm.create_profile(cli, f"cat-{int(dm.time.time())}")
            except dm.DolphinError as e:
                print(" ошибка:", str(e)[:300])
                return 1
            print(" profile_id", pid)

            step(6, "привязка расширения к профилю")
            try:
                await dm.attach_extension(cli, pid)
            except dm.DolphinError as e:
                print(" не привязал:", str(e)[:250])

            step(7, "старт профиля")
            try:
                ws = await dm.start_profile(cli, pid)
            except dm.DolphinError as e:
                print(" ошибка:", str(e)[:300])
                return 1
            print(" ws", ws)

            step(8, "тест расширения в браузере")
            out = sub("ws_test.py", ws)
            print(out.strip())

            step(9, "проверка результата")
            if "EXT_LOADED YES" in out:
                print(" РАСШИРЕНИЕ ЗАГРУЖЕНО")
                return 0
            print(" EXT_LOADED NO, прямая загрузка из data\\vpn_ext")
            print(sub("ext_load_unpacked.py", ws).strip())
            out = sub("ws_test.py", ws)
            print(out.strip())
            if "EXT_LOADED YES" in out:
                print(" ЗАГРУЖЕНО через Extensions.loadUnpacked")
                return 0
            print(" НЕ ЗАГРУЖЕНО: расширенные права агента и перелогин")
            return 1
    except dm.Unauthorized as e:
        print("UNAUTHORIZED", e)
        return 2
    except dm.DolphinError as e:
        print("ERROR", e)
        return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
