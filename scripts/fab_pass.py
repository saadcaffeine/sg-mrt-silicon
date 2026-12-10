# ---- stage 3 (exec'd inside make_mrt_chip.py just before writing the GDS) ----
# Magic's sky130 DRC only allows 90 degree edges on poly/li1 and 45/90 on metal, and wants a contacted
# N+ tap in every n-well. 1) keep a smooth copy for renders/viewer, 2) add n-well taps,
# 3) turn every drawn layer into a Manhattan staircase (scanline fill, <= FAB_STEP/2 edge error).
FAB_STEP = 0.02
lib.write_gds(f"{outdir}/sg_mrt_map_smooth.gds")

def _layer_polys(l, dt):
    return [p for p in top.polygons if p.layer == l and p.datatype == dt]

# -- 2) n-well taps: contacted N+ taps spread over each n-well piece, away from everything on poly/li1/diff/tap
_avoid = unary_union([Polygon(p.points).buffer(0) for p in top.polygons
                      if (p.layer, p.datatype) in ((66, 20), (67, 20), (65, 20), (65, 44), (66, 44), (94, 20), (95, 20))])
_ntaps = 0; _drop = []
for nw in gdstk.boolean(_layer_polys(64, 20), [], "or"):
    P = Polygon(nw.points).buffer(0)
    core = P.buffer(-0.8, join_style=2)
    if core.is_empty: _drop.append(nw); continue
    x0, y0, x1, y1 = core.bounds
    # a tap roughly every 20 um across the piece (Magic's tap search does not always span a whole
    # irregular n-well), and at least one per piece
    spots = []
    for gx in np.arange(math.ceil(x0 * 2) / 2, x1, 0.5):
        for gy in np.arange(math.ceil(y0 * 2) / 2, y1, 0.5):
            pt = Point(gx, gy)
            if any(abs(gx - sx) < 20 and abs(gy - sy) < 20 for sx, sy in spots): continue
            if core.contains(pt) and _avoid.distance(pt) > 1.2:
                spots.append((gx, gy))
    if not spots:
        _drop.append(nw); continue   # islet too crowded for a tap: leave it out of the n-well
    for cx, cy in spots:
        for (l, dt), h in (((65, 44), 0.25), ((93, 44), 0.375), ((67, 20), 0.3)):
            top.add(gdstk.rectangle((cx - h, cy - h), (cx + h, cy + h), layer=l, datatype=dt))
        top.add(gdstk.rectangle((cx - 0.085, cy - 0.085), (cx + 0.085, cy + 0.085), layer=66, datatype=44))
        _ntaps += 1
if _drop:
    _old = _layer_polys(64, 20); _keep = gdstk.boolean(_old, _drop, "not", layer=64, datatype=20)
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

RULES = {"poly": (0.15, 0.21), "li1": (0.17, 0.17), "met1": (0.14, 0.14), "met2": (0.14, 0.14), "met3": (0.3, 0.3), "met4": (0.3, 0.3)}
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
    if s_ >= 0.3:   # wide-metal spacing (0.4): close notches inside one shape only, never between shapes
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
for lay in ("poly", "li1", "met1", "met2", "met3", "met4"):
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
