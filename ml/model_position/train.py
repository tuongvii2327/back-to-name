"""💡 Model chấm vị trí (brief 07, section 6): score NFP candidates instead of the hand-written rule.

    uv run --group ml python -m ml.model_position.train data/processed/gen/candidates.csv

Rows from generate_data: the candidates the engine looked at (features: ml.features.CANDIDATE_FEATURES),
label 1 when that pose is in the best layout. Saves ml/models/model_position.joblib, used by
ml.predict.LearnedScorer (strategy option scorer=<LearnedScorer>, see ai_select learned_scorer).
"""

import argparse
from pathlib import Path

import numpy as np

from ..features import CANDIDATE_FEATURES, FEATURE_VERSION
from ..model2_strategy.train import loadRows
from ..predict import MODEL_DIR
from ..split import splitRows


def xy(rows):
    return np.array([[float(r[k]) for k in CANDIDATE_FEATURES] for r in rows]), np.array([int(r["label"]) for r in rows])


def main(argv=None):
    import joblib
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.metrics import roc_auc_score

    parser = argparse.ArgumentParser()
    parser.add_argument("candidates_csv", type=Path)
    parser.add_argument("--out", type=Path, default=MODEL_DIR / "model_position.joblib")
    args = parser.parse_args(argv)
    rows = loadRows(args.candidates_csv)
    train, val = splitRows(rows)
    model = RandomForestClassifier(n_estimators=150, min_samples_leaf=5, random_state=0, class_weight="balanced")
    model.fit(*xy(train))
    xv, yv = xy(val)
    if len(set(yv)) > 1:
        auc = roc_auc_score(yv, model.predict_proba(xv)[:, 1])
        rank0 = np.array([float(r["rank"]) == 0 for r in val])
        print(f"position: val ROC AUC {auc:.3f} | bottom-left pick hit rate {np.mean(yv[rank0]):.3f}")
    model.fit(*xy(rows))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": model, "features": CANDIDATE_FEATURES, "feature_version": FEATURE_VERSION}, args.out, compress=3)
    print("saved", args.out)


if __name__ == "__main__":
    main()
