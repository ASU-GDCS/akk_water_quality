import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import make_reports  # noqa: E402
from wq_geojson import LOCATIONS, DataError  # noqa: E402


def layer(number=1, **changes):
    site = {"site_name": "Papa 1", "site_number": number, "location": "Pāpā Bay", "location_events": 23,
            "period": "Feb 2022 – Dec 2026", "fib_pct_nondetect": 70, "fib_pct_positive": 9,
            "fib_pct_elevated": 22, "no3_avg": 0.2, "no3_low": 0.0, "no3_high": 2.1, **changes}
    return {"features": [{"properties": site}]}


def words(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.split("</style>")[1]))


class MakeReports(unittest.TestCase):
    def test_both_reports_show_the_numbers(self):
        reports = make_reports.pages(layer())
        self.assertEqual(sorted(reports), ["papa_latest.pdf", "papa_summary_latest.pdf"])
        for html in reports.values():
            text = words(html)
            self.assertRegex(text, r"70% 9% 22%")
            self.assertRegex(text, r"\b0\.2 0 2\.1\b")
            self.assertIn("Summarized over 23 sampling events", text)
            self.assertIn("February 2022 – December 2026", text)

    def test_untested_is_a_dash(self):
        text = words(make_reports.pages(layer(no3_avg=None, no3_low=None, no3_high=None))["papa_latest.pdf"])
        self.assertIn("– – –", text)
        self.assertNotIn("None", text)

    def test_elevated_nitrate_is_highlighted(self):
        html = make_reports.pages(layer())["papa_summary_latest.pdf"]
        self.assertEqual(re.findall(r"<td class=high>([^<]+)", html), ["2.1"])

    def test_every_location_has_a_layout_and_images(self):
        for _, report in LOCATIONS.values():
            key = Path(report).stem.removesuffix("_latest")
            self.assertIn(key, make_reports.LAYOUTS)
            self.assertTrue((make_reports.IMAGES / f"{key}_map.jpg").exists())

    def test_site_without_a_place_on_the_map(self):
        with self.assertRaisesRegex(DataError, "site 9"):
            make_reports.pages(layer(number=9))

    def test_stamp_changes_with_the_numbers(self):
        self.assertEqual(make_reports.stamp(layer()), make_reports.stamp(layer()))
        self.assertNotEqual(make_reports.stamp(layer()), make_reports.stamp(layer(no3_avg=0.3)))


if __name__ == "__main__":
    unittest.main()
