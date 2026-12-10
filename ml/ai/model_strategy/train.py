"""Model strategy: which fast strategy (2-minute budget) reaches the highest n on a file (brief 07, 9b step 3).

    uv run python -m ml.ai.model_strategy.train

Input : data/ai/set_features.csv + data/ai/strategy_runs.csv, 1 row = 1 (file, strategy) run under the contest
        budget: file, strategy, n, n_max, valid, time_s  (strategy = config tag, e.g. c24_120, tile_120, greedy_b).
        Not built yet: it needs the fast strategies run on the training files (see README).
Target: the strategy with the highest valid n (tie -> faster). Score: mean regret in pieces
        (n of the best strategy - n of the picked one).
Output: ml/ai/runs/model_strategy/<run>/; metrics compare with "always the best single strategy" and the oracle.
"""

from collections import defaultdict

import numpy as np

from ml.ai.common import DATA_DIR, loadConfig, matrix, readCsv, saveMetrics, splitHoldout, startRun
from ml.ai.trainer import selectAndFit
from ml.features import FEATURE_VERSION, SET_FEATURES

RUNS_CSV = DATA_DIR / "strategy_runs.csv"


def runTable():
    """{file: {strategy: (n, time_s)}} of valid runs (an invalid run counts as n = 0)."""
    table = defaultdict(dict)
    for r in readCsv(RUNS_CSV):
        n = int(r["n"]) if r["valid"] in ("1", "True", "true") else 0
        table[r["file"].removesuffix(".json")][r["strategy"]] = (n, float(r["time_s"]))
    return table


def winner(runs):
    return max(runs, key=lambda s: (runs[s][0], -runs[s][1]))


def main():
    if not RUNS_CSV.exists():
        raise SystemExit(f"missing {RUNS_CSV}: run the fast strategies on the training files first (README)")
    cfg = loadConfig("model_strategy")
    feats = {r["file"]: r for r in readCsv(DATA_DIR / "set_features.csv")}
    table = runTable()
    strategies = sorted({s for runs in table.values() for s in runs})
    rows = [
        {**feats[f], "label": winner(runs), "runs": runs}
        for f, runs in table.items()
        if f in feats and set(runs) == set(strategies)  # only files every strategy ran on
    ]

    def regret(y, pred, rws):
        return float(np.mean([r["runs"][r["label"]][0] - r["runs"][p][0] for r, p in zip(rws, pred, strict=True)]))

    train, hold = splitHoldout(rows)
    run_dir, log = startRun("model_strategy", {**cfg, "feature_version": FEATURE_VERSION, "strategies": strategies})
    log.info("%d files x %d strategies: %d train, %d hold-out", len(rows), len(strategies), len(train), len(hold))
    x, y = matrix(train, SET_FEATURES), np.array([r["label"] for r in train])
    model, best = selectAndFit(cfg, "cls", x, y, train, regret, run_dir, log)
    metrics = {"best": best, "strategies": strategies, "n_train": len(train), "n_holdout": len(hold)}
    if hold:
        pred = model.predict(matrix(hold, SET_FEATURES))
        single = max(strategies, key=lambda s: sum(r["runs"][s][0] for r in train))
        metrics["holdout"] = {
            "accuracy": float(np.mean(pred == np.array([r["label"] for r in hold]))),
            "n_model": sum(r["runs"][p][0] for r, p in zip(hold, pred, strict=True)),
            "n_always_" + single: sum(r["runs"][single][0] for r in hold),
            "n_oracle": sum(r["runs"][r["label"]][0] for r in hold),
            "regret_pieces": regret(None, pred, hold),
        }
        log.info("hold-out %s", metrics["holdout"])
    saveMetrics(run_dir, metrics)


if __name__ == "__main__":
    main()
