<!---
This file is used to generate your project datasheet.
-->

## How it works

This tile is a map of Singapore's MRT network drawn in the sky130 metal stack. Depth is the layer: the elevated North–South and East–West tracks run on met4, their tunnels on met3, the North East Line on met2, the Circle Line on met1, the Downtown Line on li1 and the Thomson–East Coast Line on polysilicon. Interchanges are via stacks, so the whole network is one circuit.

Every hop between two stations is a polysilicon resistor sized to its track length, about 30 Ω per µm. The resistance between two stations is a measure of how far apart they are on the network. Where the network has loops, current spreads over parallel routes and the resistance drops.

![Each layer on its own, plus the combined top view](sg_mrt_layers_2d.png)

Fourteen NMOS switches sit in small holes cut in the n-well island:

- **Line switches** (`ui[0]` to `ui[5]`): one in each line, on a busy hop. High means the line is running. Pull one low and that hop opens, like a breakdown. Where the line has a backup route the resistance rises; where it doesn't, the reading goes open.
- **Terminus selector** (`ui[6]`, `ui[7]`, `uio[0]` to `uio[5]`): two switches beside each of Tuas Link, Changi Airport, Woodlands North and Marina South Pier, one to each analog pin.

There is no digital logic. All outputs are tied low and all `uio` pins are inputs.

An interactive 3D view of the layout, with a simulated ohmmeter, is at https://saadcaffeine.github.io/sg-mrt-silicon/

## How to test

1. Set `ui[5:0]` high so every line is running.
2. Pick one terminus for `ua[0]` (`ui[6]` Tuas Link, `ui[7]` Changi Airport, `uio[0]` Woodlands North, `uio[1]` Marina South Pier) and one for `ua[1]` (`uio[2]` to `uio[5]`, same order). Hold only those two selector inputs high.
3. Measure the resistance between `ua[0]` and `ua[1]` with a multimeter. Keep the test voltage below about 0.5 V, because NMOS switches pass low voltages best.
4. Pull one of `ui[5:0]` low and measure again to see the effect of that line breaking down.

Expected readings use typical sky130 values and can vary by about ±20%. For example, Tuas Link to Changi Airport should read about 6.1 kΩ for the map, plus roughly 160 Ω for the two selector switches (an estimate) and the pad wiring. Opening the East–West Line switch (`ui[1]` low) raises it to about 9.7 kΩ.

## External hardware

A multimeter (or a source-measure unit) across `ua[0]` and `ua[1]`.
