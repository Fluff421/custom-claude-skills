import gzip
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import storage  # noqa: E402


class _FakeResponse:
    def __init__(self, body: bytes, content_encoding: str = ""):
        self._body = body
        self.headers = {"Content-Encoding": content_encoding} if content_encoding else {}

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class StorageEgressTests(unittest.TestCase):
    def setUp(self):
        storage.clear_cache()
        self.env = {
            "STORAGE_BACKEND": "supabase",
            "SUPABASE_URL": "http://localhost:54321",
            "SUPABASE_SERVICE_KEY": "sb_secret_test",
        }

    def tearDown(self):
        storage.clear_cache()

    def test_gzip_header_sent_and_response_decompressed(self):
        payload = [{"id": "rec1", "fields": {"Game": "A @ B", "League": "NFL"}}]
        gz_bytes = gzip.compress(json.dumps(payload).encode("utf-8"))
        seen_requests = []

        def fake_urlopen(req, timeout=60):
            seen_requests.append(req)
            return _FakeResponse(gz_bytes, content_encoding="gzip")

        with mock.patch.dict(os.environ, self.env, clear=False), \
             mock.patch.object(storage.urllib.request, "urlopen", side_effect=fake_urlopen):
            rows = storage.list_records("signal_desk_ledger")

        self.assertEqual(rows, payload)
        self.assertEqual(len(seen_requests), 1)
        req = seen_requests[0]
        self.assertEqual(req.get_header("Accept-encoding"), "gzip")
        self.assertIn("order=id.asc", req.full_url)

    def test_order_id_asc_in_request_url(self):
        calls = []

        def fake_http(url, headers, method="GET", payload=None):
            calls.append((method, url, headers))
            return json.dumps([{"id": "rec1", "fields": {"League": "NFL"}}])

        with mock.patch.dict(os.environ, self.env, clear=False), \
             mock.patch.object(storage, "_http", side_effect=fake_http):
            storage.list_records("signal_desk_ledger")

        self.assertEqual(len(calls), 1)
        self.assertIn("?select=id,fields&order=id.asc", calls[0][1])

    def test_in_process_cache_and_write_invalidation(self):
        calls = []

        def fake_http(url, headers, method="GET", payload=None):
            calls.append((method, url))
            if method == "GET":
                return json.dumps([{"id": "rec1", "fields": {"Game": "A @ B", "League": "NFL"}}])
            return ""

        with mock.patch.dict(os.environ, self.env, clear=False), \
             mock.patch.object(storage, "_http", side_effect=fake_http):
            first = storage.list_records("signal_desk_ledger")
            first[0]["fields"]["Game"] = "MUTATED"
            second = storage.list_records("signal_desk_ledger")
            self.assertEqual(second[0]["fields"]["Game"], "A @ B")
            self.assertEqual(sum(1 for m, _ in calls if m == "GET"), 1)

            storage.upsert_records("signal_desk_ledger", [{"id": "rec1", "fields": {"Game": "C @ D", "League": "NFL"}}])
            third = storage.list_records("signal_desk_ledger")
            self.assertEqual(len(third), 1)
            self.assertEqual(sum(1 for m, _ in calls if m == "GET"), 2)

            storage.patch_records("signal_desk_ledger", [{"id": "rec1", "fields": {"League": "NCAAF"}}])
            storage.list_records("signal_desk_ledger")
            self.assertEqual(sum(1 for m, _ in calls if m == "GET"), 4)

    def test_server_filters_allowlist_and_default_full_history(self):
        calls = []

        def fake_http(url, headers, method="GET", payload=None):
            calls.append(url)
            return json.dumps([])

        with mock.patch.dict(os.environ, self.env, clear=False), \
             mock.patch.object(storage, "_http", side_effect=fake_http):
            storage.list_records("signal_desk_ledger")
            storage.list_records(
                "signal_desk_ledger",
                server_filters={"id": "eq.rec1", "fields->>Date": "gte.2026-12-01"},
            )
            with self.assertRaises(ValueError):
                storage.list_records("signal_desk_ledger", server_filters={"select": "id"})

        self.assertEqual(len(calls), 2)
        self.assertTrue(calls[0].endswith("/rest/v1/signal_desk_ledger?select=id,fields&order=id.asc"))
        self.assertIn("fields->>Date=gte.2026-12-01", calls[1])
        self.assertIn("id=eq.rec1", calls[1])


if __name__ == "__main__":
    unittest.main()
