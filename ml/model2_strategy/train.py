"""Model 2 - choose the strategy from set features (brief 07, section 2).

    uv run --group ml python -m ml.model2_strategy.train data/processed/gen/runs_by_file.csv

Label = strategy family of the best arm (greedy_b / hybrid / tiling_a; ties -> faster arm, as
recorded by generate_data). Split by file (80/20, fixed seed). Prints accuracy and regret
(n of the best arm - n of the arm the model picks) against the baselines "always greedy_b"
and the oracle, then saves ml/models/model2_strategy.joblib (trained on all rows).
"""

import argparse
import csv
import statistics
from pathlib import Path

import numpy as np

from ..features import FEATURE_VERSION, SET_FEATURES
from ..predict import MODEL_DIR

FAMILY = {"hybrid_sa": "hybrid", "tiling_sa": "tiling_a"}  # every b_* arm -> greedy_b
FAMILY_ARM = {"greedy_b": "b_area", "hybrid": "hybrid_sa", "tiling_a": "tiling_sa"}


def family(arm):
    return FAMILY.get(arm, "greedy_b")


def loadRows(path):
    with open(path, encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def familyN(row, fam):
    """Best n reachable by a family (for B: best over the order arms present)."""
    if fam == "greedy_b":
        return max(int(row[k]) for k in row if k.startswith("n_b_"))
    return int(row[f"n_{FAMILY_ARM[fam]}"])


def splitByFile(rows, val_frac=0.2, seed=2026):
    rng = np.random.default_rng(seed)
    idx = rng.permutation(len(rows))
    cut = int(len(rows) * (1 - val_frac))
    return [rows[i] for i in idx[:cut]], [rows[i] for i in idx[cut:]]


def makeModel():
    from sklearn.ensemble import RandomForestClassifier

    return RandomForestClassifier(n_estimators=300, min_samples_leaf=2, random_state=0, class_weight="balanced")


def xy(rows):
    x = np.array([[float(r[k]) for k in SET_FEATURES] for r in rows])
    y = np.array([family(r["best_arm"]) for r in rows])
    return x, y


def main(argv=None):
    import joblib

    parser = argparse.ArgumentParser()
    parser.add_argument("runs_csv", type=Path)
    parser.add_argument("--out", type=Path, default=MODEL_DIR / "model2_strategy.joblib")
    args = parser.parse_args(argv)
    rows = loadRows(args.runs_csv)
    from ..split import splitRows

    train, val = splitRows(rows)
    model = makeModel()
    x, y = xy(train)
    model.fit(x, y)
    xv, yv = xy(val)
    pred = model.predict(xv)
    oracle = [max(familyN(r, f) for f in FAMILY_ARM) for r in val]
    picked = [familyN(r, p) for r, p in zip(val, pred, strict=True)]
    always_b = [familyN(r, "greedy_b") for r in val]
    print(f"train {len(train)} / val {len(val)} files; classes {sorted(set(y))}")
    print(f"val accuracy {np.mean(pred == yv):.3f}")
    print(
        f"val n mean: model {statistics.mean(picked):.3f} | always greedy_b {statistics.mean(always_b):.3f} | "
        f"oracle {statistics.mean(oracle):.3f} | regret {statistics.mean(o - p for o, p in zip(oracle, picked, strict=True)):.3f}"
    )
    final = makeModel()
    xa, ya = xy(rows)
    final.fit(xa, ya)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": final, "features": SET_FEATURES, "feature_version": FEATURE_VERSION}, args.out)
    print("saved", args.out)


if __name__ == "__main__":
    main()
