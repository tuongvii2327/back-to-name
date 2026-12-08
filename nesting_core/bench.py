"""Benchmark one strategy (+ options) on many input files and write a CSV (brief 08, section 3).

    uv run python -m nesting_core.bench data/raw/train --strategy greedy_b --limit 50 --time 100 \
        --opt scorer=hug --csv results/bench/greedy_b.csv

Every row records engine_version, strategy, strategy_version, git_commit, the options and
the checker result. The CSV name gets the version codes appended:
results/bench/greedy_b.csv -> results/bench/greedy_b_e002_s001.csv (unless --no-version-suffix).
"""

import argparse
import csv
import json
import subprocess
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from .checker import check
from .engine import ENGINE_VERSION
from .output import _formatNumbers
from .preprocess import loadProblem
from .strategies import getStrategy
from .strategies.common import setCount


def gitCommit():
    """Short git commit, with "-dirty" when solver code has uncommitted changes."""
    root = Path(__file__).resolve().parents[1]
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=root, capture_output=True, text=True, check=True
        ).stdout.strip()
        dirty = subprocess.run(
            ["git", "status", "--porcelain", "--", "nesting_core", "scripts", "pyproject.toml"],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return commit + ("-dirty" if dirty else "")


def parseValue(text):
    """'true' -> True, '3' -> 3, '0.5' -> 0.5, '[1,2]' -> list, else the string."""
    low = text.lower()
    if low in ("true", "false"):
        return low == "true"
    try:
        return json.loads(text)
    except ValueError:
        return text


def parseOptions(items):
    options = {}
    for item in items or []:
        for part in item.split(","):
            part = part.strip()
            if not part:
                continue
            key, _, value = part.partition("=")
            options[key.strip()] = parseValue(value.strip())
    return options


def runOne(path, strategy_name, time_limit, options):
    strategy = getStrategy(strategy_name)
    problem = loadProblem(path)
    t0 = time.perf_counter()
    layout = strategy.solve(problem, t0 + time_limit, **options)
    elapsed = time.perf_counter() - t0
    solution = {"placements": _formatNumbers(layout.toPlacements())}
    report = check(json.loads(Path(path).read_text(encoding="utf-8")), solution)
    calls = max(layout.stats.get("place_calls", 0), 1)
    return {
        "file": Path(path).name,
        "valid": report["valid"],
        "n": report["n"],
        "n_layout": setCount(layout),
        "n_max": problem.n_max,
        "util": round(report["utilization"], 4),
        "time_s": round(elapsed, 2),
        "place_ms": round(elapsed / calls * 1000, 1),
        "errors": len(report["errors"]),
        "first_error": str(report["errors"][0]) if report["errors"] else "",
    }


def listFiles(path, limit, shard="0/1", files_list=None):
    if files_list:
        names = [n.strip() for n in Path(files_list).read_text(encoding="utf-8").split() if n.strip()]
        files = [path / n for n in names]
    else:
        files = [path] if path.is_file() else sorted(path.glob("set_*.json"))
    files = files[:limit] if limit else files
    shard_i, shard_n = (int(v) for v in shard.split("/"))
    return files[shard_i::shard_n]


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    parser.add_argument("--strategy", default="greedy_b")
    parser.add_argument("--opt", action="append", help="strategy option key=value (repeat or comma-separate)")
    parser.add_argument("--limit", type=int, default=0, help="first N files (0 = all)")
    parser.add_argument("--files", default=None, help="text file with file names to run")
    parser.add_argument("--time", type=float, default=100.0)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--shard", default="0/1", help="i/n: every n-th file starting at i (for CI)")
    parser.add_argument("--csv", type=Path, default=None)
    parser.add_argument("--tag", default="", help="free label stored in the CSV (e.g. which ideas are on)")
    parser.add_argument("--no-version-suffix", action="store_true")
    args = parser.parse_args(argv)
    options = parseOptions(args.opt)
    strategy = getStrategy(args.strategy)
    files = listFiles(args.path, args.limit, args.shard, args.files)
    run_info = {
        "engine_version": ENGINE_VERSION,
        "strategy": strategy.STRATEGY_NAME,
        "strategy_version": strategy.STRATEGY_VERSION,
        "git_commit": gitCommit(),
        "run_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "options": json.dumps(options, sort_keys=True),
        "tag": args.tag,
        "time_limit": args.time,
        "workers": args.workers,
    }
    print("run:", run_info, flush=True)
    rows = []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(runOne, f, args.strategy, args.time, options) for f in files]
        for fut in as_completed(futures):
            row = {**run_info, **fut.result()}
            rows.append(row)
            print(" ".join(f"{k}={row[k]}" for k in ("file", "valid", "n", "n_max", "time_s")), row["first_error"], flush=True)
    if args.csv and rows:
        rows.sort(key=lambda r: r["file"])
        out = args.csv
        if not args.no_version_suffix:
            out = out.with_name(f"{out.stem}_e{ENGINE_VERSION}_s{strategy.STRATEGY_VERSION}{out.suffix}")
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        print("wrote", out)
    return rows


if __name__ == "__main__":
    main()
