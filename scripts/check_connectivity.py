"""Layout-vs-graph check: cut every poly resistor body; the layout's net count must equal the graph's
component count with resistor hops removed (proves no resistor is bypassed and nothing else shorts)."""
import sys, json, klayout.db as db
d = sys.argv[1]
ly = db.Layout(); ly.read(f"{d}/sg_mrt_map.gds")
b = db.Layout(); b.read(f"{d}/check_resistor_bodies.gds")
top = ly.cell("tt_um_saadcaffeine_sg_mrt_map")
R = lambda l, dt: db.Region(top.begin_shapes_rec(ly.layer(l, dt)))
bodies = db.Region(b.top_cell().begin_shapes_rec(b.layer(66, 13)))
layers = {"poly": R(66, 20) - bodies, "licon": R(66, 44), "li1": R(67, 20), "mcon": R(67, 44), "met1": R(68, 20),
          "via": R(68, 44), "met2": R(69, 20), "via2": R(69, 44), "met3": R(70, 20), "via3": R(70, 44), "met4": R(71, 20)}
order = ["poly", "licon", "li1", "mcon", "met1", "via", "met2", "via2", "met3", "via3", "met4"]
# union-find over merged polygons, linked through cuts
polys = {}
for k in ["poly", "li1", "met1", "met2", "met3", "met4"]:
    polys[k] = list(layers[k].merged().each())
parent = {}
def f(x):
    while parent.setdefault(x, x) != x: x = parent[x]
    return x
def u(a, b): parent[f(a)] = f(b)
for k in polys:
    for i in range(len(polys[k])): f((k, i))
for lo, cut, hi in [("poly", "licon", "li1"), ("li1", "mcon", "met1"), ("met1", "via", "met2"), ("met2", "via2", "met3"), ("met3", "via3", "met4")]:
    for c in layers[cut].each():
        cr = db.Region(c)
        a = [i for i, p in enumerate(polys[lo]) if not (db.Region(p) & cr).is_empty()]
        bb = [i for i, p in enumerate(polys[hi]) if not (db.Region(p) & cr).is_empty()]
        for i in a:
            for j in bb: u((lo, i), (hi, j))
# ignore the decorative legend/title/power-stripe shapes: only count components touching a graph node
net = json.load(open(f"{d}/sg_mrt_network.json"))
def comp_at(x, y, only=None):
    s = 1 / ly.dbu; pt = db.Region(db.Box(int((x - 0.05) * s), int((y - 0.05) * s), int((x + 0.05) * s), int((y + 0.05) * s)))
    for k in ([only] if only else polys):
        for i, p in enumerate(polys[k]):
            if not (db.Region(p) & pt).is_empty(): return f((k, i))
    return None
lay_comps = {}
for n in net["nodes"]:
    c = comp_at(*n["xy"], n["layers"][0]); lay_comps[n["id"]] = c
# graph components without resistor edges (and, for the open-switch check, without the switched hops)
plan_p = f"{d}/switch_plan_used.json"
import os
plan = json.load(open(plan_p)) if os.path.exists(plan_p) else {"breakdown": [], "selector": [], "cells": []}
pins = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "tt_analog_2x2_pins.json")))
switched = {sw["edge"] for sw in plan["breakdown"]}

def graph_islands(skip):
    gp = {}
    def g(x):
        while gp.setdefault(x, x) != x: x = gp[x]
        return x
    for n in net["nodes"]: g(n["id"])
    for k, e in enumerate(net["edges"]):
        if not e["res"] and k not in skip: gp[g(e["a"])] = g(e["b"])
    return g

def compare(lay_of, g, label):
    ok = True
    ids = [n["id"] for n in net["nodes"]]
    for a in ids:
        for b in ids:
            if (lay_of(a) == lay_of(b)) != (g(a) == g(b)):
                ok = False; print("  MISMATCH", label, a, b, "layout", lay_of(a) == lay_of(b), "graph", g(a) == g(b))
    print(f"{label}: " + ("layout matches graph" if ok else "layout/graph MISMATCH"),
          f"({len({lay_of(i) for i in ids})} layout islands = {len({g(i) for i in ids})} graph islands)")
    return ok

print("missing nodes:", [k for k, v in lay_comps.items() if v is None])
cells = plan.get("cells", [])
term = {c["tag"]: {k: comp_at(*xy, "li1") for k, xy in c["xy"].items()} for c in cells}
ok = True
# 1) every switch open: switched hops vanish from the graph
ok &= compare(lambda i: f(lay_comps[i]), graph_islands(switched), "all switches open")
# 3) selector: S on its terminus, D on the analog pin, G on its digital pin; pins isolated from each other and from the map
pin_comp = {}
for name in {c["nets"][k] for c in cells for k in "DG" if c["nets"][k] in pins}:
    x, y = pins[name][:2]; pin_comp[name] = comp_at(x, y, "met4")
name_node = {n["name"]: n["id"] for n in net["nodes"] if n.get("name")}
node_comps = {f(v) for v in lay_comps.values()}
for c in cells:
    t = {k: f(v) if v is not None else None for k, v in term[c["tag"]].items()}
    if None in t.values(): ok = False; print("  terminal not found", c["tag"], t); continue
    if len(set(t.values())) != 3: ok = False; print("  S/D/G shorted in", c["tag"])
    if t["G"] != f(pin_comp[c["nets"]["G"]]): ok = False; print("  gate not on", c["nets"]["G"], c["tag"])
    if c["tag"].startswith("sel_"):
        tn = c["nets"]["S"][5:].replace("_", " ")
        if t["S"] != f(lay_comps[name_node[tn]]): ok = False; print("  selector source not on", tn)
        if t["D"] != f(pin_comp[c["nets"]["D"]]): ok = False; print("  selector drain not on", c["nets"]["D"])
pcs = {n: f(v) for n, v in pin_comp.items()}
import collections
dup = [n for n, v in pcs.items() if list(pcs.values()).count(v) > 1]
if dup: ok = False; print("  pins shorted together:", dup)
gnd = f(comp_at(2.0, 100.0, "met4")); pwr = f(comp_at(332.88, 100.0, "met4"))   # VGND stripe x 1..3, VDPWR stripe x 331.88..333.88
if gnd in set(pcs.values()) | node_comps or pwr in set(pcs.values()) | node_comps | {gnd}: ok = False; print("  power stripe touches a signal")
outs = [n for n in pins if n.startswith(("uo_out", "uio_out", "uio_oe"))]
_bad = [n for n in outs if f(comp_at(*pins[n][:2], "met4")) != gnd]
if _bad: ok = False; print("  output pins not tied to VGND:", _bad)
touch = [n for n, v in pcs.items() if v in node_comps]
if touch: ok = False; print("  pins touching the map directly:", touch)
# 2) breakdown switches closed (S tied to D): the full network is back
for c in cells:
    if c["tag"].startswith("brk_"): u(term[c["tag"]]["S"], term[c["tag"]]["D"])
ok &= compare(lambda i: f(lay_comps[i]), graph_islands(set()), "line switches closed")
print(f"switches: {len(cells)} cells, {len(pcs)} pins checked")
print("CONNECTIVITY OK" if ok else "CONNECTIVITY FAILED")
if os.environ.get("DEBUG_PINS"):
    for n in os.environ["DEBUG_PINS"].split(","):
        cc = f(pin_comp[n])
        print(n, "nodes:", [i for i, v in lay_comps.items() if f(v) == cc])
        for k in polys:
            for i, p in enumerate(polys[k]):
                if f((k, i)) == cc:
                    b = p.bbox(); print("   ", k, i, round(b.left*ly.dbu,2), round(b.bottom*ly.dbu,2), round(b.right*ly.dbu,2), round(b.top*ly.dbu,2))
