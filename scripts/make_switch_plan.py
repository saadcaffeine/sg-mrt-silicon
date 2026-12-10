"""route_breakdown.json -> switch_plan.json (which hops get breakdown switches, which termini reach the analog pins)."""
import sys, json
d = sys.argv[1]
rb = json.load(open(f"{d}/route_breakdown.json"))
net = json.load(open(f"{d}/sg_mrt_network.json")); E = net["edges"]; flow = rb["flow"]
def cands(L):   # this line's hops, busiest first, that are long enough to also hold a switch
    ks = [k for k, e in enumerate(E) if e["line"] == L and e["len"] >= 12]
    return sorted(ks, key=lambda k: -flow[k])
plan = {"breakdown": [{"bit": s["bit"], "edge": s["edge"], "line": s["line"], "pin": f"ui_in[{s['bit']}]",
                       "candidates": [s["edge"]] + [k for k in cands(s["line"]) if k != s["edge"]]} for s in rb["switches"]],
        "selector": [
            {"terminus": "Tuas Link", "pins": {"ua[0]": "ui_in[6]", "ua[1]": "uio_in[2]"}},
            {"terminus": "Changi Airport", "pins": {"ua[0]": "ui_in[7]", "ua[1]": "uio_in[3]"}},
            {"terminus": "Woodlands North", "pins": {"ua[0]": "uio_in[0]", "ua[1]": "uio_in[4]"}},
            {"terminus": "Marina South Pier", "pins": {"ua[0]": "uio_in[1]", "ua[1]": "uio_in[5]"}}]}
json.dump(plan, open(f"{d}/switch_plan.json", "w"), indent=1)
print(json.dumps(plan))
