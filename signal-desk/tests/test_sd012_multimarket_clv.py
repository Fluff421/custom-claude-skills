"""Unit tests for SD-012: Multi-Market CLV Tracking (moneyline, teaser_leg, teaser, parlay)."""
from __future__ import annotations

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import intelligence_report as ir  # noqa: E402
import market_learning as ml  # noqa: E402
import markets as mk  # noqa: E402


def _game(gid: str, closing_home: float | None = -7.0, note: str | None = None,
          home_score: int | None = 28, away_score: int | None = 17, league: str = "NCAAF") -> dict:
    return {
        "_id": gid,
        "League": league,
        "Game": f"Away {gid} @ Home {gid}",
        "Home Team": f"Home {gid}",
        "Away Team": f"Away {gid}",
        "Closing Spread (Home)": closing_home,
        "Line Source Note": note if note is not None else "Closing captured 2026-12-15 17:50Z (pre-kickoff)",
        "Home Score": home_score,
        "Away Score": away_score,
    }


class TestSD012MultiMarketCLV(unittest.TestCase):
    def setUp(self):
        self.g1 = _game("rec1", closing_home=-7.0, home_score=28, away_score=17)
        self.g2 = _game("rec2", closing_home=-3.5, home_score=24, away_score=20)
        self.lines = [
            # Pre-kickoff opener
            {"ts": "2026-12-15T12:00:00+00:00", "record_id": "rec1", "home_margin_line": "6.5", "total": "46.5",
             "ml_home": "-240", "ml_away": "200"},
            # Pre-kickoff close (before 17:50Z cutoff)
            {"ts": "2026-12-15T17:45:00+00:00", "record_id": "rec1", "home_margin_line": "7.0", "total": "48.0",
             "ml_home": "-300", "ml_away": "240"},
            # Post-kickoff / after cutoff (must be ignored)
            {"ts": "2026-12-15T18:10:00+00:00", "record_id": "rec1", "home_margin_line": "10.0", "total": "52.0",
             "ml_home": "-500", "ml_away": "380"},
            # Second game pre-kickoff close
            {"ts": "2026-12-15T17:40:00+00:00", "record_id": "rec2", "home_margin_line": "3.5", "total": "50.5",
             "ml_home": "-175", "ml_away": "150"},
        ]

    def test_moneyline_close_and_clv_prob(self):
        p_home, src = mk.moneyline_close("home", self.g1, [r for r in self.lines if r["record_id"] == "rec1"])
        self.assertEqual(src, "lines_log_pre_close")
        expected_home = round(mk.fair_prob_from_prices(-300, 240), 4)
        self.assertEqual(p_home, expected_home)

        p_away, _ = mk.moneyline_close("away", self.g1, [r for r in self.lines if r["record_id"] == "rec1"])
        self.assertAlmostEqual(p_home + p_away, 1.0, places=3)

        # Took home at -240 (be_prob ~ 0.7059), closed at fair ~ 0.7183 -> positive CLV
        clv = mk.clv_prob(-240, p_home)
        self.assertIsNotNone(clv)
        self.assertGreater(clv, 0.0)
        self.assertEqual(clv, round(p_home - mk.be_prob(-240), 4))

        # No pregame close evidence -> None
        no_ev = _game("rec1", note="Live score only")
        self.assertEqual(mk.moneyline_close("home", no_ev, self.lines), (None, "no_pregame_close_evidence"))
        self.assertIsNone(mk.clv_prob(None, p_home))
        self.assertIsNone(mk.clv_prob(50, p_home))

    def test_teaser_leg_close_spread_and_total(self):
        r1 = [r for r in self.lines if r["record_id"] == "rec1"]
        # Spread close home = -7.0 -> teased +6 = -1.0
        c_sp, src = mk.teaser_leg_close("spread", "home", self.g1, r1)
        self.assertEqual(c_sp, -1.0)
        self.assertEqual(src, "ledger_close")
        # Picked teased home -0.5 vs close -1.0 -> +0.5 pts CLV
        self.assertEqual(mk.clv_points("spread", "home", -0.5, c_sp), 0.5)

        # Total close = 48.0 -> over teased = 42.0, under teased = 54.0
        c_ov, _ = mk.teaser_leg_close("total", "over", self.g1, r1)
        c_un, _ = mk.teaser_leg_close("total", "under", self.g1, r1)
        self.assertEqual(c_ov, 42.0)
        self.assertEqual(c_un, 54.0)

    def test_grade_picks_populates_multimarket_clv(self):
        picks = {
            "moneyline:rec1": {
                "pick_id": "moneyline:rec1", "market": "moneyline", "league": "NCAAF", "game_ids": "rec1",
                "game": self.g1["Game"], "side": "home", "line": "", "price": "-240", "units": "1.0",
                "prob": "0.73", "tier": "Lean", "result": "", "legs_json": "",
            },
            "teaser_leg:spread:rec1": {
                "pick_id": "teaser_leg:spread:rec1", "market": "teaser_leg", "league": "NCAAF", "game_ids": "rec1",
                "game": self.g1["Game"], "side": "home", "line": "-0.5", "price": "0", "units": "0",
                "prob": "0.76", "tier": "No Play", "result": "", "legs_json": json.dumps({"kind": "spread"}),
            },
            "teaser:rec1+rec2": {
                "pick_id": "teaser:rec1+rec2", "market": "teaser", "league": "NCAAF", "game_ids": "rec1+rec2",
                "game": "2-leg teaser", "side": "", "line": "", "price": "-120", "units": "0.5",
                "prob": "0.60", "tier": "Lean", "result": "",
                "legs_json": json.dumps([
                    {"game_id": "rec1", "grade_market": "teaser_leg", "kind": "spread", "side": "home", "line": -0.5},
                    {"game_id": "rec2", "grade_market": "teaser_leg", "kind": "spread", "side": "home", "line": 3.0},
                ]),
            },
            "parlay:rec1+rec2": {
                "pick_id": "parlay:rec1+rec2", "market": "parlay", "league": "NCAAF", "game_ids": "rec1+rec2",
                "game": "2-leg parlay", "side": "", "line": "", "price": "140", "units": "0.5",
                "prob": "0.50", "tier": "Lean", "result": "",
                "legs_json": json.dumps([
                    {"game_id": "rec1", "market_kind": "moneyline", "grade_market": "moneyline", "side": "home", "line": None, "price": -240},
                    {"game_id": "rec2", "market_kind": "spread", "grade_market": "spread", "side": "home", "line": -2.5, "price": -110},
                ]),
            },
        }
        graded = mk.grade_picks([self.g1, self.g2], picks, self.lines, "2026-12-15T22:00:00+00:00")
        self.assertEqual(graded, 4)

        # Moneyline CLV in prob points
        self.assertEqual(picks["moneyline:rec1"]["result"], "Win")
        self.assertGreater(picks["moneyline:rec1"]["clv"], 0)
        self.assertAlmostEqual(picks["moneyline:rec1"]["close_line"], mk.fair_prob_from_prices(-300, 240), places=3)

        # Teaser leg CLV in pts (-0.5 vs -1.0 -> +0.5)
        self.assertEqual(picks["teaser_leg:spread:rec1"]["close_line"], -1.0)
        self.assertEqual(picks["teaser_leg:spread:rec1"]["clv"], 0.5)

        # Teaser combo CLV = avg of leg1 (+0.5) and leg2 (picked +3.0 vs close +2.5 -> +0.5) = +0.5
        self.assertEqual(picks["teaser:rec1+rec2"]["result"], "Win")
        self.assertEqual(picks["teaser:rec1+rec2"]["clv"], 0.5)

        # Parlay combo CLV in prob points (joint close fair prob minus pick break-even prob)
        self.assertEqual(picks["parlay:rec1+rec2"]["result"], "Win")
        self.assertIsInstance(picks["parlay:rec1+rec2"]["close_line"], float)
        self.assertIsInstance(picks["parlay:rec1+rec2"]["clv"], float)

    def test_regrade_clv_backfills_without_touching_result_or_units(self):
        picks = {
            "moneyline:rec1": {
                "pick_id": "moneyline:rec1", "market": "moneyline", "league": "NCAAF", "game_ids": "rec1",
                "game": self.g1["Game"], "side": "home", "line": "", "price": "-240",
                "result": "Win", "units_won": "0.417", "close_line": "", "clv": "",
            },
            "teaser:rec1+rec2": {
                "pick_id": "teaser:rec1+rec2", "market": "teaser", "league": "NCAAF", "game_ids": "rec1+rec2",
                "game": "2-leg teaser", "side": "", "line": "", "price": "-120",
                "result": "Win", "units_won": "0.417", "close_line": "", "clv": "",
                "legs_json": json.dumps([
                    {"game_id": "rec1", "grade_market": "teaser_leg", "kind": "spread", "side": "home", "line": -0.5},
                    {"game_id": "rec2", "grade_market": "teaser_leg", "kind": "spread", "side": "home", "line": 3.0},
                ]),
            },
        }
        changes = mk.regrade_clv([self.g1, self.g2], picks, self.lines)
        self.assertEqual(len(changes), 2)
        self.assertEqual(picks["moneyline:rec1"]["result"], "Win")
        self.assertEqual(picks["moneyline:rec1"]["units_won"], "0.417")
        self.assertGreater(picks["moneyline:rec1"]["clv"], 0)
        self.assertEqual(picks["teaser:rec1+rec2"]["clv"], 0.5)
        # Idempotent on second call
        self.assertEqual(mk.regrade_clv([self.g1, self.g2], picks, self.lines), [])

    def test_scorecard_clv_unit_and_report_formatting(self):
        rows = [
            {"market": "moneyline", "league": "NCAAF", "result": "Win", "prob": 0.72, "edge": 0.04,
             "edge_unit": "prob", "tier": "Lean", "units": 0.5, "stake": 0.5, "clv": 0.0124, "factors": ""},
            {"market": "spread", "league": "NCAAF", "result": "Win", "prob": 0.58, "edge": 2.5,
             "edge_unit": "pts", "tier": "Lean", "units": 0.45, "stake": 0.5, "clv": 1.25, "factors": ""},
        ]
        cards = ml.all_scorecards(rows)["ALL"]
        self.assertEqual(cards["moneyline"]["clv_unit"], "prob")
        self.assertEqual(cards["moneyline"]["avg_clv"], 0.0124)
        self.assertEqual(cards["spread"]["clv_unit"], "pts")
        self.assertEqual(cards["spread"]["avg_clv"], 1.25)

        rendered = "\n".join(ir.render_markets({"scorecards": {"ALL": cards}}))
        self.assertIn("+1.24%", rendered)
        self.assertIn("1.25", rendered)
    def test_regrade_clv_backfills_legacy_combos_preserving_result_and_units(self):
        """Legacy graded parlay/teaser rows with blank close_line/clv are backfilled without mutating result or units_won."""
        parlay_legs = [
            {"game_id": "rec1", "market_kind": "spread", "grade_market": "spread",
             "side": "home", "line": -6.5, "price": -110.0, "prob": 0.54},
            {"game_id": "rec2", "market_kind": "spread", "grade_market": "spread",
             "side": "home", "line": -3.0, "price": -110.0, "prob": 0.53},
        ]
        teaser_legs = [
            {"game_id": "rec1", "kind": "spread", "grade_market": "teaser_leg",
             "side": "home", "line": -0.5, "base_line": -6.5},
            {"game_id": "rec2", "kind": "spread", "grade_market": "teaser_leg",
             "side": "home", "line": 3.0, "base_line": -3.0},
        ]
        picks_rows = {
            "legacy_parlay": {
                "pick_id": "legacy_parlay", "market": "parlay", "league": "NCAAF",
                "game": "Parlay 2-leg", "game_ids": "rec1+rec2", "side": "",
                "line": "", "price": "264", "result": "Win", "units_won": "1.32",
                "close_line": "", "clv": "", "legs_json": json.dumps(parlay_legs),
            },
            "legacy_teaser": {
                "pick_id": "legacy_teaser", "market": "teaser", "league": "NCAAF",
                "game": "Teaser 2-leg", "game_ids": "rec1+rec2", "side": "",
                "line": "", "price": "-120", "result": "Loss", "units_won": "-0.5",
                "close_line": "", "clv": "", "legs_json": json.dumps(teaser_legs),
            },
        }
        changes = mk.regrade_clv([self.g1, self.g2], picks_rows, self.lines)
        changed_ids = {c["pick_id"] for c in changes}
        self.assertEqual(changed_ids, {"legacy_parlay", "legacy_teaser"})

        p_row = picks_rows["legacy_parlay"]
        self.assertEqual(p_row["result"], "Win")
        self.assertEqual(p_row["units_won"], "1.32")
        self.assertNotEqual(p_row["close_line"], "")
        self.assertNotEqual(p_row["clv"], "")

        t_row = picks_rows["legacy_teaser"]
        self.assertEqual(t_row["result"], "Loss")
        self.assertEqual(t_row["units_won"], "-0.5")
        self.assertNotEqual(t_row["close_line"], "")
        self.assertEqual(t_row["clv"], 0.5)

    def test_market_learning_shrink_bounds_capped_at_one(self):
        """tune_shrink and BOUNDS must enforce shrink <= 1.0 so probabilities are never amplified."""
        self.assertEqual(ml.BOUNDS, (0.3, 1.0))
        # Strongly underconfident sample where an uncapped grid would push shrink > 1.0
        rows = [{"prob": 0.65, "result": "Win"} for _ in range(40)] + [
            {"prob": 0.35, "result": "Loss"} for _ in range(40)
        ]
        new_val, ev = ml.tune_shrink(rows, 1.0)
        self.assertLessEqual(new_val, 1.0)
        self.assertLessEqual(ev["best"], 1.0)
        # Even if a legacy saved value above 1.0 is passed in with calibrated outcomes, it clamps <= 1.0
        calibrated = [{"prob": 0.70, "result": "Win"} for _ in range(21)] + [
            {"prob": 0.70, "result": "Loss"} for _ in range(9)
        ] + [{"prob": 0.30, "result": "Loss"} for _ in range(21)] + [
            {"prob": 0.30, "result": "Win"} for _ in range(9)
        ]
        stepped, ev_high = ml.tune_shrink(calibrated, 1.3)
        self.assertLessEqual(stepped, 1.0)
        self.assertLessEqual(ev_high["best"], 1.0)


if __name__ == "__main__":
    unittest.main()
