#!/usr/bin/env python3
"""Build the water quality GeoJSON from the results spreadsheet, and preview changes.

  wq_geojson.py build OUT_DIR [--csv FILE]
      Read the Google Sheet named by the WQ_SHEET_URL environment variable (or a local
      CSV export of it) and write, summarized over all dates:
        akk_wq_summary.geojson  one point per subsite ("level": "site"), and one per main
                                site with all its samples pooled ("level": "main")
        last_sample_date.txt    such as 20261221; the published commit's tag
  wq_geojson.py compare PUBLISHED_DIR NEW_DIR
      Print what would change, as Markdown.

Standard library only. The output has no run date and a fixed order, so it differs from
the published files only when the results do.
"""

import argparse
import collections
import csv
import datetime as dt
import io
import json
import os
import re
import sys
import urllib.error
import urllib.request
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SITES_CSV = REPO / "data" / "akk_wq_sites.csv"
PAGES_URL = "https://asu-gdcs.github.io/akk_water_quality"

# "Location" in the spreadsheet -> (name to display, report file). Add new locations here
# and to LAYOUTS in make_reports.py.
LOCATIONS = {
    "Honaunau": ("Hōnaunau Bay", "reports/honaunau_latest.pdf"),
    "Papa": ("Pāpā Bay", "reports/papa_latest.pdf"),
    "Puako": ("Puakō Shoreline", "reports/puako_latest.pdf"),
}
COLUMNS = ("Site Name", "Location", "Site Number", "Year", "Month", "Day", "HR NO3_ppm", "Final MPN")
SUMMARY = "akk_wq_summary"
MAIN, SITE = "main", "site"  # the "level" of a point; the map shows one level at a time
LAST_SAMPLE = "last_sample_date.txt"
FIB_ELEVATED = 35  # MPN; above this is "elevated"


class DataError(Exception):
    """A problem in the inputs that a person needs to fix."""


def round_half_up(value: Decimal, places: str) -> Decimal:
    """Round halves up (12.5 -> 13; Python and R would give 12)."""
    return value.quantize(Decimal(places), rounding=ROUND_HALF_UP)


def parse_nitrate(text: str) -> Decimal | None:
    text = text.strip()
    if not text:
        return None
    value = Decimal(text)
    if not value.is_finite() or value < 0:
        raise InvalidOperation
    return value


def parse_mpn(text: str) -> Decimal | None:
    """Bacteria count. "<10" is below detection, counted as 0; ">24196" counts as 24196."""
    text = text.strip()
    if not text:
        return None
    value = Decimal(text.lstrip("<>").replace(",", ""))
    if not value.is_finite() or value < 0:
        raise InvalidOperation
    return Decimal(0) if text.startswith("<") else value


def fetch_sheet(url: str) -> str:
    """Download one tab as CSV. Errors never include the link, since CI logs are public."""
    sheet = re.search(r"/spreadsheets/d/([\w-]+)", url)
    if not sheet:
        raise DataError("WQ_SHEET_URL is not a Google Sheets link")
    gid = re.search(r"[?#&]gid=(\d+)", url)
    export = (
        f"https://docs.google.com/spreadsheets/d/{sheet[1]}/export"
        f"?format=csv&gid={gid[1] if gid else 0}"
    )
    try:
        with urllib.request.urlopen(export, timeout=60) as response:
            kind, body = response.headers.get_content_type(), response.read()
    except urllib.error.HTTPError as err:
        raise DataError(f"Google Sheets answered HTTP {err.code}; is the sheet still shared?") from None
    except OSError:
        raise DataError("Could not reach Google Sheets") from None
    if kind != "text/csv":
        raise DataError("Google did not return a CSV; set the sheet to 'Anyone with the link can view'")
    return body.decode("utf-8-sig")


def read_results(text: str) -> list[dict]:
    reader = csv.DictReader(io.StringIO(text))
    missing = [c for c in COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        raise DataError(f"The spreadsheet has no column named: {', '.join(missing)}")
    rows, problems = [], []
    for number, raw in enumerate(reader, start=2):
        if not any((raw[c] or "").strip() for c in COLUMNS):
            continue
        row = {c: (raw[c] or "").strip() for c in COLUMNS}
        try:
            row["date"] = dt.date(int(row["Year"]), int(row["Month"]), int(row["Day"]))
        except ValueError:
            problems.append(f"row {number}: bad date {row['Year']}-{row['Month']}-{row['Day']}")
        for column, key, parse in (
            ("HR NO3_ppm", "no3", parse_nitrate),
            ("Final MPN", "mpn", parse_mpn),
        ):
            try:
                row[key] = parse(row[column])
            except InvalidOperation:
                problems.append(f"row {number}: cannot read {column} value {row[column]!r}")
        if row["Location"] not in LOCATIONS:
            problems.append(f"row {number}: unknown Location {row['Location']!r}")
        rows.append(row)
    if problems:
        raise DataError("Problems in the spreadsheet:\n  " + "\n  ".join(problems))
    if not rows:
        raise DataError("The spreadsheet has no results")
    return rows


def read_sites(path: Path = SITES_CSV) -> dict[str, list[float]]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return {r["Name"].strip(): [float(r["lon"]), float(r["lat"])] for r in csv.DictReader(f)}


def statistics(rows: list[dict]) -> dict:
    """The report numbers for a group of samples. Untested is null, not zero."""
    no3 = [r["no3"] for r in rows if r["no3"] is not None]
    mpn = [r["mpn"] for r in rows if r["mpn"] is not None]
    levels = (
        sum(v == 0 for v in mpn),
        sum(0 < v <= FIB_ELEVATED for v in mpn),
        sum(v > FIB_ELEVATED for v in mpn),
    )
    ppm = [sum(no3) / len(no3), min(no3), max(no3)] if no3 else [None] * 3
    ppm = [None if v is None else float(round_half_up(v, "0.1")) for v in ppm]
    pct = [int(round_half_up(Decimal(100 * n) / len(mpn), "1")) if mpn else None for n in levels]
    return {
        "no3_avg": ppm[0],
        "no3_low": ppm[1],
        "no3_high": ppm[2],
        "no3_samples": len(no3),
        "fib_pct_nondetect": pct[0],
        "fib_pct_positive": pct[1],
        "fib_pct_elevated": pct[2],
        "fib_samples": len(mpn),
    }


def point(names: dict, group: list[dict], location_rows: list[dict], lonlat: list[float]) -> dict:
    dates = [r["date"] for r in location_rows]
    # As in the reports and Rmd/update-data.Rmd: samples at the location's most-sampled site, so
    # repeat samples on one date each count as an event
    events = max(collections.Counter(r["Site Name"] for r in location_rows).values())
    report = LOCATIONS[group[0]["Location"]][1]
    return {
        "type": "Feature",
        "properties": {
            **names,
            **statistics(group),
            "location_events": events,
            "period": f"{min(dates):%b %Y} – {max(dates):%b %Y}",
            "report_url": f"{PAGES_URL}/{report}",
        },
        "geometry": {"type": "Point", "coordinates": lonlat},
    }


def summarize(rows: list[dict], sites: dict[str, list[float]]) -> dict:
    """The map data: main sites, then subsites. Every point has the same fields."""
    unknown = sorted({r["Site Name"] for r in rows} - set(sites))
    if unknown:
        raise DataError(f"No coordinates in {SITES_CSV.name} for: {', '.join(unknown)}")

    main, subsites = [], []
    for location in sorted({r["Location"] for r in rows}):
        everything = [r for r in rows if r["Location"] == location]
        display = LOCATIONS[location][0]
        names = sorted({r["Site Name"] for r in everything})
        for name in names:
            here = [r for r in rows if r["Site Name"] == name]
            if len({(r["Location"], r["Site Number"]) for r in here}) != 1:
                raise DataError(f"{name} has more than one Location or Site Number")
            number = int(here[0]["Site Number"])
            labels = {"level": SITE, "title": f"{display}, Site {number}", "site_name": name,
                      "location": display, "site_number": number}
            subsites.append(point(labels, here, everything, sites[name]))
        # The main point sits at the middle of its subsites
        center = [round(sum(sites[n][i] for n in names) / len(names), 6) for i in (0, 1)]
        labels = {"level": MAIN, "title": f"{display} (all sites)", "site_name": display,
                  "location": display, "site_number": None}
        main.append(point(labels, everything, everything, center))
    return {"type": "FeatureCollection", "name": SUMMARY, "features": main + subsites}


def last_sample(rows: list[dict]) -> str:
    return f"{max(r['date'] for r in rows):%Y%m%d}"


def dump(layer: dict) -> str:
    """One feature per line, so git diffs show which sites changed."""
    lines = ",\n".join(json.dumps(f, ensure_ascii=False) for f in layer["features"])
    return (
        f'{{\n"type": "FeatureCollection",\n"name": {json.dumps(layer["name"])},\n'
        f'"features": [\n{lines}\n]\n}}\n'
    )


def load(folder: Path) -> dict:
    """The map data in a folder; a file that does not exist yet counts as empty."""
    path = folder / f"{SUMMARY}.geojson"
    return json.loads(path.read_text("utf-8")) if path.exists() else {"features": []}


def sample_warnings(old: dict, new: dict) -> list[str]:
    """Results are cumulative, so sites and samples should never disappear."""
    before, after = ({f["properties"]["site_name"]: f["properties"] for f in x["features"]} for x in (old, new))
    warnings = []
    for name, a in sorted(before.items()):
        if name not in after:
            warnings.append(f"{name} would disappear from the map.")
            continue
        for key in ("no3_samples", "fib_samples"):
            if after[name][key] < a.get(key, 0):
                warnings.append(
                    f"{name}: {key} fell from {a[key]} to {after[name][key]}, but results are cumulative."
                )
    return warnings


def compare(old: dict, new: dict) -> str:
    flat = lambda layer: {
        f["properties"]["site_name"]: {**f["properties"], "coordinates": f["geometry"]["coordinates"]}
        for f in layer["features"]
    }
    before, after = flat(old), flat(new)
    out = []
    for name in sorted(before.keys() | after.keys()):
        a, b = before.get(name), after.get(name)
        if a == b:
            continue
        if b is None:
            out.append(f"\n**{name}: REMOVED**")
            continue
        out.append(f"\n**{name}**{' (new)' if a is None else ''}\n\n| Field | Published | New |\n|---|---|---|")
        for key in b:
            old_value = (a or {}).get(key)
            if a is None or old_value != b[key]:
                out.append(f"| {key} | {'' if a is None else old_value} | {b[key]} |")
    if not out:
        return "No changes."
    head = ["# Proposed water quality update"]
    if warnings := sample_warnings(old, new):
        head += ["\n## Check before approving", *(f"- {w}" for w in warnings)]
    return "\n".join(head + out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build")
    build.add_argument("out_dir", type=Path)
    build.add_argument("--csv", type=Path, help="local CSV export to use instead of WQ_SHEET_URL")
    diff = commands.add_parser("compare")
    diff.add_argument("published", type=Path)
    diff.add_argument("new", type=Path)
    args = parser.parse_args()

    if args.command == "compare":
        print(compare(load(args.published), load(args.new)))
        return

    if args.csv:
        text = args.csv.read_text("utf-8-sig")
    elif os.environ.get("WQ_SHEET_URL"):
        text = fetch_sheet(os.environ["WQ_SHEET_URL"])
    else:
        raise DataError("Set WQ_SHEET_URL to the Google Sheet link, or pass --csv")
    rows = read_results(text)
    layer = summarize(rows, read_sites())
    args.out_dir.mkdir(parents=True, exist_ok=True)
    path = args.out_dir / f"{SUMMARY}.geojson"
    path.write_text(dump(layer), "utf-8")
    print(f"{path}: {len(layer['features'])} points from {len(rows)} results")
    (args.out_dir / LAST_SAMPLE).write_text(last_sample(rows) + "\n", "utf-8")
    print(f"Last sample: {last_sample(rows)}")


if __name__ == "__main__":
    try:
        main()
    except DataError as err:
        sys.exit(f"ERROR: {err}")
