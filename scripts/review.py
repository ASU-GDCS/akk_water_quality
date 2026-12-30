#!/usr/bin/env python3
"""Make a page (HTML) for reviewing new map data and reports before they are published.

  review.py PUBLISHED_DIR NEW_DIR FILE

The page links to the new PDFs, expected in a "reports" folder next to FILE.
"""

import argparse
import sys
from html import escape
from pathlib import Path

from make_reports import FIB_FIELDS, NO3_FIELDS
from wq_geojson import LOCATIONS, DataError, load, sample_warnings


def show(value: object) -> str:
    return "not tested" if value is None else str(value)


STYLE = """
body { font: 16px/1.5 system-ui, sans-serif; color: #1d2733; max-width: 60rem; margin: 2rem auto; padding: 0 1rem }
h1 { font-size: 1.5rem } h2 { font-size: 1.2rem; margin: 2.5rem 0 .25rem }
.scroll { overflow-x: auto } table { border-collapse: collapse; width: 100%; margin-top: .75rem }
th, td { border: 1px solid #ccd4dd; padding: .4rem .6rem; text-align: right; vertical-align: top }
th { background: #f1f4f7; font-weight: 600 } tbody th { text-align: left }
thead th { text-align: center } tr.whole > * { border-bottom: 2px solid #7b8794 }
td { font-variant-numeric: tabular-nums } td.changed { background: #fff6d6 }
small { display: block; white-space: nowrap; font-weight: 400; color: #4a5663 }
"""


def page(old: dict, new: dict) -> str:
    """One table per location. Shows the new value, and the published one if it changed."""
    before = {f["properties"]["site_name"]: f for f in old["features"]}
    after = {f["properties"]["site_name"]: f for f in new["features"]}

    def value(props, field):
        """(css class, html) for one number"""
        previous = before.get(props["site_name"])
        css, notes = "", ""
        if previous and previous["properties"].get(field) != props[field]:
            css = "changed"
            notes += f"<small>was {escape(show(previous['properties'].get(field)))}</small>"
        return css, escape(show(props[field])) + notes

    out = [
        '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>Water quality update review</title><style>{STYLE}</style></head><body>",
        "<h1>Water quality update review</h1>",
    ]
    out.append("<p>Yellow: different from the published map. The PDF reports are made from these same numbers.</p>")

    notes = sample_warnings(old, new)
    notes += [f"{name} is new." for name in after if name not in before]
    for name in after.keys() & before.keys():
        a, b = before[name], after[name]
        if a["geometry"] != b["geometry"]:
            notes.append(f"{name} moved from {a['geometry']['coordinates']} to {b['geometry']['coordinates']}.")
        for key in ("location", "site_number", "subsites", "report_url"):
            if a["properties"].get(key) != b["properties"].get(key):
                notes.append(f"{name}: {key} changed from {a['properties'].get(key)} to {b['properties'].get(key)}.")
    if notes:
        out.append("<h2>Also check</h2><ul>" + "".join(f"<li>{escape(n)}</li>" for n in sorted(notes)) + "</ul>")

    pdfs = dict(LOCATIONS.values())
    for name, feature in after.items():
        whole = feature["properties"]
        if "subsites" not in whole:
            continue
        sites = [f["properties"] for f in after.values()
                 if f["properties"]["location"] == name and "site_number" in f["properties"]]
        report = pdfs[name]
        summary = report.replace("_latest", "_summary_latest")
        out.append(f'<h2>{escape(name)}</h2>New PDFs: <a href="{report}">report</a> · <a href="{summary}">summary table</a>')
        out.append('<div class="scroll"><table><thead><tr><th>Date range</th><th>Sampling events</th></tr></thead><tbody><tr>')
        for field in ("period", "location_events"):
            css, html = value(whole, field)
            out.append(f'<td class="{css}">{html}</td>')
        out.append(
            "</tr></tbody></table></div>"
            '<div class="scroll"><table><thead><tr><th rowspan="2">Site</th><th colspan="4">Bacteria, % of samples (MPN)</th>'
            '<th colspan="4">Nitrate (ppm)</th></tr><tr><th>0</th><th>0–35</th><th>&gt; 35</th><th>Samples</th>'
            "<th>Avg</th><th>Low</th><th>High</th><th>Samples</th></tr></thead><tbody>"
        )
        for props in (whole, *sorted(sites, key=lambda p: p["site_number"])):
            is_whole = props is whole
            title = "All sites<small>map only, not in PDFs</small>" if is_whole else f"Site {props['site_number']}"
            out.append(f'<tr{" class=whole" if is_whole else ""}><th>{title}</th>')
            for field in (*FIB_FIELDS, "fib_samples", *NO3_FIELDS, "no3_samples"):
                css, html = value(props, field)
                out.append(f'<td class="{css}">{html}</td>')
            out.append("</tr>")
        out.append("</tbody></table></div>")
    out.append("</body></html>\n")
    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("published", type=Path)
    parser.add_argument("new", type=Path)
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    args.file.write_text(page(load(args.published), load(args.new)), "utf-8")
    print(f"Wrote {args.file}")


if __name__ == "__main__":
    try:
        main()
    except DataError as err:
        sys.exit(f"ERROR: {err}")
