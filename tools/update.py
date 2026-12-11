#!/usr/bin/env python3
"""
Refresh all data the homepage shows.

    python tools/update.py            # normal run (network)
    python tools/update.py --offline  # rebuild data/ from cached sources only

Sources
  1. content/homepage-content.xlsx (or a Google Sheet / OneDrive XLSX URL)
  2. content/List_of_publications.docx           (the Word publication list)
  3. ORCID public API                             (works, fundings, distinctions)
  4. OpenAlex API                                 (DOIs, citations, open-access links, new works)
  5. Crossref API                                 (DOIs for list entries OpenAlex could not match)
  6. Department news RSS                          (press and news items)
  7. Podcast RSS                                  (episodes)

Every source is optional: if one fails, the last good copy in data/ is kept,
so a temporary outage never empties the site.
"""
from __future__ import annotations

import argparse
import datetime as dt
import email.utils
import hashlib
import html
import io
import json
import os
import re
import sys
import time
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CACHE = DATA / "cache"
sys.path.insert(0, str(Path(__file__).resolve().parent))

import workbook  # noqa: E402
import publist   # noqa: E402

LOG: list[str] = []
STATUS: dict[str, dict] = {}
NOW = dt.datetime.now(dt.timezone.utc)


def log(msg: str):
    print(msg, flush=True)
    LOG.append(msg)


# ----------------------------------------------------------------------------
# small helpers
# ----------------------------------------------------------------------------
def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def save_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=False), encoding="utf-8")
    tmp.replace(path)


def sha1_file(path: Path) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def normalize_doi(d: str | None) -> str | None:
    if not d:
        return None
    d = d.strip()
    d = re.sub(r"^(https?://)?(dx\.)?doi\.org/", "", d, flags=re.I)
    d = re.sub(r"^doi:\s*", "", d, flags=re.I)
    d = d.strip().rstrip(".")
    return d.lower() if d.startswith("10.") else None


STOP = {"a", "an", "the", "of", "and", "in", "on", "for", "to", "with", "by", "at", "from",
        "der", "die", "das", "und", "im", "zur", "zum", "von", "ein", "eine", "is", "are", "as"}


def tokens(title: str) -> set[str]:
    t = publist.slug_title(title or "")
    return {w for w in t.split() if len(w) > 1 and w not in STOP}


def title_sim(a: str, b: str) -> float:
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    inter = len(ta & tb)
    jacc = inter / len(ta | tb)
    small = min(len(ta), len(tb))
    if small < 4:
        return 1.0 if publist.slug_title(a) == publist.slug_title(b) else jacc
    contain = inter / small
    # containment matters because the Word list sometimes drops subtitles
    return max(jacc, contain * 0.95 if small >= 5 else contain * 0.9)


def _norm_words(s: str) -> list[str]:
    return [w for w in publist.slug_title(s or "").split() if w not in STOP and len(w) > 1]


def venue_match(list_rec: dict, work: dict) -> bool:
    """Same journal? Compares the Word list's journal with the API's venue name."""
    a = _norm_words(list_rec.get("journal") or list_rec.get("venue") or "")
    b = _norm_words(work.get("venue") or "")
    if not a or not b:
        return False
    a, b = a[:6], b[:6]
    sa, sb = set(a), set(b)
    if sa <= sb or sb <= sa:          # "Science" vs "Science"; "Perception" vs "i-Perception" differ
        return " ".join(a) in " ".join(b) or " ".join(b) in " ".join(a)
    return len(sa & sb) / len(sa | sb) >= 0.6


def _surname(name: str) -> str:
    name = (name or "").strip()
    if "," in name:                   # "Grüter, T." (Word list)
        name = name.split(",")[0]
    else:                             # "Thomas Grüter" (API)
        name = name.split()[-1] if name.split() else ""
    return publist.slug_title(name).replace(" ", "")


def first_author_match(list_rec: dict, work: dict) -> bool:
    la = (list_rec.get("authors") or "").split("., ")[0]
    wa = (work.get("authors") or [""])[0] if work.get("authors") else ""
    a, b = _surname(la), _surname(wa)
    if not a or not b:
        return False
    tr = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})
    a, b = a.translate(tr), b.translate(tr)
    return a == b or a.replace("e", "") == b.replace("e", "")


def year_ok(y1, y2, slack=1) -> bool:
    if not y1 or not y2:
        return True
    try:
        return abs(int(y1) - int(y2)) <= slack
    except (TypeError, ValueError):
        return True


def strip_html(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


# ----------------------------------------------------------------------------
# HTTP layer (with a fixture mode for offline tests)
# ----------------------------------------------------------------------------
class Http:
    def __init__(self, fixtures: Path | None = None, offline: bool = False):
        self.fixtures, self.offline = fixtures, offline
        self.session = None
        if not offline and not fixtures:
            import requests
            self.session = requests.Session()
            self.session.headers["User-Agent"] = (
                "experimental-psychology.de homepage updater "
                f"(mailto:{CONFIG.get('contact_email_for_apis', '')})")

    def _fixture(self, url: str, params: dict | None):
        key = url + ("?" + "&".join(f"{k}={v}" for k, v in sorted((params or {}).items()))
                     if params else "")
        name = hashlib.sha1(key.encode()).hexdigest()[:16]
        # map by host/path keywords first (human-friendly fixture names)
        rules = [("pub.orcid.org", "works", "orcid_works.json"),
                 ("pub.orcid.org", "fundings", "orcid_fundings.json"),
                 ("pub.orcid.org", "distinctions", "orcid_distinctions.json"),
                 ("api.openalex.org/authors", "", "openalex_author.json"),
                 ("api.openalex.org/works", "", "openalex_works.json"),
                 ("api.crossref.org", "", "crossref.json"),
                 ("allgpsych/news", "", "news.xml"),
                 ("anchor.fm", "", "podcast.xml")]
        for host, part, fname in rules:
            if host in url and part in url:
                p = self.fixtures / fname
                if p.exists():
                    return p.read_bytes()
        p = self.fixtures / name
        if p.exists():
            return p.read_bytes()
        raise IOError(f"no fixture for {key}")

    def get(self, url, params=None, headers=None, timeout=40, retries=3):
        if self.offline:
            raise IOError("offline")
        if self.fixtures:
            return self._fixture(url, params)
        last = None
        for attempt in range(retries):
            try:
                r = self.session.get(url, params=params, headers=headers, timeout=timeout)
                if r.status_code == 429 or r.status_code >= 500:
                    wait = int(r.headers.get("Retry-After", "0") or 0) or (2 ** attempt * 3)
                    log(f"  … {r.status_code} from {url.split('?')[0]}, retrying in {wait}s")
                    time.sleep(min(wait, 60))
                    last = IOError(f"HTTP {r.status_code}")
                    continue
                r.raise_for_status()
                return r.content
            except Exception as exc:  # network error
                last = exc
                time.sleep(2 ** attempt)
        raise IOError(f"{url.split('?')[0]}: {last}")

    def get_json(self, url, params=None, headers=None):
        return json.loads(self.get(url, params=params, headers=headers).decode("utf-8"))

    def post_form(self, url, data, headers=None):
        if self.offline or self.fixtures:
            raise IOError("offline")
        r = self.session.post(url, data=data, headers=headers, timeout=30)
        r.raise_for_status()
        return r.json()


# ----------------------------------------------------------------------------
# 1. content workbook
# ----------------------------------------------------------------------------
def update_content(http: Http):
    url = CONFIG.get("content_workbook_url") or ""
    local = ROOT / CONFIG.get("content_workbook", "content/homepage-content.xlsx")
    src = None
    if url and not http.offline:
        try:
            blob = http.get(url, timeout=60)
            if blob[:2] != b"PK":
                raise IOError("download is not an .xlsx file (check sharing settings)")
            src = io.BytesIO(blob)
            log("content: downloaded workbook from URL")
        except Exception as exc:
            log(f"content: URL failed ({exc}); using {local.name}")
    if src is None and local.exists():
        src = local
    if src is None:
        log("content: no workbook found, keeping previous data/content.json")
        STATUS["content"] = {"ok": False}
        return load_json(DATA / "content.json", {})
    try:
        content = workbook.read_workbook(src)
    except Exception as exc:
        log(f"content: could not read workbook ({exc}); keeping previous data")
        STATUS["content"] = {"ok": False, "error": str(exc)}
        return load_json(DATA / "content.json", {})
    save_json(DATA / "content.json", content)
    STATUS["content"] = {"ok": True, "at": NOW.isoformat(timespec="seconds"),
                         "tabs": {k: (len(v) if isinstance(v, list) else 1) for k, v in content.items()}}
    return content


# ----------------------------------------------------------------------------
# 2. Word publication list
# ----------------------------------------------------------------------------
def update_publist():
    path = ROOT / CONFIG.get("publication_list_docx", "content/List_of_publications.docx")
    cached = load_json(DATA / "publist.json", None)
    if not path.exists():
        log("publication list: no Word file, using cached data/publist.json")
        STATUS["publist"] = {"ok": cached is not None, "source": "cache"}
        return (cached or {}).get("records", [])
    digest = sha1_file(path)
    if cached and cached.get("sha1") == digest and cached.get("parser") == PARSER_VERSION:
        STATUS["publist"] = {"ok": True, "source": "unchanged", "count": len(cached["records"])}
        log(f"publication list: unchanged ({len(cached['records'])} entries)")
        return cached["records"]
    try:
        records = publist.import_docx(path)
    except Exception as exc:
        log(f"publication list: import failed ({exc}); using cached data")
        STATUS["publist"] = {"ok": False, "error": str(exc)}
        return (cached or {}).get("records", [])
    if cached and len(records) < 0.8 * len(cached.get("records", [])):
        log(f"publication list: new import has only {len(records)} entries "
            f"(was {len(cached['records'])}); refusing to shrink, using cached data")
        STATUS["publist"] = {"ok": False, "error": "import shrank by >20%"}
        return cached["records"]
    save_json(DATA / "publist.json", {"sha1": digest, "parser": PARSER_VERSION,
                                      "imported": NOW.isoformat(timespec="seconds"),
                                      "records": records})
    STATUS["publist"] = {"ok": True, "source": "imported", "count": len(records)}
    log(f"publication list: imported {len(records)} entries")
    return records


PARSER_VERSION = 4


# ----------------------------------------------------------------------------
# 3. ORCID
# ----------------------------------------------------------------------------
def orcid_headers(http: Http):
    h = {"Accept": "application/json"}
    cid, secret = os.environ.get("ORCID_CLIENT_ID"), os.environ.get("ORCID_CLIENT_SECRET")
    if cid and secret and not http.fixtures:
        try:
            tok = http.post_form("https://orcid.org/oauth/token",
                                 {"client_id": cid, "client_secret": secret,
                                  "grant_type": "client_credentials", "scope": "/read-public"},
                                 headers={"Accept": "application/json"})
            h["Authorization"] = f"Bearer {tok['access_token']}"
        except Exception as exc:
            log(f"orcid: token request failed ({exc}); using anonymous API")
    return h


def _v(obj, *path):
    for p in path:
        if obj is None:
            return None
        obj = obj.get(p) if isinstance(obj, dict) else None
    return obj


def _date(d):
    if not d:
        return None
    y, m = _v(d, "year", "value"), _v(d, "month", "value")
    if not y:
        return None
    return f"{y}-{m}" if m else str(y)


def update_orcid(http: Http):
    orcid = CONFIG.get("orcid")
    prev = load_json(DATA / "orcid.json", {"works": [], "fundings": [], "distinctions": []})
    if not orcid:
        return prev
    base = f"https://pub.orcid.org/v3.0/{orcid}"
    try:
        hdr = orcid_headers(http)
        data = http.get_json(f"{base}/works", headers=hdr)
        works = []
        for g in data.get("group", []) or []:
            summaries = g.get("work-summary") or []
            if not summaries:
                continue
            s = sorted(summaries, key=lambda w: int(w.get("display-index") or 0), reverse=True)[0]
            ext = (_v(s, "external-ids", "external-id") or []) + (_v(g, "external-ids", "external-id") or [])
            doi = None
            for e in ext:
                if (e.get("external-id-type") or "").lower() == "doi":
                    doi = normalize_doi(e.get("external-id-value") or _v(e, "external-id-normalized", "value"))
                    if doi:
                        break
            y = _v(s, "publication-date", "year", "value")
            works.append({
                "title": _v(s, "title", "title", "value") or "",
                "year": int(y) if y and str(y).isdigit() else None,
                "date": _date(s.get("publication-date")),
                "doi": doi, "type": s.get("type"),
                "venue": _v(s, "journal-title", "value"),
                "url": _v(s, "url", "value"),
                "put_code": s.get("put-code")})
        out = {"works": works}
        for kind, key in (("fundings", "funding-summary"), ("distinctions", "distinction-summary")):
            try:
                d = http.get_json(f"{base}/{kind}", headers=hdr)
                items = []
                groups = d.get("group") or d.get("affiliation-group") or []
                for g in groups:
                    for s in g.get("summaries", []) or g.get(key, []) or []:
                        s = s.get(key, s)
                        items.append({
                            "title": _v(s, "title", "title", "value") or s.get("role-title") or "",
                            "organisation": _v(s, "organization", "name") or "",
                            "start": _date(s.get("start-date")), "end": _date(s.get("end-date")),
                            "type": s.get("type"), "url": _v(s, "url", "value") or ""})
                out[kind] = items
            except Exception as exc:
                log(f"orcid: {kind} not available ({exc})")
                out[kind] = prev.get(kind, [])
        out["fetched"] = NOW.isoformat(timespec="seconds")
        save_json(DATA / "orcid.json", out)
        STATUS["orcid"] = {"ok": True, "works": len(works), "at": out["fetched"]}
        log(f"orcid: {len(works)} works, {len(out['fundings'])} fundings, "
            f"{len(out['distinctions'])} distinctions")
        return out
    except Exception as exc:
        log(f"orcid: failed ({exc}); keeping previous copy")
        STATUS["orcid"] = {"ok": False, "error": str(exc), "last_ok": prev.get("fetched")}
        return prev


def orcid_details(http: Http, put_codes: list[int]):
    """Fetch contributors for a few ORCID-only works (bulk endpoint)."""
    orcid = CONFIG.get("orcid")
    out = {}
    if not put_codes or http.offline or http.fixtures:
        return out
    hdr = orcid_headers(http)
    for i in range(0, len(put_codes), 50):
        chunk = ",".join(str(p) for p in put_codes[i:i + 50])
        try:
            d = http.get_json(f"https://pub.orcid.org/v3.0/{orcid}/works/{chunk}", headers=hdr)
            for b in d.get("bulk", []):
                w = b.get("work") or {}
                names = [_v(c, "credit-name", "value") for c in (_v(w, "contributors", "contributor") or [])]
                out[w.get("put-code")] = [n for n in names if n]
        except Exception as exc:
            log(f"orcid: details failed ({exc})")
    return out


# ----------------------------------------------------------------------------
# 4. OpenAlex
# ----------------------------------------------------------------------------
OA_SELECT = ("id,doi,title,display_name,publication_year,publication_date,type,"
             "primary_location,best_oa_location,open_access,cited_by_count,authorships,biblio,is_retracted")


def _oa_work(w):
    loc = w.get("primary_location") or {}
    src = loc.get("source") or {}
    best = w.get("best_oa_location") or {}
    oa = w.get("open_access") or {}
    authors = []
    for a in w.get("authorships") or []:
        n = _v(a, "author", "display_name") or a.get("raw_author_name")
        if n:
            authors.append(n)
    b = w.get("biblio") or {}
    pages = "-".join(x for x in (b.get("first_page"), b.get("last_page")) if x)
    return {
        "openalex": (w.get("id") or "").rsplit("/", 1)[-1],
        "doi": normalize_doi(w.get("doi")),
        "title": html.unescape(w.get("title") or w.get("display_name") or ""),
        "year": w.get("publication_year"), "date": w.get("publication_date"),
        "type": w.get("type"), "venue": src.get("display_name"),
        "venue_type": src.get("type"),
        "volume": b.get("volume"), "issue": b.get("issue"), "pages": pages or None,
        "cited_by": w.get("cited_by_count") or 0,
        "oa_url": oa.get("oa_url") or best.get("pdf_url") or best.get("landing_page_url"),
        "is_oa": bool(oa.get("is_oa")),
        "authors": authors, "retracted": bool(w.get("is_retracted"))}


def update_openalex(http: Http):
    prev = load_json(DATA / "openalex.json", {"works": [], "author": {}})
    ids = CONFIG.get("openalex_authors") or []
    if isinstance(ids, str):
        ids = [ids]
    orcid = CONFIG.get("orcid")
    key = os.environ.get("OPENALEX_API_KEY", "").strip()
    mail = CONFIG.get("contact_email_for_apis", "")
    if not ids and not orcid:
        return prev
    common = {"select": OA_SELECT, "per_page": 200}
    if key:
        common["api_key"] = key
    elif mail:
        common["mailto"] = mail
    filters = []
    if ids:
        filters.append("author.id:" + "|".join(ids))
    if orcid:
        filters.append(f"author.orcid:{orcid}")
    works, ok_any = {}, False
    try:
        for flt in filters:
            cursor, pages = "*", 0
            while cursor and pages < 25:
                params = dict(common, filter=flt, sort="publication_date:desc")
                if key:
                    params["cursor"] = cursor
                try:
                    d = http.get_json("https://api.openalex.org/works", params=params)
                except Exception as exc:
                    log(f"openalex: {flt} failed ({exc})")
                    break
                ok_any = True
                for w in d.get("results", []):
                    ww = _oa_work(w)
                    works[ww["openalex"] or ww["doi"] or ww["title"]] = ww
                pages += 1
                cursor = (d.get("meta") or {}).get("next_cursor") if key else None
                if not key:
                    break   # without a key only the first page is allowed
        if not ok_any:
            raise IOError("no OpenAlex query succeeded")
        author = prev.get("author", {})
        if ids:
            try:
                p = {"select": "id,display_name,works_count,cited_by_count,summary_stats,counts_by_year"}
                if key:
                    p["api_key"] = key
                a = http.get_json(f"https://api.openalex.org/authors/{ids[0]}", params=p)
                ss = a.get("summary_stats") or {}
                author = {"works_count": a.get("works_count"), "cited_by_count": a.get("cited_by_count"),
                          "h_index": ss.get("h_index"), "i10_index": ss.get("i10_index"),
                          "counts_by_year": a.get("counts_by_year") or []}
            except Exception as exc:
                log(f"openalex: author stats failed ({exc})")
        full = bool(key)
        out = {"works": list(works.values()), "author": author, "complete": full,
               "fetched": NOW.isoformat(timespec="seconds")}
        if not full and prev.get("complete"):
            # keep the complete list from an earlier keyed run, add new first-page works
            known = {w.get("openalex") for w in prev["works"]}
            out["works"] = prev["works"] + [w for w in out["works"] if w.get("openalex") not in known]
            out["complete"] = True
        save_json(DATA / "openalex.json", out)
        STATUS["openalex"] = {"ok": True, "works": len(out["works"]), "keyed": bool(key),
                              "at": out["fetched"]}
        log(f"openalex: {len(out['works'])} works{' (first page only: add OPENALEX_API_KEY)' if not key else ''}")
        return out
    except Exception as exc:
        log(f"openalex: failed ({exc}); keeping previous copy")
        STATUS["openalex"] = {"ok": False, "error": str(exc), "last_ok": prev.get("fetched")}
        return prev


# ----------------------------------------------------------------------------
# 5. Crossref (DOI look-ups for unmatched list entries, cached)
# ----------------------------------------------------------------------------
def crossref_lookup(http: Http, recs: list[dict], limit: int):
    cache = load_json(CACHE / "crossref.json", {})
    mail = CONFIG.get("contact_email_for_apis", "")
    done = 0
    for r in recs:
        if done >= limit:
            break
        key = r["id"] + ":" + publist.slug_title(r["title"])[:60]
        c = cache.get(key)
        if c and (c.get("doi") or (NOW - dt.datetime.fromisoformat(c["at"])).days < 120):
            if c.get("doi"):
                r.setdefault("doi", c["doi"])
            continue
        if http.offline:
            continue
        params = {"query.bibliographic": f"{r['title']} {r.get('journal') or ''}".strip(),
                  "query.author": "Carbon", "rows": 3,
                  "select": "DOI,title,issued,container-title,type"}
        if mail:
            params["mailto"] = mail
        try:
            d = http.get_json("https://api.crossref.org/works", params=params)
            done += 1
        except Exception as exc:
            log(f"crossref: stopped ({exc})")
            break
        best = None
        for it in (d.get("message") or {}).get("items", []):
            t = (it.get("title") or [""])[0]
            y = (_v(it, "issued") or {}).get("date-parts", [[None]])[0][0]
            s = title_sim(r["title"], t)
            if s >= 0.9 and year_ok(r.get("year"), y):
                if not best or s > best[0]:
                    best = (s, normalize_doi(it.get("DOI")))
        cache[key] = {"doi": best[1] if best else None, "at": NOW.isoformat(timespec="seconds")}
        if best and best[1]:
            r.setdefault("doi", best[1])
        time.sleep(0.4)   # polite pool: ≤3 queries per second
    save_json(CACHE / "crossref.json", cache)
    if done:
        log(f"crossref: {done} look-ups")
    STATUS["crossref"] = {"ok": True, "lookups": done}


# ----------------------------------------------------------------------------
# merge publications
# ----------------------------------------------------------------------------
CORE_TYPES = {"journal", "editorial", "review", "book", "chapter", "proceedings", "article", "abstract", "thesis"}
OA_TYPE = {"article": "journal", "review": "journal", "letter": "journal", "editorial": "editorial",
           "book": "book", "book-chapter": "chapter", "preprint": "preprint", "proceedings-article": "proceedings",
           "journal-article": "journal", "edited-book": "book", "conference-paper": "proceedings",
           "report": "article", "other": None, "paratext": None, "erratum": None, "dataset": None,
           "peer-review": None, "dissertation": "thesis", "supplementary-materials": None}


def hidden_matcher(content):
    rules = [str(h.get("what") or "").strip() for h in content.get("hide", []) if h.get("what")]
    dois = {normalize_doi(r) for r in rules if normalize_doi(r)}
    frags = [publist.slug_title(r) for r in rules if not normalize_doi(r) and not r.startswith("http")]
    urls = {r for r in rules if r.startswith("http")}

    def is_hidden(rec):
        if rec.get("doi") and rec["doi"] in dois:
            return True
        if rec.get("link") and rec["link"] in urls:
            return True
        t = publist.slug_title(rec.get("title", ""))
        return any(f and f in t for f in frags)
    return is_hidden


def merge_publications(http: Http, base: list[dict], orcid: dict, openalex: dict, content: dict):
    pubcfg = CONFIG.get("publications", {})
    is_hidden = hidden_matcher(content)
    recs = [dict(r) for r in base]
    for r in recs:
        if r.get("doi"):
            r["doi"] = normalize_doi(r["doi"])

    # pool of API works, deduplicated by DOI / title
    pool: list[dict] = []
    by_doi: dict[str, dict] = {}
    for w in openalex.get("works", []):
        if w.get("retracted"):
            continue
        w = dict(w, src="openalex")
        pool.append(w)
        if w.get("doi"):
            by_doi[w["doi"]] = w
    for w in orcid.get("works", []):
        if w.get("doi") and w["doi"] in by_doi:
            by_doi[w["doi"]].setdefault("put_code", w.get("put_code"))
            by_doi[w["doi"]]["in_orcid"] = True
            continue
        dup = next((p for p in pool if title_sim(p["title"], w["title"]) >= 0.93
                    and year_ok(p.get("year"), w.get("year"))), None)
        if dup:
            dup["in_orcid"] = True
            dup.setdefault("doi", w.get("doi"))
            continue
        w = dict(w, src="orcid", in_orcid=True)
        pool.append(w)
        if w.get("doi"):
            by_doi[w["doi"]] = w

    # index pool by token for faster candidate search
    tok_index: dict[str, list[int]] = {}
    for i, w in enumerate(pool):
        for t in tokens(w["title"]):
            tok_index.setdefault(t, []).append(i)

    def best_match(r):
        if r.get("doi") and r["doi"] in by_doi:
            return by_doi[r["doi"]]
        tt = tokens(r["title"])
        if len(tt) < 2:
            return None
        cand = {}
        for t in tt:
            for i in tok_index.get(t, []):
                cand[i] = cand.get(i, 0) + 1
        best, bs = None, 0.0
        oa_best, oa_bs = None, 0.0
        slug_r = publist.slug_title(r["title"])
        for i, cnt in cand.items():
            if cnt < 2:
                continue
            w = pool[i]
            s = title_sim(r["title"], w["title"])
            slack = 1 if r.get("status") is None else 2
            if s >= 0.97:
                slack = 3                 # online-first vs. issue year
            if not year_ok(r.get("year"), w.get("year"), slack=slack):
                continue
            if s < 0.86 and r["type"] in ("journal", "editorial", "review"):
                # Titles worded differently in the Word list (or the API drops a
                # subtitle): accept only with independent evidence, i.e. the same
                # journal AND the same first author, year within one.
                same_venue = venue_match(r, w)
                same_first = first_author_match(r, w)
                slug_w = publist.slug_title(w["title"])
                prefix = len(tokens(w["title"])) >= 2 and slug_r.startswith(slug_w + " ")
                if same_venue and same_first and (s >= 0.55 or prefix) and year_ok(r.get("year"), w.get("year")):
                    s = 0.86
                elif same_first and s >= 0.8 and year_ok(r.get("year"), w.get("year"), slack=0):
                    s = 0.86
            if s > bs:
                best, bs = w, s
            if w.get("src") == "openalex" and s >= 0.86 and s > oa_bs:
                oa_best, oa_bs = w, s
        # prefer the OpenAlex record (it carries citations) over an ORCID-only
        # duplicate whose title happens to equal the Word list exactly
        if oa_best is not None:
            if best is not oa_best and best is not None and best.get("src") == "orcid":
                oa_best["in_orcid"] = True
            return oa_best
        return best if bs >= 0.86 else None

    matched_ids = set()
    n_match = 0
    # full publications claim API records first; abstracts and proceedings with the
    # same title (e.g. a conference abstract of a later article) must not take their DOI
    PRIMARY = {"journal", "editorial", "review", "book", "chapter"}
    ordered = [r for r in recs if r["type"] in PRIMARY] + \
              [r for r in recs if r["type"] in CORE_TYPES - PRIMARY]
    for r in ordered:
        w = best_match(r)
        if not w:
            continue
        if id(w) in matched_ids and r["type"] not in PRIMARY:
            continue
        n_match += 1
        matched_ids.add(id(w))
        if w.get("doi") and not r.get("doi"):
            r["doi"] = w["doi"]
        if w.get("src") == "openalex":
            r["cited_by"] = w.get("cited_by", 0)
            if w.get("oa_url"):
                r["oa_url"] = w["oa_url"]
            r["openalex"] = w.get("openalex")
        if w.get("in_orcid"):
            r["in_orcid"] = True
        # repair broken venue strings from the Word list (e.g. a single letter)
        if r["type"] in ("journal", "editorial", "review") and len((r.get("journal") or "").strip()) < 3 and w.get("venue"):
            r["journal"] = w["venue"]
            r["venue"] = w["venue"] + (r["venue"][len(r.get("journal") or ""):] if r.get("venue") else "")
    # one API record claimed by several journal entries of the Word list (the list
    # sometimes holds the same title twice, in different journals): keep it only
    # where the journal matches
    oa_by_id = {w.get("openalex"): w for w in pool if w.get("openalex")}
    orig_doi = {b["id"]: normalize_doi(b.get("doi")) for b in base}
    claims: dict[str, list[dict]] = {}
    for r in recs:
        if r.get("openalex") and r["type"] in ("journal", "editorial", "review"):
            claims.setdefault(r["openalex"], []).append(r)
    for oid, rs in claims.items():
        w = oa_by_id.get(oid)
        if len(rs) < 2 or not w:
            continue
        good = [r for r in rs if venue_match(r, w)]
        if not good:
            continue
        for r in rs:
            if r in good:
                continue
            for k in ("openalex", "cited_by", "oa_url"):
                r.pop(k, None)
            if r.get("doi") and r["doi"] == w.get("doi") and not orig_doi.get(r["id"]):
                r.pop("doi", None)
            n_match -= 1
    log(f"merge: matched {n_match} list entries to ORCID/OpenAlex records")

    # DOIs for still-unmatched articles via Crossref (limited per run)
    todo = [r for r in recs if r["type"] in ("journal", "editorial", "review", "chapter", "book")
            and not r.get("doi") and r.get("status") is None]
    if pubcfg.get("crossref_lookups", True):
        crossref_lookup(http, todo, int(pubcfg.get("crossref_limit", 60)))

    # new works that are not (yet) in the Word list
    from_year = int(pubcfg.get("auto_add_from_year") or (NOW.year - 1))
    allowed = set(pubcfg.get("auto_add_types") or ["journal", "editorial", "book", "chapter"])
    added = []
    existing_titles = [r["title"] for r in recs if r["type"] in CORE_TYPES]
    put_codes = []
    for w in pool:
        if id(w) in matched_ids:
            continue
        stype = OA_TYPE.get(w.get("type"), None)
        if w.get("src") == "openalex" and stype == "journal" and w.get("venue_type") not in (None, "journal"):
            stype = "proceedings"
        if stype not in allowed:
            continue
        if not w.get("year") or int(w["year"]) < from_year:
            continue
        if any(title_sim(w["title"], t) >= 0.86 for t in existing_titles):
            continue
        if w.get("src") == "openalex" and not w.get("in_orcid") and pubcfg.get("require_orcid_for_new", False):
            continue
        rec = {"id": "X" + hashlib.sha1((w.get("doi") or w["title"]).encode()).hexdigest()[:8],
               "type": stype, "year": int(w["year"]), "title": w["title"].rstrip("."),
               "authors": format_authors(w.get("authors") or []),
               "journal": w.get("venue") or "", "doi": w.get("doi"),
               "cited_by": w.get("cited_by", 0) if w.get("src") == "openalex" else None,
               "oa_url": w.get("oa_url"), "source": w["src"], "new": True}
        vol = w.get("volume")
        rec["venue"] = ", ".join(x for x in [w.get("venue") or "", (vol or "") + (f"({w['issue']})" if w.get("issue") else ""), w.get("pages") or ""] if x)
        if w.get("src") == "orcid" and w.get("put_code"):
            put_codes.append(w["put_code"])
            rec["_put"] = w["put_code"]
        added.append(rec)
        existing_titles.append(rec["title"])
    if put_codes:
        names = orcid_details(http, put_codes)
        for rec in added:
            if rec.get("_put") in names and not rec["authors"]:
                rec["authors"] = format_authors(names[rec["_put"]])
    for rec in added:
        rec.pop("_put", None)
        log(f"  + new publication: {rec['year']} {rec['title'][:90]} ({rec['source']})")
    recs.extend(added)

    before = len(recs)
    recs = [r for r in recs if not is_hidden(r)]
    if before != len(recs):
        log(f"merge: {before - len(recs)} entries hidden via the 'Hide' tab")
    STATUS["publications"] = {"total": len(recs), "matched": n_match, "added": len(added),
                              "with_doi": sum(1 for r in recs if r.get("doi"))}
    return recs, added


def format_authors(names: list[str]) -> str:
    """'Claus-Christian Carbon' -> 'Carbon, C.-C.' (APA-like)."""
    out = []
    for n in names[:20]:
        n = n.strip()
        if "," in n:
            out.append(n)
            continue
        parts = n.split()
        if len(parts) < 2:
            out.append(n)
            continue
        last = parts[-1]
        initials = " ".join("-".join(p[0] + "." for p in part.split("-") if p) for part in parts[:-1])
        out.append(f"{last}, {initials}")
    if len(names) > 20:
        out.append("et al.")
    if len(out) > 1:
        return ", ".join(out[:-1]) + ", & " + out[-1]
    return out[0] if out else ""


# ----------------------------------------------------------------------------
# 6./7. feeds
# ----------------------------------------------------------------------------
NS = {"itunes": "http://www.itunes.com/dtds/podcast-1.0.dtd"}


def parse_rss(blob: bytes):
    root = ET.fromstring(blob)
    items = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        pub = it.findtext("pubDate") or ""
        try:
            d = email.utils.parsedate_to_datetime(pub).date().isoformat()
        except Exception:
            d = None
        desc = strip_html(it.findtext("description") or "")
        dur = it.findtext("itunes:duration", namespaces=NS) or ""
        items.append({"title": strip_html(title), "link": link, "date": d,
                      "summary": desc[:400], "duration": dur.strip()})
    return items


def update_news(http: Http):
    url = (CONFIG.get("feeds") or {}).get("news_rss")
    store = load_json(DATA / "press_feed.json", {"items": []})
    if not url:
        return store
    try:
        items = parse_rss(http.get(url))
        known = {i["link"] for i in store["items"]}
        new = [dict(i, source="Department news") for i in items if i["link"] and i["link"] not in known]
        store["items"] = sorted(new + store["items"], key=lambda i: i.get("date") or "", reverse=True)
        store["fetched"] = NOW.isoformat(timespec="seconds")
        save_json(DATA / "press_feed.json", store)
        STATUS["news"] = {"ok": True, "new": len(new), "total": len(store["items"])}
        log(f"news feed: {len(new)} new item(s), {len(store['items'])} in archive")
    except Exception as exc:
        log(f"news feed: failed ({exc}); keeping archive")
        STATUS["news"] = {"ok": False, "error": str(exc)}
    return store


def update_podcast(http: Http):
    feeds = CONFIG.get("feeds") or {}
    url = feeds.get("podcast_rss")
    prev = load_json(DATA / "podcast.json", {"episodes": []})
    if not url and feeds.get("podcast_apple_id") and not http.offline:
        try:
            d = http.get_json("https://itunes.apple.com/lookup", params={"id": feeds["podcast_apple_id"]})
            url = (d.get("results") or [{}])[0].get("feedUrl")
        except Exception as exc:
            log(f"podcast: Apple lookup failed ({exc})")
    if not url:
        return prev
    try:
        eps = parse_rss(http.get(url))
        out = {"episodes": eps, "count": len(eps), "fetched": NOW.isoformat(timespec="seconds")}
        save_json(DATA / "podcast.json", out)
        STATUS["podcast"] = {"ok": True, "episodes": len(eps)}
        log(f"podcast: {len(eps)} episodes")
        return out
    except Exception as exc:
        log(f"podcast: failed ({exc}); keeping previous copy")
        STATUS["podcast"] = {"ok": False, "error": str(exc)}
        return prev


# ----------------------------------------------------------------------------
# main
# ----------------------------------------------------------------------------
CONFIG: dict = {}


def main(argv=None):
    global CONFIG
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--offline", action="store_true", help="no network; reuse cached sources")
    ap.add_argument("--fixtures", type=Path, help="read API responses from this folder (tests)")
    args = ap.parse_args(argv)
    CONFIG = load_json(ROOT / "config.json", {})
    http = Http(fixtures=args.fixtures, offline=args.offline)
    t0 = time.time()
    log(f"update started {NOW.isoformat(timespec='seconds')}")

    content = update_content(http)
    base = update_publist()
    orcid = update_orcid(http) if not args.offline else load_json(DATA / "orcid.json", {"works": []})
    openalex = update_openalex(http) if not args.offline else load_json(DATA / "openalex.json", {"works": []})
    pubs, added = merge_publications(http, base, orcid, openalex, content)
    save_json(DATA / "publications.json", {"generated": NOW.isoformat(timespec="seconds"),
                                           "records": pubs})
    if not args.offline:
        update_news(http)
        update_podcast(http)

    meta = load_json(DATA / "meta.json", {})
    meta.update({"checked_at": NOW.isoformat(timespec="seconds"), "status": STATUS,
                 "seconds": round(time.time() - t0, 1)})
    if added:
        meta["last_new_publications"] = [{"title": a["title"], "year": a["year"], "doi": a.get("doi")} for a in added]
    save_json(DATA / "meta.json", meta)

    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write("## Homepage data update\n\n")
            for k, v in STATUS.items():
                f.write(f"- **{k}**: {'ok' if v.get('ok', True) else 'FAILED'} "
                        f"{json.dumps({x: y for x, y in v.items() if x != 'ok'}, ensure_ascii=False)}\n")
            if added:
                f.write("\n### New publications added automatically\n\n")
                for a in added:
                    f.write(f"- {a['year']} — {a['title']} {('https://doi.org/' + a['doi']) if a.get('doi') else ''}\n")
                f.write("\nAdd them to your Word list when convenient; wrong ones go into the 'Hide' tab.\n")
    log(f"update finished in {time.time() - t0:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
