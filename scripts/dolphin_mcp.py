"""
Мини-клиент MCP Dolphin Anty (http://127.0.0.1:28771/mcp).

Токен dmcp_ ищется по цепочке:
  1. --token  2. DT  3. data\\dmcp.token  4. DOLPHIN_MCP_TOKEN

Имена инструментов и их поля читаются из tools/list, а не угадываются:
см. schemas(), find_tool(), call_auto().
"""

import argparse
import asyncio
import ctypes
import json
import os
import re
import sys
import time
import uuid
from pathlib import Path

import aiohttp

ROOT = Path(__file__).resolve().parents[1]
TOKEN_FILE = ROOT / "data" / "dmcp.token"
LOG_DIR = ROOT / "logs"
WS_FILE = LOG_DIR / "last_ws.txt"
PROFILE_FILE = LOG_DIR / "last_profile.txt"
BASE_URL = os.getenv("DOLPHIN_MCP_URL", "http://127.0.0.1:28771/mcp")

JUNK = "\"'`\u00ab\u00bb\u201c\u201d\u2018\u2019\u00a0\ufeff \t\r\n"
EXT_URL = (
    "https://chromewebstore.google.com/detail/"
    "fcfhplploccackoneaefokcmbjfbkenj"
)
INT_KEYS = {"profile_id", "extension_id", "library_id", "folder_id"}

PROTO = {
    "protocolVersion": "2024-11-05",
    "capabilities": {},
    "clientInfo": {"name": "catalog-bot", "version": "0.6"},
}


class DolphinError(RuntimeError):
    pass


class Unauthorized(DolphinError):
    pass


def console_utf8() -> None:
    try:
        k = ctypes.windll.kernel32
        k.SetConsoleOutputCP(65001)
        k.SetConsoleCP(65001)
    except Exception:  # noqa: BLE001
        pass
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass


def normalize_token(raw: str) -> str:
    return re.sub(r"\s+", "", raw.strip(JUNK))


def read_token(explicit: str | None = None) -> tuple[str, str]:
    if explicit:
        raw, src = explicit, "--token"
    elif os.getenv("DT"):
        raw, src = os.environ["DT"], "env DT"
    elif TOKEN_FILE.exists():
        raw, src = TOKEN_FILE.read_text("utf-8"), "file"
    elif os.getenv("DOLPHIN_MCP_TOKEN"):
        raw, src = os.environ["DOLPHIN_MCP_TOKEN"], "env DOLPHIN_MCP_TOKEN"
    else:
        raw, src = "", "нет"

    tok = normalize_token(raw)
    if tok and src in {"--token", "env DT"}:
        old = TOKEN_FILE.read_text("utf-8").strip() if TOKEN_FILE.exists() else ""
        if old != tok:
            TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
            TOKEN_FILE.write_text(tok + "\n", "utf-8")
            src += " (в файл)"
    return tok, src


def mask(tok: str) -> str:
    if len(tok) < 12:
        return f"{tok[:3]}… (len={len(tok)})"
    return f"{tok[:6]}…{tok[-4:]} (len={len(tok)})"


def clean_name(raw: str) -> str:
    return re.sub(r"</?untrusted>", "", str(raw)).strip()


def frames(body: str) -> list[dict]:
    chunks: list[str] = []
    for line in body.splitlines():
        line = line.strip()
        if not line or line.startswith(":"):
            continue
        if line.startswith("data:"):
            chunks.append(line[5:].strip())
    if not chunks and body.lstrip().startswith("{"):
        chunks.append(body.strip())
    out = []
    for c in chunks:
        try:
            out.append(json.loads(c))
        except json.JSONDecodeError:
            continue
    return out


def to_int(value):
    if isinstance(value, int):
        return value
    s = str(value).strip()
    return int(s) if s.isdigit() else value


class MCP:
    def __init__(self, token: str):
        self.token = token
        self.http: aiohttp.ClientSession | None = None
        self.sid: str | None = None
        self.seq = 0
        self._tools: dict | None = None

    async def __aenter__(self) -> "MCP":
        if not self.token:
            raise Unauthorized("токен не найден: data\\dmcp.token пуст")
        self.http = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=180)
        )
        await self.rpc("initialize", PROTO, notify_ok=True)
        try:
            await self.rpc("notifications/initialized", None)
        except DolphinError:
            pass
        return self

    async def __aexit__(self, *exc) -> None:
        if self.http is not None:
            await self.http.close()

    def headers(self) -> dict[str, str]:
        h = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.sid:
            h["Mcp-Session-Id"] = self.sid
        return h

    async def rpc(self, method: str, params=None, notify_ok: bool = False):
        assert self.http is not None
        self.seq += 1
        rid = self.seq
        body: dict = {"jsonrpc": "2.0", "id": rid, "method": method}
        if params is not None:
            body["params"] = params
        async with self.http.post(BASE_URL, headers=self.headers(), json=body) as r:
            sid = r.headers.get("Mcp-Session-Id") or r.headers.get("mcp-session-id")
            if sid:
                self.sid = sid
            text = await r.text()
            if r.status == 401:
                raise Unauthorized(
                    "401: токен отозван. Dolphin -> Интеграции -> новый dmcp_"
                )
            if r.status >= 400:
                raise DolphinError(f"HTTP {r.status}: {text[:300]}")
        for fr in frames(text):
            if fr.get("id") == rid or notify_ok:
                if "error" in fr:
                    err = fr["error"]
                    msg = err.get("message") if isinstance(err, dict) else str(err)
                    if "Unauthorized" in str(msg):
                        raise Unauthorized(msg)
                    raise DolphinError(msg)
                return fr.get("result", {})
        return {}

    async def call(self, tool: str, args: dict | None = None) -> dict:
        payload = {
            k: (to_int(v) if k in INT_KEYS else v)
            for k, v in (args or {}).items()
        }
        res = await self.rpc("tools/call", {"name": tool, "arguments": payload})
        structured = res.get("structuredContent")
        if isinstance(structured, dict):
            res = {**res, **structured}
        status = res.get("state") or res.get("status")
        if status in {"error", "failed"}:
            raise DolphinError(res.get("error") or json.dumps(res, ensure_ascii=False))
        return res

    async def wait_op(self, op_id, timeout: int = 240) -> dict:
        end = time.time() + timeout
        while time.time() < end:
            st = await self.call(
                "dolphin_operation_status", {"operation_id": str(op_id)}
            )
            if (st.get("state") or "").lower() in {
                "done",
                "error",
                "failed",
                "canceled",
            }:
                return st
            await asyncio.sleep(2)
        raise DolphinError(f"операция {op_id} не завершилась за {timeout} с")


async def schemas(cli: "MCP") -> dict:
    if cli._tools is None:
        res = await cli.rpc("tools/list", {})
        cli._tools = {
            t["name"]: (t.get("inputSchema") or {}) for t in res.get("tools") or []
        }
    return cli._tools


async def find_tool(cli: "MCP", *words: str, exclude: tuple[str, ...] = ()) -> str | None:
    for name in await schemas(cli):
        low = name.lower()
        if all(w in low for w in words) and not any(x in low for x in exclude):
            return name
    return None


async def call_auto(cli: "MCP", tool: str, args: dict) -> dict:
    """Оставляет только допустимые поля и добивает обязательный request id."""
    schema = (await schemas(cli)).get(tool) or {}
    props = schema.get("properties") or {}
    payload = {k: v for k, v in args.items() if k in props}
    if "client_request_id" in (schema.get("required") or []):
        payload.setdefault("client_request_id", f"cat-{uuid.uuid4().hex[:12]}")
    return await cli.call(tool, payload)


async def start_profile(cli: "MCP", pid) -> str:
    r = await cli.call("dolphin_profile_start_automation", {"profile_id": pid})
    op = r.get("operation_id")
    if not op:
        raise DolphinError(f"нет operation_id: {json.dumps(r)[:400]}")
    st = await cli.wait_op(op)
    res = st.get("result") or {}
    ws = (
        res.get("ws_endpoint")
        or st.get("ws_endpoint")
        or (res.get("automation") or {}).get("ws_endpoint")
    )
    if not ws:
        raise DolphinError(f"нет ws_endpoint: {json.dumps(st)[:500]}")
    WS_FILE.parent.mkdir(parents=True, exist_ok=True)
    WS_FILE.write_text(str(ws) + "\n", "utf-8")
    return str(ws)


def _pid(pid) -> int:
    return int(str(pid).strip())


async def delete_profile(cli: "MCP", pid) -> None:
    n = _pid(pid)
    try:
        r = await cli.call("dolphin_profile_stop", {"profile_id": n})
        op = r.get("operation_id")
        if op:
            await cli.wait_op(op)
        print("STOPPED", n)
    except DolphinError as e:
        print("STOP_SKIP", str(e)[:160])
    r = await cli.call(
        "dolphin_profile_delete",
        {"profile_id": n, "permanent": True, "confirm": True},
    )
    op = r.get("operation_id")
    if op:
        await cli.wait_op(op)
    print("DELETED", n)


async def create_profile(cli: "MCP", name: str) -> int:
    r = await cli.call(
        "dolphin_profile_create",
        {
            "platform": "windows",
            "os_version": "11",
            "client_request_id": f"cat-{uuid.uuid4().hex[:12]}",
        },
    )
    pid = r.get("profile_id") or r.get("id") or (r.get("profile") or {}).get("id")
    if not pid:
        raise DolphinError(f"профиль не создан: {json.dumps(r)[:400]}")
    n = int(pid)
    try:
        await cli.call("dolphin_profile_update", {"profile_id": n, "name": name})
        print("имя:", name)
    except DolphinError as e:
        print("имя не задано:", str(e)[:120])
    PROFILE_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROFILE_FILE.write_text(str(n) + "\n", "utf-8")
    return n


async def list_profiles(cli: "MCP") -> list[dict]:
    r = await cli.call("dolphin_profiles_list", {})
    items = r.get("items") or r.get("profiles") or []
    if isinstance(items, dict):
        items = items.get("items") or items.get("profiles") or []
    return [i for i in items if isinstance(i, dict)]


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="MCP Dolphin Anty CLI")
    ap.add_argument("--token", help="dmcp_ токен (иначе DT / data\\dmcp.token)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("whoami")
    p = sub.add_parser("profile-del")
    p.add_argument("profile_id")
    return ap


async def _run(ns) -> int:
    token, src = read_token(ns.token)
    try:
        async with MCP(token) as cli:
            if ns.cmd == "whoami":
                r = await cli.call("dolphin_whoami")
                data = r.get("structuredContent") or r
                print(" role:", (data.get("user") or {}).get("role"))
            elif ns.cmd == "profile-del":
                await delete_profile(cli, ns.profile_id)
    except Unauthorized as e:
        print("UNAUTHORIZED", e)
        return 2
    except DolphinError as e:
        print("ERROR", e)
        return 1
    return 0


def main() -> int:
    console_utf8()
    ns = build_parser().parse_args()
    try:
        return asyncio.run(_run(ns))
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
