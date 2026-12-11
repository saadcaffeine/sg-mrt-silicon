/*
 * Copyright (c) 2026 saadcaffeine
 * SPDX-License-Identifier: Apache-2.0
 *
 * Singapore MRT in silicon: a hand-drawn analog layout (gds/tt_um_saadcaffeine_sg_mrt_map.gds).
 * This is the blackbox stub Tiny Tapeout needs. The map is a resistor network between ua[0] and ua[1],
 * selected by NMOS switches on ui_in and uio_in. There is no digital logic; every output is tied low.
 */

`default_nettype none

module tt_um_saadcaffeine_sg_mrt_map (
    input  wire       VGND,
    input  wire       VDPWR,    // 3.3v core power supply
    input  wire [7:0] ui_in,    // [5:0] line switches (high = running), [7:6] selector to ua[0]
    output wire [7:0] uo_out,   // tied low
    input  wire [7:0] uio_in,   // [1:0] selector to ua[0], [5:2] selector to ua[1]
    output wire [7:0] uio_out,  // tied low
    output wire [7:0] uio_oe,   // tied low: all uio pins are inputs
    inout  wire [7:0] ua,       // ua[0], ua[1]: the two ends of the selected route
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);

endmodule
