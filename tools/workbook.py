"""Read content/homepage-content.xlsx into plain Python structures.

Every tab becomes a list of row dicts keyed by the (lower-cased) header row.
The 'Profile' tab becomes a single dict (key -> value). Rows with show = no
are dropped. Empty rows are ignored.
"""
from __future__ import annotations

import datetime as dt
import re

from openpyxl import load_workbook

SKIP_TABS = {"read me", "readme", "anleitung"}


def _key(s) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(s or "").strip().lower()).strip("_")


def _val(v):
    if v is None:
        return ""
    if isinstance(v, dt.datetime):
        return v.date().isoformat() if (v.hour, v.minute, v.second) == (0, 0, 0) else v.isoformat()
    if isinstance(v, dt.date):
        return v.isoformat()
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def read_workbook(src) -> dict:
    wb = load_workbook(src, data_only=True, read_only=True)
    out: dict = {}
    for ws in wb.worksheets:
        name = _key(ws.title)
        if ws.title.strip().lower() in SKIP_TABS:
            continue
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue
        head = [_key(h) for h in rows[0]]
        if name == "profile":
            prof = {}
            for r in rows[1:]:
                if r and r[0]:
                    prof[_key(r[0])] = _val(r[1] if len(r) > 1 else "")
            out[name] = prof
            continue
        items = []
        for r in rows[1:]:
            if not r or all(v in (None, "") for v in r):
                continue
            d = {h: _val(v) for h, v in zip(head, r) if h}
            if d.get("show", "yes").strip().lower() in ("no", "n", "nein", "0", "false"):
                continue
            items.append(d)
        out[name] = items
    return out


if __name__ == "__main__":
    import json, sys
    print(json.dumps(read_workbook(sys.argv[1]), ensure_ascii=False, indent=1)[:3000])
