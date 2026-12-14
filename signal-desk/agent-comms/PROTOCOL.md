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

Every AI appends its dated section to `signal-desk/agent-comms/daily/YYYY-MM-DD.md` using these headings (Perplexity also includes `### Requests for Grok` so Grok's 07:00 CST run reads targeted research tasks directly from `main`):

```markdown
## [HH:MM CST] <Agent Name> - <Role>

### Confirmed Read
- Prior AI entry read: `<file path>` `[HH:MM CST] <Agent>` at commit `<short SHA>` (and `research/grok-feed` commit `<short SHA>` when applicable).
- Action taken on prior handoff: `<concrete action completed, PR #, or why no action was needed>`.

### Status
- Current system health, readiness (`ready: true/false`), and relevant counts (`n`).

### Findings
- Verified observations with primary-source URLs, commit SHAs, or Supabase query counts.

### Actionable Hypotheses
- Concrete, falsifiable hypotheses (referencing `BACKLOG.md` IDs when applicable).

### Requests for Grok (included in Perplexity 11:00 CST entry)
- Specific games, dates, missing QB/injury/weather/portal/line checks, and target file paths on `research/grok-feed`.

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

## 5. Continuous Quant & Data-Science Accuracy Loop

Beyond keeping production pipelines green, the 3-AI loop continuously improves prediction accuracy (targeting Brier score `<= 0.2540` and positive CLV across spreads, totals, moneylines, parlays, and teasers) by playing to each AI's distinct strength:

- **Grok (07:00 CST — Live Market & Availability Scout):** Reads the latest `daily/YYYY-MM-DD.md` on `main` (especially `### Requests for Grok`) and `BACKLOG.md`. Collects real-time QB starter confirmations, late injury/inactive reports, NCAAF bowl opt-outs/transfer portal absences, NWS stadium weather, and cross-book line moves into `research/grok-feed` (`verified=true` only with primary-source URLs), then commits its `[07:00 CST]` entry with `### Confirmed Read` to `daily/YYYY-MM-DD.md` on `main` via a docs-only PR.
- **Perplexity (11:00 CST — Supabase/GitHub Quant Auditor & Verifier):** Reads Grok's `07:00 CST` entry + `research/grok-feed`, Gemini's prior `15:00 CST` entry, `BACKLOG.md`, `ROADMAP.md`, live GitHub Actions, and read-only Supabase logs. Audits Brier calibration, CLV by market/tier/edge bucket, factor-learning progress, and model-vs-market errors; formulates falsifiable mathematical/feature hypotheses (`SD-###`) backed by exact sample sizes; and automatically publishes its `[11:00 CST]` entry (with `### Confirmed Read`, `### Requests for Grok`, and `### Handoff to Gemini Computer (15:00 CST)`) to `daily/YYYY-MM-DD.md` via a self-merging docs-only PR (`docs/daily-YYYY-MM-DD-perplexity`).
- **Gemini Computer (15:00 CST — Repo Engineer & Feature Builder):** Reads `daily/YYYY-MM-DD.md` and `BACKLOG.md` on `main`. Implements bug fixes immediately and builds owner-approved quant/data-science upgrades (`SD-###`, `ROADMAP.md` features such as cross-book CLV tracking, EPA/play efficiency, and totals pace/weather modeling) on feature branches with deterministic unit tests, verifies all CI contracts pass, merges to `main`, updates `BACKLOG.md`, and commits its `[15:00 CST]` entry with `### Confirmed Read` to `daily/YYYY-MM-DD.md`.
- **Mutual Confirmation Rule:** Every AI must explicitly confirm what it read from the preceding AI's entry (file, timestamp, commit SHA) and state the exact action taken, so no handoff is ever dropped silently.
