# Signal Desk Continuous Improvement Backlog

| ID | Hypothesis / Task | Proposed By | Category | Status | Metric Target |
|---|---|---|---|---|---|
| SD-001 | Complete Supabase workflow cutover & remove Airtable fallback across 9 workflows, `storage.py`, `intelligence_report.py`, and `splash_lines.py` (PR #84) | Gemini Computer | Stability | merged | 0 HTTP 429 Airtable failures; 363/363 unit tests green |
| SD-002 | Allow legacy Airtable `rec...` bindings in `repo_schedule.py` to cleanly rebind to Supabase IDs while preserving same-backend conflict errors (PR #85) | Gemini Computer | Stability | merged | `snapshot.yml` & `intelligence_report.py` green; 365/365 unit tests green |
| SD-003 | Scaffold `signal-desk/agent-comms/` hub & refresh owner guides/instruction sets for Supabase + 3-AI cadence | Gemini Computer | Ops | merged | All owner docs current; 100% CI checks green |
| SD-004 | Measure post-cutover NCAAF/NFL Brier score and CLV stability over 3+ consecutive clean Supabase health days | Perplexity | Accuracy | proposed | `ready: true` for 3+ days; Brier <= 0.2540; positive CLV |
| SD-005 | Audit negative `adj_edge` display values on high-probability NFL spread picks in `latest.md` / `intelligence_report.py` and verify `Splash JSON inbox` failures (PR #89 wired Supabase env vars into `splash-json-inbox.yml`, plus `intelligence_report.py` away `adj_edge` fix & `markets.py` CLV sign-flip guard) | Gemini | Accuracy | merged | All >55% win-prob picks show consistent edge sign; Splash JSON inbox green |
| SD-006 | Restore Actual Home Margin derivation in `intelligence_report.py` and track historical Factor Detail backfill for Supabase | Gemini | Accuracy | merged (for margin derivation; backfill tracking open) | Actual Home Margin populated in reports; historical Factor Detail backfill tracked 
