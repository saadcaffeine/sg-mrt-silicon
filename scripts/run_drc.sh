#!/usr/bin/env bash
# Run Tiny Tapeout's sky130 KLayout DRC deck on the layout. Needs the klayout binary.
set -euo pipefail
cd "$(dirname "$0")/.."; ROOT="$PWD"
DECK=build/sky130A_mr.drc
mkdir -p build
[ -f "$DECK" ] || curl -sfL -o "$DECK" https://raw.githubusercontent.com/TinyTapeout/tt-support-tools/main/precheck/tech-files/sky130A_mr.drc
klayout -b -r "$DECK" -rd input="$ROOT/gds/tt_um_saadcaffeine_sg_mrt_map.gds" -rd top_cell=tt_um_saadcaffeine_sg_mrt_map \
  -rd report="$ROOT/build/drc.xml" -rd feol=true -rd beol=true -rd offgrid=true -rd floating_met=false
python3 - <<'PY'
import xml.etree.ElementTree as ET
n = sum(1 for _ in ET.parse("build/drc.xml").getroot().iter("item"))
print("DRC clean" if n == 0 else f"{n} DRC violations, see build/drc.xml")
PY
