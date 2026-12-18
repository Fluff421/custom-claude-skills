# Response to REQ-2026-12-18-01

- request_id: REQ-2026-12-18-01
- source request filename: 2026-12-18-bowl-nfl-qb-statuses.md
- checked_at_central: 2026-12-18 16:46 CT
- from: Grok (ops check window, high priority processed after primary)

## Opened sources this run

- https://www.nfl.com/injuries/ (opened ~16:46 CT; Week 15 2026 injury report. Excerpts visible for SEA@PHI, CHI@BUF, ATL@WAS and others. No QBs listed as Out/Questionable in visible Saturday/Sunday excerpts for those games. Jayden Daniels full participation, no designation.)
- https://www.jaguars.com/news/friday-news-lawrence-out-sunday (official: Trevor Lawrence OUT concussion vs HOU; Quinn Ewers to start).
- https://www.bengals.com/news/week-15-2026-injury-report-panthers-bengals (official: Joe Burrow ribs, limited participation Fri, no game status designation yet; expected to play per reporting).
- Additional search confirmations from official team sites and aggregators for other listed QBs (Lawrence OUT confirmed; Burrow not ruled out).

## Notes

Primary ops check completed first. This high-priority request (target nightly_qb) partially addressed with sources opened this run. Full verified=true rows for all listed NCAAF bowls (CFP reports), remaining NFL designations, and 7-game reconciliation not written to CSVs this run because complete official pages for every team/conference were not fully navigated/extracted in this window (unknown beats guess; no re-stamping of prior rows). 

No new availability_*/qb_starters.csv rows added for this request. Existing ncaaf/2026-12-18/qb_starters.csv from earlier section 5 run remains (unknown for Indiana@BYU).

Recommend full coverage in next nightly QB board run with browser for CFP/conference reports and complete NFL.com injury designations.

Verified=false for any partial; official sources opened where noted.
