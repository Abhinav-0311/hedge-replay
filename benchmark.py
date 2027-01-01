import csv
import sys
from statistics import mean

from hedge import Experiment, SCENARIOS, stress_test


def write_benchmark(output):
    writer = csv.writer(output)
    writer.writerow(("fee_bps", "scenario", "daily_minus_weekly_tail_inr",
                     "daily_minus_weekly_fees_inr", "seeds_daily_improves_tail", "seeds"))
    seeds = (11, 42, 73, 104)
    for fee in (0, 10, 50):
        runs = [stress_test(Experiment(fee_bps=fee, seed=seed))["scenarios"] for seed in seeds]
        for scenario in SCENARIOS:
            differences = []
            fees = []
            for run in runs:
                strategies = run[scenario]["strategies"]
                daily, weekly = strategies["daily"], strategies["weekly"]
                differences.append(daily["tail_mean"] - weekly["tail_mean"])
                fees.append(daily["mean_fees"] - weekly["mean_fees"])
            writer.writerow((fee, scenario, round(mean(differences), 4), round(mean(fees), 4),
                             sum(delta > 0 for delta in differences), len(seeds)))


if __name__ == "__main__":
    write_benchmark(sys.stdout)
