import json
import random
from pathlib import Path

from modules.paths import PHOTO_EXT, PHOTO_STATE, PHOTOS


def _files() -> list[Path]:
    if not PHOTOS.exists():
        return []
    out = [p for p in PHOTOS.iterdir() if p.suffix.lower() in PHOTO_EXT and p.is_file()]
    return sorted(out, key=lambda p: p.name.lower())


def _state() -> dict:
    if PHOTO_STATE.exists():
        try:
            return json.loads(PHOTO_STATE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"recent": [], "cursor": 0}


def _save(st: dict) -> None:
    PHOTO_STATE.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")


def count() -> int:
    return len(_files())


def next_photo(avoid_last: int = 20) -> Path:
    files = _files()
    if not files:
        raise RuntimeError("папка data/photos пуста")

    st = _state()
    recent = [r for r in st.get("recent", []) if r in {f.name for f in files}]
    st["recent"] = recent[-avoid_last:]

    fresh = [f for f in files if f.name not in st["recent"]]
    if fresh:
        pick = fresh[random.randrange(len(fresh))]
    else:
        pick = files[random.randrange(len(files))]

    st["recent"].append(pick.name)
    _save(st)
    return pick


def check_file(path: Path, max_mb: float = 3.0) -> str:
    if not path.exists():
        return "файла нет"
    if path.suffix.lower() not in PHOTO_EXT:
        return f"плохое расширение {path.suffix}"
    size = path.stat().st_size
    if size == 0:
        return "файл 0 байт"
    if size > max_mb * 1024 * 1024:
        return f"слишком большой {size // 1024 // 1024} МБ"
    return ""
