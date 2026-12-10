"""Watchlist report generation (Markdown + JSON).

Contest rule: every surface that shows the data must carry the
"Data by CoinGecko API" attribution — it is printed in both formats.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .config import ATTRIBUTION, Config
from .scoring import ScoredPool


def _row(sp: ScoredPool) -> dict:
    p = sp.pool
    return {
        "pool_address": p.address,
        "token_address": p.base_token_address,
        "pair": p.name,
        "base_symbol": p.base_symbol,
        "dex": p.dex,
        "seen_in": sorted(p.sources),
        "price_usd": p.price_usd,
        "fdv_usd": round(p.fdv_usd, 2),
        "liquidity_usd": round(p.reserve_usd, 2),
        "volume_h24_usd": round(p.volume.get("h24", 0.0), 2),
        "volume_h1_usd": round(p.volume.get("h1", 0.0), 2),
        "price_change_h1_pct": p.price_change.get("h1", 0.0),
        "price_change_h24_pct": p.price_change.get("h24", 0.0),
        "buys_h24": p.buys_h24,
        "sells_h24": p.sells_h24,
        "pool_created_at": p.created_at.isoformat() if p.created_at else None,
        "pool_age_hours": round(p.age_hours, 2) if p.age_hours is not None else None,
        "anomaly_score": sp.score,
        "sub_scores": {d.name: round(d.score, 1) for d in sp.dimensions},
        "triggers": sp.reasons,
        "coingecko_market": sp.enrichment,
        "geckoterminal_url": f"https://www.geckoterminal.com/solana/pools/{p.address}",
    }


def build_payload(
    scored: list[ScoredPool],
    *,
    universe_size: int,
    cfg: Config,
    generated_at: datetime | None = None,
) -> dict:
    ts = generated_at or datetime.now(timezone.utc)
    return {
        "report": "Long-Tail Sentinel — Solana long-tail anomaly watchlist",
        "attribution": ATTRIBUTION,
        "generated_at": ts.isoformat(),
        "network": "solana",
        "key_mode": cfg.key_mode,
        "universe_pools_scanned": universe_size,
        "watchlist_size": len(scored),
        "method": (
            "composite = 0.35*volume_surge + 0.30*price_move + "
            "0.20*liquidity_change + 0.15*new_pool_age; each sub-score 0-100, "
            "see sentinel/scoring.py for formulas"
        ),
        "watchlist": [_row(sp) for sp in scored],
    }


def render_markdown(payload: dict) -> str:
    lines: list[str] = []
    lines.append("# Long-Tail Sentinel — Daily Watchlist")
    lines.append("")
    lines.append(f"*{payload['attribution']}*")
    lines.append("")
    lines.append(f"- Generated: {payload['generated_at']} (UTC)")
    lines.append(f"- Network: Solana · Pools scanned: {payload['universe_pools_scanned']}")
    lines.append(f"- CoinGecko access mode: {payload['key_mode']}")
    lines.append(f"- Method: {payload['method']}")
    lines.append("")
    lines.append("| # | Pair | Score | Price (USD) | Liquidity | Vol 24h | Δ1h | Δ24h | Age |")
    lines.append("|---|------|-------|-------------|-----------|---------|-----|------|-----|")
    for i, row in enumerate(payload["watchlist"], 1):
        age = row["pool_age_hours"]
        age_s = f"{age:.1f}h" if age is not None else "?"
        lines.append(
            f"| {i} | {row['pair']} | **{row['anomaly_score']:.1f}** | "
            f"{row['price_usd']:.8g} | ${row['liquidity_usd']:,.0f} | "
            f"${row['volume_h24_usd']:,.0f} | {row['price_change_h1_pct']:+.1f}% | "
            f"{row['price_change_h24_pct']:+.1f}% | {age_s} |"
        )
    lines.append("")
    lines.append("## Why each token is on the list")
    for i, row in enumerate(payload["watchlist"], 1):
        lines.append("")
        lines.append(f"### {i}. {row['pair']} — score {row['anomaly_score']:.1f}")
        lines.append(f"- Pool: `{row['pool_address']}`")
        lines.append(f"- Token (mint): `{row['token_address']}`")
        lines.append(f"- DEX: {row['dex']} · FDV: ${row['fdv_usd']:,.0f} · "
                     f"buys/sells 24h: {row['buys_h24']}/{row['sells_h24']}")
        subs = ", ".join(f"{k}={v}" for k, v in row["sub_scores"].items())
        lines.append(f"- Sub-scores: {subs}")
        if row["triggers"]:
            for t in row["triggers"]:
                lines.append(f"- Trigger — {t}")
        else:
            lines.append("- Trigger — composite score only (no single dimension crossed the trigger line)")
        if row.get("coingecko_market"):
            m = row["coingecko_market"]
            lines.append(
                f"- CoinGecko listing: id={m.get('coingecko_id')}, "
                f"market cap=${(m.get('market_cap_usd') or 0):,.0f}, rank={m.get('market_cap_rank')}"
            )
        lines.append(f"- Chart: {row['geckoterminal_url']}")
    lines.append("")
    lines.append("---")
    lines.append(f"{payload['attribution']}. Scores are anomaly indicators, not investment advice.")
    lines.append("")
    return "\n".join(lines)


def write_reports(payload: dict, out_dir: Path, stem: str) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    md_path = out_dir / f"{stem}.md"
    json_path = out_dir / f"{stem}.json"
    md_path.write_text(render_markdown(payload), encoding="utf-8")
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return md_path, json_path
