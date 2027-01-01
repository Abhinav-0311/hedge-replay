import csv
import random
import sys
from statistics import mean, quantiles

from hedge import Experiment, SCENARIOS, stress_test


def bootstrap_interval(paired_differences):
    generator = random.Random(6543)
    draws = [mean(generator.choices(paired_differences, k=len(paired_differences)))
             for _ in range(2000)]
    cutoffs = quantiles(draws, n=40, method="inclusive")
    return cutoffs[0], cutoffs[-1]


def write_benchmark(output):
    writer = csv.writer(output)
    writer.writerow(("fee_bps", "scenario", "comparison_baseline", "threshold_minus_baseline_tail_inr",
                     "tail_difference_ci95_low_inr", "tail_difference_ci95_high_inr",
                     "threshold_minus_baseline_fees_inr", "threshold_minus_baseline_trades",
                     "seeds_threshold_improves_tail", "seeds"))
    seeds = range(201, 213)
    for fee in (0, 10, 50):
        runs = [stress_test(Experiment(fee_bps=fee, seed=seed), capture=0)["scenarios"] for seed in seeds]
        for scenario in SCENARIOS:
            for baseline in ("daily", "weekly"):
                paired = [run[scenario]["strategies"] for run in runs]
                differences = [row["threshold"]["tail_mean"] - row[baseline]["tail_mean"]
                               for row in paired]
                fees = mean(row["threshold"]["mean_fees"] - row[baseline]["mean_fees"]
                            for row in paired)
                trades = mean(row["threshold"]["mean_trades"] - row[baseline]["mean_trades"]
                              for row in paired)
                low, high = bootstrap_interval(differences)
                writer.writerow((fee, scenario, baseline, round(mean(differences), 4),
                                 round(low, 4), round(high, 4), round(fees, 4), round(trades, 4),
                                 sum(delta > 0 for delta in differences), len(seeds)))


if __name__ == "__main__":
    write_benchmark(sys.stdout)
