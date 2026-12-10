"""Explainable anomaly scoring.

Every pool gets four sub-scores in [0, 100] and a weighted composite.
Each sub-score function also returns the raw measurements behind it, and the
report lists a human-readable reason for every dimension whose sub-score
crosses the trigger threshold — a score is never shown without its evidence.

Dimensions
----------
1. Volume surge — recent volume rate vs the pool's own recent baseline rate.
   The baseline window is capped at the pool's age (a 2-minute-old pool has
   no 24h baseline; its newness is scored by dimension 4, not faked here).
   surge = 0.7 * (vol_h1 / baseline) + 0.3 * ((vol_h6/6) / baseline)
   score = 100 * log2(1 + surge) / log2(17)          (16x baseline -> 100)
2. Price move — strongest absolute move, 1h move weighted over 24h move.
   p = max(|chg_h1|, |chg_h24| / 4)
   score = 100 * log10(1 + p) / log10(301)           (300% -> 100)
3. Liquidity change — reserve (TVL) change vs the previous run's snapshot.
   score = min(100, |change_pct| * 2.5)              (40% swing -> 100)
   Fallback when no snapshot exists yet: a liquidity-risk proxy combining
   thin reserves and extreme turnover (clearly labelled as a proxy).
4. New-pool age — exponential decay on pool age.
   score = 100 * exp(-age_hours / 30)                (fresh pool -> ~100)

Composite = 0.35*volume + 0.30*price + 0.20*liquidity + 0.15*age
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .config import Config
from .models import Pool


@dataclass
class DimensionResult:
    name: str
    score: float
    detail: str          # raw measurements, for the report
    triggered: bool      # score >= trigger threshold


@dataclass
class ScoredPool:
    pool: Pool
    score: float
    dimensions: list[DimensionResult]
    enrichment: dict | None = None

    @property
    def reasons(self) -> list[str]:
        return [f"{d.name}: {d.detail}" for d in self.dimensions if d.triggered]


def _clamp(x: float) -> float:
    return max(0.0, min(100.0, x))


def score_volume(pool: Pool, cfg: Config) -> DimensionResult:
    vol_h24 = pool.volume.get("h24", 0.0)
    vol_h1 = pool.volume.get("h1", 0.0)
    vol_h6 = pool.volume.get("h6", 0.0)
    # The 24h window only covers the pool's lifetime when the pool is younger
    # than 24h; dividing by 24 anyway would fabricate a surge for every new
    # pool. Normalise by the effective window instead (newness itself is
    # scored by the new_pool dimension).
    age = pool.age_hours
    window24 = 24.0 if age is None else min(24.0, max(age, 1.0))
    window6 = 6.0 if age is None else min(6.0, max(age, 1.0))
    baseline_per_hour = vol_h24 / window24 if vol_h24 > 0 else 0.0
    if baseline_per_hour <= 0:
        return DimensionResult("volume_surge", 0.0, "no 24h volume baseline", False)
    ratio_h1 = vol_h1 / baseline_per_hour
    ratio_h6 = (vol_h6 / window6) / baseline_per_hour
    surge = 0.7 * ratio_h1 + 0.3 * ratio_h6
    score = _clamp(100.0 * math.log2(1.0 + surge) / math.log2(17.0))
    detail = (
        f"volume running at {surge:.1f}x its recent average rate "
        f"(1h ${vol_h1:,.0f} vs ~${baseline_per_hour:,.0f}/h baseline; 24h ${vol_h24:,.0f})"
    )
    return DimensionResult("volume_surge", score, detail, score >= cfg.trigger_threshold)


def score_price(pool: Pool, cfg: Config) -> DimensionResult:
    chg_h1 = pool.price_change.get("h1", 0.0)
    chg_h24 = pool.price_change.get("h24", 0.0)
    p = max(abs(chg_h1), abs(chg_h24) / 4.0)
    score = _clamp(100.0 * math.log10(1.0 + p) / math.log10(301.0)) if p > 0 else 0.0
    direction = "up" if (chg_h1 if abs(chg_h1) >= abs(chg_h24) / 4.0 else chg_h24) >= 0 else "down"
    detail = f"price moved {direction}: {chg_h1:+.1f}% in 1h, {chg_h24:+.1f}% in 24h"
    return DimensionResult("price_move", score, detail, score >= cfg.trigger_threshold)


def score_liquidity(pool: Pool, cfg: Config, prev_reserve: float | None) -> DimensionResult:
    if prev_reserve is not None and prev_reserve > 0:
        change_pct = (pool.reserve_usd - prev_reserve) / prev_reserve * 100.0
        score = _clamp(abs(change_pct) * 2.5)
        direction = "flowed in" if change_pct >= 0 else "drained"
        detail = (
            f"liquidity {direction}: reserve changed {change_pct:+.1f}% since previous scan "
            f"(${prev_reserve:,.0f} -> ${pool.reserve_usd:,.0f})"
        )
        return DimensionResult("liquidity_change", score, detail, score >= cfg.trigger_threshold)
    # Fallback proxy (first sighting of this pool): thin reserves + extreme
    # turnover are the observable liquidity-risk signals in a single snapshot.
    reserve = pool.reserve_usd
    vol_h24 = pool.volume.get("h24", 0.0)
    thin = max(0.0, (50_000.0 - reserve) / 50_000.0) * 60.0
    turnover = (vol_h24 / reserve) if reserve > 0 else 0.0
    churn = min(40.0, turnover * 4.0)
    score = _clamp(thin + churn)
    detail = (
        f"liquidity-risk proxy (no prior snapshot): reserve ${reserve:,.0f}, "
        f"24h turnover {turnover:.1f}x reserve"
    )
    return DimensionResult("liquidity_change", score, detail, score >= cfg.trigger_threshold)


def score_age(pool: Pool, cfg: Config) -> DimensionResult:
    age = pool.age_hours
    if age is None:
        return DimensionResult("new_pool", 0.0, "pool creation time unknown", False)
    score = _clamp(100.0 * math.exp(-age / 30.0))
    if age < 1:
        human = f"{age * 60:.0f} minutes old"
    elif age < 48:
        human = f"{age:.1f} hours old"
    else:
        human = f"{age / 24:.1f} days old"
    detail = f"pool is {human} (created {pool.created_at.isoformat() if pool.created_at else '?'})"
    return DimensionResult("new_pool", score, detail, score >= cfg.trigger_threshold)


def score_pool(pool: Pool, cfg: Config, prev_reserve: float | None) -> ScoredPool:
    dims = [
        score_volume(pool, cfg),
        score_price(pool, cfg),
        score_liquidity(pool, cfg, prev_reserve),
        score_age(pool, cfg),
    ]
    composite = (
        cfg.w_volume * dims[0].score
        + cfg.w_price * dims[1].score
        + cfg.w_liquidity * dims[2].score
        + cfg.w_age * dims[3].score
    )
    return ScoredPool(pool=pool, score=round(composite, 2), dimensions=dims)
