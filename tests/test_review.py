import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import review  # noqa: E402


def layer(**changes):
    site = {"site_name": "A <1>", "site_number": 1, "location": "Pāpā Bay", "location_events": 8,
            "period": "Mar 2024 – Dec 2026", "no3_samples": 8, "fib_samples": 8,
            "fib_pct_nondetect": 13, "fib_pct_positive": 50, "fib_pct_elevated": 38,
            "no3_avg": 3.4, "no3_low": 0.0, "no3_high": 6.6, **changes}
    whole = {**site, "site_name": "Pāpā Bay", "subsites": 1}
    del whole["site_number"]
    return {"features": [{"properties": p, "geometry": {"coordinates": [0, 0]}} for p in (whole, site)]}


class Review(unittest.TestCase):
    def test_changes_are_marked(self):
        html = review.page(layer(), layer(no3_avg=3.6))
        self.assertIn('<td class="changed">3.6<small>was 3.4</small></td>', html)
        self.assertNotIn('class="changed"', review.page(layer(), layer()))

    def test_links_to_the_new_pdfs(self):
        html = review.page(layer(), layer())
        self.assertIn('href="reports/papa_latest.pdf"', html)
        self.assertIn('href="reports/papa_summary_latest.pdf"', html)

    def test_lost_samples_are_listed(self):
        self.assertIn("A &lt;1&gt;: no3_samples fell from 8 to 7", review.page(layer(), layer(no3_samples=7)))


if __name__ == "__main__":
    unittest.main()
