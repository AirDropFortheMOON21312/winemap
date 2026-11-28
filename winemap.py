#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""winemap: slide-ready (16:9) wine-region maps drawn from official boundary data.

Only needs matplotlib (python-pptx is optional, for --pptx).

  python winemap.py --list                          # 35 ready-made maps
  python winemap.py --preset bordeaux --out b.png   # one map
  python winemap.py --preset bordeaux --pptx deck.pptx
  python winemap.py --all --pptx wset.pptx          # every preset into one deck
  python winemap.py --search pauillac               # find exact PDO / AVA names
  python winemap.py --info Barolo                   # grapes + yields from EU regulation
  python winemap.py --spec my_map.json --out m.png  # custom map (see README)
"""
import argparse, json, math, os, sys, textwrap, unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
FONTS = os.path.join(HERE, "fonts")

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager, patheffects
from matplotlib.path import Path
from matplotlib.patches import PathPatch, FancyBboxPatch, Rectangle
from matplotlib.collections import LineCollection

# ------------------------------------------------------------------ palette
PAPER = "#FBF8F2"
SEA = "#D6E6EE"
LAND = "#F4EFE4"
LAND_OTHER = "#ECE8DF"
BORDER = "#B9AE9A"
BG_TINT = "#E6DCC8"
RIVER = "#5B9BC4"
INK = "#2E2A26"
MUTED = "#7A7268"

NAMED = {  # watercolour tones, grouped by wine style
    "red1": "#C8586A", "red2": "#A8456B", "red3": "#E08A8A", "red4": "#8E3B5B",
    "red5": "#D9776B", "red6": "#B96F92", "rose": "#EFA7A0",
    "white1": "#E8C85A", "white2": "#B9D27A", "white3": "#F0DC96", "white4": "#8FC49A",
    "white5": "#D6B86B", "white6": "#C9DDA0",
    "sweet": "#E2A04E", "sweet2": "#CF8A3C", "spark": "#9DBBD9", "spark2": "#B7C7E6",
    "fort": "#9A5B3F", "fort2": "#C08457",
    "lav": "#B4A3D6", "mint": "#96CFC0", "sky": "#9CC3E4", "sand": "#D9C29B",
}


def color(c):
    return NAMED.get(c, c)


def darker(hexc, f=0.62):
    hexc = hexc.lstrip("#")
    r, g, b = (int(hexc[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02x%02x%02x" % (int(r * f), int(g * f), int(b * f))


# ------------------------------------------------------------------ data
_cache = {}


def load(name):
    if name not in _cache:
        with open(os.path.join(DATA, name), encoding="utf-8") as f:
            _cache[name] = json.load(f)
    return _cache[name]


def norm(s):
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    for a, b in (("’", "'"), ("-", " "), ("/", " "), ("st.", "saint"), ("ste.", "sainte")):
        s = s.replace(a, b)
    return " ".join(s.split())


def region_files(countries=None):
    out = []
    for fn in sorted(os.listdir(DATA)):
        if fn.endswith(".geojson") and fn.startswith(("pdo_", "ava_")):
            cc = fn.split("_")[1][:2]
            if countries and cc not in countries:
                continue
            out.append((cc, fn))
    return out


def all_regions(countries=None):
    feats = []
    for cc, fn in region_files(countries):
        for ft in load(fn)["features"]:
            ft["properties"]["cc"] = cc
            feats.append(ft)
    return feats


def find(names, countries=None):
    """Exact (accent/case-insensitive) match of region names. Returns (features, missing)."""
    pool = all_regions(countries)
    idx = {}
    for ft in pool:
        idx.setdefault(norm(ft["properties"]["name"]), []).append(ft)
    found, missing = [], []
    for n in names:
        if n.endswith("*"):   # prefix match, e.g. "Alsace grand cru*"
            pre = norm(n[:-1])
            hit = [f for k, fs in idx.items() if k.startswith(pre) for f in fs]
        else:
            hit = idx.get(norm(n))
        if hit:
            found.extend(hit)
        else:
            missing.append(n)
    return found, missing


def geom_bbox(geom):
    xs, ys = [], []
    for ring in rings(geom):
        for x, y in ring:
            xs.append(x)
            ys.append(y)
    for line in lines(geom):
        for x, y in line:
            xs.append(x)
            ys.append(y)
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def rings(geom, polys_only=False):
    t = geom["type"]
    if t == "Polygon":
        for r in geom["coordinates"]:
            yield r
    elif t == "MultiPolygon":
        for p in geom["coordinates"]:
            for r in p:
                yield r
    elif t == "GeometryCollection":
        for g in geom["geometries"]:
            yield from rings(g)


def polygons(geom):
    t = geom["type"]
    if t == "Polygon":
        yield geom["coordinates"]
    elif t == "MultiPolygon":
        yield from geom["coordinates"]
    elif t == "GeometryCollection":
        for g in geom["geometries"]:
            yield from polygons(g)


def lines(geom):
    t = geom["type"]
    if t == "LineString":
        yield geom["coordinates"]
    elif t == "MultiLineString":
        yield from geom["coordinates"]
    elif t == "GeometryCollection":
        for g in geom["geometries"]:
            yield from lines(g)


def _signed_area(r):
    return sum(r[i][0] * r[i + 1][1] - r[i + 1][0] * r[i][1] for i in range(len(r) - 1)) / 2


def to_path(geom):
    verts, codes = [], []
    for poly in polygons(geom):
        for k, ring in enumerate(poly):
            if len(ring) < 4:
                continue
            ring = list(ring)
            ccw = _signed_area(ring) > 0
            if (k == 0) != ccw:        # exterior CCW, holes CW (non-zero fill rule)
                ring = ring[::-1]
            verts.extend(ring)
            codes.extend([Path.MOVETO] + [Path.LINETO] * (len(ring) - 2) + [Path.CLOSEPOLY])
    return Path(verts, codes) if verts else None


def overlaps(bb, view):
    return bb and not (bb[2] < view[0] or bb[0] > view[2] or bb[3] < view[1] or bb[1] > view[3])


def feature_bbox(ft):
    p = ft["properties"]
    if "_bb" not in p:
        p["_bb"] = geom_bbox(ft["geometry"])
    return p["_bb"]


# ------------------------------------------------------------------ fonts
def setup_fonts():
    fam = "DejaVu Sans"
    if os.path.isdir(FONTS):
        for f in os.listdir(FONTS):
            if f.lower().endswith((".ttf", ".otf")):
                font_manager.fontManager.addfont(os.path.join(FONTS, f))
        fam = "Fira Sans"
    plt.rcParams["font.family"] = fam
    plt.rcParams["svg.fonttype"] = "none"


HALO = [patheffects.withStroke(linewidth=2.6, foreground="white", alpha=0.9)]
HALO_SOFT = [patheffects.withStroke(linewidth=2.2, foreground=LAND, alpha=0.85)]


# ------------------------------------------------------------------ rendering
class Placer:
    """Greedy label collision avoidance."""

    def __init__(self, fig, ax):
        self.fig, self.ax = fig, ax
        ax.apply_aspect()
        self.r = fig.canvas.get_renderer()
        self.boxes = []
        self.frame = ax.get_window_extent(self.r)

    def place(self, txt, must=False, pad=2):
        bb = txt.get_window_extent(self.r).expanded(1.0, 1.0)
        bb = bb.from_extents(bb.x0 - pad, bb.y0 - pad, bb.x1 + pad, bb.y1 + pad)
        inside = (bb.x0 >= self.frame.x0 and bb.x1 <= self.frame.x1 and
                  bb.y0 >= self.frame.y0 and bb.y1 <= self.frame.y1)
        clash = any(bb.overlaps(b) for b in self.boxes)
        if (inside and not clash) or must:
            self.boxes.append(bb)
            return True
        return False

    def reserve(self, artist):
        self.boxes.append(artist.get_window_extent(self.r))

    def reserve_point(self, x, y, radius_pt):
        from matplotlib.transforms import Bbox
        px, py = self.ax.transData.transform((x, y))
        r = radius_pt * self.fig.dpi / 72
        self.boxes.append(Bbox.from_extents(px - r, py - r, px + r, py + r))


# Candidate label positions around a point: (dx, dy, ha, va), unit offsets.
_AROUND = [(1, 0, "left", "center"), (-1, 0, "right", "center"),
           (0.75, 0.75, "left", "bottom"), (0.75, -0.75, "left", "top"),
           (-0.75, 0.75, "right", "bottom"), (-0.75, -0.75, "right", "top"),
           (0, 1, "center", "bottom"), (0, -1, "center", "top")]


def label_point(ax, placer, x, y, text, col, size, weight, prefer="left", gap=6, optional=False):
    """Try 8 positions at growing distances; far placements get a thin leader line."""
    cands = sorted(_AROUND, key=lambda c: 0 if c[2] == prefer else 1)
    to_px = ax.transData.transform
    to_data = ax.transData.inverted().transform
    px, py = to_px((x, y))
    scale = ax.figure.dpi / 72
    t = ax.text(x, y, text, fontsize=size, fontweight=weight, color=col, zorder=70, path_effects=HALO)
    for dist in (gap, gap + 12, gap + 26, gap + 42):
        for dx, dy, ha, va in cands:
            ox, oy = to_data((px + dx * dist * scale, py + dy * dist * scale))
            t.set_position((ox, oy)); t.set_ha(ha); t.set_va(va)
            if placer.place(t):
                if dist > gap:
                    ax.plot([x, ox], [y, oy], color=col, lw=0.6, alpha=0.8, zorder=44)
                return t
    if optional:
        t.remove()
        return None
    dx, dy, ha, va = cands[0]
    ox, oy = to_data((px + dx * gap * scale, py + dy * gap * scale))
    t.set_position((ox, oy)); t.set_ha(ha); t.set_va(va)
    placer.place(t, must=True)
    return t


def fit_bbox(bbox, rect, W, H):
    x0, y0, x1, y1 = bbox
    k = 1 / math.cos(math.radians((y0 + y1) / 2))
    target = (rect[3] * H) / (rect[2] * W)
    w, h = x1 - x0, (y1 - y0) * k
    if h / w < target:
        nh = w * target / k
        cy = (y0 + y1) / 2
        y0, y1 = cy - nh / 2, cy + nh / 2
    else:
        nw = h / target
        cx = (x0 + x1) / 2
        x0, x1 = cx - nw / 2, cx + nw / 2
    return (x0, y0, x1, y1), k


def draw_polys(ax, feats, face, edge, lw, z, alpha=1.0, sketch=None):
    for ft in feats:
        path = to_path(ft["geometry"])
        if path is None:
            continue
        p = PathPatch(path, facecolor=face, edgecolor=edge, lw=lw, zorder=z, alpha=alpha,
                      joinstyle="round")
        if sketch:
            p.set_sketch_params(*sketch)
        ax.add_patch(p)


def river_label(ax, placer, ft, name, view):
    best = None
    for ln in lines(ft["geometry"]):
        pts = [(x, y) for x, y in ln if view[0] <= x <= view[2] and view[1] <= y <= view[3]]
        if len(pts) > 3 and (best is None or len(pts) > len(best)):
            best = pts
    if not best:
        return
    for frac in (0.5, 0.35, 0.65, 0.2, 0.8):
        i = max(1, min(len(best) - 2, int(len(best) * frac)))
        (xa, ya), (xb, yb) = ax.transData.transform([best[i - 1], best[i + 1]])
        ang = math.degrees(math.atan2(yb - ya, xb - xa))
        if ang > 90:
            ang -= 180
        if ang < -90:
            ang += 180
        t = ax.text(best[i][0], best[i][1], name, fontsize=7.5, style="italic", color=darker(RIVER, 0.75),
                    rotation=ang, rotation_mode="anchor", ha="center", va="bottom", zorder=40,
                    path_effects=HALO_SOFT)
        if placer.place(t):
            return
        t.remove()


def scale_bar(ax, view):
    x0, y0, x1, y1 = view
    km_per_deg = 111.32 * math.cos(math.radians((y0 + y1) / 2))
    width_km = (x1 - x0) * km_per_deg
    L = min((v for v in (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000)
             if v >= width_km / 7), default=1000)
    L = max(v for v in (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000) if v <= max(width_km / 5, 1))
    deg = L / km_per_deg
    bx = x0 + (x1 - x0) * 0.035
    by = y0 + (y1 - y0) * 0.045
    h = (y1 - y0) * 0.008
    ax.add_patch(Rectangle((bx, by), deg / 2, h, facecolor=INK, zorder=50))
    ax.add_patch(Rectangle((bx + deg / 2, by), deg / 2, h, facecolor="white", edgecolor=INK, lw=0.6, zorder=50))
    ax.text(bx + deg, by + h * 2.2, f"{L} km", fontsize=7, color=INK, ha="right", zorder=51,
            path_effects=HALO)
    ax.text(bx, by + h * 2.2, "0", fontsize=7, color=INK, ha="left", zorder=51, path_effects=HALO)


def north_arrow(ax, view):
    x0, y0, x1, y1 = view
    x = x1 - (x1 - x0) * 0.04
    y = y1 - (y1 - y0) * 0.12
    ax.annotate("N", xy=(x, y1 - (y1 - y0) * 0.035), xytext=(x, y), ha="center", va="center",
                fontsize=9, fontweight="bold", color=INK, zorder=55,
                arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.1))


def inset(fig, rect, view, focus_iso):
    iax = fig.add_axes(rect)
    iax.set_facecolor(SEA)
    countries = load("base_countries.geojson")["features"]
    target = [c for c in countries if c["properties"].get("iso") in focus_iso] if focus_iso else []
    if target:
        bbs = [feature_bbox(c) for c in target]
        cx0 = min(b[0] for b in bbs); cy0 = min(b[1] for b in bbs)
        cx1 = max(b[2] for b in bbs); cy1 = max(b[3] for b in bbs)
    else:
        cx0, cy0, cx1, cy1 = view
    padx, pady = (cx1 - cx0) * 0.08, (cy1 - cy0) * 0.08
    ib = (cx0 - padx, cy0 - pady, cx1 + padx, cy1 + pady)
    W, H = fig.get_size_inches()
    ib, k = fit_bbox(ib, rect, W, H)
    iax.set_xlim(ib[0], ib[2]); iax.set_ylim(ib[1], ib[3]); iax.set_aspect(k)
    for c in countries:
        if overlaps(feature_bbox(c), ib):
            is_t = c in target
            draw_polys(iax, [c], LAND if is_t else LAND_OTHER, BORDER, 0.35, 2 if is_t else 1)
    iax.add_patch(Rectangle((view[0], view[1]), view[2] - view[0], view[3] - view[1],
                            facecolor="#C8586A33", edgecolor="#A8324A", lw=1.2, zorder=5))
    iax.set_xticks([]); iax.set_yticks([])
    for s in iax.spines.values():
        s.set_color(BORDER); s.set_linewidth(0.8)
    return iax


def wrap(s, width):
    return "\n".join(textwrap.wrap(s, width=width, break_long_words=False)) if s else ""


def draw_panel(fig, spec, groups, top, bottom, left, width, scale):
    """Legend + teaching notes. Returns lowest y used (figure coords)."""
    r = fig.canvas.get_renderer()
    figH = fig.get_window_extent(r).height
    y = top
    arts = []
    chars = int(46 / scale)

    def put(text, size, **kw):
        nonlocal y
        t = fig.text(left + kw.pop("dx", 0), y, text, fontsize=size * scale, va="top", **kw)
        arts.append(t)
        y -= t.get_window_extent(r).height / figH + 0.008 * scale
        return t

    if groups:
        put(spec.get("legend_title", "Appellations"), 11.5, fontweight="bold", color=INK)
        for g in groups:
            y0 = y
            sw = 0.016 * scale
            box = FancyBboxPatch((left, y - sw * 1.45), sw, sw * 1.35, boxstyle="round,pad=0.002",
                                 transform=fig.transFigure, facecolor=color(g["color"]),
                                 edgecolor=darker(color(g["color"])), lw=0.8, zorder=5)
            fig.add_artist(box)
            arts.append(box)
            put(g["label"], 9.6, fontweight="semibold", color=INK, dx=sw * 1.6)
            if g.get("note"):
                y += 0.004 * scale
                put(wrap(g["note"], chars), 8.4, color=MUTED, dx=sw * 1.6, linespacing=1.15)
            y -= 0.004 * scale

    panel = spec.get("panel") or {}
    if panel.get("bullets"):
        y -= 0.012 * scale
        put(panel.get("title", "Key points"), 11.5, fontweight="bold", color=INK)
        for b in panel["bullets"]:
            put("•  " + wrap(b, chars).replace("\n", "\n    "), 8.8, color=INK, linespacing=1.15)
    return y, arts


def render(spec, out_png=None, dpi=200, style="drawn", pptx=None, quiet=False):
    setup_fonts()
    W, H = 13.333, 7.5
    fig = plt.figure(figsize=(W, H), dpi=dpi)
    fig.patch.set_facecolor(PAPER)

    groups = spec.get("groups", [])
    has_panel = bool(groups or spec.get("panel"))
    map_rect = [0.022, 0.06, 0.615, 0.815] if has_panel else [0.022, 0.06, 0.956, 0.815]
    ax = fig.add_axes(map_rect)
    view, k = fit_bbox(spec["bbox"], map_rect, W, H)
    ax.set_xlim(view[0], view[2]); ax.set_ylim(view[1], view[3]); ax.set_aspect(k)
    ax.set_facecolor(SEA)
    ax.set_xticks([]); ax.set_yticks([])
    for s in ax.spines.values():
        s.set_color(darker(BORDER, 0.8)); s.set_linewidth(1.0)

    sketch = (0.8, 60, 1.6) if style == "drawn" else None
    countries_in = spec.get("countries")
    focus = set(spec.get("focus_iso", []))

    # base: countries, lakes
    for c in load("base_countries.geojson")["features"]:
        if overlaps(feature_bbox(c), view):
            main = not focus or c["properties"].get("iso") in focus
            draw_polys(ax, [c], LAND if main else LAND_OTHER, BORDER, 0.7, 1)
    lakes = [l for l in load("base_lakes.geojson")["features"] if overlaps(feature_bbox(l), view)]
    draw_polys(ax, lakes, SEA, darker(SEA, 0.85), 0.4, 2)

    warnings = []
    # background appellations
    if spec.get("background"):
        bg, miss = find(spec["background"], countries_in)
        warnings += miss
        draw_polys(ax, bg, BG_TINT, darker(BG_TINT, 0.8), 0.5, 3, sketch=sketch)

    # highlighted groups — biggest first so nested appellations stay visible
    placed = []
    for gi, g in enumerate(groups):
        feats, miss = find(g.get("regions", []), g.get("countries", countries_in))
        warnings += miss
        for ft in feats:
            placed.append((ft["properties"]["area_km2"], gi, ft))
    for area, gi, ft in sorted(placed, key=lambda t: -t[0]):
        c = color(groups[gi]["color"])
        draw_polys(ax, [ft], c, darker(c), 0.8, 10 + (1 / (1 + area)), alpha=0.92, sketch=sketch)

    # rivers
    rv = spec.get("rivers", True)
    rnames = {norm(n) for n in rv} if isinstance(rv, list) else set()
    span = max(view[2] - view[0], (view[3] - view[1]) * k)
    max_rank = 11 if span < 3 else 9 if span < 8 else 7 if span < 20 else 5
    labelled = set()
    if rv:
        segs, widths, named = [], [], []
        for ft in load("base_rivers.geojson")["features"]:
            p = ft["properties"]
            nm = norm(p.get("name") or "")
            if not overlaps(feature_bbox(ft), view):
                continue
            if p["rank"] > max_rank and nm not in rnames:
                continue
            w = 1.9 if p["rank"] <= 4 else 1.4 if p["rank"] <= 7 else 0.9
            for ln in lines(ft["geometry"]):
                segs.append(ln)
                widths.append(w)
            if p.get("name") and (not rnames or nm in rnames):
                named.append(ft)
        ax.add_collection(LineCollection(segs, colors=RIVER, linewidths=widths, zorder=30,
                                         capstyle="round", joinstyle="round"))
    placer = Placer(fig, ax)

    # free annotations ("Atlantic", "Vosges mountains"…) are placed by hand, so reserve their space
    for tx in spec.get("texts", []):
        t = ax.text(tx["lon"], tx["lat"], tx["text"], fontsize=tx.get("size", 9),
                    style=tx.get("style", "italic"), color=tx.get("color", MUTED), ha="center",
                    va="center", rotation=tx.get("rotation", 0), zorder=35, path_effects=HALO_SOFT)
        placer.reserve(t)

    # points (regions without polygon data)
    pts = [p for p in spec.get("points", []) if view[0] <= p["lon"] <= view[2] and view[1] <= p["lat"] <= view[3]]
    for pnt in pts:
        c = color(pnt.get("color", "red1"))
        ax.scatter([pnt["lon"]], [pnt["lat"]], s=pnt.get("size", 90), color=c, edgecolor=darker(c),
                   linewidth=1, zorder=45)
        placer.reserve_point(pnt["lon"], pnt["lat"], 7)

    places = load("base_places.json")
    want = [norm(c) for c in spec.get("cities", []) if isinstance(c, str)]
    custom = [(c["name"], c["lon"], c["lat"], 0, 0) for c in spec.get("cities", []) if isinstance(c, dict)]
    cities = [(nm, x, y) for nm, x, y, _, _ in custom + [p for p in places if norm(p[0]) in want]
              if view[0] <= x <= view[2] and view[1] <= y <= view[3]]
    for nm, x, y in cities:
        ax.scatter([x], [y], s=14, color=INK, zorder=60, marker="s")
        placer.reserve_point(x, y, 3)

    # point labels first (they carry the teaching content), then cities
    for pnt in pts:
        label_point(ax, placer, pnt["lon"], pnt["lat"], pnt["name"],
                    darker(color(pnt.get("color", "red1")), 0.5), 8.3, "semibold",
                    pnt.get("ha", "left"), gap=7)
    for nm, x, y in cities:
        label_point(ax, placer, x, y, nm, INK, 7.8, "normal", "left", gap=3, optional=True)

    # region labels
    mode = spec.get("labels", "each")
    alias = {norm(a): b for a, b in spec.get("alias", {}).items()}
    hide = {norm(h) for h in spec.get("hide_labels", [])}
    items = []
    for gi, g in enumerate(groups):
        c = darker(color(g["color"]), 0.5)
        if mode == "none" or g.get("labels") == "none":
            continue
        feats, _ = find(g.get("regions", []), g.get("countries", countries_in))
        if (g.get("labels") or mode) == "group" and feats:
            big = max(feats, key=lambda f: f["properties"]["area_km2"])
            items.append((g.get("short", g["label"]), big, c))
        else:
            seen = set()
            for f in feats:
                nm = f["properties"]["name"]
                if norm(nm) in hide or nm in seen:
                    continue
                seen.add(nm)
                items.append((alias.get(norm(nm), nm), f, c))
    # smallest first: tiny appellations have nowhere else to go, big ones can shift
    span_x, span_y = view[2] - view[0], view[3] - view[1]
    for text, ft, c in sorted(items, key=lambda t: t[1]["properties"]["area_km2"]):
        p = ft["properties"]
        if not (view[0] <= p["lx"] <= view[2] and view[1] <= p["ly"] <= view[3]):
            continue
        size = 8.8 if p["area_km2"] > 150 else 7.8
        t = ax.text(p["lx"], p["ly"], text, fontsize=size, fontweight="semibold", color=c,
                    ha="center", va="center", zorder=70, path_effects=HALO)
        if placer.place(t):
            continue
        ok = False
        for dx, dy in ((0, 0.022), (0, -0.022), (0.045, 0), (-0.045, 0), (0.04, 0.03),
                       (-0.04, 0.03), (0.04, -0.03), (-0.04, -0.03), (0, 0.045), (0, -0.045)):
            t.set_position((p["lx"] + dx * span_x, p["ly"] + dy * span_y))
            if placer.place(t):
                ok = True
                break
        if not ok:
            t.remove()
    if rv:
        for ft in named:
            nm = ft["properties"]["name"]
            if nm in labelled:
                continue
            labelled.add(nm)
            river_label(ax, placer, ft, nm, view)

    scale_bar(ax, view)
    north_arrow(ax, view)

    # title
    fig.text(0.022, 0.955, spec.get("title", ""), fontsize=25, fontweight="bold", color=INK, va="top")
    if spec.get("subtitle"):
        fig.text(0.022, 0.905, spec["subtitle"], fontsize=12.5, color=MUTED, va="top", style="italic")

    # side panel
    if has_panel:
        left, width = 0.655, 0.325
        top = 0.875
        if spec.get("inset", True):
            iw, ih = 0.15, 0.21
            inset(fig, [left, top - ih, iw, ih], view, focus)
            if spec.get("inset_note"):
                fig.text(left + iw + 0.012, top - 0.005, wrap(spec["inset_note"], 26), fontsize=8.3,
                         color=MUTED, va="top", linespacing=1.2)
            top -= ih + 0.03
        scale = 1.0
        while True:
            low, arts = draw_panel(fig, spec, groups, top, 0.06, left, width, scale)
            if low >= 0.055 or scale < 0.62:
                break
            for a in arts:
                a.remove()
            scale *= 0.92

    src = ("Boundaries: EU wine PDOs (Candiago et al. 2022, CC BY 4.0) · US AVAs (UC Davis, CC0) · "
           "Natural Earth. PDO boundaries follow municipal borders, not individual vineyard plots.")
    if spec.get("points"):
        src += " Dots = approximate location of the region."
    fig.text(0.022, 0.018, src, fontsize=6.3, color=MUTED, va="bottom")

    if out_png:
        fig.savefig(out_png, dpi=dpi, facecolor=PAPER)
    plt.close(fig)
    if warnings and not quiet:
        print("Warning, not found:", ", ".join(sorted(set(warnings))), file=sys.stderr)
    if pptx and out_png:
        add_slide(pptx, out_png, spec)
    return warnings


def add_slide(pptx_path, png, spec):
    try:
        from pptx import Presentation
        from pptx.util import Emu
    except ImportError:
        print("python-pptx is not installed: insert the PNG into PowerPoint manually.", file=sys.stderr)
        return
    if os.path.exists(pptx_path):
        prs = Presentation(pptx_path)
    else:
        prs = Presentation()
        prs.slide_width, prs.slide_height = Emu(12192000), Emu(6858000)
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    sw, sh = prs.slide_width, prs.slide_height
    w = sw
    h = int(w * 7.5 / 13.333)
    if h > sh:
        h = sh
        w = int(h * 13.333 / 7.5)
    slide.shapes.add_picture(png, int((sw - w) / 2), int((sh - h) / 2), width=w, height=h)
    notes = [spec.get("title", "")]
    for g in spec.get("groups", []):
        notes.append(f"{g['label']}: {g.get('note', '')}")
    notes += (spec.get("panel") or {}).get("bullets", [])
    slide.notes_slide.notes_text_frame.text = "\n".join(notes)
    prs.save(pptx_path)


# ------------------------------------------------------------------ CLI
def presets():
    with open(os.path.join(HERE, "presets.json"), encoding="utf-8") as f:
        return json.load(f)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--preset")
    ap.add_argument("--spec")
    ap.add_argument("--out")
    ap.add_argument("--pptx")
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--style", default="drawn", choices=["drawn", "clean"])
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--outdir", default=".")
    ap.add_argument("--search")
    ap.add_argument("--country")
    ap.add_argument("--info")
    ap.add_argument("--check", action="store_true", help="validate every preset's region names")
    a = ap.parse_args()

    if a.list:
        for key, s in presets().items():
            print(f"{key:24s} {s['title']} — {s.get('subtitle', '')}")
        return
    if a.search:
        q = norm(a.search)
        cc = [a.country.upper()] if a.country else None
        hits = [f["properties"] for f in all_regions(cc) if q in norm(f["properties"]["name"])]
        for p in sorted(hits, key=lambda p: p["name"])[:80]:
            print(f"{p['cc']}  {p['name']}  ({p['area_km2']} km²)")
        print(f"{len(hits)} results")
        return
    if a.info:
        info = load("pdo_info.json")
        q = norm(a.info)
        for pid, i in info.items():
            if norm(i["name"]) == q or (q in norm(i["name"]) and len(q) > 4):
                print(f"\n{i['name']} ({i['country']}, {pid}) — {i['category']}")
                print("  Varieties:", ", ".join(v.rsplit(" ", 1)[0] for v in i["varieties"]) or "—")
                if i["varieties_other"]:
                    print("  Other:", ", ".join(i["varieties_other"]))
                print(f"  Max yield: {i['max_yield_hl']} hl/ha · {i['max_yield_kg']} kg/ha")
        return
    if a.check:
        bad = 0
        for key, s in presets().items():
            names = list(s.get("background", []))
            for g in s.get("groups", []):
                _, miss = find(g.get("regions", []), g.get("countries", s.get("countries")))
                if miss:
                    print(f"{key}: {miss}")
                    bad += 1
            _, miss = find(names, s.get("countries"))
            if miss:
                print(f"{key} (background): {miss}")
                bad += 1
        print("OK" if not bad else f"{bad} problems")
        return
    if a.all:
        os.makedirs(a.outdir, exist_ok=True)
        for key, s in presets().items():
            out = os.path.join(a.outdir, f"{key}.png")
            render(s, out, a.dpi, a.style, a.pptx)
            print("OK", out)
        return
    spec = presets()[a.preset] if a.preset else json.load(open(a.spec, encoding="utf-8"))
    out = a.out or f"{a.preset or 'map'}.png"
    render(spec, out, a.dpi, a.style, a.pptx)
    print("OK", out)


if __name__ == "__main__":
    main()
