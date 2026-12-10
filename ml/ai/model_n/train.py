"""Model n: predict n / n_max of a file from its set features (brief 07, 9b step 1).

    uv run python -m ml.ai.model_n.train

Input : data/ai/set_features.csv + data/ai/labels_n.csv (join on file).
Target: ratio = n_label / n_max.  Score: mean |n_pred - n_label| in pieces (n_pred = floor(ratio_pred * n_max)).
Output: ml/ai/runs/model_n/<run>/ (model.joblib, cv.csv, metrics.json, train.log).
Use in the solver: start strip at n_pred (and n_pred - 1 as fallback) instead of searching from below.
"""

import math

import numpy as np

from ml.ai.common import DATA_DIR, loadConfig, matrix, readCsv, saveMetrics, splitHoldout, startRun
from ml.ai.trainer import selectAndFit
from ml.features import FEATURE_VERSION, SET_FEATURES


def nPred(ratio, rows):
    return np.array(
        [min(math.floor(r * int(row["n_max"]) + 1e-9), int(row["n_max"])) for r, row in zip(ratio, rows, strict=True)]
    )


def pieceError(y, pred, rows):
    n_true = np.array([int(r["n"]) for r in rows])
    return float(np.mean(np.abs(nPred(pred, rows) - n_true)))


def main():
    cfg = loadConfig("model_n")
    feats = {r["file"]: r for r in readCsv(DATA_DIR / "set_features.csv")}
    rows = [{**feats[r["file"]], **r} for r in readCsv(DATA_DIR / "labels_n.csv") if r["file"] in feats]
    train, hold = splitHoldout(rows)
    run_dir, log = startRun("model_n", {**cfg, "feature_version": FEATURE_VERSION, "features": SET_FEATURES})
    log.info("%d labelled files: %d train, %d hold-out", len(rows), len(train), len(hold))
    x, y = matrix(train, SET_FEATURES), np.array([float(r["ratio"]) for r in train])
    model, best = selectAndFit(cfg, "reg", x, y, train, pieceError, run_dir, log)
    metrics = {"best": best, "n_train": len(train), "n_holdout": len(hold)}
    if hold:
        pred = model.predict(matrix(hold, SET_FEATURES))
        n_true = np.array([int(r["n"]) for r in hold])
        diff = nPred(pred, hold) - n_true
        metrics["holdout"] = {
            "mae_pieces": float(np.mean(np.abs(diff))),
            "exact": float(np.mean(diff == 0)),
            "within_1": float(np.mean(np.abs(diff) <= 1)),
            "over": float(np.mean(diff > 0)),  # predicted too high: the solver would waste time there
        }
        log.info("hold-out %s", metrics["holdout"])
    saveMetrics(run_dir, metrics)


if __name__ == "__main__":
    main()
