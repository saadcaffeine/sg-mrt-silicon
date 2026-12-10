"""Route finder + breakdown simulator on the MRT resistor network.
python3 -I route_and_breakdown.py <layout dir>  -> writes <dir>/route_breakdown.json and prints a report.
- Route finder: inject current between two stations; the split over the hops is the 'analog route'.
  Summed over all terminus pairs this gives current-flow betweenness: the network's busiest links.
- Breakdown: remove a whole line, or a single hop, and see how terminus-to-terminus resistance jumps.
  A hop whose removal disconnects the network is a link with no backup (a bridge)."""
import sys, json, itertools, numpy as np
d = sys.argv[1]
net = json.load(open(f"{d}/sg_mrt_network.json"))
N, E = len(net["nodes"]), net["edges"]
names = {n["id"]: n["name"] for n in net["nodes"] if n["name"]}
T = sorted(names)
RMIN = 0.5   # floor for no-resistor hops (ohm) keeps the matrix well conditioned

def solve(edges_on, a, b):
    G = np.zeros((N, N))
    for k in edges_on:
        e = E[k]; g = 1 / max(e["R"], RMIN)
        G[e["a"], e["a"]] += g; G[e["b"], e["b"]] += g; G[e["a"], e["b"]] -= g; G[e["b"], e["a"]] -= g
    G[b, :] = 0; G[b, b] = 1
    I = np.zeros(N); I[a] = 1.0
    G += np.eye(N) * 1e-12            # isolated nodes stay solvable (they float at 0)
    try:
        V = np.linalg.solve(G, I)
    except np.linalg.LinAlgError:
        return np.inf, None
    if not np.isfinite(V[a]) or V[a] > 1e9: return np.inf, V
    return V[a], V

def connected(edges_on, a, b):
    adj = {i: [] for i in range(N)}
    for k in edges_on: adj[E[k]["a"]].append(E[k]["b"]); adj[E[k]["b"]].append(E[k]["a"])
    seen, st = {a}, [a]
    while st:
        u = st.pop()
        for v in adj[u]:
            if v not in seen: seen.add(v); st.append(v)
    return b in seen

ALL = list(range(len(E)))
pairs = list(itertools.combinations(T, 2))
base = {}
flow = np.zeros(len(E))
for a, b in pairs:
    R, V = solve(ALL, a, b); base[(a, b)] = R
    for k, e in enumerate(E):   # fraction of the injected current carried by each hop
        flow[k] += abs(V[e["a"]] - V[e["b"]]) / max(e["R"], RMIN)
flow /= len(pairs)
lab = lambda k: f"{E[k]['line']} hop {E[k]['a']}-{E[k]['b']}"
print("Busiest hops (average share of current over all terminus pairs):")
for k in np.argsort(-flow)[:10]:
    print(f"  {lab(k):22s} {flow[k]*100:5.1f}%   {E[k]['R']:.0f} ohm")

def impact(off):
    on = [k for k in ALL if k not in off]
    worst, rises, lost = 0, [], []
    for a, b in pairs:
        if not connected(on, a, b): lost.append((names[a], names[b])); continue
        R, _ = solve(on, a, b); rises.append(R / base[(a, b)] - 1)
    return {"mean_rise_pct": round(100 * float(np.mean(rises)), 1) if rises else None,
            "max_rise_pct": round(100 * float(np.max(rises)), 1) if rises else None, "disconnected_pairs": lost}

lines = sorted({e["line"] for e in E})
line_out = {}
print("\nWhole line closed:")
for L in lines:
    r = impact({k for k, e in enumerate(E) if e["line"] == L}); line_out[L] = r
    print(f"  {L}: mean +{r['mean_rise_pct']}%  max +{r['max_rise_pct']}%  cut-off pairs {len(r['disconnected_pairs'])}")
hop_out = []
for k in ALL:
    r = impact({k}); r["edge"] = k; hop_out.append(r)
bridges = [h["edge"] for h in hop_out if h["disconnected_pairs"]]
print(f"\nHops with no backup (cutting them strands a terminus): {len(bridges)}")
loops = sorted([h for h in hop_out if not h["disconnected_pairs"]], key=lambda h: -(h["mean_rise_pct"] or 0))
print("Most critical hops that do have a backup route:")
for h in loops[:8]:
    print(f"  {lab(h['edge']):22s} mean +{h['mean_rise_pct']}%  max +{h['max_rise_pct']}%")
json.dump({"flow": [round(float(x), 4) for x in flow], "line_out": line_out,
           "hop_out": hop_out, "bridges": bridges, "base": {f"{a}-{b}": round(float(v), 1) for (a, b), v in base.items()}},
          open(f"{d}/route_breakdown.json", "w"))

# ---- proposed breakdown switches: one per line, on its busiest hop that has room (a resistor hop or TEL poly,
# >= 12 um long, outside the packed downtown core). Bit n of ui_in opens switch n.
CORE = (150, 192, 42, 88)    # um box around the downtown core
def in_core(k):
    a, b = net["nodes"][E[k]["a"]]["xy"], net["nodes"][E[k]["b"]]["xy"]
    x, y = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    return CORE[0] < x < CORE[1] and CORE[2] < y < CORE[3]
switches = []
for bit, L in enumerate(["NSL", "EWL", "NEL", "CCL", "DTL", "TEL"]):
    ks = [k for k, e in enumerate(E) if e["line"] == L and (e["res"] or e["layer"] == "poly") and e["len"] >= 12 and not in_core(k)]
    k = max(ks, key=lambda k: flow[k])
    a, b = net["nodes"][E[k]["a"]]["xy"], net["nodes"][E[k]["b"]]["xy"]
    h = next(h for h in hop_out if h["edge"] == k)
    switches.append({"bit": bit, "edge": k, "line": L, "xy": [round((a[0] + b[0]) / 2, 2), round((a[1] + b[1]) / 2, 2)],
                     "flow_pct": round(100 * float(flow[k]), 1), "backup": not h["disconnected_pairs"],
                     "mean_rise_pct": h["mean_rise_pct"], "stranded_pairs": len(h["disconnected_pairs"])})
print("\nProposed switches (ui_in bit -> hop):")
for s in switches:
    print(f"  ui_in[{s['bit']}] {s['line']} hop {s['edge']} at {s['xy']}  carries {s['flow_pct']}%  "
          + (f"backup route, mean +{s['mean_rise_pct']}%" if s["backup"] else f"no backup, strands {s['stranded_pairs']} pairs"))
out = json.load(open(f"{d}/route_breakdown.json")); out["switches"] = switches
json.dump(out, open(f"{d}/route_breakdown.json", "w"))
