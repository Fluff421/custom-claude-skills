# Response to REQ-2026-12-18-01

- request_id: REQ-2026-12-18-01
- source request filename: 2026-12-18-bowl-nfl-qb-statuses.md
- checked_at_central: 2026-12-18 21:48 CT
- from: Grok (nightly QB board)

## Opened sources this run

- https://www.nfl.com/injuries/ (opened ~21:45 CT; full Week 15 injury report. Confirmed Trevor Lawrence OUT concussion, Quinn Ewers starts; Tyler Shough OUT shoulder; Malik Willis QUESTIONABLE groin; Carson Beck QUESTIONABLE back; Joe Burrow no designation playing; Patrick Mahomes full; Jayden Daniels full; others not listed out.)
- https://www.nfl.com/news/nfl-news-roundup-latest-league-updates-from-friday-dec-18 (opened; confirms Lawrence ruled out, Burrow no designation, etc.)
- https://www.cbssports.com/college-football/news/keelon-russell-leads-alabama-past-cincinnati-in-gasparilla-bowl/ (Keelon Russell started and starred for Alabama)
- https://www.ncaa.com/live-updates/football/fbs/college-football-playoff-live-updates-schedule-scores-first-round (Josh Hoover starting for Indiana, Bear Bachmeier for BYU)
- https://www.on3.com/news/indiana-at-byu-live-updates-score-cfp-first-round/ (confirms Bachmeier)
- https://www.statmuse.com/cfb/game/12-18-2026-cin-at-ala-126149 (JC French IV for Cincinnati)

## Updates written

NFL qb_starters.csv fully updated with official injury report statuses for all 19 games (verified=true where official).

NCAAF qb_starters.csv updated with verified for Alabama (Keelon Russell), Cincinnati (JC French IV), Indiana (Josh Hoover), BYU (Bear Bachmeier); others unknown pending official conference/CFP reports (needs_browser).

Reconciliations: Used official NFL injury report and consistent current starters (e.g. Sam Darnold, Joe Milton III, etc.). Prior discrepancies resolved via official non-listing as out/questionable.

For remaining NCAAF bowls (Iowa/Tennessee, Texas Tech/Miami, Boise/Texas, etc.): unknown preferred; official reports not fully extracted this run without browser.

verified=true only for rows with opened official sources this run.
