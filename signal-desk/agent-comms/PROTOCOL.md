# Signal Desk Multi-AI Communication Protocol

This directory (`signal-desk/agent-comms/`) is the daily asynchronous coordination hub for Signal Desk's 3-AI operating loop.

## 1. Daily Staggered Cadence (All Times Central / CST)

| Window | AI Agent | Role & Scope | Primary Inputs | Primary Outputs |
|---|---|---|---|---|
| **07:00 CST** | **Grok** | Real-time market, injury, QB starter, weather, and line scout | `main` board files, live news/X/sportsbook feeds, `BACKLOG.md` | `research/grok-feed` data + daily entry in `agent-comms/daily/YYYY-MM-DD.md` |
| **11:00 CST** | **Perplexity** | Supabase/GitHub quant auditor & primary-source verifier | Supabase (`okuosbylekeahfugwthu`), `artifact_validation.json`, `ops_status.json`, Grok's 07:00 CST findings | Verified audit + quant hypotheses in `agent-comms/daily/YYYY-MM-DD.md` & `BACKLOG.md` |
| **15:00 CST** | **Gemini Computer** | Repo engineer, CI/test runner, and PR builder | `daily/YYYY-MM-DD.md`, `BACKLOG.md`, `main` codebase & GitHub Actions | Automated feature-branch PRs (`unittest` + `contracts` green), autonomous merge to `main`, & implementation notes in `daily/YYYY-MM-DD.md` |

- **Automated AI-to-AI Note Passing (Per-Window Self-Merging Docs PRs):** All AI-to-AI note passing (`daily/YYYY-MM-DD.md`, `BACKLOG.md`, `coordination/`) must happen via automated repo commits/PRs, never manual owner copy-paste. At each scheduled window (07:00, 11:00, or 15:00 CST), the active AI pulls `origin/main`, appends its section to `daily/YYYY-MM-DD.md` on a short-lived branch (`docs/daily-YYYY-MM-DD-<window>`), opens a docs-only PR, verifies CI is green (or not triggered on docs-only paths), and immediately squash-merges and deletes the branch. Keep `BACKLOG.md` edits in the 15:00 CST Gemini pass (or a separate quick PR) so two daily windows never collide on `BACKLOG.md`.
- **Delta-First 11:00 CST Audit Rule:** Start each 11:00 CST Perplexity audit by comparing `main` HEAD and `learning_state.csv` against the prior day. When no new games graded and no parameters moved, skip redundant deep historical recomputation and focus strictly on readiness, 24-hour Supabase logs, slate/line changes, and active blockers to keep compute and credit usage low.
- **Automated Owner Delivery:** Daily briefing intelligence and audit reports are delivered automatically to the owner without the owner touching the repo.
- **Low-Cost Automation:** The system runs fully automated while keeping compute/credit usage and owner costs low (free GitHub Actions, public data first, concise scheduled runs, no unapproved paid feeds).

## 2. Required Daily Log Template (`daily/YYYY-MM-DD.md`)

Every AI appends its dated section to `signal-desk/agent-comms/daily/YYYY-MM-DD.md` using these four headings:

```markdown
## [HH:MM CST] <Agent Name> - <Role>

### Status
- Current system health, readiness (`ready: true/false`), and relevant counts (`n`).

### Findings
- Verified observations with primary-source URLs, commit SHAs, or Supabase query counts.

### Actionable Hypotheses
- Concrete, falsifiable hypotheses (referencing `BACKLOG.md` IDs when applicable).

### Handoff to Next AI
- Explicit, bounded next action for the next scheduled AI (automated via repo commits/PRs).
```

## 3. Continuous Learning Flow

1. **Scout & Audit (`daily/YYYY-MM-DD.md`):** Grok or Perplexity logs an empirical observation or anomaly via automated repo commits/PRs.
2. **Track (`BACKLOG.md`):** Candidate improvements are added with status `proposed` and a clear `Metric Target` (e.g., Brier score, CLV, CI pass rate).
3. **Approve (`approved`):** Owner approves promotion from `proposed` to `approved`.
4. **Implement & Merge (`in-pr` -> `merged`):** Gemini Computer creates a feature branch from `main`, implements the change with unit tests, opens a PR, rebases or closes stale PRs as needed, verifies CI (`unittest` + `contracts`), and merges to `main` once CI/unit tests are green—with zero owner repo maintenance.
5. **Measure (`measured`):** After autonomous merge to `main`, Perplexity measures post-merge calibration/CLV impact in Supabase (`calibration_log`, `signal_desk_ledger`) and updates status to `measured`.
6. **Frictionless Splash Intake:** The owner drops raw Splash Lines/Picks data into chat, and the AI normalizes team abbreviations, leagues, seasons/years, and unposted games and loads it cleanly without forcing the owner to fix formatting or re-run pulls.

## 4. Strict Governance Rules

- **PR-Only Changes to `main` & Zero Owner Repo Maintenance:** No AI may push or commit directly to `main`. All code, workflow, and doc changes go through feature branches and Pull Requests. AIs handle branch creation, PR opening, rebasing, closing stale PRs, CI verification, and merging to `main` once CI/unit tests are green—never ask the owner to touch the repo.
- **Automated AI-to-AI Note Passing:** All AI-to-AI note passing (`daily/YYYY-MM-DD.md`, `BACKLOG.md`, `coordination/`) must happen via automated repo commits/PRs, never manual owner copy-paste.
- **Automated Owner Delivery:** Daily briefing intelligence and audit reports are delivered automatically to the owner without the owner touching the repo.
- **Low-Cost Compute & Public-Data-First:** Keep compute/credit usage and owner costs low across all runs (free GitHub Actions, public data first, concise scheduled runs, no unapproved paid feeds).
- **Frictionless Splash Submission:** When the owner drops raw Splash Lines/Picks data into chat, the AI normalizes team abbreviations, leagues, seasons/years, and unposted games and loads it cleanly without forcing the owner to fix formatting or re-run pulls.
- **Paper Picks Only:** `paper_picks_only: true` must always be preserved. No live-betting or automated wagering integration is permitted.
- **No Gate Bypasses:** Calibration and promotion gates (`n >= 20` per tier, `n >= 30` per league/market, 30 factor total / 10 non-zero per factor, positive CLV, 3+ clean health days) must never be weakened or bypassed.
- **Supabase-Only for Signal Desk:** All Signal Desk workflows and scripts use Supabase (`okuosbylekeahfugwthu` via `signal-desk/storage.py`, defaulting `STORAGE_BACKEND` to `"supabase"`). Airtable (`appSfcG682952AQAv`) is retired for Signal Desk; only `grade-bim-board.yml` remains on Airtable.
