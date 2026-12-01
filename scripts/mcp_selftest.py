import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from modules import mcp  # noqa: E402


def main() -> int:
    try:
        tok = mcp.read_token()
    except Exception as e:
        print("TOKEN FAIL:", repr(e))
        return 1

    print("TOKEN: len=", len(tok), "prefix=", tok[:10], "defis=", tok[5:6] == "-")

    c = mcp.Client()
    try:
        c.connect()
        print("SESSION:", bool(c.session))
        names = [t.get("name") for t in c.tools()]
        print("TOOLS:", len(names))
        for n in names:
            print(" ", n)

        if c.has("dolphin_whoami"):
            print("WHOAMI:", c.text("dolphin_whoami")[:300])

        if c.has("dolphin_profiles_list"):
            d = c.json("dolphin_profiles_list", {"limit": 50})
            items = d.get("items") or d.get("profiles") or []
            print("PROFILES:", len(items))
            for p in items[:10]:
                print("  ", p.get("id"), p.get("name"), "running=", p.get("running"))

        sch = c.schema("dolphin_profile_start_automation")
        print("SCHEMA auto:", json.dumps(sch, ensure_ascii=False)[:600])
    except mcp.TokenRejected as e:
        print("TOKEN REJECTED:", e)
        return 2
    except Exception as e:
        print("FAIL:", repr(e))
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
