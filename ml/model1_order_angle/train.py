"""Model 1 - piece order and angles (brief 07, section 3).

    uv run --group ml python -m ml.model1_order_angle.train data/processed/gen

Two small models:
  order: set features -> which order key (area / mrr_w / perimeter / max_radius) gives the most sets
         for greedy B (ties -> "area", the default rule);
  angle: piece + set features -> 15 deg angle bin of the piece in the best layout (classification,
         not a regression on degrees).
Split by file (80/20). Prints validation scores against the default rule, then saves
ml/models/model1_order.joblib and ml/models/model1_angle.joblib trained on all files.
"""

import argparse
import statistics
from pathlib import Path

import numpy as np

from ..features import FEATURE_VERSION, PIECE_FEATURES, SET_FEATURES
from ..model2_strategy.train import loadRows, splitByFile
from ..predict import ANGLE_BIN_DEG, MODEL_DIR

ORDER_KEYS = ("area", "mrr_w", "perimeter", "max_radius")


def bestKey(row):
    present = [k for k in ORDER_KEYS if f"n_b_{k}" in row]
    best = max(int(row[f"n_b_{k}"]) for k in present)
    return next(k for k in present if int(row[f"n_b_{k}"]) == best)


def angleBin(deg):
    return int(round((float(deg) % 360.0) / ANGLE_BIN_DEG)) % int(360 / ANGLE_BIN_DEG)


def trainOrder(rows, out):
    import joblib
    from sklearn.ensemble import RandomForestClassifier

    def xy(rs):
        return np.array([[float(r[k]) for k in SET_FEATURES] for r in rs]), np.array([bestKey(r) for r in rs])

    train, val = splitByFile(rows)
    model = RandomForestClassifier(n_estimators=300, min_samples_leaf=2, random_state=0)
    x, y = xy(train)
    model.fit(x, y)
    xv, _ = xy(val)
    pred = model.predict(xv)
    n_model = [int(r[f"n_b_{p}"]) for r, p in zip(val, pred, strict=True)]
    n_rule = [int(r["n_b_area"]) for r in val]
    n_best = [max(int(r[f"n_b_{k}"]) for k in ORDER_KEYS) for r in val]
    print(
        f"order: val n mean model {statistics.mean(n_model):.3f} | area rule {statistics.mean(n_rule):.3f} | "
        f"oracle {statistics.mean(n_best):.3f}"
    )
    xa, ya = xy(rows)
    model.fit(xa, ya)
    joblib.dump({"model": model, "features": SET_FEATURES, "feature_version": FEATURE_VERSION}, out)
    print("saved", out)


def trainAngle(piece_rows, out):
    import joblib
    from sklearn.ensemble import RandomForestClassifier

    files = sorted({r["file"] for r in piece_rows})
    rng = np.random.default_rng(2026)
    val_files = set(rng.choice(files, size=max(1, len(files) // 5), replace=False))
    cols = PIECE_FEATURES + SET_FEATURES

    def xy(rs):
        return np.array([[float(r[k]) for k in cols] for r in rs]), np.array([angleBin(r["best_angle"]) for r in rs])

    train = [r for r in piece_rows if r["file"] not in val_files]
    val = [r for r in piece_rows if r["file"] in val_files]
    model = RandomForestClassifier(n_estimators=300, min_samples_leaf=3, random_state=0)
    x, y = xy(train)
    model.fit(x, y)
    xv, yv = xy(val)
    proba = model.predict_proba(xv)
    top3 = model.classes_[np.argsort(-proba, axis=1)[:, :3]]
    hit = np.mean([yv[i] in top3[i] for i in range(len(yv))])
    base = np.mean(np.isin(yv, [0, 6, 12, 18]))  # 0/90/180/270 bins
    print(f"angle: val top-3 accuracy {hit:.3f} | share of pieces at 0/90/180/270 {base:.3f}")
    xa, ya = xy(piece_rows)
    model.fit(xa, ya)
    joblib.dump({"model": model, "features": cols, "feature_version": FEATURE_VERSION}, out)
    print("saved", out)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("gen_dir", type=Path)
    parser.add_argument("--out-dir", type=Path, default=MODEL_DIR)
    args = parser.parse_args(argv)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    trainOrder(loadRows(args.gen_dir / "runs_by_file.csv"), args.out_dir / "model1_order.joblib")
    trainAngle(loadRows(args.gen_dir / "pieces.csv"), args.out_dir / "model1_angle.joblib")


if __name__ == "__main__":
    main()
