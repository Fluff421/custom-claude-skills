import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import intelligence_report  # noqa: E402
import markets  # noqa: E402


class TestSD005SD006Fixes(unittest.TestCase):
    def test_pick_adj_edge_away_spread(self):
        f = {"Recommended Side": "Buffalo Bills +5.5", "Home Team": "Kansas City Chiefs", "Away Team": "Buffalo Bills", "Adj Edge": -5.2}
        self.assertEqual(intelligence_report._pick_adj_edge(f), 5.2)

    def test_pick_adj_edge_home_spread(self):
        f = {"Recommended Side": "Kansas City Chiefs -3.5", "Home Team": "Kansas City Chiefs", "Away Team": "Buffalo Bills", "Adj Edge": 2.8}
        self.assertEqual(intelligence_report._pick_adj_edge(f), 2.8)

    def test_explain_result_derives_actual_home_margin(self):
        res = intelligence_report.explain_result({"Home Score": 27, "Away Score": 20, "Actual Home Margin": None})
        self.assertEqual(res["actual_home_margin"], 7.0)

    def test_clv_points_sign_flip_guard(self):
        self.assertEqual(markets.clv_points("spread", "away", 14.0, -14.0), 0.0)
        self.assertEqual(markets.clv_points("spread", "home", -3.0, -3.5), 0.5)


if __name__ == "__main__":
    unittest.main()
  
