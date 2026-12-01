import importlib
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from modules.paths import (  # noqa: E402
    CATEGORIES, CONFIG, PHOTOS, TOKEN_FILE, WS_FILE,
)

PKGS = ["aiogram", "telegram", "fastapi", "uvicorn", "apscheduler",
        "playwright", "yaml", "httpx", "requests", "multipart"]


def ok(mark: bool) -> str:
    return "OK" if mark else "NET"


def main() -> int:
    print("PYTHON:", sys.version.split()[0])
    print("VENV:", ok(sys.prefix != sys.base_prefix))

    print("PAKETY:")
    for name in PKGS:
        try:
            importlib.import_module(name)
            print(f"  {name}: OK")
        except Exception:
            print(f"  {name}: NET")

    print("FAJLY:")
    print("  config.yaml:", ok(CONFIG.exists()))
    print("  categories.txt:", ok(CATEGORIES.exists()))
    print("  dmcp.token:", ok(TOKEN_FILE.exists()))
    print("  last_ws.txt:", ok(WS_FILE.exists()))
    print("  photos:", len(list(PHOTOS.glob("*"))) if PHOTOS.exists() else 0)

    raw = TOKEN_FILE.read_bytes() if TOKEN_FILE.exists() else b""
    tok = raw.decode("utf-8", "replace").lstrip("\ufeff \t\r\n").strip("\"' \r\n\t")
    print("  token prefix:", tok[:10], "| len:", len(tok), "| BOM:", raw[:3] == b"\xef\xbb\xbf")

    print("OLLAMA:")
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=5) as r:
            tags = json.loads(r.read().decode())
        names = [m.get("name") for m in tags.get("models", [])]
        print("  models:", names)
        print("  qwen2.5:3b:", ok("qwen2.5:3b" in (names or [])))
    except Exception as e:
        print("  NET:", repr(e))

    print("MCP:")
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).encode()
    req = urllib.request.Request(
        "http://127.0.0.1:28771/mcp", data=body,
        headers={"Authorization": f"Bearer {tok}",
                 "Accept": "application/json, text/event-stream",
                 "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            text = r.read().decode("utf-8", "replace")
        names = [t.get("name") for t in json.loads(text).get("result", {}).get("tools", [])]
        print("  tools:", len(names))
        print("  auto:", ok("dolphin_profile_start_automation" in names))
    except Exception as e:
        print("  NET:", repr(e))

    return 0


if __name__ == "__main__":
    sys.exit(main())
