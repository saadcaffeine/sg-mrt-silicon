# Singapore MRT in silicon

![The MRT network as an exploded view of the sky130 metal stack](images/sg_mrt_3d.png)

This is a map of Singapore's MRT network drawn as a real chip layout. In the layout, a chip's stacked wiring layers stand in for depth: elevated track runs on the top metal, and each newer, deeper line sits one layer lower, down to the polysilicon. Every hop between two stations is also a resistor sized to the hop's track length. Measure the resistance between two stations and you get a rough measure of how far apart they are on the network.

**[Open the interactive 3D viewer](https://saadcaffeine.github.io/sg-mrt-silicon/)**: orbit the die, peel off layers, and pick two stations to read the resistance between them. The resistors carrying the current glow.

The layout targets a 2×2 [Tiny Tapeout](https://tinytapeout.com) tile (about 335 × 226 µm) on the open-source SkyWater sky130 process. It passes Tiny Tapeout's sky130 DRC with zero errors.

## Context

This is an example project for a Tiny Tapeout intro workshop at NUS, sponsored by Vensa, as part of [*In the Ether: The Rise of Sanctuary Technologies*](https://www.marinabaysands.com/museum/programmes/in-the-ether.html) at ArtScience Museum. The festival's "Experiment" strand is about microchips and open-source hardware. Tiny Tapeout makes it cheap enough for anyone to get a small design made on a real chip.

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

## What's in the repo

```
reference/reference-map.svg   stylised MRT map the layout is traced from
scripts/make_mrt_chip.py      SVG -> GDS: tracks, stations, via stacks, resistors, netlist
scripts/check_connectivity.py cuts every resistor body and checks the layout splits exactly as the netlist predicts
scripts/analyse_network.py    resistance between all station pairs
scripts/render_mrt_chip.py    the two images above
scripts/export_viewer_data.py layout -> docs/chip.json for the viewer
scripts/run_drc.sh            Tiny Tapeout's sky130 KLayout DRC deck
scripts/build.sh              rebuild everything
layout/                       sg_mrt_map.gds, SPICE netlist, network JSON, report
docs/                         the 3D viewer (GitHub Pages)
```

To rebuild, run this (it needs Python 3.10+, and KLayout for the DRC step):

```sh
pip install gdstk shapely numpy matplotlib klayout
scripts/build.sh      # regenerate layout, netlist, report, images and viewer data
scripts/run_drc.sh    # should print "DRC clean"
```

## Status and limits

- **Not yet a submittable Tiny Tapeout project.** The template's pins and power hookup aren't wired. The next step is to bring a few termini out to analog pins so the network can be measured on a real chip.
- **Not geographically exact.** The source map is an AI-generated stylised drawing. Some of its interchange markers sit slightly off the lines, and the layout joins them anyway. Station names are guesses based on position.
- **Typical values only.** Resistances use typical sky130 sheet and contact figures, so expect roughly ±20% on silicon. Interchange via stacks are treated as ideal nodes.
- **No resistor marker layer.** The poly resistors don't carry the `poly:res` (66/13) identification layer, because Tiny Tapeout's DRC rejects it on angled resistors. Electrically they behave the same, and LVS would read them as poly wires.

## Credits

The layout, scripts and viewer were made with Claude (Anthropic) for saad's workshop. The tools are [gdstk](https://github.com/heitzmann/gdstk), [Shapely](https://shapely.readthedocs.io), [KLayout](https://www.klayout.de), [three.js](https://threejs.org), and the [SkyWater sky130 PDK](https://github.com/google/skywater-pdk) via [Tiny Tapeout](https://tinytapeout.com).
