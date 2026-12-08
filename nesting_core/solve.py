"""Submission entry point: input JSON -> output JSON, always checker-valid.

    uv run python -m nesting_core.solve input.json -o output.json [--config configs/final_config.json] [--time 100]
    uv run python -m nesting_core.solve input.json -o output.json --long     # chế độ chạy lâu (5-10 phút)

The config file holds {"strategy": name, "options": {...}, "time_limit": seconds}. The result
is checked by the local checker; an invalid result falls back to plain greedy B, and as a last
resort to an empty (valid) solution.
"""

import argparse
import json
import sys
import time
from pathlib import Path

from .checker import check
from .output import _formatNumbers
from .preprocess import loadProblem
from .strategies import getStrategy

CONFIG_DIR = Path(__file__).resolve().parents[1] / "configs"
DEFAULT_CONFIG = CONFIG_DIR / "final_config.json"
LONG_CONFIG = CONFIG_DIR / "long_config.json"  # plan "chế độ chạy lâu" (5-10 min), for data generation
FALLBACK = {"strategy": "greedy_b", "options": {}}
FINAL_CHECK_S = 2.0  # time kept for the final checker run and writing the output


def loadConfig(path):
    if path and Path(path).exists():
        return json.loads(Path(path).read_text(encoding="utf-8"))
    return {"strategy": "portfolio", "options": {}, "time_limit": 100}


def solveJson(data, config, time_limit=None):
    """Placements dict for one input; also returns the checker report."""
    t0 = time.perf_counter()
    limit = time_limit or float(config.get("time_limit", 100))
    problem = loadProblem(json.loads(json.dumps(data)))
    for attempt in (config, FALLBACK):
        remaining = limit - FINAL_CHECK_S - (time.perf_counter() - t0)
        if remaining <= 1:
            break
        layout = getStrategy(attempt["strategy"]).solve(problem, time.perf_counter() + remaining, **attempt.get("options", {}))
        solution = {"placements": _formatNumbers(layout.toPlacements())}
        report = check(data, solution)
        if report["valid"]:
            return solution, report
    empty = {"placements": []}
    return empty, check(data, empty)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("-o", "--output", type=Path, default=None)
    parser.add_argument("--config", type=Path, default=None)
    parser.add_argument("--long", action="store_true", help="long mode: configs/long_config.json (about 10 min)")
    parser.add_argument("--time", type=float, default=None)
    args = parser.parse_args(argv)
    data = json.loads(args.input.read_text(encoding="utf-8"))
    config_path = args.config or (LONG_CONFIG if args.long else DEFAULT_CONFIG)
    solution, report = solveJson(data, loadConfig(config_path), args.time)
    text = json.dumps(solution)
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    print(f"n={report['n']} valid={report['valid']} WA={report['WA']:.2f}", file=sys.stderr)


if __name__ == "__main__":
    main()
