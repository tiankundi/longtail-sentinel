"""Unit tests for the scoring engine and pool parser (offline, fixtures only).

Run: python -m pytest tests/  — or —  python -m unittest discover -s tests
"""

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sentinel.config import Config
from sentinel.models import Pool, parse_pool
from sentinel.scoring import score_pool


def make_pool(**overrides) -> Pool:
    base = dict(
        address="PoolAddr111",
        name="TEST / SOL",
        base_token_address="MintAddr111",
        base_symbol="TEST",
        quote_symbol="SOL",
        dex="raydium",
        created_at=datetime.now(timezone.utc) - timedelta(hours=2),
        price_usd=0.01,
        fdv_usd=1_000_000.0,
        reserve_usd=80_000.0,
        volume={"h1": 50_000.0, "h6": 120_000.0, "h24": 240_000.0},
        price_change={"h1": 40.0, "h24": 120.0},
        buys_h24=1000,
        sells_h24=800,
        buyers_h24=600,
        sellers_h24=500,
        sources={"trending"},
    )
    base.update(overrides)
    return Pool(**base)


class ScoringTests(unittest.TestCase):
    def setUp(self):
        self.cfg = Config()

    def test_hot_pool_scores_high_with_reasons(self):
        hot = make_pool(
            created_at=datetime.now(timezone.utc) - timedelta(hours=30),
            volume={"h1": 200_000.0, "h6": 300_000.0, "h24": 240_000.0},
            price_change={"h1": 40.0, "h24": 120.0},
        )
        sp = score_pool(hot, self.cfg, prev_reserve=None)
        self.assertGreater(sp.score, 50)
        names = {d.name for d in sp.dimensions if d.triggered}
        self.assertIn("volume_surge", names)
        self.assertIn("price_move", names)
        for reason in sp.reasons:
            self.assertIn(":", reason)

    def test_brand_new_pool_triggers_age_not_fake_volume(self):
        # A minutes-old pool: h1 volume == lifetime volume, so the surge
        # dimension must stay quiet; newness is reported by the age dimension.
        young = make_pool(
            created_at=datetime.now(timezone.utc) - timedelta(minutes=5),
            volume={"h1": 8_000.0, "h6": 8_000.0, "h24": 8_000.0},
            price_change={"h1": 5.0, "h24": 5.0},
        )
        sp = score_pool(young, self.cfg, prev_reserve=None)
        names = {d.name for d in sp.dimensions if d.triggered}
        self.assertIn("new_pool", names)
        self.assertNotIn("volume_surge", names)

    def test_quiet_old_pool_scores_low(self):
        quiet = make_pool(
            created_at=datetime.now(timezone.utc) - timedelta(days=90),
            volume={"h1": 10_000.0, "h6": 60_000.0, "h24": 240_000.0},
            price_change={"h1": 0.5, "h24": 1.0},
            reserve_usd=500_000.0,
        )
        sp = score_pool(quiet, self.cfg, prev_reserve=500_000.0)
        self.assertLess(sp.score, 15)
        self.assertEqual(sp.reasons, [])

    def test_liquidity_drain_triggers(self):
        sp = score_pool(make_pool(), self.cfg, prev_reserve=160_000.0)  # reserve halved
        liq = next(d for d in sp.dimensions if d.name == "liquidity_change")
        self.assertTrue(liq.triggered)
        self.assertIn("drained", liq.detail)

    def test_parse_pool_from_api_shape(self):
        raw = {
            "attributes": {
                "address": "PoolX",
                "name": "ABC / SOL",
                "base_token_price_usd": "0.5",
                "fdv_usd": "123456.7",
                "reserve_in_usd": "42000.5",
                "pool_created_at": "2026-12-01T00:00:00Z",
                "volume_usd": {"h1": "100.5", "h24": "999.9"},
                "price_change_percentage": {"h1": "3.5", "h24": "-20.0"},
                "transactions": {"h24": {"buys": 10, "sells": 4, "buyers": 9, "sellers": 4}},
            },
            "relationships": {
                "base_token": {"data": {"id": "solana_MintABC"}},
                "quote_token": {"data": {"id": "solana_So111"}},
                "dex": {"data": {"id": "raydium"}},
            },
        }
        pool = parse_pool(raw, "trending")
        self.assertIsNotNone(pool)
        self.assertEqual(pool.base_token_address, "MintABC")
        self.assertEqual(pool.base_symbol, "ABC")
        self.assertAlmostEqual(pool.volume["h24"], 999.9)
        self.assertEqual(pool.buys_h24, 10)


if __name__ == "__main__":
    unittest.main()
