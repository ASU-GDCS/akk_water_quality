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
| 2. Update the PDFs | Replace each changed `reports/<site>_latest.pdf` |
| 3. Update the map data | Review and approve the update in CircleCI |

The PDFs and the map data are updated separately, but step 3 compares them and stops if any
number differs. Finish step 2 first.

### 1. Add the results to the sheet

Add one row per sample. Keep the column names as they are, and use the exact `Site Name` and
`Location` spellings from earlier rows. Leave a cell blank if the test wasn't done, and enter
bacteria results below detection as `<10`.

### 2. Update the PDF reports

1. Get the new numbers from the notebook, `Rmd/update-data.Rmd`. It also saves the raw results
   as `data/akk_wq_results_*.csv`.
2. Update the numbers, the date range and the number of sampling events in each report, then
   export it as a PDF. Keep the text as text (not a picture) and the table layout as it is, since
   step 3 reads the numbers from the PDF.
3. Save it over the old file, using the same name: `reports/honaunau_latest.pdf`,
   `reports/papa_latest.pdf` or `reports/puako_latest.pdf`.
4. Commit and push to `main`. The new PDF is online within a few minutes. Its link stays the
   same, so `index.html` and the map need no changes.

### 3. Update the map data

1. **Start the check.** In CircleCI, open **akk_water_quality**, click **Trigger Pipeline**,
   pick branch `main` and add the parameter `run` = `update`. If a schedule is set up, this
   also happens on its own. It fails if any number differs from the PDFs. If the results haven't
   changed, there is nothing to approve and the run ends here.
2. **Review.** If they have changed and match the PDFs, the run waits at `hold-for-review`. Open
   the review page from the Slack alert, or from the `prepare-update` job under **Artifacts**, as
   `review/review.html`. It has a table for each report, with changes from the published map in
   yellow. Look into anything listed under **Also check**.
3. **Approve or cancel.** **Approve** on `hold-for-review` publishes the new map data. To
   publish nothing, **Cancel** the workflow, fix the sheet and start again.

The map shows the new numbers within about 15 minutes, with no changes in ArcGIS Online.

An update nobody approves is proposed again at the next run. Approve only the newest one; older
ones refuse to publish once a newer one has been.

### Undoing a mistake

- **PDF:** open the file on GitHub, click **History**, download the earlier version, and commit
  it over the current one.
- **Map data:** correct the sheet and run step 3 again. Don't edit the GeoJSONs by hand, since
  the next update would overwrite the edit.

### Adding a site

- **A sampling site at an existing location:** add a row to `data/akk_wq_sites.csv` with exactly
  the sheet's `Site Name`, plus its longitude and latitude in decimal degrees.
- **A new location:** also add its PDF to `reports/`, a section to `index.html`, and an entry to
  `LOCATIONS` in `scripts/wq_geojson.py`.

Push these changes before running step 3. Until then the update stops with an error naming the
unknown site.

### If an update fails

| Message | What to do |
|---|---|
| `Problems in the spreadsheet` | Fix the rows it lists. Row numbers match the sheet. |
| `No coordinates in akk_wq_sites.csv for` | Add the site (see above), or fix the spelling in the sheet. |
| `The spreadsheet has no column named` | Restore the column's original name. |
| `is the sheet still shared?` or `did not return a CSV` | Share the sheet with **Anyone with the link** as a viewer. |
| `The new numbers do not match the PDF reports` | Fix the PDF or the sheet for each number listed (red on the review page), then run step 3 again. |
| `could not be read` | The table layout in the PDF changed, or its text became a picture. Export it again in the usual layout. |
| `The published layers or PDF reports changed on main` | A newer update or PDF came in after the review. Run step 3 again. |
| `Expected exactly one additional SSH key` | Check the deploy key (see the setup section). |

## What's in this repository

```
reports/<site>_latest.pdf             the current report for each site
data/akk_wq_summary_main.geojson      map data per main site   } written by CircleCI,
data/akk_wq_summary_subsites.geojson  map data per subsite     } don't edit
data/akk_wq_sites.csv                 sampling site coordinates
docs/agol_popup.html                  pop-up template for ArcGIS Online
index.html                            the web page that lists the reports
Rmd/                                  notebook with the numbers for the PDF reports
data/akk_wq_results_*.csv             raw results saved by the notebook
scripts/wq_geojson.py                 builds the map data from the results sheet
scripts/review.py                     checks it against the PDFs and makes the review page
ci/, .circleci/, tests/               the CircleCI update and its tests
```

## How the numbers are calculated

Main-site values pool every sample from all of its subsites; they are not averages of the
subsite numbers.

| Field | Meaning |
|---|---|
| `no3_avg`, `no3_low`, `no3_high` | Nitrate in ppm (`HR NO3_ppm`), one decimal |
| `fib_pct_nondetect` | % of bacteria samples below detection (`Final MPN` of `<10`, counted as 0) |
| `fib_pct_positive` | % above 0 and up to 35 MPN |
| `fib_pct_elevated` | % above 35 MPN |
| `no3_samples`, `fib_samples` | Samples behind those numbers at this point |
| `location_events` | Sampling events for the whole location: the number of samples at its most-sampled site, as in the notebook. Repeat samples on one date each count. |
| `period` | Date range for the whole location |
| `report_url` | The PDF report for the location |

Blank cells mean "not tested" and are left out. Halves round up (12.5% becomes 13%), so the
three percentages can add up to 101. The notebook rounds halves differently (12.5% shows as
12%), so use the rounded-up value in the PDFs.

## The ArcGIS Online layers

Add both URLs to the web map as GeoJSON layers. The map reads them each time it loads.

    https://asu-gdcs.github.io/akk_water_quality/data/akk_wq_summary_main.geojson
    https://asu-gdcs.github.io/akk_water_quality/data/akk_wq_summary_subsites.geojson

- **Visible range:** show the main sites when zoomed out beyond about 1:18,000 and the subsites
  when zoomed in past it. Use the same scale for both so there is no gap.
- **Pop-ups:** add a **Text** element, switch it to source (HTML) view and paste
  `docs/agol_popup.html`. Fields in braces are filled in for each point. For the title, use
  `{location}` for main sites and `{location}, Site {site_number}` for subsites. Under the field
  settings, show nitrate with 1 decimal place.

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

The PDF check needs `pdftotext` (`brew install poppler`).

```bash
export WQ_SHEET_URL='<Google Sheet link>'
python3 scripts/wq_geojson.py build build/layers
python3 scripts/wq_geojson.py compare data build/layers
python3 scripts/review.py page data build/layers build/review.html
python3 scripts/review.py check build/layers
python3 -m unittest discover -s tests
```
