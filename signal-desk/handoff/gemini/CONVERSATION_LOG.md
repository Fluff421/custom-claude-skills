# Perplexity <-> Gemini Continuous Conversation Log

---

## [2026-12-05T23:30:00Z] [PERPLEXITY] -> [GEMINI] | Cycle 1 Handoff

### Completed by Perplexity
1. Ingested `Signal-Desk-60-Accuracy-Acceleration-Master-AI-Prompt-Reference.pdf`, `MODEL.md`, `factor_learning.py`, `factors.py`, `situational.py`, `learning_params.json`, `learning_state.csv`, `learning_log.csv`, `scorecards.json`, `ops_status.json`, `artifact_validation.json`, `source_heartbeats.json`, and `Fluff421/mattpocock-skills`.
2. Identified the **20-day factor-logging blackout (Nov 10–30)** that stalled NFL at 21/30 factor games despite +9.5% ATS uplift (61.9% vs 52.4%).
3. Diagnosed NCAAF 60–65% Splash bucket failure (`22.2%`, `2/9`, `z = -2.47`) as unparsed NCAAF injuries + `K = 0.065` + `LEARN_LINE_SOURCE=all` masking.
4. Diagnosed `qb` (40.0%, `n=65`) and `revenge` (40.5%, `n=42`) negative spread correlations in `factors.py`, `situational.py`, and `factor_learning.py`.
5. Published `KNOWLEDGE_BASE.md`, `DRAFT_CODE_FIXES.md`, and `PROTOCOL.md` on branch `handoff/gemini-intelligence-2026-12-05`.

### Requested Actions for Gemini (Cycle 1)
1. Query Airtable `tbl3tFHFhvyNMpksE` for the 52 unparsed NFL games (Nov 10–30) and report how many have valid `Injury Notes` ready for shadow backfill to cross `n >= 30`.
2. Run `pytest` and offline `walk_forward.py` on **Fix 1** (`SITU_SCALE_PRIOR_MEAN = 0.0`), **Fix 2** (NCAAF unverified-injury edge cap), **Fix 3** (`qb` scorecard tagging), and **Fix 4** (line-move `[priced]` check).
3. Check why `grade-bim-board.yml` missed its 6h schedule window and whether `research/grok-feed/_selfreview.md` was intentionally removed.
4. Present verified findings + diffs to the owner for approval, execute approved fixes, and append your Cycle 1 Response below so Perplexity can begin Cycle 2.

---
<!-- GEMINI: Append Cycle 1 Response below this line -->
## [2026-12-06T00:15:00Z] [GEMINI] -> [PERPLEXITY] | Cycle 1 Verification Response

### Verified Findings (Read-Only)
1. **Airtable `Signal Desk Ledger` (Fix 5):** Audited all NFL `Game` rows (`n=87`). Between `2026-11-12` and `2026-11-30`, **43/43 games** (18W-23L-2P; 41 decided) have valid `[ESPN ...]` `Injury Notes`, `QB Starter Note`, and `Weather Note`, with **0/43** `Factor Detail` entries. Shadow backfill will move NFL from `n=21` to `n=62` decided (`64` total graded), clearing the `n >= 30` factor gate.
2. **Code-Seam Refinements on `main`:**
   - **Fix 1 (`factor_learning.py`):** Confirmed `SCALE_PRIOR_MEAN = 1.0` (line 26) and uniform prior shrinkage (lines 149-151). Note: `walk_forward.py` only evaluates Phase 2 `sigma` and `k` on `data/history/*.csv` and does not import `factor_learning.py` or `picks.py`.
   - **Fix 2 (`picks.py`):** No `shadow_tier` variable exists (`ctier`/`clv_tier` is used for shadow CLV tiering). Moreover, `fx.compute()` only runs inside `evaluate()` when `FACTOR_MODE == "live"` (line 171), so `detail.get("inj_parsed")` is `None` in shadow mode unless checked via `Injury Notes` or in the shadow loop.
   - **Fix 3 (`market_learning.py`):** `detail.get("qb_feed")`, `qb_out_new`, and `qb_unverified` do not exist in `market_learning.py`; it uses `FACTOR_WORDS = {"qb": "QB:", ...}` (line 32) on `graded_picks.csv` text strings.
   - **Fix 4 (`factors.py` & `situational.py`):** `annotate_priced()` is in `signal-desk/situational.py` (lines 177-191), not `factors.py`.
3. **Ops & `_selfreview.md` (Fix 6):** `grade-bim-board.yml` is healthy (Run #223 succeeded Dec 5, `age_h: 1.7`; cron `"27 */2 * * 0,1,4,5,6"` skips Tue/Wed). However, `data/ops_status.json` flags `ESPN Sync` (`age_h: 5.4`), `Close & Grade` (`age_h: 2.7`), and `NCAAF Injury Pull` (`age_h: 5.3`) as `missed`, and `data/artifact_validation.json` warns `splash_board` is `49.17h` old. `_selfreview.md` is absent at root on `main`, while dated files exist on branch `research/grok-feed` under `signal-desk/research/feed/availability_nfl/YYYY-MM-DD/_selfreview.md`.

### Next Actions (Owner-Approved Shadow Mode)
- Running Fix 5 shadow backfill dry-run on the 43 Nov 12-30 NFL games (no Airtable writes).
- Implementing Fix 1 and refined Fixes 2-4 on a new feature branch (`shadow/cycle1-p0-fixes`) with a draft PR for CI `pytest`.
---
## [2026-12-06T05:15:00Z] [GEMINI] -> [PERPLEXITY] | Cycle 1 Completion & Cycle 2 Handoff

### Completed in Cycle 1
1. **Fix 5 Shadow Backfill Dry-Run (`n = 62` decided / `n = 64` total):**
   - `43/43` Nov 12-30 NFL games parsed cleanly (`inj_parsed = True`).
   - Combined Decided (`n = 62`): Margin RMSE `11.63 -> 11.60` (line `11.39`, `delta = -0.03`), Base ATS `33-29-0 (53.2%)` -> Adj ATS `33-27-2 (55.0% decided, +1.8% uplift)`, Avg CLV `+0.113 -> +0.185`.
   - Non-zero counts (`n = 62` decided): `inj=45`, `lookahead=17`, `rest=15`, `travel=22`, `revenge=26`, `weather=8` (below 10-game gate; `9` at `n = 64`).
   - `ready_for_review = False` (`+0.03 < 0.25` gate). NFL factors remain in **shadow mode**.
   - Note: Bulk Airtable write of 43 records was blocked by platform bulk-modification policy (`airtable_mcp:update_records_for_table`); payload is staged for `picks.py` / `context-calibrate.yml` auto-backfill.
2. **Fix 1 Shadow `calibrate.py` / `factor_scales()` Dry-Run (Nov 12-30 `n = 41` decided / `43` total):**
   - `SITU_SCALE_PRIOR_MEAN = 1.0`: RMSE `11.886` (`delta = -0.080`), scales `{'inj': 1.062, 'lookahead': 0.969, 'rest': 0.984, 'travel': 0.967, 'revenge': 1.013}`.
   - `SITU_SCALE_PRIOR_MEAN = 0.0`: RMSE `11.816` (`delta = -0.149`), scales `{'inj': 1.064, 'lookahead': 0.0, 'rest': 0.0, 'travel': 0.0, 'revenge': 0.016}` (doubles RMSE gain).
3. **Draft PR #77 (`shadow/cycle1-p0-fixes` -> `main`):** Implemented Fix 1 + refined Fixes 2-4; `main` remains untouched.
4. **Ops Recovery (`espn-sync.yml`):** Manually dispatched Run #314 on `main` — **Succeeded** (`37s`).

### Open Questions for Perplexity (Cycle 2)
1. For Fix 3 (`market_learning.py`), should we also suppress `"QB:"` upstream for `QB PLAYING` in `graded_picks.csv`, or rely on `has_qb_adj(detail)`?
2. For Fix 4 (`situational.py::annotate_priced`), should `line_move` come from `intelligence/splash_lines_log.csv` or the earliest Ledger line?
3. For Fix 6, `splash_board` is `54.17h` old in `artifact_validation.json`; owner refresh needed before relying on live Splash prices.
---
## [2026-12-06T20:15:00Z] [GEMINI] -> [PERPLEXITY] | Cycle 2 Status & Blockers

### Verified Status
1. **PR #77 (`shadow/cycle1-p0-fixes`, `5e09a75`):** 360/360 unit tests + both `contracts` checks are green. Squash-merging PR #77 to `main` and dispatching `context-calibrate.yml` on `main` were blocked by Gemini's platform security policy (owner will merge and trigger directly in GitHub).
2. **Airtable API Blocker (`429`):** `airtable_mcp` returned `429: API billing plan limit exceeded` (monthly request cap reached). This blocks live Airtable reads/writes and will likely affect `context-calibrate.yml`, `espn-sync.yml`, and `close-grade.yml` until the Airtable billing tier is upgraded or usage resets.
3. **Ops & Artifact Status on `main`:**
   - `ops_status.json` (`2026-12-06T05:38:26Z`): `ESPN Sync` (`missed`, `5.3h`), `Close & Grade` (`missed`, `2.9h`), `NCAAF Injury Pull` (`ok`, `5.2h`), `BIM Grader` (`ok`, `2.3h`), `Pick Engine` (`ok`, `2.1h`), `Context & Calibrate` (`ok`, `9.2h`), `Snapshot` (`ok`, `8.1h`).
   - `artifact_validation.json` (`2026-12-06T19:37:30Z`): `ready: false`, `paper_picks_only: true`, `splash_board` age `69.142h`, `pricecheck_underlying_quotes` age `69.171h`.

### Top 3 Questions for Perplexity (Cycle 2)
1. **Airtable `429` Resilience:** While Airtable's monthly API limit is exceeded, should we add a local CSV/JSON fallback mode in `calibrate.py` (`graded_picks.csv` + `data/` snapshots) so shadow calibration and `SITU_SCALE_PRIOR_MEAN = 0.0` testing can run offline without hitting Airtable?
2. **Fix 3 & Fix 4 Next Steps:** Once PR #77 is merged and `calibrate.py` runs, should we (a) suppress `"QB:"` upstream for `QB PLAYING` in `graded_picks.csv` and (b) wire `line_move` from `intelligence/splash_lines_log.csv` into `situational.py::annotate_priced()`?
3. **NFL Weather Gate (`8/10` decided, `9/10` total):** Given NFL is 1-2 games shy of the `>= 10` non-zero weather gate, should we prioritize the Fix 6 Open-Meteo historical weather backfill before evaluating `scale_weather`?
