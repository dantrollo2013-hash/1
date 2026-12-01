"""Проверка допустимой длины описания и названия на форме add.

Открывает /tg_add/ через CDP, читает maxlength, не отправляет.
  python scripts/probe_limits.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.ws_test import connect  # noqa: E402

JS = """(() => {
  const f = document.querySelector('form.channel-fields');
  if (!f) return {err: 'no form'};
  const g = n => { const el = f.querySelector(n); return el ? {
    name: n, maxlength: el.maxLength, required: el.required,
    maxSuggested: el.getAttribute('data-max') } : {name: n, missing: true}; };
  return { title: g('input[name=title]'), desc: g('textarea[name=description]'),
           user: g('input[name=username]'), bodyLen: document.body.innerHTML.length };
})()"""


def main() -> int:
    ws = connect()
    try:
        ws.nav("https://all-catalog.ru/tg_add/")
        ws.wait_ready()
        res = ws.eval(JS)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        ml = (res.get("desc") or {}).get("maxlength")
        if ml in (None, -1, 0):
            print("textarea maxlength не задан — режем сами по TOTAL_MAX")
        else:
            print(f"ФАКТ: maxlength описания = {ml}")
        return 0
    finally:
        ws.close()


if __name__ == "__main__":
    raise SystemExit(main())
