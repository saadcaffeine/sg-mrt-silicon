"""sky130 NMOS pass switch (2 fingers, W = 2 x 5 um, L = 0.15 um) with a gate antenna diode.
Local origin at bottom-left of the source bar. Returns gdstk polygons and the li1 terminal boxes."""
import sys, gdstk

LAY = {"diff": (65, 20), "poly": (66, 20), "licon": (66, 44), "npc": (95, 20), "li1": (67, 20), "nsdm": (93, 44),
       "tap": (65, 44), "psdm": (94, 20)}
W_F, L_G = 5.0, 0.15

def _r(polys, lay, x0, y0, x1, y1):
    polys.append(gdstk.rectangle((x0, y0), (x1, y1), layer=LAY[lay][0], datatype=LAY[lay][1]))

def _licons(polys, x0, x1, y0, y1):   # column of 0.17 licons, pitch 0.34, centred in [x0,x1] between y0..y1
    cx = (x0 + x1) / 2; n = int((y1 - y0 - 0.17) // 0.34) + 1
    span = (n - 1) * 0.34 + 0.17; ys = y0 + (y1 - y0 - span) / 2
    for i in range(n):
        y = ys + i * 0.34
        _r(polys, "licon", round(cx - 0.085, 3), round(y, 3), round(cx + 0.085, 3), round(y + 0.17, 3))

def nmos_switch(ox=0.0, oy=0.0):
    p = []
    S1, G1, D, G2, S2 = (0, 0.55), (0.55, 0.70), (0.70, 1.25), (1.25, 1.40), (1.40, 1.95)
    _r(p, "diff", 0, 0, 1.95, W_F)
    for g in (G1, G2):                                   # gates with 0.4 um endcaps below, bar on top
        _r(p, "poly", g[0], -0.4, g[1], W_F + 0.55)
    _r(p, "poly", 0.55, W_F + 0.2, 2.75, W_F + 0.55)     # gate bar
    _r(p, "poly", 2.2, W_F + 0.2, 2.75, W_F + 0.75)      # gate contact pad
    _r(p, "licon", 2.39, W_F + 0.39, 2.56, W_F + 0.56)
    _r(p, "npc", 2.24, W_F + 0.24, 2.71, W_F + 0.71)
    for c in (S1, D, S2):
        _licons(p, c[0], c[1], 0.15, W_F - 0.15)
    # li1: sources joined by a bar below the gates' endcaps, drain runs up over the gate bar
    _r(p, "li1", 0.105, -1.0, 0.445, W_F - 0.05)
    _r(p, "li1", 1.505, -1.0, 1.845, W_F - 0.05)
    _r(p, "li1", 0.105, -1.4, 1.845, -0.7)               # S terminal bar
    _r(p, "li1", 0.805, 0.05, 1.145, W_F + 1.4)
    _r(p, "li1", 0.6, W_F + 1.0, 1.35, W_F + 1.6)        # D terminal pad
    _r(p, "li1", 2.2, W_F + 0.31, 2.75, W_F + 0.64)      # G pad over poly contact
    # antenna diode on the gate: small n+ diffusion to substrate
    _r(p, "diff", 3.2, W_F + 0.1, 3.8, W_F + 0.7)
    _r(p, "licon", 3.415, W_F + 0.315, 3.585, W_F + 0.485)
    _r(p, "li1", 2.2, W_F + 0.31, 3.7, W_F + 0.64)       # G pad joined to diode
    _r(p, "li1", 2.6, W_F + 0.31, 3.2, W_F + 1.2)        # G terminal tab
    _r(p, "nsdm", -0.13, -0.13, 3.93, W_F + 0.83)
    # substrate tap (p+) beside the source bar, for latch-up rule LU.2
    _r(p, "tap", 2.45, -1.4, 2.95, -0.9)
    _r(p, "licon", 2.615, -1.235, 2.785, -1.065)
    _r(p, "li1", 2.4, -1.4, 3.0, -0.85)
    _r(p, "psdm", 2.325, -1.525, 3.075, -0.775)
    for q in p: q.translate(ox, oy)
    term = {"S": (ox + 0.105, oy - 1.4, ox + 1.845, oy - 0.7),
            "D": (ox + 0.6, oy + W_F + 1.0, ox + 1.35, oy + W_F + 1.6),
            "G": (ox + 2.6, oy + W_F + 0.64, ox + 3.2, oy + W_F + 1.2)}
    return p, term

BBOX = (-0.13, -1.525, 3.93, W_F + 1.6)    # local bounding box of everything drawn

if __name__ == "__main__":
    lib = gdstk.Library(unit=1e-6, precision=5e-9); c = lib.new_cell("sw_test")
    p, t = nmos_switch(5, 5); c.add(*p); lib.write_gds(sys.argv[1] if len(sys.argv) > 1 else "/tmp/sw/sw.gds")
