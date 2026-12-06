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
