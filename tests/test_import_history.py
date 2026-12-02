import unittest
from scripts.import_history import inspect_rows, summarize

def sample(period="2026-01"):
    return [(period, i+1, f"Player {i+1}", "ESP", 2800-i, "", "open") for i in range(120)]

class TestImport(unittest.TestCase):
    def test_duplicates(self):
        rows = sample()
        r = inspect_rows(rows + [rows[0]], "2026-01")
        self.assertEqual(r["duplicate_candidate_rows"], 1)
        self.assertEqual(r["all_listed"]["anchors"][100], 2701)
    def test_conflict(self):
        rows = sample()
        x = list(rows[0]); x[4] = 2700
        self.assertEqual(inspect_rows(rows+[tuple(x)], "2026-01")["all_listed"]["status"],
                         "unresolved_elite_identity_or_activity")
    def test_inactive(self):
        rows = sample()
        x = list(rows[0]); x[5] = "i"; rows[0] = tuple(x)
        r = inspect_rows(rows, "2026-01")
        self.assertEqual(r["all_listed"]["anchors"][5], 2796)
        self.assertEqual(r["active_only"]["anchors"][5], 2795)
    def test_unknown_historical(self):
        r = inspect_rows(sample("1971-07"), "1971-07")
        self.assertEqual(r["active_only"]["status"], "activity_not_documented")
    def test_wrong_date(self):
        with self.assertRaises(ValueError):
            inspect_rows(sample(), "1971-07")
    def test_separate_baselines(self):
        rows = [{"period":"1971-07","all_listed":{"index":"2500"}},
                {"period":"2026-01","all_listed":{"index":"2670"},"active_only":{"index":"2660"}}]
        self.assertEqual(summarize(rows)["periods"][0]["all_listed"]["correction_to_2026_01"],"170")
