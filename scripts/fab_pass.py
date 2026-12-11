# ---- stage 3 (exec'd inside make_mrt_chip.py just before writing the GDS) ----
# Make the art foundry-friendly for gf180mcuD: 1) keep a smooth copy for renders/viewer, 2) add contacted
# N+ taps in the n-well, 3) turn every drawn layer into a Manhattan staircase (scanline fill,
# <= FAB_STEP/2 edge error) and clean it to the width/spacing rules, 4) cover Poly2 with N+ implant.
FAB_STEP = 0.02
lib.write_gds(f"{outdir}/sg_mrt_map_smooth.gds")

def _layer_polys(l, dt):
    return [p for p in top.polygons if p.layer == l and p.datatype == dt]

# -- 2) n-well taps: contacted N+ taps spread over each n-well piece, away from Poly2/Metal1/COMP/implants
_avoid = unary_union([Polygon(p.points).buffer(0) for p in top.polygons
                      if (p.layer, p.datatype) in ((30, 0), (34, 0), (22, 0), (33, 0), (31, 0), (32, 0))])
_ntaps = 0; _drop = []
for nw in gdstk.boolean(_layer_polys(21, 0), [], "or"):
    P = Polygon(nw.points).buffer(0)
    core = P.buffer(-1.0, join_style=2)
    if core.is_empty: _drop.append(nw); continue
    x0, y0, x1, y1 = core.bounds
    # a tap roughly every 15 um across the piece, and at least one per piece
    spots = []
    for gx in np.arange(math.ceil(x0 * 2) / 2, x1, 0.5):
        for gy in np.arange(math.ceil(y0 * 2) / 2, y1, 0.5):
            pt = Point(gx, gy)
            if any(abs(gx - sx) < 15 and abs(gy - sy) < 15 for sx, sy in spots): continue
            if core.contains(pt) and _avoid.distance(pt) > 1.3:
                spots.append((gx, gy))
    if not spots:
        _drop.append(nw); continue   # islet too crowded for a tap: leave it out of the n-well
    for cx, cy in spots:
        for (l, dt), h in (((22, 0), 0.3), ((32, 0), 0.5), ((34, 0), 0.3), ((33, 0), 0.11)):   # COMP, Nplus, Metal1, Contact
            top.add(gdstk.rectangle((cx - h, cy - h), (cx + h, cy + h), layer=l, datatype=dt))
        _ntaps += 1
if _drop:
    _old = _layer_polys(21, 0); _keep = gdstk.boolean(_old, _drop, "not", layer=21, datatype=0)
    top.remove(*_old); top.add(*_keep)
print(f"  n-well taps: {_ntaps}, islets dropped: {len(_drop)}")

# -- 3) Manhattan scanline conversion
def manhattanize(polys, step=FAB_STEP, grid=0.005):
    E = []; ys = set()
    for p in polys:
        pts = np.round(p.points / grid) * grid
        for (xa, ya), (xb, yb) in zip(pts, np.roll(pts, -1, axis=0)):
            if ya == yb: ys.add(round(ya, 3))
            else: E.append((xa, ya, xb, yb))
    if not E: return []
    E = np.array(E)
    lo = np.minimum(E[:, 1], E[:, 3]); hi = np.maximum(E[:, 1], E[:, 3])
    ymin, ymax = lo.min(), hi.max()
    Y = np.unique(np.round(np.concatenate([np.array(sorted(ys)), np.arange(math.floor(ymin / step) * step, ymax + step, step)]) / grid) * grid)
    Y = Y[(Y >= ymin) & (Y <= ymax)]
    order = np.argsort(lo); lo_s = lo[order]; E_s = E[order]; hi_s = hi[order]
    rects = []; open_ = {}
    for ya, yb in zip(Y[:-1], Y[1:]):
        ym = (ya + yb) / 2
        k = np.searchsorted(lo_s, ym, side="right")
        cand = np.nonzero(hi_s[:k] > ym)[0]
        if len(cand):
            e = E_s[cand]
            xs_ = e[:, 0] + (ym - e[:, 1]) * (e[:, 2] - e[:, 0]) / (e[:, 3] - e[:, 1])
            xs_ = np.sort(np.round(xs_ / grid) * grid)
            ivs = [(round(a, 3), round(b, 3)) for a, b in zip(xs_[0::2], xs_[1::2]) if b - a > 1e-9]
        else:
            ivs = []
        cur = {}
        for iv in ivs:
            cur[iv] = open_.pop(iv, ya)
        for (a, b), y0 in open_.items(): rects.append((a, y0, b, ya))
        open_ = cur
    for (a, b), y0 in open_.items(): rects.append((a, y0, b, Y[-1]))
    return rects

# (width, spacing) targets, um: gf180mcu 3.3 V rules plus margin (Poly2 0.18/0.24, Metal1 0.23/0.23,
# Metal2-4 0.28/0.28, wide-metal spacing 0.3)
RULES = {"poly": (0.2, 0.26), "met1": (0.25, 0.3), "met2": (0.3, 0.3), "met3": (0.3, 0.3), "met4": (0.3, 0.3)}
from shapely import set_precision as _sp
from shapely.geometry import MultiPolygon as _MP
def _manhattan_clean(g, w, s_, keep):
    """square (mitre) opening/closing a little past the rule: drops staircase bumps and notches near
    the limit. Shapes that were already rectilinear (pins, stubs, via pads) are put back exactly."""
    k = dict(join_style=2, mitre_limit=10.0)
    for _ in range(2):
        g = g.buffer(-(w / 2 + 0.012), **k).buffer(w / 2 + 0.012, **k)
        g = unary_union([g] + keep)
        g = g.buffer(s_ / 2 + 0.012, **k).buffer(-(s_ / 2 + 0.012), **k)
    if s_ >= 0.3:   # wide-metal spacing: close notches inside one shape only, never between shapes
        comps = list(g.geoms) if hasattr(g, "geoms") else [g]
        from shapely.strtree import STRtree as _T
        tr = _T(comps)
        add = g.buffer(0.212, **k).buffer(-0.212, **k).difference(g)
        fill = [a for a in (add.geoms if hasattr(add, "geoms") else [add])
                if not a.is_empty and len(tr.query(a.buffer(0.002), predicate="intersects")) == 1
                and len(tr.query(a.buffer(s_ + 0.01), predicate="intersects")) == 1]
        if fill: g = unary_union([g] + fill)
    return _sp(g, 0.005)
def _rectilinear(p):
    d = np.diff(np.vstack([p.points, p.points[:1]]), axis=0)
    return bool(np.all((np.abs(d[:, 0]) < 1e-9) | (np.abs(d[:, 1]) < 1e-9)))
def _to_gdstk(g, l, dt):
    out = []
    for pg in (g.geoms if hasattr(g, "geoms") else [g]):
        if pg.is_empty or pg.area < 1e-6: continue
        ext = gdstk.Polygon(list(pg.exterior.coords)[:-1])
        if pg.interiors:
            out += gdstk.boolean(ext, [gdstk.Polygon(list(h.coords)[:-1]) for h in pg.interiors], "not", layer=l, datatype=dt)
        else:
            ext.layer, ext.datatype = l, dt; out.append(ext)
    return out
_cnt = 0
for lay in ("poly", "met1", "met2", "met3", "met4"):
    l, dt = L[lay][:2]
    old = _layer_polys(l, dt)
    keep = [Polygon(p.points).buffer(0) for p in old if _rectilinear(p)]
    merged = gdstk.boolean(old, [], "or")
    rects = manhattanize(merged)
    top.remove(*old)
    _u = gdstk.boolean([gdstk.rectangle((a, b), (c, d)) for a, b, c, d in rects], [], "or", precision=1e-3)
    g = unary_union([Polygon(q.points).buffer(0) for q in _u])
    g = _manhattan_clean(g, *RULES[lay], keep)
    out = _to_gdstk(g, l, dt)
    for q in out:
        for f in (q.fracture(max_points=2000) if len(q.points) > 2000 else [q]):
            top.add(f); _cnt += len(f.points)
print(f"  manhattanized: {_cnt} vertices")

# -- 4) N+ implant over all Poly2 (salicided n+ poly wiring/resistors), merged with the drawn N+ and
# kept off the P+ substrate taps. Done with KLayout sizing (orthogonal, so it stays Manhattan).
import klayout.db as _kdb
_DBU = 200   # database units per um (5 nm grid)
def _toR(polys):
    r = _kdb.Region()
    for p in polys:
        r.insert(_kdb.Polygon([_kdb.Point(int(round(x * _DBU)), int(round(y * _DBU))) for x, y in p.points]))
    return r.merged()
_np_old = _layer_polys(32, 0)
_must = _toR(_np_old)                          # drawn N+ (switch cells, n-well taps): already legal
_ppb = _toR(_layer_polys(31, 0)).sized(int(0.4 * _DBU))
_np = (_toR(_layer_polys(30, 0)).sized(int(0.3 * _DBU)) + _must).merged() - _ppb
_c = int(0.23 * _DBU)
def _cl(r, d): return r.sized(d).merged().sized(-d).merged()   # closing
def _op(r, d): return r.sized(-d).merged().sized(d).merged()   # opening
for _ in range(3):
    _np = _op(_cl(_np, _c), _c)
    _np = ((_np - _ppb) + _must).merged()
for _ in range(6):   # bridge the gaps a square closing cannot (corner to corner, next to the drawn N+)
    _other = (_np - _must.sized(2)).merged()
    _fill = _other.sized(50) & _must.sized(50)
    _f2 = _kdb.Region([_e.bbox().enlarged(30, 30) for _e in _np.space_check(80).each()])
    _np = _cl((_np + _fill + _f2).merged() - _ppb, _c)
    if _np.space_check(80).count() == 0 and _np.width_check(80).count() == 0: break
print(f"  N+ implant: width<0.4 {_np.width_check(80).count()}, space<0.4 {_np.space_check(80).count()}")
top.remove(*_np_old)
_n = 0
for _p in _np.each():
    _hull = gdstk.Polygon([(q.x / _DBU, q.y / _DBU) for q in _p.each_point_hull()])
    _holes = [gdstk.Polygon([(q.x / _DBU, q.y / _DBU) for q in _p.each_point_hole(k)]) for k in range(_p.holes())]
    for q in (gdstk.boolean(_hull, _holes, "not", layer=32, datatype=0) if _holes else [_hull]):
        q.layer, q.datatype = 32, 0
        for f in (q.fracture(max_points=2000) if len(q.points) > 2000 else [q]):
            top.add(f); _n += 1
print(f"  N+ implant polygons: {_n}")

# -- 5) put every contact/via cut on the 5 nm manufacturing grid (the drawn arrays are centred on
# arbitrary points): snap the lower-left corner, keep the exact cut size
_G = 0.005
_ncut = 0
for _p in [p for p in top.polygons if (p.layer, p.datatype) in ((33, 0), (35, 0), (38, 0), (40, 0))]:
    (_x0, _y0), (_x1, _y1) = _p.bounding_box()
    _w = round((_x1 - _x0) / _G) * _G; _h = round((_y1 - _y0) / _G) * _G
    _x0 = round(_x0 / _G) * _G; _y0 = round(_y0 / _G) * _G
    top.remove(_p)
    top.add(gdstk.rectangle((round(_x0, 3), round(_y0, 3)), (round(_x0 + _w, 3), round(_y0 + _h, 3)), layer=_p.layer, datatype=_p.datatype))
    _ncut += 1
print(f"  cuts snapped to the 5 nm grid: {_ncut}")
