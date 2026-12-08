"""Model 1 - piece order and angles (brief 07, section 3).

    uv run --group ml python -m ml.model1_order_angle.train data/processed/gen

order: piece + set features -> order_rank (0 = placed first) of the piece in the best layout
       (regression; the solver sorts pieces by the predicted rank);
angle: piece + set features -> 15 deg angle bin of the piece in the best layout (classification).
Split by file (configs/val200.txt, else 80/20). Prints validation scores against the rules they
replace (largest area first; 0/90/180/270 deg), then saves ml/models/model1_order.joblib and
ml/models/model1_angle.joblib trained on all files.
"""

import argparse
from pathlib import Path

import numpy as np

from ..features import FEATURE_VERSION, PIECE_FEATURES, SET_FEATURES
from ..model2_strategy.train import loadRows
from ..predict import ANGLE_BIN_DEG, MODEL_DIR
from ..split import splitRows

COLS = PIECE_FEATURES + SET_FEATURES


def angleBin(deg):
    return int(round((float(deg) % 360.0) / ANGLE_BIN_DEG)) % int(360 / ANGLE_BIN_DEG)


def xy(rows, label):
    x = np.array([[float(r[k]) for k in COLS] for r in rows])
    y = np.array([float(r["order_rank"]) if label == "order" else angleBin(r["best_angle"]) for r in rows])
    return x, y


def spearmanByFile(rows, pred):
    """Mean Spearman correlation between predicted and true order inside each file."""
    from scipy.stats import spearmanr

    by = {}
    for r, p in zip(rows, pred, strict=True):
        by.setdefault(r["file"], []).append((float(r["order_rank"]), p, -float(r["area"])))
    model, rule = [], []
    for items in by.values():
        if len(items) < 3:
            continue
        true, guess, area_rule = zip(*items, strict=True)
        model.append(spearmanr(true, guess).statistic)
        rule.append(spearmanr(true, area_rule).statistic)
    return float(np.nanmean(model)), float(np.nanmean(rule))


def trainOrder(rows, out):
    import joblib
    from sklearn.ensemble import RandomForestRegressor

    train, val = splitRows(rows)
    model = RandomForestRegressor(n_estimators=200, min_samples_leaf=3, random_state=0)
    model.fit(*xy(train, "order"))
    xv, _ = xy(val, "order")
    m, r = spearmanByFile(val, model.predict(xv))
    print(f"order: val Spearman model {m:.3f} | largest-area rule {r:.3f}")
    model.fit(*xy(rows, "order"))
    joblib.dump({"model": model, "features": COLS, "feature_version": FEATURE_VERSION}, out, compress=3)
    print("saved", out)


def trainAngle(rows, out):
    import joblib
    from sklearn.ensemble import RandomForestClassifier

    train, val = splitRows(rows)
    model = RandomForestClassifier(n_estimators=120, max_depth=14, min_samples_leaf=3, random_state=0)
    model.fit(*xy(train, "angle"))
    xv, yv = xy(val, "angle")
    proba = model.predict_proba(xv)
    top3 = model.classes_[np.argsort(-proba, axis=1)[:, :3]]
    hit = np.mean([yv[i] in top3[i] for i in range(len(yv))])
    base = np.mean(np.isin(yv, [0, 6, 12, 18]))
    print(f"angle: val top-3 accuracy {hit:.3f} | share of pieces at 0/90/180/270 {base:.3f}")
    model.fit(*xy(rows, "angle"))
    joblib.dump({"model": model, "features": COLS, "feature_version": FEATURE_VERSION}, out, compress=3)
    print("saved", out)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("gen_dir", type=Path)
    parser.add_argument("--out-dir", type=Path, default=MODEL_DIR)
    args = parser.parse_args(argv)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    rows = loadRows(args.gen_dir / "pieces.csv")
    trainOrder(rows, args.out_dir / "model1_order.joblib")
    trainAngle(rows, args.out_dir / "model1_angle.joblib")


if __name__ == "__main__":
    main()
