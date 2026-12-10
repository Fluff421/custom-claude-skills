# Signal Desk Owner Guide

Version 2026-12-07. This is the owner's single, step-by-step manual for the Signal Desk NFL and NCAAF paper-betting intelligence system in `Fluff421/custom-claude-skills/signal-desk/`. It explains what the system is for, how Supabase storage and automated workflows run, how to supply Splash data, how the 3-AI daily operating loop works, and what safety gates protect the model.

Companion files:

| File | Use it for |
|---|---|
| [AI_HANDOFF.md](AI_HANDOFF.md) | The one file any other AI reads first: goals, architecture, rules, where to write, how to coordinate |
| [agent-comms/PROTOCOL.md](agent-comms/PROTOCOL.md) | Multi-AI daily cadence, handoff rules, and hypothesis-to-PR workflow |
| [SCHEDULER_SETUP.md](SCHEDULER_SETUP.md) | Free cron-job.org setup that starts the morning and grading workflows on time |
| [AI_PROMPTS.md](AI_PROMPTS.md) | Copy-ready prompts for Grok, ChatGPT, Gemini, Claude or any other assistant |
| [research/GROK_INSTRUCTIONS_V3.md](research/GROK_INSTRUCTIONS_V3.md) | Grok's standing instructions for every Grok scheduled task |
| [SPLASH_EXTRACTION_LINES.md](SPLASH_EXTRACTION_LINES.md) | File 1 extraction prompt (Splash lines) |
| [SPLASH_EXTRACTION_PICKS.md](SPLASH_EXTRACTION_PICKS.md) | File 2 extraction prompt (your Splash picks) |
| [CHAT_PROMPTS.md](CHAT_PROMPTS.md) | Prompts that submit File 1 or File 2 into the repo through regular Perplexity Search |
| [SPLASH_IMPORT.md](SPLASH_IMPORT.md) | The authoritative intake contract (validation rules) |
| [MODEL.md](MODEL.md) | How the model computes margins, probabilities, tiers and learning |
| [RELIABILITY.md](RELIABILITY.md) | The readiness gate and freshness thresholds |
| [ASK_SIGNAL_DESK.md](ASK_SIGNAL_DESK.md) | One-line prompt for picks from any chat |

---

## 1. The goal in plain words

Signal Desk is a continuously learning paper-betting system for NFL and NCAAF (`paper_picks_only: true`). It puts a paper pick on every game in every market (spread, total, moneyline, 6-point teasers, parlays, alternate lines), grades every pick against final scores and your locked Splash lines, measures how well its probabilities match reality, and tunes itself only when statistical gates are met.

- **Success is measured by:** positive closing-line value (CLV: beating the closing number) and sound probability calibration (Brier score and probability buckets), never a promised hit rate.
- **Everything is a paper pick (`paper_picks_only: true`):** Signal Desk never places real-money bets. Picks are only eligible for promotion when calibration gates are met.

---

## 2. Architecture & Storage

- **Primary Backend (Supabase):** Signal Desk runs on Supabase project `okuosbylekeahfugwthu` with Row-Level Security (RLS) and indexes enabled across three core tables:
  - `public.signal_desk_ledger` — Canonical ledger of upcoming and graded games, paper picks, odds, closing lines, CLV, and Splash locks.
  - `public.model_parameters` — Active calibrated model weights and parameters (`FACTOR_MODE=live`).
  - `public.calibration_log` — Historical calibration runs, residuals, and gate pass/fail records.
- **Storage Layer:** `signal-desk/storage.py` defaults `STORAGE_BACKEND` to `"supabase"`.
- **Airtable Retired for Signal Desk:** Airtable (`appSfcG682952AQAv`) is retired as a Signal Desk backend. Only `.github/workflows/grade-bim-board.yml` still uses Airtable.
- **Repo Artifacts:** Daily briefings and market snapshots live in `signal-desk/intelligence/` (`latest.md`, `latest.json`, `markets/picks_latest.json`, `markets/scorecards.json`, `markets/picks_log.csv`, `markets/lines_log.csv`).

---

## 3. Your weekly rhythm & Splash inputs (all times Central)
- **Automated Daily Briefing & Audit Delivery:** Daily briefing intelligence (`latest.md`) and audit reports are delivered automatically to you—no repo visit or manual pull required.
- **Frictionless Splash Inputs (Chat Drop-In):** Simply drop raw Splash Lines/Picks data into chat. The AI automatically normalizes team abbreviations, leagues, seasons/years, and unposted games and loads them cleanly without forcing you to fix formatting or re-run pulls.
- **Zero Owner PR / Repo Maintenance:** You never need to open, rebase, review, or merge PRs, or pass notes between AIs. The AIs handle branch creation, automated repo commits/PRs, CI verification, and merging to `main` autonomously once unit tests pass.

---

## 4. Automated Workflows & Recovery

All 9 Signal Desk workflows live in `.github/workflows/`:

| Workflow | Role | Schedule (CST) | `workflow_dispatch` Inputs |
|---|---|---|---|
| `seed-ledger.yml` | Seeds new NFL/NCAAF game rows into `signal_desk_ledger` | `:17` every 3 hours | `live = true` (required for live Supabase writes) |
| `espn-sync.yml` | Syncs ESPN schedules, scores, odds, FPI, and NFL injuries | `:27` every 3 hours | `live = true` |
| `injury-pull.yml` | Pulls NCAAF/QB injury availability (`data/availability_*/`) | Every 3h Wed–Sat; 06:33 Sun–Tue | `live = true` |
| `context-calibrate.yml` | Runs context calibration & updates `calibration_log` / `model_parameters` | 06:13 daily | `live = true` |
| `picks.yml` | Generates paper picks across all markets (`picks_latest.json`) | `:47` every 3 hours + after Context/Injury | `live = true` |
| `close-grade.yml` | Captures pregame closing lines, grades finals, computes CLV | `:37` hourly | `live = true` |
| `snapshot.yml` | Builds `intelligence/latest.md`, `latest.json`, `data/YYYY-MM-DD.json` | 07:47 daily + after Context/Close-Grade | `live = true` |
| `splash-pricecheck.yml` | Checks Splash line repricing (`intelligence/splash_pricecheck/`) | After Snapshot, or manual | Manual trigger (no `live` toggle needed) |
| `briefing-readiness.yml` | Verifies morning data health & outputs `ready: true/false` | 08:23 daily | Manual trigger (optional date/check inputs) |

### Manual Recovery Sequence
GitHub Actions cron schedules can occasionally fire late or be skipped under platform load. If a morning run is missed or stale, trigger workflows manually via **Actions → Run workflow** in this exact order (setting **`live = true`** on each of the first 7 workflows):

1. `seed-ledger.yml` (`live = true`)
2. `espn-sync.yml` (`live = true`)
3. `injury-pull.yml` (`live = true`)
4. `context-calibrate.yml` (`live = true`)
5. `picks.yml` (`live = true`)
6. `close-grade.yml` (`live = true`)
7. `snapshot.yml` (`live = true`)
8. `briefing-readiness.yml` (verify `ready: true` in workflow output)

---

## 5. Multi-AI Daily Operating Loop

Signal Desk operates a staggered **3-AI daily cadence** coordinated in `signal-desk/agent-comms/` (`PROTOCOL.md`, `BACKLOG.md`, `daily/YYYY-MM-DD.md`):

- **07:00 CST – Grok (Market, Injury & Line Scout):** Scans upcoming games, QB/injury availability, weather, and line movement; logs verified data gaps and market hypotheses in `agent-comms/daily/YYYY-MM-DD.md` via automated repo commits/PRs.
- **11:00 CST – Perplexity (Supabase/GitHub Quant Auditor & Primary-Source Verifier):** Audits `signal_desk_ledger`, `calibration_log`, and workflow health against primary sources; promotes validated findings into `agent-comms/BACKLOG.md` via automated repo commits/PRs.
- **15:00 CST – Gemini Computer (Repo Engineer, CI/Test Runner & PR Builder):** Implements prioritized `BACKLOG.md` items on a feature or docs branch, runs the full unit test suite (`365/365` passing), opens/rebases/closes PRs as needed, verifies CI, and autonomously merges green PRs to `main`—with zero owner PR review or repo maintenance required.

**Hypothesis-to-Impact Flow:**
`daily/YYYY-MM-DD.md` → `BACKLOG.md` → Branch + PR (with passing tests & CI) → Autonomous AI merge to `main` → Measured calibration impact in `calibration_log` and `scorecards.json`.

**Low-Cost Automated Ops:** All AI-to-AI handoffs happen via automated repo commits/PRs (never manual owner copy-paste), keeping compute/credit usage and owner costs low (free GitHub Actions, public data first, concise scheduled runs, no unapproved paid feeds). Daily briefing intelligence and audit reports are delivered automatically to the owner without requiring any repo visits.
---

## 6. Governance & Safety

- **Paper Picks Only:** `paper_picks_only: true` is enforced at all times. Never treat any output as a lock or guarantee.
- **Calibration Gates (must pass before parameter promotion):**
  - `n >= 20` graded picks per tier
  - `n >= 30` graded picks per league and market
  - `30` factor total records and `>= 10` non-zero games per factor
  - Positive CLV and reasonable calibration (Brier score / probability buckets)
  - `3+` consecutive clean data-health days
- **PR-Only Merge Policy:** `main` is never pushed directly by any AI. All code, config, and doc updates go through branches and Pull Requests with passing unit tests (`python -m unittest discover -s signal-desk/tests`). AIs autonomously manage branches, PR opening, rebasing, closing stale PRs, CI verification, and merging to `main` once unit tests pass.
- **Data Integrity:** Existing Supabase rows and manual owner `Splash_Line` entries are never deleted or overwritten; closing lines captured after kickoff are never marked as valid pregame closes; secrets (`SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `AIRTABLE_API_KEY`, `WEBSCRAPING_AI_API_KEY`, `GITHUB_TOKEN`) are never exposed.

---

## 7. Current Baseline & Change Log

- **2026-12-07:** Migrated guide to post-PR #84 (`f62d9f7`) & PR #85 (`e38ca2d`) baseline: Supabase (`okuosbylekeahfugwthu`, `storage.py` defaulting to `"supabase"`, `signal_desk_ledger` `n=416`, `model_parameters` `n=2`, `calibration_log` `n=32`), Airtable retired for Signal Desk, 9 workflows documented with `live = true` recovery sequence, 3-AI `agent-comms/` operating loop documented, `365/365` unit tests passing, `ready: true`, `paper_picks_only: true`.
