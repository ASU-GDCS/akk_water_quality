# ʻĀkoʻakoʻa water quality reports

Water quality reports and map data for West Hawaiʻi reef sites, from
[ʻĀkoʻakoʻa](https://akoakoa.org) and the
[ASU Center for Global Discovery and Conservation Science](https://gdcs.asu.edu).

**Read the reports: <https://asu-gdcs.github.io/akk_water_quality/>**

Everything is cumulative: each report and map point summarizes all sampling to date.

## Updating after new sampling

| Step | What to do |
|---|---|
| 1. Add the results | Add rows to the results Google Sheet |
| 2. Publish | Review and approve the update in CircleCI |

CircleCI makes the PDF reports and the map data from the sheet, so their numbers always agree.
Don't edit the PDFs by hand: the next update would overwrite them.

### 1. Add the results to the sheet

Add one row per sample. Keep the column names as they are, and use the exact `Site Name` and
`Location` spellings from earlier rows. Leave a cell blank if the test wasn't done, and enter
bacteria results below detection as `<10`.

### 2. Publish the update

1. **Start the check.** In CircleCI, open **akk_water_quality**, click **Trigger Pipeline**,
   pick branch `main` and add the parameter `run` = `update`. If a schedule is set up, this
   also happens on its own. If nothing has changed, there is nothing to approve and the run
   ends here.
2. **Review.** Otherwise the run waits at `hold-for-review`. Open the review page from the Slack
   alert, or from the `prepare-update` job under **Artifacts**, as `review/review.html`. It has a
   table for each location, with changes from the published map in yellow, and links to the new
   PDFs. Look into anything listed under **Also check**.
3. **Approve or cancel.** **Approve** on `hold-for-review` publishes the new PDFs and map data.
   To publish nothing, **Cancel** the workflow, fix the sheet and start again.

Each published update is tagged with the date of the last sample in the sheet, such as `20261221`.
If that date already has a tag, the new one ends in `-2`, `-3` and so on.

The map and the PDF links show the new numbers within about 15 minutes. The links stay the same,
so ArcGIS Online needs no changes.

An update nobody approves is proposed again at the next run. Approve only the newest one; older
ones refuse to publish once a newer one has been.

### Undoing a mistake

Correct the sheet and run step 2 again. Don't edit the PDFs or GeoJSON by hand, since the next
update would overwrite the edit.

### Changing the look or wording of the reports

Edit `scripts/make_reports.py`, or replace an image in `scripts/report_images/`, and push. The next
update makes all the PDFs again and asks for approval, even if the results haven't changed.

The script draws the title, legend, results tables and site markers on top of the map images, except
that Hōnaunau's markers are part of its image.
If you replace one with a different crop, also adjust that location's positions in `LAYOUTS`.

### Adding a site

- **A sampling site at an existing location:** add a row to `data/akk_wq_sites.csv` with exactly
  the sheet's `Site Name`, plus its longitude and latitude in decimal degrees. Give its table a
  place on the report map under `LAYOUTS` in `scripts/make_reports.py`.
- **A new location:** also add a section to `index.html`, an entry to `LOCATIONS` in
  `scripts/wq_geojson.py`, an entry to `LAYOUTS` in `scripts/make_reports.py`, and its map as
  `scripts/report_images/<site>_map.jpg`.

Push these changes before running step 2. Until then the update stops with an error naming the
unknown site.

### If an update fails

| Message | What to do |
|---|---|
| `Problems in the spreadsheet` | Fix the rows it lists. Row numbers match the sheet. |
| `No coordinates in akk_wq_sites.csv for` | Add the site (see above), or fix the spelling in the sheet. |
| `The spreadsheet has no column named` | Restore the column's original name. |
| `is the sheet still shared?` or `did not return a CSV` | Share the sheet with **Anyone with the link** as a viewer. |
| `no place on the report map for site` or `has no map layout` | Add it to `LAYOUTS` (see above). |
| `The published layer or PDF reports changed on main` | A newer update came in after the review. Run step 2 again. |
| `Slack alert failed` | Only the alert is affected. Check `SLACK_WEBHOOK_URL` (see the setup section). |
| `Expected exactly one additional SSH key` | Check the deploy key (see the setup section). |

## What's in this repository

```
reports/<site>_latest.pdf             PDF report                 }
reports/source.sha256                 shows when to remake PDFs  } written by CircleCI,
data/akk_wq_summary.geojson           map data                   } don't edit
data/akk_wq_sites.csv                 sampling site coordinates
docs/agol_popup.html                  pop-up template for ArcGIS Online
docs/agol_style.txt                   style expression for ArcGIS Online
index.html                            the web page that lists the reports
Rmd/                                  notebook for exploring the results
data/akk_wq_results_*.csv             raw results saved by the notebook
scripts/wq_geojson.py                 builds the map data from the results sheet
scripts/make_reports.py               makes the PDF reports from the map data
scripts/report_images/                maps and logos for the reports
scripts/review.py                     makes the review page
ci/, .circleci/, tests/               the CircleCI update and its tests
```

## How the numbers are calculated

Main-site values pool every sample from all of its subsites; they are not averages of the
subsite numbers.

| Field | Meaning |
|---|---|
| `level` | `main` for a main site, `site` for a subsite |
| `title` | Heading for the pop-up |
| `no3_avg`, `no3_low`, `no3_high` | Nitrate in ppm (`HR NO3_ppm`), one decimal |
| `fib_pct_nondetect` | % of bacteria samples below detection (`Final MPN` of `<10`, counted as 0) |
| `fib_pct_positive` | % above 0 and up to 35 MPN |
| `fib_pct_elevated` | % above 35 MPN |
| `no3_samples`, `fib_samples` | Samples behind those numbers at this point |
| `location_events` | Sampling events for the whole location: the number of samples at its most-sampled site, as in the notebook. Repeat samples on one date each count. |
| `period` | Date range for the whole location |
| `report_url` | The PDF report for the location |

Blank cells mean "not tested" and are left out. Halves round up (12.5% becomes 13%), so the
three percentages can add up to 99 or 101. The notebook rounds halves differently (12.5% shows as 12%).

## The ArcGIS Online layer

Add this URL to the web map as a GeoJSON layer. The map reads it each time it loads.

    https://asu-gdcs.github.io/akk_water_quality/data/akk_wq_summary.geojson

- **Style:** the file has both main sites and subsites. `docs/agol_style.txt` is an Arcade
  expression that shows main sites when zoomed out past 1:18,000 and subsites when closer. Use it
  for a unique value style with symbols for `none`, `some`, `high` and `untested`, but not for
  `hidden` or other values.
- **Pop-ups:** add a **Text** element, switch it to source (HTML) view and paste
  `docs/agol_popup.html`. Fields in braces are filled in for each point. For the title, use
  `{title}`. Under the field settings, show nitrate with 1 decimal place.

## One-time CircleCI setup

You need admin rights on this repository and in the CircleCI organization.

1. **Add the project** in CircleCI, using the existing `.circleci/config.yml` on `main`.
2. **Spreadsheet link:** under **Project Settings → Environment Variables**, add
   `WQ_SHEET_URL` with the Google Sheet link, including its `gid`. The sheet must be viewable by
   anyone with the link. Keep the link out of this public repository.
3. **Deploy key:** create one, add the `.pub` file in GitHub under **Settings → Deploy keys**
   with **Allow write access**, and add the private file in CircleCI under **Project Settings →
   SSH Keys → Additional SSH Keys** with hostname `github.com`. Then delete both local files.
   ```bash
   ssh-keygen -t ed25519 -N "" -C "circleci akk_water_quality" -f ./akk_wq_deploy_key
   ```
4. **Schedule:** under **Project Settings → Triggers**, add a schedule on branch `main` with the
   parameter `run` = `update`. Times are in UTC.
5. **Forked PRs:** under **Project Settings → Advanced**, turn off passing secrets to builds
   from forked pull requests. Check that **dynamic config using setup workflows** is on.
6. **Slack alerts** (optional): add `SLACK_WEBHOOK_URL` under **Environment Variables** with a
   Slack incoming webhook URL. It gets a message when an update is waiting for approval, or when
   an update run fails. Keep the URL out of this public repository.

## Running it locally

Build the map data and run the tests. This needs only Python 3:

```bash
export WQ_SHEET_URL='<Google Sheet link>'
python3 scripts/wq_geojson.py build build/layers
python3 scripts/wq_geojson.py compare data build/layers
python3 -m unittest discover -s tests
```

Make the PDFs from that map data. With Docker running, this uses the same image, fonts and
WeasyPrint version as CircleCI:

```bash
docker run --rm -v "$PWD":/repo -w /repo cimg/python:3.12 bash -c '
  sudo apt-get update -qq &&
  sudo apt-get install -y -qq libpango-1.0-0 libpangoft2-1.0-0 fonts-crosextra-carlito fonts-inter &&
  pip install -q weasyprint==70.0 &&
  python scripts/make_reports.py build build/layers build/reports'
```

Then make the review page, which links to those PDFs:

```bash
python3 scripts/review.py data build/layers build/review.html
```

Everything goes into `build/`, which git ignores. Nothing is published.
