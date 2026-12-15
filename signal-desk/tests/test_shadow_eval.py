"""Deterministic offline unit tests for shadow_eval.py (SD-013 & SD-014 runner)."""
import csv
import datetime as dt
import json
import pathlib
import tempfile
import unittest

import shadow_eval as se


class ShadowEvalTests(unittest.TestCase):
    def test_extract_weather_from_factors(self):
        wx = se.extract_weather_from_factors([
            "injuries: home -0.12",
            "weather: 28F, wind 18mph, precip 60% | sev=0.45 | open-meteo",
        ])
        self.assertEqual(wx["temp_f"], 28.0)
        self.assertEqual(wx["wind_mph"], 18.0)
        self.assertAlmostEqual(wx["precip_prob"], 0.60, places=4)
        self.assertFalse(wx["is_dome"])

        dome = se.extract_weather_from_factors(["weather: Dome | no severity"])
        self.assertTrue(dome["is_dome"])

    def test_fetch_nflverse_non_blocking_on_error(self):
        def failing_fetch(_url):
            raise RuntimeError("network offline")

        self.assertEqual(se.fetch_nflverse_team_metrics(2026, fetch_text=failing_fetch), {})

    def test_fetch_nflverse_parses_csv(self):
        csv_text = (
            "team,passing_epa,rushing_epa,def_epa,plays\n"
            "KC,0.22,0.08,-0.05,65\n"
            "KC,0.18,0.12,-0.03,63\n"
        )
        metrics = se.fetch_nflverse_team_metrics(2026, fetch_text=lambda _u: csv_text)
        self.assertIn("KC", metrics)
        self.assertEqual(metrics["KC"]["plays_pg"], 64.0)
        self.assertAlmostEqual(metrics["KC"]["def_epa"], -0.04, places=4)

    def test_run_shadow_eval_append_dedup_and_gates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            picks_latest = root / "picks_latest.json"
            shadow_log = root / "shadow_log.csv"
            shadow_summary = root / "shadow_summary.json"

            picks_latest.write_text(json.dumps({
                "games": [
                    {
                        "game_id": "rec_g1",
                        "date": "2026-12-16",
                        "league": "NFL",
                        "game": "Buffalo Bills @ Kansas City Chiefs",
                        "model_margin": 4.0,
                        "line": -3.0,
                        "proj_total": 49.5,
                        "total_line": 48.5,
                        "factors": ["weather: 30F, wind 16mph, precip 50% | open-meteo"],
                    }
                ]
            }), encoding="utf-8")

            team_metrics = {
                "Kansas City Chiefs": {"off_epa": 0.18, "def_epa": -0.04, "plays_pg": 66.0, "rz_td_rate": 0.65},
                "Buffalo Bills": {"off_epa": 0.14, "def_epa": -0.02, "plays_pg": 65.0, "rz_td_rate": 0.60},
            }
            sp_ratings = {"Kansas City Chiefs": 22.0, "Buffalo Bills": 19.5}
            now = dt.datetime(2026, 12, 15, 21, 0, tzinfo=dt.timezone.utc)

            res1 = se.run_shadow_eval(
                picks_latest_path=picks_latest,
                shadow_log_path=shadow_log,
                shadow_summary_path=shadow_summary,
                team_metrics=team_metrics,
                sp_ratings=sp_ratings,
                now_utc=now,
            )
            self.assertEqual(res1["rows_added"], 1)
            self.assertEqual(res1["rows_logged_total"], 1)
            self.assertTrue(res1["paper_picks_only"])
            self.assertTrue(res1["shadow_only"])
            self.assertFalse(res1["efficiency_gate"]["gate_met"])
            self.assertFalse(res1["totals_gate"]["gate_met"])

            res2 = se.run_shadow_eval(
                picks_latest_path=picks_latest,
                shadow_log_path=shadow_log,
                shadow_summary_path=shadow_summary,
                team_metrics=team_metrics,
                sp_ratings=sp_ratings,
                now_utc=now,
            )
            self.assertEqual(res2["rows_added"], 0)
            self.assertEqual(res2["rows_logged_total"], 1)

            with open(shadow_log, newline="", encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["shadow_only"], "true")
            self.assertLess(float(rows[0]["weather_delta"]), 0.0)


if __name__ == "__main__":
    unittest.main()
