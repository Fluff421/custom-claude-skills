import json
import os
import sys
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

    def test_extract_tables_from_snapshot(self):
        snap = {
            "ledger": [{"id": "recA", "fields": {"Game": "X @ Y", "League": "NCAAF"}}],
            "model_parameters": {"NFL": {"sigma": 13.5}},
            "calibration_log": [{"id": "cal1", "fields": {"Bucket": "0.6"}}],
        }
        tables = mig.extract_tables(snap)
        self.assertEqual(len(tables["signal_desk_ledger"]), 1)
        self.assertEqual(len(tables["model_parameters"]), 1)
        self.assertEqual(tables["model_parameters"][0]["fields"]["League"], "NFL")
        self.assertEqual(len(tables["calibration_log"]), 1)


if __name__ == "__main__":
    unittest.main()
