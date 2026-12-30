#!/usr/bin/env python3
"""Make the PDF reports from the map data, so both always show the same numbers.

  make_reports.py build LAYERS_DIR OUT_DIR
      Write two PDFs per location, and source.sha256:
        <site>_latest.pdf          the report with the map
        <site>_summary_latest.pdf  the same results as one table
  make_reports.py current LAYERS_DIR REPORTS_DIR
      Exit 0 if the reports were made from this map data by this version of the script and
      its images, 1 if they need to be made again.

"build" needs WeasyPrint and the Carlito and Inter fonts; see README. All positions are in
points from the top left of a letter page, measured from the original Word reports.
"""

import argparse
import hashlib
import sys
from html import escape
from pathlib import Path
from typing import NamedTuple

from wq_geojson import LOCATIONS, SUBSITES, DataError, load

IMAGES = Path(__file__).resolve().parent / "report_images"
STAMP = "source.sha256"
NO3_ELEVATED = 2  # ppm; above this is "elevated"
MONTHS = {m[:3]: m for m in (
    "January February March April May June July August September October November December".split()
)}
FIB_FIELDS = ("fib_pct_nondetect", "fib_pct_positive", "fib_pct_elevated")
NO3_FIELDS = ("no3_avg", "no3_low", "no3_high")


class Layout(NamedTuple):
    """Where things go on one location's map. Boxes are (left, top, width, height)."""
    map: tuple
    title: tuple
    legend: tuple
    table: tuple  # (width, height) of every site table
    tables: dict  # site number -> (left, top)
    place: str  # used in the introduction
    name: str  # used in the map title
    markers: dict = {}  # site number -> center; empty if they are part of the image
    arrow: tuple | None = None


# Keyed by the file name of the report. Add new locations here.
LAYOUTS = {
    "honaunau": Layout(
        map=(73.5, 334.3, 468.5, 343.9),
        title=(79.1, 340.9, 190.2, 44.4),
        legend=(373.0, 616.1, 145.3, 48.0),
        table=(99.2, 60.0),
        tables={1: (84.2, 591.3), 2: (205.9, 585.6), 3: (193.2, 442.2), 4: (332.2, 524.7), 5: (441.4, 476.3)},
        place="at Hōnaunau Bay",
        name="Hōnaunau Shoreline",
    ),
    "papa": Layout(
        map=(145.8, 334.4, 325.0, 344.9),
        title=(150.2, 338.6, 145.0, 37.8),
        legend=(326.2, 613.7, 140.7, 61.0),
        table=(105.0, 66.5),
        tables={1: (361.9, 338.7), 2: (361.9, 411.8), 3: (364.4, 489.1), 4: (148.7, 454.7), 5: (215.2, 609.8)},
        place="at Pāpā Bay",
        name="Pāpā Bay",
        markers={1: (348.1, 418.9), 2: (328.7, 454.1), 3: (321.6, 482.1), 4: (222.2, 561.5), 5: (183.3, 644.2)},
        arrow=(146.1, 377.3, 22.1, 52.4),
    ),
    "puako": Layout(
        map=(67.0, 337.9, 478.4, 338.9),
        title=(77.7, 350.6, 199.5, 50.7),
        legend=(367.0, 606.7, 165.7, 54.7),
        table=(113.5, 68.4),
        tables={1: (427.5, 412.8), 2: (395.7, 487.5), 3: (269.4, 462.3), 4: (222.2, 533.1), 5: (171.0, 603.9)},
        place="along the Puakō shoreline",
        name="Puakō Shoreline",
        markers={1: (512.3, 379.3), 2: (420.7, 396.1), 3: (313.0, 451.0), 4: (187.1, 551.5), 5: (160.6, 620.8)},
        arrow=(67.0, 612.4, 21.5, 51.0),
    ),
}

MAP_STYLE = """
@page { size: 612pt 792pt; margin: 0 }
body { margin: 0; font-family: Carlito; color: #000 }
div, img, svg, table { position: absolute; box-sizing: border-box }
.frame { left: 61.5pt; top: 43.5pt; width: 496pt; height: 107.5pt; border: 2.2pt solid #137e9f; border-radius: 17pt }
.heading { left: 240pt; width: 300pt; text-align: center; font-weight: bold; white-space: nowrap }
.intro { left: 72pt; top: 162.8pt; width: 468pt; font-size: 13.9pt; line-height: 17.1pt; text-align: justify }
.center { left: 72pt; width: 468pt; text-align: center; white-space: nowrap }
.methods { top: 274.6pt; height: 56.6pt; background: #0f9ed5; text-align: center; font-size: 10.6pt;
           line-height: 12.75pt; font-style: italic; white-space: nowrap }
.methods b.head { display: block; font-size: 13.9pt; line-height: 17.3pt; font-style: normal; color: #fff; margin-top: .4pt }
.map { border: .5pt solid #000 }
.title { background: #fff; border: .75pt solid #000; white-space: nowrap; padding-left: .45em; line-height: 1.22 }
.title u { font-weight: bold }
table { border-collapse: collapse; table-layout: fixed; background: #fff; font-family: Inter; text-align: center }
td { border: .75pt solid #000; padding: 0; line-height: 1.05; vertical-align: middle; overflow: hidden }
.grey { background: #d1d1d1 } sub { font-size: .65em; line-height: 0 }
.g { background: #47d45a } .o { background: #ff9300 } .r { background: #f00 }
.marker { border: 1.2pt solid #000; border-radius: 50%; background: #0ff; font: bold 9pt Inter; text-align: center }
"""

SUMMARY_STYLE = """
@page { size: 612pt 792pt; margin: 40pt 45pt }
body { margin: 0; font: 10pt/15.2pt Inter; color: #364153 }
.brand { font-size: 10.5pt; font-weight: bold; letter-spacing: 1.2pt; color: #34728d }
header { border-bottom: 2.3pt solid #34728d; padding-bottom: 8pt; position: relative }
h1 { font-size: 18.5pt; line-height: 26pt; margin: 2pt 0 0; color: #111729; letter-spacing: -.35pt }
.sub { color: #4a5567 }
.facts { position: absolute; right: 0; bottom: 8pt; text-align: right; font-size: 9pt; line-height: 12.8pt }
.facts b { color: #34728d; font-size: 9.7pt }
p { margin: 4pt 0 0 } sub { font-size: .7em; line-height: 0 }
h2 { font-size: 13pt; line-height: 18pt; color: #34728d; margin: 17pt 0 5pt; padding-bottom: 3pt; border-bottom: .6pt solid #dfe4ea }
table { border-collapse: collapse; width: 100%; table-layout: fixed }
td, th { border: .7pt solid #cdd5e0 }
.methods td { background: #f8fafc; padding: 7pt 10pt; vertical-align: top; font-size: 9.6pt; line-height: 13.8pt; color: #1d2334 }
.methods b.head { display: block; font-size: 10.3pt; line-height: 16pt; color: #111729 }
.results { text-align: center; font-size: 9.8pt }
.results td, .results th { height: 23.5pt; padding: 0; color: #1d2334 }
.results thead .top th { background: #34728d; color: #fff }
.results thead .cols th { background: #e3f1fd; color: #111729 }
.results .site { background: #f2f5f9; color: #111729; text-align: left; padding-left: 10pt }
.results td.g { background: #e2fbe8; color: #306339; font-weight: bold }
.results td.o { background: #fceed8; color: #8e3b1f; font-weight: bold }
.results td.r { background: #f9e3e2; color: #8c2822; font-weight: bold }
.results td.high { color: #8c2822; font-weight: bold }
"""


def number(value: float | None) -> str:
    """0 rather than 0.0, as in the original reports; a dash if not tested."""
    return "–" if value is None else f"{value:g}"


def percent(value: int | None) -> str:
    return "–" if value is None else f"{value}%"


def long_period(period: str) -> list[str]:
    """'Mar 2024 – Dec 2026' -> ['March 2024', 'December 2026']"""
    return [f"{MONTHS[part[:3]]}{part[3:]}" for part in period.split(" – ")]


def box(left: float, top: float, width: float, height: float) -> str:
    return f"left:{left}pt;top:{top}pt;width:{width}pt;height:{height}pt"


def site_table(layout: Layout, site: dict) -> str:
    width, height = layout.table
    row = height / 5 - .75  # the border is added to each row
    cells = [f'<td class="{c}">{percent(site[f])}</td>' for c, f in zip("gor", FIB_FIELDS)]
    ppm = [f"<td>{number(site[f])}</td>" for f in NO3_FIELDS]
    return (
        f'<table style="{box(*layout.tables[site["site_number"]], width, height)};font-size:{row * .52:.2f}pt">'
        '<colgroup><col style="width:29.2%"><col><col><col></colgroup>'
        f'<tr style="height:{row}pt" class="grey"><td colspan="4"><b>Site {site["site_number"]}</b></td></tr>'
        f'<tr style="height:{row}pt"><td class="grey" rowspan="2"><b>FIBs</b><br>(MPN)</td>'
        "<td><b><i>0</i></b></td><td><b><i>0-35</i></b></td><td><b><i>&gt; 35</i></b></td></tr>"
        f'<tr style="height:{row}pt">{"".join(cells)}</tr>'
        f'<tr style="height:{row}pt"><td class="grey" rowspan="2"><b>NO<sub>3</sub></b><br>(ppm)</td>'
        "<td><b><i>Avg</i></b></td><td><b><i>Low</i></b></td><td><b><i>High</i></b></td></tr>"
        f'<tr style="height:{row}pt">{"".join(ppm)}</tr></table>'
    )


def map_report(key: str, sites: list[dict]) -> str:
    layout, first = LAYOUTS[key], sites[0]
    start, end = long_period(first["period"])
    size = min(layout.title[3] / 3.95, layout.title[2] / 17.2)
    out = [
        '<div class="frame"></div>',
        f'<img src="akoakoa_logo.png" style="{box(78.5, 55.6, 140.7, 91.3)}">',
        '<div class="heading" style="top:77.5pt;font-size:18pt">ʻĀkoʻakoʻa Water Quality Update:</div>',
        f'<div class="heading" style="top:100pt;font-size:24pt">{escape(first["location"])}</div>',
        f'<div class="intro">ʻĀkoʻakoʻa conducts water quality sampling {layout.place} to test for indicators '
        "of wastewater contamination. Water samples are collected during early morning low tide from "
        "locations where fresh groundwater from land emerges onto the reef, and analyzed for fecal "
        "indicator bacteria and nitrate levels at the 3RC lab.</div>",
        f'<div class="center" style="top:244pt;font-size:13.9pt"><b>Cumulative results from {start} through {end}:</b></div>',
        f'<div class="center" style="top:261pt;font-size:12pt"><i>Summarized over {first["location_events"]} sampling '
        f'event{"" if first["location_events"] == 1 else "s"}</i></div>',
        '<div class="methods" style="left:72.5pt;width:274.6pt"><b class="head">Fecal indicator bacteria</b>'
        "Tested using IDEXX Enterolert Quanti-Tray method.<br><b>Positive values indicate wastewater "
        "contamination.</b><br>Values &gt; 35 are considered elevated.</div>",
        '<div class="methods" style="left:347pt;width:192.5pt"><b class="head">Nitrate levels</b>'
        "Tested using Hanna marine photometer.<br><b>High nutrients can stimulate excess algae.</b><br>"
        f"Values &gt; {NO3_ELEVATED} ppm are considered elevated.</div>",
        f'<img class="map" src="{key}_map.jpg" style="{box(*layout.map)}">',
        f'<div class="title" style="{box(*layout.title)};font-size:{size:.2f}pt;padding-top:{(layout.title[3] - 3.66 * size) / 2 - .75:.2f}pt">'
        f"<u>ʻĀkoʻakoʻa Water Quality Diagnostics</u><br>{layout.name} Cumulative Results<br>{start} – {end}</div>",
    ]
    if layout.arrow:
        out.append(
            f'<svg style="{box(*layout.arrow)}" viewBox="0 0 22 52"><text x="11" y="10.5" font-family="Inter" '
            'font-size="11" font-weight="bold" text-anchor="middle">N</text><path d="M11 13 L18.5 22 H15 V50 H7 V22 H3.5 Z" '
            'fill="#e8e8e8" stroke="#000" stroke-width=".9"/></svg>'
        )
    for site, (x, y) in layout.markers.items():
        out.append(f'<div class="marker" style="{box(x - 7, y - 7, 14, 14)};line-height:11.6pt">{site}</div>')
    out += [site_table(layout, site) for site in sites]
    _, _, _, height = layout.legend
    top = height * .43
    legend_size = min(height / 8, layout.legend[2] / 24)
    out.append(
        f'<table style="{box(*layout.legend)};font-size:{legend_size:.2f}pt">'
        f'<tr style="height:{top - .75}pt"><td colspan="3"><b><i>Fecal indicator bacteria percentages indicate the '
        "proportion of samples measuring:</i></b></td></tr>"
        f'<tr style="height:{height - top - .75}pt"><td class="g">Below the detection limit</td><td class="o">Positive detections<br>0 – 35 MPN</td>'
        '<td class="r">Elevated<br>levels<br>&gt; 35 MPN</td></tr></table>'
    )
    out.append(f'<img src="asu_gdcs_logo.jpg" style="{box(205.6, 688.3, 219.2, 73.1)}">')
    return document(f"ʻĀkoʻakoʻa Water Quality Update: {first['location']}", MAP_STYLE, out)


def summary_report(key: str, sites: list[dict]) -> str:
    layout, first = LAYOUTS[key], sites[0]
    start, end = long_period(first["period"])
    title = f"Water Quality Update: {escape(first['location'])}"
    events = f"{first['location_events']} sampling event{'' if first['location_events'] == 1 else 's'}"
    rows = []
    for site in sites:
        cells = [f'<td class="{c}">{percent(site[f])}</td>' for c, f in zip("gor", FIB_FIELDS)]
        for field in NO3_FIELDS:
            high = site[field] is not None and site[field] > NO3_ELEVATED
            cells.append(f'<td{" class=high" if high else ""}>{number(site[field])}</td>')
        rows.append(f'<tr><th class="site">Site {site["site_number"]}</th>{"".join(cells)}</tr>')
    return document(f"ʻĀkoʻakoʻa {title}", SUMMARY_STYLE, [
        '<div class="brand">ʻĀKOʻAKOʻA</div>',
        f'<header><h1>{title}</h1><div class="sub">{layout.name} Cumulative Results • {start} – {end}</div>',
        f'<div class="facts"><b>Updated Report</b><br>Summarized over {events}<br>3RC Lab Analysis</div></header>',
        f"<p>ʻĀkoʻakoʻa conducts water quality sampling {layout.place} to test for indicators of wastewater "
        "contamination. Water samples are collected during early morning low tide from locations where fresh "
        "groundwater from land emerges onto the reef, and analyzed for fecal indicator bacteria (FIBs) and "
        "nitrate (NO<sub>3</sub>) levels at the 3RC lab.</p>",
        "<h2>Monitoring Parameters &amp; Analytical Methods</h2>",
        '<table class="methods"><tr><td><b class="head">Fecal Indicator Bacteria (FIBs)</b>Tested using IDEXX '
        "Enterolert Quanti-Tray method.<br>Positive values indicate wastewater contamination.<br>"
        "<b>Values &gt; 35 MPN</b> are considered elevated.</td>"
        '<td><b class="head">Nitrate Levels (NO<sub>3</sub>)</b>Tested using Hanna marine photometer.<br>'
        f"High nutrients can stimulate excess algae.<br><b>Values &gt; {NO3_ELEVATED} ppm</b> are considered "
        "elevated.</td></tr></table>",
        f"<h2>Cumulative Results by Site ({start} – {end})</h2>",
        '<table class="results"><colgroup><col style="width:18%"><col style="width:18.3%"><col style="width:19.2%">'
        '<col style="width:18.3%"><col><col><col></colgroup><thead><tr class="top">'
        '<th rowspan="2" style="text-align:left;padding-left:10pt">Monitoring<br>Site</th>'
        '<th colspan="3">Fecal Indicator Bacteria (MPN) — % of Samples</th><th colspan="3">Nitrate — NO<sub>3</sub> (ppm)</th></tr>'
        '<tr class="cols"><th>0</th><th>0–35</th><th>&gt; 35</th><th>Avg</th><th>Low</th><th>High</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table>',
    ])


def document(title: str, style: str, body: list[str]) -> str:
    return (
        f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{escape(title)}</title>'
        f"<style>{style}</style></head><body>{''.join(body)}</body></html>"
    )


def pages(layer: dict) -> dict[str, str]:
    """File name -> HTML for every report. layer: the subsites map data."""
    out = {}
    for name, report in LOCATIONS.values():
        sites = [f["properties"] for f in layer["features"] if f["properties"]["location"] == name]
        if not sites:
            continue
        sites.sort(key=lambda p: p["site_number"])
        key = Path(report).stem.removesuffix("_latest")
        if key not in LAYOUTS:
            raise DataError(f"{name} has no map layout; add {key!r} to LAYOUTS in make_reports.py")
        missing = [str(s["site_number"]) for s in sites if s["site_number"] not in LAYOUTS[key].tables]
        if missing:
            raise DataError(f"{name}: no place on the report map for site {', '.join(missing)}; "
                            f"add it to LAYOUTS in make_reports.py")
        out[f"{key}_latest.pdf"] = map_report(key, sites)
        out[f"{key}_summary_latest.pdf"] = summary_report(key, sites)
    return out


def stamp(layer: dict) -> str:
    """Changes when any report would: covers the numbers, wording, layout and images."""
    digest = hashlib.sha256()
    for name, html in sorted(pages(layer).items()):
        digest.update(f"{name}\0{html}\0".encode())
    for image in sorted(p for p in IMAGES.iterdir() if not p.name.startswith(".")):
        digest.update(image.name.encode() + b"\0" + image.read_bytes())
    return digest.hexdigest() + "\n"


def build(layer: dict, out_dir: Path) -> None:
    from weasyprint import HTML  # only needed here, so the other commands run without it

    out_dir.mkdir(parents=True, exist_ok=True)
    for name, html in pages(layer).items():
        result = HTML(string=html, base_url=f"{IMAGES}/").render()
        if len(result.pages) != 1:
            raise DataError(f"{name} came out as {len(result.pages)} pages instead of 1")
        result.write_pdf(out_dir / name)
        print(f"{out_dir / name}")
    (out_dir / STAMP).write_text(stamp(layer), "utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("build", "current"):
        command = commands.add_parser(name)
        command.add_argument("layers", type=Path)
        command.add_argument("reports", type=Path)
    args = parser.parse_args()
    layer = load(args.layers, SUBSITES)
    if not layer["features"]:
        raise DataError(f"No map data in {args.layers}")
    if args.command == "build":
        build(layer, args.reports)
        return 0
    made_from = args.reports / STAMP
    return 0 if made_from.exists() and made_from.read_text("utf-8") == stamp(layer) else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except DataError as err:
        sys.exit(f"ERROR: {err}")
