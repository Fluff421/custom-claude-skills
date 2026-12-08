# custom-claude-skills

A collection of custom Claude skills, automation workflows, and domain systems—headlined by **`signal-desk/`**, the automated NFL & NCAAF paper-betting intelligence system.

## Repository Contents

- **`signal-desk/`** — Automated NFL & NCAAF paper-betting intelligence system (market ingestion, injury/context calibration, paper-pick generation, CLV grading, snapshots, and multi-AI coordination).
- **Skill Modules** — `betting-intelligence/`, `sharp-sheet-check/`, `pitmaster-ai/`, `code-review-and-tests/`, `frontend-design-and-testing/`, `mcp-builder/`, `office-documents/`, `pdf/`, `skill-creator/`, `skill-seekers/`.
- **`.github/workflows/`** — Automated GitHub Actions pipelines for Signal Desk and board grading.

## Architecture & Storage

- **Production Backend:** Supabase (`okuosbylekeahfugwthu`) is the sole production backend for Signal Desk, backed by three core tables with Row-Level Security (RLS) and indexes:
  - `signal_desk_ledger` — Paper picks, odds, closing lines, CLV, and graded outcomes
  - `model_parameters` — Active model configuration and calibration weights
  - `calibration_log` — Calibration runs and gate evaluation history
- **Storage Layer:** `signal-desk/storage.py` defaults `STORAGE_BACKEND` to `"supabase"`.
- **Airtable Retirement:** Airtable is retired for Signal Desk; only `grade-bim-board.yml` remains on Airtable.

## Key Guides

- [`signal-desk/OWNER_GUIDE.md`](signal-desk/OWNER_GUIDE.md) — Owner operating manual, workflow schedule & recovery, multi-AI daily loop, and safety gates
- [`signal-desk/AI_HANDOFF.md`](signal-desk/AI_HANDOFF.md) — Technical architecture, AI coordination cadence, and current system state
- [`signal-desk/agent-comms/PROTOCOL.md`](signal-desk/agent-comms/PROTOCOL.md) — Multi-AI communication protocol, daily log format, and hypothesis-to-PR workflow

## Governance

- **Paper Picks Only:** `paper_picks_only: true` is enforced across Signal Desk; no real-money wagering is automated.
- **Calibration Gates:** Parameter promotions require meeting sample-size, CLV, and clean health-day gates before activation.
- **PR-Only Merge Policy:** `main` is protected by convention and is never pushed directly by AIs—all changes go through feature/docs branches and Pull Requests reviewed by the owner.
