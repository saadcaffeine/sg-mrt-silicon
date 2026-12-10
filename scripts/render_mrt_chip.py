"""Render sg_mrt_map.gds: 2D layer preview + exploded 3D view. python3 -I render_mrt_chip.py <dir>"""
import sys, json, gdstk, numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as MPoly
from shapely.geometry import Polygon, Point, LineString

d = sys.argv[1]
lib = gdstk.read_gds(f"{d}/sg_mrt_map_smooth.gds"); cell = [c for c in lib.cells if c.name == "tt_um_saadcaffeine_sg_mrt_map"][0]
geo = json.load(open(f"{d}/sg_mrt_geometry.json"))
TW, TH = geo["tile"]
COL = {"NSL": "#E1251B", "EWL": "#009645", "NEL": "#9900AA", "CCL": "#FA9E0D", "DTL": "#005EC4", "TEL": "#9D5B25"}
STACK = [("poly", 66), ("li1", 67), ("met1", 68), ("met2", 69), ("met3", 70), ("met4", 71)]
LNAME = {"poly": "poly  ·  TEL + resistors", "li1": "li1  ·  DTL", "met1": "met1  ·  CCL", "met2": "met2  ·  NEL",
         "met3": "met3  ·  NSL/EWL underground", "met4": "met4  ·  NSL/EWL elevated"}
tracks = [(t["line"], t["layer"], LineString(t["pts"])) for t in geo["tracks"]]

def layer_polys(l):
    return [p.points for p in cell.polygons if p.layer == l and p.datatype == 20]

net = json.load(open(f"{d}/sg_mrt_network.json"))
resl = [(r["line"], LineString(r["pts"]).buffer(1.1)) for r in net["resistors"]]
def colour(lay, pts):
    P = Polygon(pts).buffer(0)
    if lay == "poly" and P.area < 12:
        for ln, g in resl:
            if g.intersects(P): return "#f5d58a"     # poly resistor (warm)
    if lay != "poly" and P.area < 4:
        return "#aab3bf"                             # via-stack landing pad
    c = P.representative_point()
    cand = [(ls.distance(c), ln) for ln, ly, ls in tracks if ly == lay]
    if not cand or min(cand)[0] > 6: return "#cfcfcf"
    return COL[min(cand)[1]]

def shade(hexc, f):
    c = np.array(matplotlib.colors.to_rgb(hexc)); return tuple(np.clip(c * f, 0, 1))

# ---------- 2D: one panel per layer + composite ----------
fig, axs = plt.subplots(2, 4, figsize=(22, 8.6), facecolor="#0e1116")
axs = axs.ravel()
nwell = layer_polys(64)
def base(ax, title):
    ax.set_facecolor("#16324a")
    for p in nwell: ax.add_patch(MPoly(p, fc="#2b3a2f", ec="none"))
    ax.set_xlim(0, TW); ax.set_ylim(0, TH); ax.set_aspect("equal"); ax.set_xticks([]); ax.set_yticks([])
    ax.set_title(title, color="w", fontsize=11)
for i, (lay, l) in enumerate(STACK):
    ax = axs[i]; base(ax, LNAME[lay])
    for p in layer_polys(l): ax.add_patch(MPoly(p, fc=colour(lay, p), ec="none"))
    for n in geo["nodes"]:
        if lay in n["layers"] and len(n["layers"]) > 1:
            ax.plot(*n["xy"], "o", ms=3, mfc="w", mec="k", mew=0.5)
ax = axs[6]; base(ax, "all layers (top view)")
for lay, l in STACK:
    for p in layer_polys(l): ax.add_patch(MPoly(p, fc=colour(lay, p), ec="none", alpha=0.9))
for n in geo["nodes"]:
    if len(n["layers"]) > 1: ax.plot(*n["xy"], "o", ms=4, mfc="w", mec="k", mew=0.7)
ax = axs[7]; ax.set_facecolor("#0e1116"); ax.axis("off")
txt = ("SINGAPORE MRT on sky130\n2x2 Tiny Tapeout tile, %.0f x %.0f um\n\n" % (TW, TH) +
       "depth = metal stack:\n met4  elevated NSL / EWL\n met3  underground NSL / EWL\n met2  NEL\n met1  CCL\n"
       " li1   DTL\n poly  TEL + resistors\n\nwhite dots = interchanges & portals\n(via stacks joining the layers)\n"
       "yellow on poly = hop resistors\n(~30 ohm per um of track)\n"
       "nwell (green) = the island\np-substrate (blue) = the sea")
ax.text(0.02, 0.98, txt, va="top", color="w", family="monospace", fontsize=11, transform=ax.transAxes)
plt.tight_layout(); plt.savefig(f"{d}/sg_mrt_layers_2d.png", dpi=110, facecolor=fig.get_facecolor())

# ---------- 3D exploded view (painter's algorithm, bottom layer first) ----------
ZSP = 15.0      # exaggerated vertical gap between levels (um) -- real stack is ~5 um tall
TH3 = 1.6       # drawn slab thickness
Z = {"nwell": -ZSP * 0.9, "poly": 0, "li1": ZSP, "met1": 2 * ZSP, "met2": 3 * ZSP, "met3": 4 * ZSP, "ground": 4.6 * ZSP, "met4": 5.4 * ZSP}
def P(x, y, z):   # oblique projection, looking from the south-west and above
    return (x + 0.42 * y, 0.50 * y + z)
fig = plt.figure(figsize=(18, 11), facecolor="#0b0e13"); ax = fig.add_axes([0, 0, 1, 1]); ax.set_facecolor("#0b0e13")
def slab(pts, z, fc, alpha=1.0, thick=TH3, edge=None):
    pts = np.asarray(pts)
    side = [P(x, y, z - thick) for x, y in pts]; top = [P(x, y, z) for x, y in pts]
    ax.add_patch(MPoly(side, fc=shade(fc, 0.45), ec="none", alpha=alpha))
    ax.add_patch(MPoly(top, fc=fc, ec=edge or "none", lw=0.4, alpha=alpha))
# substrate block
sub = [(0, 0), (TW, 0), (TW, TH), (0, TH)]
slab(sub, Z["nwell"] - 0.5, "#1b3550", thick=6)
for p in nwell: slab(p, Z["nwell"], "#33503c", thick=0.8)
nodes = [n for n in geo["nodes"] if len(n["layers"]) > 1]
order = [l for l, _ in STACK]
def pillars(lo_z, hi_z):
    for n in nodes:
        zs = [Z[l] for l in n["layers"]]
        a, b = max(min(zs), lo_z), min(max(zs), hi_z)
        if b > a:
            x, y = n["xy"]; w = 1.0
            quad = [P(x - w, y, a), P(x + w, y, a), P(x + w, y, b), P(x - w, y, b)]
            ax.add_patch(MPoly(quad, fc="#e8e8e8", ec="#888", lw=0.3, alpha=0.95))
prev = Z["nwell"]
for lay, l in STACK:
    if lay == "met4":   # translucent street-level plane between tunnels and viaducts
        pillars(prev, Z["ground"]); prev = Z["ground"]
        for p in nwell: ax.add_patch(MPoly([P(x, y, Z["ground"]) for x, y in p], fc="#9fc5a8", ec="none", alpha=0.10))
    pillars(prev, Z[lay]); prev = Z[lay]
    for p in layer_polys(l): slab(p, Z[lay], colour(lay, p))
    xl, yl = P(TW + 4, 4, Z[lay])
    ax.text(xl, yl, LNAME[lay], color="#cdd5df", fontsize=10, va="center")
xl, yl = P(TW + 4, 4, Z["ground"]); ax.text(xl, yl, "street level", color="#9fc5a8", fontsize=10, va="center", style="italic")
xl, yl = P(TW + 4, 4, Z["nwell"]); ax.text(xl, yl, "nwell island on p-substrate sea", color="#cdd5df", fontsize=10, va="center")
for r in net["resistors"]:   # resistor dips
    for x, y in (r["a"], r["b"]):
        a, b = Z["poly"], Z[r["layer"]]
        ax.plot(*zip(P(x, y, a), P(x, y, b)), color="#f5d58a", lw=0.7, alpha=0.8)
for n in nodes:
    x, y = n["xy"]; ax.plot(*P(x, y, Z[n["layers"][-1]] + 0.1), "o", ms=4, mfc="w", mec="#222", mew=0.6)
xs = [P(x, y, z)[0] for x in (0, TW) for y in (0, TH) for z in (Z["nwell"] - 7, Z["met4"])]
ys = [P(x, y, z)[1] for x in (0, TW) for y in (0, TH) for z in (Z["nwell"] - 7, Z["met4"])]
ax.set_xlim(min(xs) - 5, max(xs) + 110); ax.set_ylim(min(ys) - 3, max(ys) + 6); ax.set_aspect("equal"); ax.axis("off")
ax.text(0.02, 0.05, "SINGAPORE MRT  ·  sky130 metal stack, vertical scale exaggerated ~15x",
        transform=ax.transAxes, color="w", fontsize=15, weight="bold")
plt.savefig(f"{d}/sg_mrt_3d.png", dpi=110, facecolor=fig.get_facecolor())
from PIL import Image   # trim the empty sky above and below the die
im = Image.open(f"{d}/sg_mrt_3d.png"); im.crop((0, 200, im.width, 1030)).save(f"{d}/sg_mrt_3d.png")
print("ok")
