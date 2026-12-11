# Signal Desk AI Handoff (read this first)

Version 2026-12-07. Written for any AI assistant (Grok, Perplexity, ChatGPT, Claude, Gemini) that has read access to this repository and is asked to help. Read this whole file before acting. The owner's manual is [OWNER_GUIDE.md](OWNER_GUIDE.md); copy-ready prompts are in [AI_PROMPTS.md](AI_PROMPTS.md); Grok's standing task instructions are in [research/GROK_INSTRUCTIONS_V3.md](research/GROK_INSTRUCTIONS_V3.md).

## 1. Mission

Build and run a continuously learning NFL and NCAAF paper-betting intelligence system that:

1. Puts a paper pick on every game in every market (spread, total, moneyline, 6-point teasers, parlays, alternate lines).
2. Grades every pick against final scores and, for the owner, against the Splash line they locked.
3. Measures skill with closing-line value (CLV) and calibration (Brier score, probability buckets), not a promised hit rate.
4. Tunes itself automatically, only when sample gates are met: 20 graded per tier, 30 per league and market, 30 games with factor records and 10 non-zero games per factor. Base sigma is the exception: it learns from historical plus Ledger residuals.
5. Explains to the owner, every day, what the data says and what changed.
6. Does all of this at minimal cost: free GitHub Actions and public data first, a few scheduled AI runs, no paid data feeds unless the owner approves.

Everything is a paper pick. Picks can be promoted only when a tier has 20 or more graded picks, the league has 30 or more, data health has been clean for three consecutive days, CLV is positive and calibration is reasonable. Never say lock or guarantee.

## 2. Architecture in one page

Code lives in `signal-desk/`, workflows in `.github/workflows/`, documentation in `signal-desk/`, and multi-AI coordination in `signal-desk/agent-comms/`.

- **Primary storage (Supabase):** `signal-desk/storage.py` defaults `STORAGE_BACKEND` to `"supabase"` targeting project `okuosbylekeahfugwthu` with Row-Level Security (RLS) and indexes across three core tables:
  - `public.signal_desk_ledger` — Paper picks, odds, closing lines, CLV, and graded outcomes
  - `public.model_parameters` — Active model configuration and calibration weights
  - `public.calibration_log` — Calibration runs and gate evaluation history
- **Airtable retired for Signal Desk:** Airtable is no longer used by Signal Desk; only `grade-bim-board.yml` remains on Airtable.
- **9 Signal Desk workflows (`.github/workflows/`):**
  1. `espn-sync.yml` — Syncs ESPN schedules, scores, and odds into `signal_desk_ledger` and CSV logs
  2. `seed-ledger.yml` — Seeds/backfills missing ledger rows for upcoming or historical slates
  3. `injury-pull.yml` — Pulls ESPN injury/QB availability updates (`data/availability_*/`)
  4. `context-calibrate.yml` — Runs context factor calibration and updates `calibration_log` / `model_parameters` when gates pass
  5. `picks.yml` — Generates paper picks across all markets and writes `intelligence/markets/picks_latest.json`
  6. `close-grade.yml` — Captures closing lines and grades completed games in `signal_desk_ledger`
  7. `snapshot.yml` — Builds daily intelligence reports (`intelligence/latest.md`, `latest.json`, `data/YYYY-MM-DD.json`)
  8. `splash-pricecheck.yml` — Checks Splash line repricing (`intelligence/splash_pricecheck/latest.md` and `.json`)
  9. `briefing-readiness.yml` — Verifies morning data health and outputs readiness status (`ready: true/false`)
- **Multi-AI coordination (`signal-desk/agent-comms/`):**
  - `PROTOCOL.md` — Daily cadence, handoff rules, and evidence standards
  - `BACKLOG.md` — Prioritized hypotheses, bugs, and calibration experiments
  - `daily/` — Daily `YYYY-MM-DD.md` coordination logs written by the 3 AIs

Key files on `main` (paths relative to `signal-desk/`):

| Need | File |
|---|---|
| Every pending game and every market pick | `intelligence/markets/picks_latest.json` (the authoritative upcoming-game list) |
| Daily report | `intelligence/latest.md`, `intelligence/latest.json`, `intelligence/data/YYYY-MM-DD.json` |
| Graded picks by market | `intelligence/markets/picks_log.csv`, `intelligence/markets/scorecards.json` |
| Line history | `intelligence/markets/lines_log.csv` (ESPN), `intelligence/splash_lines_log.csv` (Splash) |
| Splash repricing | `intelligence/splash_pricecheck/latest.md` and `.json` |
| Multi-AI coordination | `agent-comms/PROTOCOL.md`, `agent-comms/BACKLOG.md`, `agent-comms/daily/YYYY-MM-DD.md` |

## 3. Rules that cannot be broken without the owner

1. Never push straight to `main`. Work on a branch and open a pull request, or leave files in `signal-desk/coordination/` for review.
2. Never fabricate a game, score, closing line, injury report, weather report, or Splash line. If a source is missing, say `missing` or `unknown`.
3. Never mark a closing line as real if it was captured after kickoff.
4. Never change a calibration gate, a threshold, `FACTOR_MODE`, or `MARKET_LEARNING` without the owner's ask.
5. Never remove existing rows in Supabase (`signal_desk_ledger`, `model_parameters`, `calibration_log`) or overwrite manual owner entries (like `Splash_Line`).
6. Never call a pick a lock or guarantee. Every pick is paper until the owner manually locks it on Splash.
7. Never leak secrets (`SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `AIRTABLE_API_KEY`, `WEBSCRAPING_AI_API_KEY`, `GITHUB_TOKEN`).
8. Never merge a PR that fails unit tests (`python -m unittest discover -s signal-desk/tests`).
9. Zero owner repo maintenance: AIs handle branch creation, PR opening, rebasing, closing stale PRs, CI verification, and squash-merging to `main` once CI/unit tests pass—never ask the owner to touch the repo.
10. Automated AI-to-AI coordination and delivery: AI-to-AI note passing (`daily/YYYY-MM-DD.md`, `BACKLOG.md`, `coordination/`) happens via automated repo commits/PRs (never manual owner copy-paste), and daily briefings/audits are delivered automatically to the owner.
11. Frictionless raw Splash chat intake: when the owner drops raw Splash Lines/Picks data into chat, the AI normalizes team abbreviations, leagues, seasons/years, and unposted games and loads it cleanly without forcing the owner to fix formatting or re-run pulls.

## 4. How the AIs coordinate

Signal Desk runs a **3-AI daily staggered cadence** coordinated through `signal-desk/agent-comms/` (`PROTOCOL.md`, `BACKLOG.md`, and `daily/YYYY-MM-DD.md`):

| Window (CST) | AI | Role & Responsibilities |
|---|---|---|
| **07:00 CST** | **Grok** | Market, injury, and line scout — inspects upcoming slates, QB/injury availability, weather, and line movement; logs verified gaps and market hypotheses in `daily/YYYY-MM-DD.md`. |
| **11:00 CST** | **Perplexity** | Supabase/GitHub quant auditor & primary-source verifier — audits `signal_desk_ledger`, `calibration_log`, workflow health, and primary-source evidence; promotes validated items to `BACKLOG.md`. |
| **15:00 CST** | **Gemini Computer** | Repo engineer, CI/test runner, and PR builder — implements approved `BACKLOG.md` changes on feature/docs branches, runs unit tests (`365/365`), and opens PRs for owner review. |

**Hypothesis-to-impact flow:**
`agent-comms/daily/YYYY-MM-DD.md` (raw scouting & audit notes) → `agent-comms/BACKLOG.md` (scoped, prioritized item) → Feature/Docs Branch + PR (tested & reviewed by owner) → Measured calibration impact in `calibration_log` and `scorecards.json`.

**Autonomous coordination & intake:**
- **Per-window self-merging docs PRs:** Each scheduled AI window (07:00, 11:00, 15:00 CST) pulls `origin/main`, appends its own section to `daily/YYYY-MM-DD.md` on `docs/daily-YYYY-MM-DD-<window>`, opens a docs-only PR, confirms CI is green (or skipped on docs-only paths), and immediately squash-merges and deletes the branch—never manual owner copy-paste. Keep `BACKLOG.md` edits in the 15:00 CST pass so daily PRs never conflict.
- **Delta-first 11:00 CST audits:** The 11:00 CST Perplexity audit compares `main` HEAD and `learning_state.csv` against the prior day first; on quiet days with no newly graded games or parameter shifts, it skips redundant historical recomputation and focuses on readiness, 24-hour Supabase logs, slate changes, and blockers.
- **Zero owner repo maintenance:** AIs open, rebase, close stale PRs, verify CI/unit tests, and squash-merge green PRs to `main` without requiring owner PR review or repo maintenance.
- **Automated delivery & frictionless Splash intake:** Daily briefings and audit reports are delivered automatically to the owner; when the owner drops raw Splash Lines/Picks data into chat, the AI normalizes team abbreviations, leagues, seasons/years, and unposted games cleanly.

## 5. What the model uses today vs what is on the ROADMAP

- Used today in `picks.py` and `calibrate.py`: ESPN lines (`lines_log.csv`), ESPN scoreboard scores, team records/ranks, `qb_starters.csv` (`data/availability_*/<date>/qb_starters.csv`), and calibrated model parameters (`model_parameters`).
- Logged in shadow or planned in [research/ROADMAP.md](research/ROADMAP.md): multi-book closing lines, official NCAAF conference availability reports, outdoor weather, opponent-adjusted efficiency, turnover regression, and transfer/depth-chart turnover.
- New data types follow the ROADMAP rule: logged in shadow first, integrated only through an owner-reviewed pull request, promoted only after beating the base model on the scorecard.

## 6. Standing requests (the work queue for helper AIs)

Ranked by value for accuracy and cost. Each run, derive the specific games from `intelligence/markets/picks_latest.json` (games in the next 8 days) and from today's data-gap list in the newest daily briefing or `data/ops_status.json`.

| ID | Request | Target | Priority |
|---|---|---|---|
| R1 | QB starter status for every upcoming NFL and NCAAF game within 8 days, both teams, official sources first | `availability_*/<date>/qb_starters.csv` | Highest; directly used by the model |
| R2 | Pre-kickoff QB recheck within 6 hours of each kickoff for games where the starter was `starter_questionable` or `unknown` | same files, new date folder for the Central date | High |
| R3 | Official conference availability reports (SEC, ACC, Big 12, Big Ten; other conferences if they publish) for each NCAAF round | `availability_ncaaf/<date>/<conference>.csv` | High |
| R4 | Weather for outdoor games within 3 days (temperature, wind, precipitation, forecast issue time) | `weather/<date>.csv` | Medium; the board lists games missing weather |
| R5 | Multi-book pregame closing lines for games whose Ledger close is missing | `closing_lines/<date>.csv` | Medium; only true pregame captures count |
| R6 | Daily ops check: compare every `generated_at` and latest run start with thresholds; list late or skipped GitHub schedules | `ops/<date>.md` | Medium |
| R7 | Weekly learning note: sample sizes versus gates, CLV, calibration, which injury sources would have changed outcomes | `ops/<date>-learning.md` | Weekly |
| R8 | ROADMAP research: identify free, reliable sources for opponent-adjusted efficiency (NCAAF), turnover regression inputs, and NCAAF transfer and depth-chart turnover | `coordination/responses/<date>-roadmap-<topic>.md` | Low; research only, no integration |

## 7. Cost strategy

- Producers run on free GitHub Actions with public ESPN JSON; the only metered helper is WebScraping.AI, used only when a direct fetch fails.
- AI work is spread across platforms the owner already pays for: Perplexity for reporting and approved repo changes, Grok for daily research, Gemini for Splash extraction and repo engineering.
- Routine Splash submissions use regular Perplexity Search, not Computer.
- No paid odds or injury feed is added without owner approval and a shadow-mode test.
- Keep compute/credit usage and owner costs low across all scheduled and ad-hoc AI runs: prefer free GitHub Actions, public data first, and concise scheduled runs with no unapproved paid feeds.

## 8. Current state (2026-12-07)

- **Post-PR #84 (`f62d9f7`) & PR #85 (`e38ca2d`) baseline:**
  - `ready: true` (`briefing-readiness.yml` passing)
  - `paper_picks_only: true`
  - Supabase (`okuosbylekeahfugwthu`, `STORAGE_BACKEND=supabase` via `signal-desk/storage.py`): `public.signal_desk_ledger` (`n=416`), `public.model_parameters` (`n=2`), `public.calibration_log` (`n=32`). Airtable is retired for Signal Desk (only `grade-bim-board.yml` remains on Airtable).
  - Unit tests: `365/365` passing (`python -m unittest discover -s signal-desk/tests`).
- **Active coordination:** 3-AI daily cadence live in `signal-desk/agent-comms/` (`PROTOCOL.md`, `BACKLOG.md`, `daily/`).
- **Latest model calibration:** `FACTOR_MODE=live`; NCAAF teaser-leg probability shrink `0.70` to `0.55` (`n=126`).
