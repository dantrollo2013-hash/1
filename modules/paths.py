from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
LOGS = ROOT / "logs"
SHOTS = LOGS / "screens"
SCRIPTS = ROOT / "scripts"

PHOTOS = DATA / "photos"
CATEGORIES = DATA / "categories.txt"
TITLES = DATA / "titles.txt"
DESCRIPTIONS = DATA / "descriptions.txt"
USED_CARDS = DATA / "used_cards.jsonl"
PHOTO_STATE = DATA / "photo_state.json"
CHANNELS_OPEN = DATA / "channels_open.txt"
CHANNELS_CLOSED = DATA / "channels_closed.txt"
CHANNELS_USED = DATA / "channels_used.jsonl"
TOKEN_FILE = DATA / "dmcp.token"
WS_FILE = LOGS / "last_ws.txt"
CONFIG = ROOT / "config.yaml"

PHOTO_EXT = {".png", ".jpg", ".jpeg", ".webp"}

for p in (LOGS, SHOTS, PHOTOS):
    p.mkdir(parents=True, exist_ok=True)
