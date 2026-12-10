"""GDS + network -> compact JSON for the 3D web viewer. python3 -I export_viewer_data.py <dir>"""
import sys, json, gdstk
from shapely.geometry import Polygon, LineString
d = sys.argv[1]
cell = [c for c in gdstk.read_gds(f"{d}/sg_mrt_map.gds").cells if c.name == "tt_um_sg_mrt_map"][0]
geo = json.load(open(f"{d}/sg_mrt_geometry.json"))
net = json.load(open(f"{d}/sg_mrt_network.json"))
tracks = [(t["line"], t["layer"], LineString(t["pts"]).buffer(0.8)) for t in geo["tracks"]]
res = [(r["line"], LineString(r["pts"]).buffer(1.0)) for r in net["resistors"]]
LAY = {"nwell": 64, "poly": 66, "li1": 67, "met1": 68, "met2": 69, "met3": 70, "met4": 71}
import os
rb = json.load(open(f"{d}/route_breakdown.json")) if os.path.exists(f"{d}/route_breakdown.json") else {}
out = {"tile": geo["tile"], "layers": {}, "net": net,
       "rb": {"flow": rb.get("flow"), "switches": rb.get("switches", []), "bridges": rb.get("bridges", [])}}
for name, l in LAY.items():
    polys = []
    for p in cell.polygons:
        if p.layer != l or p.datatype != 20: continue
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
        polys.append({"l": tag, "p": flat})
    out["layers"][name] = polys
os.makedirs(f"{d}/viewer", exist_ok=True)
json.dump(out, open(f"{d}/viewer/chip.json", "w"), separators=(",", ":"))
from collections import Counter
print({k: Counter(p["l"] for p in v) for k, v in out["layers"].items() if k != "nwell"})
