#!/usr/bin/env python3
"""
Render the static site from data/*.json into index.html (+ legal pages),
and assemble the deployable folder _site/.

    python tools/build.py
"""
from __future__ import annotations

import datetime as dt
import html
import json
import math
import re
import shutil
import sys
from pathlib import Path

from markupsafe import Markup
from jinja2 import Environment, FileSystemLoader, select_autoescape

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = ROOT / "_site"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import netgraph  # noqa: E402
import ask as askindex  # noqa: E402
import publist  # noqa: E402

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def load(name, default):
    try:
        return json.loads((DATA / name).read_text(encoding="utf-8"))
    except Exception:
        return default


def fmt_date(d: str | None, with_day=True) -> str:
    if not d:
        return ""
    m = re.match(r"(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?", d)
    if not m:
        return d
    y, mo, da = m.groups()
    if mo and da and with_day:
        return f"{int(da)} {MONTHS[int(mo) - 1]} {y}"
    if mo:
        return f"{MONTHS[int(mo) - 1]} {y}"
    return y


def years(start: str, end: str) -> str:
    s, e = (start or "")[:4], (end or "")[:4]
    if s and e and s != e:
        return f"{s}–{e}"
    return s or e


def esc(s) -> str:
    return html.escape(str(s or ""), quote=True)


ME = re.compile(r"(Carbon,\s*C\.(?:\s*-?\s*C\.)?)")


def authors_html(a: str) -> str:
    a = esc(a)
    return ME.sub(r'<span class="me">\1</span>', a)


# ----------------------------------------------------------------------------
# publications
# ----------------------------------------------------------------------------
CATS = [  # chip key, label, record types
    ("articles", "Journal articles", {"journal", "editorial", "review"}),
    ("books", "Books and chapters", {"book", "chapter"}),
    ("proceedings", "Proceedings and reports", {"proceedings", "article", "preprint"}),
    ("abstracts", "Published abstracts", {"abstract"}),
    ("conference", "Conference contributions", {"conference"}),
    ("theses", "Theses", {"thesis"}),
]
TYPE2CAT = {t: k for k, _, ts in CATS for t in ts}


NOTE_RX = re.compile(r"\s*\[(?:HIGHLY CITED[^\]]*|HOT PAPER[^\]]*)\]", re.I)


def venue_html(p: dict) -> str:
    t = p["type"]
    p = dict(p, details=NOTE_RX.sub("", p.get("details") or ""), venue=NOTE_RX.sub("", p.get("venue") or ""))
    if t in ("journal", "editorial", "review", "abstract", "proceedings", "article") and p.get("journal"):
        out = f"<i>{esc(p['journal'])}</i>"
        if p.get("volume"):
            out += f", {esc(p['volume']).rstrip('.')}"
        det = re.sub(r"(\d)-(\d)", "\\1–\\2", (p.get("details") or "").strip()).rstrip(".")
        if det:
            out += esc(det) if det.startswith("(") else f", {esc(det)}"
        if p.get("venue") and not p.get("volume") and not det and p["venue"] != p["journal"]:
            rest = p["venue"][len(p["journal"]):].strip(" ,") if p["venue"].startswith(p["journal"]) else ""
            if rest:
                out += ", " + esc(rest)
        return out
    v = p.get("venue") or ""
    if t in ("conference", "invited", "public"):
        v = re.sub(r"\s*\(\d{1,2}\.[^()]*\d{4}[^()]*\)\.?\s*$", "", v).strip(" .")
    return esc(v)


def compile_theme(keywords: str):
    parts = []
    for k in [k.strip() for k in (keywords or "").split(";") if k.strip()]:
        kk = re.escape(k)
        parts.append(rf"\b{kk}" if len(k) >= 5 else rf"\b{kk}\b")
    return re.compile("|".join(parts), re.I) if parts else None


def prepare_pubs(records, themes, cfg):
    show_cites = (cfg.get("publications") or {}).get("show_citations", True)
    rx = [(t["key"], compile_theme(t.get("keywords", ""))) for t in themes]
    out = []
    for r in records:
        cat = TYPE2CAT.get(r["type"])
        if not cat:
            continue
        p = dict(r)
        p["cat"] = cat
        p["themes"] = [k for k, c in rx if c and c.search(r.get("title", ""))]
        p["authors_html"] = authors_html(r.get("authors", ""))
        p["venue_html"] = venue_html(r)
        links = []
        if r.get("doi"):
            p["href"] = "https://doi.org/" + r["doi"]
            links.append(("DOI", p["href"]))
        elif r.get("url"):
            p["href"] = r["url"]
        if r.get("oa_url") and r.get("oa_url") != p.get("href") and "doi.org" not in (r.get("oa_url") or ""):
            links.append(("Open access", r["oa_url"]))
        if not r.get("doi") and cat in ("articles", "books", "proceedings"):
            q = '"' + r.get("title", "")[:180] + '"'
            links.append(("Find", "https://scholar.google.com/scholar?q=" + _q(q)))
        p["links"] = links
        p["cites"] = r.get("cited_by") if show_cites and r.get("cited_by") else None
        if r.get("status") in ("in press", "accepted", "forthcoming") and not r.get("year"):
            p["year"] = None
        p["year_label"] = str(p["year"]) if p.get("year") else "In press"
        out.append(p)
    out.sort(key=lambda p: (p["year"] if p.get("year") else 9999, 1 if p.get("status") else 0, p.get("n") or 0), reverse=True)
    return out


def _q(s):
    from urllib.parse import quote_plus
    return quote_plus(s)


def group_by_year(pubs):
    groups, cur = [], None
    for p in pubs:
        lab = p["year_label"]
        if not cur or cur["label"] != lab:
            cur = {"label": lab, "items": []}
            groups.append(cur)
        cur["items"].append(p)
    return groups


# ----------------------------------------------------------------------------
# talks, projects, honours, press
# ----------------------------------------------------------------------------
KIND = {"keynote": "Keynote", "invited talk": "Invited talk", "public talk": "Public talk",
        "discussion": "Discussion", "chair": "Chair", "talk": "Talk", "poster": "Poster"}


def prepare_talks(records, extra, today):
    talks = []
    for r in records:
        if r["type"] not in ("invited", "public"):
            continue
        talks.append({"date": r.get("date") or (str(r.get("year")) if r.get("year") else ""),
                      "title": r.get("title", ""), "event": venue_html(r),
                      "kind": KIND.get(r.get("kind", ""), "Talk"), "year": r.get("year"),
                      "link": r.get("url")})
    for e in extra:
        if not e.get("title"):
            continue
        ev = ", ".join(x for x in (e.get("event"), e.get("place")) if x)
        talks.append({"date": e.get("date", ""), "title": e["title"], "event": esc(ev),
                      "kind": KIND.get((e.get("kind") or "talk").lower(), e.get("kind") or "Talk"),
                      "year": int(e["date"][:4]) if e.get("date", "")[:4].isdigit() else None,
                      "link": e.get("link")})
    talks.sort(key=lambda t: t["date"] or "", reverse=True)
    for t in talks:
        t["when"] = fmt_date(t["date"])
        t["upcoming"] = bool(t["date"]) and t["date"][:10] > today
    return talks


def prepare_projects(rows):
    cur, hi, allp = [], [], []
    for p in rows:
        if not p.get("title"):
            continue
        q = dict(p)
        q["years"] = years(p.get("start", ""), p.get("end", ""))
        allp.append(q)
        if (p.get("status") or "").lower() == "current":
            cur.append(q)
        elif (p.get("highlight") or "").lower() in ("yes", "y", "x", "ja"):
            hi.append(q)
    key = lambda q: (q.get("start") or "")
    cur.sort(key=lambda q: (q.get("end") or q.get("start") or "", q.get("start") or ""), reverse=True)
    hi.sort(key=key, reverse=True)
    allp.sort(key=key, reverse=True)
    order = ["Public research funding", "Industry & transfer", "Teaching & outreach", "Internal grants"]
    groups = {}
    for q in allp:
        groups.setdefault(q.get("category") or "Other", []).append(q)
    archive = [(k, groups[k]) for k in order if k in groups] + \
              [(k, v) for k, v in groups.items() if k not in order]
    return cur, hi, archive, len(allp)


def prepare_honours(rows):
    ranks = sorted([h for h in rows if (h.get("kind") or "") == "ranking"], key=lambda h: h.get("year", ""))
    others = sorted([h for h in rows if (h.get("kind") or "") != "ranking"],
                    key=lambda h: h.get("year", ""), reverse=True)
    spark = None
    pts = []
    for h in ranks:
        m = re.search(r"rank\s*#?\s*(\d+)", h.get("detail", ""), re.I)
        if m and h.get("year", "").isdigit():
            pts.append((int(h["year"]), int(m.group(1))))
    if len(pts) >= 2:
        W, H, pad = 240, 64, 8
        ys = [v for _, v in pts]
        lo, hi = min(ys), max(ys)
        span = max(hi - lo, 1)
        coords = []
        for i, (yr, v) in enumerate(pts):
            x = pad + i * (W - 2 * pad) / (len(pts) - 1)
            y = pad + (v - lo) / span * (H - 2 * pad - 14)   # lower rank = higher on the chart
            coords.append((round(x, 1), round(y, 1), yr, v))
        d = "M" + " L".join(f"{x},{y}" for x, y, _, _ in coords)
        spark = {"w": W, "h": H, "d": d, "pts": coords}
    rank_info = None
    if pts:
        rank_info = {"first": pts[0][0], "last": pts[-1][0], "best": min(v for _, v in pts),
                     "latest": pts[-1][1], "body": ranks[-1].get("body", ""), "title": ranks[-1].get("title", ""),
                     "field": re.sub(r",?\s*rank.*$", "", ranks[-1].get("detail", ""), flags=re.I)}
    return others, rank_info, spark


def prepare_press(feed_items, manual, hide_rules):
    items = []
    for i in feed_items:
        items.append({"date": i.get("date"), "title": i.get("title"), "link": i.get("link"),
                      "source": i.get("source") or "Department news"})
    for m in manual:
        if not m.get("title"):
            continue
        items.append({"date": m.get("date"), "title": m["title"], "link": m.get("link"),
                      "source": ", ".join(x for x in (m.get("outlet"), m.get("medium")) if x) or "Press"})
    frags = [publist.slug_title(h.get("what", "")) for h in hide_rules if h.get("what")]
    urls = {h.get("what") for h in hide_rules}
    items = [i for i in items if i.get("link") not in urls and
             not any(f and f in publist.slug_title(i["title"]) for f in frags)]
    seen, out = set(), []
    for i in sorted(items, key=lambda i: i.get("date") or "", reverse=True):
        k = i.get("link") or i["title"]
        if k in seen:
            continue
        seen.add(k)
        i["when"] = fmt_date(i.get("date"))
        out.append(i)
    return out


NOTABLE = ["Die Zeit", "Zeit", "Süddeutsche Zeitung", "Frankfurter Allgemeine", "Spiegel Online", "Der Spiegel",
           "Scientific American", "Bloomberg", "NBCnews", "The Conversation", "LiveScience.com", "ArsTechnica",
           "Nautil.us", "mailOnline", "ScienceDaily", "Sciences et avenir.fr", "Welt.de", "Tagesschau",
           "ARD Tagesthemen (mangelnde Maskenakzeptanz)", "ARD", "ZDF", "ARTE", "Nano (3sat)", "3sat",
           "Deutschlandfunk", "Deutschlandfunk Nova", "Bayern 2", "WDR5", "SWR", "NDR", "Ö1",
           "Schweizer Radio", "Deutsche Welle TV", "Mona Lisa in 3D (Nippon TV—Nationales Japanisches Fernsehen)",
           "Mona Lisa in 3D (TV Asahi)", "Mona Lisa in 3D (MSNBC)", "N-TV", "SternTV", "Apotheken-Umschau",
           "Neue Zürcher Zeitung", "Focus", "Stern", "Die Welt", "Handelsblatt", "taz", "Bild"]


def clean_outlet(o: str) -> str:
    o = o.split(";")[0]
    o = re.sub(r"\s*\((?:mangelnde|Nippon|TV Asahi|MSNBC).*$", "", o)
    o = re.sub(r"^Mona Lisa in 3D \(", "", o).rstrip(")")
    return o.strip()


def prepare_media(rows):
    order = ["Print", "Television", "Radio and podcasts", "Online"]
    by = {}
    for r in rows:
        by.setdefault(r.get("medium") or "Other", []).append(r)
    counts = [(m, len(by[m])) for m in order if m in by]
    names = {r["outlet"] for r in rows}
    notable, seen_keys = [], set()
    for n in NOTABLE:
        for r in rows:
            if r["outlet"] == n or r["outlet"].startswith(n + " ("):
                c = clean_outlet(r["outlet"])
                k = re.sub(r"^(die|der|das|the)\s+", "", c.lower())
                if k not in seen_keys:
                    seen_keys.add(k)
                    notable.append(c)
    groups = [(m, sorted({clean_outlet(r["outlet"]) for r in by[m]}, key=str.casefold)) for m in order if m in by]
    return counts, notable, groups, len(rows)


# ------------------------------------------------------------------ impact / numbers
def _nice_step(maxv: float, target=3) -> int:
    raw = max(maxv, 1) / target
    mag = 10 ** int(math.floor(math.log10(raw)))
    for m in (1, 2, 2.5, 5, 10):
        if m * mag >= raw:
            return int(max(1, m * mag))
    return int(10 * mag)


def _fmt_n(v) -> str:
    v = int(v or 0)
    if v >= 10000:
        return f"{v / 1000:.0f}K"
    return f"{v:,}"


def column_chart(points, current_year: int, unit: str, W=440, H=180):
    """Single-series column chart as SVG geometry (rendered by the template).
    points: [(year, value)], ordered. The current, unfinished year is drawn as an outline."""
    if len(points) < 3:
        return None
    L, R, T, B = 38, 4, 18, 22
    pw, ph = W - L - R, H - T - B
    n = len(points)
    slot = pw / n
    gap = max(2.0, slot * 0.22)
    bw = min(24.0, slot - gap)
    vmax = max(v for _, v in points) or 1
    step = _nice_step(vmax)
    top = math.ceil(vmax / step) * step
    ticks = [(round(T + ph - t / top * ph, 1), _fmt_n(t)) for t in range(0, top + 1, step)]
    full = [(y, v) for y, v in points if y < current_year]
    peak = max(full or points, key=lambda p: p[1])
    last_full = full[-1] if full else None
    label_every = max(1, math.ceil(36 / slot))
    bars = []
    for i, (yr, v) in enumerate(points):
        x = L + i * slot + (slot - bw) / 2
        h = v / top * ph
        y = T + ph - h
        r = min(4.0, h, bw / 2)
        d = (f"M{x:.1f},{T + ph:.1f}V{y + r:.1f}Q{x:.1f},{y:.1f} {x + r:.1f},{y:.1f}"
             f"H{x + bw - r:.1f}Q{x + bw:.1f},{y:.1f} {x + bw:.1f},{y + r:.1f}V{T + ph:.1f}Z") if h > 0 else ""
        partial = yr >= current_year
        tip = f"{yr}: {v:,} {unit}" + (" so far" if partial else "")
        show_year = (len(points) - 1 - i) % label_every == 0
        show_val = (yr, v) == peak or (last_full and (yr, v) == last_full)
        bars.append({"d": d, "x": round(x, 1), "cx": round(x + bw / 2, 1), "y": round(y, 1), "yr": yr, "v": v,
                     "vtxt": _fmt_n(v), "partial": partial, "tip": tip, "show_year": show_year,
                     "show_val": bool(show_val), "hx": round(L + i * slot, 1), "hw": round(slot, 1)})
    summary = (f"{unit.capitalize()} per year from {points[0][0]} to {points[-1][0]}; "
               f"highest {peak[1]:,} in {peak[0]}.")
    return {"w": W, "h": H, "l": L, "r": W - R, "t": T, "base": T + ph, "ticks": ticks, "bars": bars,
            "summary": summary, "rows": points, "has_partial": any(b["partial"] for b in bars),
            "current_year": current_year}


def _coauthor_count(records) -> int:
    tr = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "é": "e", "á": "a", "ć": "c"})
    seen = set()
    for r in records:
        for sur, ini in re.findall(r"([A-ZÄÖÜ][\w'’\- ]+?),\s*((?:[A-ZÄÖÜ]\.\s*-?\s*)+)", r.get("authors") or ""):
            key = (sur.strip().lower().translate(tr).replace(" ", ""), ini.strip()[:1])
            if key[0] not in ("carbon",):
                seen.add(key)
    return len(seen)


def prepare_impact(scholar: dict, oa: dict, pubs_raw: list, current_year: int):
    gs = scholar if (scholar.get("citations") or {}).get("all") else None
    author = oa.get("author") or {}
    if gs:
        kpis = {"source": "Google Scholar", "url": gs.get("url"), "as_of": fmt_date((gs.get("fetched") or "")[:10]),
                "since_year": gs.get("since_year"),
                "items": [("Citations", gs["citations"]), ("h-index", gs.get("h_index")),
                          ("i10-index", gs.get("i10_index"))]}
    elif author.get("cited_by_count"):
        kpis = {"source": "OpenAlex", "url": "https://openalex.org/authors/" + ((CFG_GLOBAL.get("openalex_authors") or [""])[0]),
                "as_of": fmt_date((oa.get("fetched") or "")[:10]), "since_year": None,
                "items": [("Citations", {"all": author.get("cited_by_count")}),
                          ("h-index", {"all": author.get("h_index")}), ("i10-index", {"all": author.get("i10_index")})]}
    else:
        kpis = None
    if kpis:
        kpis["items"] = [(lab, d) for lab, d in kpis["items"] if d and d.get("all")]

    # citations per year: Google Scholar, else OpenAlex
    cites, cites_src = [], None
    if gs and len(gs.get("by_year") or []) >= 3:
        cites = [(int(x["year"]), int(x.get("citations") or 0)) for x in gs["by_year"]]
        cites_src = "Google Scholar"
    elif author.get("counts_by_year"):
        cites = sorted((int(x["year"]), int(x.get("cited_by_count") or 0)) for x in author["counts_by_year"])
        cites_src = "OpenAlex"
    if cites:
        first = next((i for i, (_, v) in enumerate(cites) if v > 0), 0)
        cites = cites[first:]
        have = dict(cites)
        cites = [(y, have.get(y, 0)) for y in range(cites[0][0], max(cites[-1][0], current_year) + 1)]
        if cites and cites[-1][0] == current_year and cites[-1][1] == 0:
            cites = cites[:-1]
    chart_cites = column_chart(cites, current_year, "citations") if cites else None

    per_year = {}
    for r in pubs_raw:
        if r["type"] == "journal" and str(r.get("year") or "").isdigit():
            per_year[int(r["year"])] = per_year.get(int(r["year"]), 0) + 1
    arts = []
    if per_year:
        y0 = min(per_year)
        arts = [(y, per_year.get(y, 0)) for y in range(y0, max(max(per_year), current_year) + 1)]
        if arts[-1][0] == current_year and arts[-1][1] == 0:
            arts = arts[:-1]
    chart_arts = column_chart(arts, current_year, "journal articles") if arts else None

    works = [w for w in oa.get("works", []) if (w.get("type") or "") in ("article", "review", "letter", "book-chapter", "book")]
    more = []
    top1 = sum(1 for w in works if w.get("top1"))
    top10 = sum(1 for w in works if w.get("top10"))
    if top1:
        more.append((f"{top1}", "papers among the 1% most cited of their field and year", "OpenAlex"))
    if top10:
        more.append((f"{top10}", "papers among the 10% most cited of their field and year", "OpenAlex"))
    countries = set()
    for w in oa.get("works", []):
        countries.update(w.get("countries") or [])
    countries.discard("DE")
    if len(countries) >= 3:
        more.append((f"{len(countries)}", "countries besides Germany in which co-authors' institutions are based", "OpenAlex"))
    arts_oa = [w for w in works if (w.get("type") or "") in ("article", "review")]
    if len(arts_oa) >= 20 and any("is_oa" in w for w in arts_oa):
        share = round(100 * sum(1 for w in arts_oa if w.get("is_oa")) / len(arts_oa))
        more.append((f"{share}%", "of journal articles are openly accessible", "OpenAlex"))
    return {"kpis": kpis, "cites": chart_cites, "cites_src": cites_src, "arts": chart_arts, "more": more,
            "any": bool(kpis or chart_cites or chart_arts or more)}


# ------------------------------------------------------------------ collaboration map
COLLAB_TYPES = {"article", "review", "letter", "editorial", "book-chapter", "book", "conference-paper", "book-review"}


def _arc(b, c, bend=0.28):
    (x1, y1), (x2, y2) = b, c
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    dx, dy = x2 - x1, y2 - y1
    nx, ny = -dy, dx                      # normal; make it point upwards
    if ny > 0:
        nx, ny = -nx, -ny
    return f"M{x1:g},{y1:g}Q{mx + nx * bend:.1f},{my + ny * bend:.1f} {x2:g},{y2:g}"


def _map_svg(world, partners, home, view, scale, ident, label_bamberg=True):
    """One map view. scale = screen px per map unit (1 for the world view)."""
    vx, vy, vw, vh = view
    k = 1 / scale
    sp, r_land, r_part = 5.2 * k, 1.0 * k, 1.3 * k
    bx, by = world["bamberg"]
    out = [f'<svg class="map" viewBox="{vx:g} {vy:g} {vw:g} {vh:g}" role="img" aria-labelledby="{ident}-t" '
           f'preserveAspectRatio="xMidYMid meet"><title id="{ident}-t">'
           + ("Map of the world" if scale == 1 else "Map of Europe")
           + " with lines from Bamberg to the countries of co-authors</title>",
           f'<defs><pattern id="{ident}-dl" width="{sp:.3f}" height="{sp:.3f}" patternUnits="userSpaceOnUse">'
           f'<circle class="dot" cx="{sp / 2:.3f}" cy="{sp / 2:.3f}" r="{r_land:.3f}"/></pattern>'
           f'<pattern id="{ident}-dp" width="{sp:.3f}" height="{sp:.3f}" patternUnits="userSpaceOnUse">'
           f'<circle class="dot on" cx="{sp / 2:.3f}" cy="{sp / 2:.3f}" r="{r_part:.3f}"/></pattern>'
           f'<clipPath id="{ident}-clip"><rect x="{vx:g}" y="{vy:g}" width="{vw:g}" height="{vh:g}"/></clipPath></defs>',
           f'<g clip-path="url(#{ident}-clip)">']
    if ident == "mw":
        out.append(f'<g class="land" fill="url(#{ident}-dl)"><path id="map-land" d="{world["land"]}"/></g>')
    else:
        out.append(f'<use href="#map-land" fill="url(#{ident}-dl)"/>')
    out.append(f'<g class="partners" fill="url(#{ident}-dp)">')
    for code in [home] + [p["code"] for p in partners]:
        c = world["countries"].get(code)
        if c:
            if ident == "mw":
                out.append(f'<path id="map-c-{code}" d="{c["d"]}"/>')
            else:
                out.append(f'<use href="#map-c-{code}"/>')
    out.append('</g>')
    out.append('<g class="arcs">')
    far = max((math.dist((bx, by), p["c"]) for p in partners), default=1)
    for p in partners:
        dist = math.dist((bx, by), p["c"])
        delay = 0.15 + 1.1 * dist / far
        out.append(f'<path class="arc" data-c="{p["code"]}" pathLength="1" style="--d:{delay:.2f}s" '
                   f'stroke-width="{1.25 * k:.3f}" d="{_arc((bx, by), p["c"])}"/>')
    out.append('</g><g class="pts">')
    for p in partners:
        x, y = p["c"]
        r = p["r"] * k
        delay = 0.15 + 1.1 * math.dist((bx, by), p["c"]) / far + 0.5
        out.append(f'<circle class="pt" data-c="{p["code"]}" style="--d:{delay:.2f}s" cx="{x:g}" cy="{y:g}" r="{r:.2f}" '
                   f'stroke-width="{1.5 * k:.3f}"/>')
    out.append('</g>')
    # Bamberg: the centre, large, with a vertical leader line to its label at the top
    top = vy + 7 * k
    out.append(f'<g class="home" transform="translate({bx:g} {by:g})">'
               f'<line class="leader" x1="0" y1="{-(46 * k):.2f}" x2="0" y2="{top - by + 5 * k:.2f}" stroke-width="{k:.3f}"/>'
               f'<circle class="ring r3" r="{46 * k:.2f}" stroke-width="{k:.3f}"/>'
               f'<circle class="ring r2" r="{29 * k:.2f}" stroke-width="{1.2 * k:.3f}"/>'
               f'<circle class="core" r="{14 * k:.2f}" stroke-width="{2.5 * k:.3f}"/>')
    if label_bamberg:
        out.append(f'<text class="home-label" x="{6 * k:.2f}" y="{top - by + 9 * k:.2f}" '
                   f'style="font-size:{17 * k:.2f}px">Bamberg</text>')
    out.append('</g>')
    # hit areas last, so they sit on top
    out.append('<g class="hits">')
    for p in partners:
        x, y = p["c"]
        out.append(f'<circle class="hit" data-c="{p["code"]}" data-tip="{p["tip"]}" cx="{x:g}" cy="{y:g}" '
                   f'r="{max(p["r"] + 6, 12) * k:.2f}"><title>{p["tip"]}</title></circle>')
    out.append('</g></g></svg>')
    return "".join(out)


def prepare_collab(oa: dict, home="DE"):
    path = ROOT / "assets" / "map" / "world.json"
    if not path.exists():
        return None
    world = json.loads(path.read_text(encoding="utf-8"))
    counts: dict[str, int] = {}
    n_works = 0
    for w in oa.get("works", []):
        if (w.get("type") or "") not in COLLAB_TYPES:
            continue
        cs = set(w.get("countries") or [])
        if cs:
            n_works += 1
        for c in cs:
            counts[c] = counts.get(c, 0) + 1
    foreign = {c: n for c, n in counts.items() if c != home and c in world["countries"]}
    if len(foreign) < 3:
        return None
    top = max(foreign.values())
    partners = []
    for code, n in sorted(foreign.items(), key=lambda kv: (-kv[1], world["countries"][kv[0]]["name"])):
        c = world["countries"][code]
        partners.append({"code": code, "name": c["name"], "n": n, "c": c["c"],
                         "r": 2.6 + 9.5 * math.sqrt(n / top),
                         "tip": f'{c["name"]}: {n} joint publication{"s" if n != 1 else ""}'})
    eu = world["europe"]
    in_eu = [p for p in partners if eu[0] <= p["c"][0] <= eu[0] + eu[2] and eu[1] <= p["c"][1] <= eu[1] + eu[3]]
    world_view = [0, 0, world["width"], world["height"]]
    return {
        "world_svg": _map_svg(world, partners, home, world_view, 1.0, "mw"),
        "europe_svg": _map_svg(world, in_eu, home, eu, world["width"] / eu[2] * 0.5, "me") if len(in_eu) >= 2 else None,
        "partners": partners, "n_countries": len(partners), "home_n": counts.get(home, 0),
        "home_name": world["countries"].get(home, {}).get("name", home), "as_of": fmt_date((oa.get("fetched") or "")[:10]),
    }


def make_org_linker(links):
    """Jinja filter: wrap every known organisation name in a link (names from the
    Links tab, group 'Organisations'). Longest names win; text is escaped first."""
    pairs = [(esc(l["label"].strip()), l["url"].strip()) for l in links
             if (l.get("group") or "").strip().lower() in ("organisations", "organizations", "institutions")
             and l.get("label") and l.get("url")]
    pairs.sort(key=lambda p: len(p[0]), reverse=True)
    if not pairs:
        return lambda s: Markup(esc(s or ""))
    urls = dict(pairs)
    rx = re.compile("|".join(re.escape(n) for n, _ in pairs))

    def link(s):
        t = esc(s or "")
        return Markup(rx.sub(lambda m: f'<a class="org-link" href="{html.escape(urls[m.group(0)])}">{m.group(0)}</a>', t))
    return link


def print_context(ctx, pubs, talks, content, scholar, n_projects):
    """Extra data for the PDF documents."""
    gs = scholar if (scholar.get("citations") or {}).get("all") else None
    figures = [(f"{ctx['n_total']:,}", "publications"), (f"{ctx['n_journal']}", "peer-reviewed journal articles")]
    if gs:
        figures.append((f"{gs['citations']['all']:,}", "citations (Google Scholar)"))
        if (gs.get("h_index") or {}).get("all"):
            figures.append((str(gs["h_index"]["all"]), "h-index (Google Scholar)"))
    else:
        figures += [(f"{ctx['n_talks']}", "invited talks"), (f"{n_projects}", "funded projects")]
    cats = []
    for key, label, _ in CATS:
        items = [dict(p) for p in pubs if p["cat"] == key]
        if not items:
            continue
        for i, p in enumerate(items):
            p["num"] = len(items) - i
        years, cur = [], None
        for p in items:
            if cur is None or cur[0] != p["year_label"]:
                cur = (p["year_label"], [])
                years.append(cur)
            cur[1].append(p)
        cats.append({"label": label, "entries": items, "years": years})
    tk = [dict(t) for t in talks]
    for i, t in enumerate(tk):
        t["num"] = len(tk) - i
    talk_years, cur = [], None
    for t in tk:
        y = (t["date"] or "")[:4] or "Undated"
        if cur is None or cur[0] != y:
            cur = (y, [])
            talk_years.append(cur)
        cur[1].append(t)
    projects = [(k, v) for k, v in ctx["archive"]]
    return {"figures": figures, "cats": cats, "talks": tk, "talk_years": talk_years,
            "projects": projects, "memberships": _members(content, "science"),
            "commercial": _members(content, "commercial"), "societal": _members(content, "societal"),
            "as_of": fmt_date(dt.date.today().isoformat()),
            "pubs_file": "publications-CCC.pdf"}


def _with_date(g, oa):
    if g:
        g["as_of"] = fmt_date((oa.get("fetched") or "")[:10])
    return g


def _safe(fn, what):
    """Build an optional figure; a failure must never break the site."""
    try:
        return fn()
    except Exception as exc:
        print(f"{what}: skipped ({exc})")
        return None


def _members(content: dict, kind: str) -> list[dict]:
    """Rows of the Memberships tab by group: 'science' (or empty), 'commercial',
    'societal' (the older group 'beyond' counts as societal)."""
    def group(m):
        g = (m.get("group") or "science").strip().lower()
        return "societal" if g == "beyond" else g
    return [m for m in content.get("memberships", []) if group(m) == kind]


def asset_versions() -> dict:
    """Short content hashes for CSS/JS. They go into the links as ?v=..., so browsers
    load the new file after every change instead of an old cached copy."""
    import hashlib
    out = {}
    for key, rel in (("css", "assets/css/site.css"), ("js", "assets/js/site.js")):
        f = ROOT / rel
        out[key] = hashlib.sha1(f.read_bytes()).hexdigest()[:10] if f.exists() else "1"
    return out


def kanizsa_svg() -> str:
    """Kanizsa triangle: three 'pac-man' inducers whose 60° cut-outs align to an
    illusory, downward-pointing triangle. Each inducer starts rotated (--from)
    and turns into place once (CSS animation, skipped for reduced motion)."""
    import math
    s = 620.0
    h = s * math.sqrt(3) / 2
    r = 0.27 * s
    pad = r + 4
    A, B, C = (pad, pad), (pad + s, pad), (pad + s / 2, pad + h)
    W, H = s + 2 * pad, h + 2 * pad
    c30, s30 = math.cos(math.radians(30)) * r, math.sin(math.radians(30)) * r
    d = f"M0,0 L{c30:.2f},{s30:.2f} A{r:.2f},{r:.2f} 0 1 1 {c30:.2f},{-s30:.2f} Z"
    parts = []
    for i, ((x, y), ang, fr) in enumerate(zip((A, B, C), (30, 150, -90), (-124, 101, 208))):
        parts.append(
            f'<g transform="translate({x:.2f} {y:.2f})"><g class="inducer" style="--i:{i};--from:{fr}deg">'
            f'<circle r="{r:.2f}" fill="none"/><path class="disc" transform="rotate({ang})" d="{d}"/></g></g>')
    return (f'<svg class="kanizsa" viewBox="0 0 {W:.0f} {H:.0f}" role="img" aria-labelledby="kz-t">'
            f'<title id="kz-t">Kanizsa triangle: three black discs with wedge-shaped cut-outs. '
            f'Most viewers see a bright white triangle that is not drawn.</title>{"".join(parts)}</svg>')


# ----------------------------------------------------------------------------
CFG_GLOBAL: dict = {}


def main():
    global CFG_GLOBAL
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    CFG_GLOBAL = cfg
    content = load("content.json", {})
    prof = content.get("profile", {})
    pubs_raw = load("publications.json", {"records": []})["records"]
    feed = load("press_feed.json", {"items": []})
    podcast = load("podcast.json", {"episodes": []})
    oa = load("openalex.json", {"author": {}})
    scholar = load("scholar.json", {})
    meta = load("meta.json", {})
    today = dt.date.today().isoformat()

    themes = content.get("research", [])
    pubs = prepare_pubs(pubs_raw, themes, cfg)
    chip_counts = {k: sum(1 for p in pubs if p["cat"] == k) for k, _, _ in CATS}
    chips = [(k, lab, chip_counts[k]) for k, lab, _ in CATS if chip_counts[k]]
    theme_counts = {t["key"]: sum(1 for p in pubs if t["key"] in p["themes"] and p["cat"] == "articles")
                    for t in themes}
    groups = group_by_year(pubs)

    # selected publications (title fragments from the workbook)
    selected = []
    for s in content.get("selected", []):
        frag = publist.slug_title(s.get("title_contains", ""))
        if not frag:
            continue
        hit = next((p for p in pubs if p["cat"] in ("articles", "books") and frag in publist.slug_title(p["title"])), None)
        if hit and hit not in selected:
            hit = dict(hit, note=s.get("note", ""))
            selected.append(hit)

    n_journal = sum(1 for r in pubs_raw if r["type"] == "journal")
    n_conf = chip_counts.get("conference", 0)
    talks = prepare_talks(pubs_raw, content.get("talks_extra", []), today)
    n_invited = sum(1 for r in pubs_raw if r["type"] == "invited")
    upcoming = [t for t in talks if t["upcoming"]]
    upcoming.sort(key=lambda t: t["date"])
    recent = [t for t in talks if not t["upcoming"]][: (cfg.get("display") or {}).get("talks_initial", 12)]
    talk_years = []
    for t in talks:
        y = t["date"][:4] or "Undated"
        if not talk_years or talk_years[-1][0] != y:
            talk_years.append((y, []))
        talk_years[-1][1].append(t)

    facts = []
    n_total = sum(1 for r in pubs_raw if r["type"] in ("journal", "editorial", "review", "book", "chapter",
                                                        "proceedings", "article", "abstract", "thesis"))
    for f in content.get("facts", []):
        v = f.get("value", "")
        v = v.replace("{journal_count}", str(n_journal)).replace("{invited_count}", str(n_invited))
        lab = f.get("label", "").lower()
        if lab == "publications" and n_total >= 500:
            v = f"{n_total // 50 * 50}+"
        gs = scholar if (scholar.get("citations") or {}).get("all") else None
        if gs and "scholar" in lab:
            if "h-index" in lab and (gs.get("h_index") or {}).get("all"):
                v = str(gs["h_index"]["all"])
            elif "i10" in lab and (gs.get("i10_index") or {}).get("all"):
                v = str(gs["i10_index"]["all"])
            elif "citation" in lab:
                v = f"{gs['citations']['all']:,}"
        facts.append({"label": f.get("label", ""), "value": v, "note": f.get("note", "")})

    positions = content.get("positions", [])
    pos_current = [p for p in positions if p.get("group") == "current"]
    pos_past = [p for p in positions if p.get("group") == "past"]
    pos_edu = [p for p in positions if p.get("group") == "education"]

    links = content.get("links", [])
    link_groups = {}
    for l in links:
        link_groups.setdefault(l.get("group") or "Links", []).append(l)

    cur_projects, hi_projects, archive, n_projects = prepare_projects(content.get("projects", []))
    honours, rank_info, spark = prepare_honours(content.get("honours", []))
    press = prepare_press(feed.get("items", []), content.get("press", []), content.get("hide", []))
    media_counts, notable, media_groups, n_outlets = prepare_media(content.get("media_archive", []))

    eps = podcast.get("episodes") or []
    pod = {"count": podcast.get("count") or len(eps), "title": podcast.get("title") or "Die Bamberger Psychokalypse",
           "episodes": [dict(e, when=fmt_date(e.get("date"))) for e in eps[:4]],
           "first": (eps[-1]["date"][:4] if eps and eps[-1].get("date") else "2020"),
           "last": (eps[0]["date"][:4] if eps and eps[0].get("date") else (podcast.get("last") or "")[:4])}

    updated = meta.get("checked_at") or dt.datetime.now(dt.timezone.utc).isoformat()
    ask_built = _safe(lambda: askindex.build_index(pubs_raw, oa), "ask index")
    ask = None
    if ask_built:
        ask = {"url": f"assets/data/ask-index.json?v={askindex.version(ask_built[0])}", "n": ask_built[1],
               "ai_mb": round(askindex.ai_bytes() / 1e6) if ask_built[2] else None}
    ctx = dict(
        cfg=cfg, p=prof, links=links, link_groups=link_groups, facts=facts,
        pos_current=pos_current, pos_past=pos_past, pos_edu=pos_edu,
        themes=themes, theme_counts=theme_counts,
        selected=selected, groups=groups, chips=chips, n_pubs=len(pubs), n_total=n_total,
        n_journal=n_journal, n_conf=n_conf,
        initial=(cfg.get("display") or {}).get("publications_initial", 40),
        cur_projects=cur_projects, hi_projects=hi_projects, archive=archive, n_projects=n_projects,
        honours=honours, rank=rank_info, spark=spark,
        editorial=content.get("editorial", []), boards=content.get("boards", []),
        memberships=_members(content, "science"),
        commercial=_members(content, "commercial"),
        societal=_members(content, "societal"),
        upcoming=upcoming, recent=recent, talk_years=talk_years, n_talks=len(talks),
        press=press, press_initial=(cfg.get("display") or {}).get("press_initial", 8),
        topics=content.get("media_topics", []), media_counts=media_counts, notable=notable,
        media_groups=media_groups, n_outlets=n_outlets, pod=pod,
        oa=oa.get("author") or {}, impact=prepare_impact(scholar, oa, pubs_raw, dt.date.today().year),
        collab=prepare_collab(oa),
        topicnet=_safe(lambda: _with_date(netgraph.topic_graph(oa), oa), "topic network"),
        journalpie=_safe(lambda: netgraph.journal_pie(pubs_raw), "journal pie chart"),
        peoplenet=_safe(lambda: netgraph.coauthor_graph(pubs_raw), "co-author network"),
        updated=fmt_date(updated[:10]), updated_iso=updated[:10],
        year=dt.date.today().year, today=today, kanizsa=kanizsa_svg(),
        asset_v=asset_versions(), ask=ask,
    )

    env = Environment(loader=FileSystemLoader(ROOT / "templates"),
                      autoescape=select_autoescape(["html", "xml"]), trim_blocks=True, lstrip_blocks=True)
    env.filters["fmt_date"] = fmt_date
    env.filters["nl2br"] = lambda s: (esc(s).replace("\n", "<br>"))
    env.filters["orgs"] = make_org_linker(links)

    # deployable folder (assets first: the PDF step needs the fonts)
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    shutil.copytree(ROOT / "assets", OUT / "assets", ignore=shutil.ignore_patterns("map"))
    if ask_built:                     # data for the "Ask" box (loaded only when a visitor uses it)
        (OUT / "assets" / "data").mkdir(parents=True, exist_ok=True)
        (OUT / "assets" / "data" / "ask-index.json").write_text(ask_built[0], encoding="utf-8")
        if ask_built[2]:
            (OUT / "assets" / "data" / "ask-vectors.bin").write_bytes(ask_built[2])

    # PDF downloads (CV, publication list)
    ctx["downloads"] = {}
    try:
        import pdfs
        ctx["downloads"] = pdfs.make_pdfs(env, dict(ctx, **print_context(ctx, pubs, talks, content, scholar,
                                                                           n_projects)),
                                          OUT, ROOT / "content")
    except Exception as exc:          # never let the PDFs break the site
        print(f"pdf: skipped ({exc})")

    pages = {"index.html": "index.html", "impressum.html": "impressum.html",
             "datenschutz.html": "datenschutz.html", "404.html": "404.html"}
    for out, tpl in pages.items():
        (ROOT / out).write_text(env.get_template(tpl).render(**ctx, page=out), encoding="utf-8")

    site = cfg.get("site_url", "").rstrip("/")
    (ROOT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f'  <url><loc>{site}/</loc><lastmod>{updated[:10]}</lastmod></url>\n'
        f'  <url><loc>{site}/impressum.html</loc></url>\n  <url><loc>{site}/datenschutz.html</loc></url>\n</urlset>\n',
        encoding="utf-8")
    (ROOT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {site}/sitemap.xml\n", encoding="utf-8")

    for f in ["index.html", "impressum.html", "datenschutz.html", "404.html", "sitemap.xml", "robots.txt",
              "favicon.svg", "favicon.ico", "apple-touch-icon.png", "CNAME"]:
        if (ROOT / f).exists():
            shutil.copy2(ROOT / f, OUT / f)
    # forwarding pages for the old site's addresses (never overwrite a real page)
    for old, target in (cfg.get("redirects") or {}).items():
        if (OUT / old).exists() or "/" in old:
            continue
        url = target if target.startswith("http") else f"{site}/{target.lstrip('./')}"
        (OUT / old).write_text(
            '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
            f'<title>Moved</title><meta http-equiv="refresh" content="0; url={html.escape(target)}">'
            f'<link rel="canonical" href="{html.escape(url)}"><meta name="robots" content="noindex">'
            '</head><body><p>This page has moved to '
            f'<a href="{html.escape(target)}">{html.escape(url)}</a>.</p></body></html>\n',
            encoding="utf-8")
    print(f"built: {len(pubs)} publications, {len(talks)} talks, {n_projects} projects, "
          f"{len(press)} press items -> {OUT.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
