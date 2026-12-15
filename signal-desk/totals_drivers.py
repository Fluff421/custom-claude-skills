#!/usr/bin/env python3
"""SD-014: Shadow-only Totals Accuracy Drivers (pace/tempo, red-zone TD conversion, enhanced weather).

Strictly shadow-only: never alters live totals picks, units, or Supabase ledger fields.
Promotion requires >= MIN_SHADOW_GAMES (30) graded shadow totals and shadow Brier strictly
better than BASELINE_TOTALS_BRIER (0.2507) with at least MIN_BRIER_GAIN improvement.
"""
from __future__ import annotations

from statistics import NormalDist

ND = NormalDist()

MIN_SHADOW_GAMES = 30
BASELINE_TOTALS_BRIER = 0.2507
MIN_BRIER_GAIN = 0.002
MAX_SHADOW_TOTAL_DELTA = 5.0

LEAGUE_BASE_PLAYS = {
    "NFL": 63.0,    # average offensive plays per team per game
    "NCAAF": 69.0,
}

LEAGUE_BASE_RZ_TD_RATE = {
    "NFL": 0.56,
    "NCAAF": 0.60,
}

DEFAULT_TOTAL_SIGMA = {
    "NFL": 10.0,
    "NCAAF": 13.0,
}


def _f(val) -> float | None:
    try:
        return None if val in (None, "") else float(val)
    except (TypeError, ValueError):
        return None


def pace_total_delta(home_plays_pg: float | None, away_plays_pg: float | None,
                     league: str = "NCAAF") -> float:
    """Expected total-points adjustment from combined offensive tempo vs league average.

    Each play above/below league average contributes ~0.20 combined points, capped at +/- 2.5 pts.
    """
    hp, ap = _f(home_plays_pg), _f(away_plays_pg)
    if hp is None or ap is None:
        return 0.0
    base = LEAGUE_BASE_PLAYS.get(league, 66.0)
    avg_plays = 0.5 * (hp + ap)
    raw = (avg_plays - base) * 0.20
    return round(max(-2.5, min(2.5, raw)), 3)


def redzone_total_delta(home_rz_td_rate: float | None, away_rz_td_rate: float | None,
                        home_def_rz_td_rate: float | None = None,
                        away_def_rz_td_rate: float | None = None,
                        league: str = "NCAAF") -> float:
    """Expected total-points adjustment from red-zone TD conversion efficiency (TD vs FG = +4 pts).

    Rates are decimals in [0, 1]. Assumes ~3.2 red-zone trips per team per game; capped at +/- 2.0 pts.
    """
    ho, ao = _f(home_rz_td_rate), _f(away_rz_td_rate)
    if ho is None or ao is None:
        return 0.0
    base = LEAGUE_BASE_RZ_TD_RATE.get(league, 0.58)
    hd, ad = _f(home_def_rz_td_rate), _f(away_def_rz_td_rate)
    # Matchup expected RZ TD rate blends offense with opposing defense when available
    h_exp = 0.5 * (ho + ad) if ad is not None else ho
    a_exp = 0.5 * (ao + hd) if hd is not None else ao
    # Each +0.10 combined rate above base across ~3.2 trips per team * 4 pts (TD vs FG) * 0.5 shrink
    raw = ((h_exp - base) + (a_exp - base)) * 3.2 * 4.0 * 0.5
    return round(max(-2.0, min(2.0, raw)), 3)


def weather_total_delta(wind_mph: float | None = None, precip_prob: float | None = None,
                        temp_f: float | None = None, is_dome: bool = False) -> float:
    """Enhanced weather totals suppression (always <= 0.0, capped at -4.5 pts).

    Dome/indoor venues always return 0.0.
    """
    if is_dome:
        return 0.0
    delta = 0.0
    w = _f(wind_mph)
    if w is not None and w >= 12.0:
        # Linear ramp above 12 mph: -0.20 pts per mph above 12, capped at -3.0
        delta -= min(3.0, (w - 12.0) * 0.20)
    pr = _f(precip_prob)
    if pr is not None and pr >= 0.40:
        # Moderate-to-high rain/snow probability suppresses scoring up to -1.5 pts
        delta -= min(1.5, (pr - 0.40) * 2.5)
    t = _f(temp_f)
    if t is not None and t <= 32.0:
        # Freezing conditions add modest suppression up to -1.0 pt
        delta -= min(1.0, (32.0 - t) * 0.05)
    return round(max(-4.5, delta), 3)


def project_shadow_total(base_total: float | None, league: str = "NCAAF",
                         home_plays_pg: float | None = None, away_plays_pg: float | None = None,
                         home_rz_td_rate: float | None = None, away_rz_td_rate: float | None = None,
                         home_def_rz_td_rate: float | None = None, away_def_rz_td_rate: float | None = None,
                         wind_mph: float | None = None, precip_prob: float | None = None,
                         temp_f: float | None = None, is_dome: bool = False) -> dict:
    """Combine pace, red-zone, and weather drivers into a capped shadow total projection."""
    bt = _f(base_total)
    if bt is None:
        return {"shadow_total": None, "total_delta": 0.0, "drivers": {}, "shadow_only": True}
    d_pace = pace_total_delta(home_plays_pg, away_plays_pg, league=league)
    d_rz = redzone_total_delta(home_rz_td_rate, away_rz_td_rate, home_def_rz_td_rate, away_def_rz_td_rate, league=league)
    d_wx = weather_total_delta(wind_mph=wind_mph, precip_prob=precip_prob, temp_f=temp_f, is_dome=is_dome)
    raw_delta = d_pace + d_rz + d_wx
    capped_delta = round(max(-MAX_SHADOW_TOTAL_DELTA, min(MAX_SHADOW_TOTAL_DELTA, raw_delta)), 3)
    return {
        "shadow_total": round(bt + capped_delta, 2),
        "total_delta": capped_delta,
        "drivers": {"pace": d_pace, "redzone": d_rz, "weather": d_wx},
        "shadow_only": True,
    }


def evaluate_totals_shadow(rows: list[dict], league: str = "NCAAF",
                           sigma: float | None = None,
                           min_games: int = MIN_SHADOW_GAMES,
                           baseline_brier_cap: float = BASELINE_TOTALS_BRIER,
                           min_gain: float = MIN_BRIER_GAIN) -> dict:
    """Evaluate shadow total projections vs base totals on graded Over/Under outcomes.

    Each row supplies: base_total, shadow_total, market_total, actual_total.
    Pushes (actual_total == market_total) are excluded.
    Promotion requires n >= min_games, shadow_brier < baseline_brier_cap, and gain >= min_gain.
    """
    sig = float(sigma or DEFAULT_TOTAL_SIGMA.get(league, 13.0))
    base_sq, sh_sq = [], []
    for r in rows:
        bt = _f(r.get("base_total"))
        st = _f(r.get("shadow_total"))
        mt = _f(r.get("market_total"))
        act = _f(r.get("actual_total"))
        if any(v is None for v in (bt, st, mt, act)) or act == mt:
            continue
        y = 1.0 if act > mt else 0.0
        base_sq.append((ND.cdf((bt - mt) / sig) - y) ** 2)
        sh_sq.append((ND.cdf((st - mt) / sig) - y) ** 2)

    n = len(base_sq)
    if n == 0:
        return {
            "n": 0,
            "min_games": min_games,
            "base_brier": None,
            "shadow_brier": None,
            "brier_gain": None,
            "gate_met": False,
            "promote_eligible": False,
            "shadow_only": True,
        }
    bb = round(sum(base_sq) / n, 4)
    sb = round(sum(sh_sq) / n, 4)
    gain = round(bb - sb, 4)
    gate_met = n >= min_games
    promote = bool(gate_met and sb < baseline_brier_cap and gain >= min_gain)
    return {
        "n": n,
        "min_games": min_games,
        "base_brier": bb,
        "shadow_brier": sb,
        "brier_gain": gain,
        "gate_met": gate_met,
        "promote_eligible": promote,
        "shadow_only": True,
    }
