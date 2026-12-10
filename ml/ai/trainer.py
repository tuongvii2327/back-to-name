"""Try every (model kind, seed) of a config with GroupKFold, keep the best, refit it on all train rows.

score(y_true, y_pred, rows) -> float, lower is better. Writes cv.csv (one line per kind x seed) in the run folder.
"""

import statistics

import joblib
import numpy as np

from ml.ai.common import foldsByFile, writeCsv
from ml.ai.estimators import makeModel


def crossValidate(spec, seed, task, x, y, folds, rows, score):
    pred = np.empty(len(y), dtype=object if task == "cls" else float)
    for train_idx, test_idx in folds:
        model = makeModel(spec, seed, task).fit(x[train_idx], y[train_idx])
        pred[test_idx] = model.predict(x[test_idx])
    return score(y, pred, rows)


def selectAndFit(cfg, task, x, y, rows, score, run_dir, log):
    folds = foldsByFile(rows, cfg.get("folds", 5))
    if not folds:
        raise SystemExit("too few files to cross-validate")
    lines = []
    for spec in cfg["models"]:
        for seed in cfg["seeds"]:
            s = crossValidate(spec, seed, task, x, y, folds, rows, score)
            lines.append({"kind": spec["kind"], "params": str(spec.get("params", {})), "seed": seed, "cv_score": s})
            log.info("%-4s seed %-4s cv %.5f", spec["kind"], seed, s)
    writeCsv(run_dir / "cv.csv", lines)
    # pick the kind with the best mean over seeds (robust), then its best seed
    by_kind = {}
    for line in lines:
        by_kind.setdefault((line["kind"], line["params"]), []).append(line)
    kind_key = min(by_kind, key=lambda k: statistics.mean(r["cv_score"] for r in by_kind[k]))
    best = min(by_kind[kind_key], key=lambda r: r["cv_score"])
    spec = next(s for s in cfg["models"] if (s["kind"], str(s.get("params", {}))) == kind_key)
    model = makeModel(spec, best["seed"], task).fit(x, y)
    joblib.dump(model, run_dir / "model.joblib")
    log.info("best: %s seed %s cv %.5f -> model.joblib", spec["kind"], best["seed"], best["cv_score"])
    return model, {"kind": spec["kind"], "params": spec.get("params", {}), "seed": best["seed"], "cv_score": best["cv_score"]}
