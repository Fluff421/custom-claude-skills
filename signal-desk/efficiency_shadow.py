#!/usr/bin/env python3
"""SD-013: Shadow-only opponent-adjusted efficiency rating blend (FPI + EPA/play + SP+).

Strictly shadow-only: never alters live picks, units, or Supabase ledger fields.
Promotion requires >= MIN_SHADOW_GAMES (30) graded shadow games and a positive Brier
improvement (>= MIN_BRIER_GAIN) over the FPI-only baseline before any live cutover.
"""
from __future__ import annotations

from statistics import NormalDist

ND = NormalDist()

MIN_SHADOW_GAMES = 30
MIN_BRIER_GAIN = 0.002

# Default league weights for (fpi, epa, sp_plus). Weights are renormalized automatically
# over whichever ratings are available for a given matchup.
DEFAULT_WEIGHTS = {
    "NFL": {"fpi": 0.50, "epa": 0.35, "sp_plus": 0.15},
    "NCAAF": {"fpi": 0.45, "epa": 0.25, "sp_plus": 0.30},
}

# Approximate points-per-game conversion for net EPA/play differential (typical ~65 plays/game).
EPA_PLAYS_SCALE = {
    "NFL": 62.0,
    "NCAAF": 68.0,
}

DEFAULT_SIGMA = {
    "NFL": 12.5,
    "NCAAF": 15.0,
}


def _f(val) -> float | None:
    try:
        return None if val in (None, "") else float(val)
    except (TypeError, ValueError):
        return None


def epa_margin_from_stats(home_off_epa: float | None, home_def_epa: float | None,
                          away_off_epa: float | None, away_def_epa: float | None,
                          hfa: float = 0.0, league: str = "NFL") -> float | None:
    """Convert opponent-adjusted offensive/defensive EPA/play into expected home margin.

    Convention: higher offensive EPA/play is better; lower (more negative) defensive EPA/play
    allowed is better. Net team EPA/play = off_epa - def_epa.
    """
    vals = (_f(home_off_epa), _f(home_def_epa), _f(away_off_epa), _f(away_def_epa))
    if any(v is None for v in vals):
        return None
    ho, hd, ao, ad = vals
    home_net = ho - hd
    away_net = ao - ad
    scale = EPA_PLAYS_SCALE.get(league, 65.0)
    return round((home_net - away_net) * scale + float(hfa), 3)


def sp_margin_from_ratings(home_sp: float | None, away_sp: float | None, hfa: float = 0.0) -> float | None:
    """Expected home margin from opponent-adjusted SP+ (or equivalent power) ratings."""
    hs, as_ = _f(home_sp), _f(away_sp)
    if hs is None or as_ is None:
        return None
    return round((hs - as_) + float(hfa), 3)


def blend_efficiency_margin(fpi_margin: float | None, epa_margin: float | None = None,
                            sp_margin: float | None = None, league: str = "NCAAF",
                            weights: dict[str, float] | None = None) -> dict:
    """Renormalized weighted blend of available margin signals (FPI, EPA/play, SP+).

    Returns a dict with:
      - shadow_margin: blended expected home margin (or None if no signals exist)
      - components: dict of signals used
      - weights_used: renormalized weights summing to 1.0
      - delta_vs_fpi: shadow_margin - fpi_margin (when FPI is present)
      - shadow_only: True
    """
    w_cfg = dict(weights or DEFAULT_WEIGHTS.get(league, DEFAULT_WEIGHTS["NCAAF"]))
    raw = {"fpi": _f(fpi_margin), "epa": _f(epa_margin), "sp_plus": _f(sp_margin)}
    present = {k: v for k, v in raw.items() if v is not None and w_cfg.get(k, 0.0) > 0.0}
    if not present:
        return {
            "shadow_margin": None,
            "components": {},
            "weights_used": {},
            "delta_vs_fpi": None,
            "shadow_only": True,
        }
    total_w = sum(w_cfg[k] for k in present)
    norm_w = {k: round(w_cfg[k] / total_w, 4) for k in present}
    margin = round(sum(present[k] * (w_cfg[k] / total_w) for k in present), 3)
    delta = round(margin - raw["fpi"], 3) if raw["fpi"] is not None else None
    return {
        "shadow_margin": margin,
        "components": present,
        "weights_used": norm_w,
        "delta_vs_fpi": delta,
        "shadow_only": True,
    }


def _cover_prob(expected_home_margin: float, home_margin_line: float, sigma: float) -> float:
    """Home ATS win probability given expected home margin and market home margin line."""
    return ND.cdf((expected_home_margin - home_margin_line) / sigma)


def evaluate_shadow_brier(rows: list[dict], league: str = "NCAAF",
                          sigma: float | None = None,
                          min_games: int = MIN_SHADOW_GAMES,
                          min_gain: float = MIN_BRIER_GAIN) -> dict:
    """Compare shadow blended margin vs FPI-only baseline on graded ATS outcomes.

    Each row must supply: fpi_margin, shadow_margin, home_margin_line, actual_home_margin.
    Pushes (actual_home_margin == home_margin_line) are excluded from Brier scoring.
    Promotion is only eligible when n >= min_games and (fpi_brier - shadow_brier) >= min_gain.
    """
    sig = float(sigma or DEFAULT_SIGMA.get(league, 15.0))
    fpi_sq, sh_sq = [], []
    for r in rows:
        fm = _f(r.get("fpi_margin"))
        sm = _f(r.get("shadow_margin"))
        ln = _f(r.get("home_margin_line"))
        act = _f(r.get("actual_home_margin"))
        if any(v is None for v in (fm, sm, ln, act)) or act == ln:
            continue
        y = 1.0 if act > ln else 0.0
        fpi_sq.append((_cover_prob(fm, ln, sig) - y) ** 2)
        sh_sq.append((_cover_prob(sm, ln, sig) - y) ** 2)

    n = len(fpi_sq)
    if n == 0:
        return {
            "n": 0,
            "min_games": min_games,
            "fpi_brier": None,
            "shadow_brier": None,
            "brier_gain": None,
            "gate_met": False,
            "promote_eligible": False,
            "shadow_only": True,
        }
    fpi_b = round(sum(fpi_sq) / n, 4)
    sh_b = round(sum(sh_sq) / n, 4)
    gain = round(fpi_b - sh_b, 4)
    gate_met = n >= min_games
    return {
        "n": n,
        "min_games": min_games,
        "fpi_brier": fpi_b,
        "shadow_brier": sh_b,
        "brier_gain": gain,
        "gate_met": gate_met,
        "promote_eligible": bool(gate_met and gain >= min_gain),
        "shadow_only": True,
    }
