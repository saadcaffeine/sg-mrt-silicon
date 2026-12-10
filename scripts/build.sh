#!/usr/bin/env bash
# Regenerate everything from the reference SVG. Needs: pip install gdstk shapely numpy matplotlib klayout
set -euo pipefail
cd "$(dirname "$0")/.."
if [ ! -f layout/switch_plan.json ]; then
  # first pass without switches, to find the busiest hops and choose where the switches go
  python3 -I scripts/make_mrt_chip.py reference/reference-map.svg layout
  python3 -I scripts/route_and_breakdown.py layout > layout/route_breakdown_report.txt
  python3 -I scripts/make_switch_plan.py layout > /dev/null
fi
# full chip: map + resistors + switches + selector + Tiny Tapeout pins, routed
python3 -I scripts/make_mrt_chip.py reference/reference-map.svg layout
python3 -I scripts/check_connectivity.py layout
python3 -I scripts/analyse_network.py layout > layout/network_report.txt
python3 -I scripts/route_and_breakdown.py layout > layout/route_breakdown_report.txt
python3 -I scripts/export_viewer_data.py layout && mv layout/viewer/chip.json docs/chip.json && rmdir layout/viewer
python3 -I scripts/render_mrt_chip.py layout && mv layout/sg_mrt_3d.png layout/sg_mrt_layers_2d.png images/
# Tiny Tapeout submission files
TOP=$(python3 -I -c "import re;print(re.search(r'top_module:\s*\"(\S+)\"', open('info.yaml').read()).group(1))")
mkdir -p gds lef
cp layout/sg_mrt_map.gds "gds/$TOP.gds"
python3 -I scripts/make_lef.py "$TOP" "lef/$TOP.lef"
rm -f layout/check_resistor_bodies.gds
