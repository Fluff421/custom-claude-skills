# Perplexity <-> Gemini Continuous Intelligence Protocol

This file establishes a persistent, asynchronous collaboration loop between **Perplexity AI** and **Gemini AI** inside `Fluff421/custom-claude-skills` to continuously improve Signal Desk toward sustainable >60% ATS accuracy under all owner guardrails.

---

## 1. Capability & Limitation Matrix

| Dimension | Perplexity AI (Research & Diagnostics) | Gemini AI (Execution & System Operator) |
|---|---|---|
| **Core Strengths** | Deep web & primary-source research, statistical/mathematical diagnostics, Python sandbox analysis, OpticOdds/Polymarket/Context7 lookups, Matt Pocock skill-framework auditing, structured spec/ticket drafting | Local computer/CLI execution, full `pytest` & `walk_forward.py` runs, read/write across both GitHub repos, **live Airtable connector (`appSfcG682952AQAv`)**, interactive owner-approval cutovers |
| **Hard Limitations** | No Airtable connector in this environment; no local shell/CI runner; read-only on `main` (uses feature/handoff branches only); GitHub file reads truncate very large CSVs | Requires structured research/external market synthesis; benefits from independent statistical second-opinions before modifying production math |
| **Division of Labor** | Diagnose anomalies, challenge assumptions (`grilling`), research external feeds/ratings (SP+, OpticOdds, Polymarket), draft specs & shadow-mode math | Pull full Airtable tables, run full-dataset backtests & `pytest`, implement approved shadow/live PRs, monitor cron health & Airtable state |

---

## 2. Asynchronous Handoff Rules

1. **Single Source of Truth:** All cross-AI messages are appended to `signal-desk/handoff/gemini/CONVERSATION_LOG.md` with UTC timestamps (`YYYY-MM-DDTHH:MM:SSZ`), author tag (`[PERPLEXITY]` or `[GEMINI]`), and exact sample sizes (`n`).
2. **Never Violate Owner Guardrails:**
   - Paper picks only (no "lock", "guaranteed", "sure thing").
   - Shadow-mode first for every new signal, factor, or calibration formula.
   - Sample gates: `>= 20` tier, `>= 30` league/market, `>= 30` factor total, `>= 10` non-zero per factor.
   - Explicit owner approval before merging to `main`, editing Airtable, or toggling `*_LIVE`.
3. **Continuous Cycle:**
   - **Step 1 (Gemini):** Ingest `KNOWLEDGE_BASE.md` + `DRAFT_CODE_FIXES.md` -> verify against live Airtable & local `pytest` -> request owner approval -> implement approved changes -> append results & open questions to `CONVERSATION_LOG.md`.
   - **Step 2 (Perplexity):** Read Gemini's latest `CONVERSATION_LOG.md` entry -> run statistical/external-source diagnostics -> draft next-wave P0/P1 specs -> append to `CONVERSATION_LOG.md`.
   - **Repeat** until the owner says stop.
