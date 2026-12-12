"""Index for the "Ask" box on the homepage.

Visitors describe a topic in a sentence; the page ranks CCC's publications by the
words they share with titles, OpenAlex keywords and topics, and abstracts. The
ranking runs in the visitor's browser (assets/js/site.js). This module only
writes the data it needs: one small JSON file, rebuilt on every run.

Abstracts are stored as an unordered list of content words (see update.py), so
the index helps matching without republishing the abstracts themselves.
"""
from __future__ import annotations

import hashlib
import json
import re

# record types that count as papers a visitor may want to read
TYPES = {
    "journal": "Journal article", "review": "Review", "editorial": "Editorial",
    "book": "Book", "chapter": "Book chapter", "proceedings": "Proceedings paper",
    "article": "Article", "preprint": "Preprint", "thesis": "Thesis",
}

_SPLIT = re.compile(r"(?<=\.),\s+(?=[A-ZÄÖÜ])|\s+&\s+|,\s*&\s*")


def _authors(a: str) -> list[str]:
    """'Leder, H., Belke, B. & Carbon, C. C.' -> ['Leder, H.', 'Belke, B.', 'Carbon, C. C.']"""
    parts = [p.strip(" ,&") for p in _SPLIT.split(a or "") if p and p.strip(" ,&")]
    if len(parts) > 3:
        parts = parts[:3] + ["et al."]
    return parts


def _venue(v: str) -> str:
    return "i-Perception" if v.strip().lower() == "i-perception" else v.strip()


def build_index(records: list[dict], oa: dict) -> tuple[str, int] | None:
    works = {w.get("openalex"): w for w in (oa.get("works") or []) if w.get("openalex")}
    docs = []
    for r in records:
        label = TYPES.get(r.get("type"))
        title = (r.get("title") or "").strip()
        if not label or not title:
            continue
        w = works.get(r.get("openalex")) or {}
        doi = r.get("doi") or w.get("doi") or ""
        href = ("https://doi.org/" + doi) if doi else (r.get("url") or "")
        oa_url = r.get("oa_url") or (w.get("oa_url") if w.get("is_oa") else None) or ""
        if w:
            is_oa = 1 if (w.get("is_oa") or oa_url) else 0
        else:
            is_oa = 1 if oa_url else None          # unknown without an OpenAlex record
        if is_oa and not oa_url:
            oa_url = href
        cites = r.get("cited_by")
        if cites is None and w:
            cites = w.get("cited_by")
        kw = list(w.get("keywords") or []) + [t.get("name", "") for t in (w.get("topics") or [])]
        year = r.get("year") if not r.get("status") else None
        docs.append({
            "t": title,
            "a": _authors(r.get("authors", "")),
            "v": _venue(r.get("journal") or r.get("venue") or ""),
            "y": year or "",
            "s": r.get("status") or "",
            "ty": label,
            "u": href,
            "d": doi,
            "o": oa_url,
            "oa": is_oa,
            "c": cites,
            "k": "; ".join(x for x in kw if x),
            "w": w.get("abstract_terms") or "",
        })
    if len(docs) < 5:
        return None
    text = json.dumps({"n": len(docs), "docs": docs}, ensure_ascii=False, separators=(",", ":"))
    return text, len(docs)


def version(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:10]
