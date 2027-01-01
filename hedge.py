import math

import torch
from pydantic import BaseModel, ConfigDict, Field


class Experiment(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    spot: float = Field(default=100, ge=25, le=400)
    strike: float = Field(default=100, ge=25, le=400)
    volatility: float = Field(default=0.25, ge=0.05, le=0.8)
    fee_bps: float = Field(default=10, ge=0, le=100)
    days: int = Field(default=63, ge=10, le=126, strict=True)
    paths: int = Field(default=2048, ge=128, le=8192, strict=True)
    seed: int = Field(default=42, ge=0, le=2**32 - 1, strict=True)


RATE = 0.03
DAYS_PER_YEAR = 252
STRATEGIES = {"unhedged": None, "weekly": 5, "daily": 1}
STRESS_STRATEGIES = {**STRATEGIES, "threshold": 1}
DELTA_THRESHOLD = 0.10
SCENARIOS = ("calm", "volatile", "jump")
JUMP_SIZE = 0.20


def call_terms(spot, strike, time, volatility):
    scale = volatility * math.sqrt(time)
    d1 = (torch.log(spot / strike) + (RATE + volatility**2 / 2) * time) / scale
    d2 = d1 - scale
    delta = torch.special.ndtr(d1)
    price = spot * delta - strike * math.exp(-RATE * time) * torch.special.ndtr(d2)
    return price, delta


def hedge(prices, settings, interval, premium, capture=8, threshold=None):
    cash = torch.full_like(prices[:, 0], premium)
    shares = torch.zeros_like(cash)
    fees_paid = torch.zeros_like(cash)
    trade_count = torch.zeros_like(cash)
    growth = math.exp(RATE / DAYS_PER_YEAR)
    fee_rate = settings.fee_bps / 10_000
    replay = []

    for day in range(settings.days + 1):
        spot = prices[:, day]
        if day:
            cash = cash * growth
        previous_shares = shares
        if day == settings.days:
            option = (spot - settings.strike).clamp(min=0)
            delta = torch.zeros_like(shares)
            target = delta
        else:
            option, delta = call_terms(
                spot, settings.strike, (settings.days - day) / DAYS_PER_YEAR,
                settings.volatility,
            )
            target = delta if interval and day % interval == 0 else shares
            if threshold is not None:
                target = torch.where((delta - shares).abs() >= threshold, delta, shares)

        trade = target - shares
        fee = trade.abs() * spot * fee_rate
        cash = cash - trade * spot - fee
        fees_paid = fees_paid + fee
        trade_count = trade_count + (trade != 0)
        shares = target
        pnl = cash + shares * spot - option
        if capture:
            columns = (pnl, shares, trade, fee, cash, option)
            if threshold is not None:
                columns += (previous_shares, delta, (delta - previous_shares).abs())
            replay.append(torch.stack([column[:capture] for column in columns]))

    if not capture:
        return pnl, fees_paid, trade_count, []
    trails = torch.stack(replay, dim=0).permute(2, 0, 1).tolist()
    keys = ("pnl", "shares", "trade", "fee", "cash", "option")
    if threshold is not None:
        keys += ("previous_shares", "target_shares", "gap")
    ledger = [[dict(zip(keys, row)) for row in path] for path in trails]
    if threshold is not None:
        for path in ledger:
            for row in path[:-1]:
                row["decision"] = "rebalance" if row["gap"] >= threshold else "skip"
            path[-1]["decision"] = "liquidate" if path[-1]["trade"] else "settled"
    return pnl, fees_paid, trade_count, ledger


def draw_shocks(settings):
    generator = torch.Generator().manual_seed(settings.seed)
    return torch.randn((settings.paths, settings.days), dtype=torch.float64, generator=generator)


def stock_paths(settings, shocks, scenario="calm"):
    dt = 1 / DAYS_PER_YEAR
    shock_day = (settings.days + 1) // 2
    volatility = torch.full_like(shocks[0], settings.volatility)
    if scenario == "volatile":
        volatility[shock_day - 1:] *= 2
    moves = (RATE - volatility.square() / 2) * dt + volatility * math.sqrt(dt) * shocks
    if scenario == "jump":
        moves[:, shock_day - 1] += math.log1p(JUMP_SIZE)
    future = settings.spot * torch.exp(moves.cumsum(dim=1))
    start = torch.full_like(future[:, :1], settings.spot)
    return torch.cat((start, future), dim=1)


def analyze(settings, prices, include_worst=False, capture=8):
    premium, _ = call_terms(prices[0, 0], settings.strike, settings.days / DAYS_PER_YEAR, settings.volatility)

    strategies = {}
    worst_paths = {}
    replays = [{"spot": path, "strategies": {}} for path in prices[:capture].tolist()]
    policies = STRESS_STRATEGIES if include_worst else STRATEGIES
    for name, interval in policies.items():
        threshold = DELTA_THRESHOLD if name == "threshold" else None
        pnl, fees, count_trades, trails = hedge(prices, settings, interval, premium.item(),
                                                capture=capture, threshold=threshold)
        strategies[name] = {
            "mean": pnl.mean().item(),
            "p05": torch.quantile(pnl, 0.05).item(),
            "mean_fees": fees.mean().item(),
            "loss_rate": (pnl < 0).double().mean().item(),
            "outcomes": pnl.tolist(),
        }
        if include_worst:
            count = max(1, (settings.paths + 19) // 20)
            strategies[name]["tail_mean"] = torch.topk(pnl, count, largest=False).values.mean().item()
            strategies[name]["mean_trades"] = count_trades.mean().item()
            index = int(pnl.argmin())
            strategies[name]["worst_path"] = index
            worst_paths.setdefault(index, []).append(name)
        for replay, trail in zip(replays, trails):
            replay["strategies"][name] = trail
    if include_worst and capture:
        for index, replay in enumerate(replays):
            replay["path_index"] = index
            replay["worst_for"] = worst_paths.get(index, [])
        extra = [index for index in worst_paths if index >= len(replays)]
        if extra:
            selected = prices[extra]
            additional = [{"path_index": index, "spot": path, "strategies": {},
                           "worst_for": worst_paths[index]}
                          for index, path in zip(extra, selected.tolist())]
            for name, interval in policies.items():
                threshold = DELTA_THRESHOLD if name == "threshold" else None
                _, _, _, trails = hedge(selected, settings, interval, premium.item(), threshold=threshold)
                for replay, trail in zip(additional, trails):
                    replay["strategies"][name] = trail
            replays.extend(additional)
    return {
        "settings": settings.model_dump(),
        "rate": RATE,
        "premium": premium.item(),
        "strategies": strategies,
        "replays": replays,
    }


@torch.inference_mode()
def simulate(settings):
    return analyze(settings, stock_paths(settings, draw_shocks(settings)))


@torch.inference_mode()
def stress_test(settings, capture=8):
    shocks = draw_shocks(settings)
    scenarios = {}
    for name in SCENARIOS:
        result = analyze(settings, stock_paths(settings, shocks, name), include_worst=True, capture=capture)
        result["event_day"] = None if name == "calm" else (settings.days + 1) // 2
        scenarios[name] = result
    return {"scenarios": scenarios, "delta_threshold": DELTA_THRESHOLD}
