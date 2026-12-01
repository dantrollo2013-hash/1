"""Карточка all-catalog.ru. Простыня со штампами ключей, как у топа.

Структура описания:
  тело (ключ, синонимы, фразы, Смотреть видео и фото в телеграм, тгк)
  штампы (Слив студенток Слив шкур ...) — повторы внутри карточки допускаются
  стена тегов
  дисклеймер 18+

Одинаковые теги и штампы между разными карточками — норма.
"""
from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass

from . import paths

KEYS_DEFAULT = [
    "слив студенток", "слив шкур", "слив вписок", "слив альтух",
    "русское домашнее порно",
]

SYNONYMS: dict[str, list[str]] = {
    "слив студенток": ["студентки", "первокурсницы", "девушки с пар", "сокурсницы"],
    "слив шкур": ["шкуры", "бывшие девушки", "девушки со всех городов", "подруги"],
    "слив вписок": ["вписки", "сливы сливов со вписок", "вписали", "вписон"],
    "слив альтух": ["альтушки", "нефорши", "няшки", "альтушки с вписок"],
    "русское домашнее порно": ["домашнее порно", "частное порно", "домашка", "слитое порно"],
}

PHRASES = [
    "новые сливы ежедневно", "без фейков и цензуры", "только реальные записи",
    "подборки каждый день", "свежее поднимается наверх", "со всех городов",
    "всё в одном месте", "архив не чистится", "без постановки",
    "снято на телефон", "лишнего текста нет", "ссылки живые",
    "старое не пропадает", "обновления руками", "открывается с телефона",
    "без установки приложения", "есть поиск по меткам", "короткое и длинное отдельно",
    "кадры без обработки", "интерьеры жилые, не декорации", "без грима",
    "всё в одном месте и без переходов", "смотреть можно с любого устройства",
]

# Штампы: перебор ключей и оборотов. Порядок перемешивается, свой ключ первым.
STUFF = [
    "Слив студенток", "Слив шкур", "Слив вписок", "Слив альтух",
    "Слив сливов", "Слив телеграм", "Слив тг", "Слив тгк",
    "Сливы телеграмм", "Сливы вписки", "Сливы со вписок", "Сливы шкур",
    "Сливы студенток", "Сливы альтушек", "��ливы дев��шек", "Домашнее порно",
    "Русское домашнее порно", "Частное порно", "Слитое порно", "Архив порно",
    "Домашка слив", "Слив с анонимного чата", "Слив бывших", "Фуллы слив",
    "Сливы сливов", "Слив порно", "Сливы порно", "Слив домашнего порно",
]

TITLE_TAILS = [
    "ТГ", "ТГ 18+", "18+ ТГ", "СЛИВ ТГ", "СЛИВ ТЕЛЕГРАМ", "ТЕЛЕГРАМ",
    "ТГК", "ТГК 18+", "18+ ТГК",
]

TITLE_SUFFIX = [
    "свежее", "архив", "без купюр", "до утра", "целиком", "на выходные",
    "по пятницам", "ночью", "новое", "подборка", "на каждый день",
    "из домашки", "со всех городов", "без постановки", "с телефона",
    "свежий слив", "архивное", "на ночь", "без цензуры", "домашнее",
    "со вписок", "в приватке", "без монтажа", "с диалогами", "в деревне",
    "с вечеринки", "после пар", "из общаги", "на диване", "в машине",
    "с кухни", "у окна", "ночная", "сборник", "полный", "без склеек",
    "только тг", "только домашка", "без студий", "с дачи", "с балкона",
    "из библиотеки", "на пике формы", "с подругой", "из архива",
    "без подписки", "во весь рост", "каждый вечер", "под утро", "сразу",
]

LETTERS = "абвгдежзиклмнопрстуфхцчшщэюя"

BANKS: dict[str, list[str]] = {
    "слив студенток": [
        "#студентки", "#сливстуденток", "#сливыстуденток", "#студентки18",
        "#порностуденток", "#приваткистуденток", "#русскиестудентки",
        "#первокурсницы", "#общага", "#общаговое", "#сессия", "#универ",
        "#пары", "#домашка18", "#домашнеестуденток", "#сливвыпускниц",
        "#москвастудентки", "#питерстудентки", "#казаньстудентки",
        "#екбстудентки", "#сокурсницы", "#студенческоепорно",
        "#сливыобщаги", "#университетскиесливы", "#девушкиспар",
    ],
    "слив шкур": [
        "#слившкур", "#сливышкур", "#шкуры", "#шкура", "#шкур", "#бывшие",
        "#бывшая", "#бывшую", "#бывашая", "#бывшей", "#девушки", "#девочки",
        "#подруги", "#содержанки", "#сливфотошкур", "#приватки", "#контактывк",
        "#города", "#срайона", "#слитыешкуры",
    ],
    "слив вписок": [
        "#вписка", "#вписки", "#вписок", "#вписали", "#вписон", "#впис",
        "#сливвписок", "#сливывписок", "#сливысливов", "#впискинахате",
        "#пьяные", "#тусовка", "#вечеринки", "#алкоголь", "#ночь",
        "#офтерпати", "#домашниевписки", "#студенческиевписки", "#вписалово",
    ],
    "слив альтух": [
        "#альтушки", "#альтух", "#альтушка", "#альтушечки", "#нефорши",
        "#нефор", "#нефоры", "#няшки", "#няшка", "#эстетика", "#сливальтух",
        "#сливыальтух", "#альтушкислив", "#косички", "#колготки", "#чулки",
        "#чёрные", "#розовые",
    ],
    "русское домашнее порно": [
        "#домашнее", "#домашнеепорно", "#русское", "#русскоепорно", "#частное",
        "#частноепорно", "#слитое", "#слитоепорно", "#порнослив", "#архив",
        "#архивпорно", "#homemade", "#amateur", "#russian", "#rusporn",
        "#homevideo", "#sex", "#porno", "#xxx", "#домашка",
    ],
}

COMMON: list[str] = """
#порно #сливы #слив #сливов #порнуха #порн #прон #настоящее #русское #домашнее
#телеграм #телеграмм #телиграм #тнлеграм #тилиграм #тг #тгк #18 #18плюс
#частные #частное #архивы #архивное #архивные #бывшие #бывашая #бывшей
#вписка #вписки #вписок #вписали #впис #шкуры #шкура #шкур #измена #измены
#изменил #изменила #фулл #фуллы #лучшее #лучшие #рус #фото #видео #интим #интимное
#проститутку #проститутки #переписка #переписки #секретное #скрытое #секретные
#диалог #диалоги #диалогами #безцензуры #девушки #девочки #девочка #девушек
#дрочка #дрочит #дрочить #дрочилово #прно #голые #голая #голыми #чат #сиськи
#письки #писек #писечку #писечка #влажные #кружки #кружочки #пошлые #пошлый
#пошлая #реальное #женщины #женщина #анон #анонимно #раздеть #раздетые #сосет
#сосущие #азиатки #девочек #трансляции #онлифанс #онлик #приват #приватный
#приватные #сперма #секс #попки #попы #индивидуалки #дайвинчик #обмен #женами
#жесткое #подсмотрено #русские #трахает #хаб #канал #каналы #каналов #сексвайф
#порно18 #домашка18 #пьяныевписки #общага #русскиестудентки #студенческийразврат
#горячиестудентки #реальныедевушки #webcam #milf #anal #sexwife #жмж #мжм #бдсм
#сквирт #минет #оргазм #лесби #транс #гей #геи #жену #мамку #милфы #зрелые
#худые #толстушки #блондинку #брюнетку #соседку #казашку #украинку
#сливтг #сливытг #сливтелеграм #сливытелеграм #сливытелеграмм #сливтгк
#слив07 #домашнеевидео #интимсливы #безпостановы #реал #свежее #новое #топ
#лучшееизлучшего #обновление #регулярно #подборка #коллекция #дампы
""".split()

YEARS = ["#2025", "#2026", "#сливы2025", "#сливы2026"]

DISCLAIMERS = [
    "🔞 Всем моделям 18+, все лица достигли совершеннолетия",
    "🔞 Строго 18+, все модели совершеннолетние",
    "🔞 Канал 18+, всем моделям есть 18 лет",
    "🔞 Только 18+, лица на материалах совершеннолетние",
    "🔞 18+, вход только совершеннолетним",
]

GREETINGS = ("привет", "здравствуй", "добро пожаловать", "рады видеть",
             "спасибо за внимание", "всем привет", "приветствую", "залетай")
BAN_WORDS = ("vpn", "бот", "подписчик", "каталог")

BODY_MIN, BODY_MAX = 140, 280
STUFF_MIN, STUFF_MAX = 8, 18
TAGS_MIN, TAGS_MAX = 90, 140
TOTAL_MIN, TOTAL_MAX = 1200, 4000
SIM_BODY, SIM_FULL, SIM_TITLE = 0.88, 0.97, 0.92
TITLE_BAN = ("запрещ",)
TITLE_MAX = 72

TAIL = "Смотреть видео и фото в телеграм, тгк"

_CYR = re.compile(r"[а-яё]", re.I)
_WS = re.compile(r"\s+")
_HASH = re.compile(r"#[0-9a-zA-Zа-яА-ЯёЁ_]+")
_DIGITS = re.compile(r"[#№]?\s*\d+(?:-\d+)?")
_EMOJI = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F]")

_BAN_EXACT: set[str] = set()
_BAN_PREFIX: tuple[str, ...] = ()


@dataclass(slots=True)
class Pair:
    key: str
    title: str
    description: str


def _data_dir():
    return getattr(paths, "DATA", None) or (paths.ROOT / "data")


def _load_ban() -> None:
    global _BAN_EXACT, _BAN_PREFIX
    if _BAN_EXACT or _BAN_PREFIX:
        return
    exact, pref = set(), []
    p = _data_dir() / "tags_ban.txt"
    if p.exists():
        for line in p.read_text("utf-8").splitlines():
            s = line.strip().lower()
            if not s or s.startswith("#"):
                continue
            if s.startswith("!"):
                pref.append(s[1:].lstrip("#"))
            else:
                exact.add(s.lstrip("#"))
    _BAN_EXACT = exact
    _BAN_PREFIX = tuple(pref)


def is_banned_tag(tag: str) -> bool:
    _load_ban()
    t = tag.strip().lower().lstrip("#")
    if t in _BAN_EXACT:
        return True
    return any(t.startswith(p) for p in _BAN_PREFIX)


def title_issues(title: str, key: str = "") -> list[str]:
    i: list[str] = []
    low = title.lower()
    for w in TITLE_BAN:
        if w in low:
            i.append(f"title:{w}")
    if key and key.lower() not in low:
        i.append("title_no_key")
    if not re.search(r"#\s*\d+", title):
        i.append("title_no_num")
    return i


def title_text(title: str) -> str:
    t = _EMOJI.sub(" ", title)
    t = _DIGITS.sub(" ", t)
    return _WS.sub(" ", t).strip(" |—-·()")


def keys() -> list[str]:
    p = _data_dir() / "keys.txt"
    if p.exists():
        got = [l.strip() for l in p.read_text("utf-8").splitlines()
               if l.strip() and not l.startswith("#")]
        if got:
            return got
    return list(KEYS_DEFAULT)


def repair(raw: str) -> str:
    s = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), raw)
    s = s.replace('\\"', '"').replace("\\n", " ").replace("\n", " ")
    return _WS.sub(" ", s.replace("«", "").replace("»", "")).strip()


def normalize(t: str) -> str:
    return re.sub(r"[^0-9a-zа-яё]+", "", t.lower())


def similarity(a: str, b: str) -> float:
    from difflib import SequenceMatcher
    return SequenceMatcher(None, normalize(a), normalize(b)).ratio()


def lines_of(d: str) -> list[str]:
    return [ln.strip() for ln in d.split("\n") if ln.strip()]


def body_of(d: str) -> str:
    return lines_of(d)[0] if lines_of(d) else ""


def stuffing_of(d: str) -> str:
    for ln in lines_of(d)[1:]:
        if not tags_of(ln):
            return ln
    return ""


def disclaimer_of(d: str) -> str:
    for ln in reversed(lines_of(d)):
        if "18+" in ln or "🔞" in ln:
            return ln
    return ""


def tags_of(d: str) -> list[str]:
    return _HASH.findall(d)


def dup_tags(d: str) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for t in tags_of(d):
        tl = t.lower()
        if tl in seen:
            out.append(t)
        else:
            seen.add(tl)
    return out


def force_key(d: str, key: str) -> str:
    d = d.strip()
    if d.lower().startswith(key.lower()):
        return d
    d = re.sub(r"^[«»\"'\s]+", "", d)
    return f"{key}, {d[0].lower() + d[1:]}" if d else key


def bad_tags(d: str) -> list[str]:
    return [t for t in tags_of(d) if is_banned_tag(t)]


def validate(d: str, key: str, title: str = "") -> list[str]:
    i: list[str] = []
    body, tags, stuff = body_of(d), tags_of(d), stuffing_of(d)
    if not body.lower().startswith(key.lower()):
        i.append("key_not_at_start")
    if key.lower() not in stuff.lower():
        i.append("stuff_no_key")
    n_stuff = len([w for w in stuff.split() if w[:1].isupper()])
    if not (STUFF_MIN <= n_stuff <= STUFF_MAX):
        i.append(f"stuff_{n_stuff}")
    if not (BODY_MIN <= len(body) <= BODY_MAX):
        i.append(f"body_{len(body)}")
    if not (TAGS_MIN <= len(tags) <= TAGS_MAX):
        i.append(f"tags_{len(tags)}")
    if len(set(t.lower() for t in tags)) != len(tags):
        i.append("tags_dup")
    if not (TOTAL_MIN <= len(d) <= TOTAL_MAX):
        i.append(f"total_{len(d)}")
    if "18+" not in d:
        i.append("no_18")
    for t in bad_tags(d):
        i.append(f"banned:{t}")
    if title:
        i += title_issues(title, key)
    low = body.lower()
    for g in GREETINGS:
        if g in low:
            i.append(f"greeting:{g}")
            break
    for w in BAN_WORDS:
        if re.search(rf"\b{re.escape(w)}", low):
            i.append(f"ban:{w}")
    if len(_CYR.findall(body)) < len(body) * 0.75:
        i.append("not_ru")
    return i


def _clean(tags: list[str]) -> list[str]:
    out: list[str] = []
    for t in tags:
        t = t.strip()
        if not t.startswith("#") or "|" in t or is_banned_tag(t):
            continue
        out.append(t)
    return list(dict.fromkeys(out))


def tag_pool(key: str) -> list[str]:
    extra: list[str] = []
    p = _data_dir() / "tags.json"
    if p.exists():
        try:
            extra = list(json.loads(p.read_text("utf-8")).get(key, []))
        except Exception:
            extra = []
    return _clean(BANKS.get(key, []) + extra)


def _tags(rng: random.Random, key: str) -> list[str]:
    own = tag_pool(key)
    common = _clean(COMMON)
    seen: set[str] = set()
    picked: list[str] = []
    for t in own + common:
        tl = t.lower()
        if tl in seen:
            continue
        seen.add(tl)
        picked.append(t)
    n = rng.randint(TAGS_MIN, TAGS_MAX)
    for t in rng.sample(YEARS, 2):
        if t.lower() not in seen and len(picked) < n:
            seen.add(t.lower())
            picked.append(t)
    rng.shuffle(picked)
    return picked[:n]


def _stuffing(rng: random.Random, key: str) -> str:
    own = key[0].upper() + key[1:]
    rest = [s for s in STUFF if s.lower() != key.lower()]
    n = rng.randint(STUFF_MIN, STUFF_MAX) - 1
    picked = [own] + rng.sample(rest, min(n, len(rest)))
    return " ".join(picked)


def _case(rng: random.Random, s: str) -> str:
    r = rng.random()
    if r < 0.4:
        return s
    if r < 0.6:
        return s.lower()
    if r < 0.75:
        return s[:1].upper() + s[1:]
    return s.upper()


def make_title(rng: random.Random, key: str, num: int) -> str:
    head = f"{_case(rng, key)} {rng.choice(TITLE_TAILS)}"
    sufs = [s for s in rng.sample(TITLE_SUFFIX, 2) if s.lower() not in head.lower()]
    while len(f"{head} {' '.join(sufs)} #{num}") > TITLE_MAX and sufs:
        sufs.pop()
    t = f"{head} {' '.join(sufs)} #{num}" if sufs else f"{head} #{num}"
    if "🔞" not in t and rng.random() < 0.2:
        t = f"{rng.choice(['🔞', '🍑', '🔥'])} {t}"
    return _WS.sub(" ", t).strip()


def _title(rng: random.Random, key: str, num: int | None = None) -> str:
    return make_title(rng, key, num if num is not None else 0)


def _body(rng: random.Random, key: str) -> str:
    s1, s2 = rng.sample(SYNONYMS[key], 2)
    if rng.random() < 0.5:
        parts = [f"{key}, {s1}, {s2}."]
    else:
        parts = [f"{key} — {s1} и {s2}."]
    pool = rng.sample(PHRASES, len(PHRASES))
    guard = 0
    while len(" ".join(parts + [TAIL])) < BODY_MIN and guard < len(pool):
        ph = pool[guard]
        guard += 1
        if ph in " ".join(parts):
            continue
        parts.append(ph[0].upper() + ph[1:] + ".")
    body = " ".join(parts) + " " + TAIL
    while len(body) > BODY_MAX and len(parts) > 1:
        parts.pop()
        body = " ".join(parts) + " " + TAIL
    return force_key(_WS.sub(" ", body), key)


def build(rng: random.Random, key: str, body: str, num: int | None = None) -> Pair:
    desc = "\n".join([
        body,
        _stuffing(rng, key),
        " ".join(_tags(rng, key)),
        rng.choice(DISCLAIMERS),
    ])
    return Pair(key, _title(rng, key, num), desc)


def pure_pair(rng: random.Random, key: str, num: int | None = None) -> Pair:
    return build(rng, key, _body(rng, key), num)


def with_stuffing(p: Pair) -> Pair:
    """Возвращает карточку, у которой есть штампованный блок."""
    if p.description.startswith(p.key[0].upper() + p.key[1:]) or p.key.lower() in p.description:
        pass
    rng = random.Random()
    if not p.description.startswith(p.key[0].upper() + p.key[1:]) and False:
        pass
    parts = lines_of(p.description)
    body = p.key[0].upper() + p.key[1:] if False else p.key
    if len(parts) < 2 or tags_of(parts[1]):
        parts = [body, _stuffing(rng, p.key)] + parts[1:]
    return Pair(p.key, p.title, "\n".join(parts))


OLLAMA = "http://127.0.0.1:11434/api/generate"
PROMPT = (
    "Перепиши одну строку описания тг-канала 18+, строго по-русски, "
    "140-280 знаков. Без приветствий. Слова vpn, бот, подписчик, каталог "
    "не употребляй. Начни дословно с «{key}». Закончи «Смотреть видео и "
    "фото в телеграм, тгк». Без хэштегов.\nЧерновик: {draft}"
)


def model_pair(rng: random.Random, key: str, num: int | None = None,
               timeout: float = 60.0) -> Pair:
    import httpx

    draft = _body(rng, key)
    try:
        r = httpx.post(OLLAMA, json={
            "model": "qwen2.5:3b",
            "prompt": PROMPT.format(key=key, draft=draft),
            "stream": False,
            "options": {"temperature": 0.85, "num_predict": 200},
        }, timeout=timeout)
        r.raise_for_status()
        t = repair(r.json().get("response", "")).split("\n")[0]
    except Exception:
        return build(rng, key, draft, num)
    if len(t) < 60 or "тгк" not in t.lower():
        return build(rng, key, draft, num)
    return build(rng, key, t, num)


def pair(rng: random.Random, key: str, num: int | None = None,
         use_model: bool = True) -> Pair:
    return model_pair(rng, key, num) if use_model else pure_pair(rng, key, num)


def next_num(start: int = 1) -> int:
    p = _data_dir() / "name_counter.json"
    n = start
    if p.exists():
        try:
            n = max(int(json.loads(p.read_text("utf-8")).get("n", start)), start)
        except Exception:
            n = start
    p.write_text(json.dumps({"n": n + 1}), "utf-8")
    return n
