import json
import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "trading_demo"))
from online_demo import create_dispatch

class EvidenceReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dispatch = staticmethod(create_dispatch())

    def read(self, path):
        body, _, status = self.dispatch(path)
        self.assertEqual(status, 200)
        return json.loads(body)

    def test_all_dates_have_consistent_selection_and_sources(self):
        for day in self.read("/api/dates")["dates"]:
            with self.subTest(day=day):
                ctx = self.read("/api/context?origin=" + day)
                ranking = ctx["ranking"]
                self.assertEqual(len({r["code"] for r in ranking}), 25)
                self.assertEqual(sum(r["eligible"] for r in ranking), ctx["eligible_count"])
                self.assertEqual({r["code"] for r in ranking if r["selected"]},
                                 {r["commodity_id"] for r in ctx["candidates"]})
                refs = {r["evidence_id"]: r for r in ctx["sources"]}
                for item in ctx["candidates"]:
                    self.assertEqual(item["history"][-1]["date"], item["trade_date"])
                    self.assertAlmostEqual(item["history"][-1]["ret"], item["quote"]["ret_1d"])
                    for key in item["evidence_ids"]:
                        self.assertEqual(refs[key]["commodity_id"], item["commodity_id"])
                        self.assertLessEqual(datetime.fromisoformat(refs[key]["available_at"]),
                                             datetime.fromisoformat(ctx["cutoff_time"]))

    def test_screening_only_default_and_empty_baseline(self):
        c = self.read("/api/context?origin=2026-12-01")
        self.assertEqual((c["eligible_count"], len(c["candidates"])), (25, 3))
        self.assertTrue(c["sources"])
        self.assertNotIn("team_da_replay", c)
        c = self.read("/api/context?origin=2026-02-21")
        self.assertEqual(c["status"], "baseline_fallback")
        self.assertEqual(c["candidates"], [])
        self.assertEqual(c["team_da_replay"]["A"], c["team_da_replay"]["D"])
