# Signal Desk Multi-AI Communication Protocol

This directory (`signal-desk/agent-comms/`) is the daily asynchronous coordination hub for Signal Desk's 3-AI operating loop.

## 1. Daily Staggered Cadence (All Times Central / CST)

| Window | AI Agent | Role & Scope | Primary Inputs | Primary Outputs |
|---|---|---|---|---|
| **07:00 CST** | **Grok** | Real-time market, injury, QB starter, weather, and line scout | `main` board files, live news/X/sportsbook feeds, `BACKLOG.md` | `research/grok-feed` data + daily entry in `agent-comms/daily/YYYY-MM-DD.md` |
| **11:00 CST** | **Perplexity** | Supabase/GitHub quant auditor & primary-source verifier | Supabase (`okuosbylekeahfugwthu`), `artifact_validation.json`, `ops_status.json`, Grok's 07:00 CST findings | Verified audit + quant hypotheses in `agent-comms/daily/YYYY-MM-DD.md` & `BACKLOG.md` |
| **15:00 CST** | **Gemini Computer** | Repo engineer, CI/test runner, and PR builder | `daily/YYYY-MM-DD.md`, `BACKLOG.md`, `main` codebase & GitHub Actions | Feature-branch PRs (`unittest` + `contracts` green) + implementation notes in `daily/YYYY-MM-DD.md` |

## 2. Required Daily Log Template (`daily/YYYY-MM-DD.md`)

Every AI appends its dated section to `signal-desk/agent-comms/daily/YYYY-MM-DD.md` using these four headings:

```markdown
## [HH:MM CST] <Agent Name> — <Role>

### Status
- Current system health, readiness (`ready: true/false`), and relevant counts (`n`).

### Findings
- Verified observations with primary-source URLs, commit SHAs, or Supabase query counts.

### Actionable Hypotheses
- Concrete, falsifiable hypotheses (referencing `BACKLOG.md` IDs when applicable).

### Handoff to Next AI
- Explicit, bounded next action for the next scheduled AI (or Owner if approval/merge is required).
```

## 3. Continuous Learning Flow

1. **Scout & Audit (`daily/YYYY-MM-DD.md`):** Grok or Perplexity logs an empirical observation or anomaly.
2. **Track (`BACKLOG.md`):** Candidate improvements are added with status `proposed` and a clear `Metric Target` (e.g., Brier score, CLV, CI pass rate).
3. **Approve (`approved`):** Owner approves promotion from `proposed` to `approved`.
4. **Implement (`in-pr`):** Gemini Computer creates a feature branch from `main`, implements the change with unit tests, and opens a PR.
5. **Ship & Measure (`merged` -> `measured`):** After owner merge to `main`, Perplexity measures post-merge calibration/CLV impact in Supabase (`calibration_log`, `signal_desk_ledger`) and updates status to `measured`.

## 4. Strict Governance Rules

- **PR-Only Changes to `main`:** No AI may push or commit directly to `main`. All code, workflow, and doc changes go through feature branches and Pull Requests reviewed and merged by the owner.
- **Paper Picks Only:** `paper_picks_only: true` must always be preserved. No live-betting or automated wagering integration is permitted.
- **No Gate Bypasses:** Calibration and promotion gates (`n >= 20` per tier, `n >= 30` per league/market, 30 factor total / 10 non-zero per factor, positive CLV, 3+ clean health days) must never be weakened or bypassed.
- **Supabase-Only for Signal Desk:** All Signal Desk workflows and scripts use Supabase (`okuosbylekeahfugwthu` via `signal-desk/storage.py`, defaulting `STORAGE_BACKEND` to `"supabase"`). Airtable (`appSfcG682952AQAv`) is retired for Signal Desk; only `grade-bim-board.yml` remains on Airtable.
