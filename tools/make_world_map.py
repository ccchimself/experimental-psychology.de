#!/usr/bin/env python3
"""Generate assets/map/world.json, the base map for the collaboration map.

Run only if the map outlines should ever change; the weekly job does not need it.
Needs:  npm install world-atlas@2   (Natural Earth outlines, public domain)
        pip install pycountry       (country codes and names)
Usage:  python tools/make_world_map.py path/to/node_modules/world-atlas

The map uses the Equal Earth projection (Šavrič, Patterson & Jenny 2018), which
keeps areas true, and leaves out Antarctica.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pycountry

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "map" / "world.json"
WIDTH = 1000.0
LAT_MIN = -58.0               # crop: nothing of interest further south

A1, A2, A3, A4 = 1.340264, -0.081106, 0.000893, 0.003796
M = math.sqrt(3) / 2

NAMES = {"IR": "Iran", "KR": "South Korea", "KP": "North Korea", "RU": "Russia", "US": "United States",
         "GB": "United Kingdom", "TW": "Taiwan", "VN": "Vietnam", "SY": "Syria", "TZ": "Tanzania",
         "VE": "Venezuela", "BO": "Bolivia", "MD": "Moldova", "LA": "Laos", "CZ": "Czechia",
         "MK": "North Macedonia", "PS": "Palestine", "CD": "DR Congo", "CG": "Congo", "BN": "Brunei",
         "FM": "Micronesia", "HK": "Hong Kong", "MO": "Macao", "TR": "Türkiye", "CI": "Côte d’Ivoire"}


def equal_earth(lon: float, lat: float) -> tuple[float, float]:
    lam, phi = math.radians(lon), math.radians(lat)
    th = math.asin(M * math.sin(phi))
    t2, t6 = th * th, th ** 6
    x = lam * math.cos(th) / (M * (A1 + 3 * A2 * t2 + t6 * (7 * A3 + 9 * A4 * t2)))
    y = th * (A1 + A2 * t2 + t6 * (A3 + A4 * t2))
    return x, -y


def decode(topo: dict):
    sx, sy = topo["transform"]["scale"]
    tx, ty = topo["transform"]["translate"]
    arcs = []
    for arc in topo["arcs"]:
        x = y = 0
        pts = []
        for dx, dy in arc:
            x += dx
            y += dy
            pts.append((x * sx + tx, y * sy + ty))
        arcs.append(pts)

    def ring(idx):
        pts = []
        for i in idx:
            a = arcs[i] if i >= 0 else arcs[~i][::-1]
            pts.extend(a if not pts else a[1:])
        return pts

    def geom(g):
        if g["type"] == "Polygon":
            return [[ring(r) for r in g["arcs"]]]
        if g["type"] == "MultiPolygon":
            return [[ring(r) for r in p] for p in g["arcs"]]
        return []
    return geom


# projected bounds (fixed for the whole world, so all layers align)
X0, _ = equal_earth(-180, 0)
X1, _ = equal_earth(180, 0)
_, Y0 = equal_earth(0, 84)
_, Y1 = equal_earth(0, LAT_MIN)
K = WIDTH / (X1 - X0)
HEIGHT = round((Y1 - Y0) * K, 1)


def proj(lon, lat):
    x, y = equal_earth(lon, max(lat, LAT_MIN - 2))
    return round((x - X0) * K, 1), round((y - Y0) * K, 1)


def path(polys, drop_south=True) -> str:
    out = []
    for poly in polys:
        if drop_south and max(lat for _, lat in poly[0]) < -55:
            continue                      # Antarctica and sub-antarctic islands
        for r in poly:
            pts = [proj(lon, lat) for lon, lat in r]
            simp = [pts[0]]
            for p in pts[1:]:
                if abs(p[0] - simp[-1][0]) + abs(p[1] - simp[-1][1]) >= 0.6:
                    simp.append(p)
            if len(simp) < 3:
                continue
            out.append("M" + "L".join(f"{x:g},{y:g}" for x, y in simp) + "Z")
    return "".join(out)


def centroid(polys):
    best, best_a = None, 0.0
    for poly in polys:
        pts = [proj(lon, lat) for lon, lat in poly[0]]
        a = cx = cy = 0.0
        for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
            f = x1 * y2 - x2 * y1
            a += f
            cx += (x1 + x2) * f
            cy += (y1 + y2) * f
        if abs(a) > best_a and a != 0:
            best_a, best = abs(a), (round(cx / (3 * a), 1), round(cy / (3 * a), 1))
    return best


def europe_box(lon0=-25.0, lon1=36.0, lat0=34.0, lat1=67.5):
    pts = [proj(lon, lat) for lon in (lon0, lon1, (lon0 + lon1) / 2) for lat in (lat0, lat1)]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return [min(xs), min(ys), round(max(xs) - min(xs), 1), round(max(ys) - min(ys), 1)]


def iso2(numeric_id) -> str | None:
    try:
        c = pycountry.countries.get(numeric=str(numeric_id).zfill(3))
    except Exception:
        c = None
    return c.alpha_2 if c else None


def name(a2: str) -> str:
    if a2 in NAMES:
        return NAMES[a2]
    c = pycountry.countries.get(alpha_2=a2)
    return getattr(c, "common_name", None) or c.name


def main():
    base = Path(sys.argv[1] if len(sys.argv) > 1 else "node_modules/world-atlas")
    land = json.loads((base / "land-110m.json").read_text())
    c110 = json.loads((base / "countries-110m.json").read_text())
    c50 = json.loads((base / "countries-50m.json").read_text())

    g = decode(land)
    land_polys = [p for geo in land["objects"]["land"]["geometries"] for p in g(geo)]

    countries = {}
    for topo, detail in ((c110, "110m"), (c50, "50m")):
        gg = decode(topo)
        for geo in topo["objects"]["countries"]["geometries"]:
            a2 = iso2(geo.get("id"))
            if not a2 or a2 in countries or a2 == "AQ":
                continue
            polys = gg(geo)
            if not polys:
                continue
            c = centroid(polys)
            if not c:
                continue
            countries[a2] = {"name": name(a2), "c": list(c), "d": path(polys)}

    data = {
        "source": "Natural Earth (public domain) via world-atlas 2; Equal Earth projection",
        "width": WIDTH, "height": HEIGHT,
        "land": path(land_polys),
        "bamberg": list(proj(10.9028, 49.8988)),
        "europe": europe_box(),
        "countries": dict(sorted(countries.items())),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{OUT}: {len(countries)} countries, {OUT.stat().st_size // 1024} KB, {WIDTH:g}×{HEIGHT:g}")


if __name__ == "__main__":
    main()
