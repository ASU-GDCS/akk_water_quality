# ʻĀkoʻakoʻa water quality reports

Water quality reports and map data for West Hawaiʻi reef sites, from
[ʻĀkoʻakoʻa](https://akoakoa.org) and the
[ASU Center for Global Discovery and Conservation Science](https://gdcs.asu.edu).

**Read the reports: <https://asu-gdcs.github.io/akk_water_quality/>**

Everything is cumulative: each report and map point summarizes all sampling to date.

```
reports/<site>_latest.pdf      the current report for each site, overwritten at each update
data/akk_wq_summary_main.geojson      results per main site, for the web map  } written by
data/akk_wq_summary_subsites.geojson  results per subsite, for the web map    } CircleCI
data/akk_wq_sites.csv          sampling site coordinates (longitude, latitude)
docs/agol_popup.html           pop-up template for ArcGIS Online
scripts/wq_geojson.py          builds the GeoJSONs from the results spreadsheet
Rmd/                           notebook with the numbers for the PDF reports
```

## Updating a report

Save the new PDF over `reports/<site>_latest.pdf`, then commit and push to `main`. The link
stays the same. To find an earlier version, open the file on GitHub and click **History**.

## Updating the map data

CircleCI reads the results spreadsheet on a schedule. If the results haven't changed, the run
ends there. If they have:

1. Open the `prepare-update` job and read **Proposed changes** (also under **Artifacts**, as
   `review/changes.md`).
2. Check that the numbers match the PDF reports. The PDFs are not updated automatically.
3. Click **Approve** on `hold-for-review` to commit the new GeoJSONs to `main`, or **Cancel**
   the workflow to publish nothing.

An update nobody approves is proposed again at the next run. Approve only the newest one; older
ones refuse to publish once a newer one has been. To check right away, trigger a pipeline on
`main` with the parameter `run` = `update`.

### How the numbers are calculated

Main-site values pool every sample from all of its subsites; they are not averages of the
subsite numbers.

| Field | Meaning |
|---|---|
| `no3_avg`, `no3_low`, `no3_high` | Nitrate in ppm (`HR NO3_ppm`), one decimal |
| `fib_pct_nondetect` | % of bacteria samples below detection (`Final MPN` of `<10`, counted as 0) |
| `fib_pct_positive` | % above 0 and up to 35 MPN |
| `fib_pct_elevated` | % above 35 MPN |
| `no3_samples`, `fib_samples` | Samples behind those numbers at this point |
| `location_events`, `period` | Sampling dates and date range for the whole location |
| `report_url` | The PDF report for the location |

Blank cells mean "not tested" and are left out. Halves round up (12.5% becomes 13%), so the
three percentages can add up to 101.

A new sampling site needs a row in `data/akk_wq_sites.csv` with exactly the spreadsheet's
`Site Name`. A new location also needs an entry in `LOCATIONS` in `scripts/wq_geojson.py`.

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

```bash
export WQ_SHEET_URL='<Google Sheet link>'
python3 scripts/wq_geojson.py build build/layers
python3 scripts/wq_geojson.py compare data build/layers
python3 -m unittest discover -s tests
```
