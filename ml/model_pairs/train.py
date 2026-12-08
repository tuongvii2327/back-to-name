"""💡 Model cặp ghép (brief 07, section 5): which piece pairs + relative angle fit together.

    uv run --group ml python -m ml.model_pairs.train data/processed/gen/pairs.csv

Rows from generate_data: pairs touching in the best layout (label 1) vs random pairs (label 0).
Saves ml/models/model_pairs.joblib; nesting_core.pairing.findPairs can then try the pairs with
the highest predicted probability first (option pair_model).
"""

import argparse
from pathlib import Path

import numpy as np

from ..features import FEATURE_VERSION, PIECE_FEATURES
from ..model2_strategy.train import loadRows
from ..predict import MODEL_DIR
from ..split import splitRows

COLS = [f"a_{k}" for k in PIECE_FEATURES] + [f"b_{k}" for k in PIECE_FEATURES] + ["angle_bin", "same"]


def xy(rows):
    x = np.array([[float(r[k]) for k in COLS[:-1]] + [float(r["type_a"] == r["type_b"])] for r in rows])
    return x, np.array([int(r["label"]) for r in rows])


def main(argv=None):
    import joblib
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.metrics import roc_auc_score

    parser = argparse.ArgumentParser()
    parser.add_argument("pairs_csv", type=Path)
    parser.add_argument("--out", type=Path, default=MODEL_DIR / "model_pairs.joblib")
    args = parser.parse_args(argv)
    rows = loadRows(args.pairs_csv)
    train, val = splitRows(rows)
    model = RandomForestClassifier(n_estimators=200, min_samples_leaf=2, random_state=0, class_weight="balanced")
    model.fit(*xy(train))
    xv, yv = xy(val)
    if len(set(yv)) > 1:
        print(f"pairs: val ROC AUC {roc_auc_score(yv, model.predict_proba(xv)[:, 1]):.3f}")
    model.fit(*xy(rows))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": model, "features": COLS, "feature_version": FEATURE_VERSION}, args.out, compress=3)
    print("saved", args.out)


if __name__ == "__main__":
    main()
