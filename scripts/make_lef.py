"""Write the abstract (LEF) for the Tiny Tapeout GF harness: every template pin from the 1x2 analog DEF,
the two power stripes, and a full-area obstruction on Metal1..Metal4.  python3 -I make_lef.py <top> <out.lef>"""
import os, re, sys
top, out = sys.argv[1], sys.argv[2]
here = os.path.dirname(os.path.abspath(__file__))
TILE_W, TILE_H = 346.64, 325.36
POWER = {"VGND": (1.0, 2.0, 3.0, TILE_H - 2.0, "GROUND"), "VDPWR": (TILE_W - 3.0, 2.0, TILE_W - 1.0, TILE_H - 2.0, "POWER")}
text = open(f"{here}/tt_analog_1x2.def").read()
units = int(re.search(r"UNITS DISTANCE MICRONS (\d+)", text).group(1))
pins = re.findall(r"- (\S+) \+ NET \S+ \+ DIRECTION (\S+) \+ USE (\S+)\s*\+ PORT\s*\+ LAYER (\S+) \( (\S+) (\S+) \) \( (\S+) (\S+) \)\s*\+ PLACED \( (\S+) (\S+) \)", text)
f = lambda v: f"{v:.3f}"
L = ["VERSION 5.7 ;", "  NOWIREEXTENSIONATPIN ON ;", '  DIVIDERCHAR "/" ;', '  BUSBITCHARS "[]" ;',
     f"MACRO {top}", "  CLASS BLOCK ;", f"  FOREIGN {top} ;", "  ORIGIN 0.000 0.000 ;", f"  SIZE {f(TILE_W)} BY {f(TILE_H)} ;"]
def pin(name, direction, use, layer, rect):
    L.extend([f"  PIN {name}", f"    DIRECTION {direction} ;", f"    USE {use} ;", "    PORT",
              f"      LAYER {layer} ;", "        RECT " + " ".join(f(v) for v in rect) + " ;", "    END", f"  END {name}"])
for name, d, use, layer, lx, by, rx, ty, ox, oy in pins:
    lx, by, rx, ty, ox, oy = (int(v) / units for v in (lx, by, rx, ty, ox, oy))
    pin(name, d, use, layer, (ox + lx, oy + by, ox + rx, oy + ty))
for name, (x0, y0, x1, y1, use) in POWER.items():
    pin(name, "INOUT", use, "Metal4", (x0, y0, x1, y1))
L.append("  OBS")
for layer in ("Metal1", "Metal2", "Metal3", "Metal4"):
    L += [f"      LAYER {layer} ;", f"        RECT 0.000 0.000 {f(TILE_W)} {f(TILE_H)} ;"]
L += ["  END", f"END {top}", "END LIBRARY", ""]
open(out, "w").write("\n".join(L))
print(f"{out}: {len(pins)} template pins + {len(POWER)} power pins")
