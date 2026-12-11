"""Network figures for the Scientometrics section (topics, co-authors).

Everything is computed at build time and written as plain SVG, so the page
needs no chart library and no external requests. Layouts are deterministic
(fixed seed): the same data gives the same picture.
"""
from __future__ import annotations

import html
import math
import random
import re
from collections import Counter, defaultdict

COLLAB_TYPES = {"article", "review", "letter", "editorial", "book-chapter", "book", "conference-paper", "book-review"}
PUB_TYPES = {"journal", "editorial", "review", "book", "chapter", "proceedings", "article", "abstract", "thesis"}


def esc(s) -> str:
    return html.escape(str(s or ""), quote=True)


# ---------------------------------------------------------------- layout helpers
def fr_layout(n, edges, seed=7, iters=700, gravity=0.06, attract=1.0, spread=1.0):
    """Weighted Fruchterman–Reingold in the unit square around (0, 0).
    edges: list of (i, j, w) with w in (0, 1]."""
    rnd = random.Random(seed)
    pos = [[math.cos(2 * math.pi * i / n) * 0.6 + rnd.uniform(-.05, .05),
            math.sin(2 * math.pi * i / n) * 0.6 + rnd.uniform(-.05, .05)] for i in range(n)]
    k = math.sqrt(1.0 / max(n, 1)) * 1.1 * spread
    t = 0.12
    for it in range(iters):
        disp = [[0.0, 0.0] for _ in range(n)]
        for i in range(n):
            xi, yi = pos[i]
            for j in range(i + 1, n):
                dx, dy = xi - pos[j][0], yi - pos[j][1]
                d2 = dx * dx + dy * dy or 1e-6
                f = k * k / d2
                disp[i][0] += dx * f
                disp[i][1] += dy * f
                disp[j][0] -= dx * f
                disp[j][1] -= dy * f
        for i, j, w in edges:
            dx, dy = pos[i][0] - pos[j][0], pos[i][1] - pos[j][1]
            d = math.hypot(dx, dy) or 1e-6
            f = d * attract * w / k
            disp[i][0] -= dx * f
            disp[i][1] -= dy * f
            disp[j][0] += dx * f
            disp[j][1] += dy * f
        for i in range(n):
            disp[i][0] -= pos[i][0] * gravity * n
            disp[i][1] -= pos[i][1] * gravity * n
            dl = math.hypot(*disp[i]) or 1e-9
            step = min(dl, t)
            pos[i][0] += disp[i][0] / dl * step
            pos[i][1] += disp[i][1] / dl * step
        t = max(0.002, t * 0.992)
    return pos


def fit(pos, radii, box, aspect_x=1.0):
    """Scale positions into box=(x0, y0, x1, y1), keeping node circles inside."""
    x0, y0, x1, y1 = box
    xs = [p[0] for p in pos]
    ys = [p[1] for p in pos]
    w = (max(xs) - min(xs)) or 1
    h = (max(ys) - min(ys)) or 1
    rmax = max(radii) if radii else 0
    sx = (x1 - x0 - 2 * rmax) / w
    sy = (y1 - y0 - 2 * rmax) / h
    out = []
    for (x, y) in pos:
        out.append([x0 + rmax + (x - min(xs)) * sx, y0 + rmax + (y - min(ys)) * sy])
    return out


def separate(pos, radii, pad=6, iters=200, box=None):
    """Push overlapping circles apart (keeps the layout's shape)."""
    n = len(pos)
    for _ in range(iters):
        moved = False
        for i in range(n):
            for j in range(i + 1, n):
                dx = pos[j][0] - pos[i][0]
                dy = pos[j][1] - pos[i][1]
                d = math.hypot(dx, dy) or 1e-6
                need = radii[i] + radii[j] + pad
                if d < need:
                    push = (need - d) / 2
                    ux, uy = dx / d, dy / d
                    pos[i][0] -= ux * push
                    pos[i][1] -= uy * push
                    pos[j][0] += ux * push
                    pos[j][1] += uy * push
                    moved = True
        if box:
            x0, y0, x1, y1 = box
            for i in range(n):
                pos[i][0] = min(max(pos[i][0], x0 + radii[i]), x1 - radii[i])
                pos[i][1] = min(max(pos[i][1], y0 + radii[i]), y1 - radii[i])
        if not moved:
            break
    return pos


def wrap(label, width=22):
    words = label.split()
    if len(label) <= width or len(words) < 2:
        return [label]
    best, best_cost = None, 1e9
    for cut in range(1, len(words)):
        a, b = " ".join(words[:cut]), " ".join(words[cut:])
        cost = max(len(a), len(b))
        if cost < best_cost:
            best, best_cost = [a, b], cost
    return best


def _overlap(a, b, pad=2):
    return not (a[2] + pad <= b[0] or b[2] + pad <= a[0] or a[3] + pad <= b[1] or b[3] + pad <= a[1])


def _candidates(x, y, r, tw, th, line_h, side):
    """Label positions around a node, nearest first. Yields (anchor, lx, ly, box, leader)."""
    out = []
    for dist in (4, 12, 24, 40):
        R = r + dist
        horiz = []
        for dy in (0, -line_h * .75, line_h * .75, -line_h * 1.5, line_h * 1.5):
            horiz.append(("start", x + R, y + dy, (x + R - 2, y + dy - th / 2, x + R + tw + 2, y + dy + th / 2)))
            horiz.append(("end", x - R, y + dy, (x - R - tw - 2, y + dy - th / 2, x - R + 2, y + dy + th / 2)))
        if side == "left":
            horiz.sort(key=lambda c: c[0] != "end")
        else:
            horiz.sort(key=lambda c: c[0] != "start")
        vert = [("middle", x, y + R + th / 2, (x - tw / 2, y + R, x + tw / 2, y + R + th)),
                ("middle", x, y - R - th / 2, (x - tw / 2, y - R - th, x + tw / 2, y - R))]
        d = R * .72
        diag = [("start", x + d, y - d, (x + d - 2, y - d - th / 2, x + d + tw, y - d + th / 2)),
                ("start", x + d, y + d, (x + d - 2, y + d - th / 2, x + d + tw, y + d + th / 2)),
                ("end", x - d, y - d, (x - d - tw, y - d - th / 2, x - d + 2, y - d + th / 2)),
                ("end", x - d, y + d, (x - d - tw, y + d - th / 2, x - d + 2, y + d + th / 2))]
        for anchor, cx, cy, box in horiz[:2] + vert + diag + horiz[2:]:
            out.append((anchor, cx, cy, box, dist > 6))
    return out


def place_labels(nodes, W, H, char_w=6.4, line_h=13.5, prefer=None):
    """Greedy label placement, most important node first. Labels may move away from
    their node (then a thin leader line is drawn); a label that finds no free
    place is left out and shown on hover instead."""
    boxes = [(n["x"] - n["r"] - 1, n["y"] - n["r"] - 1, n["x"] + n["r"] + 1, n["y"] + n["r"] + 1) for n in nodes]
    placed = []
    for n in sorted(nodes, key=lambda n: n["order"]):
        if n.get("obstacle"):
            continue
        tw = max(len(l) for l in n["lines"]) * char_w
        th = len(n["lines"]) * line_h
        x, y, r = n["x"], n["y"], n["r"]
        side = prefer(n) if prefer else ("right" if x < W / 2 else "left")
        for anchor, cx, cy, box, lead in _candidates(x, y, r, tw, th, line_h, side):
            if box[0] < 2 or box[2] > W - 2 or box[1] < 2 or box[3] > H - 2:
                continue
            if any(_overlap(box, o) for o in placed):
                continue
            if any(_overlap(box, b, 1) for k, b in enumerate(boxes) if nodes[k] is not n):
                continue
            n.update(lx=round(cx, 1), ly=round(cy - th / 2 + line_h * .78, 1), anchor=anchor, box=box)
            if lead:
                # leader from the node's rim towards the label's near edge
                tx = box[0] if anchor == "start" else box[2] if anchor == "end" else cx
                ty = cy if anchor != "middle" else (box[1] if cy > y else box[3])
                dx, dy = tx - x, ty - y
                dd = math.hypot(dx, dy) or 1
                n["leader"] = (round(x + dx / dd * (r + 1), 1), round(y + dy / dd * (r + 1), 1),
                               round(tx - dx / dd * 2, 1), round(ty - dy / dd * 2, 1))
            placed.append(box)
            break
        if "lx" not in n:
            n["label_off"] = True
    return nodes


def crop_height(nodes, H, pad=10):
    """Vertical extent of nodes and labels, to tighten the viewBox."""
    ys0, ys1 = [], []
    for n in nodes:
        ys0.append(n["y"] - n["r"])
        ys1.append(n["y"] + n["r"])
        if n.get("box"):
            ys0.append(n["box"][1])
            ys1.append(n["box"][3])
    y0 = max(0, min(ys0) - pad)
    y1 = min(H, max(ys1) + pad)
    return round(y0, 1), round(y1 - y0, 1)


def _text(n, cls="lbl"):
    if n.get("label_off"):
        return ""
    lead = ""
    if n.get("leader"):
        a, b, c, d = n["leader"]
        lead = f'<line class="lead" x1="{a}" y1="{b}" x2="{c}" y2="{d}"/>'
    lines = n["lines"]
    if len(lines) == 1:
        return lead + (f'<text class="{cls}" x="{n["lx"]}" y="{n["ly"]}" text-anchor="{n["anchor"]}">'
                       f'{esc(lines[0])}</text>')
    out = [lead + f'<text class="{cls}" x="{n["lx"]}" y="{n["ly"]}" text-anchor="{n["anchor"]}">']
    for k, l in enumerate(lines):
        out.append(f'<tspan x="{n["lx"]}" dy="{0 if k == 0 else 13.5}">{esc(l)}</tspan>')
    out.append("</text>")
    return "".join(out)


# ---------------------------------------------------------------- topics
def topic_graph(oa: dict, max_nodes=24, min_works=3, W=860, H=560):
    works = [w for w in oa.get("works", [])
             if (w.get("type") or "") in COLLAB_TYPES and not w.get("retracted") and w.get("topics")]
    if len(works) < 20:
        return None
    count, names, field = Counter(), {}, {}
    for w in works:
        seen = set()
        for t in w["topics"]:
            tid = t.get("id") or t.get("name")
            if tid in seen:
                continue
            seen.add(tid)
            count[tid] += 1
            names[tid] = t.get("name") or tid
            field[tid] = t.get("field") or ""
    top = [t for t, c in count.most_common(max_nodes) if c >= min_works]
    if len(top) < 5:
        return None
    idx = {t: i for i, t in enumerate(top)}
    co = Counter()
    for w in works:
        ts = sorted({idx[t.get("id") or t.get("name")] for t in w["topics"] if (t.get("id") or t.get("name")) in idx})
        for a in range(len(ts)):
            for b in range(a + 1, len(ts)):
                co[(ts[a], ts[b])] += 1
    # keep links seen in at least two works, plus each topic's strongest link
    keep = {e for e, c in co.items() if c >= 2}
    for i in range(len(top)):
        mine = [(c, e) for e, c in co.items() if i in e]
        if mine:
            keep.add(max(mine)[1])
    edges = [(a, b, co[(a, b)]) for a, b in sorted(keep)]
    wmax = max((c for _, _, c in edges), default=1)
    cmax = count[top[0]]
    radii = [5 + 17 * math.sqrt(count[t] / cmax) for t in top]
    pos = fr_layout(len(top), [(a, b, (c / wmax) ** .7) for a, b, c in edges], seed=11, gravity=0.04, spread=1.35)
    margin_x, margin_y = 125, 40
    pos = fit(pos, radii, (margin_x, margin_y, W - margin_x, H - margin_y))
    pos = separate(pos, radii, pad=16, box=(margin_x * .7, margin_y * .7, W - margin_x * .7, H - margin_y * .7))
    nb = defaultdict(list)
    for a, b, c in edges:
        nb[a].append((c, b))
        nb[b].append((c, a))
    nodes = []
    for i, t in enumerate(top):
        partners = sorted(nb[i], reverse=True)[:3]
        tip = f"{names[t]}: {count[t]} publications"
        if field[t]:
            tip += f" ({field[t]})"
        if partners:
            tip += ". Most often together with " + ", ".join(f"{names[top[j]]} ({c})" for c, j in partners)
        nodes.append({"i": i, "x": round(pos[i][0], 1), "y": round(pos[i][1], 1), "r": round(radii[i], 1),
                      "lines": wrap(names[t], 22), "order": -count[t], "tip": tip,
                      "nb": " ".join(f"t{j}" for _, j in nb[i])})
    place_labels(nodes, W, H)
    vy, vh = crop_height(nodes, H)
    out = [f'<svg class="net net-topics" viewBox="0 {vy} {W} {vh}" role="img" aria-labelledby="net-topics-t">'
           f'<title id="net-topics-t">Network of the {len(top)} most frequent research topics; '
           f'lines join topics that occur in the same publications</title><g class="eds">']
    for a, b, c in edges:
        sw = 0.7 + 3.4 * math.sqrt(c / wmax)
        out.append(f'<line class="ed" data-a="t{a}" data-b="t{b}" x1="{nodes[a]["x"]}" y1="{nodes[a]["y"]}" '
                   f'x2="{nodes[b]["x"]}" y2="{nodes[b]["y"]}" stroke-width="{sw:.2f}"/>')
    out.append('</g><g class="nds">')
    for n in nodes:
        out.append(f'<g class="nd" data-id="t{n["i"]}" data-nb="{n["nb"]}" data-tip="{esc(n["tip"])}">'
                   f'<circle class="dot" cx="{n["x"]}" cy="{n["y"]}" r="{n["r"]}"/>'
                   f'{_text(n)}'
                   f'<circle class="hit" cx="{n["x"]}" cy="{n["y"]}" r="{max(n["r"] + 5, 12)}"/></g>')
    out.append("</g></svg>")
    rows = []
    for i, t in enumerate(top):
        partners = sorted(nb[i], reverse=True)[:3]
        rows.append({"name": names[t], "n": count[t], "field": field[t],
                     "links": ", ".join(f"{names[top[j]]} ({c})" for c, j in partners)})
    return {"svg": "".join(out), "rows": rows, "n_topics": len(count), "n_works": len(works),
            "shown": len(top)}


# ---------------------------------------------------------------- co-authors
_TR = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "é": "e", "è": "e", "á": "a", "à": "a",
                     "ć": "c", "č": "c", "š": "s", "ž": "z", "ó": "o", "í": "i", "ñ": "n", "ø": "o", "å": "a",
                     "Ä": "Ae", "Ö": "Oe", "Ü": "Ue"})
_AUTH = re.compile(r"([A-ZÄÖÜÉÁČŠŽ][\w'’\- ]+?),\s*((?:[A-ZÄÖÜÉÁČŠŽ]\.\s*-?\s*)+)")


def _key(sur, ini):
    return (sur.strip().lower().translate(_TR).replace(" ", "").replace("-", ""), ini.strip()[:1])


def _display(variants: Counter) -> str:
    """Pick the nicest spelling: umlauts over ae/oe/ue, then the most initials."""
    def score(v):
        sur, _, ini = v.partition(", ")
        return (any(ord(ch) > 127 for ch in sur), ini.count("."), variants[v])
    v = max(variants, key=score)
    sur, _, ini = v.partition(", ")
    ini = re.sub(r"\.\s*(?=[A-ZÄÖÜ])", ". ", ini.strip())
    return f"{sur.strip()}, {ini}"


def coauthor_graph(records, self_surname="carbon", top_k=36, list_k=60, W=860, H=640):
    pubs = [r for r in records if r.get("type") in PUB_TYPES and r.get("authors")]
    count, years, variants = Counter(), defaultdict(list), defaultdict(Counter)
    paper_sets = []
    for r in pubs:
        keys = set()
        for sur, ini in _AUTH.findall(r["authors"]):
            k = _key(sur, ini)
            if not k[0] or k[0] == self_surname:
                continue
            keys.add(k)
            variants[k][f"{sur.strip()}, {ini.strip()}"] += 1
        for k in keys:
            count[k] += 1
            if str(r.get("year") or "").isdigit():
                years[k].append(int(r["year"]))
        if keys:
            paper_sets.append(keys)
    if len(count) < 8:
        return None
    ranked = sorted(count, key=lambda k: (-count[k], -max(years[k] or [0])))
    top = ranked[:top_k]
    idx = {k: i for i, k in enumerate(top)}
    co = Counter()
    for s in paper_sets:
        ids = sorted(idx[k] for k in s if k in idx)
        for a in range(len(ids)):
            for b in range(a + 1, len(ids)):
                co[(ids[a], ids[b])] += 1
    edges = [(a, b, c) for (a, b), c in co.items() if c >= 2] or [(a, b, c) for (a, b), c in co.items()]
    wmax = max((c for *_, c in edges), default=1)
    cmax = count[top[0]]
    n = len(top)
    # angular order from a force layout of the co-author links (groups sit together)
    pos = fr_layout(n, [(a, b, (c / wmax) ** .6) for a, b, c in edges], seed=5, gravity=0.03)
    cx0 = sum(p[0] for p in pos) / n
    cy0 = sum(p[1] for p in pos) / n
    ang = [math.atan2(p[1] - cy0, p[0] - cx0) for p in pos]
    order = sorted(range(n), key=lambda i: ang[i])
    # spread the angles evenly but keep the order; small extra gap between unlinked neighbours
    linked = {(a, b) for a, b, _ in edges} | {(b, a) for a, b, _ in edges}
    gaps = []
    for k in range(n):
        a, b = order[k], order[(k + 1) % n]
        gaps.append(1.0 if (a, b) in linked else 1.6)
    total = sum(gaps)
    start = ang[order[0]]
    theta = {}
    acc = 0.0
    for k in range(n):
        theta[order[k]] = start + 2 * math.pi * acc / total
        acc += gaps[k]
    cx, cy = W / 2, H / 2
    rx, ry = W / 2 - 150, H / 2 - 60
    nodes = []
    for i, k in enumerate(top):
        c = count[k]
        f = 0.42 + 0.58 * (1 - math.sqrt(c / cmax))          # frequent co-authors sit closer to CCC
        x = cx + math.cos(theta[i]) * rx * f
        y = cy + math.sin(theta[i]) * ry * f
        name = _display(variants[k])
        sur, _, ini = name.partition(", ")
        short = f"{ini.split()[0] if ini else ''} {sur}".strip()
        ys = years[k]
        span = f"{min(ys)}–{max(ys)}" if ys and min(ys) != max(ys) else (str(ys[0]) if ys else "")
        nodes.append({"i": i, "x": round(x, 1), "y": round(y, 1), "r": round(3.5 + 11 * math.sqrt(c / cmax), 1),
                      "lines": [short], "order": -c, "name": name, "n": c, "span": span,
                      "tip": f"{name}: {c} joint publication{'s' if c != 1 else ''}" + (f", {span}" if span else "")})
    pts = [[nd["x"], nd["y"]] for nd in nodes]
    rad = [nd["r"] for nd in nodes]
    pts = separate(pts, rad, pad=8, box=(20, 20, W - 20, H - 20))
    for nd, p in zip(nodes, pts):
        nd["x"], nd["y"] = round(p[0], 1), round(p[1], 1)
    hub = {"x": cx, "y": cy, "r": 30, "lines": ["CCC"], "order": -1e9, "obstacle": True}
    place_labels(nodes + [hub], W, H, char_w=6.6,
                 prefer=lambda nd: "right" if nd["x"] >= cx else "left")
    nb = defaultdict(list)
    for a, b, c in edges:
        nb[a].append(b)
        nb[b].append(a)
    vy, vh = crop_height(nodes + [hub], H)
    out = [f'<svg class="net net-people" viewBox="0 {vy} {W} {vh}" role="img" aria-labelledby="net-people-t">'
           f'<title id="net-people-t">Co-author network: the {n} most frequent co-authors around CCC; '
           f'lines between co-authors mark joint publications</title><g class="spokes">']
    for nd in nodes:
        out.append(f'<line class="sp" data-a="p{nd["i"]}" x1="{cx}" y1="{cy}" x2="{nd["x"]}" y2="{nd["y"]}"/>')
    out.append('</g><g class="eds">')
    for a, b, c in edges:
        A, B = nodes[a], nodes[b]
        mx, my = (A["x"] + B["x"]) / 2, (A["y"] + B["y"]) / 2
        qx, qy = mx + (cx - mx) * .45, my + (cy - my) * .45      # bend towards the centre
        sw = 0.6 + 2.6 * math.sqrt(c / wmax)
        out.append(f'<path class="ed" data-a="p{a}" data-b="p{b}" d="M{A["x"]},{A["y"]}Q{qx:.1f},{qy:.1f} '
                   f'{B["x"]},{B["y"]}" stroke-width="{sw:.2f}"/>')
    out.append('</g><g class="nds">')
    for nd in nodes:
        out.append(f'<g class="nd" data-id="p{nd["i"]}" data-nb="{" ".join(f"p{j}" for j in nb[nd["i"]])}" '
                   f'data-tip="{esc(nd["tip"])}"><circle class="dot" cx="{nd["x"]}" cy="{nd["y"]}" r="{nd["r"]}"/>'
                   f'{_text(nd)}<circle class="hit" cx="{nd["x"]}" cy="{nd["y"]}" r="{max(nd["r"] + 5, 11)}"/></g>')
    out.append(f'</g><g class="hub"><circle cx="{cx}" cy="{cy}" r="30"/>'
               f'<text x="{cx}" y="{cy + 5}" text-anchor="middle">CCC</text></g></svg>')
    people = []
    for i, k in enumerate(ranked[:list_k]):
        ys = years[k]
        span = f"{min(ys)}–{max(ys)}" if ys and min(ys) != max(ys) else (str(ys[0]) if ys else "")
        people.append({"id": f"p{i}" if i < n else "", "name": _display(variants[k]), "n": count[k], "span": span})
    return {"svg": "".join(out), "people": people, "n_coauthors": len(count), "n_pubs": len(pubs),
            "shown": n}


# ---------------------------------------------------------------- journals (pie chart)
def _oklch_hex(L, C, h):
    """OKLCH -> sRGB hex (chroma reduced until the colour fits the gamut)."""
    for _ in range(40):
        a, b = C * math.cos(math.radians(h)), C * math.sin(math.radians(h))
        l_ = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
        m_ = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
        s_ = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
        rgb = (4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
               -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
               -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_)
        if all(-1e-4 <= c <= 1.0001 for c in rgb):
            break
        C *= 0.93
    out = []
    for c in rgb:
        c = min(max(c, 0.0), 1.0)
        c = 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055
        out.append(round(c * 255))
    return "#{:02x}{:02x}{:02x}".format(*out)


def _journal_key(j):
    j = j.lower().replace("&", " and ")
    j = re.sub(r"[^\w\s-]", " ", j)
    j = re.sub(r"\s+", " ", j).strip()
    return re.sub(r"^the ", "", j)


def journal_pie(records, types=("journal",), n_labels=10, W=860, H=430):
    """Pie chart of all journals (one slice per journal), blue tones by number of
    articles: the darker, the more articles."""
    count, spell = Counter(), defaultdict(Counter)
    for r in records:
        if r.get("type") not in types:
            continue
        j = (r.get("journal") or "").strip().rstrip(".")
        if not j:
            continue
        k = _journal_key(j)
        count[k] += 1
        spell[k][j] += 1
    if len(count) < 3:
        return None

    def name(k):
        # most frequent spelling; on a tie prefer one that keeps a lower-case start (i-Perception)
        return max(spell[k], key=lambda s: (spell[k][s], s[:1].islower()))
    items = sorted(count.items(), key=lambda kv: (-kv[1], name(kv[0]).lower()))
    total = sum(count.values())
    cmax = items[0][1]
    cx, cy, r = 215, H / 2, 185
    lx = cx + r + 46
    slices, a0 = [], 0.0
    for i, (k, c) in enumerate(items):
        t = math.log(c) / math.log(cmax) if cmax > 1 else 1.0
        light = _oklch_hex(0.86 - 0.52 * t, 0.045 + 0.145 * t, 264)
        dark = _oklch_hex(0.47 + 0.36 * t, 0.075 + 0.07 * t, 270)
        a1 = a0 + 2 * math.pi * c / total
        x0, y0 = cx + r * math.sin(a0), cy - r * math.cos(a0)
        x1, y1 = cx + r * math.sin(a1), cy - r * math.cos(a1)
        large = 1 if a1 - a0 > math.pi else 0
        d = f"M{cx},{cy}L{x0:.2f},{y0:.2f}A{r},{r} 0 {large} 1 {x1:.2f},{y1:.2f}Z"
        share = 100 * c / total
        slices.append({"id": f"j{i}", "name": name(k), "n": c, "share": share, "d": d, "light": light,
                       "dark": dark, "mid": (a0 + a1) / 2,
                       "tip": f"{name(k)}: {c} article{'s' if c != 1 else ''} ({share:.1f}%)"})
        a0 = a1
    # labels for the largest journals, in a column to the right, pushed apart vertically
    cut = slices[min(n_labels, len(slices)) - 1]["n"]          # journals tied with the 10th get a label too
    lab = [s for s in slices if s["n"] >= cut][:n_labels + 4]
    lab = [s for s in lab if math.sin(s["mid"]) > 0.15] or lab
    for s in lab:
        s["ax"], s["ay"] = cx + (r + 6) * math.sin(s["mid"]), cy - (r + 6) * math.cos(s["mid"])
        s["ly"] = s["ay"]
    lab.sort(key=lambda s: s["ly"])
    gap = 23
    for _ in range(60):
        moved = False
        for a, b in zip(lab, lab[1:]):
            if b["ly"] - a["ly"] < gap:
                push = (gap - (b["ly"] - a["ly"])) / 2
                a["ly"] -= push
                b["ly"] += push
                moved = True
        for s in lab:
            s["ly"] = min(max(s["ly"], 16), H - 10)
        if not moved:
            break
    out = [f'<svg class="pie" viewBox="0 0 {W} {H}" role="img" aria-labelledby="pie-j-t">'
           f'<title id="pie-j-t">Pie chart of the {len(items)} journals with {total} articles; '
           f'largest: {", ".join(f"{s["name"]} ({s["n"]})" for s in slices[:3])}</title><g class="slices">']
    for s in slices:
        out.append(f'<path class="sl" data-id="{s["id"]}" data-tip="{esc(s["tip"])}" '
                   f'style="--c:{s["light"]};--cd:{s["dark"]}" d="{s["d"]}"/>')
    out.append(f'</g><circle class="rim" cx="{cx}" cy="{cy}" r="{r}"/><g class="plabels">')
    for s in lab:
        knee_x = cx + r + 26
        out.append(f'<g class="pl" data-id="{s["id"]}"><polyline points="{s["ax"]:.1f},{s["ay"]:.1f} '
                   f'{knee_x:.1f},{s["ly"]:.1f} {lx - 6:.1f},{s["ly"]:.1f}"/>'
                   f'<text x="{lx}" y="{s["ly"] + 4:.1f}"><tspan class="pn">{esc(s["name"])}</tspan>'
                   f'<tspan class="pc" dx="8">{s["n"]}</tspan></text></g>')
    out.append("</g></svg>")
    rows = [{"id": s["id"], "name": s["name"], "n": s["n"], "share": s["share"], "light": s["light"],
             "dark": s["dark"]} for s in slices]
    return {"svg": "".join(out), "rows": rows, "n_journals": len(items), "n_articles": total,
            "top3_share": round(sum(s["share"] for s in slices[:3])),
            "single": sum(1 for s in slices if s["n"] == 1)}
