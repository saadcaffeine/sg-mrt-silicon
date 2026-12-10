"""Effective resistance between MRT stations from sg_mrt_network.json. python3 -I analyse_network.py <dir>"""
import sys, json, heapq, numpy as np
d = sys.argv[1]
net = json.load(open(f"{d}/sg_mrt_network.json"))
N = len(net["nodes"]); E = net["edges"]
G = np.zeros((N, N))
adj = {i: [] for i in range(N)}
for e in E:
    g = 1.0 / max(e["R"], 1e-3)          # near-zero hops ~ 1 mohm
    a, b = e["a"], e["b"]
    G[a, a] += g; G[b, b] += g; G[a, b] -= g; G[b, a] -= g
    adj[a].append((b, e["len"])); adj[b].append((a, e["len"]))
M = np.zeros((N, N))           # grounded inverse (node 0 = ground); pinv is too ill-conditioned here
M[1:, 1:] = np.linalg.inv(G[1:, 1:])
Lp = M
def reff(a, b): return Lp[a, a] + Lp[b, b] - 2 * Lp[a, b]
def dist(a):
    dd = {a: 0}; q = [(0, a)]
    while q:
        x, u = heapq.heappop(q)
        if x > dd.get(u, 1e9): continue
        for v, w in adj[u]:
            if x + w < dd.get(v, 1e9): dd[v] = x + w; heapq.heappush(q, (x + w, v))
    return dd
deg = {i: len(adj[i]) for i in range(N)}
ends = [i for i in range(N) if net['nodes'][i]['name']]
pairs, R, D = [], [], []
for i in range(N):
    di = dist(i)
    for j in range(i + 1, N):
        R.append(reff(i, j)); D.append(di[j])
R, D = np.array(R), np.array(D)
print(f"nodes {N}, edges {len(E)}, resistor hops {sum(e['res'] for e in E)}, TEL hops {sum(e['layer']=='poly' for e in E)}")
print(f"total R range {R.min():.0f} .. {R.max():.0f} ohm; corr(R_eff, shortest track length) = {np.corrcoef(R, D)[0,1]:.3f}")
print(f"single-path expectation {net['ohm_per_um']:.1f} ohm/um; median R_eff/length = {np.median(R[D>20]/D[D>20]):.1f} ohm/um")
lab = lambda i: net["nodes"][i]["name"] or f"node{i}"
print("terminus pairs:")
for a in ends:
    for b in ends:
        if a < b:
            print(f"  {lab(a):17s} - {lab(b):17s}  R={reff(a,b)/1000:6.2f} kohm   track={dist(a)[b]:6.1f} um")
