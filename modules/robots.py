"""Общий HTTP-клиент для проверок и последующей работы бота.

Держит одну сессию, ставит браузерный UA, соблюдает паузу между запросами.
"""
from __future__ import annotations

import random
import time
from dataclasses import dataclass, field

import httpx

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

BASE = "https://all-catalog.ru"

DEFAULT_HEADERS = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
}


@dataclass(slots=True)
class Robot:
    base: str = BASE
    timeout: float = 30.0
    pause: tuple[float, float] = (1.2, 3.5)
    headers: dict = field(default_factory=lambda: dict(DEFAULT_HEADERS))
    _client: httpx.Client | None = None

    def __enter__(self) -> "Robot":
        self._client = httpx.Client(
            base_url=self.base,
            headers=self.headers,
            timeout=self.timeout,
            follow_redirects=True,
        )
        return self

    def __exit__(self, *exc) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    @property
    def client(self) -> httpx.Client:
        if self._client is None:
            raise RuntimeError("Robot используется вне with")
        return self._client

    def sleep(self) -> None:
        time.sleep(random.uniform(*self.pause))

    def get(self, path: str, **kw) -> httpx.Response:
        r = self.client.get(path, **kw)
        self.sleep()
        return r

    def post(self, path: str, **kw) -> httpx.Response:
        r = self.client.post(path, **kw)
        self.sleep()
        return r

    def counters(self) -> tuple[int, int] | None:
        """Счётчик СЕГОДНЯ/ВСЕГО с главной. None, если разметка не совпала."""
        import re

        html = self.get("/").text
        m = re.search(r"(\d[\d\s]*)\s*/\s*(\d[\d\s]*)", html)
        if not m:
            return None
        return int(re.sub(r"\D", "", m.group(1))), int(re.sub(r"\D", "", m.group(2)))

    def card_exists(self, needle: str, pages: int = 1) -> bool:
        """Есть ли строка на /tg_recent/ (несколько страниц подряд)."""
        for page in range(1, pages + 1):
            r = self.get("/tg_recent/" if page == 1 else f"/tg_recent/?page={page}")
            if needle in r.text:
                return True
        return False
