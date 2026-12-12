"""Submission entry point: input JSON -> output JSON, always checker-valid.

    uv run python -m nesting_core.solve input.json -o output.json              # switches of constants.toml
    uv run python -m nesting_core.solve input.json -o output.json --code NHmPrSbxT   # one table combination
    uv run python -m nesting_core.solve input.json -o output.json --config configs/final_config.json
    uv run python -m nesting_core.solve input.json -o output.json --long       # long mode (run.long_time_limit_s)

Config order: --config JSON {"strategy", "options", "time_limit"} > --code > [switches] of constants.toml
(docs/ma-to-hop.md). --time overrides the time limit. The result
is checked by the local checker; an invalid result falls back to plain greedy B, and as a last
resort to an empty (valid) solution.
"""

import argparse
import json
import sys
import time
from pathlib import Path

from .checker import check
from .combo import configFromSwitches, switchesFromCode
from .constants import section, switches
from .output import _formatNumbers
from .preprocess import loadProblem
from .strategies import getStrategy

CONFIG_DIR = Path(__file__).resolve().parents[1] / "configs"
DEFAULT_CONFIG = CONFIG_DIR / "final_config.json"
LONG_CONFIG = CONFIG_DIR / "long_config.json"  # plan "chế độ chạy lâu" (5-10 min), for data generation
FALLBACK = {"strategy": "greedy_b", "options": {}}
FINAL_CHECK_S = section("run")["final_check_s"]  # time kept for the final checker run and writing the output


def loadConfig(path):
    if path and Path(path).exists():
        return json.loads(Path(path).read_text(encoding="utf-8"))
    return switchConfig()


def switchConfig(code=None, long_mode=False):
    """Config dict from the switches of constants.toml, or from a 9-letter combination code."""
    sw = switchesFromCode(code) if code else switches()
    if long_mode:
        sw["long_mode"] = True
    name, options, time_limit = configFromSwitches(sw)
    return {"strategy": name, "options": options, "time_limit": time_limit}


def solveJson(data, config, time_limit=None):
    """Placements dict for one input; also returns the checker report."""
    t0 = time.perf_counter()
    limit = time_limit or float(config.get("time_limit", section("run")["time_limit_s"]))
    problem = loadProblem(json.loads(json.dumps(data)))
    for attempt in (config, FALLBACK):
        remaining = limit - FINAL_CHECK_S - (time.perf_counter() - t0)
        if remaining <= 1:
            break
        layout = getStrategy(attempt["strategy"]).solve(problem, time.perf_counter() + remaining, **attempt.get("options", {}))
        solution = {"placements": _formatNumbers(layout.toPlacements())}
        report = layout.stats.get("check_report")  # the strategy already checked this exact output
        if report is None or report["n"] != len({p["set_id"] for p in solution["placements"]}):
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
    parser.add_argument("--code", default=None, help="9-letter combination code (docs/ma-to-hop.md)")
    parser.add_argument("--long", action="store_true", help="long mode: run.long_time_limit_s of constants.toml")
    parser.add_argument("--time", type=float, default=None)
    args = parser.parse_args(argv)
    data = json.loads(args.input.read_text(encoding="utf-8"))
    config = loadConfig(args.config) if args.config else switchConfig(args.code, args.long)
    solution, report = solveJson(data, config, args.time)
    text = json.dumps(solution)
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    print(f"n={report['n']} valid={report['valid']} WA={report['WA']:.2f}", file=sys.stderr)


if __name__ == "__main__":
    main()
