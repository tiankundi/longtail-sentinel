"""GeckoTerminal (CoinGecko's on-chain data API) client — free, key-less.

Endpoints used (network = solana):
  - /networks/solana/trending_pools   — pools trending right now
  - /networks/solana/new_pools        — most recently created pools
  - /networks/solana/pools?sort=h24_volume_usd_desc — top pools by volume

Data by CoinGecko API.
"""

from __future__ import annotations

from .config import Config, GECKOTERMINAL_BASE, NETWORK
from .http_client import RateLimiter, get_json
from .models import Pool, parse_pool


class GeckoTerminalClient:
    def __init__(self, config: Config):
        self.config = config
        self.limiter = RateLimiter(config.min_interval)

    def _pools_page(self, path: str, page: int, source: str) -> list[Pool]:
        sep = "&" if "?" in path else "?"
        url = f"{GECKOTERMINAL_BASE}{path}{sep}page={page}&include=base_token,quote_token,dex"
        payload = get_json(url, timeout=self.config.request_timeout, limiter=self.limiter)
        pools = []
        for raw in payload.get("data") or []:
            pool = parse_pool(raw, source)
            if pool is not None:
                pools.append(pool)
        return pools

    def fetch_universe(self) -> list[Pool]:
        """Fetch and de-duplicate the pool universe across the three feeds."""
        merged: dict[str, Pool] = {}

        def absorb(pools: list[Pool], source: str) -> None:
            for pool in pools:
                if pool.address in merged:
                    merged[pool.address].sources.add(source)
                else:
                    merged[pool.address] = pool

        feeds = [
            (f"/networks/{NETWORK}/trending_pools", self.config.trending_pages, "trending"),
            (f"/networks/{NETWORK}/new_pools", self.config.new_pages, "new"),
            (f"/networks/{NETWORK}/pools?sort=h24_volume_usd_desc", self.config.top_pages, "top"),
        ]
        for path, pages, source in feeds:
            for page in range(1, pages + 1):
                absorb(self._pools_page(path, page, source), source)
        return list(merged.values())
