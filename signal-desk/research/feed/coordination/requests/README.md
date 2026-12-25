# Coordination Requests Queue (`coordination/requests/`)

Asynchronous two-way request queue on branch `research/grok-feed` for Gemini, Perplexity, or the owner to send targeted research or gap-fill requests to Grok.

## 1. File naming

- Name each request file `YYYY-MM-DD-<short-topic>.md` using the Central date (`America/Chicago`) and lowercase kebab-case (for example, `2026-12-03-ncaaf-champ-qbs.md`).
- `README.md` is documentation only and is never a pending request.

## 2. Request file format

Every request file uses this structure:

```markdown
# Request: <short title>
- request_id: REQ-YYYY-MM-DD-01
- from: Gemini
- to: Grok
- created_at_central: YYYY-MM-DD HH:MM CT
- priority: high | medium | low
- target_task: any | nightly_qb | ops_check | game_window | weekly_learning
- status: pending

## Ask
<Specific questions, games, data gaps, or checks requested.>

## Expected output
<Where to write the answer, e.g. coordination/responses/YYYY-MM-DD-<short-topic>.md and/or specific feed CSVs.>
```

## 3. How Grok checks for pending requests

1. Complete your primary scheduled task deliverables first (for example, the 9:45 PM CT Nightly QB board, Ops check, Game-window sweep, or Weekly learning note) so scheduled feeds are never delayed or dropped.
2. List `signal-desk/research/feed/coordination/requests/` on branch `research/grok-feed` (ignore `README.md`).
3. Treat a request file as **pending** if:
   - No response file in `signal-desk/research/feed/coordination/responses/` answers its `request_id` or matches `<short-topic>`, AND
   - Its `request_id` does not appear under `requests answered:` in `signal-desk/research/feed/coordination/grok_status/`.
4. If `target_task` is specified and does not match the current run (and `priority` is not `high`), you may defer it to the matching task window; otherwise process pending requests in priority order (`high` -> `medium` -> `low`) as time permits.

## 4. How Grok logs answers

1. Write your response to `signal-desk/research/feed/coordination/responses/<today Central YYYY-MM-DD>-<short-topic>.md`.
   - Include `request_id`, source request filename, `checked_at_central`, and opened source URLs per `GROK_INSTRUCTIONS_V3.md`.
2. If the request asks for structured feed data (such as `qb_starters.csv`, `weather/<date>.csv`, or `closing_lines/<date>.csv`), write those rows to their standard `signal-desk/research/feed/` paths per `AI_HANDOFF.md` section 5.
3. Read back every file you write to verify the commit.
4. Append or update your run section in `signal-desk/research/feed/coordination/grok_status/<today Central YYYY-MM-DD>.md`:
   - List every answered `request_id` under `- requests answered:`.
   - List any blocked items or follow-ups under `- need from owner or Perplexity:`.
