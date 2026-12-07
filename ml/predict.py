"""Load trained models and turn their predictions into solver inputs (brief 07, section 1).

    models = loadModels()                       # {} when no model file exists
    predictStrategy(models, problem)            # "greedy_b" / "hybrid" / "tiling_a" or None
    predictOrderKey(models, problem)            # "area" / "mrr_w" / ... or None
    predictAngles(models, problem, k=3)         # {type_index: [top-k angles]} or None

Every function returns None when its model is missing, so the solver falls back to its rules.
"""

from pathlib import Path

import numpy as np

from .features import PIECE_FEATURES, SET_FEATURES, setFeatures

MODEL_DIR = Path(__file__).resolve().parent / "models"
ANGLE_BIN_DEG = 15.0


def loadModels(model_dir=MODEL_DIR):
    import joblib

    models = {}
    for name in ("model2_strategy", "model1_order", "model1_angle"):
        path = Path(model_dir) / f"{name}.joblib"
        if path.exists():
            models[name] = joblib.load(path)
    return models


def _setVector(problem):
    s = setFeatures(problem)
    return np.array([[s[k] for k in SET_FEATURES]], dtype=float)


def predictStrategy(models, problem):
    item = models.get("model2_strategy")
    if item is None:
        return None
    return str(item["model"].predict(_setVector(problem))[0])


def predictOrderKey(models, problem):
    item = models.get("model1_order")
    if item is None:
        return None
    return str(item["model"].predict(_setVector(problem))[0])


def predictAngles(models, problem, k=3):
    """Top-k angle bins per polygon type (degrees), most likely first."""
    item = models.get("model1_angle")
    if item is None:
        return None
    s = setFeatures(problem)
    rows = []
    for t in problem.types:
        rows.append([t.features[f] for f in PIECE_FEATURES] + [s[f] for f in SET_FEATURES])
    proba = item["model"].predict_proba(np.array(rows, dtype=float))
    classes = item["model"].classes_
    out = {}
    for i, t in enumerate(problem.types):
        if t.kind == "circle":
            continue
        top = classes[np.argsort(-proba[i])[:k]]
        out[i] = [float(c) * ANGLE_BIN_DEG for c in top]
    return out
