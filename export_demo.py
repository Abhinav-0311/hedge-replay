import gzip
import json
import shutil
from pathlib import Path

from benchmark import write_benchmark
from hedge import Experiment, stress_test


ROOT = Path(__file__).resolve().parent
DESTINATION = ROOT / "public-demo"


def compact(value):
    if isinstance(value, float):
        return round(value, 6)
    if isinstance(value, list):
        return [compact(item) for item in value]
    if isinstance(value, dict):
        return {key: compact(item) for key, item in value.items()}
    return value


def main():
    runs = DESTINATION / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    for filename in ("app.js", "style.css", "hedge-replay-logo.svg"):
        shutil.copyfile(ROOT / "web" / filename, DESTINATION / filename)
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    (DESTINATION / "index.html").write_text(
        html.replace('data-mode="live"', 'data-mode="published"'), encoding="utf-8"
    )
    for fee in (0, 10, 50):
        result = stress_test(Experiment(fee_bps=fee))
        for scenario in result["scenarios"].values():
            scenario["replays"] = [row for row in scenario["replays"]
                                   if row["path_index"] < 2 or row["worst_for"]]
        raw = json.dumps(compact(result), separators=(",", ":")).encode()
        output = runs / f"fee-{fee}.bin"
        output.write_bytes(gzip.compress(raw, mtime=0))
        print(f"{output.relative_to(ROOT)} {output.stat().st_size:,} bytes")
    with (DESTINATION / "benchmark.csv").open("w", encoding="utf-8", newline="") as output:
        write_benchmark(output)


if __name__ == "__main__":
    main()
