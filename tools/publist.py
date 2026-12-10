"""
Import CCC's Word publication list ("List_of_publications-CCC.docx") into
structured JSON records.

The Word file is converted to Markdown with pandoc (installed via the
`pypandoc_binary` package or a system pandoc). Pandoc keeps italics, which
the list uses consistently: journal names are italic in articles, titles are
italic in talks/conference contributions and book titles are italic in
books/chapters.

Usage (stand-alone):
    python tools/publist.py content/List_of_publications.docx  > /tmp/pubs.json
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

# --------------------------------------------------------------------------
# Section headings in the Word list -> (record id prefix, record type)
# --------------------------------------------------------------------------
SECTIONS = [
    ("peer-reviewed journals", "J", "journal"),
    ("editorials", "E", "editorial"),
    ("other publications", "A", "abstract"),          # WoS-listed abstracts
    ("further publications (varia 1)", "P", "proceedings"),
    ("further publications (varia 2)", "V", "article"),
    ("public discussions", "D", "public"),
    ("scientific podcasts", "PC", "podcast"),
    ("books", "B", "book"),
    ("book chapters", "C", "chapter"),
    ("book reviews", "R", "review"),
    ("theses", "T", "thesis"),
    ("conference contributions", "K", "conference"),
    ("invited presentations", "I", "invited"),
    ("public symposiums", "S", "public"),
    ("contact information", None, None),
]

# record types whose *venue* is italic (APA journal style)
VENUE_ITALIC = {"journal", "editorial", "abstract", "proceedings", "article", "review"}
# record types whose *title* is italic (talks, books)
TITLE_ITALIC = {"conference", "invited", "public", "podcast", "book", "thesis"}

ABBREV = {"st", "dr", "prof", "vol", "no", "nr", "pp", "ed", "eds", "hrsg", "s",
          "e.g", "i.e", "vs", "ca", "inc", "ltd", "co", "jr", "u.s", "u.k", "et al"}


def docx_to_markdown(path: str | Path) -> str:
    """Convert a .docx to Markdown (no smart-punctuation escapes)."""
    args = ["-f", "docx", "-t", "markdown-smart", "--wrap=none"]
    exe = shutil.which("pandoc")
    if exe:
        return subprocess.run([exe, str(path), *args], check=True,
                              capture_output=True, text=True).stdout
    try:
        import pypandoc  # type: ignore
        return pypandoc.convert_file(str(path), "markdown-smart",
                                     extra_args=["--wrap=none"])
    except ImportError as exc:  # pragma: no cover
        raise SystemExit("pandoc not found: pip install pypandoc_binary") from exc


def _unescape(s: str) -> str:
    s = re.sub(r"\^([^^\s]{1,6})\^", r"\1", s)
    s = re.sub(r"\\([\[\]'\"*_`#<>|~^$&@!.\-+()])", r"\1", s)
    s = s.replace("\\ ", " ")
    return s


def _strip_markup(md: str):
    """Return (plain_text, italic_ranges) from one Markdown line.

    Bold (**...**) is dropped; italic (*...*) ranges are recorded as
    offsets into the plain text."""
    md = _unescape(md)
    md = md.replace("**", "\u0001")           # protect bold markers
    out, ranges, i, start = [], [], 0, None
    while i < len(md):
        ch = md[i]
        if ch == "\u0001":
            i += 1
            continue
        if ch == "*":
            pos = len("".join(out))
            if start is None:
                start = pos
            else:
                if pos > start:
                    ranges.append([start, pos])
                start = None
            i += 1
            continue
        out.append(ch)
        i += 1
    plain = "".join(out)
    # an unclosed italic runs to the end of the line
    if start is not None and start < len(plain):
        ranges.append([start, len(plain)])
    # merge italic runs split only by a quote/space (Word run boundaries)
    merged = []
    for a, b in ranges:
        if merged and len(plain[merged[-1][1]:a]) <= 3 and \
                re.fullmatch(r"[\s„“”\"'‚‘’«»]*", plain[merged[-1][1]:a]):
            merged[-1][1] = b
        else:
            merged.append([a, b])
    return plain, merged


def _norm_space(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


YEAR_PAREN = re.compile(r"\(([^()]*)\)")
YEAR_HINT = re.compile(r"\d{4}|in press|subm|accepted|forthcoming|n\.\s?d\.", re.I)


def _split_authors_year(plain: str):
    """Find '(2019)' / '(in press)' / '(2026, in press)' after the authors."""
    for m in YEAR_PAREN.finditer(plain):
        inner = m.group(1)
        # skip '(Eds.)' and similar
        if YEAR_HINT.search(inner) and not re.fullmatch(r"\s*eds?\.?\s*", inner, re.I):
            return m.start(), m.end(), inner
    return None, None, None


TALK_WORDS = (r"(?:Public|Invited|Oral|Poster|Keynote|Symposium|Talk|Lecture|Podium|"
              r"Platform|Panel|Laudatio|Moderation|Workshop|KinderUni|Colloquium|"
              r"Plenary|Presentation|Discussion|Dialog)")


def _talk_split(rest: str):
    """Talks list the title first: 'Title. Invited talk at ...'."""
    m = re.search(r"[.?!]\s+(?=" + TALK_WORDS + r"\b)", rest)
    if m:
        return rest[: m.start() + 1].strip(), rest[m.end():].strip()
    m = re.search(r"\.\s+(?=[A-ZÄÖÜ])", rest)
    if m:
        return rest[: m.start() + 1].strip(), rest[m.end():].strip()
    return rest.strip(), ""


def _is_abbrev_break(text: str, pos: int) -> bool:
    word = re.findall(r"([\w.]+)$", text[:pos])
    w = (word[0] if word else "").lower().rstrip(".")
    return w in ABBREV or len(w) == 1


def _fallback_title_split(rest: str):
    """Split 'Title. Venue, 3(2), 1-9.' without italics: last sentence break
    that is not an abbreviation."""
    cands = [m.start() for m in re.finditer(r"[.?!]\s+(?=[A-ZÄÖÜ0-9\"„'])", rest)]
    for pos in reversed(cands):
        word = re.findall(r"([\w.]+)$", rest[:pos])
        w = (word[0] if word else "").lower().rstrip(".")
        if w in ABBREV or len(w) == 1:
            continue
        title = rest[: pos + 1].strip()
        venue = rest[pos + 1:].strip()
        if len(venue) > 2:
            return title, venue
    return rest.strip(), ""


DATE_RANGE = re.compile(
    r"\((\d{1,2})\.(\d{1,2})\.(\d{4})?\s*(?:[-–]\s*\d{1,2}\.\d{1,2}\.?(\d{4})?)?\)")
MONTH_YEAR = re.compile(r"\((\d{1,2})/(\d{4})\)")


def _event_date(text: str):
    """Return ISO date (YYYY-MM-DD or YYYY-MM) of an event string, if any."""
    found = None
    for m in DATE_RANGE.finditer(text):
        d, mth, y1, y2 = m.group(1), m.group(2), m.group(3), m.group(4)
        y = y1 or y2
        if y:
            found = f"{int(y):04d}-{int(mth):02d}-{int(d):02d}"
    if found:
        return found
    m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})\.?\s*$", text)
    if m:
        return f"{int(m.group(3)):04d}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    m = MONTH_YEAR.search(text)
    if m:
        return f"{int(m.group(2)):04d}-{int(m.group(1)):02d}"
    return None


def _talk_kind(event: str, title: str = "") -> str:
    e = event.lower()
    if "keynote" in e:
        return "keynote"
    if "chair" in e:
        return "chair"
    if "poster" in e:
        return "poster"
    if "podium" in e or "discussion" in e or "fishbowl" in title.lower():
        return "discussion"
    if "public talk" in e or "public lecture" in e or "kinderuni" in e:
        return "public talk"
    if "invited" in e:
        return "invited talk"
    if "oral" in e or "talk" in e or "presentation" in e:
        return "talk"
    return "talk"


def parse_entry(line: str, prefix: str, rtype: str, section_year: int | None):
    m = re.match(r"^\\?\[(\d+)\\?\]\s*(.*)$", line)
    if not m:
        return None
    num, body = int(m.group(1)), m.group(2)
    impact = None
    mi = re.search(r"\{\s*IF\s*=\s*([^}]*)\}", body)
    if mi:
        impact = mi.group(1).strip().rstrip("*").strip()
        body = body[: mi.start()] + body[mi.end():]
    plain, italics = _strip_markup(body)
    # normalise whitespace but keep offsets usable: rebuild ranges
    lead = len(plain) - len(plain.lstrip())
    plain = plain[lead:]
    italics = [[max(0, a - lead), max(0, b - lead)] for a, b in italics]

    ys, ye, yinner = _split_authors_year(plain)
    rec = {"id": f"{prefix}{num}", "n": num, "type": rtype}
    status = None
    if yinner is not None:
        authors = plain[:ys].strip()
        yr = re.search(r"(\d{4})", yinner)
        year = int(yr.group(1)) if yr else (section_year or None)
        low = yinner.lower()
        if "in press" in low:
            status = "in press"
        elif "subm" in low:
            status = "submitted"
        elif "accepted" in low:
            status = "accepted"
        elif "forthcoming" in low:
            status = "forthcoming"
        rest_start = ye
    else:
        authors, year, rest_start = "", section_year, 0
    rest_raw = plain[rest_start:]
    # strip leading '. ' after the year
    skip = len(rest_raw) - len(rest_raw.lstrip(" .*)"))
    rest_start += skip
    rest = plain[rest_start:].strip()

    # italic ranges after (or overlapping) the start of rest
    its = [[max(a, rest_start), b] for a, b in italics if b > rest_start + 1]
    title, venue, extra = "", "", ""
    if rtype in VENUE_ITALIC:
        if its:
            a, b = its[0]
            # Word sometimes starts the italic run inside the title
            # ('... not beautiful". Sensory appeal *beyond beauty. Poetics, 79*').
            seg = plain[a:b]
            if re.match(r"^\s*[a-zäöüß]", seg) or re.search(r"[.?!]\s+[A-ZÄÖÜ]", seg):
                cands = [m.end() for m in re.finditer(r"[.?!]\s+(?=[A-ZÄÖÜ])", seg)
                         if not _is_abbrev_break(seg, m.start())]
                if cands:
                    a = a + cands[-1]
            title = plain[rest_start:a]
            venue_it = plain[a:b]
            after = plain[b:]
            venue = venue_it.strip().lstrip(".,;: ").strip()
            extra = after.strip()
            if not title.strip():           # italic started at the title
                title, venue2 = _fallback_title_split(rest)
                venue, extra = venue2, ""
            # chapters hidden among 'varia': 'Title. In Editors (Eds.), Book'
            mm = re.search(r"\.\s+In\s", title)
            if mm and rtype in {"article", "proceedings"}:
                venue = title[mm.start() + 1:].strip() + " " + venue + " " + extra
                title, extra = title[: mm.start() + 1], ""
        else:
            title, venue = _fallback_title_split(rest)
    elif rtype == "chapter":
        mm = re.search(r"[.?!]\s+In[:\s]", rest)
        if mm:
            title, venue = rest[: mm.start() + 1], rest[mm.start() + 1:].strip()
        else:
            title, venue = _fallback_title_split(rest)
    elif rtype in TITLE_ITALIC:
        if its:
            a, b = its[0]
            title = plain[a:b]
            venue = plain[b:]
            # text between rest_start and italic start (rare) belongs to title
            pre = plain[rest_start:a].strip(" .")
            if pre and len(pre) > 3:
                title = pre + ". " + title
        elif rtype in {"conference", "invited", "public"}:
            title, venue = _talk_split(rest)
        else:
            title, venue = _fallback_title_split(rest)
    else:
        title, venue = _fallback_title_split(rest)

    title = _norm_space(title).strip(" ,;:").rstrip(".").strip()
    title = re.sub(r"^[\)\.\s]+", "", title)
    venue = _norm_space(venue).strip()
    venue = re.sub(r"^[\.\,\;\:\s]+", "", venue)
    extra = _norm_space(extra)
    # assemble a display venue: 'Perception, 35(3), 411-414'
    venue = re.sub(r",\s*,", ",", venue).strip(" ,")
    extra = re.sub(r"^,\s*,", ",", extra)
    if rtype in VENUE_ITALIC:
        jv = re.match(r"^(.*?),\s*([\w\-–/ ]+)$", venue)
        rec["journal"] = (jv.group(1) if jv else venue).strip(" .")
        if jv:
            rec["volume"] = jv.group(2).strip()
        tail = extra.strip(" .")
        tail = re.sub(r"^\*+|\*+$", "", tail).strip(" .")
        if tail.startswith("(") or tail.startswith(","):
            rec["details"] = tail.lstrip(", ").strip()
        elif tail:
            rec["details"] = tail
        disp = venue.strip(" .")
        if tail:
            disp = disp + (tail if tail.startswith("(") else ", " + tail.lstrip(", "))
        rec["venue"] = disp.strip(" .,")
    else:
        rec["venue"] = venue.strip(" .")

    rec["authors"] = _norm_space(authors)
    rec["year"] = year
    if status:
        rec["status"] = status
    rec["title"] = title
    if impact and rtype == "journal":
        rec["if"] = impact
    doi = re.search(r"\b(10\.\d{4,9}/[^\s,;\]\)]+)", plain)
    if doi:
        rec["doi"] = doi.group(1).rstrip(".")
    url = re.search(r"(https?://[^\s>)\]]+)", plain)
    if url and not doi:
        rec["url"] = url.group(1).rstrip(".")
    if rtype in {"conference", "invited", "public"}:
        rec["date"] = _event_date(plain)
        rec["kind"] = _talk_kind(rec["venue"] + " " + (title if rtype == "public" else ""), title)
    rec["text"] = _norm_space(plain)
    return rec


def _section_for(heading: str):
    h = re.sub(r"\s+\d+$", "", heading.strip().lower())   # drop TOC page nums
    h = re.sub(r"\s+", " ", h)
    for name, prefix, rtype in SECTIONS:
        if h == name or (h.startswith(name) and not h[len(name)].isalnum()):
            return prefix, rtype, True
    return None, None, False


def parse_markdown(md: str):
    records, prefix, rtype, year = [], None, None, None
    stopped, seen = False, set()
    md = re.sub(r"\\\n(?!\n)", " ", md)          # pandoc hard line breaks
    for raw in md.splitlines():
        line = raw.strip()
        if not line:
            continue
        is_heading = line.startswith("#")
        body = line.lstrip("#").strip() if is_heading else line
        if re.match(r"^\\?\[\d+\\?\]", body):
            if prefix and not stopped:
                rec = parse_entry(body, prefix, rtype, year)
                if rec:
                    while rec["id"] in seen:          # duplicate numbers in the Word list
                        rec["id"] += "b"
                    seen.add(rec["id"])
                    records.append(rec)
            continue
        if not is_heading:
            continue
        plain = _unescape(body).replace("*", "").strip()
        ym = re.match(r"^(\d{4})\b", plain)
        if ym:
            year = int(ym.group(1))
            continue
        p, t, ok = _section_for(plain)
        if ok:
            if p is None:
                stopped = True
            else:
                prefix, rtype, year, stopped = p, t, None, False
    return records


def import_docx(path: str | Path):
    return parse_markdown(docx_to_markdown(path))


def slug_title(t: str) -> str:
    t = unicodedata.normalize("NFKD", t or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


if __name__ == "__main__":
    recs = import_docx(sys.argv[1])
    json.dump(recs, sys.stdout, ensure_ascii=False, indent=1)
