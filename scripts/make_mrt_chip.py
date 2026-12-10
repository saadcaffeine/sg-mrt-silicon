"""Singapore MRT map as sky130 chip art for a 2x2 Tiny Tapeout tile (334 x 225 um).
Depth = metal stack: elevated track on met4, then deeper lines on lower layers.
Usage: python3 -I make_mrt_chip.py reference-map.svg outdir
"""
import sys, re, json, math
import xml.etree.ElementTree as ET
import gdstk
import numpy as np
from shapely.geometry import LineString, Point, box, Polygon
from shapely.ops import unary_union

svg_path, outdir = sys.argv[1], sys.argv[2]
NS = "{http://www.w3.org/2000/svg}"
root = ET.parse(svg_path).getroot()

# ---------- geometry transform (SVG units -> um) ----------
TILE_W, TILE_H = 334.88, 225.76      # TT 2x2 (approx., from TT analog specs)
X0, X1, Y0, Y1 = 95, 945, 70, 570    # SVG crop window
S = min(310 / (X1 - X0), 205 / (Y1 - Y0))
OX = (TILE_W - (X1 - X0) * S) / 2
OY = (TILE_H - (Y1 - Y0) * S) / 2
def T(x, y):
    return (round(OX + (x - X0) * S, 3), round(OY + (Y1 - y) * S, 3))

def pts(s):
    return [tuple(map(float, p.split(","))) for p in s.split()]

def path_pts(d):
    nums = re.findall(r"-?\d+\.?\d*", d.replace("C", " ").replace("M", " ").replace("L", " "))
    v = list(map(float, nums))
    return list(zip(v[0::2], v[1::2]))

# ---------- read lines ----------
CLASS_TO_LINE = {"nsl-over": ("NSL", "up"), "nsl-under": ("NSL", "down"),
                 "ewl-over": ("EWL", "up"), "ewl-under": ("EWL", "down"),
                 "nel-under": ("NEL", "down"), "ccl-under": ("CCL", "down"),
                 "dtl-under": ("DTL", "down"), "tel-under": ("TEL", "down")}
segs = []   # (line, level, [svg points])
for el in root.find(f".//{NS}g[@id='rail-lines']"):
    cls = el.get("class").split()
    key = [c for c in cls if c in CLASS_TO_LINE][0]
    line, lvl = CLASS_TO_LINE[key]
    p = pts(el.get("points")) if el.tag.endswith("polyline") else path_pts(el.get("d"))
    if el.tag.endswith("path") and "Z" in el.get("d"):
        p = p + [p[0]]
    segs.append((line, lvl, p))

stations, interchanges = [], []
for c in root.find(f".//{NS}g[@id='stations']"):
    xy = (float(c.get("cx")), float(c.get("cy")))
    (interchanges if "interchange" in c.get("class") else stations).append(xy)

lands = []
for p in root.iter(f"{NS}path"):
    if p.get("class") == "land":
        q = path_pts(p.get("d"))
        if not (q[0] == (0, 0)):   # skip the stylised Johor blob drawn with curves; handled below
            lands.append(q)
        else:
            lands.append(q)
waters = [path_pts(p.get("d")) for p in root.iter(f"{NS}path") if p.get("class") == "waterbody"]

# ---------- layers ----------
L = {  # name: (gds layer, datatype, z_bottom um, thickness um) z from sky130 stack (approx)
    "nwell": (64, 20, -0.5, 0.5), "poly": (66, 20, 0.33, 0.18), "li1": (67, 20, 0.94, 0.10),
    "met1": (68, 20, 1.38, 0.36), "met2": (69, 20, 2.0, 0.36), "met3": (70, 20, 2.79, 0.85),
    "met4": (71, 20, 4.02, 0.85),
    "licon": (66, 44), "npc": (95, 20), "mcon": (67, 44), "via": (68, 44), "via2": (69, 44), "via3": (70, 44),
    "boundary": (235, 4),
}
LABEL_DT = {"poly": (66, 5), "li1": (67, 5), "met1": (68, 5), "met2": (69, 5), "met3": (70, 5), "met4": (71, 5)}
STACK = ["poly", "li1", "met1", "met2", "met3", "met4"]
CUT = {("poly", "li1"): ("licon", 0.17, 0.17), ("li1", "met1"): ("mcon", 0.17, 0.19),
       ("met1", "met2"): ("via", 0.15, 0.17), ("met2", "met3"): ("via2", 0.20, 0.20),
       ("met3", "met4"): ("via3", 0.20, 0.20)}
LINE_LAYER = {("NSL", "up"): "met4", ("EWL", "up"): "met4", ("NSL", "down"): "met3", ("EWL", "down"): "met3",
              ("NEL", "down"): "met2", ("CCL", "down"): "met1", ("DTL", "down"): "li1", ("TEL", "down"): "poly"}

W = 1.6        # track width um
STN_R = 1.25   # station dot radius
PAD = 3.4      # interchange pad side

lib = gdstk.Library("SG_MRT", unit=1e-6, precision=5e-9)
top = lib.new_cell("tt_um_saadcaffeine_sg_mrt_map")
art = gdstk.Cell("raw_art")   # tracks/pads before notch-closing; not written
geo = {k: [] for k in STACK}   # shapely geoms per layer for checks / renders
owner = {k: [] for k in STACK} # (line, geom)

def add_poly(layer, coords):
    l, dt = L[layer][:2]
    top.add(gdstk.Polygon(coords, layer=l, datatype=dt))

# nwell island + Johor + small islands, minus reservoirs
land = unary_union([Polygon(q).buffer(0) for q in lands])
land = land.intersection(box(X0, Y0, X1, Y1))
for w in waters:
    land = land.difference(Polygon(w).buffer(0))
def _fix_diagonal_touches(g, holes, q=0.5):
    """n-well on a 0.5 um bitmap: squares that touch only at a corner fail the width rule, so fill the
    missing corner (or clear it where a depot hole sits there)"""
    from shapely import contains_xy
    nx, ny = int(round(TILE_W / q)) + 1, int(round(TILE_H / q)) + 1
    X, Y = np.meshgrid((np.arange(nx) + 0.5) * q, (np.arange(ny) + 0.5) * q, indexing="ij")
    B = contains_xy(g, X, Y)
    H = contains_xy(unary_union([h.buffer(0.01) for h in holes]), X, Y) if holes else np.zeros_like(B)
    def _close(M, K=3):
        D = np.zeros_like(M)
        for di in range(K):
            for dj in range(K):
                D[di:, dj:] |= M[:nx - di, :ny - dj]
        C = np.ones_like(M)
        for di in range(K):
            for dj in range(K):
                Sh = np.ones_like(M); Sh[:nx - di, :ny - dj] = D[di:, dj:]; C &= Sh
        return C
    H = _close(H)   # depot holes close together act as one, so no thin n-well is left between them
    B &= ~H
    for _ in range(20):
        a, b, c, d = B[:-1, :-1], B[1:, :-1], B[:-1, 1:], B[1:, 1:]
        diag1 = a & d & ~b & ~c; diag2 = b & c & ~a & ~d
        _clean = not (diag1.any() or diag2.any())
        for (i, j) in zip(*np.nonzero(diag1)):
            if not H[i + 1, j]: B[i + 1, j] = True
            elif not H[i, j + 1]: B[i, j + 1] = True
            else: B[i, j] = False
        for (i, j) in zip(*np.nonzero(diag2)):
            if not H[i, j]: B[i, j] = True
            elif not H[i + 1, j + 1]: B[i + 1, j + 1] = True
            else: B[i + 1, j] = False
        # opening: drop necks and thin diagonal runs, below the 0.84 um n-well width
        K = 3   # 3x3-pixel (1.5 um) closing then opening: gaps > 1.27 um, widths > 0.84 um, also on diagonals
        D = np.zeros_like(B)
        for di in range(K):
            for dj in range(K):
                D[di:, dj:] |= B[:nx - di, :ny - dj]
        C = np.ones_like(B)
        for di in range(K):
            for dj in range(K):
                Sh = np.ones_like(B); Sh[:nx - di, :ny - dj] = D[di:, dj:]; C &= Sh
        B = C & ~H
        E = np.ones_like(B)
        for di in range(K):
            for dj in range(K):
                Sh = np.zeros_like(B); Sh[:nx - di, :ny - dj] = B[di:, dj:]; E &= Sh
        O = np.zeros_like(B)
        for di in range(K):
            for dj in range(K):
                O[di:, dj:] |= E[:nx - di, :ny - dj]
        if (O != B).any(): B = O; continue
        if _clean: break
    B &= ~H
    def _dil(M, K):
        D = np.zeros_like(M)
        for di in range(-(K // 2), K // 2 + 1):
            for dj in range(-(K // 2), K // 2 + 1):
                D[max(di, 0):nx + min(di, 0), max(dj, 0):ny + min(dj, 0)] |= M[max(-di, 0):nx + min(-di, 0), max(-dj, 0):ny + min(-dj, 0)]
        return D
    def _open(M, K=3):
        E = np.ones_like(M)
        for di in range(K):
            for dj in range(K):
                Sh = np.zeros_like(M); Sh[:nx - di, :ny - dj] = M[di:, dj:]; E &= Sh
        O = np.zeros_like(M)
        for di in range(K):
            for dj in range(K):
                O[di:, dj:] |= E[:nx - di, :ny - dj]
        return O
    for _ in range(6):   # where closing and opening disagree (thin diagonal necks), cut the neck back instead
        G = _close(B) & ~B & ~H
        # Euclidean checks (corner-to-corner) with KLayout's own width/space checks on the bitmap
        import klayout.db as _kdb
        _r = _kdb.Region()
        for i, j in zip(*np.nonzero(B)):
            _r.insert(_kdb.Box(int(i * q * 1000), int(j * q * 1000), int((i + 1) * q * 1000), int((j + 1) * q * 1000)))
        _r.merge()
        for ep in list(_r.space_check(1270).each()) + list(_r.width_check(840).each()):
            bb = ep.bbox()
            G |= (X > bb.left / 1000 - 0.3) & (X < bb.right / 1000 + 0.3) & (Y > bb.bottom / 1000 - 0.3) & (Y < bb.top / 1000 + 0.3)
        if not G.any(): break
        B &= ~_dil(G, 5)
        B = _open(B)
    rects = []
    for i in range(nx):
        col = B[i]; j = 0
        while j < ny:
            if col[j]:
                k = j
                while k < ny and col[k]: k += 1
                rects.append(box(i * q, j * q, (i + 1) * q, k * q)); j = k
            else: j += 1
    res = unary_union(rects)
    # separate parts closer than the 1.27 um n-well spacing (diagonal corner gaps): cut back the smaller one
    comps = sorted(res.geoms if hasattr(res, "geoms") else [res], key=lambda p: p.area)
    out = []
    for k_, a_ in enumerate(comps):
        bigger = [b_ for b_ in comps[k_ + 1:] if b_.distance(a_) < 1.3]
        if bigger:
            a_ = a_.difference(unary_union(bigger).buffer(1.3, join_style=2))
            a_ = a_.buffer(-0.45, join_style=2).buffer(0.45, join_style=2)
        if not a_.is_empty: out.append(a_)
    return unary_union(out)

def draw_nwell(holes=()):
    global land_um
    land_um = []
    PX = 1.0   # nwell "pixel" size, um -> stair-step coastline keeps nwell manhattan (DRC x.3a)
    from shapely.geometry import MultiPolygon
    land_t = unary_union([Polygon([T(*p) for p in g.exterior.coords], [[T(*p) for p in r.coords] for r in g.interiors])
                          for g in (land.geoms if hasattr(land, "geoms") else [land])])
    pix = []
    nx, ny = int(TILE_W / PX), int(TILE_H / PX)
    for i in range(nx):
        for j in range(ny):
            c = Point((i + 0.5) * PX, (j + 0.5) * PX)
            if land_t.contains(c):
                pix.append(box(i * PX, j * PX, (i + 1) * PX, (j + 1) * PX))
    land_px = unary_union(pix)
    # morphological open+close (mitre joins keep it manhattan) to drop slivers < nwell width/spacing
    land_px = land_px.buffer(-0.5, join_style=2).buffer(0.5, join_style=2)
    land_px = land_px.buffer(0.7, join_style=2).buffer(-0.7, join_style=2)
    if holes:   # depots for transistors: no n-well under NMOS; clean up the slivers they leave
        for hb in holes:
            land_px = land_px.difference(hb)
        land_px = land_px.buffer(-0.45, join_style=2).buffer(0.45, join_style=2)
        land_px = land_px.buffer(0.65, join_style=2).buffer(-0.65, join_style=2)
        for hb in holes:
            land_px = land_px.difference(hb)
        land_px = land_px.buffer(-0.45, join_style=2).buffer(0.45, join_style=2)
        land_px = _fix_diagonal_touches(land_px, holes)
    for g in (land_px.geoms if hasattr(land_px, "geoms") else [land_px]):
        if g.area < 4: continue
        land_um.append(g)
        for poly in gdstk.boolean(gdstk.Polygon(list(g.exterior.coords)[:-1]),
                                  [gdstk.Polygon(list(r.coords)[:-1]) for r in g.interiors], "not",
                                  layer=L["nwell"][0], datatype=L["nwell"][1]):
            top.add(poly)


# tracks
track_json = []
for line, lvl, p in segs:
    layer = LINE_LAYER[(line, lvl)]
    up = [T(*q) for q in p]
    g = LineString(up).buffer(W / 2)   # drawn later, once resistor cuts are known
    geo[layer].append(g); owner[layer].append((line, g))
    track_json.append({"line": line, "level": lvl, "layer": layer, "pts": up})

# station dots on the line that passes closest
all_lines = [(line, lvl, LineString([T(*q) for q in p])) for line, lvl, p in segs]
stn_json = []
for s in stations:
    pt = Point(T(*s))
    line, lvl, ls = min(all_lines, key=lambda t: t[2].distance(pt))
    layer = LINE_LAYER[(line, lvl)]
    pt = ls.interpolate(ls.project(pt))          # snap onto the track centreline
    c = gdstk.ellipse((pt.x, pt.y), STN_R, tolerance=0.02, layer=L[layer][0], datatype=L[layer][1])
    art.add(c)
    geo[layer].append(pt.buffer(STN_R)); owner[layer].append((line, pt.buffer(STN_R)))
    si = [k for k, t in enumerate(all_lines) if t[2] is ls][0]
    stn_json.append({"xy": [pt.x, pt.y], "line": line, "level": lvl, "layer": layer, "seg": si})

def via_array(cx, cy, cut, size, space, half):
    n = int((2 * half + space) // (size + space))
    span = n * size + (n - 1) * space
    x0 = cx - span / 2; y0 = cy - span / 2
    for i in range(n):
        for j in range(n):
            x = x0 + i * (size + space); y = y0 + j * (size + space)
            top.add(gdstk.rectangle((x, y), (x + size, y + size), layer=L[cut][0], datatype=L[cut][1]))
    return n * n

# interchanges + portals (where a line changes level) as via stacks
TOL = 4.0   # um: the stylised map's interchange circles sit up to ~4 um off some lines
nodes = []
for ic in interchanges:
    pt = Point(T(*ic))
    near = [(ls.distance(pt), line, LINE_LAYER[(line, lvl)]) for line, lvl, ls in all_lines if ls.distance(pt) < TOL]
    members = sorted({(line, lay) for d, line, lay in near})
    reach = max([d for d, _, _ in near] + [0])
    nodes.append(("interchange", pt, members, reach))
for line, lvl, p in segs:   # portals: endpoints shared by an "up" and a "down" segment of the same line
    if lvl != "up":
        continue
    for e in (p[0], p[-1]):
        for line2, lvl2, p2 in segs:
            if line2 == line and lvl2 == "down" and e in (p2[0], p2[-1]):
                pt = Point(T(*e))
                if all(pt.distance(n[1]) > 0.5 for n in nodes):
                    nodes.append(("portal", pt, [(line, "met3"), (line, "met4")], 0))

problems, node_json = [], []
for kind, pt, members, reach in nodes:
    lays = sorted({m[1] for m in members}, key=STACK.index)
    lines = sorted({m[0] for m in members})
    if len(lays) < 2:
        if members:   # big single-line station: wider dot on its own layer, centred on the track
            lay = lays[0]
            ls = [l for ln, ll, l in all_lines if (ln, LINE_LAYER[(ln, ll)]) in members][0]
            pt = ls.interpolate(ls.project(pt)); c = pt.buffer(STN_R * 1.6)
            art.add(gdstk.ellipse((pt.x, pt.y), STN_R * 1.6, tolerance=0.02, layer=L[lay][0], datatype=L[lay][1]))
            geo[lay].append(c)
        node_json.append({"kind": kind, "xy": [pt.x, pt.y], "lines": lines, "layers": lays})
        if not members: problems.append(f"{kind} at {pt.x:.1f},{pt.y:.1f} touches no line")
        continue
    lo, hi = STACK.index(lays[0]), STACK.index(lays[-1])
    R_BIG, R_SMALL = 1.45, 1.3   # pads < 3 um across stay out of the sky130 wide-metal spacing rules
    halves = {STACK[k]: (R_BIG if STACK[k] in lays else R_SMALL) for k in range(lo, hi + 1)}
    for k in range(lo, hi + 1):
        lay = STACK[k]; half = halves[lay]
        shape = pt.buffer(half, 32)
        art.add(gdstk.ellipse((pt.x, pt.y), half, tolerance=0.01, layer=L[lay][0], datatype=L[lay][1]))
        for ln, ll, ls in all_lines:   # capsule from pad centre to an off-centre member track (meets it square-on)
            if LINE_LAYER[(ln, ll)] == lay and (ln, lay) in members and 0.05 < ls.distance(pt) < TOL:
                q = ls.interpolate(ls.project(pt))
                sp = gdstk.FlexPath([(pt.x, pt.y), (q.x, q.y)], 2 * half, ends="flush", tolerance=0.01,
                                    layer=L[lay][0], datatype=L[lay][1])
                art.add(sp)
                shape = shape.union(LineString([(pt.x, pt.y), (q.x, q.y)]).buffer(half, cap_style=2))
        for ln, g in owner[lay]:
            if ln not in lines and g.distance(shape) < 0.5:
                problems.append(f"{kind} {lines} pad on {lay} hits {ln}")
        geo[lay].append(shape)
        if k < hi:
            cut, size, space = CUT[(lay, STACK[k + 1])]
            h = min(half, halves[STACK[k + 1]])
            h = h / math.sqrt(2)
            via_array(pt.x, pt.y, cut, size, space, h - 0.4)
            if cut == "licon":
                top.add(gdstk.rectangle((pt.x - h + 0.2, pt.y - h + 0.2), (pt.x + h - 0.2, pt.y + h - 0.2),
                                        layer=L["npc"][0], datatype=L["npc"][1]))
    node_json.append({"kind": kind, "xy": [pt.x, pt.y], "lines": lines, "layers": lays})

# ======================= resistor network =======================
# Every station-to-station hop gets resistance proportional to its track length (R_PER_UM ohm/um).
# TEL (poly, 1.6 um wide) is already ~30 ohm/um. Other lines get an inline poly resistor: the track
# is cut, dips through a via stack to poly, runs a narrow poly:res body, and climbs back up.
RS = {"poly": 48.2, "li1": 12.8, "met1": 0.125, "met2": 0.125, "met3": 0.047, "met4": 0.047}   # ohm/sq (sky130 typ.)
RCUT = {"licon": 152.0, "mcon": 9.3, "via": 4.5, "via2": 3.41, "via3": 3.41}                    # ohm per cut (typ.)
DEBUG = False
WR, PADR = 0.40, 1.0
R_PER_UM = RS["poly"] / W
RBODY = RS["poly"] / WR
seg_ls = {k: ls for k, (line, lvl, ls) in enumerate(all_lines)}       # keyed by segment index
seg_of = {k: (line, lvl) for k, (line, lvl, ls) in enumerate(all_lines)}

# graph nodes: stations, interchanges, portals (merged when < 0.6 um apart)
gnodes = []   # dict(id, pt, on:set((line,lvl)), stack:(lo,hi) or None, keep:radius, kind, lines)
for i, st in enumerate(stn_json):
    gnodes.append({"pt": Point(st["xy"]), "on": {st["seg"]}, "stack": None, "keep": STN_R, "kind": "station"})
for kind, pt, members, reach in nodes:
    on = {k for k, (ln, ll, ls) in enumerate(all_lines) if (ln, LINE_LAYER[(ln, ll)]) in members and ls.distance(pt) < TOL}
    lays = sorted({m[1] for m in members}, key=STACK.index)
    if len(lays) < 2:   # big single-line station: centred on its track
        ls = seg_ls[sorted(on)[0]]; pt = ls.interpolate(ls.project(pt))
    stack = (STACK.index(lays[0]), STACK.index(lays[-1])) if len(lays) > 1 else None
    gnodes.append({"pt": pt, "on": on, "stack": stack, "keep": 1.45 + reach, "kind": kind if stack else "station"})
merged = []
for n in gnodes:
    for m in merged:
        if m["pt"].distance(n["pt"]) < 0.6:
            m["on"] |= n["on"]; m["keep"] = max(m["keep"], n["keep"])
            if n["stack"]: m["stack"], m["kind"], m["pt"] = n["stack"], n["kind"], n["pt"]
            break
    else:
        merged.append(dict(n))
gnodes = merged
def stack_shapes(lay):   # pads of interchange/portal stacks on a layer
    k = STACK.index(lay)
    return [n["pt"].buffer(n["keep"]) for n in gnodes if n["stack"] and n["stack"][0] <= k <= n["stack"][1]]

# positions of nodes along every segment -> hops
hops, term = [], 0
for sk, ls in seg_ls.items():
    line, lvl = seg_of[sk]
    pos = [(ls.project(n["pt"]), gi) for gi, n in enumerate(gnodes) if sk in n["on"]]
    closed = ls.coords[0] == ls.coords[-1]
    for end in (0.0, ls.length):
        if not any(abs(s0 - end) < 0.6 for s0, _ in pos):
            if closed and end > 0 and any(s0 < 0.6 for s0, _ in pos):
                pos.append((ls.length, [g for s0, g in pos if s0 < 0.6][0])); continue
            gnodes.append({"pt": ls.interpolate(end), "on": {sk}, "stack": None, "keep": W / 2, "kind": "end"})
            pos.append((end, len(gnodes) - 1))
    if closed and not any(s0 > ls.length - 0.6 for s0, _ in pos):
        g0 = min(pos)[1]; pos.append((ls.length, g0))
    pos.sort()
    for (s1, a), (s2, b) in zip(pos, pos[1:]):
        if a != b and s2 - s1 > 0.01:
            hops.append({"seg": sk, "s1": s1, "s2": s2, "a": a, "b": b})

def keep_margin(n):
    return 0.8 if not n["stack"] else n["keep"] + PADR + 0.5

cuts = {k: [] for k in seg_ls}
placed = {lay: [] for lay in STACK}   # shapes of resistor stacks already placed
res_json, edges = [], []
from shapely.ops import substring
for h in hops:
    line, lvl = seg_of[h["seg"]]; lay = LINE_LAYER[(line, lvl)]; ls = seg_ls[h["seg"]]
    L_h = h["s2"] - h["s1"]
    R_target = R_PER_UM * L_h
    edge = {"a": h["a"], "b": h["b"], "line": line, "layer": lay, "len": round(L_h, 2)}
    if lay == "poly":
        edge["R"] = round(R_PER_UM * L_h, 1); edge["res"] = False; edges.append(edge); continue
    Lb = (R_target - RS[lay] / W * L_h) / (RBODY - RS[lay] / W)
    lo, hi = h["s1"] + 0.8, h["s2"] - 0.8
    span = Lb + 2 * PADR
    ok = None
    mid = (h["s1"] + h["s2"]) / 2
    if hi - lo >= span:
        cs = sorted(np.arange(lo + span / 2, hi - span / 2 + 1e-9, 0.25), key=lambda c: abs(c - mid)) if hi - lo > span else [(lo + hi) / 2]
        # inline first; otherwise a sideways "pod": own-layer stubs out to a parallel poly body
        for d in (0.0, 3.0, -3.0, 4.5, -4.5, 6.0, -6.0, 7.5, -7.5, 9.0, -9.0, 11.0, -11.0):
            for c in cs:
                sa, sb = c - span / 2, c + span / 2
                Ta, Tb = ls.interpolate(sa), ls.interpolate(sb)
                core = substring(ls, sa, sb)
                path = core if d == 0 else core.offset_curve(d, quad_segs=4, join_style=2)
                if path.is_empty or path.geom_type != "LineString" or path.length < span * 0.6: continue
                pc = list(path.coords)
                if Point(pc[0]).distance(Ta) > Point(pc[-1]).distance(Ta): pc = pc[::-1]
                path = LineString(pc); A, B = Point(pc[0]), Point(pc[-1])
                body = path.buffer(WR / 2, cap_style=2)
                sideA = A.buffer(PADR).union(LineString([Ta, A]).buffer(W / 2)) if d else A.buffer(PADR)
                sideB = B.buffer(PADR).union(LineString([Tb, B]).buffer(W / 2)) if d else B.buffer(PADR)
                bad = sideA.distance(sideB) < 0.5
                if not bad:   # own layer: each side must stay off the far part of its own track
                    farA = substring(ls, sb, ls.length).buffer(W / 2) if sb < ls.length else None
                    farB = substring(ls, 0, sa).buffer(W / 2) if sa > 0 else None
                    bad = (farA is not None and sideA.distance(farA) < 0.5) or (farB is not None and sideB.distance(farB) < 0.5)
                for k in range(0, STACK.index(lay) + 1):
                    if bad: break
                    ly = STACK[k]
                    pads = A.buffer(PADR).union(B.buffer(PADR))
                    shapes = pads if ly != "poly" else pads.union(body)
                    if ly == lay:
                        shapes = sideA.union(sideB)
                        others = [g for ln, g in owner[ly] if ln != line] + stack_shapes(ly) + placed[ly]
                    else:
                        others = [g for ln, g in owner[ly]] + stack_shapes(ly) + placed[ly]
                    if any(g.distance(shapes) < 0.5 for g in others):
                        bad = True
                if not bad:
                    ok = (sa, sb, A, B, Ta, Tb, path, d); break
            if ok: break
    if not ok:
        edge["R"] = round(RS[lay] / W * L_h, 2); edge["res"] = False
        edge["why"] = "short" if hi - lo < span else "crowded"
        print("  skip", line, lay, f"L={L_h:.1f} span={span:.1f} room={hi-lo:.1f}", gnodes[h["a"]]["kind"], gnodes[h["b"]]["kind"], f"at {ls.interpolate((h['s1']+h['s2'])/2).x:.0f},{ls.interpolate((h['s1']+h['s2'])/2).y:.0f}")
        edges.append(edge); continue
    sa, sb, A, B, Ta, Tb, path, d = ok
    cuts[h["seg"]].append((sa, sb))
    if d:   # own-layer stubs from the cut track ends out to the pod
        for T0, P0 in ((Ta, A), (Tb, B)):
            art.add(gdstk.FlexPath([(T0.x, T0.y), (P0.x, P0.y)], W, ends="round", tolerance=0.01, layer=L[lay][0], datatype=L[lay][1]))
            placed[lay].append(LineString([T0, P0]).buffer(W / 2))
    r_cuts = 0.0
    top_k = STACK.index(lay)
    for P_ in (A, B):
        for k in range(0, top_k + 1):
            ly = STACK[k]
            art.add(gdstk.ellipse((P_.x, P_.y), PADR, tolerance=0.01, layer=L[ly][0], datatype=L[ly][1]))
            placed[ly].append(P_.buffer(PADR)); geo[ly].append(P_.buffer(PADR))
            if k < top_k:
                cut, size, space = CUT[(ly, STACK[k + 1])]
                hh = PADR / math.sqrt(2)
                n_c = via_array(P_.x, P_.y, cut, size, space, hh - 0.4)
                r_cuts += RCUT[cut] / n_c
                if cut == "licon":
                    top.add(gdstk.rectangle((P_.x - hh + 0.2, P_.y - hh + 0.2), (P_.x + hh - 0.2, P_.y + hh - 0.2),
                                            layer=L["npc"][0], datatype=L["npc"][1]))
    bpts = list(path.coords)
    art.add(gdstk.FlexPath(bpts, WR, joins="natural", ends="flush", layer=L["poly"][0], datatype=L["poly"][1]))
    # NOTE: no poly:res (66/13) identification marker yet: the TT deck's MR_poly.WID.3 flags it on
    # every non-manhattan body. LVS would then see these bodies as poly wire, which is electrically the same.
    placed["poly"].append(path.buffer(WR / 2, cap_style=2)); geo["poly"].append(placed["poly"][-1])
    Lbody = path.length - 2 * PADR
    R = RBODY * Lbody + RS[lay] / W * (L_h - (sb - sa) + 2 * abs(d)) + r_cuts
    edge.update({"R": round(R, 1), "res": True, "body_um": round(Lbody, 2), "pod_offset": d})
    edges.append(edge)
    res_json.append({"line": line, "layer": lay, "a": [A.x, A.y], "b": [B.x, B.y], "pts": [list(c) for c in bpts], "edge": len(edges) - 1})

def terminus_name_for(pt):
    for xy, name in TERMINI_SVG.items():
        if Point(T(*xy)).distance(pt) < 1.0: return name
    return None
TERMINI_SVG = {(145, 385): "Tuas Link", (835, 260): "Pasir Ris", (880, 320): "Changi Airport", (310, 350): "Jurong East",
    (560, 502): "Marina South Pier", (480, 492): "HarbourFront", (712, 175): "Punggol",
    (350, 245): "Bukit Panjang", (825, 335): "Expo", (425, 115): "Woodlands North", (795, 362): "Bayshore"}
import os
SW_DIR = os.path.dirname(os.path.abspath(__file__))
PLAN = f"{outdir}/switch_plan.json"
nwell_holes = []
if os.path.exists(PLAN):
    exec(open(f"{SW_DIR}/sw_place.py").read())
draw_nwell(nwell_holes)

# now draw the tracks, cut where resistors dip down
for sk, ls in seg_ls.items():
    lay = LINE_LAYER[seg_of[sk]]
    keep = [0.0]
    for sa, sb in sorted(cuts[sk]):
        keep += [sa, sb]
    keep.append(ls.length)
    for s0, s1 in zip(keep[0::2], keep[1::2]):
        if s1 - s0 < 0.05: continue
        piece = list(substring(ls, s0, s1).coords)
        art.add(gdstk.FlexPath(piece, W, joins="round", ends="round", tolerance=0.02, layer=L[lay][0], datatype=L[lay][1]))

# fill acute wedges where two tracks of one layer leave the same node (e.g. the EWL Changi branch)
for n in gnodes:
    rays = []
    for sk in n["on"]:
        ls = seg_ls[sk]; s0 = ls.project(n["pt"]); lay = LINE_LAYER[seg_of[sk]]
        for s1 in (s0 - 3.0, s0 + 3.0):
            if 0 <= s1 <= ls.length:
                q = ls.interpolate(s1); v = np.array([q.x - n["pt"].x, q.y - n["pt"].y])
                if np.linalg.norm(v) > 1: rays.append((lay, v / np.linalg.norm(v)))
    for i in range(len(rays)):
        for j in range(i + 1, len(rays)):
            (la, u1), (lb, u2) = rays[i], rays[j]
            th = math.acos(max(-1, min(1, float(u1 @ u2))))
            if la == lb and 0.05 < th < math.radians(75):
                Lf = (W / 2 + 0.4) / math.sin(th / 2) + 0.6
                c = np.array([n["pt"].x, n["pt"].y])
                tri = [tuple(c), tuple(c + u1 * Lf), tuple(c + u2 * Lf)]
                art.add(gdstk.Polygon(tri, layer=L[la][0], datatype=L[la][1]))

TERMINI = {  # guessed from position on the stylised map (svg coords)
    (145, 385): "Tuas Link", (835, 260): "Pasir Ris", (880, 320): "Changi Airport", (310, 350): "Jurong East",
    (560, 502): "Marina South Pier", (480, 492): "HarbourFront", (712, 175): "Punggol",
    (350, 245): "Bukit Panjang", (825, 335): "Expo", (425, 115): "Woodlands North", (795, 362): "Bayshore"}
def terminus_name(pt):
    for xy, name in TERMINI.items():
        if Point(T(*xy)).distance(pt) < 1.0: return name
    return None

net = {"nodes": [{"id": i, "xy": [round(n["pt"].x, 2), round(n["pt"].y, 2)], "kind": n["kind"],
                  "lines": sorted({seg_of[k][0] for k in n["on"]}),
                  "layers": sorted({LINE_LAYER[seg_of[k]] for k in n["on"]}, key=STACK.index),
                  "name": terminus_name(n["pt"])} for i, n in enumerate(gnodes)],
       "edges": edges, "resistors": res_json, "ohm_per_um": R_PER_UM}
json.dump(net, open(f"{outdir}/sg_mrt_network.json", "w"))
with open(f"{outdir}/sg_mrt_network.spice", "w") as f:
    f.write("* Singapore MRT resistor network (sky130 typ. sheet/contact values, interchanges ideal nodes)\n")
    for i, e in enumerate(edges):
        f.write(f"R{i}_{e['line']} n{e['a']} n{e['b']} {e['R']}\n")
    f.write(".end\n")
nres = sum(e["res"] for e in edges)
print(f"hops {len(edges)}, poly resistors {nres}, TEL hops {sum(e['layer']=='poly' for e in edges)}, "
      f"no resistor: {[(e['line'], e['len']) for e in edges if not e['res'] and e['layer']!='poly']}")

# same-layer crossings that are not at a node = unintended shorts
node_pts = [n[1] for n in nodes]
for lay in STACK:
    o = owner[lay]
    for i in range(len(o)):
        for j in range(i + 1, len(o)):
            if o[i][0] == o[j][0]:
                continue
            inter = o[i][1].intersection(o[j][1])
            if not inter.is_empty and all(inter.centroid.distance(n) > 4 for n in node_pts):
                problems.append(f"short on {lay}: {o[i][0]} x {o[j][0]} at {inter.centroid.x:.1f},{inter.centroid.y:.1f}")

# close sub-0.4um notches/wedges where tracks, pads and dots of the (single, connected) network meet
CLOSE = 0.22
for lay in STACK:
    l, dt = L[lay][:2]
    raw = art.get_polygons(layer=l, datatype=dt)
    if not raw: continue
    from shapely import set_precision
    u = unary_union([Polygon(pg.points).buffer(0) for pg in raw])
    u = u.buffer(CLOSE, quad_segs=8).buffer(-CLOSE, quad_segs=8).simplify(0.01)
    u = set_precision(u, 0.005)                       # snap to the sky130 5 nm grid
    for g in (u.geoms if hasattr(u, "geoms") else [u]):
        if g.is_empty or g.area < 0.05: continue
        for pg in gdstk.boolean(gdstk.Polygon(list(g.exterior.coords)[:-1]),
                                [gdstk.Polygon(list(r.coords)[:-1]) for r in g.interiors], "not",
                                layer=l, datatype=dt):
            top.add(pg)

# net labels at line ends
done = set()
for line, lvl, p in segs:
    lay = LINE_LAYER[(line, lvl)]
    if (line, lay) in done: continue
    done.add((line, lay))
    x, y = T(*p[-1])
    top.add(gdstk.Label(f"{line}_{lay}" if line in ("NSL", "EWL") else line, (x, y),
                        layer=LABEL_DT[lay][0], texttype=LABEL_DT[lay][1]))

# silicon legend in the sea (bottom-left): bar + name on each layer
legend = [("NS EW ELEVATED", "met4"), ("NS EW TUNNEL", "met3"), ("NE", "met2"),
          ("CC", "met1"), ("DT", "li1"), ("TE", "poly")]
lx, ly = T(118, 0)[0], T(0, 548)[1]
TXT = 0.75
GLYPHS = {  # 4x6 grid, orthogonal strokes only, parallel strokes >= 1 unit apart (DRC-friendly)
 "S": [[(4,6),(0,6),(0,3),(4,3),(4,0),(0,0)]], "I": [[(0,6),(4,6)],[(2,6),(2,0)],[(0,0),(4,0)]],
 "N": [[(0,0),(0,6),(1,6),(1,4),(2,4),(2,2),(3,2),(3,0),(4,0),(4,6)]],
 "G": [[(4,6),(0,6),(0,0),(4,0),(4,3),(2,3)]], "A": [[(0,0),(0,6),(4,6),(4,0)],[(0,3),(4,3)]],
 "P": [[(0,0),(0,6),(4,6),(4,3),(0,3)]], "O": [[(0,0),(0,6),(4,6),(4,0),(0,0)]],
 "R": [[(0,0),(0,6),(4,6),(4,3),(0,3)],[(2,3),(2,1.5),(4,1.5),(4,0)]],
 "E": [[(4,6),(0,6),(0,0),(4,0)],[(0,3),(3,3)]], "M": [[(0,0),(0,6),(4,6),(4,0)],[(2,6),(2,2)]],
 "T": [[(0,6),(4,6)],[(2,6),(2,0)]], "W": [[(0,6),(0,0),(4,0),(4,6)],[(2,0),(2,4)]],
 "L": [[(0,6),(0,0),(4,0)]], "V": [[(0,6),(0,2),(1,2),(1,0),(3,0),(3,2),(4,2),(4,6)]],
 "D": [[(0,0),(0,6),(3,6),(3,5),(4,5),(4,1),(3,1),(3,0),(0,0)]], "U": [[(0,6),(0,0),(4,0),(4,6)]],
 "C": [[(4,6),(0,6),(0,0),(4,0)]], " ": []}
def fat_text(t, unit, pos, lay):
    out = []
    x0, y0 = round(pos[0] / 0.005) * 0.005, round(pos[1] / 0.005) * 0.005
    for k, ch in enumerate(t):
        for stroke in GLYPHS[ch]:
            pp = [(x0 + (k * 6 + gx) * unit, y0 + gy * unit) for gx, gy in stroke]
            if pp[0] == pp[-1]:   # closed loop: draw as polygon ring via two paths
                pass
            fp = gdstk.FlexPath(pp, 0.6 * unit, joins="natural", ends="extended", layer=L[lay][0], datatype=L[lay][1])
            out += fp.to_polygons()
    return gdstk.boolean(out, [], "or", layer=L[lay][0], datatype=L[lay][1])
for i, (name, lay) in enumerate(legend):
    y = ly + i * 6.0
    top.add(gdstk.rectangle((lx, y + 1.45), (lx + 6, y + 1.45 + W), layer=L[lay][0], datatype=L[lay][1]))
    for pg in fat_text(name, TXT, (lx + 8, y), lay):
        top.add(pg)
title_pos = T(610, 556)
for pg in fat_text("SINGAPORE MRT", 1.1, title_pos, "met4"):
    top.add(pg)

# TT-style power stripes in the sea at both edges (met4, >=1.2um wide, full height)
for name, x in (("VGND", 1.0), ("VDPWR", TILE_W - 3.0)):
    top.add(gdstk.rectangle((x, 2), (x + 2.0, TILE_H - 2), layer=71, datatype=20))
    top.add(gdstk.Label(name, (x + 1.0, TILE_H / 2), layer=71, texttype=5))
top.add(gdstk.rectangle((0, 0), (TILE_W, TILE_H), layer=L["boundary"][0], datatype=L["boundary"][1]))

if os.path.exists(PLAN):
    exec(open(f"{SW_DIR}/sw_route.py").read())
exec(open(f"{SW_DIR}/fab_pass.py").read())
lib.write_gds(f"{outdir}/sg_mrt_map.gds")
# side file for checks: resistor bodies (between the pads) as 66/13
chk = gdstk.Library("CHK", unit=1e-6, precision=5e-9); cc = chk.new_cell("bodies")
for r in res_json:
    bl = LineString(r["pts"]); bl = substring(bl, PADR, bl.length - PADR)
    cc.add(gdstk.FlexPath(list(bl.coords), WR + 0.1, ends="flush", layer=66, datatype=13))
chk.write_gds(f"{outdir}/check_resistor_bodies.gds")

# export geometry for renders / web viewer
def polys_of(layer):
    out = []
    g = unary_union(geo[layer]) if geo[layer] else None
    if g is None: return out
    for p in (g.geoms if hasattr(g, "geoms") else [g]):
        out.append({"ext": [list(map(lambda v: round(v, 2), c)) for c in p.simplify(0.05).exterior.coords],
                    "holes": [[list(map(lambda v: round(v, 2), c)) for c in r.coords] for r in p.interiors]})
    return out
export = {"tile": [TILE_W, TILE_H], "layers": {}, "land": [], "nodes": node_json, "stations": stn_json, "tracks": track_json}
for lay in STACK:
    export["layers"][lay] = {"z": L[lay][2], "t": L[lay][3], "polys": polys_of(lay)}
for g in land_um:
    export["land"].append({"ext": [[round(a, 2), round(b, 2)] for a, b in g.simplify(0.05).exterior.coords],
                           "holes": [[[round(a, 2), round(b, 2)] for a, b in r.coords] for r in g.interiors]})
json.dump(export, open(f"{outdir}/sg_mrt_geometry.json", "w"))

print(f"scale {S:.4f} um/svg-unit, map {(X1-X0)*S:.1f} x {(Y1-Y0)*S:.1f} um in {TILE_W} x {TILE_H} tile")
for k, pt, m, r in nodes:
    print(k, f"({pt.x:.1f},{pt.y:.1f})", sorted({x[0] for x in m}), sorted({x[1] for x in m}, key=STACK.index))
print("PROBLEMS:" if problems else "no problems", *problems, sep="\n  ")
