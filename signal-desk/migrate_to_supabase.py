#!/usr/bin/env python3
"""One-time idempotent backfill from repo CSV/JSON backups into Supabase.

Loads:
- signal-desk/data/graded_picks.csv -> public.signal_desk_ledger
- signal-desk/intelligence/learning_params.json -> public.model_parameters

Dry-run by default (set MIGRATE_LIVE=1 to write). Requires SUPABASE_URL and
SUPABASE_SERVICE_KEY when MIGRATE_LIVE=1.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
from pathlib import Path

import storage

HERE = Path(__file__).resolve().parent
GRADED_CSV = HERE / "data" / "graded_picks.csv"
LEARNING_PARAMS_JSON = HERE / "intelligence" / "learning_params.json"


def _coerce_value(val: str):
    s = (val or "").strip()
    if s == "":
        return None
    if s.lower() in ("true", "false"):
        return s.lower() == "true"
    try:
        if "." in s:
            return float(s)
        return int(s)
    except ValueError:
        return s


def extract_graded_csv(csv_path: Path) -> list[dict]:
    if not csv_path.exists():
        return []
    out: list[dict] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for idx, row in enumerate(reader):
            fields = {k.strip(): _coerce_value(v) for k, v in row.items() if k and _coerce_value(v) is not None}
            if not fields:
                continue
            fields.setdefault("Record Type", "Game")
            rid = (
                fields.get("id")
                or fields.get("record_id")
                or fields.get("Record ID")
                or fields.get("ESPN Event ID")
            )
            if not rid:
                key = f"{fields.get('Date','')}|{fields.get('League','')}|{fields.get('Game','')}|{idx}"
                rid = "csv_" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:14]
            out.append({"id": str(rid), "fields": fields})
    return out


def extract_learning_params(json_path: Path) -> list[dict]:
    if not json_path.exists():
        return []
    data = json.loads(json_path.read_text(encoding="utf-8"))
    out: list[dict] = []
    leagues: set[str] = set()
    for section in ("sigma", "clv", "report_cards"):
        if isinstance(data.get(section), dict):
            leagues.update(data[section].keys())
    for lg in sorted(leagues):
        fields: dict = {"League": lg}
        if isinstance(data.get("sigma"), dict) and lg in data["sigma"]:
            fields["sigma"] = data["sigma"][lg]
        if isinstance(data.get("clv"), dict) and lg in data["clv"]:
            fields["clv"] = data["clv"][lg]
        if isinstance(data.get("report_cards"), dict) and lg in data["report_cards"]:
            fields["report_cards"] = data["report_cards"][lg]
        out.append({"id": f"params_{lg}", "fields": fields})
    return out


def main() -> None:
    ledger_rows = extract_graded_csv(GRADED_CSV)
    param_rows = extract_learning_params(LEARNING_PARAMS_JSON)
    tables = {
        "signal_desk_ledger": ledger_rows,
        "model_parameters": param_rows,
    }

    live = os.environ.get("MIGRATE_LIVE", "0").strip() == "1"
    mode = "LIVE" if live else "DRY RUN"
    lines = [
        f"Mode: {mode}",
        f"Sources: {GRADED_CSV.name}, {LEARNING_PARAMS_JSON.name}",
    ]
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
