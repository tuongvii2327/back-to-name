"""Model angle: which of 0/90/180/270 a piece type mostly takes in the label layout (brief 07, 9b step 2).

    uv run python -m ml.ai.model_angle.train

Input : data/ai/piece_features.csv + data/ai/labels_angle.csv (join on file, type_index).
Target: best_angle (class). Score: 1 - top-1 accuracy in CV; the hold-out also reports top-2 (the solver keeps 2 angles).
Output: ml/ai/runs/model_angle/<run>/.
Use in the solver: give sparrow only the likely angles of each type.
"""

import numpy as np

from ml.ai.common import DATA_DIR, loadConfig, matrix, readCsv, saveMetrics, splitHoldout, startRun
from ml.ai.trainer import selectAndFit
from ml.features import FEATURE_VERSION, PIECE_FEATURES, SET_FEATURES

COLUMNS = PIECE_FEATURES + SET_FEATURES


def top1Miss(y, pred, rows):
    return float(np.mean(np.asarray(pred).astype(int) != np.asarray(y).astype(int)))


def topK(model, x, y, k):
    proba = model.predict_proba(x)
    order = np.argsort(-proba, axis=1)[:, :k]
    classes = model.classes_
    return float(np.mean([y[i] in classes[order[i]] for i in range(len(y))]))


def main():
    cfg = loadConfig("model_angle")
    feats = {(r["file"], r["type_index"]): r for r in readCsv(DATA_DIR / "piece_features.csv")}
    rows = [{**feats[k], **r} for r in readCsv(DATA_DIR / "labels_angle.csv") if (k := (r["file"], r["type_index"])) in feats]
    if not rows:
        raise SystemExit("no angle labels yet: they come from results with poses (label run after commit ba3f24808)")
    train, hold = splitHoldout(rows)
    run_dir, log = startRun("model_angle", {**cfg, "feature_version": FEATURE_VERSION, "features": COLUMNS})
    log.info("%d piece types (%d files): %d train, %d hold-out", len(rows), len({r["file"] for r in rows}), len(train), len(hold))
    x, y = matrix(train, COLUMNS), np.array([int(r["best_angle"]) for r in train])
    model, best = selectAndFit(cfg, "cls", x, y, train, top1Miss, run_dir, log)
    metrics = {"best": best, "n_train": len(train), "n_holdout": len(hold)}
    if hold:
        xh, yh = matrix(hold, COLUMNS), np.array([int(r["best_angle"]) for r in hold])
        always = max(set(y), key=list(y).count)
        metrics["holdout"] = {
            "top1": topK(model, xh, yh, 1),
            "top2": topK(model, xh, yh, 2),
            "baseline_always": float(np.mean(yh == always)),
        }
        log.info("hold-out %s", metrics["holdout"])
    saveMetrics(run_dir, metrics)


if __name__ == "__main__":
    main()
