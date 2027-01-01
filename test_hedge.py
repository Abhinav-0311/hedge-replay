import math
import unittest

import torch
from fastapi.testclient import TestClient

from app import app
from hedge import DAYS_PER_YEAR, DELTA_THRESHOLD, RATE, Experiment, call_terms, hedge, stress_test


class HedgeTests(unittest.TestCase):
    def test_reference_call(self):
        value, delta = call_terms(torch.tensor(100.0, dtype=torch.float64), 100, 1, 0.25)
        self.assertAlmostEqual(value.item(), 11.348476825143514, places=10)
        self.assertAlmostEqual(delta.item(), 0.5967717843205242, places=10)

    def test_unhedged_expiry(self):
        settings = Experiment(days=10)
        prices = torch.tensor([[100.0] * 10 + [120.0]], dtype=torch.float64)
        pnl, fees, _, _ = hedge(prices, settings, None, 5)
        self.assertAlmostEqual(pnl.item(), 5 * math.exp(RATE * 10 / DAYS_PER_YEAR) - 20)
        self.assertEqual(fees.item(), 0)

    def test_ledger_reconciles_cash_and_fees(self):
        settings = Experiment(days=10, fee_bps=10)
        prices = torch.linspace(100, 120, 11, dtype=torch.float64).unsqueeze(0)
        pnl, fees, _, trails = hedge(prices, settings, 5, 5)
        cash, shares, expected_fees = 5, 0, 0
        for day, row in enumerate(trails[0]):
            spot = prices[0, day].item()
            if day:
                cash *= math.exp(RATE / DAYS_PER_YEAR)
            if day not in (0, 5, 10):
                self.assertEqual(row["trade"], 0)
            fee = abs(row["trade"]) * spot * 0.001
            shares += row["trade"]
            cash -= row["trade"] * spot + fee
            expected_fees += fee
            self.assertAlmostEqual(row["cash"], cash)
            self.assertAlmostEqual(row["shares"], shares)
            self.assertAlmostEqual(row["pnl"], cash + shares * spot - row["option"])
        self.assertEqual(shares, 0)
        self.assertAlmostEqual(pnl.item(), cash - 20)
        self.assertAlmostEqual(fees.item(), expected_fees)

    def test_api_fee_comparison_and_reproducibility(self):
        client = TestClient(app)
        inputs = {"days": 10, "paths": 128, "seed": 12}
        response = client.post("/api/experiment", json=inputs)
        self.assertEqual(response.status_code, 200)
        first = response.json()
        self.assertEqual(first, client.post("/api/experiment", json=inputs).json())
        no_fee = client.post("/api/experiment", json={**inputs, "fee_bps": 0}).json()
        self.assertEqual(first["replays"][0]["spot"], no_fee["replays"][0]["spot"])
        self.assertEqual(first["strategies"]["unhedged"], no_fee["strategies"]["unhedged"])
        self.assertLess(first["strategies"]["daily"]["mean"], no_fee["strategies"]["daily"]["mean"])
        self.assertEqual(client.post("/api/experiment", json={"paths": 99999}).status_code, 422)

    def test_stress_replay_and_tail_reconcile(self):
        settings = Experiment(days=10, paths=128, seed=12)
        response = TestClient(app).post("/api/stress", json=settings.model_dump())
        self.assertEqual(response.status_code, 200)
        scenarios = response.json()["scenarios"]
        calm = scenarios["calm"]["replays"][0]["spot"]
        event = scenarios["jump"]["event_day"]
        for name in ("jump", "volatile"):
            self.assertEqual(scenarios[name]["replays"][0]["spot"][:event], calm[:event])
        for stock, baseline in zip(scenarios["jump"]["replays"][0]["spot"][event:], calm[event:]):
            self.assertAlmostEqual(stock / baseline, 1.2)
        for scenario in scenarios.values():
            self.assertEqual(scenario["premium"], scenarios["calm"]["premium"])
            for strategy, stats in scenario["strategies"].items():
                low = sorted(stats["outcomes"])[:7]
                self.assertAlmostEqual(stats["tail_mean"], sum(low) / len(low))
                index = stats["worst_path"]
                self.assertEqual(stats["outcomes"][index], low[0])
                replay = next(row for row in scenario["replays"] if row["path_index"] == index)
                self.assertAlmostEqual(replay["strategies"][strategy][-1]["pnl"], low[0])

    def test_stress_fee_change_preserves_sample_paths(self):
        base = stress_test(Experiment(days=10, paths=128, fee_bps=0))["scenarios"]
        high = stress_test(Experiment(days=10, paths=128, fee_bps=50))["scenarios"]
        for name in base:
            self.assertEqual(base[name]["replays"][0]["spot"], high[name]["replays"][0]["spot"])
            self.assertEqual(base[name]["strategies"]["unhedged"], high[name]["strategies"]["unhedged"])
            self.assertLess(high[name]["strategies"]["daily"]["tail_mean"],
                            base[name]["strategies"]["daily"]["tail_mean"])

    def test_threshold_replays_trade_skip_and_liquidation(self):
        settings = Experiment(days=10)
        prices = torch.tensor([[100, 100, 100, 110, 110, 110, 95, 95, 102, 102, 102]],
                              dtype=torch.float64)
        _, _, trades, trails = hedge(prices, settings, 1, 5, threshold=DELTA_THRESHOLD)
        path = trails[0]
        self.assertEqual(path[0]["decision"], "rebalance")
        self.assertEqual(path[1]["decision"], "skip")
        self.assertEqual(path[3]["decision"], "rebalance")
        self.assertEqual(path[-1]["decision"], "liquidate")
        self.assertEqual(path[-1]["shares"], 0)
        self.assertEqual(trades.item(), sum(row["trade"] != 0 for row in path))
        for row in path[:-1]:
            self.assertAlmostEqual(row["gap"], abs(row["target_shares"] - row["previous_shares"]))
            expected = row["target_shares"] if row["gap"] >= DELTA_THRESHOLD else row["previous_shares"]
            self.assertEqual(row["shares"], expected)


if __name__ == "__main__":
    unittest.main()
