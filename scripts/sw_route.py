# ---- stage 2 (exec'd inside make_mrt_chip.py): Tiny Tapeout pins, output ties, and a small maze router ----
import heapq
DEF_PINS = _json.load(open(f"{SW_DIR}/tt_analog_2x2_pins.json"))    # name -> [x, y, w, h] (met4, from the TT DEF)
RL = ["met1", "met2", "met3", "met4"]                                # routing layers (li1 terminals are lifted to met1)
RW = {"li1": 0.3, "met1": 0.3, "met2": 0.3, "met3": 0.4, "met4": 0.4}
VIA = {0: ("via", 0.15), 1: ("via2", 0.2), 2: ("via3", 0.2)}   # between RL[i] and RL[i+1]
PADS = {"li1": 0.4, "met1": 0.4, "met2": 0.4, "met3": 0.5, "met4": 0.5}
PITCH = 0.8
GX, GY = int(TILE_W / PITCH), int(TILE_H / PITCH)
xs = (np.arange(GX) + 0.5) * PITCH; ys = (np.arange(GY) + 0.5) * PITCH

# -- TT pins (met4 pin + label) and tie-offs: every output to VGND through a met3 bus under the pin row
for name, (px, py, pw, ph) in DEF_PINS.items():
    r = (px - pw / 2, py - ph / 2, px + pw / 2, py + ph / 2)
    top.add(gdstk.rectangle(r[:2], r[2:], layer=71, datatype=20))
    top.add(gdstk.rectangle(r[:2], r[2:], layer=71, datatype=16))
    top.add(gdstk.Label(name, (px, py), layer=71, texttype=5))
for name, x in (("VGND", 1.0), ("VDPWR", TILE_W - 3.0)):
    top.add(gdstk.rectangle((x, 2), (x + 2.0, TILE_H - 2), layer=71, datatype=16))
BUS_Y = TILE_H - 4.3
outs = [n for n in DEF_PINS if n.startswith(("uo_out", "uio_out", "uio_oe"))]
for n in outs:
    px = DEF_PINS[n][0]
    top.add(gdstk.rectangle((px - 0.15, BUS_Y - 0.25), (px + 0.15, TILE_H - 0.5), layer=71, datatype=20))
    top.add(gdstk.rectangle((px - 0.25, BUS_Y - 0.25), (px + 0.25, BUS_Y + 0.25), layer=71, datatype=20))
    top.add(gdstk.rectangle((px - 0.1, BUS_Y - 0.1), (px + 0.1, BUS_Y + 0.1), layer=70, datatype=44))
top.add(gdstk.rectangle((1.5, BUS_Y - 0.25), (max(DEF_PINS[n][0] for n in outs) + 0.25, BUS_Y + 0.25), layer=70, datatype=20))
top.add(gdstk.rectangle((1.9, BUS_Y - 0.1), (2.1, BUS_Y + 0.1), layer=70, datatype=44))   # bus -> VGND stripe

# -- obstacle grids from everything drawn so far
from shapely import contains_xy
GXX, GYY = np.meshgrid(xs, ys, indexing="ij")
def grid_of(geoms, grow):
    if not geoms: return np.zeros((GX, GY), bool)
    u = unary_union([g.buffer(grow, quad_segs=4) for g in geoms])
    return contains_xy(u, GXX, GYY)
def layer_geoms(lay):
    l, dt = L[lay][:2]
    gs = [Polygon(p.points).buffer(0) for p in top.polygons if p.layer == l and p.datatype == dt]
    if lay in ("li1", "met1"):   # mcon / via cuts live on both layers they join
        pass
    return gs
CLR = 0.42   # clearance from a wire/pad edge to any foreign shape
blocked = np.zeros((len(RL), GX, GY), bool)
for i, lay in enumerate(RL):
    blocked[i] = grid_of(layer_geoms(lay), CLR + PADS[lay] / 2)
# the art of the tile edge and pin row on met4 are already in; keep the router off the tile border
blocked[:, :3, :] = True; blocked[:, -3:, :] = True; blocked[:, :, :2] = True

LAYER_GEOMS = {lay: layer_geoms(lay) for lay in RL}
from shapely.strtree import STRtree
def stub_geom(tb, cell):
    lay = RL[cell[0]]; x, y = xs[cell[1]], ys[cell[2]]
    x0, y0, x1, y1 = tb["box"]; cx, cy = min(max(x, x0), x1), min(max(y, y0), y1)
    pts = [(cx, cy), (x, cy), (x, y)]
    pts = [p for k, p in enumerate(pts) if k == 0 or abs(p[0] - pts[k - 1][0]) + abs(p[1] - pts[k - 1][1]) > 1e-6]
    return pts
def stub_ok(tb, cell):
    lay = RL[cell[0]]; pts = stub_geom(tb, cell); w = RW[lay]
    g = (LineString(pts).buffer(w / 2, cap_style=3, join_style=2) if len(pts) > 1 else Point(pts[0]).buffer(w / 2, cap_style=3))
    g = g.union(box(xs[cell[1]] - PADS[lay] / 2, ys[cell[2]] - PADS[lay] / 2, xs[cell[1]] + PADS[lay] / 2, ys[cell[2]] + PADS[lay] / 2))
    own = box(*tb["box"])
    for f in LAYER_GEOMS[lay]:
        if f.distance(g) < 0.45 and not f.intersects(own):
            return False
    return True
def cells_in(tb, slack=0.45):
    x0, y0, x1, y1 = tb["box"]
    li = RL.index(tb["layer"])
    ix = np.where((xs >= x0 - slack) & (xs <= x1 + slack))[0]; iy = np.where((ys >= y0 - slack) & (ys <= y1 + slack))[0]
    cs = [(li, i, j) for i in ix for j in iy]
    ok = [c for c in cs if stub_ok(tb, c)]
    return ok if ok else cs

def astar(starts, goals, blk):
    goalset = set(goals)
    gx = np.array([g[1] for g in goals]); gy = np.array([g[2] for g in goals])
    def hfun(n): return float(np.min(np.abs(gx - n[1]) + np.abs(gy - n[2])))
    openh = []; came = {}; gbest = {}
    for s in starts:
        gbest[s] = 0; heapq.heappush(openh, (hfun(s), 0, s)); came[s] = None
    while openh:
        f, g, n = heapq.heappop(openh)
        if n in goalset:
            path = [n]
            while came[path[-1]] is not None: path.append(came[path[-1]])
            return path[::-1]
        if g > gbest.get(n, 1e18): continue
        l, i, j = n
        nbrs = [(l, i + 1, j), (l, i - 1, j), (l, i, j + 1), (l, i, j - 1)]
        if l > 0: nbrs.append((l - 1, i, j))
        if l < len(RL) - 1: nbrs.append((l + 1, i, j))
        for m in nbrs:
            ml, mi, mj = m
            if not (0 <= mi < GX and 0 <= mj < GY) or blk[ml, mi, mj]: continue
            if ml != l and blk[l, i, j]: continue
            step = 6 if ml != l else (1.0 if ml in (2, 3) else 1.6)   # prefer the upper metals
            ng = g + step
            if ng < gbest.get(m, 1e18):
                gbest[m] = ng; came[m] = n; heapq.heappush(openh, (ng + hfun(m), ng, m))
    return None

def draw_path(path):
    geoms = {lay: [] for lay in RL}
    run = [path[0]]
    def flush(run):
        lay = RL[run[0][0]]; w = RW[lay]
        pts = [(xs[c[1]], ys[c[2]]) for c in run]
        simp = [pts[0]] + [pts[k] for k in range(1, len(pts) - 1)
                           if (pts[k][0] - pts[k - 1][0], pts[k][1] - pts[k - 1][1]) != (pts[k + 1][0] - pts[k][0], pts[k + 1][1] - pts[k][1])] + [pts[-1]]
        if len(simp) == 1:
            x, y = simp[0]; h = PADS[lay] / 2
            geoms[lay].append(box(x - h, y - h, x + h, y + h))
        else:
            geoms[lay].append(LineString(simp).buffer(w / 2, cap_style=3, join_style=2))
    for a, b in zip(path, path[1:]):
        if a[0] != b[0]:
            flush(run); run = [b]
            lo = min(a[0], b[0]); x, y = xs[a[1]], ys[a[2]]
            cut, sz = VIA[lo]
            for lay in (RL[lo], RL[lo + 1]):
                h = PADS[lay] / 2
                geoms[lay].append(box(x - h, y - h, x + h, y + h))
            top.add(gdstk.rectangle((x - sz / 2, y - sz / 2), (x + sz / 2, y + sz / 2), layer=L[cut][0], datatype=L[cut][1]))
        else:
            run.append(b)
    flush(run)
    return geoms

def connect_terminal(tb, cell):
    """join a terminal box to its grid cell on the same layer as one notch-free polygon"""
    lay = RL[cell[0]]; pts = stub_geom(tb, cell); w = RW[lay]
    x, y = xs[cell[1]], ys[cell[2]]; h = PADS[lay] / 2
    g = box(x - h, y - h, x + h, y + h).union(box(*tb["box"]))
    if tb.get("own") is not None: g = g.union(tb["own"])
    if len(pts) > 1:
        g = g.union(LineString(pts).buffer(w / 2, cap_style=3, join_style=2))
    NET_G[lay].append(g)
    return g

from shapely import set_precision
import os as _os
def emit_net():
    out = {}
    for lay, gl in NET_G.items():
        if not gl: continue
        u = unary_union(gl)
        art = [f for f in LAYER_GEOMS[lay] if f.intersects(u)]   # touching shapes are this net already
        if _os.environ.get("RT_DEBUG"):
            for f_ in art: print("     art", CUR, lay, [round(v, 1) for v in f_.bounds], "at", [round(v, 2) for v in f_.intersection(u).bounds])
        base = unary_union([u] + art)
        m = unary_union([base.buffer(0.4, join_style=2).buffer(-0.4, join_style=2), base.buffer(0.3, quad_segs=8).buffer(-0.3, quad_segs=8), base])
        from shapely.geometry import Polygon as _P, MultiPolygon as _MP
        parts = m.geoms if hasattr(m, "geoms") else [m]
        m = unary_union([_P(g.exterior, [h for h in g.interiors if _P(h).area > 1.5]) for g in parts])   # fill small holes
        m = set_precision(m, 0.005)
        for gg in (m.geoms if hasattr(m, "geoms") else [m]):
            if gg.area < 1e-6: continue
            p = gdstk.Polygon(list(gg.exterior.coords)[:-1], layer=L[lay][0], datatype=L[lay][1])
            holes = [gdstk.Polygon(list(h.coords)[:-1]) for h in gg.interiors]
            for q in (gdstk.boolean(p, holes, "not", layer=L[lay][0], datatype=L[lay][1]) if holes else [p]):
                top.add(q)
        LAYER_GEOMS[lay].append(m); out[lay] = m
        WIRES.append({"net": CUR, "layer": lay, "rings": [[[round(x, 3), round(y, 3)] for x, y in g.exterior.coords] for g in (m.geoms if hasattr(m, "geoms") else [m])]})
    return out

STUB = 10.0   # every used pin gets a straight met4 escape stub, drawn before any routing
def pin_terminal(name):
    px, py, pw, ph = DEF_PINS[name]
    yend = py - STUB if py > TILE_H / 2 else py + STUB
    return {"layer": "met4", "box": (px - 0.2, min(py, yend) - 0.2, px + 0.2, max(py, yend) + 0.2), "pin": True}

RESERVE = {}
for name in sw_nets:
    if name in DEF_PINS:
        px, py, pw, ph = DEF_PINS[name]
        yend = py - STUB if py > TILE_H / 2 else py + STUB
        blocked[3] |= grid_of([box(px - 0.2, min(py, yend) - 0.2, px + 0.2, max(py, yend) + 0.2)], CLR + PADS["met4"] / 2)
        # keep a small escape zone past the stub end free for this pin's own net
        zy0, zy1 = (yend - 3.2, yend + 0.3) if py > TILE_H / 2 else (yend - 0.3, yend + 3.2)
        RESERVE[name] = grid_of([box(px - 0.9, zy0, px + 0.9, zy1)], 0.5)
# nets: local switch links first (short), then selector terminus nets, then pin nets
order = sorted(sw_nets, key=lambda n: (0 if n.startswith("brk_") else 1 if n.startswith("term_") else 3 if n.startswith("ua") else 2, n))
route_log = {}; WIRES = []
routed = np.zeros_like(blocked)   # other nets' wires: terminal slack never unblocks these
for name in order:
    terms = list(sw_nets[name])
    if name in DEF_PINS: terms = [pin_terminal(name)] + terms
    blk = blocked.copy()
    for other, zone in RESERVE.items():
        if other != name:
            blk |= zone[None, :, :]
    def pin_cells(t):
        px_, py_ = (t["box"][0] + t["box"][2]) / 2, DEF_PINS[name][1]
        yend = t["box"][1] + 0.2 if py_ > TILE_H / 2 else t["box"][3] - 0.2
        cs = cells_in({"layer": "met4", "box": (px_ - 0.2, yend - 0.2, px_ + 0.2, yend + 0.2), "own": None}, 1.0)
        return cs
    tcells = [pin_cells(t) if t.get("pin") else cells_in(t, 1.2 if t.get("own") is not None else 0.45) for t in terms]
    for tc in tcells:
        for c in tc:
            if not routed[c]: blk[c] = False
    tcells = [[c for c in tc if not routed[c]] or tc for tc in tcells]
    NET_G = {lay: [] for lay in RL}; CUR = name
    c0 = tcells[0][len(tcells[0]) // 2]
    tree = {c0}; stubs = []
    stubs.append(connect_terminal(terms[0], c0))
    total = 0
    for t, tc in zip(terms[1:], tcells[1:]):
        path = astar(list(tc), list(tree), blk)
        if path is None:
            tc0 = tcells[0]
            free0 = [c for c in tc0 if not blk[c]]
            print("   start cells", len(tc0), "free", len(free0), "goal cells", len(tc), "free", sum(not blk[c] for c in tc))
            from collections import deque
            for lab_, cs in (("start", tc0), ("goal", list(tree))):
                seen = set(c for c in cs if not blk[c]); dq = deque(seen)
                while dq and len(seen) < 200000:
                    l, i, j = dq.popleft()
                    for m in [(l, i+1, j), (l, i-1, j), (l, i, j+1), (l, i, j-1), (l-1, i, j), (l+1, i, j)]:
                        if 0 <= m[0] < len(RL) and 0 <= m[1] < GX and 0 <= m[2] < GY and not blk[m] and m not in seen:
                            seen.add(m); dq.append(m)
                print("   reachable from", lab_, len(seen), "bbox", min(c[1] for c in seen)*PITCH, max(c[1] for c in seen)*PITCH, min(c[2] for c in seen)*PITCH, max(c[2] for c in seen)*PITCH)
            cx_, cy_ = (terms[0]["box"][0] + terms[0]["box"][2]) / 2, (terms[0]["box"][1] + terms[0]["box"][3]) / 2
            probe = Point(cx_, cy_ - 1.6)
            for lay in RL:
                near = [f for f in LAYER_GEOMS[lay] if f.distance(probe) < 1.0]
                print("    ", lay, "blocked" if blk[RL.index(lay), int(probe.x / PITCH), int(probe.y / PITCH)] else "free", [tuple(round(v, 1) for v in f.bounds) for f in near][:4])
            raise RuntimeError(f"router: no path for {name}")
        gs = draw_path(path); total += len(path)
        stubs.append(connect_terminal(t, path[0]))
        tree |= set(path)
        for lay, glist in gs.items():
            NET_G[lay].extend(glist)
            if glist:
                li = RL.index(lay)
                blocked[li] |= grid_of(glist, CLR + PADS[lay] / 2)
    for lay, m in emit_net().items():
        gm = grid_of([m], CLR + PADS[lay] / 2)
        blocked[RL.index(lay)] |= gm; routed[RL.index(lay)] |= gm
    route_log[name] = total
    print(f"  routed {name:24s} {len(terms)} terminals, {total} grid steps")

_json.dump({"wires": WIRES, "depots": [list(b.bounds) for b in depot_boxes], "route_steps": route_log},
           open(f"{outdir}/sw_shapes.json", "w"))
