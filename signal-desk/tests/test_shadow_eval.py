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

    def test_fetch_nflverse_parses_legacy_csv(self):
        csv_text = (
            "team,passing_epa,rushing_epa,def_epa,plays\n"
            "KC,0.22,0.08,-0.05,65\n"
            "KC,0.18,0.12,-0.03,63\n"
        )
        metrics = se.fetch_nflverse_team_metrics(2026, fetch_text=lambda _u: csv_text)
        self.assertIn("KC", metrics)
        self.assertIn("Kansas City Chiefs", metrics)
        self.assertEqual(metrics["KC"]["plays_pg"], 64.0)
        self.assertAlmostEqual(metrics["KC"]["def_epa"], -0.04, places=4)

    def test_fetch_nflverse_parses_weekly_play_schema_and_maps_rams(self):
        csv_text = (
            "season,week,team,opponent_team,attempts,carries,sacks_suffered,passing_epa,rushing_epa\n"
            "2026,1,LA,KC,30,28,2,10.0,2.0\n"
            "2026,1,KC,LA,35,24,1,12.0,-3.0\n"
        )
        metrics = se.fetch_nflverse_team_metrics(2026, fetch_text=lambda _u: csv_text)
        # LA: 60 plays, off_epa = 12/60 = +0.20, def_epa allowed (from KC) = 9/60 = +0.15
        self.assertIn("Los Angeles Rams", metrics)
        la = metrics["Los Angeles Rams"]
        self.assertEqual(la["plays_pg"], 60.0)
        self.assertAlmostEqual(la["off_epa"], 0.20, places=4)
        self.assertAlmostEqual(la["def_epa"], 0.15, places=4)
        # KC: 60 plays, off_epa = 9/60 = +0.15, def_epa allowed (from LA) = 12/60 = +0.20
        kc = metrics["Kansas City Chiefs"]
        self.assertAlmostEqual(kc["off_epa"], 0.15, places=4)
        self.assertAlmostEqual(kc["def_epa"], 0.20, places=4)

    def test_parse_espn_team_stats_handles_nfl_and_ncaaf_zero_rz(self):
        nfl_payload = {
            "results": {
                "stats": {
                    "categories": [
                        {"name": "general", "stats": [{"name": "gamesPlayed", "value": 10.0}]},
                        {"name": "rushing", "stats": [{"name": "totalOffensivePlays", "value": 650.0}]},
                        {"name": "miscellaneous", "stats": [{"name": "redzoneTouchdownPct", "value": 62.5}]},
                    ]
                }
            }
        }
        nfl = se.parse_espn_team_stats(nfl_payload)
        self.assertEqual(nfl["plays_pg"], 65.0)
        self.assertAlmostEqual(nfl["rz_td_rate"], 0.625, places=4)

        ncaaf_payload = {
            "results": {
                "stats": {
                    "categories": [
                        {"name": "general", "stats": [{"name": "gamesPlayed", "value": 12.0}]},
                        {"name": "rushing", "stats": [{"name": "totalOffensivePlays", "value": 792.0}]},
                        {"name": "miscellaneous", "stats": [{"name": "redzoneTouchdownPct", "value": 0.0}]},
                    ]
                }
            }
        }
        ncaaf = se.parse_espn_team_stats(ncaaf_payload)
        self.assertEqual(ncaaf["plays_pg"], 66.0)
        # ESPN emits 0.0 when NCAAF RZ TD% is not published; must be treated as unavailable.
        self.assertIsNone(ncaaf["rz_td_rate"])

    def test_fetch_espn_team_metrics_filters_and_fails_gracefully(self):
        def failing(_url):
            raise RuntimeError("offline")

        self.assertEqual(se.fetch_espn_team_metrics("NCAAF", ["Alabama"], fetch_json=failing), {})

        teams_list = {
            "sports": [{
                "leagues": [{
                    "teams": [
                        {"team": {"id": "333", "displayName": "Alabama Crimson Tide", "location": "Alabama", "abbreviation": "ALA"}},
                        {"team": {"id": "2132", "displayName": "Cincinnati Bearcats", "location": "Cincinnati", "abbreviation": "CIN"}},
                    ]
                }]
            }]
        }
        calls = []

        def fake_json(url):
            calls.append(url)
            if "/teams?" in url:
                return teams_list
            if "/333/statistics" in url:
                return {"results": {"stats": {"categories": [
                    {"stats": [{"name": "gamesPlayed", "value": 12.0}, {"name": "totalOffensivePlays", "value": 816.0}]}
                ]}}}
            raise RuntimeError("missing stats")

        res = se.fetch_espn_team_metrics("NCAAF", ["Alabama", "Cincinnati"], fetch_json=fake_json)
        self.assertIn("Alabama", res)
        self.assertEqual(res["Alabama"]["plays_pg"], 68.0)
        self.assertNotIn("Cincinnati", res)
        self.assertIn("groups=80&limit=1000", calls[0])

    def test_run_shadow_eval_wired_sources_and_legacy_header_migration(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            picks_latest = root / "picks_latest.json"
            shadow_log = root / "shadow_log.csv"
            shadow_summary = root / "shadow_summary.json"

            # Seed an existing legacy 19-column header row to verify clean header migration.
            legacy_fields = se.SHADOW_FIELDS[:-2]
            with open(shadow_log, "w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=legacy_fields)
                w.writeheader()
                w.writerow({
                    "logged_at_utc": "2026-12-15T20:00:00+00:00",
                    "game_id": "rec_old",
                    "date": "2026-12-15",
                    "league": "NCAAF",
                    "game": "Old Away @ Old Home",
                    "fpi_margin": "3.0",
                    "epa_margin": "",
                    "sp_margin": "",
                    "shadow_margin": "3.0",
                    "delta_vs_fpi": "0.0",
                    "home_margin_line": "2.5",
                    "base_total": "50.0",
                    "pace_delta": "0.0",
                    "redzone_delta": "0.0",
                    "weather_delta": "0.0",
                    "shadow_total": "50.0",
                    "total_delta": "0.0",
                    "market_total": "49.5",
                    "shadow_only": "true",
                })

            picks_latest.write_text(json.dumps({
                "games": [
                    {
                        "game_id": "rec_nfl1",
                        "date": "2026-12-20",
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

            nflverse_csv = (
                "season,week,team,opponent_team,attempts,carries,sacks_suffered,passing_epa,rushing_epa\n"
                "2026,1,KC,BUF,38,28,2,14.0,4.0\n"
                "2026,1,BUF,KC,36,26,2,8.0,2.0\n"
            )
            espn_teams = {"sports": [{"leagues": [{"teams": [
                {"team": {"id": "12", "displayName": "Kansas City Chiefs", "abbreviation": "KC"}},
                {"team": {"id": "2", "displayName": "Buffalo Bills", "abbreviation": "BUF"}},
            ]}]}]}

            def fake_json(url):
                if "/teams?" in url:
                    return espn_teams
                if "/12/statistics" in url:
                    return {"results": {"stats": {"categories": [
                        {"stats": [
                            {"name": "gamesPlayed", "value": 10.0},
                            {"name": "totalOffensivePlays", "value": 680.0},
                            {"name": "redzoneTouchdownPct", "value": 66.0},
                        ]}
                    ]}}}
                return {"results": {"stats": {"categories": [
                    {"stats": [
                        {"name": "gamesPlayed", "value": 10.0},
                        {"name": "totalOffensivePlays", "value": 660.0},
                        {"name": "redzoneTouchdownPct", "value": 60.0},
                    ]}
                ]}}}

            now = dt.datetime(2026, 12, 17, 21, 0, tzinfo=dt.timezone.utc)
            res = se.run_shadow_eval(
                picks_latest_path=picks_latest,
                shadow_log_path=shadow_log,
                shadow_summary_path=shadow_summary,
                now_utc=now,
                fetch_text=lambda _u: nflverse_csv,
                fetch_json=fake_json,
            )
            self.assertEqual(res["rows_added"], 1)
            self.assertEqual(res["rows_logged_total"], 2)
            self.assertTrue(res["paper_picks_only"])
            self.assertTrue(res["shadow_only"])
            self.assertEqual(res["sources"]["nflverse_epa"]["status"], "ok")
            self.assertEqual(res["sources"]["espn_team_stats_nfl"]["status"], "ok")
            self.assertEqual(res["sources"]["ncaaf_sp_plus"]["status"], "unavailable_no_public_no_key_feed")
            self.assertEqual(res["signal_coverage"]["epa_margin_populated"], 1)
            self.assertEqual(res["signal_coverage"]["delta_vs_fpi_nonzero"], 1)
            self.assertEqual(res["signal_coverage"]["pace_delta_nonzero"], 1)
            self.assertEqual(res["signal_coverage"]["redzone_delta_nonzero"], 1)
            self.assertFalse(res["efficiency_gate"]["gate_met"])
            self.assertFalse(res["totals_gate"]["gate_met"])

            # Re-run deduplicates cleanly.
            res2 = se.run_shadow_eval(
                picks_latest_path=picks_latest,
                shadow_log_path=shadow_log,
                shadow_summary_path=shadow_summary,
                now_utc=now,
                fetch_text=lambda _u: nflverse_csv,
                fetch_json=fake_json,
            )
            self.assertEqual(res2["rows_added"], 0)
            self.assertEqual(res2["rows_logged_total"], 2)

            with open(shadow_log, newline="", encoding="utf-8") as fh:
                reader = csv.DictReader(fh)
                self.assertEqual(reader.fieldnames, se.SHADOW_FIELDS)
                rows = list(reader)
            self.assertEqual(len(rows), 2)
            nfl_row = rows[1]
            self.assertEqual(nfl_row["efficiency_source"], "fpi+nflverse_epa")
            self.assertEqual(nfl_row["totals_source"], "espn_or_nflverse_pace+espn_rz+weather")
            self.assertNotEqual(nfl_row["epa_margin"], "")
            self.assertLess(float(nfl_row["weather_delta"]), 0.0)


    def test_backfills_pending_rows_and_preserves_graded_and_frozen_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            picks_latest = root / "picks_latest.json"
            shadow_log = root / "shadow_log.csv"
            shadow_summary = root / "shadow_summary.json"

            # Seed 3 existing rows: 1 pending unpopulated, 1 graded unpopulated, 1 frozen unpopulated.
            with open(shadow_log, "w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=se.SHADOW_FIELDS)
                w.writeheader()
                for gid, gdate, label in [
                    ("rec_pending", "2026-12-20", "Buffalo Bills @ Kansas City Chiefs"),
                    ("rec_graded", "2026-12-16", "Buffalo Bills @ Kansas City Chiefs"),
                    ("rec_frozen", "2026-12-19", "Buffalo Bills @ Kansas City Chiefs"),
                ]:
                    w.writerow({
                        "logged_at_utc": "2026-12-15T20:00:00+00:00",
                        "game_id": gid,
                        "date": gdate,
                        "league": "NFL",
                        "game": label,
                        "fpi_margin": "4.0",
                        "epa_margin": "",
                        "sp_margin": "",
                        "shadow_margin": "4.0",
                        "delta_vs_fpi": "0.0",
                        "home_margin_line": "-3.0",
                        "base_total": "49.5",
                        "pace_delta": "0.0",
                        "redzone_delta": "0.0",
                        "weather_delta": "0.0",
                        "shadow_total": "49.5",
                        "total_delta": "0.0",
                        "market_total": "48.5",
                        "shadow_only": "true",
                        "efficiency_source": "",
                        "totals_source": "",
                    })

            picks_latest.write_text(json.dumps({
                "games": [
                    {
                        "game_id": "rec_pending",
                        "date": "2026-12-20",
                        "league": "NFL",
                        "game": "Buffalo Bills @ Kansas City Chiefs",
                        "frozen": False,
                        "model_margin": 4.0,
                        "line": -3.0,
                        "proj_total": 49.5,
                        "total_line": 48.5,
                        "factors": ["weather: 30F, wind 16mph, precip 50% | open-meteo"],
                    },
                    {
                        "game_id": "rec_graded",
                        "date": "2026-12-16",
                        "league": "NFL",
                        "game": "Buffalo Bills @ Kansas City Chiefs",
                        "frozen": False,
                        "model_margin": 4.0,
                        "line": -3.0,
                        "proj_total": 49.5,
                        "total_line": 48.5,
                        "factors": [],
                    },
                    {
                        "game_id": "rec_frozen",
                        "date": "2026-12-19",
                        "league": "NFL",
                        "game": "Buffalo Bills @ Kansas City Chiefs",
                        "frozen": True,
                        "model_margin": 4.0,
                        "line": -3.0,
                        "proj_total": 49.5,
                        "total_line": 48.5,
                        "factors": [],
                    },
                ]
            }), encoding="utf-8")

            nflverse_csv = (
                "season,week,team,opponent_team,attempts,carries,sacks_suffered,passing_epa,rushing_epa\n"
                "2026,1,KC,BUF,38,28,2,14.0,4.0\n"
                "2026,1,BUF,KC,36,26,2,8.0,2.0\n"
            )
            espn_teams = {"sports": [{"leagues": [{"teams": [
                {"team": {"id": "12", "displayName": "Kansas City Chiefs", "abbreviation": "KC"}},
                {"team": {"id": "2", "displayName": "Buffalo Bills", "abbreviation": "BUF"}},
            ]}]}]}

            def fake_json(url):
                if "/teams?" in url:
                    return espn_teams
                if "/12/statistics" in url:
                    return {"results": {"stats": {"categories": [
                        {"stats": [
                            {"name": "gamesPlayed", "value": 10.0},
                            {"name": "totalOffensivePlays", "value": 680.0},
                            {"name": "redzoneTouchdownPct", "value": 66.0},
                        ]}
                    ]}}}
                return {"results": {"stats": {"categories": [
                    {"stats": [
                        {"name": "gamesPlayed", "value": 10.0},
                        {"name": "totalOffensivePlays", "value": 660.0},
                        {"name": "redzoneTouchdownPct", "value": 60.0},
                    ]}
                ]}}}

            now = dt.datetime(2026, 12, 18, 20, 0, tzinfo=dt.timezone.utc)
            res = se.run_shadow_eval(
                picks_latest_path=picks_latest,
                shadow_log_path=shadow_log,
                shadow_summary_path=shadow_summary,
                graded_outcomes=[{"game_id": "rec_graded", "date": "2026-12-16", "actual_home_margin": 3.0}],
                now_utc=now,
                fetch_text=lambda _u: nflverse_csv,
                fetch_json=fake_json,
            )
            self.assertEqual(res["rows_added"], 0)
            self.assertEqual(res["rows_updated"], 1)
            self.assertEqual(res["rows_logged_total"], 3)

            with open(shadow_log, newline="", encoding="utf-8") as fh:
                by_id = {r["game_id"]: r for r in csv.DictReader(fh)}

            # Pending row was refreshed with live EPA, pace, red-zone, weather, and source labels.
            self.assertNotEqual(by_id["rec_pending"]["epa_margin"], "")
            self.assertEqual(by_id["rec_pending"]["efficiency_source"], "fpi+nflverse_epa")
            self.assertEqual(by_id["rec_pending"]["totals_source"], "espn_or_nflverse_pace+espn_rz+weather")
            self.assertNotEqual(float(by_id["rec_pending"]["pace_delta"]), 0.0)
            self.assertNotEqual(float(by_id["rec_pending"]["redzone_delta"]), 0.0)
            self.assertLess(float(by_id["rec_pending"]["weather_delta"]), 0.0)

            # Graded and frozen rows stayed immutable.
            self.assertEqual(by_id["rec_graded"]["epa_margin"], "")
            self.assertEqual(by_id["rec_graded"]["efficiency_source"], "")
            self.assertEqual(by_id["rec_frozen"]["epa_margin"], "")
            self.assertEqual(by_id["rec_frozen"]["efficiency_source"], "")

            # Re-run is idempotent: 0 added, 0 updated.
            res2 = se.run_shadow_eval(
                picks_latest_path=picks_latest,
                shadow_log_path=shadow_log,
                shadow_summary_path=shadow_summary,
                graded_outcomes=[{"game_id": "rec_graded", "date": "2026-12-16", "actual_home_margin": 3.0}],
                now_utc=now,
                fetch_text=lambda _u: nflverse_csv,
                fetch_json=fake_json,
            )
            self.assertEqual(res2["rows_added"], 0)
            self.assertEqual(res2["rows_updated"], 0)

    def test_load_graded_keys_reads_plural_game_ids_and_splits_combos(self):
        with tempfile.TemporaryDirectory() as tmp:
            picks_log = pathlib.Path(tmp) / "picks_log.csv"
            with open(picks_log, "w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=["game_ids", "date", "result"])
                writer.writeheader()
                writer.writerow({"game_ids": "g1", "date": "2026-12-20", "result": "win"})
                writer.writerow({"game_ids": "g2+g3", "date": "2026-12-20", "result": "loss"})
                writer.writerow({"game_ids": "g4", "date": "2026-12-20", "result": ""})
            keys = se._load_graded_keys(None, picks_log_path=picks_log)
            self.assertEqual(
                keys,
                {
                    ("g1", "2026-12-20"),
                    ("g2", "2026-12-20"),
                    ("g3", "2026-12-20"),
                },
            )

    def test_attach_graded_outcomes_populates_shadow_gates_without_mutating_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = pathlib.Path(tmp)
            picks_latest = base / "picks_latest.json"
            shadow_log = base / "shadow_log.csv"
            shadow_summary = base / "shadow_summary.json"
            graded_picks = base / "graded_picks.csv"

            picks_latest.write_text(json.dumps({"games": []}), encoding="utf-8")

            row = {f: "" for f in se.SHADOW_FIELDS}
            row.update({
                "logged_at_utc": "2026-12-19T12:00:00+00:00",
                "game_id": "g100",
                "date": "2026-12-19",
                "league": "NFL",
                "game": "Away @ Home",
                "fpi_margin": "3.0",
                "shadow_margin": "4.5",
                "home_margin_line": "2.5",
                "base_total": "45.0",
                "shadow_total": "47.0",
                "market_total": "44.5",
                "shadow_only": "true",
            })
            with open(shadow_log, "w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=se.SHADOW_FIELDS)
                writer.writeheader()
                writer.writerow(row)

            with open(graded_picks, "w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(
                    fh,
                    fieldnames=["Date", "League", "Game", "Home Score", "Away Score"],
                )
                writer.writeheader()
                writer.writerow({
                    "Date": "2026-12-19",
                    "League": "NFL",
                    "Game": "Away @ Home",
                    "Home Score": "27",
                    "Away Score": "20",
                })

            res = se.run_shadow_eval(
                picks_latest_path=picks_latest,
                shadow_log_path=shadow_log,
                shadow_summary_path=shadow_summary,
                graded_picks_path=graded_picks,
                team_metrics={},
                sp_ratings={},
            )
            self.assertEqual(res["efficiency_gate"]["n"], 1)
            self.assertEqual(res["totals_gate"]["n"], 1)

            with open(shadow_log, newline="", encoding="utf-8") as fh:
                reader = csv.DictReader(fh)
                self.assertEqual(reader.fieldnames, se.SHADOW_FIELDS)
                logged_rows = list(reader)
            self.assertEqual(len(logged_rows), 1)
            self.assertNotIn("actual_home_margin", logged_rows[0])
            self.assertNotIn("actual_total", logged_rows[0])

    def test_resolve_nfl_season_handles_new_year_rollover(self):
        self.assertEqual(se.resolve_nfl_season(dt.datetime(2026, 12, 31, 23, 59, tzinfo=dt.timezone.utc)), 2026)
        self.assertEqual(se.resolve_nfl_season(dt.datetime(2027, 1, 1, 12, 0, tzinfo=dt.timezone.utc)), 2026)
        self.assertEqual(se.resolve_nfl_season(dt.datetime(2027, 2, 14, 12, 0, tzinfo=dt.timezone.utc)), 2026)
        self.assertEqual(se.resolve_nfl_season(dt.datetime(2027, 8, 1, 0, 0, tzinfo=dt.timezone.utc)), 2027)

    def test_run_shadow_eval_uses_prior_season_on_jan_1(self):
        seen_urls = []
        fake = lambda url: (seen_urls.append(url), "season,week,team,opponent_team,attempts,carries,sacks_suffered,passing_epa,rushing_epa\n")[1]
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp); picks = p / "picks_latest.json"; picks.write_text(json.dumps({"games": []}), encoding="utf-8")
            summary = se.run_shadow_eval(picks_latest_path=picks, shadow_log_path=p / "shadow_log.csv", shadow_summary_path=p / "shadow_summary.json", now_utc=dt.datetime(2027, 1, 1, 19, 0, tzinfo=dt.timezone.utc), fetch_text=fake, fetch_json=lambda _url: {}, graded_picks_path=None)
            self.assertTrue(any("stats_team_week_2026.csv" in u for u in seen_urls)); self.assertFalse(any("stats_team_week_2027.csv" in u for u in seen_urls)); self.assertEqual(summary["sources"]["nflverse_epa"]["season"], 2026)

if __name__ == "__main__":
    unittest.main()
