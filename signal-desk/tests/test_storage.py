import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import migrate_to_supabase as mig  # noqa: E402
import storage  # noqa: E402


class StorageTests(unittest.TestCase):
    def test_table_name_mapping(self):
        self.assertEqual(storage.table_name("tbl3tFHFhvyNMpksE"), "signal_desk_ledger")
        self.assertEqual(storage.table_name("tblTqY4CnU08ce1s9"), "model_parameters")
        self.assertEqual(storage.table_name("tblN7NyoPdOve792d"), "calibration_log")
        self.assertEqual(storage.table_name("signal_desk_ledger"), "signal_desk_ledger")

    def test_supabase_patch_merges_existing_fields(self):
        env = {
            "STORAGE_BACKEND": "supabase",
            "SUPABASE_URL": "https://example.supabase.co",
            "SUPABASE_SERVICE_KEY": "sb_secret_test",
        }
        calls = []

        def fake_http(url, headers, method="GET", payload=None):
            calls.append((method, url, payload))
            if method == "GET":
                return json.dumps([{"id": "rec1", "fields": {"Game": "A @ B", "League": "NFL"}}])
            return ""

        with mock.patch.dict(os.environ, env, clear=False), mock.patch.object(storage, "_http", side_effect=fake_http):
            storage.patch_records("tbl3tFHFhvyNMpksE", [{"id": "rec1", "fields": {"ESPN Spread (Home)": -3.5}}])

        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0][0], "GET")
        self.assertEqual(calls[1][0], "POST")
        pushed = calls[1][2][0]
        self.assertEqual(pushed["id"], "rec1")
        self.assertEqual(pushed["league"], "NFL")
        self.assertEqual(pushed["fields"]["Game"], "A @ B")
        self.assertEqual(pushed["fields"]["ESPN Spread (Home)"], -3.5)

    def test_extract_graded_csv_and_learning_params(self):
        with tempfile.TemporaryDirectory() as td:
            csv_p = Path(td) / "graded_picks.csv"
            csv_p.write_text("Date,League,Game,Grade,Edge\n2026-11-01,NFL,KC @ BUF,Win,2.5\n", encoding="utf-8")
            rows = mig.extract_graded_csv(csv_p)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["fields"]["League"], "NFL")
            self.assertEqual(rows[0]["fields"]["Edge"], 2.5)
            self.assertEqual(rows[0]["fields"]["Record Type"], "Game")

            json_p = Path(td) / "learning_params.json"
            json_p.write_text(json.dumps({"sigma": {"NFL": {"sigma": 12.38}, "NCAAF": {"sigma": 15.01}}}), encoding="utf-8")
            params = mig.extract_learning_params(json_p)
            self.assertEqual(len(params), 2)
            self.assertEqual(params[0]["id"], "params_NCAAF")
            self.assertEqual(params[1]["id"], "params_NFL")


if __name__ == "__main__":
    unittest.main()
