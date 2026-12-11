import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "trading_demo"))
from online_demo import create_dispatch


class CorrectedForecastStudy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dispatch = staticmethod(create_dispatch())

    def test_aggregate_study_and_existing_dates_are_separate(self):
        body, _, status = self.dispatch("/api/forecast-study")
        self.assertEqual(status, 200)
        study = json.loads(body)
        self.assertEqual(study["scope"]["version"], "table8-corrected-20261211")
        self.assertEqual((study["scope"]["origins"], study["scope"]["forecasts"]), (283, 1981))
        models = {row["id"]: row for row in study["models"]}
        self.assertAlmostEqual(models["last"]["test_budget"] - models["ensemble"]["test_budget"], 1173.09)
        self.assertAlmostEqual(models["price"]["test_budget"] - models["joint"]["test_budget"], 165.51)
        body, _, status = self.dispatch("/api/dates")
        self.assertEqual(status, 200)
        self.assertIn("default", json.loads(body))


if __name__ == "__main__":
    unittest.main()
