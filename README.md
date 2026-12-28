# ʻĀkoʻakoʻa water quality reports

Monthly water quality reports for West Hawaiʻi reef sites, from
[ʻĀkoʻakoʻa](https://akoakoa.org) and the
[ASU Center for Global Discovery and Conservation Science](https://gdcs.asu.edu).

**Read the reports: <https://asu-gdcs.github.io/akk_water_quality/>**

Each report is cumulative: it summarizes all sampling at a site from the first event
through the month in its file name.

## Layout

```
index.html                     the web page that lists the reports
reports/<site>/<YYYY-MM>.pdf   one report per site per month
reports/<site>/latest.pdf      copy of the newest report, for links that should not change
```

## Adding a report

1. Save the PDF as `reports/<site>/<YYYY-MM>.pdf`. Site folders are lowercase ASCII
   with underscores.
2. Copy it over `reports/<site>/latest.pdf`.
3. Add a link to the new month at the top of that site's list in `index.html`.
4. Commit and push to `main`. The page updates within a few minutes.

Keep earlier months in place. If a published report needs a correction, add it as
`<YYYY-MM>_rev1.pdf`, update `latest.pdf`, and link the revision in `index.html`.
