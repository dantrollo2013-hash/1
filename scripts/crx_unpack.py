import pathlib
import struct
import sys
import urllib.request
import zipfile

EXT_ID = "fcfhplploccackoneaefokcmbjfbkenj"
ROOT = pathlib.Path(__file__).resolve().parent.parent
DST = ROOT / "data" / "vpn_ext"
CRX = ROOT / "data" / "vpn_ext.crx"
URL = (
    "https://clients2.google.com/service/update2/crx"
    "?response=redirect&prodversion=130&acceptformat=crx3"
    f"&x=id%3D{EXT_ID}%26uc"
)


def unpack_crx(raw: bytes) -> bytes:
    if raw[:4] != b"Cr24":
        return raw
    version = struct.unpack("<I", raw[4:8])[0]
    if version == 3:
        header = struct.unpack("<I", raw[8:12])[0]
        offset = 12 + header
    elif version == 2:
        pub, sig = struct.unpack("<II", raw[8:16])
        offset = 16 + pub + sig
    else:
        raise RuntimeError(f"Неизвестная версия CRX: {version}")
    return raw[offset:]


def main() -> int:
    print("Скачиваю расширение:", EXT_ID)
    with urllib.request.urlopen(URL, timeout=120) as r:
        raw = r.read()
    CRX.write_bytes(raw)
    zip_bytes = unpack_crx(raw)
    if DST.exists():
        for item in sorted(DST.rglob("*"), reverse=True):
            item.unlink() if item.is_file() else item.rmdir()
    DST.mkdir(parents=True, exist_ok=True)
    tmp = ROOT / "data" / "vpn_ext.zip"
    tmp.write_bytes(zip_bytes)
    with zipfile.ZipFile(tmp) as z:
        z.extractall(DST)
    tmp.unlink()
    print("Готово:", DST)
    return 0


if __name__ == "__main__":
    sys.exit(main())