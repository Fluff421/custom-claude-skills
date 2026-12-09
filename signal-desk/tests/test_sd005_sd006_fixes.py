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

    def test_splash_pricecheck_away_spread_edge_positive(self):
        import splash_pricecheck as sp
        f = {"_id": "rec_1", "Game": "Tampa Bay Buccaneers @ Baltimore Ravens", "League": "NFL",
             "Date": "2026-12-13", "Home Team": "Baltimore Ravens", "Away Team": "Tampa Bay Buccaneers",
             "Vegas Implied Home Margin": 2.5}
        snap = {"snapshot_id": "SPL-L-20261208-0954", "captured_at_central": "2026-12-08 09:54:00 CST",
                "home_margin": 2.5, "total": None}
        pricer = lambda *_a: {"side": "away", "tier": "Max Play", "prob": 0.663, "edge": -5.2, "proj": -2.7}
        res = sp.check_game(f, snap, pricer, {}, False)
        self.assertEqual(res["spread"]["pick"], "Tampa Bay Buccaneers +2.5")
        self.assertEqual(res["spread"]["edge"], 5.2)


if __name__ == "__main__":
    unittest.main()
  
