"""Пул карточек.

POOL_VERSION поднимать при каждой несовместимой правке; скрипты сверяют его
и говорят «файл старый» вместо AttributeError.
"""
from __future__ import annotations

import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from . import gen, paths

POOL_VERSION = 3

SCHEMA = """
CREATE TABLE IF NOT EXISTS items(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT NOT NULL, title TEXT NOT NULL, description TEXT NOT NULL,
    norm TEXT NOT NULL DEFAULT '', norm_body TEXT NOT NULL DEFAULT '',
    norm_title TEXT NOT NULL DEFAULT '',
    created REAL NOT NULL, used_at REAL, batch TEXT, card_id TEXT
);
CREATE INDEX IF NOT EXISTS idx_items_key ON items(key);
CREATE INDEX IF NOT EXISTS idx_items_used ON items(used_at);
"""


@dataclass(slots=True)
class Item:
    id: int
    key: str
    title: str
    description: str


@dataclass(slots=True)
class FillReport:
    accepted: int = 0
    rejected_body: int = 0
    rejected_title: int = 0
    rejected_validate: int = 0
    attempts: int = 0


@dataclass(slots=True)
class Verdict:
    ok: bool
    why: str
    near: int | None


def default_db() -> Path:
    data = getattr(paths, "DATA", None) or (paths.ROOT / "data")
    return Path(data) / "pool.db"


class Pool:
    def __init__(self, db: str | Path | None = None):
        self.path = Path(db) if db else default_db()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.executescript(SCHEMA)
            cols = {r["name"] for r in c.execute("PRAGMA table_info(items)")}
            for col in ("norm_body", "norm_title"):
                if col not in cols:
                    c.execute(f"ALTER TABLE items ADD COLUMN {col} TEXT NOT NULL DEFAULT ''")
            self._backfill(c)

    @staticmethod
    def _backfill(c) -> None:
        rows = c.execute(
            "SELECT id, title, description FROM items "
            "WHERE norm_body='' OR norm_title=''").fetchall()
        for r in rows:
            c.execute(
                "UPDATE items SET norm_body=?, norm_title=?, norm=? WHERE id=?",
                (gen.normalize(gen.body_of(r["description"])),
                 gen.normalize(gen.title_text(r["title"])),
                 gen.normalize(r["description"]), r["id"]))

    @contextmanager
    def _conn(self):
        c = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA busy_timeout=30000")
        try:
            yield c
        finally:
            c.close()

    @contextmanager
    def _tx(self):
        with self._conn() as c:
            c.execute("BEGIN IMMEDIATE")
            try:
                yield c
            except Exception:
                c.execute("ROLLBACK")
                raise
            c.execute("COMMIT")

    # ---- проверки -------------------------------------------------

    def max_sim(self, text: str, key: str, field: str = "norm_body") -> tuple[float, int | None]:
        from difflib import SequenceMatcher

        n = gen.normalize(text)
        with self._conn() as c:
            rows = c.execute(f"SELECT id, {field} v FROM items WHERE key=?", (key,)).fetchall()
        best, bid = 0.0, None
        for r in rows:
            s = SequenceMatcher(None, n, r["v"] or "").ratio()
            if s > best:
                best, bid = s, r["id"]
        return best, bid

    def title_taken(self, c, key: str, title: str, skip_id: int | None = None) -> bool:
        nt = gen.normalize(gen.title_text(title))
        row = c.execute(
            "SELECT 1 FROM items WHERE key=? AND norm_title=? AND id<>? LIMIT 1",
            (key, nt, skip_id or 0)).fetchone()
        return row is not None

    def consider(self, item: gen.Pair, body_limit: float = gen.SIM_BODY,
                 title_limit: float = gen.SIM_TITLE) -> Verdict:
        issues = gen.validate(item.description, item.key, item.title)
        if issues:
            return Verdict(False, ",".join(issues), None)
        ts, tn = self.max_sim(gen.title_text(item.title), item.key, "norm_title")
        if ts >= title_limit:
            return Verdict(False, f"sim_title_{ts:.3f}", tn)
        bs, bn = self.max_sim(gen.body_of(item.description), item.key)
        if bs >= body_limit:
            return Verdict(False, f"sim_body_{bs:.3f}", bn)
        return Verdict(True, "ok", None)

    # ---- запись ---------------------------------------------------

    def _insert(self, item: gen.Pair, batch: str | None) -> int:
        with self._tx() as c:
            cur = c.execute(
                "INSERT INTO items(key,title,description,norm,norm_body,norm_title,"
                "created,batch) VALUES(?,?,?,?,?,?,?,?)",
                (item.key, item.title, item.description,
                 gen.normalize(item.description), gen.normalize(gen.body_of(item.description)),
                 gen.normalize(gen.title_text(item.title)), time.time(), batch))
            return int(cur.lastrowid)

    def add(self, item: gen.Pair, batch: str | None = None,
            body_limit: float = gen.SIM_BODY,
            title_limit: float = gen.SIM_TITLE) -> Verdict:
        v = self.consider(item, body_limit, title_limit)
        if not v.ok:
            return v
        v.near = self._insert(item, batch)
        return v

    def bulk_fill(self, per_key: int, use_model: bool = True,
                  body_limit: float = gen.SIM_BODY, title_limit: float = gen.SIM_TITLE,
                  attempts_per_item: int = 40, seed: int | None = None,
                  batch: str | None = None, only_key: str | None = None) -> FillReport:
        import random

        rng = random.Random(seed)
        rep = FillReport()
        for key in ([only_key] if only_key else gen.keys()):
            placed = 0
            for _ in range(attempts_per_item * per_key):
                if placed >= per_key:
                    break
                rep.attempts += 1
                v = self.add(gen.pair(rng, key, gen.next_num(), use_model), batch,
                             body_limit, title_limit)
                if v.ok:
                    placed += 1
                    rep.accepted += 1
                elif v.why.startswith("sim_body"):
                    rep.rejected_body += 1
                elif v.why.startswith("sim_title"):
                    rep.rejected_title += 1
                else:
                    rep.rejected_validate += 1
        return rep

    # ---- выдача ---------------------------------------------------

    def take(self, n: int = 1, key: str | None = None) -> list[Item]:
        with self._tx() as c:
            rows = c.execute(
                "SELECT id,key,title,description FROM items "
                "WHERE used_at IS NULL AND (?1 IS NULL OR key=?1) ORDER BY id LIMIT ?2",
                (key, n)).fetchall()
            if rows:
                now = time.time()
                c.executemany("UPDATE items SET used_at=? WHERE id=?",
                              [(now, r["id"]) for r in rows])
        return [Item(r["id"], r["key"], r["title"], r["description"]) for r in rows]

    def release(self, ids: list[int]) -> int:
        if not ids:
            return 0
        with self._tx() as c:
            cur = c.executemany("UPDATE items SET used_at=NULL WHERE id=?",
                                [(i,) for i in ids])
            return cur.rowcount

    def bind(self, item_id: int, card_id: str) -> None:
        with self._conn() as c:
            c.execute("UPDATE items SET card_id=? WHERE id=?", (card_id, item_id))

    # ---- починка --------------------------------------------------

    def _rewrite_desc(self, c, row, tags: list[str], stuffing: str) -> None:
        body = gen.body_of(row["description"])
        disc = gen.disclaimer_of(row["description"])
        desc = "\n".join(x for x in [body, stuffing, " ".join(tags), disc] if x)
        c.execute("UPDATE items SET description=?, norm=?, norm_body=? WHERE id=?",
                  (desc, gen.normalize(desc), gen.normalize(body), row["id"]))

    def repair_cards(self) -> dict:
        """Штампы, бан-теги, повторы тегов, битые и задвоенные названия."""
        import random
        import re

        rng = random.Random()
        stats = {"stuffing": 0, "tags_banned": 0, "tags_dup": 0,
                 "titles": 0, "titles_dup": 0}
        with self._tx() as c:
            rows = c.execute("SELECT id, key, title, description FROM items").fetchall()
            seen_titles: dict[str, set] = {}
            for r in rows:
                tags = gen.tags_of(r["description"])
                clean: list[str] = []
                seen_t: set[str] = set()
                bad = dup = 0
                for t in tags:
                    tl = t.lower()
                    if gen.is_banned_tag(t) or tl in seen_t:
                        if gen.is_banned_tag(t):
                            bad += 1
                        else:
                            dup += 1
                        continue
                    seen_t.add(tl)
                    clean.append(t)

                stuffing = gen.stuffing_of(r["description"])
                need_stuff = len(stuffing.split()) < gen.STUFF_MIN
                if need_stuff:
                    stuffing = gen._stuffing(rng, r["key"])
                    stats["stuffing"] += 1
                if bad or dup or need_stuff:
                    self._rewrite_desc(c, r, clean, stuffing)
                    stats["tags_banned"] += bool(bad)
                    stats["tags_dup"] += bool(dup)

                key = r["key"]
                nt = gen.normalize(gen.title_text(r["title"]))
                titles = seen_titles.setdefault(key, set())
                problems = bool(gen.title_issues(r["title"], key))
                if not problems and nt not in titles:
                    titles.add(nt)
                    continue
                stats["titles"] += bool(problems)
                stats["titles_dup"] += (not problems)
                m = re.search(r"#\s*(\d+)", r["title"])
                num = int(m.group(1)) if m else gen.next_num()
                chosen = None
                for _ in range(60):
                    t = gen.make_title(rng, key, num)
                    if not self.title_taken(c, key, t, r["id"]):
                        chosen = t
                        break
                if chosen is None:
                    base = gen.make_title(rng, key, num)
                    chosen = next(
                        (f"{base} ({L})" for L in gen.LETTERS
                         if not self.title_taken(c, key, f"{base} ({L})", r["id"])),
                        f"{base} ({num})")
                nnt = gen.normalize(gen.title_text(chosen))
                titles.add(nnt)
                c.execute("UPDATE items SET title=?, norm_title=? WHERE id=?",
                          (chosen, nnt, r["id"]))
        return stats

    # ---- отчёты ---------------------------------------------------

    def stats(self) -> dict:
        with self._conn() as c:
            rows = c.execute("SELECT key, COUNT(*) total, SUM(used_at IS NULL) free, "
                             "SUM(used_at IS NOT NULL) used FROM items GROUP BY key").fetchall()
            tot = c.execute("SELECT COUNT(*) t, SUM(used_at IS NULL) f FROM items").fetchone()
        return {"total": tot["t"] or 0, "free": tot["f"] or 0,
                "by_key": [dict(r) for r in rows], "db": str(self.path)}

    def check(self, body_limit: float = gen.SIM_BODY) -> dict:
        out = {"pairs_body": [], "bad": [], "banned": [], "titles": [],
               "dup_titles": [], "dup_tags": [], "no_stuffing": [], "checked": 0}
        with self._conn() as c:
            keys = [r["key"] for r in c.execute("SELECT DISTINCT key FROM items")]
            for key in keys:
                rows = c.execute("SELECT id, title, description FROM items WHERE key=?",
                                 (key,)).fetchall()
                for i, a in enumerate(rows):
                    body = gen.body_of(a["description"])
                    if gen.title_issues(a["title"], key):
                        out["titles"].append(a["id"])
                    if gen.dup_tags(a["description"]):
                        out["dup_tags"].append((a["id"], gen.dup_tags(a["description"])[:5]))
                    if gen.bad_tags(a["description"]):
                        out["banned"].append(a["id"])
                    if len(gen.stuffing_of(a["description"]).split()) < gen.STUFF_MIN:
                        out["no_stuffing"].append(a["id"])
                    if not body.lower().startswith(key.lower()):
                        out["bad"].append(a["id"])
                    for b in rows[i + 1:]:
                        out["checked"] += 1
                        if (gen.title_text(a["title"]).lower()
                                == gen.title_text(b["title"]).lower()):
                            out["dup_titles"].append((a["id"], b["id"]))
                        s = gen.similarity(body, gen.body_of(b["description"]))
                        if s >= body_limit:
                            out["pairs_body"].append((round(s, 3), a["id"], b["id"]))
        out["pairs_body"].sort(reverse=True)
        return out
