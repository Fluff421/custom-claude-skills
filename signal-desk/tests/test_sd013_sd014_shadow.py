"""Offline unit tests for SD-013 (efficiency_shadow.py) and SD-014 (totals_drivers.py)."""
from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import efficiency_shadow as esh  # noqa: E402
import totals_drivers as td  # noqa: E402


class TestSD013EfficiencyShadow(unittest.TestCase):
    def test_epa_and_sp_margin_calculations(self):
        # Home net EPA = +0.10 - (-0.05) = +0.15; Away net = 0.0 - 0.05 = -0.05; diff = +0.20 * 62 + 2.0 = +14.4
        m = esh.epa_margin_from_stats(0.10, -0.05, 0.00, 0.05, hfa=2.0, league="NFL")
        self.assertEqual(m, 14.4)
        self.assertIsNone(esh.epa_margin_from_stats(0.10, None, 0.0, 0.0))

        sp = esh.sp_margin_from_ratings(18.5, 11.0, hfa=2.5)
        self.assertEqual(sp, 10.0)
        self.assertIsNone(esh.sp_margin_from_ratings(None, 11.0))

    def test_blend_renormalizes_missing_signals(self):
        # All 3 present (NCAAF weights 0.45, 0.25, 0.30)
        res = esh.blend_efficiency_margin(10.0, epa_margin=6.0, sp_margin=8.0, league="NCAAF")
        self.assertTrue(res["shadow_only"])
        self.assertAlmostEqual(sum(res["weights_used"].values()), 1.0, places=3)
        self.assertEqual(res["shadow_margin"], round(10.0 * 0.45 + 6.0 * 0.25 + 8.0 * 0.30, 3))
        self.assertEqual(res["delta_vs_fpi"], round(res["shadow_margin"] - 10.0, 3))

        # Only FPI + SP+ present -> renormalized 0.45 / 0.75 = 0.60 and 0.30 / 0.75 = 0.40
        res2 = esh.blend_efficiency_margin(10.0, epa_margin=None, sp_margin=5.0, league="NCAAF")
        self.assertEqual(res2["shadow_margin"], 8.0)
        self.assertEqual(res2["weights_used"], {"fpi": 0.6, "sp_plus": 0.4})

        # No signals
        res0 = esh.blend_efficiency_margin(None)
        self.assertIsNone(res0["shadow_margin"])

    def test_evaluate_shadow_brier_enforces_30_game_gate(self):
        # Shadow predicts the true direction accurately, FPI is noisy
        good_row = {"fpi_margin": 3.0, "shadow_margin": 12.0, "home_margin_line": 5.0, "actual_home_margin": 14.0}
        # Below 30 games -> gate_met False, promote_eligible False
        small = esh.evaluate_shadow_brier([good_row] * 29, league="NCAAF")
        self.assertEqual(small["n"], 29)
        self.assertFalse(small["gate_met"])
        self.assertFalse(small["promote_eligible"])
        self.assertGreater(small["brier_gain"], 0.0)

        # At 30 games -> gate_met True, promote_eligible True
        full = esh.evaluate_shadow_brier([good_row] * 30, league="NCAAF")
        self.assertEqual(full["n"], 30)
        self.assertTrue(full["gate_met"])
        self.assertTrue(full["promote_eligible"])

        # Pushes excluded
        push_row = {"fpi_margin": 3.0, "shadow_margin": 12.0, "home_margin_line": 5.0, "actual_home_margin": 5.0}
        self.assertEqual(esh.evaluate_shadow_brier([push_row])["n"], 0)


class TestSD014TotalsDrivers(unittest.TestCase):
    def test_individual_drivers_and_dome_override(self):
        # Fast pace NCAAF (avg 79 plays vs 69 base -> +2.0 pts)
        self.assertEqual(td.pace_total_delta(80.0, 78.0, league="NCAAF"), 2.0)
        # Missing pace -> 0.0
        self.assertEqual(td.pace_total_delta(None, 70.0), 0.0)

        # High RZ TD conversion -> positive delta
        self.assertGreater(td.redzone_total_delta(0.75, 0.70, league="NCAAF"), 0.0)

        # Wind + rain + cold outdoors -> negative suppression
        wx = td.weather_total_delta(wind_mph=22.0, precip_prob=0.80, temp_f=25.0, is_dome=False)
        self.assertLess(wx, -2.0)
        # Dome overrides all weather
        self.assertEqual(td.weather_total_delta(wind_mph=30.0, precip_prob=1.0, temp_f=10.0, is_dome=True), 0.0)

    def test_project_shadow_total_caps_at_max_delta(self):
        # Extreme negative drivers should cap at -MAX_SHADOW_TOTAL_DELTA (-5.0)
        proj = td.project_shadow_total(
            50.0, league="NCAAF",
            home_plays_pg=50.0, away_plays_pg=50.0,
            home_rz_td_rate=0.25, away_rz_td_rate=0.25,
            wind_mph=30.0, precip_prob=0.95, temp_f=15.0, is_dome=False,
        )
        self.assertTrue(proj["shadow_only"])
        self.assertEqual(proj["total_delta"], -td.MAX_SHADOW_TOTAL_DELTA)
        self.assertEqual(proj["shadow_total"], 45.0)

    def test_evaluate_totals_shadow_gate(self):
        row = {"base_total": 48.0, "shadow_total": 43.0, "market_total": 47.5, "actual_total": 38.0}
        under_gate = td.evaluate_totals_shadow([row] * 25, league="NCAAF")
        self.assertFalse(under_gate["gate_met"])
        self.assertFalse(under_gate["promote_eligible"])

        over_gate = td.evaluate_totals_shadow([row] * 30, league="NCAAF")
        self.assertTrue(over_gate["gate_met"])
        self.assertTrue(over_gate["promote_eligible"])
        self.assertLess(over_gate["shadow_brier"], td.BASELINE_TOTALS_BRIER)


if __name__ == "__main__":
    unittest.main()
