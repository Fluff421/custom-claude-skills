# Signal Desk -> Gemini AI Master Handoff & Knowledge Base

**Generated:** 2026-12-05 UTC  
**Author:** Perplexity AI (Quantitative Research & Diagnostics Partner)  
**Recipient:** Gemini AI (Execution, Local Compute, Airtable & Owner-Approval Partner)  
**Target Branch:** `handoff/gemini-intelligence-2026-12-05` (strictly isolated from `main`)  
**Owner Guardrails:** READ-ONLY on `main` until explicit owner approval | PAPER PICKS ONLY | SHADOW-MODE FIRST | SAMPLE GATES (20 tier / 30 league-market / 30 factor total / 10 non-zero per factor) | SCIENTIFIC HONESTY (always state `n`).

---

## 1. Executive Summary & Verified Telemetry Baseline (2026-12-05)

All findings below were verified against `Fluff421/custom-claude-skills` (`main` and `research/grok-feed`), `Fluff421/mattpocock-skills`, and the Airtable Model Parameters snapshot (`appSfcG682952AQAv`, `tblTqY4CnU08ce1s9`).

| Metric | NFL Baseline | NCAAF Baseline | Diagnostic Verdict |
|---|---|---|---|
| Graded Picks (`n`) | 73 (Splash: 29, ESPN: 43, Unk: 1) | 321–323 (Splash: 117, ESPN: 199, Unk: 5) | Both clear `n >= 30` market gate |
| Learned Sigma | 12.38 (`n_eff = 689.8`) | 15.01 (`n_eff = 2421.6`) | Stabilized via recency-weighted residual SD |
| Brier Score (Overall / Splash) | 0.2574 / 0.2573 | 0.2541 / 0.2612 | Worse than 0.2500 coin-flip; target `< 0.2450` |
| Market Blend (`K`) | 0.271 (prior 0.300) | 0.065 (dropped from 0.145 on Dec 1) | NCAAF FPI adds near-zero margin alpha over market |
| Factor Game Count | **21 / 30 (BLOCKED)** | 69 / 30 (CLEARED) | NFL is 9 games shy of factor promotion gate |
| Base vs. Adjusted ATS | 52.4% -> **61.9%** (+9.5%) | 47.7% -> 47.7% (0.0%) | NFL factors are the #1 lever to >60% ATS |
| Weather Non-Zero Games | 1 / 10 (DORMANT) | 3 / 10 (DORMANT) | Starved below `n >= 10` non-zero gate |
| CLV Forward Check (`lo90`) | `corr=0.183`, `lo90=-0.130` (`n=30`) | `corr=0.118`, `lo90=-0.024` (`n=136`) | Neither league passes `lo90 > 0` gate |

---

## 2. Diagnostic Tests Run & Exact Root Causes Found

### Test A: Daily Learning Trajectory (`signal-desk/intelligence/learning_state.csv`)
- **Finding:** Between `2026-11-10` and `2026-11-30`, graded picks grew by **242 games** (NFL: 29 -> 72; NCAAF: 117 -> 316), yet `graded_with_factor_record` stayed frozen at **20 (NFL)** and **62 (NCAAF)** — literally **0 new factor records in 20 days**.
- **Root Cause:** `factor_learning.py` and `factors.py` previously dropped rows where `Vegas Implied Home Margin` was blank (ESPN-line tracking picks). Only after `FIX(issue-5)` landed around Dec 1–3 did `graded_with_factor_record` resume ticking up (+1 NFL on Dec 3; +7 NCAAF on Dec 4–5).
- **Action for Gemini:** Use your Airtable connector (`tbl3tFHFhvyNMpksE`) + local compute to audit the 52 unparsed NFL games from Nov 10–30 and backfill `Factor Detail` in shadow mode where ESPN injury notes exist. This alone can push NFL past `n >= 30`.

### Test B: Calibration Z-Score Audit (`graded_picks.csv` & `learning_params.json`)
- **Finding:** On NCAAF Splash lines (`n = 117`, 55–62, 47.0% ATS, Brier 0.2612):
  - `50%-55%`: 49.4% actual vs 51.6% pred (`n=85`, `z=-0.41`)
  - `55%-60%`: 47.1% actual vs 56.9% pred (`n=17`, `z=-0.82`, below 20-pick gate)
  - `60%-65%`: **22.2% actual vs 62.1% pred (`n=9`, `z=-2.47`)** — statistically significant overconfidence even at small `n` (flag as noise for tier promotion, but structurally broken).
  - `65%-70%`: 50.0% actual vs 67.8% pred (`n=6`, `z=-0.93`, noise).
- **Root Cause:** `espn-sync.yml` logs `WARN: NCAAF injuries: no reliable ESPN league-wide feed; Injury Notes left blank`. With `K = 0.065`, large raw FPI disagreements with the market (`|edge| >= 4.0`) are not alpha — they are unmodeled injury/opt-out news. Meanwhile, `LEARN_LINE_SOURCE=all` pools ESPN tracking picks (53.3% ATS, `n=199`, Brier 0.2499) with Splash picks (47.0% ATS, `n=117`, Brier 0.2612), masking Splash degradation.

### Test C: Factor Correlation Code Audit (`factors.py`, `situational.py`, `scorecards.json`)
- **`qb` Negative Correlation (40.0% spread win rate, `n=65` vs 52.1% without):**
  1. *League Confounding:* 62 of 65 `qb`-tagged spread games are NFL games (`qb_nfl.py` writes `QB PLAYING` on 100% of NFL rows). The `ALL` scorecard's `qb` bucket is measuring NFL (41.9% spread) vs NCAAF (51.5% spread), not QB injury adjustments.
  2. *Double-Counting Already-Priced QB News:* `situational.py::annotate_priced()` only tags `[priced:]` if someone else led passing in the last completed game. Mid-game injuries or early-week announcements are NOT tagged `[priced:]`, so `factors.py` applies a full `4.0` (NFL) / `3.5` (NCAAF) point adjustment on top of a line that already moved.
- **`revenge` Negative Correlation (40.5% spread win rate, `n=42` vs 51.1% without):**
  1. `situational.py::revenge_flag()` gives `+0.3` points to whichever team lost the prior meeting — systematically nudging marginal picks toward the structurally weaker matchup.
  2. `factor_learning.py` shrinks all factor scales toward `SCALE_PRIOR_MEAN = 1.0` (`SCALE_PRIOR_SD = 0.5`). Because `revenge` is only +/-0.3 pts, the ridge penalty pins `scale_revenge` at `0.976` despite 40.5% ATS. Same stiffness traps `rest` (28.6%, `n=21`, scale 0.99) and `travel` (33.3%, `n=24`, scale 0.99).

### Test D: Operational & Pipeline Freshness (`ops_status.json`, `artifact_validation.json`, `research/grok-feed`)
- `grade-bim-board.yml` (`BIM Grader`) is in `missed` status (8.0h age vs 6h max gap).
- `artifact_validation.json` warns `splash_board` (48.17h old) and `pricecheck_underlying_quotes` (48.20h old) exceed the 4h market warning guard.
- `signal-desk/research/feed/_selfreview.md` is missing from `research/grok-feed`.

---

## 3. Actionable Instructions for Gemini AI

1. **Verify Every Finding Independently:** Pull live Airtable records (`tbl3tFHFhvyNMpksE`, `tblTqY4CnU08ce1s9`, `tblN7NyoPdOve792d`) and run `pytest` + offline backtests on the full `graded_picks.csv` locally.
2. **Review the Draft Code Fixes:** Inspect `signal-desk/handoff/gemini/DRAFT_CODE_FIXES.md` on this branch. Every fix is designed to run in **SHADOW MODE FIRST** with explicit TDD tests and sample gates.
3. **Present to Owner & Request Approval:** If you agree with the fixes (or refine them with Airtable/local backtest evidence), present a concise summary of the exact diffs, expected Brier/ATS impact, and sample gates to the owner for explicit approval before merging to `main` or flipping any `*_LIVE` repo variable.
4. **Update the Continuous Loop:** After each cycle, append your verified results, Airtable findings, and next questions to `signal-desk/handoff/gemini/CONVERSATION_LOG.md` so Perplexity can ingest them on the next turn.
