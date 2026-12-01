"""
Перевод профиля бота с 1clickVPN на бесплатный VeePN.

Инструменты и поля взяты из tools/list:
  dolphin_extensions_delete      ids[], confirm
  dolphin_extension_add          url, main_website[], client_request_id
  dolphin_profile_extensions_add profile_id, urls[]
  dolphin_profile_extensions_list profile_id

Два прокси-расширения конфликтуют за chrome.proxy, поэтому 1click
удаляется из библиотеки, а профиль создаётся заново.

Запуск: .venv\\Scripts\\python.exe scripts\\setup_veepn.py --token "dmcp_..."
"""

import argparse
import asyncio
import json
import subprocess
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import dolphin_mcp as dm  # noqa: E402

VEEPN = (
    "https://chromewebstore.google.com/detail/"
    "majdfhpaihoncoakbjgbdhglocklcgno"
)
ONE_CLICK = "fcfhplploccackoneaefokcmbjfbkenj"
STEPS = 7


async def vpn_library(cli: dm.MCP) -> list[dict]:
    r = await cli.call("dolphin_extensions_list", {"query": "vpn", "limit": 50})
    return [i for i in r.get("items") or [] if isinstance(i, dict)]


async def drop_one_click(cli: dm.MCP, item: dict) -> bool:
    lib_id = item.get("id")
    for args in (
        {"ids": [lib_id], "confirm": True},
        {"ids": [str(lib_id)], "confirm": True},
        {"ids": [lib_id]},
    ):
        try:
            r = await cli.call("dolphin_extensions_delete", args)
            print("  удалено:", json.dumps(r, ensure_ascii=False)[:140])
            return True
        except dm.DolphinError as e:
            print("  не вышло:", str(e)[:120])
    return False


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
            print("\n[1/%d] библиотека" % STEPS)
            items = await vpn_library(cli)
            for i in items:
                print(
                    " ",
                    i.get("id"),
                    i.get("main_website"),
                    dm.clean_name(i.get("name", ""))[:50],
                )
            if not items:
                print(" библиотека пуста")

            print("\n[2/%d] снятие 1click" % STEPS)
            victims = [
                i
                for i in items
                if ONE_CLICK in str(i.get("extension_id") or "")
                or ONE_CLICK in str(i.get("url") or "")
                or "1click" in dm.clean_name(i.get("name", "")).lower()
            ]
            for v in victims:
                print(" удаляю id", v.get("id"))
                if not await drop_one_click(cli, v):
                    print(" 1click остался в библиотеке")
            if not victims:
                print(" 1click в библиотеке нет")

            print("\n[3/%d] VeePN в библиотеку" % STEPS)
            left = await vpn_library(cli)
            have = [i for i in left if "majdfhpai" in str(i)]
            if have:
                print(
                    " уже есть, id",
                    have[0].get("id"),
                    have[0].get("main_website"),
                )
                lib_id = have[0].get("id")
            else:
                r = await cli.call(
                    "dolphin_extension_add",
                    {
                        "url": VEEPN,
                        "main_website": ["all"],
                        "client_request_id": f"cat-vee-{uuid.uuid4().hex[:10]}",
                        "confirm": True,
                    },
                )
                ext = (r.get("structuredContent") or r).get("extension") or {}
                lib_id = ext.get("id")
                print(" добавлено, id", lib_id, "тег", ext.get("main_website"))

            print("\n[4/%d] старые профили бота" % STEPS)
            try:
                profiles = await dm.list_profiles(cli)
            except dm.DolphinError as e:
                print(" список недоступен:", str(e)[:150])
                profiles = []
            for p in profiles:
                print(" есть", p.get("id"), dm.clean_name(p.get("name", "")))
            old = [x for x in profiles if str(x.get("name", "")).startswith("cat-")]
            for p in old:
                pid = p.get("id")
                print(" удаляю", pid)
                try:
                    await dm.delete_profile(cli, pid)
                except dm.DolphinError as e:
                    print("  пропуск:", str(e)[:160])

            print("\n[5/%d] новый профиль" % STEPS)
            try:
                pid = await dm.create_profile(cli, f"cat-{int(dm.time.time())}")
            except dm.DolphinError as e:
                print(" ошибка:", str(e)[:300])
                return 1
            print(" profile_id", pid)

            print("\n[6/%d] привязка VeePN к профилю" % STEPS)
            try:
                r = await cli.call(
                    "dolphin_profile_extensions_add",
                    {"profile_id": pid, "urls": [VEEPN]},
                )
                print(" ok", json.dumps(r, ensure_ascii=False)[:220])
            except dm.DolphinError as e:
                print(" не привязал:", str(e)[:200])

            print("\n[7/%d] старт и дамп" % STEPS)
            try:
                ws = await dm.start_profile(cli, pid)
            except dm.DolphinError as e:
                print(" старт упал:", str(e)[:300])
                return 1
            print(" ws", ws)

            try:
                lst = await cli.call(
                    "dolphin_profile_extensions_list", {"profile_id": pid}
                )
                print(" в профиле:", json.dumps(lst, ensure_ascii=False)[:260])
            except dm.DolphinError as e:
                print(" список расширений профиля:", str(e)[:140])

            print("\n--- дамп попапа ---")
            p = subprocess.run(
                [sys.executable, str(HERE / "veepn_free.py"), "--dump"],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            print((p.stdout or "") + (p.stderr or ""))
    except dm.Unauthorized as e:
        print("UNAUTHORIZED", e)
        return 2
    except dm.DolphinError as e:
        print("ERROR", e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
