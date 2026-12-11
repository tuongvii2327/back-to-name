"""strategy_runs.csv from the fast-config tags (stage 5 of the label queue: f* configs, 110 s each).

    uv run python -m ml.ai.build_strategy_runs [--prefix f]

data/ai/strategy_runs.csv  1 row = 1 (file, strategy): file, strategy, n, n_max, valid, time_s
An invalid run is kept with valid = 0 (the strategy model counts it as n = 0). If a unit has several results,
the first valid one with the highest n is kept.
"""

import argparse
import json
import sys

from ml.ai.common import DATA_DIR, ROOT, writeCsv

sys.path.insert(0, str(ROOT / "scripts"))

import label_poses  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--prefix", default="f", help="config ids that start with this are fast strategies")
    args = parser.parse_args(argv)
    best = {}  # (file, strategy) -> row
    for name, message in sorted(label_poses.resultMessages().items()):
        _, cfg, stem, _rest = name.split("/", 3)
        if not cfg.startswith(args.prefix):
            continue
        try:
            info = json.loads(message)
        except ValueError:
            continue
        valid = int(bool(info.get("valid")))
        row = {
            "file": stem,
            "strategy": cfg,
            "n": int(info["n"]) if valid else 0,
            "n_max": int(info["n_max"]),
            "valid": valid,
            "time_s": info.get("time_s"),
        }
        old = best.get((stem, cfg))
        if old is None or (row["valid"], row["n"]) > (old["valid"], old["n"]):
            best[(stem, cfg)] = row
    rows = sorted(best.values(), key=lambda r: (r["file"], r["strategy"]))
    writeCsv(DATA_DIR / "strategy_runs.csv", rows)
    files = {r["file"] for r in rows}
    strategies = sorted({r["strategy"] for r in rows})
    print(f"{len(rows)} runs, {len(files)} files, strategies {strategies}")


if __name__ == "__main__":
    main()
