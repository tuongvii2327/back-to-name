"""Download merged benchmark CSVs from GitHub Actions runs and record them.

    uv run python scripts/fetch_bench.py 47846169092 47846160511 --repo owner/name

Each run's CSV goes to results/bench/ and one summary row per run is appended to
results/bench_results.csv (skipped when that CSV is already recorded).
"""

import argparse
import csv
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from merge_bench import recordRun, summarize  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("runs", nargs="+")
    parser.add_argument("--repo", default=None)
    parser.add_argument("--out", type=Path, default=ROOT / "results" / "bench")
    parser.add_argument("--record", type=Path, default=ROOT / "results" / "bench_results.csv")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    recorded = set()
    if args.record.exists():
        with open(args.record, encoding="utf-8") as handle:
            recorded = {r["csv"] for r in csv.DictReader(handle)}
    for run in args.runs:
        with tempfile.TemporaryDirectory() as tmp:
            cmd = ["gh", "run", "download", run, "-n", "bench-results", "-D", tmp]
            if args.repo:
                cmd += ["-R", args.repo]
            subprocess.run(cmd, check=True)
            for path in Path(tmp).rglob("*.csv"):
                with open(path, encoding="utf-8") as handle:
                    rows = list(csv.DictReader(handle))
                if not rows or "n" not in rows[0] or path.name == args.record.name:
                    continue  # old artifacts also carried the committed results folder
                target = args.out / path.name
                target.write_bytes(path.read_bytes())
                if path.name in recorded:
                    print("already recorded", path.name)
                    continue
                stats = summarize(rows, float(rows[0]["time_limit"]))
                recordRun(args.record, rows[0], stats, path.name)
                recorded.add(path.name)
                print(f"{path.name}: n_mean={stats['n_mean']:.3f} invalid={stats['invalid']} time_max={stats['time_max']}")


if __name__ == "__main__":
    main()
