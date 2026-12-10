# ---- stage 1 (exec'd inside make_mrt_chip.py): cut hops for breakdown switches, place NMOS switch depots ----
# Defines: sw_cells (list of placed cells with terminals), sw_nets (net name -> list of terminals), nwell_holes.
import json as _json, sys as _sys
_sys.path.insert(0, SW_DIR)
import switch_cell as SC
plan = _json.load(open(PLAN))
sw_cells, sw_nets, depot_boxes = [], {}, []
CELL_W, CELL_H = SC.BBOX[2] - SC.BBOX[0], SC.BBOX[3] - SC.BBOX[1]
# keep-outs: legend (bottom-left sea), title (bottom-right sea), pin rows and power stripes
keepouts = [box(T(118, 0)[0] - 1, T(0, 548)[1] - 1, T(118, 0)[0] + 95, T(0, 548)[1] + 38),
            box(T(610, 556)[0] - 1, T(610, 556)[1] - 1, T(610, 556)[0] + 90, T(610, 556)[1] + 8),
            box(0, TILE_H - 8, TILE_W, TILE_H), box(0, 0, TILE_W, 4), box(0, 0, 5, TILE_H), box(TILE_W - 5, 0, TILE_W, TILE_H)]

def _blocked_by_art(b, margin):
    bb = b.buffer(margin, join_style=2)
    for lay in ("poly", "li1"):
        for g in geo[lay]:
            if g.intersects(bb): return True
        for g in placed[lay]:
            if g.intersects(bb): return True
    return any(k.intersects(b) for k in keepouts) or any(d.intersects(bb) for d in depot_boxes)

def place_depot(cx, cy, ncells, gap=1.5):
    """find a free axis-aligned spot near (cx,cy) for ncells switches side by side; returns origin list"""
    w = ncells * CELL_W + (ncells - 1) * gap
    best = None
    for r in np.arange(0, 40, 0.5):
        for ang in np.linspace(0, 2 * np.pi, max(8, int(r * 3)), endpoint=False):
            x0 = round((cx + r * np.cos(ang) - w / 2) / 0.05) * 0.05
            y0 = round((cy + r * np.sin(ang) - CELL_H / 2) / 0.05) * 0.05
            b = box(x0, y0, x0 + w, y0 + CELL_H)
            if b.bounds[0] < 6 or b.bounds[2] > TILE_W - 6 or b.bounds[1] < 5 or b.bounds[3] > TILE_H - 9: continue
            if not _blocked_by_art(b, 1.2):
                best = (x0, y0, b); break
        if best: break
    if not best: raise RuntimeError(f"no room for a depot near {cx:.1f},{cy:.1f}")
    x0, y0, b = best
    depot_boxes.append(b)
    # n-well hole: depot + 1.2 um, snapped outwards to the 0.5 um grid
    hb = b.buffer(1.2, join_style=2).bounds
    nwell_holes.append(box(math.floor(hb[0] * 2) / 2, math.floor(hb[1] * 2) / 2, math.ceil(hb[2] * 2) / 2, math.ceil(hb[3] * 2) / 2))
    return [(x0 - SC.BBOX[0] + i * (CELL_W + gap), y0 - SC.BBOX[1]) for i in range(ncells)]

def add_cell(ox, oy, tag):
    polys, term = SC.nmos_switch(ox, oy)
    for p in polys: top.add(p)
    for lay in ("poly", "li1"):   # make later checks aware of the cell
        l, dt = L[lay][:2]
        for p in polys:
            if p.layer == l and p.datatype == dt: placed[lay].append(Polygon(p.points))
    cell = {"tag": tag, "origin": (ox, oy), "term": term}
    sw_cells.append(cell)
    return cell

def term_box(b, layer):
    if layer == "li1":   # lift li1 terminals to met1 so the router never runs on li1
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        top.add(gdstk.rectangle((cx - 0.085, cy - 0.085), (cx + 0.085, cy + 0.085), layer=L["mcon"][0], datatype=L["mcon"][1]))
        top.add(gdstk.rectangle((cx - 0.2, cy - 0.2), (cx + 0.2, cy + 0.2), layer=L["met1"][0], datatype=L["met1"][1]))
        return {"layer": "met1", "box": (cx - 0.2, cy - 0.2, cx + 0.2, cy + 0.2)}
    return {"layer": layer, "box": b}

# 1) breakdown switches: cut the hop where there is room, away from its resistor
def find_cut(k):
    h = hops[k]; sk = h["seg"]
    busy = [(a - 0.8, b + 0.8) for a, b in cuts[sk]] + [(-1e9, h["s1"] + 1.8), (h["s2"] - 1.8, 1e9)]
    busy.sort(); free = []; cur = -1e9
    for a, b in busy:
        if a > cur: free.append((cur, a))
        cur = max(cur, b)
    free.append((cur, 1e9))
    free = [(max(a, h["s1"]), min(b, h["s2"])) for a, b in free if min(b, h["s2"]) - max(a, h["s1"]) >= 3.4]
    return max(free, key=lambda t: t[1] - t[0]) if free else None
for sw in plan["breakdown"]:
    for k in sw["candidates"]:
        fc = find_cut(k)
        if fc: break
    else:
        raise RuntimeError(f"no room for a {sw['line']} switch")
    sw["edge"] = k
    h = hops[k]; sk = h["seg"]; ls = seg_ls[sk]; lay = LINE_LAYER[seg_of[sk]]
    a, b = fc; sc = (a + b) / 2
    sa, sb = sc - 1.5, sc + 1.5
    cuts[sk].append((sa, sb))
    ends = []
    for s_ in (sa, sb):
        P_ = ls.interpolate(s_)
        if lay == "poly":   # TEL: land on li1 through a contact
            art.add(gdstk.ellipse((P_.x, P_.y), 0.8, tolerance=0.01, layer=L["poly"][0], datatype=L["poly"][1]))
            via_array(P_.x, P_.y, "licon", 0.17, 0.17, 0.5)
            top.add(gdstk.rectangle((P_.x - 0.45, P_.y - 0.45), (P_.x + 0.45, P_.y + 0.45), layer=L["npc"][0], datatype=L["npc"][1]))
            art.add(gdstk.ellipse((P_.x, P_.y), 0.75, tolerance=0.01, layer=L["li1"][0], datatype=L["li1"][1]))
            placed["li1"].append(P_.buffer(0.75)); placed["poly"].append(P_.buffer(0.8))
            ends.append(term_box((P_.x - 0.4, P_.y - 0.4, P_.x + 0.4, P_.y + 0.4), "li1"))
        elif lay == "li1":
            ends.append(term_box((P_.x - 0.4, P_.y - 0.4, P_.x + 0.4, P_.y + 0.4), "li1"))
        else:
            ends.append({"layer": lay, "box": (P_.x - 0.2, P_.y - 0.2, P_.x + 0.2, P_.y + 0.2), "own": P_.buffer(0.8, 16)})
    mid = ls.interpolate(sc)
    (ox, oy), = place_depot(mid.x, mid.y, 1)
    c = add_cell(ox, oy, f"brk_{sw['line']}")
    t = c["term"]
    sw_nets[f"brk_{sw['line']}_a"] = [ends[0], term_box(t["S"], "li1")]
    sw_nets[f"brk_{sw['line']}_b"] = [ends[1], term_box(t["D"], "li1")]
    sw_nets.setdefault(sw["pin"], []).append(term_box(t["G"], "li1"))
    sw["cut_xy"] = [round(mid.x, 2), round(mid.y, 2)]
    c["nets"] = {"S": f"brk_{sw['line']}_a", "D": f"brk_{sw['line']}_b", "G": sw["pin"]}

# 2) terminus selector: two switches beside each chosen terminus, one to each analog pin
for sel in plan["selector"]:
    gi = [i for i, n in enumerate(gnodes) if terminus_name_for(n["pt"]) == sel["terminus"]][0]
    n = gnodes[gi]; lay = LINE_LAYER[seg_of[sorted(n["on"])[0]]]
    P_ = n["pt"]
    if lay == "poly":
        via_array(P_.x, P_.y, "licon", 0.17, 0.17, 0.5)
        top.add(gdstk.rectangle((P_.x - 0.45, P_.y - 0.45), (P_.x + 0.45, P_.y + 0.45), layer=L["npc"][0], datatype=L["npc"][1]))
        art.add(gdstk.ellipse((P_.x, P_.y), 0.75, tolerance=0.01, layer=L["li1"][0], datatype=L["li1"][1]))
        placed["li1"].append(P_.buffer(0.75)); tl = "li1"
    else:
        tl = lay
    origins = place_depot(P_.x, P_.y, 2)
    tnet = f"term_{sel['terminus'].replace(' ', '_')}"
    sw_nets[tnet] = [term_box((P_.x - 0.4, P_.y - 0.4, P_.x + 0.4, P_.y + 0.4), tl) if tl == "li1" else
                     {"layer": tl, "box": (P_.x - 0.2, P_.y - 0.2, P_.x + 0.2, P_.y + 0.2), "own": P_.buffer(0.8, 16)}]
    for (ox, oy), (ua, pin) in zip(origins, sorted(sel["pins"].items())):
        c = add_cell(ox, oy, f"sel_{sel['terminus']}_{ua}")
        sw_nets[tnet].append(term_box(c["term"]["S"], "li1"))
        sw_nets.setdefault(ua, []).append(term_box(c["term"]["D"], "li1"))
        sw_nets.setdefault(pin, []).append(term_box(c["term"]["G"], "li1"))
        c["nets"] = {"S": tnet, "D": ua, "G": pin}
print(f"placed {len(sw_cells)} switch cells in {len(depot_boxes)} depots")
plan["cells"] = [{"tag": c["tag"], "nets": c["nets"],
                  "xy": {k: [round((b[0] + b[2]) / 2, 3), round((b[1] + b[3]) / 2, 3)] for k, b in c["term"].items() if k in "SDG"}} for c in sw_cells]
_json.dump(plan, open(f"{outdir}/switch_plan_used.json", "w"), indent=1)
