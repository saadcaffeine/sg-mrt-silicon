"""Layout-vs-graph check: cut every poly resistor body; the layout's net count must equal the graph's
component count with resistor hops removed (proves no resistor is bypassed and nothing else shorts)."""
import sys, json, klayout.db as db
d = sys.argv[1]
ly = db.Layout(); ly.read(f"{d}/sg_mrt_map.gds")
b = db.Layout(); b.read(f"{d}/check_resistor_bodies.gds")
top = ly.cell("tt_um_sg_mrt_map")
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
def comp_at(x, y):
    s = 1 / ly.dbu; pt = db.Region(db.Box(int((x - 0.05) * s), int((y - 0.05) * s), int((x + 0.05) * s), int((y + 0.05) * s)))
    for k in polys:
        for i, p in enumerate(polys[k]):
            if not (db.Region(p) & pt).is_empty(): return f((k, i))
    return None
lay_comps = {}
for n in net["nodes"]:
    c = comp_at(*n["xy"]); lay_comps[n["id"]] = c
# graph components without resistor edges
gp = {}
def g(x):
    while gp.setdefault(x, x) != x: x = gp[x]
    return x
for n in net["nodes"]: g(n["id"])
for e in net["edges"]:
    if not e["res"]: gp[g(e["a"])] = g(e["b"])
ok = True
for a in net["nodes"]:
    for bnode in net["nodes"]:
        same_l = lay_comps[a["id"]] == lay_comps[bnode["id"]]
        same_g = g(a["id"]) == g(bnode["id"])
        if same_l != same_g:
            ok = False; print("MISMATCH", a["id"], bnode["id"], "layout", same_l, "graph", same_g)
print("missing nodes:", [k for k, v in lay_comps.items() if v is None])
print("layout matches graph" if ok else "layout/graph mismatch",
      f"({len(set(lay_comps.values()))} layout islands = {len({g(n['id']) for n in net['nodes']})} graph islands)")
