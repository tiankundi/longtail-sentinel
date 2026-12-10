"""Pool record normalised from GeckoTerminal responses."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone


def _f(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


@dataclass
class Pool:
    address: str                 # Solana pool address
    name: str                    # e.g. "TOKEN / SOL"
    base_token_address: str      # Solana mint of the base token
    base_symbol: str
    quote_symbol: str
    dex: str
    created_at: datetime | None
    price_usd: float
    fdv_usd: float
    reserve_usd: float           # pool liquidity (TVL of the pair)
    volume: dict[str, float]     # m5/m15/m30/h1/h6/h24 -> USD
    price_change: dict[str, float]  # window -> percent
    buys_h24: int
    sells_h24: int
    buyers_h24: int
    sellers_h24: int
    sources: set[str] = field(default_factory=set)  # trending / new / top

    @property
    def age_hours(self) -> float | None:
        if self.created_at is None:
            return None
        return max(0.0, (datetime.now(timezone.utc) - self.created_at).total_seconds() / 3600.0)


def parse_pool(raw: dict, source: str) -> Pool | None:
    attrs = raw.get("attributes") or {}
    rel = raw.get("relationships") or {}
    address = attrs.get("address")
    if not address:
        return None

    def rel_id(key: str) -> str:
        data = (rel.get(key) or {}).get("data") or {}
        rid = data.get("id") or ""
        # ids look like "solana_<address>"
        return rid.split("_", 1)[1] if "_" in rid else rid

    name = attrs.get("name") or "?"
    parts = [p.strip() for p in name.split("/")]
    base_symbol = parts[0] if parts else "?"
    quote_symbol = parts[1] if len(parts) > 1 else "?"

    created = None
    if attrs.get("pool_created_at"):
        try:
            created = datetime.fromisoformat(attrs["pool_created_at"].replace("Z", "+00:00"))
        except ValueError:
            created = None

    vol = {k: _f(v) for k, v in (attrs.get("volume_usd") or {}).items()}
    chg = {k: _f(v) for k, v in (attrs.get("price_change_percentage") or {}).items()}
    txh24 = (attrs.get("transactions") or {}).get("h24") or {}

    return Pool(
        address=address,
        name=name,
        base_token_address=rel_id("base_token"),
        base_symbol=base_symbol,
        quote_symbol=quote_symbol,
        dex=rel_id("dex"),
        created_at=created,
        price_usd=_f(attrs.get("base_token_price_usd")),
        fdv_usd=_f(attrs.get("fdv_usd")),
        reserve_usd=_f(attrs.get("reserve_in_usd")),
        volume=vol,
        price_change=chg,
        buys_h24=int(txh24.get("buys") or 0),
        sells_h24=int(txh24.get("sells") or 0),
        buyers_h24=int(txh24.get("buyers") or 0),
        sellers_h24=int(txh24.get("sellers") or 0),
        sources={source},
    )
