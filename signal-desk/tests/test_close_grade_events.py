from pathlib import Path
import sys
import unittest
import os
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import close_grade as cg


def event(eid, away, home, date="2026-11-11T00:00Z"):
    team = lambda loc, name: {"location": loc, "displayName": f"{loc} {name}", "shortDisplayName": loc, "name": name}
    return {"id": eid, "date": date, "competitions": [{"competitors": [
        {"homeAway": "home", "team": team(*home)}, {"homeAway": "away", "team": team(*away)}]}]}


def row(**fields):
    base = {"Date": "2026-11-10", "Home Team": "Miami (OH)", "Away Team": "Ohio"}
    return {"id": "recOrphan", "fields": {**base, **fields}}


EVENTS = [event("401866460", ("Ohio", "Bobcats"), ("Miami (OH)", "RedHawks")),
          event("401866459", ("Kent State", "Golden Flashes"), ("Bowling Green", "Falcons"))]


class ResolveEvent(unittest.TestCase):
    def by_event(self, events=EVENTS):
        return {e["id"]: e for e in events}

    def test_known_event_id_is_used_without_recovery(self):
        ev, recovered = cg.resolve_event(row(**{"ESPN Event ID": "401866460"}), self.by_event(), EVENTS)
        self.assertEqual((ev["id"], recovered), ("401866460", False))

    def test_known_event_id_absent_from_scoreboard_is_not_rematched(self):
        ev, recovered = cg.resolve_event(row(**{"ESPN Event ID": "999"}), self.by_event(), EVENTS)
        self.assertEqual((ev, recovered), (None, False))

    def test_missing_event_id_recovers_unique_team_and_central_date_match(self):
        # 00:00Z on Nov 11 is the evening of Nov 10 in Central time.
        ev, recovered = cg.resolve_event(row(), self.by_event(), EVENTS)
        self.assertEqual((ev["id"], recovered), ("401866460", True))

    def test_wrong_date_or_swapped_sides_do_not_match(self):
        self.assertEqual(cg.resolve_event(row(Date="2026-11-12"), self.by_event(), EVENTS), (None, False))
        swapped = row(**{"Home Team": "Ohio", "Away Team": "Miami (OH)"})
        self.assertEqual(cg.resolve_event(swapped, self.by_event(), EVENTS), (None, False))

    def test_ambiguous_matches_stay_unresolved(self):
        twice = EVENTS + [event("401866999", ("Ohio", "Bobcats"), ("Miami (OH)", "RedHawks"), "2026-11-10T23:00Z")]
        self.assertEqual(cg.resolve_event(row(), self.by_event(twice), twice), (None, False))

    def test_patches_for_one_record_are_merged(self):
        merged = cg.merge_patches([{"id": "a", "fields": {"ESPN Event ID": "1"}},
                                   {"id": "b", "fields": {"x": 1}},
                                   {"id": "a", "fields": {"Home Score": 34}}])
        self.assertEqual(merged, [{"id": "a", "fields": {"ESPN Event ID": "1", "Home Score": 34}},
                                  {"id": "b", "fields": {"x": 1}}])

class FinalizedRowMissingEvent(unittest.TestCase):
    def test_is_finalized_row(self):
        self.assertTrue(cg.is_finalized_row({"Closing Spread (Home)": -2.5, "Home Score": 0, "Grade": "Win"}))
        self.assertFalse(cg.is_finalized_row({"Home Score": 17, "Grade": "Win"}))
        self.assertFalse(cg.is_finalized_row({"Closing Spread (Home)": -2.5, "Grade": "Win"}))
        self.assertFalse(cg.is_finalized_row({"Closing Spread (Home)": -2.5, "Home Score": 17, "Grade": None}))
    def _run_main(self, rows):
        env = {k: v for k, v in os.environ.items() if k != "GITHUB_STEP_SUMMARY"}
        with (
            mock.patch.dict(os.environ, env, clear=True),
            mock.patch.object(cg.storage, "backend", "supabase"),
            mock.patch.object(cg, "at_list_all", return_value=rows),
            mock.patch.object(cg.es, "espn_events", return_value=[]),
            mock.patch.object(cg.producer_health, "finish") as mock_finish,
        ):
            cg.main()
        return mock_finish
        def test_main_skips_missing_event_for_finalized_row(self):
            mock_finish = self._run_main([{"id": "recDone", "fields": {"League": "NCAAF", "Date": "2026-12-12", "Closing Spread (Home)": -2.5, "Home Score": 17, "Grade": "Win"}}])
            mock_finish.assert_called_once_with("close_grade", [], no_games=False)
        def test_main_fails_on_missing_event_for_ungraded_row(self):
            mock_finish = self._run_main([{"id": "recPending", "fields": {"League": "NCAAF", "Date": "2026-12-12", "Grade": None}}])
            mock_finish.assert_called_once_with("close_grade", ["NCAAF: missing event for recPending"], no_games=False)
            
if __name__ == "__main__":
    unittest.main()
