"""GDS + network -> compact JSON for the 3D web viewer. python3 -I export_viewer_data.py <dir>"""
import sys, json, gdstk
from shapely.geometry import Polygon, LineString
d = sys.argv[1]
cell = [c for c in gdstk.read_gds(f"{d}/sg_mrt_map_smooth.gds").cells if c.name == "tt_um_saadcaffeine_sg_mrt_map"][0]
geo = json.load(open(f"{d}/sg_mrt_geometry.json"))
net = json.load(open(f"{d}/sg_mrt_network.json"))
tracks = [(t["line"], t["layer"], LineString(t["pts"]).buffer(0.8)) for t in geo["tracks"]]
res = [(r["line"], LineString(r["pts"]).buffer(1.0)) for r in net["resistors"]]
LAY = {"nwell": 21, "poly": 30, "met1": 34, "met2": 36, "met3": 42, "met4": 46}
import os
rb = json.load(open(f"{d}/route_breakdown.json")) if os.path.exists(f"{d}/route_breakdown.json") else {}
from shapely.geometry import box as _box
from shapely.ops import unary_union
sw = json.load(open(f"{d}/sw_shapes.json")) if os.path.exists(f"{d}/sw_shapes.json") else {"wires": [], "depots": []}
plan = json.load(open(f"{d}/switch_plan_used.json")) if os.path.exists(f"{d}/switch_plan_used.json") else {"breakdown": [], "selector": []}
pins = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "tt_analog_1x2_pins.json")))
wires = {}
for w in sw["wires"]:
    wires.setdefault(w["layer"], []).extend(Polygon(r).buffer(0) for r in w["rings"])
wires = {k: unary_union(v) for k, v in wires.items()}
depots = unary_union([_box(*b).buffer(0.5) for b in sw["depots"]]) if sw["depots"] else None
bridges = set(rb.get("bridges", []))
switches = [{"bit": s["bit"], "edge": s["edge"], "line": s["line"], "pin": s["pin"], "xy": s["cut_xy"],
             "backup": s["edge"] not in bridges} for s in plan["breakdown"]]
out = {"tile": geo["tile"], "layers": {}, "net": net,
       "rb": {"flow": rb.get("flow"), "switches": switches, "bridges": sorted(bridges)},
       "selector": plan["selector"], "pins": {n: pins[n][:2] for n in {c["nets"][k] for c in plan.get("cells", []) for k in "DG"} if n in pins},
       "ron_est": 100, "pdk": "gf180mcuD"}
for name, l in LAY.items():
    polys = []
    for p in cell.polygons:
        if p.layer != l or p.datatype != 0: continue
        flat = [round(v, 2) for xy in p.points for v in xy]
        tag = None
        if name != "nwell":
            P = Polygon(p.points).buffer(0)
            hit = [ln for ln, ly, g in tracks if ly == name and g.intersects(P)]
            rhit = [ln for ln, g in res if g.intersects(P)] if name == "poly" else []
            tag = (hit[0] if hit else ("R:" + rhit[0] if rhit else "ART"))
            if name == "poly" and rhit and P.area < 12: tag = "R:" + rhit[0]     # resistor body + pads
            if name != "poly" and not hit:
                tag = "VIA"
            if not hit and not (name == "poly" and rhit) and ((depots is not None and depots.intersects(P)) or
                                                             (name in wires and wires[name].intersection(P).area > 0.5 * P.area)):
                tag = "CTL"
        polys.append({"l": tag, "p": flat})
    out["layers"][name] = polys
os.makedirs(f"{d}/viewer", exist_ok=True)
json.dump(out, open(f"{d}/viewer/chip.json", "w"), separators=(",", ":"))
from collections import Counter
print({k: Counter(p["l"] for p in v) for k, v in out["layers"].items() if k != "nwell"})
