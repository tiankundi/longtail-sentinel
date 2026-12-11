# Long-Tail Sentinel 长尾异动哨兵

**An autonomous agent that watches Solana's long tail so you don't have to.**
Thousands of new Solana pools appear every day; almost all are noise, but a
few are the start of something real — a volume explosion, a violent price
move, liquidity rushing in or draining out. Long-Tail Sentinel scans the
Solana pool universe on every run, scores each pool for anomalous behaviour
with a fully explainable model, and publishes a ranked daily watchlist where
**every entry states exactly which signals fired and the numbers behind
them**.

Built for the **Long Tail hackathon** (CoinGecko API × Superteam), AI Agents track.

*Data by CoinGecko API*

---

## What it does

1. **Universe scan** — pulls Solana pools from three GeckoTerminal feeds
   (trending, brand-new, top by 24h volume), de-duplicates them, and keeps
   the long tail that is real enough to matter (reserve ≥ $1,500 and
   24h volume ≥ $5,000 by default; both configurable).
2. **Anomaly scoring** — every pool gets four sub-scores in [0, 100]:
   | Dimension | Weight | What it measures |
   |---|---|---|
   | Volume surge | 0.35 | Recent volume rate vs the pool's own baseline rate (baseline window capped at pool age, so new pools can't fake a surge) |
   | Price move | 0.30 | Strongest absolute price change, 1h weighted over 24h |
   | Liquidity change | 0.20 | Reserve (TVL) change vs the previous run's snapshot; on first sighting, a clearly-labelled liquidity-risk proxy (thin reserve + extreme turnover) |
   | New-pool age | 0.15 | Exponential freshness decay — brand-new pools are where long-tail anomalies start |
3. **Daily watchlist** — a Markdown + JSON report with the top anomalies,
   each with pool/token addresses, sub-scores, and human-readable trigger
   reasons with the raw numbers. Sample output: [`examples/`](examples/).
4. **Market enrichment** — watchlist tokens are matched against CoinGecko's
   Solana-ecosystem listings to attach market cap / rank context when a
   listing exists.

Scores are anomaly indicators, **not** investment advice.

## How CoinGecko API is used

CoinGecko is the agent's only data source, in two forms:

- **GeckoTerminal** (CoinGecko's on-chain data network, free public API) —
  Solana pool discovery and per-pool metrics: prices, volume by window,
  price-change percentages, reserve/liquidity, transaction counts, pool
  creation times.
- **CoinGecko API** (`/coins/markets`, Solana ecosystem category) — listed
  market context (market cap, rank, 24h change) for enrichment.

If the `COINGECKO_API_KEY` environment variable is set, CoinGecko requests
carry the Analyst-plan `x-cg-pro-api-key` header for higher rate limits.
Without a key the agent automatically degrades to the free key-less public
endpoints — same pipeline, lower limits. **Keys are read from the
environment only; they are never written to disk or into this repository.**

## How Solana is used

Solana is the chain being watched and the reason the product exists: its
permissionless DEX ecosystem (Raydium, Pump.fun, Meteora, Orca…) creates
thousands of long-tail pools daily, far beyond manual monitoring. Every
record in the watchlist is identified by its Solana pool address and token
mint, and links out to its live chart.

## Screenshots

Real output from the 2026-12-09 run (120 Solana pools scanned):

![Daily watchlist](docs/screenshots/watchlist.png)

![Why each token is on the list](docs/screenshots/why-listed.png)

![Explainable scoring model](docs/screenshots/scoring-model.png)

## Setup / Quick start

Requirements: Python 3.11+ — **standard library only, nothing to install.**

```bash
# optional: use an Analyst-plan key (otherwise free key-less mode)
export COINGECKO_API_KEY=your_key_here   # never commit this

python -m sentinel run                   # one full scan
# -> reports/watchlist-<timestamp>.md and .json
# -> data/state/snapshots.json updated for the next run's liquidity diff

python -m sentinel run --top 10 --out out/   # custom size / output dir
python -m sentinel run --no-enrich           # skip CoinGecko enrichment
python -m unittest discover -s tests         # offline unit tests
```

Run it on a schedule (e.g. cron every hour, or once a day for the daily
watchlist) and the liquidity-change dimension becomes a true run-over-run
diff; the first run seeds the snapshot.

## Project layout

```
longtail-sentinel/
├── sentinel/
│   ├── cli.py             # `python -m sentinel run`
│   ├── geckoterminal.py   # GeckoTerminal pool feeds (trending / new / top)
│   ├── coingecko.py       # CoinGecko market enrichment (key-aware)
│   ├── models.py          # pool record + API response parsing
│   ├── scoring.py         # explainable anomaly scoring (formulas in docstring)
│   ├── state.py           # liquidity snapshot persistence
│   ├── report.py          # Markdown + JSON watchlist rendering
│   ├── http_client.py     # stdlib HTTP with retry/backoff + rate limiting
│   └── config.py          # weights, filters, env-based key handling
├── tests/test_scoring.py  # offline unit tests (fixtures, no network)
├── examples/              # a real watchlist produced by an actual run
├── docs/screenshots/      # screenshots from a real run
├── data/state/            # runtime snapshots (git-ignored)
└── reports/               # generated watchlists (git-ignored)
```

## License

MIT — see [LICENSE](LICENSE).

---

*Data by CoinGecko API*
