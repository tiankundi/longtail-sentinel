"""CoinGecko market-data enrichment (public API).

Used to attach listed-market context (market cap, 24h range, CoinGecko rank)
to tokens in the watchlist when they are also listed on CoinGecko.
Best-effort: any failure degrades to "no enrichment" and never blocks a run.

With COINGECKO_API_KEY set (Analyst plan) the request carries the
x-cg-pro-api-key header; without a key the free public tier is used.

Data by CoinGecko API.
"""

from __future__ import annotations

from .config import COINGECKO_BASE, Config
from .http_client import RateLimiter, get_json


class CoinGeckoClient:
    def __init__(self, config: Config):
        self.config = config
        self.limiter = RateLimiter(config.min_interval)

    def solana_ecosystem_markets(self, per_page: int = 250) -> dict[str, dict]:
        """Return {SYMBOL: market row} for the top Solana-ecosystem listings."""
        url = (
            f"{COINGECKO_BASE}/coins/markets?vs_currency=usd"
            f"&category=solana-ecosystem&order=market_cap_desc"
            f"&per_page={per_page}&page=1&price_change_percentage=24h"
        )
        rows = get_json(
            url,
            headers=self.config.coingecko_headers,
            timeout=self.config.request_timeout,
            limiter=self.limiter,
        )
        out: dict[str, dict] = {}
        if isinstance(rows, list):
            for row in rows:
                symbol = str(row.get("symbol") or "").upper()
                if symbol and symbol not in out:
                    out[symbol] = row
        return out

    def enrich(self, symbol: str, markets: dict[str, dict]) -> dict | None:
        row = markets.get(symbol.upper())
        if not row:
            return None
        return {
            "coingecko_id": row.get("id"),
            "market_cap_usd": row.get("market_cap"),
            "market_cap_rank": row.get("market_cap_rank"),
            "price_change_24h_pct": row.get("price_change_percentage_24h"),
            "ath_change_pct": row.get("ath_change_percentage"),
        }
