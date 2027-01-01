# Hedge Replay

Hedge Replay is a stress test for a short European call. Compare an unhedged position with daily and weekly delta hedges under three price scenarios. Select a cell in the stress comparison to inspect the trades on the worst simulated path for that scenario and strategy.

[Public demo](https://hedge-replay-lab.vercel.app/) · [Four-seed benchmark CSV](https://hedge-replay-lab.vercel.app/benchmark.csv)

## Run locally

Use Python 3.12 and a virtual environment.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m uvicorn app:app --port 8765
```

Open [Hedge Replay](http://127.0.0.1:8765). Try the default run, then change the fee to 50 basis points and keep the seed fixed. Scrub a worst path to expiry to see the final stock sale and option payoff. **Export CSV** downloads paired per-path outcomes for the active scenario.

## Model

The simulator sells one European call at its Black–Scholes value. Weekly and daily hedges target analytical delta at their scheduled rebalance dates. The hedge uses the initial pricing volatility throughout the test. Cash accrues interest at 3% annually on a 252-trading-day calendar. Every stock trade incurs a proportional fee and remaining shares are liquidated at expiry. Before expiry, P&L includes the option's mark-to-model liability.

All three scenarios share the same starting premium and draw from the same seeded normal shocks. The base path is geometric Brownian motion with risk-neutral drift. The volatile case doubles the path volatility halfway through the simulation. The jump case applies a one-off 20% upward price shock on the same day. This deterministic jump is a stress, so average jump-case P&L is conditional on that shock and does not estimate the probability of a market jump. The worst-5% figure is the average of the lowest `ceil(paths × 0.05)` outcomes. Each worst replay is selected by the lowest final P&L for that strategy, then replayed across all three strategies on the exact same path.

PyTorch batches price generation and hedge accounting across paths on CPU in float64. FastAPI validates experiment parameters and serves results along with the browser client. The browser draws the replay and outcome distribution with Canvas and supplies keyboard controls and a tabular trade ledger.

## Reproduce the comparison

```powershell
.\.venv\Scripts\python benchmark.py
.\.venv\Scripts\python -m pip install httpx
.\.venv\Scripts\python -m unittest -v
.\.venv\Scripts\python export_demo.py
```

The benchmark uses four seeds and 2,048 paths per seed with a ₹100 spot and strike, 25% starting volatility, and 63 trading days. Figures are daily minus weekly, averaged across seeds, in rupees per option on one share. Positive tail differences mean daily had a better average outcome in the worst 5% of its paths.

| Scenario | Tail difference at 10 bps | Extra fees at 10 bps | Tail difference at 50 bps | Extra fees at 50 bps |
| --- | ---: | ---: | ---: | ---: |
| Calm | ₹1.30 | ₹0.14 | ₹0.42 | ₹0.69 |
| Volatile | ₹2.47 | ₹0.18 | ₹1.20 | ₹0.89 |
| Jump | ₹2.42 | ₹0.10 | ₹1.96 | ₹0.48 |

At 50 bps, daily hedging improved tail P&L in all four seeds in all three scenarios. The improvement averaged ₹0.42 in the calm regime and ₹1.96 in the jump regime. Tail P&L already includes fees. The fees in the table describe the cost of trading more often and should not be subtracted again.

The static export writes `public-demo/` with three fee presets and the four-seed benchmark CSV. The published replays use seed 42 and store rounded values for transfer. Serve the directory at a site root to try the same public build locally.
