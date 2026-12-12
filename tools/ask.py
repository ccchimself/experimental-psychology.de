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


def build_index(records: list[dict], oa: dict) -> tuple[str, int, bytes | None] | None:
    works = {w.get("openalex"): w for w in (oa.get("works") or []) if w.get("openalex")}
    docs, sources = [], []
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
        sources.append(w)
    if len(docs) < 5:
        return None
    data = {"n": len(docs), "docs": docs}
    vectors = None
    try:
        vectors = _vectors(docs, sources)
    except Exception as exc:                        # the box still works with words
        print(f"ask: language model skipped ({exc})")
    if vectors:
        data["ai"] = _ai_files(vectors)
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return text, len(docs), vectors


def ai_bytes() -> int:
    """Download size of the language model for a first-time visitor."""
    import ai
    return sum((ai.AI / n).stat().st_size for n in ("ort.wasm.bundle.min.js", "ort-wasm.bin", "model.bin", "vocab.txt"))


def _ai_files(vectors: bytes) -> dict:
    import ai
    files = {"ort": ["ort-loader.js", "ort.wasm.bundle.min.js"], "wasm": ["ort-wasm.bin"],
             "model": ["model.bin"], "vocab": ["vocab.txt"]}
    out, total = {}, len(vectors)
    for key, names in files.items():
        h = hashlib.sha1()
        for n in names:
            b = (ai.AI / n).read_bytes()
            h.update(b)
            total += len(b) if n != "ort-loader.js" else 0
        out[key] = f"assets/ai/{names[0]}?v={h.hexdigest()[:10]}"
    out["vectors"] = f"assets/data/ask-vectors.bin?v={version(vectors.hex())}"
    out["dim"], out["bytes"] = ai.DIM, total
    return out


def _vectors(docs: list[dict], sources: list[dict]) -> bytes | None:
    """One sentence vector per paper: title + abstract where OpenAlex has the
    abstract (computed in update.py), else title + keywords and topics (here)."""
    import ai
    if not ai.available():
        return None
    import numpy as np
    cache_file = ai.ROOT / "data" / "ai-vectors.json"
    try:
        cache = json.loads(cache_file.read_text(encoding="utf-8"))
    except Exception:
        cache = {}
    keep, enc, made, rows = {}, None, 0, []
    for d, w in zip(docs, sources):
        if w.get("vec") and ai.current(w.get("vec_key")):
            rows.append(ai.unpack(w["vec"]))
            continue
        text = d["t"] + (". " + d["k"] if d["k"] else "")
        k = ai.text_key(text)
        if k in cache:
            packed = cache[k]
        else:
            if enc is None:
                enc = ai.Encoder()
            packed, made = ai.pack(enc.encode(text)), made + 1
        keep[k] = packed
        rows.append(ai.unpack(packed))
    m = np.vstack(rows).astype(np.float32)
    m /= np.linalg.norm(m, axis=1, keepdims=True)
    scale = np.abs(m).max(axis=1).astype(np.float32)
    q = np.clip(np.rint(m / scale[:, None] * 127), -127, 127).astype(np.int8)
    cache_file.write_text(json.dumps(keep, separators=(",", ":"), sort_keys=True), encoding="utf-8")
    if made:
        print(f"ask: {made} new title vectors")
    return scale.astype("<f4").tobytes() + q.tobytes()


def version(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:10]
