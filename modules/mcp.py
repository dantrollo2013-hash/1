import json
import time
import urllib.error
import urllib.request
from pathlib import Path

from modules.paths import TOKEN_FILE

MCP_URL = "http://127.0.0.1:28771/mcp"
PROTOCOL = "2025-06-18"


class McpError(RuntimeError):
    pass


class TokenRejected(McpError):
    pass


def read_token() -> str:
    raw = TOKEN_FILE.read_bytes()
    tok = raw.decode("utf-8", "replace")
    tok = tok.lstrip("\ufeff")
    tok = tok.strip().strip("\"'").strip()
    tok = tok.lstrip("\ufeff")
    return tok


def _headers(session: str | None, token: str) -> dict:
    h = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    if session:
        h["Mcp-Session-Id"] = session
    return h


def _parse(raw: str, ctype: str) -> dict | None:
    raw = raw.strip()
    if not raw:
        return None
    if "event-stream" in (ctype or "") or raw.startswith("event:") or raw.startswith("data:"):
        payloads = []
        for line in raw.splitlines():
            line = line.strip()
            if not line.startswith("data:"):
                continue
            chunk = line[5:].strip()
            if not chunk or chunk == "[DONE]":
                continue
            try:
                payloads.append(json.loads(chunk))
            except Exception:
                continue
        return payloads[-1] if payloads else None
    return json.loads(raw)


class Client:
    def __init__(self, url: str = MCP_URL, timeout: int = 30):
        self.url = url
        self.timeout = timeout
        self.session: str | None = None
        self.id = 0
        self.reading = False
        self._tools: list[dict] | None = None

    def _rpc(self, method: str, params: dict | None = None, notify: bool = False) -> dict:
        token = read_token()
        if not token:
            raise McpError("пустой dmcp.token")

        body: dict = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            body["params"] = params
        if not notify:
            self.id += 1
            body["id"] = self.id

        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            self.url, data=data, headers=_headers(self.session, token), method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                sid = r.headers.get("Mcp-Session-Id")
                if sid:
                    self.session = sid
                ctype = r.headers.get("Content-Type", "")
                raw = r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            text = ""
            try:
                text = e.read().decode("utf-8", "replace")[:400]
            except Exception:
                pass
            if e.code == 401:
                raise TokenRejected("401: перевыпусти токен в Dolphin, Интеграции, Подключить агента") from None
            raise McpError(f"HTTP {e.code}: {text}") from None
        except urllib.error.URLError as e:
            raise McpError(f"MCP недоступен: {e.reason}") from None

        if notify:
            return {}
        msg = _parse(raw, ctype)
        if msg is None:
            raise McpError("пустой ответ")
        if "error" in msg:
            err = msg["error"]
            raise McpError(f"MCP error {err.get('code')}: {err.get('message')}")
        return msg.get("result", {})

    def connect(self) -> None:
        self._rpc("initialize", {
            "protocolVersion": PROTOCOL,
            "capabilities": {},
            "clientInfo": {"name": "catalog-bot", "version": "1.0"},
        })
        try:
            self._rpc("notifications/initialized", notify=True)
        except McpError:
            pass

    def tools(self, refresh: bool = False) -> list[dict]:
        if self._tools is not None and not refresh:
            return self._tools
        res = self._rpc("tools/list")
        self._tools = res.get("tools", [])
        return self._tools

    def has(self, name: str) -> bool:
        return any(t.get("name") == name for t in self.tools())

    def schema(self, name: str) -> dict:
        for t in self.tools():
            if t.get("name") == name:
                return t.get("inputSchema") or {}
        raise McpError(f"нет инструмента {name}")

    def call(self, name: str, args: dict | None = None, retries: int = 2) -> dict:
        if not self.has(name):
            raise McpError(f"нет инструмента {name}")
        last: Exception | None = None
        for attempt in range(retries + 1):
            try:
                res = self._rpc("tools/call", {"name": name, "arguments": args or {}})
                if res.get("isError"):
                    text = ""
                    for c in res.get("content", []):
                        text += str(c.get("text", ""))
                    raise McpError(f"{name}: {text[:400]}")
                return res
            except TokenRejected:
                raise
            except McpError as e:
                last = e
                if attempt < retries:
                    time.sleep(1.2 * (attempt + 1))
                    try:
                        self.connect()
                    except Exception:
                        pass
        raise McpError(f"{name} не выполнился: {last}")

    def text(self, name: str, args: dict | None = None) -> str:
        res = self.call(name, args)
        out = []
        for c in res.get("content", []):
            if c.get("type") == "text":
                out.append(c.get("text", ""))
        return "\n".join(out).strip()

    def json(self, name: str, args: dict | None = None) -> dict:
        raw = self.text(name, args)
        try:
            obj = json.loads(raw)
        except Exception:
            raise McpError(f"{name}: ответ не JSON: {raw[:200]}") from None
        if isinstance(obj, dict) and "data" in obj and isinstance(obj["data"], dict) and len(obj) == 1:
            return obj["data"]
        return obj

    def close(self) -> None:
        self.session = None

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *exc):
        self.close()
        return False


def client() -> Client:
    return Client()
