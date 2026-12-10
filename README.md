![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg)

# Singapore MRT in silicon

![The MRT network as an exploded view of the sky130 metal stack](images/sg_mrt_3d.png)

This is a map of Singapore's MRT network drawn as a real chip layout. In the layout, a chip's stacked wiring layers stand in for depth: elevated track runs on the top metal, and each newer, deeper line sits one layer lower, down to the polysilicon. Every hop between two stations is also a resistor sized to the hop's track length. Measure the resistance between two stations and you get a rough measure of how far apart they are on the network.

**[Open the interactive 3D viewer](https://saadcaffeine.github.io/sg-mrt-silicon/)**: orbit the die, peel off layers, and pick two stations to read the resistance between them. The resistors carrying the current glow. You can also open the chip's breakdown switches or close whole lines and watch the resistance jump. The "On the real chip" panel shows which pins to set to read a pair of termini through the analog pins.

The layout targets a 2×2 [Tiny Tapeout](https://tinytapeout.com) tile (about 335 × 226 µm) on the open-source SkyWater sky130 process. It passes Tiny Tapeout's sky130 DRC with zero errors.

## Context

This is an example project for an extra Tiny Tapeout intro workshop at NUS, sponsored by Vensa. The workshop was added after [*In the Ether: The Rise of Sanctuary Technologies*](https://www.marinabaysands.com/museum/programmes/in-the-ether.html) at ArtScience Museum. The festival's "Experiment" strand is about microchips and open-source hardware. Tiny Tapeout makes it cheap enough for anyone to get a small design made on a real chip.

Before this, the same project drew a tardigrade-shaped inverter chain in [SiliWiz](https://app.siliwiz.com) and built it again in [Wokwi](https://wokwi.com). The MRT map goes a step further: it turns an idea into real sky130 geometry with a few Python scripts, then checks it with the same tools Tiny Tapeout uses.

## The concept

### Depth is the metal stack

A chip is built in layers: transistors at the bottom, with wiring layers stacked on top and joined by vertical *vias*. Each MRT line gets its own layer, ordered roughly by how deep the real line runs.

| Layer | Carries | Why |
|---|---|---|
| met4 (top metal) | North–South and East–West lines, elevated sections | viaducts, the sky |
| met3 | North–South and East–West lines, tunnel sections | the oldest, shallowest tunnels |
| met2 | North East Line | opened 2003 |
| met1 | Circle Line | opened 2009–2012 |
| li1 | Downtown Line | opened 2013–2017, deep |
| poly | Thomson–East Coast Line, plus every resistor | opened from 2020, the deepest |
| nwell | the island | a well in the p-substrate "sea" |

Interchanges are via stacks that connect every line meeting there. Where the NSL and EWL go underground, a via stack takes the line down from met4 to met3, like a tunnel portal. The island and its reservoirs are drawn in n-well with a pixelated coastline, because sky130 only allows n-well edges at 0°, 45° and 90°. Metal 5 is left empty, as Tiny Tapeout requires.

![Each layer on its own, plus the combined top view](images/sg_mrt_layers_2d.png)

### The network is a circuit

Each station is a circuit node, and each hop between stations is a resistor of about 30 Ω per µm of track:

- **Thomson–East Coast Line:** its 1.6 µm wide poly track already has this resistance on its own (sky130 poly is about 48 Ω per square).
- **Metal lines:** metal barely resists, so each hop is cut in the middle. The track dips through a via stack to a 0.4 µm wide poly resistor of the right length, then climbs back up. Where other lines crowd the spot, the resistor moves into a small "pod" beside the track. In the 3D view these show up as short pillars dropping to the poly layer.
- **Downtown core:** 8 short hops had no room for a resistor, so they read close to 0 Ω.

Some example readings (typical sky130 values, from `layout/network_report.txt`):

| Between | Resistance | Shortest track length |
|---|---|---|
| Tuas Link and Jurong East | 2.24 kΩ | 63 µm |
| Pasir Ris and Changi Airport | 2.19 kΩ | 72 µm |
| Punggol and HarbourFront | 3.97 kΩ | 144 µm |
| Woodlands North and Bayshore | 4.58 kΩ | 245 µm |
| Tuas Link and Changi Airport | 6.04 kΩ | 299 µm |

Across all station pairs, resistance and track distance correlate at 0.88. The match isn't exact because the network has loops: current spreads over parallel routes, such as the NSL running beside the TEL, and that lowers the resistance. That spreading is what the viewer's glow shows.

### Route finder: the current picks the way

Put a voltage across two stations and the current spreads over every route between them, in proportion to how easy each route is. Short, direct routes carry the most, and long detours carry a trickle. In the viewer, pick two stations and the resistors light up by how much power they carry. The readout lists which lines carry the biggest share.

`scripts/route_and_breakdown.py` sums this over every pair of termini to find the network's busiest links. These are the hops that most trips lean on: the North–South Line through the city, the East–West Line around Jurong East, and the Downtown Line in the east.

### Breakdown simulator: what happens when a link fails

Remove a hop or close a whole line, then measure again:

- **With a backup route,** the resistance only rises, because the current reroutes. Closing the East–West Line raises terminus-to-terminus resistance by 48% on average, and by up to 249%.
- **With no backup,** the circuit goes open and the stations beyond the break are stranded. 25 of the 81 hops are like this, mostly line tails such as the Thomson–East Coast Line's ends and the North East Line north of the city.

| `ui_in` bit (low = open) | Switch on | Share of traffic | If opened |
|---|---|---|---|
| 0 | NSL, western viaduct | 14% | reroutes, +8% on average |
| 1 | EWL, west of Jurong East | 27% | reroutes, +32% on average |
| 2 | NEL, north of the city | 18% | no backup: strands Punggol |
| 3 | CCL, eastern arc | 14% | reroutes, +2% on average |
| 4 | DTL, east | 22% | reroutes, +12% on average |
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

To read Tuas Link to Changi Airport, set `ui_in = 0b0111_1111` (line switches on, Tuas Link to `ua[0]`) and `uio_in = 0b0000_1000` (Changi Airport to `ua[1]`). The meter then reads about 6.1 kΩ for the map (including the closed EWL line switch), plus about 160 Ω for the two selector switches and a little for the pad wiring.

How it's built:

- **NMOS-only switches.** Each switch is one NMOS transistor, two fingers of 5 µm, with the minimum 0.15 µm gate, and a small diode on the gate against antenna damage. A full transmission gate would need a PMOS and a powered n-well. NMOS-only needs neither, so each "depot" is just a small hole cut in the n-well island.
- **On-resistance is an estimate.** About 80 Ω per switch (somewhere between 50 and 150 Ω) with the gate at 1.8 V and the signal near 0 V. This is a hand calculation from typical sky130 figures, not a simulation. An NMOS switch only passes low voltages well, so **keep the meter's test voltage under about 0.5 V**. Most multimeters on the 20 kΩ range do.
- **Where the switches sit.** Each line switch cuts its hop with a 3 µm gap and drops the two ends down to the transistor. Where the busiest hop had no room, the next busiest hop of that line was used. The viewer uses the hops actually built.
- **Selector.** Two switches sit beside each of the four termini, one to each analog pin. The selector costs €80 in analog pins, the two cheapest.
- **Routing.** A small maze router in `scripts/sw_route.py` wires 30 nets on met1 to met4. Every used pin gets a straight 10 µm escape stub first. Power stripes (VGND on the left edge, VDPWR on the right) run 2 µm from the top and bottom edges. All outputs share a met3 bus to VGND.
- **Staircased for the fab.** Magic, the DRC tool Tiny Tapeout runs, allows only 90° edges on poly and li1 and 45° or 90° on metal. So the submitted GDS turns every angled or curved edge into a 20 nm staircase (`scripts/fab_pass.py`), then smooths out any step that would break a width or spacing rule. The renders and the viewer use the smooth version, `layout/sg_mrt_map_smooth.gds`. The same pass adds a contacted tap to every n-well piece, and each switch has its own substrate tap.
- **Checks.** `scripts/check_connectivity.py` cuts every resistor body and checks the layout three ways. With every switch open, the map splits exactly as the netlist predicts minus the switched hops. With the line switches closed, the full map is back. Each switch's source, drain and gate land on the right net, no two pins are shorted, and no pin or power stripe touches the map directly.

## What's in the repo

```
reference/reference-map.svg   stylised MRT map the layout is traced from
scripts/make_mrt_chip.py      SVG -> GDS: tracks, stations, via stacks, resistors, netlist
scripts/make_switch_plan.py   picks the switched hops and the selector termini (layout/switch_plan.json)
scripts/switch_cell.py        the NMOS switch cell
scripts/sw_place.py           cuts the hops, places switch depots in the island (run by make_mrt_chip.py)
scripts/sw_route.py           Tiny Tapeout pins, tie-offs and the maze router (run by make_mrt_chip.py)
scripts/fab_pass.py           n-well taps and the 90-degree staircase conversion for Magic DRC (run by make_mrt_chip.py)
scripts/tt_analog_2x2_pins.json  pin positions from Tiny Tapeout's 2x2 analog template
scripts/check_connectivity.py cuts every resistor body and checks nets, switches and pins against the netlist
scripts/analyse_network.py    resistance between all station pairs
scripts/route_and_breakdown.py  route finder (current split, busiest links) and breakdown simulator
scripts/render_mrt_chip.py    the two images above
scripts/export_viewer_data.py layout -> docs/chip.json for the viewer
scripts/run_drc.sh            Tiny Tapeout's sky130 KLayout DRC deck
scripts/build.sh              rebuild everything
scripts/make_lef.py           LEF abstract for the Tiny Tapeout harness, from the template DEF
layout/                       smooth GDS for renders, SPICE netlist, network JSON, reports
info.yaml, src/project.v      Tiny Tapeout project info and the blackbox Verilog stub
gds/, lef/                    the submission GDS and LEF (copies made by build.sh)
docs/                         the 3D viewer (GitHub Pages) and docs/info.md, the Tiny Tapeout datasheet page
.github/workflows/            Tiny Tapeout's gds + precheck and docs actions
```

To rebuild, run this (it needs Python 3.10+, and KLayout for the DRC step):

```sh
pip install gdstk shapely numpy matplotlib klayout
scripts/build.sh      # regenerate layout, netlist, report, images and viewer data
scripts/run_drc.sh    # should print "DRC clean"
```

## Status and limits

- **Tiny Tapeout precheck: partly verified.** The repo follows the sky130 analog template (`info.yaml`, `src/project.v`, `gds/`, `lef/`, `docs/info.md`, workflows). Locally, these precheck steps pass: KLayout FEOL, BEOL, offgrid, zero-area, pin-label, n-well and special checks, the pin, boundary, power-pin, analog-pin, layer, cell-name and Verilog checks. Magic DRC and the Magic LEF read could not be run here and are left to the GitHub Action. The template's `viewer` job is left out because it would replace the 3D viewer on Pages.
- **Switches aren't simulated.** No sky130 SPICE models were run, so the 80 Ω on-resistance is an estimate. The NMOS bodies rely on the chip's substrate ground, with no local tap in each depot. The SPICE netlist in `layout/` describes the map only, without the switches.
- **Not geographically exact.** The source map is an AI-generated stylised drawing. Some of its interchange markers sit slightly off the lines, and the layout joins them anyway. Station names are guesses based on position.
- **Typical values only.** Resistances use typical sky130 sheet and contact figures, so expect roughly ±20% on silicon. Interchange via stacks are treated as ideal nodes.
- **No resistor marker layer.** The poly resistors don't carry the `poly:res` (66/13) identification layer, because Tiny Tapeout's DRC rejects it on angled resistors. Electrically they behave the same, and LVS would read them as poly wires.

## Credits

The layout, scripts and viewer were made with Claude (Anthropic) for saad's workshop. The tools are [gdstk](https://github.com/heitzmann/gdstk), [Shapely](https://shapely.readthedocs.io), [KLayout](https://www.klayout.de), [three.js](https://threejs.org), and the [SkyWater sky130 PDK](https://github.com/google/skywater-pdk) via [Tiny Tapeout](https://tinytapeout.com).
