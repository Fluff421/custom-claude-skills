#!/usr/bin/env python3
"""One-time idempotent backfill from repo snapshot.json into Supabase.

Dry-run by default (set MIGRATE_LIVE=1 to write). Requires SUPABASE_URL and
SUPABASE_SERVICE_KEY when MIGRATE_LIVE=1.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import storage

SNAPSHOT_PATH = Path(__file__).resolve().parent / "data" / "snapshot.json"


def _normalize_records(raw, prefix: str) -> list[dict]:
    out: list[dict] = []
    if isinstance(raw, list):
        for idx, item in enumerate(raw):
            if isinstance(item, dict) and "fields" in item:
                out.append({"id": str(item.get("id") or f"{prefix}_{idx}"), "fields": dict(item["fields"])})
            elif isinstance(item, dict):
                rid = str(item.get("id") or item.get("record_id") or f"{prefix}_{idx}")
                fields = {k: v for k, v in item.items() if k not in ("id", "record_id")}
                out.append({"id": rid, "fields": fields})
    elif isinstance(raw, dict):
        for k, v in raw.items():
            if isinstance(v, dict):
                fields = dict(v.get("fields")) if "fields" in v and isinstance(v["fields"], dict) else dict(v)
                fields.setdefault("League", k)
                out.append({"id": str(v.get("id") or f"{prefix}_{k}"), "fields": fields})
    return out


def extract_tables(snapshot: dict) -> dict[str, list[dict]]:
    ledger_raw = (
        snapshot.get("ledger")
        or snapshot.get("games")
        or snapshot.get("records")
        or []
    )
    params_raw = (
        snapshot.get("model_parameters")
        or snapshot.get("params")
        or snapshot.get("parameters")
        or []
    )
    cal_raw = (
        snapshot.get("calibration_log")
        or snapshot.get("calibration")
        or []
    )
    return {
        "signal_desk_ledger": _normalize_records(ledger_raw, "ledger"),
        "model_parameters": _normalize_records(params_raw, "params"),
        "calibration_log": _normalize_records(cal_raw, "cal"),
    }


def main() -> None:
    if not SNAPSHOT_PATH.exists():
        raise SystemExit(f"ERROR: Snapshot file not found at {SNAPSHOT_PATH}")
    snapshot = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    tables = extract_tables(snapshot)
    live = os.environ.get("MIGRATE_LIVE", "0").strip() == "1"
    mode = "LIVE" if live else "DRY RUN"

    lines = [f"Mode: {mode}", f"Source: {SNAPSHOT_PATH.name}"]
    os.environ["STORAGE_BACKEND"] = "supabase"

    for tbl, recs in tables.items():
        if live and recs:
            written = storage.upsert_records(tbl, recs)
            verified = len(storage.list_records(tbl))
            lines.append(f"{tbl}: upserted {written} rows (Supabase total: {verified})")
        else:
            lines.append(f"{tbl}: {len(recs)} rows ready")

    print("\n".join(lines))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write("## Supabase Backfill\n\n" + "\n".join(f"- {x}" for x in lines) + "\n")


if __name__ == "__main__":
    main()
