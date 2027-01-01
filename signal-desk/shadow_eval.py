#!/usr/bin/env python3
"""Non-blocking shadow logging runner for SD-013 (efficiency blend) & SD-014 (totals drivers).

Reads active games from intelligence/markets/picks_latest.json, enriches with:
  - nflverse public weekly team stats (NFL off/def EPA/play and plays/game)
  - ESPN public team statistics (NFL red-zone TD% & plays/game; NCAAF plays/game)
  - Open-Meteo weather notes already parsed into game factors
  - Optional SP+ ratings if supplied (no public, no-key NCAAF SP+ feed is currently available)

Appends deduplicated shadow predictions to intelligence/shadow_log.csv and writes
30-game promotion gate status + source availability metadata to intelligence/shadow_summary.json.

Strictly shadow-only: never alters live picks, units, calibration gates, or Supabase ledger fields.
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

try:
    from splash_lines import NFL_ABBREV as _SPLASH_NFL_ABBREV
except Exception:
    _SPLASH_NFL_ABBREV = {}

HERE = pathlib.Path(__file__).resolve().parent
DEFAULT_PICKS_LATEST = HERE / "intelligence" / "markets" / "picks_latest.json"
DEFAULT_PICKS_LOG = HERE / "intelligence" / "markets" / "picks_log.csv"
DEFAULT_GRADED_PICKS = HERE / "data" / "graded_picks.csv"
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
    "efficiency_source",
    "totals_source",
]

NFLVERSE_TEAM_STATS_URL = (
    "https://github.com/nflverse/nflverse-data/releases/download/"
    "stats_team/stats_team_week_{season}.csv"
)
ESPN_TEAMS_URL = (
    "https://site.api.espn.com/apis/site/v2/sports/football/{sport}/teams"
)
ESPN_TEAM_STATS_URL = (
    "https://site.api.espn.com/apis/site/v2/sports/football/{sport}/teams/{team_id}/statistics"
)

# nflverse uses "LA" for Los Angeles Rams, while splash_lines.NFL_ABBREV uses "lar".
_NFL_ABBREV_TO_NAME: dict[str, str] = {
    k.upper(): v for k, v in _SPLASH_NFL_ABBREV.items()
}
_NFL_ABBREV_TO_NAME.setdefault("LA", "Los Angeles Rams")
_NFL_ABBREV_TO_NAME.setdefault("LAR", "Los Angeles Rams")
_NFL_ABBREV_TO_NAME.setdefault("WAS", "Washington Commanders")
_NFL_ABBREV_TO_NAME.setdefault("WSH", "Washington Commanders")
_NFL_ABBREV_TO_NAME.setdefault("JAX", "Jacksonville Jaguars")
_NFL_ABBREV_TO_NAME.setdefault("JAC", "Jacksonville Jaguars")

_TEMP_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s*F\b", re.I)
_WIND_RE = re.compile(r"wind\s+(\d+(?:\.\d+)?)\s*mph", re.I)
_PRECIP_RE = re.compile(r"precip\s+(\d+(?:\.\d+)?)%", re.I)


def _norm_name(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _to_float(val) -> float | None:
    if val in (None, ""):
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _default_fetch_text(url: str) -> str:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "SignalDesk/1.0 (+https://github.com/Fluff421/custom-claude-skills)"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _default_fetch_json(url: str) -> dict:
    return json.loads(_default_fetch_text(url))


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


def _nfl_full_name(abbrev_or_name: str) -> str:
    raw = (abbrev_or_name or "").strip()
    if not raw:
        return ""
    return _NFL_ABBREV_TO_NAME.get(raw.upper(), raw)


def resolve_nfl_season(now_utc: dt.datetime | None = None) -> int:
    """Return the active NFL/NCAAF season year (Jan-Jul map to the prior fall's season)."""
    ref = now_utc or dt.datetime.now(dt.timezone.utc)
    return ref.year - 1 if ref.month < 8 else ref.year


def fetch_nflverse_team_metrics(
    season: int | None = None,
    fetch_text: Callable[[str], str] | None = None,
) -> dict[str, dict]:
    """Fetch public nflverse team stats (EPA/play and plays/game) non-blockingly.

    Handles both:
      - Current nflverse weekly schema (stats_team_week_{season}.csv):
        computes true per-play offensive EPA, defensive EPA allowed (from opponent rows),
        and offensive plays/game from attempts + carries + sacks_suffered.
      - Simplified legacy schema (team, passing_epa, rushing_epa, def_epa, plays).

    Keys include both team abbreviation (e.g. "KC") and full name (e.g. "Kansas City Chiefs")
    when resolvable so lookups match picks_latest.json directly.
    Returns {} on any network, HTTP, or schema error so shadow logging never blocks.
    """
    yr = season if season is not None else resolve_nfl_season()
    fetcher = fetch_text or _default_fetch_text
    try:
        raw = fetcher(NFLVERSE_TEAM_STATS_URL.format(season=yr))
        rows = list(csv.DictReader(io.StringIO(raw)))
    except Exception:
        return {}
    if not rows:
        return {}

    sample_cols = set(rows[0].keys())
    has_play_counts = bool({"attempts", "carries"} & sample_cols) and "opponent_team" in sample_cols

    out: dict[str, dict] = {}
    if has_play_counts:
        agg: dict[str, dict] = {}
        for r in rows:
            team = (r.get("team") or r.get("recent_team") or "").strip().upper()
            opp = (r.get("opponent_team") or "").strip().upper()
            if not team:
                continue
            att = _to_float(r.get("attempts")) or 0.0
            car = _to_float(r.get("carries")) or 0.0
            sacks = _to_float(r.get("sacks_suffered")) or 0.0
            off_plays = att + car + sacks
            pass_epa = _to_float(r.get("passing_epa"))
            rush_epa = _to_float(r.get("rushing_epa"))
            has_epa = pass_epa is not None or rush_epa is not None
            off_epa_sum = (pass_epa or 0.0) + (rush_epa or 0.0)

            b = agg.setdefault(
                team,
                {"games": 0, "off_plays": 0.0, "off_epa_sum": 0.0, "off_epa_plays": 0.0,
                 "def_epa_sum": 0.0, "def_epa_plays": 0.0},
            )
            if off_plays > 0:
                b["games"] += 1
                b["off_plays"] += off_plays
                if has_epa:
                    b["off_epa_sum"] += off_epa_sum
                    b["off_epa_plays"] += off_plays
            if opp and off_plays > 0 and has_epa:
                ob = agg.setdefault(
                    opp,
                    {"games": 0, "off_plays": 0.0, "off_epa_sum": 0.0, "off_epa_plays": 0.0,
                     "def_epa_sum": 0.0, "def_epa_plays": 0.0},
                )
                ob["def_epa_sum"] += off_epa_sum
                ob["def_epa_plays"] += off_plays

        for abbrev, b in agg.items():
            entry = {
                "off_epa": round(b["off_epa_sum"] / b["off_epa_plays"], 4) if b["off_epa_plays"] > 0 else None,
                "def_epa": round(b["def_epa_sum"] / b["def_epa_plays"], 4) if b["def_epa_plays"] > 0 else None,
                "plays_pg": round(b["off_plays"] / b["games"], 2) if b["games"] > 0 else None,
                "source": "nflverse",
            }
            out[abbrev] = entry
            full = _nfl_full_name(abbrev)
            if full and full != abbrev:
                out[full] = entry
        return out

    # Fallback parser for simplified CSV fixtures (team, passing_epa, rushing_epa, def_epa, plays).
    agg_legacy: dict[str, dict] = {}
    for r in rows:
        team = (r.get("team") or r.get("recent_team") or "").strip()
        if not team:
            continue
        bucket = agg_legacy.setdefault(team, {"off_epa": [], "def_epa": [], "plays": []})
        for key, target in (("passing_epa", "off_epa"), ("rushing_epa", "off_epa"), ("def_epa", "def_epa")):
            val = _to_float(r.get(key))
            if val is not None:
                bucket[target].append(val)
        plays = _to_float(r.get("plays") or r.get("offensive_plays"))
        if plays is not None:
            bucket["plays"].append(plays)

    for team, b in agg_legacy.items():
        n_p = len(b["plays"])
        avg_plays = sum(b["plays"]) / n_p if n_p else None
        entry = {
            "off_epa": round(sum(b["off_epa"]) / len(b["off_epa"]), 4) if b["off_epa"] else None,
            "def_epa": round(sum(b["def_epa"]) / len(b["def_epa"]), 4) if b["def_epa"] else None,
            "plays_pg": round(avg_plays, 2) if avg_plays else None,
            "source": "nflverse",
        }
        out[team] = entry
        full = _nfl_full_name(team)
        if full and full != team:
            out[full] = entry
    return out


def parse_espn_team_stats(payload: dict) -> dict:
    """Extract plays_pg and rz_td_rate (decimal in (0, 1]) from an ESPN team statistics payload."""
    stat_map: dict[str, float] = {}
    categories = payload.get("results", {}).get("stats", {}).get("categories", []) or []
    for cat in categories:
        for stat in cat.get("stats", []) or []:
            name = str(stat.get("name") or "").strip()
            val = _to_float(stat.get("value"))
            if name and val is not None:
                stat_map[name] = val

    games = stat_map.get("gamesPlayed")
    total_plays = stat_map.get("totalOffensivePlays")
    plays_pg = round(total_plays / games, 2) if games and games > 0 and total_plays and total_plays > 0 else None

    rz_pct = stat_map.get("redzoneTouchdownPct")
    # ESPN returns 0.0 for NCAAF where red-zone TD% is not published; treat 0.0 as unavailable.
    rz_td_rate = round(rz_pct / 100.0, 4) if rz_pct is not None and 0.0 < rz_pct <= 100.0 else None
    return {
        "plays_pg": plays_pg,
        "rz_td_rate": rz_td_rate,
        "games_played": int(games) if games and games > 0 else None,
    }


def _build_espn_team_id_index(payload: dict) -> dict[str, str]:
    index: dict[str, str] = {}
    sports = payload.get("sports") or []
    if not sports:
        return index
    leagues = sports[0].get("leagues") or []
    if not leagues:
        return index
    for item in leagues[0].get("teams") or []:
        t = item.get("team") or {}
        tid = str(t.get("id") or "").strip()
        if not tid:
            continue
        for field in ("displayName", "shortDisplayName", "location", "name", "abbreviation"):
            val = t.get(field)
            if val:
                index.setdefault(_norm_name(str(val)), tid)
    return index


def fetch_espn_team_metrics(
    league: str,
    team_names: list[str],
    fetch_json: Callable[[str], dict] | None = None,
) -> dict[str, dict]:
    """Fetch public ESPN team pace (plays/game) and NFL red-zone TD% for requested teams only.

    Returns {} on any network/API error so shadow logging stays non-blocking.
    """
    unique_names = sorted({n.strip() for n in team_names if n and n.strip()})
    if not unique_names:
        return {}
    sport = "nfl" if league.upper() == "NFL" else "college-football"
    list_url = (
        f"{ESPN_TEAMS_URL.format(sport=sport)}?limit=50"
        if sport == "nfl"
        else f"{ESPN_TEAMS_URL.format(sport=sport)}?groups=80&limit=1000"
    )
    fetcher = fetch_json or _default_fetch_json
    try:
        teams_payload = fetcher(list_url)
    except Exception:
        return {}
    id_index = _build_espn_team_id_index(teams_payload)
    if not id_index:
        return {}

    out: dict[str, dict] = {}
    fetched_by_id: dict[str, dict] = {}
    for name in unique_names:
        tid = id_index.get(_norm_name(name))
        if not tid:
            continue
        if tid in fetched_by_id:
            stats = fetched_by_id[tid]
        else:
            try:
                raw = fetcher(ESPN_TEAM_STATS_URL.format(sport=sport, team_id=tid))
                stats = parse_espn_team_stats(raw)
            except Exception:
                stats = {}
            fetched_by_id[tid] = stats
        if stats.get("plays_pg") is not None or stats.get("rz_td_rate") is not None:
            out[name] = {**stats, "source": "espn"}
    return out


def _merge_team_metrics(base: dict[str, dict], overlay: dict[str, dict]) -> dict[str, dict]:
    """Merge non-None stats from overlay into base without overwriting existing EPA/play values."""
    merged: dict[str, dict] = {k: dict(v) for k, v in base.items()}
    for team, vals in overlay.items():
        cur = merged.setdefault(team, {})
        for k, v in vals.items():
            if k == "source":
                continue
            if v is not None and cur.get(k) is None:
                cur[k] = v
    return merged


def _split_matchup(game_label: str) -> tuple[str, str]:
    if " @ " in game_label:
        away, home = game_label.split(" @ ", 1)
        return away.strip(), home.strip()
    return "", ""


def _lookup_team_metrics(metrics: dict[str, dict], team_name: str) -> dict:
    if not team_name:
        return {}
    if team_name in metrics:
        return metrics[team_name]
    norm = _norm_name(team_name)
    for k, v in metrics.items():
        if _norm_name(k) == norm:
            return v
    return {}


def _load_existing_rows(shadow_log: pathlib.Path) -> tuple[list[dict], dict[tuple[str, str], int]]:
    if not shadow_log.exists():
        return [], {}
    with open(shadow_log, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    index: dict[tuple[str, str], int] = {}
    for idx, r in enumerate(rows):
        gid = (r.get("game_id") or "").strip()
        gdate = (r.get("date") or "").strip()
        if gid:
            index[(gid, gdate)] = idx
    return rows, index


def _load_graded_keys(
    graded_outcomes: list[dict] | None,
    picks_log_path: pathlib.Path | None = DEFAULT_PICKS_LOG,
) -> set[tuple[str, str]]:
    keys: set[tuple[str, str]] = set()
    if graded_outcomes is not None:
        for r in graded_outcomes:
            gid = str(r.get("game_id") or "").strip()
            gdate = str(r.get("date") or "").strip()
            if gid and gdate:
                keys.add((gid, gdate))
        return keys
    if picks_log_path and picks_log_path.exists():
        try:
            with open(picks_log_path, newline="", encoding="utf-8") as fh:
                for r in csv.DictReader(fh):
                    raw_gids = str(r.get("game_ids") or r.get("game_id") or "").strip()
                    gdate = str(r.get("date") or "").strip()
                    res = str(r.get("result") or r.get("outcome") or "").strip().lower()
                    if raw_gids and gdate and res in ("win", "loss", "push", "w", "l", "p"):
                        for gid in raw_gids.split("+"):
                            gid = gid.strip()
                            if gid:
                                keys.add((gid, gdate))
        except Exception:
            pass
    return keys


def _is_zero_or_blank(val) -> bool:
    s = str(val or "").strip()
    if not s:
        return True
    num = _to_float(s)
    return num is not None and num == 0.0


def _pending_row_needs_refresh(existing: dict, candidate: dict) -> bool:
    """Return True when an ungraded pending row is missing shadow inputs now available."""
    if str(existing.get("epa_margin") or "").strip() == "" and str(candidate.get("epa_margin") or "").strip() != "":
        return True
    if _is_zero_or_blank(existing.get("pace_delta")) and not _is_zero_or_blank(candidate.get("pace_delta")):
        return True
    if _is_zero_or_blank(existing.get("redzone_delta")) and not _is_zero_or_blank(candidate.get("redzone_delta")):
        return True
    if str(existing.get("efficiency_source") or "").strip() == "" and str(candidate.get("efficiency_source") or "").strip() not in ("", "none"):
        return True
    if str(existing.get("totals_source") or "").strip() == "" and str(candidate.get("totals_source") or "").strip() not in ("", "none"):
        return True
    return False


def _write_shadow_log(
    shadow_log_path: pathlib.Path,
    rows: list[dict],
    existing_header_ok: bool,
    new_rows: list[dict],
    rows_updated: int = 0,
) -> None:
    shadow_log_path.parent.mkdir(parents=True, exist_ok=True)
    if existing_header_ok and shadow_log_path.exists() and rows_updated == 0:
        with open(shadow_log_path, "a", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=SHADOW_FIELDS, extrasaction="ignore")
            writer.writerows(new_rows)
        return
    with open(shadow_log_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=SHADOW_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _has_existing_full_header(shadow_log_path: pathlib.Path) -> bool:
    if not shadow_log_path.exists():
        return False
    with open(shadow_log_path, newline="", encoding="utf-8") as fh:
        reader = csv.reader(fh)
        header = next(reader, [])
    return header == SHADOW_FIELDS


def _count_signal_coverage(rows: list[dict]) -> dict[str, int]:
    def _non_empty(key: str) -> int:
        return sum(1 for r in rows if str(r.get(key) or "").strip() != "")

    def _non_zero(key: str) -> int:
        cnt = 0
        for r in rows:
            v = _to_float(r.get(key))
            if v is not None and v != 0.0:
                cnt += 1
        return cnt

    return {
        "rows_total": len(rows),
        "epa_margin_populated": _non_empty("epa_margin"),
        "sp_margin_populated": _non_empty("sp_margin"),
        "delta_vs_fpi_nonzero": _non_zero("delta_vs_fpi"),
        "pace_delta_nonzero": _non_zero("pace_delta"),
        "redzone_delta_nonzero": _non_zero("redzone_delta"),
        "weather_delta_nonzero": _non_zero("weather_delta"),
    }


def _efficiency_source_label(fpi_margin, epa_margin, sp_margin) -> str:
    parts = []
    if fpi_margin is not None:
        parts.append("fpi")
    if epa_margin is not None:
        parts.append("nflverse_epa")
    if sp_margin is not None:
        parts.append("sp_plus")
    return "+".join(parts) if parts else "none"


def _totals_source_label(pace_used: bool, rz_used: bool, wx_used: bool) -> str:
    parts = []
    if pace_used:
        parts.append("espn_or_nflverse_pace")
    if rz_used:
        parts.append("espn_rz")
    if wx_used:
        parts.append("weather")
    return "+".join(parts) if parts else "none"


def _attach_graded_outcomes(
    rows: list[dict],
    graded_picks_path: pathlib.Path | None = DEFAULT_GRADED_PICKS,
) -> list[dict]:
    """Return evaluation copies enriched with final scores from graded_picks.csv."""
    if not graded_picks_path or not graded_picks_path.exists():
        return rows
    scores: dict[tuple[str, str, str], tuple[float, float]] = {}
    try:
        with open(graded_picks_path, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                gdate = str(r.get("Date") or "").strip()
                league = str(r.get("League") or "").strip().upper()
                game = str(r.get("Game") or "").strip()
                hs = _to_float(r.get("Home Score"))
                as_ = _to_float(r.get("Away Score"))
                if gdate and league and game and hs is not None and as_ is not None:
                    scores[(gdate, league, game)] = (hs, as_)
    except Exception:
        return rows
    if not scores:
        return rows
    out: list[dict] = []
    for r in rows:
        key = (
            str(r.get("date") or "").strip(),
            str(r.get("league") or "").strip().upper(),
            str(r.get("game") or "").strip(),
        )
        if key in scores:
            hs, as_ = scores[key]
            copy = dict(r)
            copy["actual_home_margin"] = hs - as_
            copy["actual_total"] = hs + as_
            out.append(copy)
        else:
            out.append(r)
    return out


def run_shadow_eval(
    picks_latest_path: pathlib.Path = DEFAULT_PICKS_LATEST,
    shadow_log_path: pathlib.Path = DEFAULT_SHADOW_LOG,
    shadow_summary_path: pathlib.Path = DEFAULT_SHADOW_SUMMARY,
    team_metrics: dict[str, dict] | None = None,
    sp_ratings: dict[str, float] | None = None,
    graded_outcomes: list[dict] | None = None,
    now_utc: dt.datetime | None = None,
    fetch_text: Callable[[str], str] | None = None,
    fetch_json: Callable[[str], dict] | None = None,
    graded_picks_path: pathlib.Path | None = DEFAULT_GRADED_PICKS,
) -> dict:
    """Evaluate active games in shadow mode, append new rows, and compute promotion gates."""
    now = now_utc or dt.datetime.now(dt.timezone.utc)
    ts = now.isoformat(timespec="seconds")
    if not picks_latest_path.exists():
        return {"status": "skipped", "reason": "picks_latest.json missing", "new_rows": 0}

    payload = json.loads(picks_latest_path.read_text(encoding="utf-8"))
    games = payload.get("games", []) if isinstance(payload, dict) else payload

    nfl_teams = []
    ncaaf_teams = []
    for g in games:
        away, home = _split_matchup(str(g.get("game") or ""))
        target = nfl_teams if str(g.get("league") or "").upper() == "NFL" else ncaaf_teams
        if away:
            target.append(away)
        if home:
            target.append(home)

    sources_meta: dict[str, dict] = {}
    if team_metrics is not None:
        metrics = team_metrics
        sources_meta["nflverse_epa"] = {"status": "injected", "teams": len(team_metrics)}
        sources_meta["espn_team_stats_nfl"] = {"status": "injected", "teams": 0}
        sources_meta["espn_team_stats_ncaaf"] = {"status": "injected", "teams": 0}
    else:
        nfl_season = resolve_nfl_season(now)
        nflverse = fetch_nflverse_team_metrics(season=nfl_season, fetch_text=fetch_text)
        nflverse_unique_teams = len({
            k for k in nflverse.keys() if len(k) > 3
        }) or len(nflverse)
        sources_meta["nflverse_epa"] = {
            "status": "ok" if nflverse else "unavailable",
            "season": nfl_season,
            "teams": nflverse_unique_teams,
            "url": NFLVERSE_TEAM_STATS_URL.format(season=nfl_season),
        }
        espn_nfl = fetch_espn_team_metrics("NFL", nfl_teams, fetch_json=fetch_json)
        sources_meta["espn_team_stats_nfl"] = {
            "status": "ok" if espn_nfl else "unavailable",
            "teams": len(espn_nfl),
        }
        espn_ncaaf = fetch_espn_team_metrics("NCAAF", ncaaf_teams, fetch_json=fetch_json)
        sources_meta["espn_team_stats_ncaaf"] = {
            "status": "ok" if espn_ncaaf else "unavailable",
            "teams": len(espn_ncaaf),
        }
        metrics = _merge_team_metrics(_merge_team_metrics(nflverse, espn_nfl), espn_ncaaf)

    sp_map = sp_ratings or {}
    sources_meta["ncaaf_sp_plus"] = {
        "status": "injected" if sp_ratings else "unavailable_no_public_no_key_feed",
        "teams": len(sp_map),
    }

    existing_rows, row_index = _load_existing_rows(shadow_log_path)
    existing_header_ok = _has_existing_full_header(shadow_log_path)
    graded_keys = _load_graded_keys(graded_outcomes)
    new_rows: list[dict] = []
    rows_updated = 0

    for g in games:
        gid = str(g.get("game_id") or "").strip()
        gdate = str(g.get("date") or "").strip()
        league = str(g.get("league") or "NCAAF").strip()
        game_label = str(g.get("game") or "").strip()
        if not gid or not gdate:
            continue
        key = (gid, gdate)
        existing_idx = row_index.get(key)
        is_frozen_or_graded = bool(g.get("frozen")) or key in graded_keys
        if existing_idx is not None and is_frozen_or_graded:
            continue

        away, home = _split_matchup(game_label)
        fpi_margin = g.get("model_margin")
        home_margin_line = g.get("line")
        base_total = g.get("proj_total")
        market_total = g.get("total_line")

        hm = _lookup_team_metrics(metrics, home)
        am = _lookup_team_metrics(metrics, away)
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

        pace_used = hm.get("plays_pg") is not None and am.get("plays_pg") is not None
        rz_used = hm.get("rz_td_rate") is not None and am.get("rz_td_rate") is not None
        wx_used = wx["is_dome"] or any(wx[k] is not None for k in ("wind_mph", "precip_prob", "temp_f"))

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
            "efficiency_source": _efficiency_source_label(fpi_margin, epa_margin, sp_margin),
            "totals_source": _totals_source_label(pace_used, rz_used, wx_used),
        }
        if existing_idx is not None:
            if _pending_row_needs_refresh(existing_rows[existing_idx], row):
                existing_rows[existing_idx] = row
                rows_updated += 1
        else:
            new_rows.append(row)
            row_index[key] = len(existing_rows) + len(new_rows) - 1

    all_rows = existing_rows + new_rows
    if new_rows or rows_updated or not shadow_log_path.exists() or not existing_header_ok:
        _write_shadow_log(shadow_log_path, all_rows, existing_header_ok, new_rows, rows_updated=rows_updated)

    eval_rows = graded_outcomes if graded_outcomes is not None else _attach_graded_outcomes(all_rows, graded_picks_path=graded_picks_path)
    eff_gate = es.evaluate_shadow_brier(eval_rows)
    tot_gate = td.evaluate_totals_shadow(eval_rows)

    summary = {
        "schema": "signal-desk.shadow-eval.v1",
        "updated_at_utc": ts,
        "paper_picks_only": True,
        "shadow_only": True,
        "rows_logged_total": len(all_rows),
        "rows_added": len(new_rows),
        "rows_updated": rows_updated,
        "sources": sources_meta,
        "signal_coverage": _count_signal_coverage(all_rows),
        "efficiency_gate": eff_gate,
        "totals_gate": tot_gate,
    }
    shadow_summary_path.parent.mkdir(parents=True, exist_ok=True)
    shadow_summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> int:
    try:
        res = run_shadow_eval()
        cov = res.get("signal_coverage", {})
        print(
            f"Shadow eval: added={res.get('rows_added', 0)}, "
            f"updated={res.get('rows_updated', 0)}, "
            f"total={res.get('rows_logged_total', 0)}, "
            f"epa_populated={cov.get('epa_margin_populated', 0)}, "
            f"pace_nonzero={cov.get('pace_delta_nonzero', 0)}, "
            f"rz_nonzero={cov.get('redzone_delta_nonzero', 0)}, "
            f"eff_n={res.get('efficiency_gate', {}).get('n', 0)}, "
            f"tot_n={res.get('totals_gate', {}).get('n', 0)}"
        )
    except Exception as exc:
        print(f"WARN: shadow_eval non-blocking error: {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
