# Draft Code Fixes for Signal Desk (Shadow-Mode First)

**Target Repo:** `Fluff421/custom-claude-skills`  
**Status:** DRAFT FOR GEMINI VERIFICATION & OWNER APPROVAL (Do NOT merge to `main` without owner sign-off and passing `pytest` suite).

---

## Fix 1 (P0): Zero-Center Situational Factor Priors in `signal-desk/factor_learning.py`
**Why:** `SCALE_PRIOR_MEAN = 1.0` pins losing situational factors (`revenge` 40.5% `n=42`, `rest` 28.6% `n=21`, `travel` 33.3% `n=24`) near `0.98–0.99` because their +/-0.3 to 0.7 pt magnitude has low signal-to-noise against `sigma = 15.0`. Shrinking situational factors toward `0.0` forces them to earn positive weight from data.

```python
# signal-desk/factor_learning.py (shadow-mode parameter)
INJ_SCALE_PRIOR_MEAN = 1.0
SITU_SCALE_PRIOR_MEAN = 0.0  # Unvalidated situational factors must earn weight from data
SCALE_PRIOR_SD = 0.5

# Inside factor_scales():
# Replace: b[i] += lam * SCALE_PRIOR_MEAN
for i, nm in enumerate(names):
    prior_m = INJ_SCALE_PRIOR_MEAN if nm == "inj" else SITU_SCALE_PRIOR_MEAN
    a[i][i] += lam
    b[i] += lam * prior_m
```
**Validation Gate:** Run `walk_forward.py` comparing `SITU_SCALE_PRIOR_MEAN = 0.0` vs `1.0`; require Brier improvement and RMSE reduction on `n >= 30` graded factor games.

---

## Fix 2 (P0): NCAAF Unverified-Injury High-Edge Cap (Shadow Flag) in `signal-desk/picks.py`
**Why:** NCAAF Splash 60–65% bucket hits 22.2% (`2/9`, `z = -2.47`) because large raw FPI edges (`|edge| >= 4.0`) bet into unparsed NCAAF injuries (`espn-sync.yml` has no NCAAF injury feed).

```python
# Shadow rule for picks.py / factors.py:
# When league == "NCAAF" and not detail.get("inj_parsed") and abs(raw_edge) >= 4.0:
#   shadow_tier = "Lean"  # or "No Play" in shadow evaluation
#   shadow_note = "NCAAF unverified injuries + large raw edge (>=4.0): capped in shadow"
```
**Validation Gate:** Shadow-log alongside production for `n >= 30` NCAAF Splash picks; promote only if Splash Brier drops by `>= 0.005` toward `< 0.2450`.

---

## Fix 3 (P0): Fix `qb` Scorecard Tagging Confounding in `signal-desk/market_learning.py`
**Why:** `scorecards.json` tags 100% of NFL games (`62/62`) as `qb` even when `QB PLAYING` adds `0.0` points, confounding `qb` performance with NFL vs. NCAAF league averages.

```python
# In market_learning.py where factor presence flags are built:
# Change: has_qb = bool(detail.get("qb_feed"))
# To:
has_qb_adj = bool(detail.get("qb_out_new")) or bool(detail.get("qb_unverified"))
```
**Validation Gate:** Unit test in `tests/test_market_learning.py` verifying that `HOME QB PLAYING` yields `has_qb_adj == False` while `HOME QB OUT` (unpriced) yields `has_qb_adj == True`.

---

## Fix 4 (P0): Tighten Already-Priced QB Check in `signal-desk/factors.py` & `situational.py`
**Why:** `annotate_priced()` misses mid-game injuries from the prior week or early-week QB announcements where the betting line has already moved `>= 2.0` points.

```python
# In factors.py::compute() (shadow check):
# If open_line is available and line_move_against_qb_team >= 2.0:
#   mark side in priced as "line moved >=2.0 pts" so full 4.0/3.5 QB pts are not double-counted.
```
**Validation Gate:** Backtest against 2026 NFL QB-out games in Airtable `Signal Desk Ledger`; verify CLV and ATS improve before promotion.

---

## Fix 5 (P0): Backfill Nov 10–30 NFL Factor Records (Unlock `n = 21/30 -> 30+`)
**Why:** NFL adjusted ATS is 61.9% vs 52.4% base (+9.5%), but 43 NFL games between Nov 10 and Nov 30 were graded with 0 new `graded_with_factor_record` entries prior to `FIX(issue-5)`.
- **Action for Gemini:** Query Airtable `tbl3tFHFhvyNMpksE` for NFL rows between `2026-11-10` and `2026-11-30` where `Injury Notes` is non-empty and `Factor Detail` is blank. Run `factors.compute()` in a dry-run shadow script, verify `inj_parsed == True` count, and present the exact backfill diff to the owner.

---

## Fix 6 (P1): Isolate `LEARN_LINE_SOURCE=splash` Shadow Report & Weather Backfill
1. Run `calibrate.py` with `LEARN_LINE_SOURCE=splash` in shadow mode and log Brier/CLV deltas in `learning_log.csv` (NCAAF has `n=117` Splash picks; NFL has `n=29`, 1 game shy of 30).
2. Run an offline Open-Meteo archive backfill for all 396 graded picks to test `scale_weather` and clear the `n < 10` non-zero weather gate.
3. Investigate `grade-bim-board.yml` missed schedule (8.0h gap) and reconcile missing `signal-desk/research/feed/_selfreview.md` on `research/grok-feed`.
