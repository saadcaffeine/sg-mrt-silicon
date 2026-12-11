"""gf180mcuD 3.3 V NMOS pass switch (2 fingers, W = 2 x 5 um, L = 0.30 um) with a gate antenna diode
and a p+ substrate tap. Local origin at bottom-left of the source diffusion. Returns gdstk polygons and
the Metal1 terminal boxes. Rule margins are deliberately generous (no local gf180 DRC deck here)."""
import sys, gdstk

LAY = {"comp": (22, 0), "poly": (30, 0), "contact": (33, 0), "met1": (34, 0), "nplus": (32, 0), "pplus": (31, 0)}
W_F, L_G = 5.0, 0.30
CO, CP = 0.22, 0.50          # contact size and pitch

def _r(polys, lay, x0, y0, x1, y1):
    polys.append(gdstk.rectangle((round(x0, 3), round(y0, 3)), (round(x1, 3), round(y1, 3)), layer=LAY[lay][0], datatype=LAY[lay][1]))

def _contacts(polys, x0, x1, y0, y1):   # column of contacts centred in [x0,x1] between y0..y1
    cx = (x0 + x1) / 2; n = int((y1 - y0 - CO) // CP) + 1
    span = (n - 1) * CP + CO; ys = y0 + (y1 - y0 - span) / 2
    for i in range(n):
        y = ys + i * CP
        _r(polys, "contact", cx - CO / 2, y, cx + CO / 2, y + CO)

def nmos_switch(ox=0.0, oy=0.0):
    p = []
    S1, G1, D, G2, S2 = (0, 0.6), (0.6, 0.9), (0.9, 1.5), (1.5, 1.8), (1.8, 2.4)
    _r(p, "comp", 0, 0, 2.4, W_F)
    for g in (G1, G2):                                   # gates: 0.4 um endcap below, up into the gate bar
        _r(p, "poly", g[0], -0.4, g[1], W_F + 0.7)
    _r(p, "poly", 0.6, W_F + 0.3, 3.3, W_F + 0.7)        # gate bar (0.3 um above the diffusion)
    _r(p, "poly", 2.7, W_F + 0.3, 3.3, W_F + 0.9)        # gate contact pad
    _r(p, "contact", 2.89, W_F + 0.49, 3.11, W_F + 0.71)
    for c in (S1, D, S2):
        _contacts(p, c[0], c[1], 0.2, W_F - 0.2)
    # Metal1: sources joined by a bar below the gate endcaps, drain runs up over the gate bar
    _r(p, "met1", 0.13, -1.2, 0.47, W_F - 0.1)
    _r(p, "met1", 1.93, -1.2, 2.27, W_F - 0.1)
    _r(p, "met1", 0.13, -1.6, 2.27, -0.9)               # S terminal bar
    _r(p, "met1", 1.03, 0.1, 1.37, W_F + 1.7)
    _r(p, "met1", 0.8, W_F + 1.1, 1.6, W_F + 1.7)       # D terminal pad
    # antenna diode on the gate: small n+ diffusion to substrate, joined to the gate pad
    _r(p, "comp", 3.7, W_F + 0.3, 4.3, W_F + 0.9)
    _r(p, "contact", 3.89, W_F + 0.49, 4.11, W_F + 0.71)
    _r(p, "met1", 2.75, W_F + 0.35, 4.25, W_F + 0.85)   # G pad over poly contact + diode
    _r(p, "met1", 3.0, W_F + 0.35, 3.6, W_F + 1.5)      # G terminal tab
    _r(p, "nplus", -0.3, -0.3, 4.6, W_F + 1.2)
    # p+ substrate tap beside the source bar (latch-up)
    _r(p, "comp", 3.2, -1.6, 3.8, -1.0)
    _r(p, "contact", 3.39, -1.41, 3.61, -1.19)
    _r(p, "met1", 3.2, -1.6, 3.8, -1.0)
    _r(p, "pplus", 2.9, -1.9, 4.1, -0.7)
    for q in p: q.translate(ox, oy)
    term = {"S": (ox + 0.13, oy - 1.6, ox + 2.27, oy - 0.9),
            "D": (ox + 0.8, oy + W_F + 1.1, ox + 1.6, oy + W_F + 1.7),
            "G": (ox + 3.0, oy + W_F + 0.85, ox + 3.6, oy + W_F + 1.5)}
    return p, term

BBOX = (-0.3, -1.9, 4.6, W_F + 1.7)    # local bounding box of everything drawn

if __name__ == "__main__":
    lib = gdstk.Library(unit=1e-6, precision=5e-9); c = lib.new_cell("sw_test")
    p, t = nmos_switch(5, 5); c.add(*p); lib.write_gds(sys.argv[1] if len(sys.argv) > 1 else "/tmp/sw/sw.gds")
