import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import splash_import as si  # noqa: E402
import splash_lines as sl  # noqa: E402


NOW = dt.datetime(2026, 12, 8, 17, 0, tzinfo=dt.timezone.utc)

GAMES = [
    {
        "_id": "rec_navy_army",
        "League": "NCAAF",
        "Date": "2026-12-12",
        "Away Team": "Navy",
        "Home Team": "Army",
        "Game": "Navy @ Army",
    },
    {
        "_id": "rec_min_ne",
        "League": "NFL",
        "Date": "2026-12-10",
        "Away Team": "Minnesota Vikings",
        "Home Team": "New England Patriots",
        "Game": "Minnesota Vikings @ New England Patriots",
    },
]


def _base_dump(games, game_count):
    return {
        "schema": "signal-desk.splash-lines.v1",
        "source": "Splash Sports Lines",
        "date_code": "SPL-L-20261208-0954",
        "extracted_at_central": "2026-12-08 09:54:00 CST",
        "extracted_at_utc": "2026-12-08T15:54:00Z",
        "game_count": game_count,
        "warnings": [],
        "games": games,
    }


def _posted_game():
    return {
        "source": "Splash Sports Lines",
        "date_code": "SPL-L-20261208-0954",
        "league": "NCAAF",
        "away_team": "Navy",
        "home_team": "Army",
        "home_away_certain": True,
        "kickoff_central": "2026-12-12 14:00",
        "away_spread": -2.5,
        "home_spread": 2.5,
        "away_spread_price": 100,
        "home_spread_price": 100,
        "total": 37.5,
        "over_price": 100,
        "under_price": 100,
        "away_ml": -125,
        "home_ml": 104,
        "other_markets": [],
    }


def _unposted_game():
    return {
        "source": "Splash Sports Lines",
        "date_code": "SPL-L-20261208-0954",
        "league": "NCAAF",
        "away_team": "Prairie View A&M",
        "home_team": "South Carolina State",
        "home_away_certain": True,
        "kickoff_central": "2026-12-12 11:00",
        "away_spread": None,
        "home_spread": None,
        "away_spread_price": None,
        "home_spread_price": None,
        "total": None,
        "over_price": None,
        "under_price": None,
        "away_ml": None,
        "home_ml": None,
        "other_markets": [],
    }


class TestSplashUnpostedGames(unittest.TestCase):
    def test_plan_skips_unposted_game_and_records_it(self):
        d = _base_dump([_posted_game(), _unposted_game()], {"NCAAF": 2})
        res = si.plan(d, GAMES, [], [], NOW)
        self.assertEqual(res["expected_rows"], 1)
        self.assertEqual(res["matches"], ["rec_navy_army"])
        self.assertEqual(len(res["unposted_games"]), 1)
        self.assertEqual(res["unposted_games"][0]["away_team"], "Prairie View A&M")
        self.assertEqual(res["unposted_games"][0]["reason"], "no_posted_lines")

    def test_plan_still_rejects_partial_null_spread(self):
        partial = _unposted_game()
        partial["total"] = 45.5
        d = _base_dump([_posted_game(), partial], {"NCAAF": 2})
        with self.assertRaisesRegex(si.Rejected, "away spread"):
            si.plan(d, GAMES, [], [], NOW)

    def test_plan_rejects_dump_with_only_unposted_games(self):
        d = _base_dump([_unposted_game()], {"NCAAF": 1})
        with self.assertRaisesRegex(si.Rejected, "no games with posted lines"):
            si.plan(d, GAMES, [], [], NOW)

    def test_splash_lines_validate_and_build_rows_skip_unposted(self):
        d = _base_dump([_posted_game(), _unposted_game()], {"NCAAF": 2})
        errs, notes = sl.validate(d, GAMES, [], NOW)
        self.assertEqual(errs, [])
        self.assertTrue(any("Prairie View A&M @ South Carolina State" in n for n in notes))
        rows, unmatched, flags = sl.build_rows(d, GAMES, [], [], {})
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["record_id"], "rec_navy_army")
        self.assertEqual(unmatched, [])
        self.assertEqual(flags, [])


if __name__ == "__main__":
    unittest.main()
