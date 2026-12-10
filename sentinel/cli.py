"""Command-line entry point.

Usage:
    python -m sentinel run [--out DIR] [--top N] [--state PATH]
    python -m sentinel run --no-enrich        # skip CoinGecko market enrichment

One `run` performs a full scan of the Solana long-tail pool universe,
scores every pool, writes a Markdown + JSON watchlist, and updates the
liquidity snapshot used by the next run.

Data by CoinGecko API.
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from .coingecko import CoinGeckoClient
from .config import Config
from .geckoterminal import GeckoTerminalClient
from .report import build_payload, write_reports
from .scoring import score_pool
from .state import SnapshotStore

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def cmd_run(args: argparse.Namespace) -> int:
    cfg = Config()
    if args.top:
        cfg.watchlist_size = args.top
    started = time.monotonic()
    stamp = datetime.now(timezone.utc)
    print(f"[sentinel] scan started {stamp.isoformat()} · CoinGecko mode: {cfg.key_mode}")

    gt = GeckoTerminalClient(cfg)
    universe = gt.fetch_universe()
    print(f"[sentinel] fetched {len(universe)} unique pools from GeckoTerminal")

    eligible = [
        p for p in universe
        if p.reserve_usd >= cfg.min_reserve_usd and p.volume.get("h24", 0.0) >= cfg.min_volume_h24_usd
    ]
    print(f"[sentinel] {len(eligible)} pools pass universe filters "
          f"(reserve >= ${cfg.min_reserve_usd:,.0f}, 24h volume >= ${cfg.min_volume_h24_usd:,.0f})")

    state_path = Path(args.state) if args.state else PROJECT_ROOT / "data" / "state" / "snapshots.json"
    store = SnapshotStore(state_path)

    scored = [score_pool(p, cfg, store.previous_reserve(p.address)) for p in eligible]
    scored.sort(key=lambda sp: sp.score, reverse=True)
    top = scored[: cfg.watchlist_size]

    if not args.no_enrich:
        try:
            cg = CoinGeckoClient(cfg)
            markets = cg.solana_ecosystem_markets()
            hits = 0
            for sp in top:
                sp.enrichment = cg.enrich(sp.pool.base_symbol, markets)
                if sp.enrichment:
                    hits += 1
            print(f"[sentinel] CoinGecko market enrichment: {hits}/{len(top)} watchlist tokens matched a listing")
        except Exception as exc:  # enrichment is best-effort
            print(f"[sentinel] WARNING: CoinGecko enrichment failed, continuing without it: {exc}")

    payload = build_payload(top, universe_size=len(universe), cfg=cfg, generated_at=stamp)
    out_dir = Path(args.out) if args.out else PROJECT_ROOT / "reports"
    stem = f"watchlist-{stamp.strftime('%Y%m%dT%H%M%SZ')}"
    md_path, json_path = write_reports(payload, out_dir, stem)

    # persist reserves for the next run's liquidity-change diff
    store.update({p.address: p.reserve_usd for p in universe})

    elapsed = time.monotonic() - started
    print(f"[sentinel] wrote {md_path}")
    print(f"[sentinel] wrote {json_path}")
    print(f"[sentinel] done in {elapsed:.1f}s · top score: {top[0].score if top else 'n/a'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sentinel", description="Long-Tail Sentinel — Solana long-tail anomaly watchdog. Data by CoinGecko API.")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run one full scan and emit a watchlist")
    run.add_argument("--out", help="output directory (default: ./reports)")
    run.add_argument("--top", type=int, help="watchlist size (default: 15)")
    run.add_argument("--state", help="snapshot state file (default: ./data/state/snapshots.json)")
    run.add_argument("--no-enrich", action="store_true", help="skip CoinGecko market enrichment")
    run.set_defaults(func=cmd_run)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
