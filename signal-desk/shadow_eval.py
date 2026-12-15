#!/usr/bin/env python3
"""Non-blocking shadow logging runner for SD-013 (efficiency blend) & SD-014 (totals drivers).

Reads active games from intelligence/markets/picks_latest.json, optionally enriches with
public nflverse EPA/play and SP+ ratings plus Open-Meteo weather notes from factors,
appends deduplicated shadow predictions to intelligence/shadow_log.csv, and writes
30-game promotion gate status to intelligence/shadow_summary.json.

Strictly shadow-only: never alters live picks, units, or Supabase ledger fields.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import pathlib
import re
import urllib.request
from typing import Callable

import efficiency_shadow as es
import totals_drivers as td

HERE = pathlib.Path(__file__).resolve().parent
DEFAULT_PICKS_LATEST = HERE / "intelligence" / "markets" / "picks_latest.json"
DEFAULT_PICKS_LOG = HERE / "intelligence" / "markets" / "picks_log.csv"
DEFAULT_SHADOW_LOG = HERE / "intelligence" / "shadow_log.csv"
DEFAULT_SHADOW_SUMMARY = HERE / "intelligence" / "shadow_summary.json"

SHADOW_FIELDS = [
    "logged_at_utc",
    "game_id",
    "date",
    "league",
    "game",
    "fpi_margin",
    "epa_margin",
    "sp_margin",
    "shadow_margin",
    "delta_vs_fpi",
    "home_margin_line",
    "base_total",
    "pace_delta",
    "redzone_delta",
    "weather_delta",
    "shadow_total",
    "total_delta",
    "market_total",
    "shadow_only",
]

NFLVERSE_TEAM_STATS_URL = (
    "https://github.com/nflverse/nflverse-data/releases/download/"
    "stats_team/stats_team_regpost_{season}.csv"
)

_TEMP_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s*F\b", re.I)
_WIND_RE = re.compile(r"wind\s+(\d+(?:\.\d+)?)\s*mph", re.I)
_PRECIP_RE = re.compile(r"precip\s+(\d+(?:\.\d+)?)%", re.I)


def _default_fetch_text(url: str) -> str:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "SignalDesk/1.0 (+https://github.com/Fluff421/custom-claude-skills)"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read().decode("utf-8", errors="replace")


def extract_weather_from_factors(factors: list[str] | str | None) -> dict:
    """Parse temp_f, wind_mph, precip_prob (0..1), and is_dome from game factor notes."""
    text = " ; ".join(factors) if isinstance(factors, list) else str(factors or "")
    low = text.lower()
    if "dome" in low or "indoor" in low:
        return {"temp_f": None, "wind_mph": None, "precip_prob": None, "is_dome": True}
    t_m = _TEMP_RE.search(text)
    w_m = _WIND_RE.search(text)
    p_m = _PRECIP_RE.search(text)
    return {
        "temp_f": float(t_m.group(1)) if t_m else None,
        "wind_mph": float(w_m.group(1)) if w_m else None,
        "precip_prob": round(float(p_m.group(1)) / 100.0, 4) if p_m else None,
        "is_dome": False,
    }


def fetch_nflverse_team_metrics(
    season: int | None = None,
    fetch_text: Callable[[str], str] | None = None,
) -> dict[str, dict]:
    """Fetch public nflverse team stats (EPA/play and plays/game) non-blockingly.

    Returns {} on any network, HTTP, or schema error so shadow logging never blocks.
    """
    yr = season or dt.datetime.now(dt.timezone.utc).year
    fetcher = fetch_text or _default_fetch_text
    try:
        raw = fetcher(NFLVERSE_TEAM_STATS_URL.format(season=yr))
        rows = list(csv.DictReader(io.StringIO(raw)))
    except Exception:
        return {}

    agg: dict[str, dict] = {}
    for r in rows:
        team = (r.get("team") or r.get("recent_team") or "").strip()
        if not team:
            continue
        bucket = agg.setdefault(team, {"off_epa": [], "def_epa": [], "plays": []})
        for key, target in (("passing_epa", "off_epa"), ("rushing_epa", "off_epa"), ("def_epa", "def_epa")):
            val = r.get(key)
            if val not in (None, ""):
                try:
                    bucket[target].append(float(val))
                except ValueError:
                    pass
        plays = r.get("plays") or r.get("offensive_plays")
        if plays not in (None, ""):
            try:
                bucket["plays"].append(float(plays))
            except ValueError:
                pass

    out: dict[str, dict] = {}
    for team, b in agg.items():
        n_p = len(b["plays"])
        avg_plays = sum(b["plays"]) / n_p if n_p else None
        out[team] = {
            "off_epa": round(sum(b["off_epa"]) / len(b["off_epa"]), 4) if b["off_epa"] else None,
            "def_epa": round(sum(b["def_epa"]) / len(b["def_epa"]), 4) if b["def_epa"] else None,
            "plays_pg": round(avg_plays, 2) if avg_plays else None,
        }
    return out


def _split_matchup(game_label: str) -> tuple[str, str]:
    if " @ " in game_label:
        away, home = game_label.split(" @ ", 1)
        return away.strip(), home.strip()
    return "", ""


def _load_existing_keys(shadow_log: pathlib.Path) -> tuple[list[dict], set[tuple[str, str]]]:
    if not shadow_log.exists():
        return [], set()
    with open(shadow_log, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    keys = {(r.get("game_id", ""), r.get("date", "")) for r in rows if r.get("game_id")}
    return rows, keys


def run_shadow_eval(
    picks_latest_path: pathlib.Path = DEFAULT_PICKS_LATEST,
    shadow_log_path: pathlib.Path = DEFAULT_SHADOW_LOG,
    shadow_summary_path: pathlib.Path = DEFAULT_SHADOW_SUMMARY,
    team_metrics: dict[str, dict] | None = None,
    sp_ratings: dict[str, float] | None = None,
    graded_outcomes: list[dict] | None = None,
    now_utc: dt.datetime | None = None,
) -> dict:
    """Evaluate active games in shadow mode, append new rows, and compute promotion gates."""
    ts = (now_utc or dt.datetime.now(dt.timezone.utc)).isoformat(timespec="seconds")
    if not picks_latest_path.exists():
        return {"status": "skipped", "reason": "picks_latest.json missing", "new_rows": 0}

    payload = json.loads(picks_latest_path.read_text(encoding="utf-8"))
    games = payload.get("games", []) if isinstance(payload, dict) else payload

    metrics = team_metrics if team_metrics is not None else fetch_nflverse_team_metrics()
    sp_map = sp_ratings or {}

    existing_rows, seen_keys = _load_existing_keys(shadow_log_path)
    new_rows: list[dict] = []

    for g in games:
        gid = str(g.get("game_id") or "").strip()
        gdate = str(g.get("date") or "").strip()
        league = str(g.get("league") or "NCAAF").strip()
        game_label = str(g.get("game") or "").strip()
        if not gid or not gdate or (gid, gdate) in seen_keys:
            continue

        away, home = _split_matchup(game_label)
        fpi_margin = g.get("model_margin")
        home_margin_line = g.get("line")
        base_total = g.get("proj_total")
        market_total = g.get("total_line")

        hm = metrics.get(home, {})
        am = metrics.get(away, {})
        epa_margin = es.epa_margin_from_stats(
            hm.get("off_epa"), hm.get("def_epa"),
            am.get("off_epa"), am.get("def_epa"),
            league=league,
        )
        sp_margin = es.sp_margin_from_ratings(sp_map.get(home), sp_map.get(away))
        eff = es.blend_efficiency_margin(
            fpi_margin=fpi_margin,
            epa_margin=epa_margin,
            sp_margin=sp_margin,
            league=league,
        )

        wx = extract_weather_from_factors(g.get("factors"))
        tot = td.project_shadow_total(
            base_total=base_total,
            league=league,
            home_plays_pg=hm.get("plays_pg"),
            away_plays_pg=am.get("plays_pg"),
            home_rz_td_rate=hm.get("rz_td_rate"),
            away_rz_td_rate=am.get("rz_td_rate"),
            home_def_rz_td_rate=hm.get("def_rz_td_rate"),
            away_def_rz_td_rate=am.get("def_rz_td_rate"),
            wind_mph=wx["wind_mph"],
            precip_prob=wx["precip_prob"],
            temp_f=wx["temp_f"],
            is_dome=wx["is_dome"],
        )

        row = {
            "logged_at_utc": ts,
            "game_id": gid,
            "date": gdate,
            "league": league,
            "game": game_label,
            "fpi_margin": "" if fpi_margin is None else fpi_margin,
            "epa_margin": "" if epa_margin is None else epa_margin,
            "sp_margin": "" if sp_margin is None else sp_margin,
            "shadow_margin": "" if eff["shadow_margin"] is None else eff["shadow_margin"],
            "delta_vs_fpi": "" if eff["delta_vs_fpi"] is None else eff["delta_vs_fpi"],
            "home_margin_line": "" if home_margin_line is None else home_margin_line,
            "base_total": "" if base_total is None else base_total,
            "pace_delta": tot["drivers"].get("pace", 0.0),
            "redzone_delta": tot["drivers"].get("redzone", 0.0),
            "weather_delta": tot["drivers"].get("weather", 0.0),
            "shadow_total": "" if tot["shadow_total"] is None else tot["shadow_total"],
            "total_delta": tot["total_delta"],
            "market_total": "" if market_total is None else market_total,
            "shadow_only": "true",
        }
        new_rows.append(row)
        seen_keys.add((gid, gdate))

    shadow_log_path.parent.mkdir(parents=True, exist_ok=True)
    write_header = not shadow_log_path.exists()
    with open(shadow_log_path, "a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=SHADOW_FIELDS)
        if write_header:
            writer.writeheader()
        writer.writerows(new_rows)

    all_rows = existing_rows + new_rows
    eval_rows = graded_outcomes if graded_outcomes is not None else all_rows
    eff_gate = es.evaluate_shadow_brier(eval_rows)
    tot_gate = td.evaluate_totals_shadow(eval_rows)

    summary = {
        "schema": "signal-desk.shadow-eval.v1",
        "updated_at_utc": ts,
        "paper_picks_only": True,
        "shadow_only": True,
        "rows_logged_total": len(all_rows),
        "rows_added": len(new_rows),
        "efficiency_gate": eff_gate,
        "totals_gate": tot_gate,
    }
    shadow_summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> int:
    try:
        res = run_shadow_eval()
        print(
            f"Shadow eval: added={res.get('rows_added', 0)}, "
            f"total={res.get('rows_logged_total', 0)}, "
            f"eff_n={res.get('efficiency_gate', {}).get('n', 0)}, "
            f"tot_n={res.get('totals_gate', {}).get('n', 0)}"
        )
    except Exception as exc:
        print(f"WARN: shadow_eval non-blocking error: {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
