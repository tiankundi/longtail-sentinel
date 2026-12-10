"""Configuration for Long-Tail Sentinel.

The CoinGecko API key is read ONLY from the COINGECKO_API_KEY environment
variable. It is never written to disk, never logged, and never committed.
When the variable is absent the agent automatically falls back to the free,
key-less public endpoints (lower rate limits, same data model).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

ATTRIBUTION = "Data by CoinGecko API"

GECKOTERMINAL_BASE = "https://api.geckoterminal.com/api/v2"
COINGECKO_BASE = "https://api.coingecko.com/api/v3"
NETWORK = "solana"


@dataclass
class Config:
    # --- data source behaviour -------------------------------------------------
    coingecko_api_key: str | None = field(
        default_factory=lambda: os.environ.get("COINGECKO_API_KEY") or None
    )
    trending_pages: int = 2          # GeckoTerminal trending pools pages (20/page)
    new_pages: int = 2               # GeckoTerminal new pools pages
    top_pages: int = 2               # GeckoTerminal top pools by 24h volume pages
    request_timeout: float = 20.0
    min_interval: float = 2.1        # seconds between calls (free tier ~30/min)

    # --- universe filters (long-tail but real) ---------------------------------
    min_reserve_usd: float = 1_500.0
    min_volume_h24_usd: float = 5_000.0

    # --- scoring weights (must sum to 1.0) --------------------------------------
    w_volume: float = 0.35
    w_price: float = 0.30
    w_liquidity: float = 0.20
    w_age: float = 0.15

    # a dimension is listed as a "trigger" in the report when its sub-score
    # reaches this value
    trigger_threshold: float = 40.0

    # --- output ------------------------------------------------------------------
    watchlist_size: int = 15

    @property
    def coingecko_headers(self) -> dict[str, str]:
        """Analyst/Pro plans authenticate with x-cg-pro-api-key.

        Key-less mode sends no auth header at all.
        """
        if self.coingecko_api_key:
            return {"x-cg-pro-api-key": self.coingecko_api_key}
        return {}

    @property
    def key_mode(self) -> str:
        return "analyst (COINGECKO_API_KEY set)" if self.coingecko_api_key else "free key-less"
