import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import review  # noqa: E402
from review import Word  # noqa: E402

GOOD = ("13%", "50%", "38%", "3.4", "0", "6.6")


def table(number, values, x=150, y=600):
    """Words placed as in the reports: title, headings, then values under the headings."""
    words = [Word(x - 13, y - 12, "Site"), Word(x - 6, y - 12, str(number)), Word(x - 50, y + 2, "FIBs")]
    words += [Word(x - 24, y, "0"), Word(x, y, "0-35"), Word(x + 20, y, ">"), Word(x + 27, y, "35")]
    words += [Word(x - 24, y + 24, "Avg"), Word(x, y + 24, "Low"), Word(x + 24, y + 24, "High")]
    for i, value in enumerate(values):
        if value:
            words.append(Word(x + 24 * (i % 3 - 1), y + 12 + 24 * (i // 3), value))
    return words


def text(sentence):
    return [Word(10 * i, 10, w) for i, w in enumerate(sentence.split())]


HEADER = text("results from March 2024 through December 2026: Summarized over 8 sampling events")


def layer(**changes):
    p = dict(zip(review.VALUE_FIELDS, (13, 50, 38, 3.4, 0.0, 6.6)))
    p |= {"site_name": "A <1>", "site_number": 1, "location": "Pāpā Bay", "location_events": 8,
          "period": "Mar 2024 – Dec 2026", "no3_samples": 8, "fib_samples": 8, **changes}
    return {"features": [{"properties": p, "geometry": {"coordinates": [0, 0]}}]}


def mismatches(words, **changes):
    found = review.find_mismatches(layer(**changes), {"Pāpā Bay": review.read_report(words)})
    return [(m.site, m.field, m.pdf) for m in found]


class Review(unittest.TestCase):
    def test_match(self):
        self.assertEqual(mismatches(HEADER + table(1, GOOD)), [])

    def test_side_by_side_tables_are_kept_apart(self):
        report = review.read_report(table(1, GOOD) + table(2, ("1%", "2%", "3%", "4", "5", "6"), x=260, y=594))
        self.assertEqual(tuple(report["sites"][1].values()), GOOD)
        self.assertEqual(tuple(report["sites"][2].values()), ("1%", "2%", "3%", "4", "5", "6"))

    def test_each_different_number_is_found(self):
        for i, field in enumerate(review.VALUE_FIELDS):
            values = [*GOOD[:i], "99", *GOOD[i + 1:]]
            self.assertEqual(mismatches(HEADER + table(1, values)), [("A <1>", field, "99")])

    def test_events_and_dates(self):
        found = mismatches(HEADER + table(1, GOOD), location_events=9, period="Mar 2024 – Jan 2027")
        self.assertEqual([f[1] for f in found], ["location_events", "period"])

    def test_unreadable_never_passes(self):
        self.assertEqual(mismatches(HEADER + table(1, (*GOOD[:5], ""))), [("A <1>", "no3_high", None)])
        self.assertEqual(len(mismatches([])), 8)  # nothing readable: every item is reported
        self.assertEqual(len(mismatches(HEADER + table(1, GOOD) + table(1, GOOD, x=400))), 6)

    def test_untested(self):
        untested = {f: None for f in review.NO3_FIELDS}
        self.assertEqual(mismatches(HEADER + table(1, (*GOOD[:3], "-", "-", "-")), **untested), [])
        self.assertEqual(len(mismatches(HEADER + table(1, GOOD), **untested)), 3)

    def test_site_only_in_pdf(self):
        words = HEADER + table(1, GOOD) + table(6, GOOD, x=400)
        self.assertEqual(mismatches(words), [("Site 6", review.PDF_ONLY, None)])

    def test_page_marks_changes_and_mismatches(self):
        new = layer(no3_avg=3.6)
        whole = {**new["features"][0]["properties"], "site_name": "Pāpā Bay", "subsites": 1}
        del whole["site_number"]
        new["features"].insert(0, {"properties": whole, "geometry": {"coordinates": [0, 0]}})
        wrong = review.find_mismatches(new | {"features": new["features"][1:]},
                                       {"Pāpā Bay": review.read_report(HEADER + table(1, GOOD))})
        html = review.page(layer(), new, wrong)
        self.assertIn('<td class="wrong">3.6<small>was 3.4</small><small class="pdf">PDF: 3.4</small></td>', html)
        self.assertIn("1 item doesn’t match", html)
        self.assertIn("Every number matches", review.page(new, new, []))


if __name__ == "__main__":
    unittest.main()
