"""
Скачивает VeePN CRX из Chrome Web Store и распаковывает в data\\vee_ext.

Загрузка через библиотеку Dolphin в браузер не доезжает, поэтому CRX
качается напрямую с update-сервиса и грузится затем Extensions.loadUnpacked.

Запуск: .venv\\Scripts\\python.exe scripts\\vee_fetch.py
"""

import json
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "data" / "vee_ext"
CRX = ROOT / "data" / "vee.crx"
EXT_ID = "majdfhpaihoncoakbjgbdhglocklcgno"
URL = (
    "https://clients2.google.com/service/update2/crx?response=redirect"
    "&prodversion=131.0&acceptformat=crx2,crx3&x=id%3D" + EXT_ID + "%26uc"
)
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def zip_offset(raw: bytes) -> int:
    if raw[:4] == b"Cr24":
        ver = int.from_bytes(raw[4:8], "little")
        if ver == 3:
            return 12 + int.from_bytes(raw[8:12], "little")
        if ver == 2:
            return (
                16
                + int.from_bytes(raw[8:12], "little")
                + int.from_bytes(raw[12:16], "little")
            )
    return raw.find(b"PK\x03\x04")


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass

    print("GET", URL[:110])
    req = urllib.request.Request(URL, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            status = r.status
    except Exception as e:  # noqa: BLE001
        print("DOWNLOAD_FAIL", str(e)[:250])
        return 1

    print("HTTP", status, "BYTES", len(raw), "MAGIC", raw[:4])
    if len(raw) < 5000:
        print("похоже на ошибку вместо файла:", raw[:200])
        return 1

    off = zip_offset(raw)
    if off < 0:
        print("ZIP не найден внутри CRX")
        return 1
    body = raw[off:]

    CRX.write_bytes(raw)
    if DEST.exists():
        shutil.rmtree(DEST)
    DEST.mkdir(parents=True, exist_ok=True)

    try:
        with zipfile.ZipFile(__import__("io").BytesIO(body)) as z:
            z.extractall(DEST)
            names = z.namelist()
    except Exception as e:  # noqa: BLE001
        print("UNZIP_FAIL", str(e)[:200])
        return 1

    print("ФАЙЛОВ", len(names))
    mani = DEST / "manifest.json"
    if not mani.exists():
        print("манифеста нет")
        return 1
    m = json.loads(mani.read_text("utf-8", errors="replace"))
    popup = ((m.get("action") or m.get("browser_action") or {}).get(
        "default_popup"
    ) or "")
    print("NAME", m.get("name"), "| V", m.get("version"))
    print("MV", m.get("manifest_version"), "| POPUP", popup or "нет")
    print("КАТАЛОГ", DEST)
    return 0 if mani.exists() else 1


if __name__ == "__main__":
    sys.exit(main())
