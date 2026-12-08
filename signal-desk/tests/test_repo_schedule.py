import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import repo_schedule as rs  # noqa: E402

def make_row(old_binding):
    league, date_central, away, home = "NFL", "2026-12-07", "Bills", "Chiefs"
    rid = rs.RepositorySchedule.identity(league, date_central, away, home)
    return {
        "reference_id": rid,
        "league": league,
        "date_central": date_central,
        "away_team": away,
        "home_team": home,
        "kickoff_central": "2026-12-07T18:00:00-06:00",
        "early_home_margin": -2.5,
        "early_total": 48.5,
        "first_source": {"date_code": "2026-12-03"},
        "captures": [{"date_code": "2026-12-03", "extracted_at_utc": "2026-12-03T12:00:00Z"}],
        "ledger_record_id": old_binding,
    }


def stub_matcher(g, candidates):
    if candidates:
        return candidates[0]
    raise ValueError("matches 0 Ledger rows; no rows created")

class RepoScheduleRebindTests(unittest.TestCase):
    def test_legacy_airtable_rebinds_to_supabase_in_resolve_and_games(self):
        state = {"schema": rs.SCHEMA, "games": [make_row("recLegacyAirtable123")]}
        ledger = [{"_id": "sb_nfl_20261207_bills_chiefs", "League": "NFL", "Date": "2026-12-07",
                   "Away Team": "Buffalo Bills", "Home Team": "Kansas City Chiefs"}]

        sched_games = rs.RepositorySchedule(state, ledger, stub_matcher)
        out = sched_games.games()
        self.assertEqual(sched_games.state["games"][0]["ledger_record_id"], "sb_nfl_20261207_bills_chiefs")
        repo_view = next(f for f in out if f["_id"].startswith(rs.PREFIX))
        self.assertEqual(repo_view["_ledger_record_id"], "sb_nfl_20261207_bills_chiefs")

        sched_resolve = rs.RepositorySchedule(state, ledger, stub_matcher)
        g = {"league": "NFL", "kickoff_central": "2026-12-07T18:00:00-06:00",
             "away_team": "Bills", "home_team": "Chiefs", "home_away_certain": True}
        res = sched_resolve.resolve(g)
        self.assertEqual(sched_resolve.state["games"][0]["ledger_record_id"], "sb_nfl_20261207_bills_chiefs")
        self.assertEqual(res["_ledger_record_id"], "sb_nfl_20261207_bills_chiefs")

    def test_same_backend_conflict_raises_in_resolve_and_games(self):
        g = {"league": "NFL", "kickoff_central": "2026-12-07T18:00:00-06:00",
             "away_team": "Bills", "home_team": "Chiefs", "home_away_certain": True}
        for old_id, new_id in (("recOldAirtable1", "recNewAirtable2"), ("sb_old_1", "sb_new_2")):
            state = {"schema": rs.SCHEMA, "games": [make_row(old_id)]}
            ledger = [{"_id": new_id, "League": "NFL", "Date": "2026-12-07",
                       "Away Team": "Bills", "Home Team": "Chiefs"}]
            with self.assertRaisesRegex(ValueError, "conflicting Ledger binding"):
                rs.RepositorySchedule(state, ledger, stub_matcher).games()
            with self.assertRaisesRegex(ValueError, "conflicting Ledger binding"):
                rs.RepositorySchedule(state, ledger, stub_matcher).resolve(g)


if __name__ == "__main__":
    unittest.main()
  
