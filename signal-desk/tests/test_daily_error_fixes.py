"""Regression tests for ESPN stale-FPI warning, non-blocking injury exit, schedule health, and picks chain."""
import datetime as dt
import io
import json
import os
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import injury_pull as ip
import ops_export as ops
import producer_health as ph
from tests import test_artifact_validation as base

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).parent / "fixtures"


class DailyErrorFixes(unittest.TestCase):
    setUp, write, run_gate = base.Readiness.setUp, base.Readiness.write, base.Readiness.run_gate

    def test_espn_stale_fpi_warning_only_is_nonblocking(self):
        ops_data = json.loads((self.root / "data/ops_status.json").read_text())
        espn = next(w for w in ops_data["workflow_health"] if w["file"] == "espn-sync.yml")
        espn["runs"][0]["health"] = "warn"
        espn["runs"][0]["reasons"] = ["stale FPI warning"]
        self.write("data/ops_status.json", ops_data)

        result, report = self.run_gate()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertTrue(report["ready"])
        self.assertEqual(report["errors"], [])
        self.assertIn("fpi_stale", report["degraded"])
        self.assertEqual(report["checks"]["espn-sync.yml"]["status"], "warn")
        self.assertTrue(any("espn-sync.yml: stale FPI warning" in w for w in report["warnings"]))

    def test_espn_other_warnings_or_dry_run_still_fail_closed(self):
        for reasons, mode in (
            (["FPI missing for 2 games"], "LIVE"),
            (["stale FPI warning", "2 games unmatched"], "LIVE"),
            (["stale FPI warning"], "DRY RUN"),
        ):
            with self.subTest(reasons=reasons, mode=mode):
                self.setUp()
                ops_data = json.loads((self.root / "data/ops_status.json").read_text())
                espn = next(w for w in ops_data["workflow_health"] if w["file"] == "espn-sync.yml")
                espn["runs"][0]["health"] = "warn"
                espn["runs"][0]["reasons"] = reasons
                espn["runs"][0]["summary"]["mode"] = mode
                self.write("data/ops_status.json", ops_data)

                result, report = self.run_gate()
                self.assertEqual(result.returncode, 1)
                self.assertFalse(report["ready"])
                self.assertTrue(any("espn-sync.yml" in e for e in report["errors"]))

    def test_injury_degraded_exit_zero_preserves_degraded_health_and_log(self):
        page = (FIXTURES / "draftedge_cards.html").read_text(encoding="utf-8")
        covers = "".join(
            f'<a id="{i}"></a><section><div class="covers-CoversMatchups-teamName">{team}<br>Mascot</div></section>'
            for i, team in enumerate(("SMU", "Virginia Tech"))
        )
        date = (ip.dt.datetime.now(ip.dt.timezone.utc).date() + ip.dt.timedelta(days=1)).isoformat()
        rows = [{"id": "fixture", "fields": {
            "League": "NCAAF", "Date": date, "Grade": "Pending",
            "Home Team": "SMU", "Away Team": "Virginia Tech", "Game": "Virginia Tech @ SMU",
        }}]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = {
                "AIRTABLE_TOKEN": "fixture-token",
                "AIRTABLE_BASE_ID": "fixture-base",
                "INJURY_PULL_LIVE": "0",
                "INJURY_DEGRADED_EXIT_ZERO": "1",
                "INJURY_SNAPSHOT_PATH": str(root / "snapshot.json"),
            }
            out_buf, err_buf = io.StringIO(), io.StringIO()
            with (
                patch.dict(os.environ, env, clear=True),
                patch.object(ph, "DATA", root),
                patch.object(ip, "MIN_COVERS_TEAMS", 2),
                patch.object(ip, "MIN_DRAFTEDGE_ENTRIES", 2),
                patch.object(ip, "fetch", side_effect=lambda url: covers if url == ip.COVERS_URL else page),
                patch.object(ip, "fetch_kickoff", side_effect=RuntimeError("replacement unavailable")),
                patch.object(ip.es, "at_list", return_value=rows),
                patch.object(ip.es, "at_patch"),
                redirect_stdout(out_buf),
                redirect_stderr(err_buf),
            ):
                ip.main()
            health = json.loads((root / "producer_health/injury_pull.json").read_text())
            self.assertEqual(health["status"], "degraded")
            self.assertIn("source updated-at", health["errors"][0])
            combined_log = out_buf.getvalue() + "\n" + err_buf.getvalue()
            info = ops.parse_log(combined_log)
            state, reasons = ops.judge("NCAAF Injury Pull", "success", info)
            self.assertEqual(state, "degraded")
            self.assertIn("required injury source unavailable or invalid", reasons)

    def test_schedule_health_counts_successful_dispatch_but_not_failed_dispatch_or_pr(self):
        now = dt.datetime(2026, 12, 14, 17, 0, tzinfo=dt.timezone.utc)
        runs = [
            {"event": "pull_request", "conclusion": "success", "created_at": "2026-12-14T16:50:00Z"},
            {"event": "workflow_dispatch", "conclusion": "failure", "created_at": "2026-12-14T16:30:00Z"},
            {"event": "workflow_dispatch", "conclusion": "success", "created_at": "2026-12-14T15:27:00Z"},
            {"event": "schedule", "conclusion": "success", "created_at": "2026-12-14T01:12:00Z"},
        ]
        with patch.object(ops, "gh_json", return_value={"workflow_runs": runs}):
            result = ops.schedule_health("example/repo", "test-token", now)
        espn = next(r for r in result if r["file"] == "espn-sync.yml")
        self.assertEqual(espn["status"], "ok")
        self.assertEqual(espn["last_scheduled_run_utc"], "2026-12-14T15:27:00Z")

        # Only a failed dispatch and an old schedule run -> must still report missed.
        stalled = [runs[0], runs[1], runs[3]]
        with patch.object(ops, "gh_json", return_value={"workflow_runs": stalled}):
            result2 = ops.schedule_health("example/repo", "test-token", now)
        espn2 = next(r for r in result2 if r["file"] == "espn-sync.yml")
        self.assertEqual(espn2["status"], "missed")
        self.assertEqual(espn2["last_scheduled_run_utc"], "2026-12-14T01:12:00Z")

    def test_workflow_wiring_for_picks_chain_and_injury_exit(self):
        picks_wf = (REPO_ROOT / ".github/workflows/picks.yml").read_text(encoding="utf-8")
        self.assertIn('"ESPN Sync (Signal Desk)"', picks_wf)
        injury_wf = (REPO_ROOT / ".github/workflows/injury-pull.yml").read_text(encoding="utf-8")
        self.assertIn('INJURY_DEGRADED_EXIT_ZERO: "1"', injury_wf)


if __name__ == "__main__":
    unittest.main()
