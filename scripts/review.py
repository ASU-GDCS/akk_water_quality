#!/usr/bin/env python3
"""Check new map data against the PDF reports, and make a page for reviewing it.

  review.py check NEW_DIR                      list numbers that differ from the PDFs; exit 1 if any
  review.py page PUBLISHED_DIR NEW_DIR FILE    write the review page (HTML)

Needs the pdftotext command (poppler). The numbers are found by position: each value sits
under its column heading (0, 0-35, > 35 and Avg, Low, High) in the table titled "Site N".
Anything that cannot be found counts as a difference, so a changed layout is never skipped.
"""

import argparse
import re
import subprocess
import sys
from decimal import Decimal
from html import escape, unescape
from pathlib import Path
from typing import NamedTuple

from wq_geojson import LOCATIONS, MAIN, PAGES_URL, REPO, SUBSITES, DataError, load, sample_warnings

FIB_FIELDS = ("fib_pct_nondetect", "fib_pct_positive", "fib_pct_elevated")
NO3_FIELDS = ("no3_avg", "no3_low", "no3_high")
VALUE_FIELDS = FIB_FIELDS + NO3_FIELDS
PDF_ONLY = "pdf_only"  # a site the sheet does not have
LABELS = {
    "fib_pct_nondetect": "bacteria % at 0",
    "fib_pct_positive": "bacteria % 0-35",
    "fib_pct_elevated": "bacteria % > 35",
    "no3_avg": "nitrate avg",
    "no3_low": "nitrate low",
    "no3_high": "nitrate high",
    "location_events": "sampling events",
    "period": "date range",
}


class Word(NamedTuple):
    x: float  # center
    y: float  # center, increasing down the page
    text: str


class Mismatch(NamedTuple):
    location: str
    site: str  # site name, or "" for the whole report
    field: str
    pdf: str | None  # None when it could not be read
    new: object

    def __str__(self) -> str:
        where = f"{self.location}, {self.site}" if self.site else self.location
        if self.field == PDF_ONLY:
            return f"{where} is in the PDF but not in the sheet"
        pdf = "could not be read" if self.pdf is None else f"says {self.pdf}"
        return f"{where}: {LABELS[self.field]} is {show(self.new)}, but the PDF {pdf}"


def show(value: object) -> str:
    return "not tested" if value is None else str(value)


def pdf_words(path: Path) -> list[Word]:
    try:
        run = subprocess.run(["pdftotext", "-bbox", str(path), "-"], capture_output=True, check=True)
    except FileNotFoundError:
        raise DataError("pdftotext is not installed (it is part of poppler)") from None
    except subprocess.CalledProcessError:
        raise DataError(f"Could not read {path.name} as a PDF") from None
    words, page = [], 0
    pattern = r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>'
    for line in run.stdout.decode("utf-8").splitlines():
        if "<page " in line:
            page += 1
        elif found := re.search(pattern, line):
            x0, y0, x1, y1 = map(float, found.groups()[:4])
            text = re.sub("[–—−]", "-", unescape(found[5]))
            words.append(Word((x0 + x1) / 2, page * 10000 + (y0 + y1) / 2, text))
    return words


def read_report(words: list[Word]) -> dict:
    """{"location_events": ..., "period": ..., "sites": {number: {field: text or None}}}"""
    text = " ".join(w.text for w in words)
    events = re.search(r"\bover (\d+) sampling events?", text)
    dates = re.search(r"\bfrom ([A-Z][a-z]{2})[a-z]* (\d{4}) through ([A-Z][a-z]{2})[a-z]* (\d{4})", text)

    def near(x, y, dx, dy, pattern):
        """The closest matching word with |x| offset <= dx and y offset (downward) within dy."""
        hits = [
            w for w in words
            if abs(w.x - x) <= dx and dy[0] <= w.y - y <= dy[1] and re.fullmatch(pattern, w.text)
        ]
        return min(hits, key=lambda w: (w.x - x) ** 2 + (w.y - y) ** 2, default=None)

    def under(heading):
        """The text just below a column heading."""
        if heading is None:
            return None
        cell = [w for w in words if abs(w.x - heading.x) <= 9 and 5 <= w.y - heading.y <= 18]
        return "".join(w.text for w in sorted(cell)) or None

    sites = {}
    for middle in (w for w in words if w.text == "0-35"):
        # The site title is just above the table, with its number right after "Site"
        title = near(middle.x - 20, middle.y, 25, (-25, -6), "Site")
        number = title and near(title.x + 11, title.y, 8, (-2, 2), r"\d+")
        if not number:
            continue
        low = near(middle.x, middle.y, 8, (15, 35), "Low")
        row = (-3, 3)
        headings = {
            "fib_pct_nondetect": near(middle.x - 26, middle.y, 10, row, "0"),
            "fib_pct_positive": middle,
            "fib_pct_elevated": near(middle.x + 26, middle.y, 12, row, "35"),
            "no3_avg": low and near(low.x - 26, low.y, 10, row, "Avg"),
            "no3_low": low,
            "no3_high": low and near(low.x + 26, low.y, 10, row, "High"),
        }
        # "> 35" is two words; its value is centered under both
        if over := headings["fib_pct_elevated"]:
            headings["fib_pct_elevated"] = over._replace(x=over.x - 4)
        site = int(number.text)
        cells = {field: under(heading) for field, heading in headings.items()}
        # Two tables with one title: trust neither
        sites[site] = dict.fromkeys(VALUE_FIELDS) if site in sites else cells
    return {
        "location_events": events and events[1],
        "period": dates and f"{dates[1]} {dates[2]} – {dates[3]} {dates[4]}",
        "sites": sites,
    }


def same(field: str, pdf: str | None, new: object) -> bool:
    if pdf is None:
        return False
    if new is None:
        return pdf.upper() in {"-", "NA", "N/A"}
    if field == "period":
        return pdf == new
    number = re.fullmatch(r"(\d+(?:\.\d+)?)%?", pdf)
    return bool(number) and Decimal(number[1]) == Decimal(str(new))


def find_mismatches(new: dict, reports: dict[str, dict]) -> list[Mismatch]:
    """new: the subsites layer. reports: read_report() results by displayed location name."""
    out = []
    for location, report in reports.items():
        sites = [f["properties"] for f in new["features"] if f["properties"]["location"] == location]
        if not sites:
            continue
        for field in ("location_events", "period"):
            if not same(field, report[field], sites[0][field]):
                out.append(Mismatch(location, "", field, report[field], sites[0][field]))
        for site in sites:
            cells = report["sites"].get(site["site_number"], {})
            for field in VALUE_FIELDS:
                if not same(field, cells.get(field), site[field]):
                    out.append(Mismatch(location, site["site_name"], field, cells.get(field), site[field]))
        for extra in sorted(set(report["sites"]) - {s["site_number"] for s in sites}):
            out.append(Mismatch(location, f"Site {extra}", PDF_ONLY, None, None))
    return out


def mismatches_with_pdfs(new_dir: Path) -> list[Mismatch]:
    reports = {name: read_report(pdf_words(REPO / pdf)) for name, pdf in LOCATIONS.values()}
    return find_mismatches(load(new_dir, SUBSITES), reports)


STYLE = """
body { font: 16px/1.5 system-ui, sans-serif; color: #1d2733; max-width: 60rem; margin: 2rem auto; padding: 0 1rem }
h1 { font-size: 1.5rem } h2 { font-size: 1.2rem; margin: 2.5rem 0 .25rem }
.status { padding: .75rem 1rem; border-left: 5px solid } .status p { margin: 0 }
.ok { background: #e8f5ec; border-color: #2c7a4b } .bad { background: #fdebea; border-color: #b3261e }
.scroll { overflow-x: auto } table { border-collapse: collapse; width: 100%; margin-top: .75rem }
th, td { border: 1px solid #ccd4dd; padding: .4rem .6rem; text-align: right; vertical-align: top }
th { background: #f1f4f7; font-weight: 600 } tbody th { text-align: left }
thead th { text-align: center } tr.whole > * { border-bottom: 2px solid #7b8794 }
td { font-variant-numeric: tabular-nums } td.changed { background: #fff6d6 } td.wrong { background: #fbd5d2 }
small { display: block; white-space: nowrap; font-weight: 400; color: #4a5663 } td.wrong small.pdf { color: #8c1d18; font-weight: 600 }
"""


def page(old: dict, new: dict, wrong: list[Mismatch]) -> str:
    """One table per location. Shows the new value, the published one if it changed, and the
    PDF's if it differs."""
    before = {f["properties"]["site_name"]: f for f in old["features"]}
    after = {f["properties"]["site_name"]: f for f in new["features"]}
    bad = {(m.location, m.site, m.field): m for m in wrong}

    def value(props, field, site):
        """(css class, html) for one number"""
        previous = before.get(props["site_name"])
        css, notes = "", ""
        if previous and previous["properties"].get(field) != props[field]:
            css = "changed"
            notes += f"<small>was {escape(show(previous['properties'].get(field)))}</small>"
        if m := bad.get((props["location"], site, field)):
            css = "wrong"
            notes += f'<small class="pdf">PDF: {escape(m.pdf or "not found")}</small>'
        return css, escape(show(props[field])) + notes

    out = [
        '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>Water quality update review</title><style>{STYLE}</style></head><body>",
        "<h1>Water quality update review</h1>",
    ]
    if wrong:
        count = "1 item doesn’t" if len(wrong) == 1 else f"{len(wrong)} items don’t"
        out.append(
            f'<div class="status bad"><p><strong>{count} match the PDF reports.</strong> '
            "See the red cells below. Fix the PDF or the sheet, then run the update again.</p></div>"
        )
    else:
        out.append('<div class="status ok"><p><strong>Every number matches the PDF reports.</strong></p></div>')

    out.append("<p>Yellow: different from the published map. Red: different from the PDF report.</p>")

    notes = sample_warnings(old, new) + [f"{m}." for m in wrong if m.field == PDF_ONLY]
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
        out.append(f'<h2>{escape(name)}</h2><a href="{PAGES_URL}/{pdfs[name]}">Open the PDF report</a>')
        out.append('<div class="scroll"><table><thead><tr><th>Date range</th><th>Sampling events</th></tr></thead><tbody><tr>')
        for field in ("period", "location_events"):
            css, html = value(whole, field, "")
            out.append(f'<td class="{css}">{html}</td>')
        out.append(
            "</tr></tbody></table></div>"
            '<div class="scroll"><table><thead><tr><th rowspan="2">Site</th><th colspan="4">Bacteria, % of samples (MPN)</th>'
            '<th colspan="4">Nitrate (ppm)</th></tr><tr><th>0</th><th>0–35</th><th>&gt; 35</th><th>Samples</th>'
            "<th>Avg</th><th>Low</th><th>High</th><th>Samples</th></tr></thead><tbody>"
        )
        for props in (whole, *sorted(sites, key=lambda p: p["site_number"])):
            is_whole = props is whole
            title = "All sites<small>map only, not in PDF</small>" if is_whole else f"Site {props['site_number']}"
            out.append(f'<tr{" class=whole" if is_whole else ""}><th>{title}</th>')
            for field in (*FIB_FIELDS, "fib_samples", *NO3_FIELDS, "no3_samples"):
                css, html = value(props, field, props["site_name"])
                out.append(f'<td class="{css}">{html}</td>')
            out.append("</tr>")
        out.append("</tbody></table></div>")
    out.append("</body></html>\n")
    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check")
    check.add_argument("new", type=Path)
    make = commands.add_parser("page")
    make.add_argument("published", type=Path)
    make.add_argument("new", type=Path)
    make.add_argument("file", type=Path)
    args = parser.parse_args()

    wrong = mismatches_with_pdfs(args.new)
    if args.command == "page":
        args.file.write_text(page(load(args.published), load(args.new), wrong), "utf-8")
        print(f"Wrote {args.file}")
    elif wrong:
        raise DataError("The new numbers do not match the PDF reports:\n  " + "\n  ".join(map(str, wrong)))
    else:
        print("Every number matches the PDF reports.")


if __name__ == "__main__":
    try:
        main()
    except DataError as err:
        sys.exit(f"ERROR: {err}")
