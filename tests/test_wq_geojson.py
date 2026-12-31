import sys
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import wq_geojson as wq  # noqa: E402

HEADER = "Site Name,Location,Site Number,Year,Month,Day,HR NO3_ppm,Final MPN\n"
SITES = {"A": [-155.9, 19.4]}


def props(*rows):
    text = HEADER + "".join(f"A,Papa,1,2026,{i + 1},1,{r}\n" for i, r in enumerate(rows))
    (site,) = level(wq.summarize(wq.read_results(text), SITES), wq.SITE)
    return site["properties"]


def level(layer, name):
    return [f for f in layer["features"] if f["properties"]["level"] == name]


class Summary(unittest.TestCase):
    def test_fib_levels_and_half_up_percent(self):
        # 8 samples: 1 non-detect, 4 positive (35 is not elevated), 3 elevated
        p = props("1,<10", "1,10", "1,20", "1,35", "1,31", "1,36", "1,75", "1,1989")
        self.assertEqual(
            (p["fib_pct_nondetect"], p["fib_pct_positive"], p["fib_pct_elevated"]), (13, 50, 38)
        )

    def test_nitrate_rounds_half_up_and_skips_blanks(self):
        p = props("0.6,10", "1.7,10", "0.1,10", "0.6,10", ",10")  # mean of four is 0.75
        self.assertEqual((p["no3_avg"], p["no3_low"], p["no3_high"]), (0.8, 0.1, 1.7))
        self.assertEqual((p["no3_samples"], p["fib_samples"], p["location_events"]), (4, 5, 5))
        self.assertEqual(p["period"], "Jan 2026 – May 2026")

    def test_untested_is_null_not_zero(self):
        p = props(",10")
        self.assertIsNone(p["no3_avg"])
        self.assertEqual(p["no3_samples"], 0)

    def test_mpn_forms(self):
        self.assertEqual(wq.parse_mpn("<10"), 0)
        self.assertEqual(wq.parse_mpn(">24,196"), Decimal(24196))
        self.assertIsNone(wq.parse_mpn(" "))

    def test_bad_rows_are_reported_with_row_number(self):
        with self.assertRaisesRegex(wq.DataError, "row 3: cannot read HR NO3_ppm value 'n/a'"):
            props("1,10", "n/a,10")

    def test_site_without_coordinates(self):
        with self.assertRaisesRegex(wq.DataError, "No coordinates"):
            wq.summarize(wq.read_results(HEADER + "B,Papa,1,2026,1,1,1,10\n"), SITES)

    def test_main_site_pools_samples(self):
        # A: 3 samples, B: 1. Pooled nitrate is 7/4, not the 2.5 mean of the two averages.
        text = HEADER + "".join(f"A,Papa,1,2026,{m},1,1,<10\n" for m in (1, 2, 3))
        text += "B,Papa,2,2026,1,1,4,75\n"
        layer = wq.summarize(wq.read_results(text), {"A": [0, 0], "B": [2, 4]})
        (site,) = level(layer, wq.MAIN)
        p = site["properties"]
        self.assertEqual(site["geometry"]["coordinates"], [1, 2])
        self.assertEqual((p["no3_avg"], p["no3_high"], p["fib_pct_elevated"]), (1.8, 4, 25))
        self.assertEqual(p["location_events"], 3)
        self.assertEqual(
            [f["properties"]["title"] for f in layer["features"]],
            ["Pāpā Bay (all sites)", "Pāpā Bay, Site 1", "Pāpā Bay, Site 2"],
        )
        self.assertEqual(len({tuple(f["properties"]) for f in layer["features"]}), 1)  # same fields

    def test_events_count_repeat_samples_at_the_most_sampled_site(self):
        text = HEADER + "A,Papa,1,2026,1,1,1,10\n" * 3 + "A,Papa,1,2026,2,1,1,10\n"
        text += "B,Papa,2,2026,1,1,1,10\nB,Papa,2,2026,3,1,1,10\n"
        layer = wq.summarize(wq.read_results(text), {"A": [0, 0], "B": [2, 4]})
        self.assertEqual({f["properties"]["location_events"] for f in layer["features"]}, {4})

    def test_last_sample_is_the_newest_date_in_any_row_order(self):
        text = HEADER + "A,Papa,1,2026,12,3,1,10\nA,Papa,1,2026,12,21,1,10\nA,Papa,1,2025,12,30,1,10\n"
        self.assertEqual(wq.last_sample(wq.read_results(text)), "20261221")

    def test_compare_warns_when_samples_vanish(self):
        def layer(*rows):
            return {"features": [{"properties": props(*rows), "geometry": {"coordinates": [0, 0]}}]}
        two, one = layer("1,10", "2,10"), layer("1,10")
        self.assertEqual(wq.compare(two, two), "No changes.")
        self.assertIn("no3_samples fell from 2 to 1", wq.compare(two, one))
        self.assertIn("(new)", wq.compare({"features": []}, one))


if __name__ == "__main__":
    unittest.main()
