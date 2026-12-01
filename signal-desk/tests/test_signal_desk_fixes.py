"""Regression tests for the 11 Signal Desk fixes."""
from __future__ import annotations

import datetime as dt
import os
import sys
import types
import unittest
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
if "college_availability" not in sys.modules:
    try:
        import college_availability  # noqa: F401
    except ModuleNotFoundError:
        from zoneinfo import ZoneInfo
    stub = types.ModuleType("college_availability")
    stub.ROOT = "https://kickoffstatus.com"
    stub.INDEPENDENT = "independent"
    stub.ZoneInfo = ZoneInfo
    sys.modules["college_availability"] = stub
import factor_learning as fl  # noqa: E402
import factors as fx  # noqa: E402
import injury_pull as ip  # noqa: E402
import intelligence_report as ir  # noqa: E402
import learning_events as le  # noqa: E402
import markets as mk  # noqa: E402
import picks  # noqa: E402
import situational as sit  # noqa: E402
import weather as wx  # noqa: E402


class SignalDeskFixesTests(unittest.TestCase):
    def test_01_lean_multiplier_scales_excess_prob_not_50_percent(self):
        f = {"League": "NFL", "Home Team": "H", "Away Team": "A",
             "Home FPI": 1.0, "Away FPI": 0.0, "HFA": 2.0, "Vegas Implied Home Margin": 2.0}
        p = {**picks.DEFAULTS, "sigma": 12.38, "multipliers": {"Lean": 0.866}}
        new, edge, tier, prob, _ = picks.evaluate(f, p, {}, "2026-11-30 12:00Z")
        self.assertEqual(tier, "Lean")
        self.assertGreater(prob, 0.50)
        self.assertLess(prob, 0.54)
        self.assertEqual(new["Sharp-Sheet Est. Win Prob %"], round(prob, 4))

    def test_02_moneyline_shrink_clamped_below_100_percent(self):
        p = mk.load_params("NFL", None, "/nonexistent.json")
        p["shrink"]["moneyline"] = 1.3
        f = {"_id": "rec1", "League": "NFL", "Home Team": "Denver Broncos", "Away Team": "Miami Dolphins",
             "Home FPI": 15.0, "Away FPI": -5.0, "HFA": 2.0, "Vegas Implied Home Margin": 16.0}
        proj = mk.project_game(f, {"home_margin_line": 16.0, "ml_home": -1200, "ml_away": 750}, p)
        ml = mk.moneyline_pick(f, proj, {"ml_home": -1200, "ml_away": 750, "provider": "DraftKings"}, p)
        self.assertLessEqual(ml["prob"], 0.999)
        self.assertGreaterEqual(ml["prob"], 0.001)

    def test_03_espn_priced_pending_auto_pick_is_not_frozen(self):
        f = {"League": "NFL", "Date": "2026-12-06", "Home Team": "Arizona Cardinals", "Away Team": "Philadelphia Eagles",
             "Home FPI": -2.5, "Away FPI": 3.0, "HFA": 2.0, "ESPN Spread (Home)": 3.0,
             "Sharp-Sheet Sportsbook": picks.AUTO_BOOK, "Sharp-Sheet Tier": "Max Play",
             "Recommended Side": "Arizona Cardinals +3 (spread)", "Sharp-Sheet Est. Win Prob %": 0.642,
             "Sharp-Sheet Suggested Units": 1.0}
        f_eval = {**f, "Vegas Implied Home Margin": -float(f["ESPN Spread (Home)"])}
        new_f, edge, tier_n, _, _ = picks.evaluate(
            f_eval, {**picks.DEFAULTS, "sigma": 12.38}, {}, "2026-11-30 12:00Z", " | priced off ESPN line (no Splash line)"
        )
        reasons = picks.reprice_reasons(f, new_f, tier_n)
        self.assertIn("side", reasons)
        self.assertIn("tier", reasons)

    def test_04_picks_workflow_sets_commit_data_regen(self):
        wf = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".github", "workflows", "picks.yml")
        with open(wf, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("COMMIT_DATA_REGEN:", text)

    def test_05_factors_and_factor_learning_use_espn_spread_fallback(self):
        f = {"League": "NFL", "Home FPI": 4.0, "Away FPI": 1.0, "HFA": 2.0,
             "ESPN Spread (Home)": -3.0, "Home Score": 24, "Away Score": 20,
             "Injury Notes": "AWAY: A One (WR) Out | HOME: none listed"}
        res = fx.compute(f, dt.date(2026, 11, 30), "2026-11-30T12:00:00Z")
        self.assertIsNotNone(res)
        self.assertTrue(res["detail"]["inj_parsed"])
        f["Factor Detail"] = res["detail_json"]
        rows = fl.game_rows([f])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["vegas"], 3.0)

    def test_06_draftedge_explicit_meta_or_time_tag_parses(self):
        html_meta = '<meta property="article:modified_time" content="2026-11-30T12:00:00Z">'
        _, stamp = ip.parse_draftedge(html_meta, [])
        self.assertEqual(stamp, "2026-11-30T12:00:00Z")

    def test_07_blend_count_matches_game_rows(self):
        graded = [{"League": "NFL", "Home Score": 24, "Away Score": 20, "Home FPI": 3.0, "Away FPI": 1.0,
                   "Vegas Implied Home Margin": 2.5, "Grade": "Win", "Sharp-Sheet Tier": "Lean"},
                  {"League": "NFL", "Grade": "Win", "Sharp-Sheet Tier": "Lean"}]
        state = [{"league": "NFL", "sigma": 12.38, "tier_multipliers": "{}", "market_k": None,
                  "scale_injury": None, "scale_lookahead": None, "scale_rest": None,
                  "scale_travel": None, "scale_revenge": None, "scale_weather": None,
                  "graded_with_factor_record": 0}]
        items = ir.automatic_changes(state, graded)
        blend = next(x for x in items if "Market blend k" in x["setting"])
        self.assertEqual(blend["progress"], "1/30")

    def test_08_splash_moneyline_quote_links_via_ledger_record_id(self):
        f = {"_id": "recABC", "League": "NFL", "Home Team": "H", "Away Team": "A"}
        rows = [{"record_id": "repo-game:123", "ledger_record_id": "recABC",
                 "captured_at_utc": "2026-11-30T11:00:00Z", "hours_to_kickoff": "5",
                 "home_ml": "-150", "away_ml": "130", "home_margin": "3.0", "snapshot_id": "SPL-1"}]
        q = mk.splash_moneyline_quote(f, rows, "2026-11-30T12:00:00Z")
        self.assertIsNotNone(q)
        self.assertEqual(q["ml_home"], -150.0)

    def test_09_edge_buckets_include_espn_spread_games(self):
        graded = [{"League": "NFL", "Home FPI": 4.0, "Away FPI": 1.0, "HFA": 2.0,
                   "ESPN Spread (Home)": -3.5, "Grade": "Win"}]
        buckets = ir.edge_buckets(graded)
        self.assertEqual(len(buckets), 1)
        self.assertEqual(buckets[0]["edge"], "1-2.5")
        self.assertEqual(buckets[0]["wins"], 1)

    def test_10_tier_multiplier_small_move_detected(self):
        self.assertTrue(le.moved(0.845, 0.853, tol=0.001))

    def test_11_weather_note_avoids_raw_condition_id_and_extends_window(self):
        self.assertEqual(sit.weather_note({"temperature": 45, "conditionId": "38"}, {"indoor": False}), "45F")
        self.assertEqual(sit.weather_note({"temperature": 45, "conditionId": "38", "displayValue": "Partly Cloudy"},
                                          {"indoor": False}), "45F, Partly Cloudy")
        self.assertEqual(wx.MAX_AHEAD_DAYS, 7.0)


if __name__ == "__main__":
    unittest.main()
    
