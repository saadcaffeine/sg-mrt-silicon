![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg)

# Singapore MRT in silicon

![The MRT network as an exploded view of the gf180 metal stack](images/sg_mrt_3d.png)

This is a map of Singapore's MRT network drawn as a real chip layout. In the layout, a chip's stacked wiring layers stand in for depth: elevated track runs on the top metal, and each newer, deeper line sits one layer lower, down to the polysilicon. Every hop between two stations is also a resistor sized to the hop's track length. Measure the resistance between two stations and you get a rough measure of how far apart they are on the network.

**[Open the interactive 3D viewer](https://saadcaffeine.github.io/sg-mrt-silicon/)**: orbit the die, peel off layers, and pick two stations to read the resistance between them. The resistors carrying the current glow. You can also open the chip's breakdown switches or close whole lines and watch the resistance jump. The "On the real chip" panel shows which pins to set to read a pair of termini through the analog pins.

This branch targets a 1×2 [Tiny Tapeout](https://tinytapeout.com) GF tile (346.64 × 325.36 µm) on the open-source GlobalFoundries 180 nm process (gf180mcuD), for the Tiny Tapeout GF shuttle. The original sky130 version (2×2 tile, precheck green) stays on `main`.

## Context

This is an example project for an extra Tiny Tapeout intro workshop at NUS, sponsored by Vensa. The workshop was added after [*In the Ether: The Rise of Sanctuary Technologies*](https://www.marinabaysands.com/museum/programmes/in-the-ether.html) at ArtScience Museum. The festival's "Experiment" strand is about microchips and open-source hardware. Tiny Tapeout makes it cheap enough for anyone to get a small design made on a real chip.

Before this, the same project drew a tardigrade-shaped inverter chain in [SiliWiz](https://app.siliwiz.com) and built it again in [Wokwi](https://wokwi.com). The MRT map goes a step further: it turns an idea into real chip geometry with a few Python scripts, then checks it with the same tools Tiny Tapeout uses.

## The concept

### Depth is the metal stack

A chip is built in layers: transistors at the bottom, with wiring layers stacked on top and joined by vertical *vias*. Each MRT line gets its own layer, ordered roughly by how deep the real line runs.

| Layer | Carries | Why |
|---|---|---|
| Metal4 (top metal used) | North–South and East–West lines, elevated sections | viaducts, the sky |
| Metal3 | North–South and East–West lines, tunnel sections | the oldest, shallowest tunnels |
| Metal2 | North East Line | opened 2003 |
| Metal1 | Circle Line | opened 2009–2012 |
| Poly2 | Downtown Line and Thomson–East Coast Line, plus every resistor | opened from 2013, the deepest |
| Nwell | the island | a well in the p-substrate "sea" |

gf180 has one wiring layer fewer than sky130 (no local interconnect), so the Downtown and Thomson–East Coast lines share Poly2. They only meet at one interchange, where they are joined anyway.

Interchanges are via stacks that connect every line meeting there. Where the NSL and EWL go underground, a via stack takes the line down from Metal4 to Metal3, like a tunnel portal. The island and its reservoirs are drawn in n-well with a pixelated coastline. Metal5 is left empty, as Tiny Tapeout requires.

![Each layer on its own, plus the combined top view](images/sg_mrt_layers_2d.png)

### The network is a circuit

Each station is a circuit node, and each hop between stations is a resistor of about 4.4 Ω per µm of track (an estimate):

- **Downtown and Thomson–East Coast lines:** their 1.6 µm wide Poly2 tracks already have this resistance on their own (salicided n+ Poly2 is roughly 7 Ω per square).
- **Metal lines:** metal barely resists, so each hop is cut in the middle. The track dips through a via stack to a 0.4 µm wide poly resistor of the right length, then climbs back up. Where other lines crowd the spot, the resistor moves into a small "pod" beside the track. In the 3D view these show up as short pillars dropping to the poly layer.
- **Downtown core:** 6 short hops had no room for a resistor, so they read close to 0 Ω.

Some example readings (estimated gf180 values, from `layout/network_report.txt`):

| Between | Resistance | Shortest track length |
|---|---|---|
| Tuas Link and Jurong East | 0.47 kΩ | 65 µm |
| Pasir Ris and Changi Airport | 0.43 kΩ | 75 µm |
| Punggol and HarbourFront | 0.70 kΩ | 149 µm |
| Woodlands North and Bayshore | 0.72 kΩ | 252 µm |
| Tuas Link and Changi Airport | 1.17 kΩ | 309 µm |

Across all station pairs, resistance and track distance correlate at 0.88. The match isn't exact because the network has loops: current spreads over parallel routes, such as the NSL running beside the TEL, and that lowers the resistance. That spreading is what the viewer's glow shows.

### Route finder: the current picks the way

Put a voltage across two stations and the current spreads over every route between them, in proportion to how easy each route is. Short, direct routes carry the most, and long detours carry a trickle. In the viewer, pick two stations and the resistors light up by how much power they carry. The readout lists which lines carry the biggest share.

`scripts/route_and_breakdown.py` sums this over every pair of termini to find the network's busiest links. These are the hops that most trips lean on: the North–South Line through the city, the East–West Line around Jurong East, and the Downtown Line in the east.

### Breakdown simulator: what happens when a link fails

Remove a hop or close a whole line, then measure again:

- **With a backup route,** the resistance only rises, because the current reroutes. Closing the East–West Line raises terminus-to-terminus resistance by 46% on average, and by up to 241%.
- **With no backup,** the circuit goes open and the stations beyond the break are stranded. 25 of the 81 hops are like this, mostly line tails such as the Thomson–East Coast Line's ends and the North East Line north of the city.

| `ui_in` bit (low = open) | Switch on | Share of traffic | If opened |
|---|---|---|---|
| 0 | NSL, western viaduct | 14% | reroutes, +8% on average |
| 1 | EWL, west of Jurong East | 26% | reroutes, +33% on average |
| 2 | NEL, north of the city | 18% | no backup: strands Punggol |
| 3 | CCL, eastern arc | 15% | reroutes, +3% on average |
| 4 | DTL, east | 26% | reroutes, +16% on average |
| 5 | TEL, south-east | 18% | no backup: strands the eastern TEL |

The viewer lets you open these switches, or close whole lines as a what-if. The stations' resistance updates live.

## Tiny Tapeout hookup

The switches, the terminus selector, the pins and the tie-offs are drawn on the chip, routed, DRC clean, and checked for connectivity.

| Pin | What it does |
|---|---|
| `ui_in[0..5]` | Line switches for NSL, EWL, NEL, CCL, DTL, TEL. **Hold high for normal service**; pull one low to open that switch. |
| `ui_in[6]`, `ui_in[7]`, `uio_in[0]`, `uio_in[1]` | High connects Tuas Link, Changi Airport, Woodlands North or Marina South Pier to `ua[0]` |
| `uio_in[2..5]` | High connects the same four termini, in the same order, to `ua[1]` |
| `ua[0]`, `ua[1]` | The two analog pins. Put an ohmmeter across them. |
| all outputs | Tied to ground. `uio_oe` is 0, so the `uio` pins are inputs. |

To read Tuas Link to Changi Airport, set `ui_in = 0b0111_1111` (line switches on, Tuas Link to `ua[0]`) and `uio_in = 0b0000_1000` (Changi Airport to `ua[1]`). The meter then reads about 1.2 kΩ for the map plus the closed EWL line switch, plus about 200 Ω for the two selector switches (estimates) and a little for the pad wiring. On gf180 the switches are a bigger share of the reading than on sky130, because salicided poly is far less resistive.

How it's built:

- **NMOS-only switches.** Each switch is one 3.3 V NMOS transistor, two fingers of 5 µm, with a 0.30 µm gate, a small diode on the gate against antenna damage, and a p+ substrate tap. A full transmission gate would need a PMOS and a powered n-well. NMOS-only needs neither, so each "depot" is just a small hole cut in the n-well island.
- **On-resistance is an estimate.** About 100 Ω per switch (somewhere between 50 and 200 Ω) with the gate at 3.3 V and the signal near 0 V. This is a rough hand estimate, not a simulation. An NMOS switch only passes low voltages well, so **keep the meter's test voltage under about 0.5 V**. Most multimeters on the 20 kΩ range do.
- **Where the switches sit.** Each line switch cuts its hop with a 3 µm gap and drops the two ends down to the transistor. Where the busiest hop had no room, the next busiest hop of that line was used. The viewer uses the hops actually built.
- **Selector.** Two switches sit beside each of the four termini, one to each analog pin. The selector costs €80 in analog pins, the two cheapest.
- **Routing.** A small maze router in `scripts/sw_route.py` wires 30 nets on Metal1 to Metal4. Every used pin gets a straight 10 µm escape stub first. Power stripes (VGND on the left edge, VDPWR on the right) run 2 µm from the top and bottom edges. All outputs share a Metal3 bus to VGND.
- **Staircased for the fab.** The submitted GDS turns every angled or curved edge into a 20 nm staircase (`scripts/fab_pass.py`), then smooths out any step that would break a width or spacing rule. The renders and the viewer use the smooth version, `layout/sg_mrt_map_smooth.gds`. The same pass adds contacted N+ taps across the n-well and covers all Poly2 with N+ implant.
- **Checks.** `scripts/check_connectivity.py` cuts every resistor body and checks the layout three ways. With every switch open, the map splits exactly as the netlist predicts minus the switched hops. With the line switches closed, the full map is back. Each switch's source, drain and gate land on the right net, no two pins are shorted, and no pin or power stripe touches the map directly.

## What's in the repo

```
reference/reference-map.svg   stylised MRT map the layout is traced from
scripts/make_mrt_chip.py      SVG -> GDS: tracks, stations, via stacks, resistors, netlist
scripts/make_switch_plan.py   picks the switched hops and the selector termini (layout/switch_plan.json)
scripts/switch_cell.py        the NMOS switch cell
scripts/sw_place.py           cuts the hops, places switch depots in the island (run by make_mrt_chip.py)
scripts/sw_route.py           Tiny Tapeout pins, tie-offs and the maze router (run by make_mrt_chip.py)
scripts/fab_pass.py           n-well taps, N+ implant and the 90-degree staircase conversion (run by make_mrt_chip.py)
scripts/tt_analog_1x2.def     Tiny Tapeout's gf180mcuD 1x2 analog template
scripts/tt_analog_1x2_pins.json  pin positions from that template
scripts/check_connectivity.py cuts every resistor body and checks nets, switches and pins against the netlist
scripts/analyse_network.py    resistance between all station pairs
scripts/route_and_breakdown.py  route finder (current split, busiest links) and breakdown simulator
scripts/render_mrt_chip.py    the two images above
scripts/export_viewer_data.py layout -> docs/chip.json for the viewer
scripts/build.sh              rebuild everything
scripts/make_lef.py           LEF abstract for the Tiny Tapeout harness, from the template DEF
layout/                       smooth GDS for renders, SPICE netlist, network JSON, reports
info.yaml, src/project.v      Tiny Tapeout project info and the blackbox Verilog stub
gds/, lef/                    the submission GDS and LEF (copies made by build.sh)
docs/                         the 3D viewer (GitHub Pages) and docs/info.md, the Tiny Tapeout datasheet page
.github/workflows/            Tiny Tapeout's gds + precheck and docs actions
```

To rebuild, run this (it needs Python 3.10+):

```sh
pip install gdstk shapely numpy matplotlib klayout
scripts/build.sh      # regenerate layout, netlist, report, images and viewer data
```

The gf180mcuD DRC runs in the GitHub precheck (`.github/workflows/gds.yaml`).

## Status and limits

- **Tiny Tapeout GF template.** This branch follows the gf180mcuD analog template (`info.yaml` with a 1x2 tile, `src/project.v`, `gds/`, `lef/`, `docs/info.md`, workflows at `ttgf26g`). The template's `viewer` job is left out because it would replace the 3D viewer on Pages.
- **Switches aren't simulated.** No gf180 SPICE models were run, so the 100 Ω on-resistance is an estimate. The SPICE netlist in `layout/` describes the map only, without the switches.
- **Not geographically exact.** The source map is an AI-generated stylised drawing. Some of its interchange markers sit slightly off the lines, and the layout joins them anyway. Station names are guesses based on position.
- **Estimated values only.** Resistances use estimated gf180 sheet and contact figures (salicided n+ Poly2 at about 7 Ω per square), so expect them to be off by more than a typical ±20% on silicon. Interchange via stacks are treated as ideal nodes.
- **No resistor marker layer.** The Poly2 resistors are plain salicided poly wire with no `RES_MK` marker. Electrically they behave the same, and LVS would read them as poly wires.

## Credits

The layout, scripts and viewer were made with Claude (Anthropic) for saad's workshop. The tools are [gdstk](https://github.com/heitzmann/gdstk), [Shapely](https://shapely.readthedocs.io), [KLayout](https://www.klayout.de), [three.js](https://threejs.org), the [GF180MCU PDK](https://github.com/google/gf180mcu-pdk), and the [SkyWater sky130 PDK](https://github.com/google/skywater-pdk) for the original version, via [Tiny Tapeout](https://tinytapeout.com).
