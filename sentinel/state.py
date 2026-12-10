"""Snapshot persistence.

Liquidity *change* cannot be derived from a single API snapshot, so the
agent keeps the previous run's reserve (liquidity) per pool on disk and
diffs against it. The state file lives under data/state/ and is git-ignored
(it is a runtime cache, not source). On the very first run there is no
baseline; the scoring engine then falls back to a documented liquidity-risk
proxy instead of inventing a change figure.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


class SnapshotStore:
    def __init__(self, path: Path):
        self.path = path
        self._data: dict[str, dict] = {}
        if path.exists():
            try:
                self._data = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                self._data = {}

    def previous_reserve(self, pool_address: str) -> float | None:
        row = self._data.get(pool_address)
        if not row:
            return None
        try:
            return float(row["reserve_usd"])
        except (KeyError, TypeError, ValueError):
            return None

    def update(self, reserves: dict[str, float]) -> None:
        now = datetime.now(timezone.utc).isoformat()
        for address, reserve in reserves.items():
            self._data[address] = {"reserve_usd": reserve, "seen_at": now}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self._data, indent=1), encoding="utf-8")
