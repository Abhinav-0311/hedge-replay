# Hedge Replay

Hedge Replay is a stress test for a short European call. Compare weekly, daily, and threshold delta hedges against an unhedged position in three market scenarios. Select a cell to open the worst path for that strategy. The threshold replay shows the shares held, daily target, gap, and decision.

[Public demo](https://hedge-replay-lab.vercel.app/) · [12-seed benchmark CSV](https://hedge-replay-lab.vercel.app/benchmark.csv)

## Run locally

Use Python 3.12 and a virtual environment.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m uvicorn app:app --port 8765
```

Open [Hedge Replay](http://127.0.0.1:8765). Try the default run, then change the fee to 50 basis points and keep the seed fixed. Scrub a worst path to expiry to see the final stock sale and option payoff. **Export CSV** downloads paired per-path outcomes for the active scenario.

## Model

The simulator sells one European call at its Black–Scholes value. Weekly and daily hedges target analytical delta on their scheduled dates. The threshold hedge checks the same target each day from opening and trades to it when the absolute gap is at least 0.10 shares. All policies use the initial pricing volatility throughout the test. Cash accrues interest at 3% annually on a 252-trading-day calendar. Each stock trade incurs a proportional fee. The simulator liquidates any remaining shares at expiry and counts each nonzero stock trade, including the opening and closing trades. Before expiry, P&L includes the option's mark-to-model liability.

All three scenarios share the same starting premium and draw from the same seeded normal shocks. The base path is geometric Brownian motion with risk-neutral drift. The volatile case doubles the path volatility halfway through the simulation. The jump case applies a one-off 20% upward price shock on the same day. Jump-case P&L is conditional on that specified shock. The worst-5% figure is the average of the lowest `ceil(paths × 0.05)` outcomes. Each worst replay is selected by the lowest final P&L for the chosen strategy and shows all strategies on the exact same path.

PyTorch batches price generation and hedge accounting across paths on CPU in float64. FastAPI validates experiment parameters and serves results along with the browser client. The browser draws the replay and outcome distribution with Canvas and supplies keyboard controls and a tabular trade ledger.

## Reproduce the comparison

```powershell
.\.venv\Scripts\python benchmark.py
.\.venv\Scripts\python -m pip install httpx
.\.venv\Scripts\python -m unittest -v
.\.venv\Scripts\python export_demo.py
```

The benchmark uses seeds 201–212 and 2,048 paired paths per seed with a ₹100 spot and strike, 25% starting volatility, and 63 trading days. The threshold is fixed at 0.10 shares across all runs. For each seed, it calculates the difference in worst-5% P&L between the threshold policy and each baseline. The CSV reports the mean differences and 95% percentile intervals from 2,000 bootstrap resamples of those paired seed-level differences. The intervals describe simulation variability under the chosen settings.

| Scenario at 50 bps | Worst-5% P&L vs. daily | Fees vs. daily | Trades vs. daily | Worst-5% P&L vs. weekly |
| --- | ---: | ---: | ---: | ---: |
| Calm | +₹0.32 | −₹0.57 | −52.0 | +₹0.64 |
| Volatile | +₹0.69 | −₹0.55 | −48.6 | +₹1.62 |
| Jump | −₹0.04 | −₹0.45 | −53.5 | +₹1.86 |

At 50 bps, the threshold hedge improved average worst-5% P&L against daily in calm and volatile scenarios on all 12 seeds. The jump estimate was close to zero and its interval spans both signs (−₹0.097 to +₹0.015). At 10 bps, daily finished ahead in calm and jump scenarios. At the tested fee levels, threshold beat weekly on worst-5% P&L across all three scenarios. Tail P&L includes trading fees.

The static export writes `public-demo/` with three fee presets and the 12-seed benchmark CSV. The published replays use seed 42 and store rounded values for transfer. Serve the directory at a site root to try the same public build locally.
