"""Load trained models and turn their predictions into solver inputs (brief 07, section 1).

    models = loadModels()                       # {} when no model file exists
    predictStrategy(models, problem)            # "greedy_b" / "hybrid" / "tiling_a" or None   (Model 2)
    predictOrder(models, problem)               # type indices, first to place first          (Model 1)
    predictAngles(models, problem, k=3)         # {type_index: [top-k angles]}                (Model 1)
    pairScores(models, problem)                 # {(a, b): probability the pair fits}         (model cặp ghép)
    LearnedScorer(models)                       # engine scorer from the position model       (model chấm vị trí)
    aiGenomes(models, problem, candidates, n)   # GA seeds (plan: khởi tạo GA bằng AI)

Every function returns None (or []) when its model is missing, so the solver falls back to its rules.
"""

import random
from pathlib import Path

import numpy as np

from nesting_core.constants import section

from .features import CANDIDATE_FEATURES, PIECE_FEATURES, SET_FEATURES, candidateFeatures, setFeatures

MODEL_DIR = Path(__file__).resolve().parent / "models"
ANGLE_BIN_DEG = section("ml")["angle_bin_deg"]
MODEL_NAMES = ("model2_strategy", "model1_order", "model1_angle", "model_pairs", "model_position")


def loadModels(model_dir=MODEL_DIR):
    import joblib

    models = {}
    for name in MODEL_NAMES:
        path = Path(model_dir) / f"{name}.joblib"
        if path.exists():
            models[name] = joblib.load(path)
    return models


def _setVector(problem):
    s = setFeatures(problem)
    return np.array([[s[k] for k in SET_FEATURES]], dtype=float)


def _pieceMatrix(problem):
    s = setFeatures(problem)
    return np.array([[t.features[f] for f in PIECE_FEATURES] + [s[f] for f in SET_FEATURES] for t in problem.types])


def predictStrategy(models, problem):
    item = models.get("model2_strategy")
    if item is None:
        return None
    return str(item["model"].predict(_setVector(problem))[0])


def predictOrder(models, problem):
    """Type indices sorted by predicted order_rank (smallest first)."""
    item = models.get("model1_order")
    if item is None:
        return None
    ranks = item["model"].predict(_pieceMatrix(problem))
    return [int(i) for i in np.argsort(ranks, kind="stable")]


def predictAngles(models, problem, k=3):
    """Top-k angle bins per polygon type (degrees), most likely first."""
    item = models.get("model1_angle")
    if item is None:
        return None
    proba = item["model"].predict_proba(_pieceMatrix(problem))
    classes = item["model"].classes_
    out = {}
    for i, t in enumerate(problem.types):
        if t.kind != "circle":
            out[i] = [float(c) * ANGLE_BIN_DEG for c in classes[np.argsort(-proba[i])[:k]]]
    return out


def pairScores(models, problem):
    """{(type a, type b): probability} for polygon pairs (best relative-angle bin)."""
    item = models.get("model_pairs")
    if item is None:
        return None
    polys = [i for i, t in enumerate(problem.types) if t.kind == "poly"]
    keys, rows = [], []
    for a in polys:
        for b in polys:
            if b < a:
                continue
            fa, fb = problem.types[a].features, problem.types[b].features
            for dbin in range(24):
                keys.append((a, b))
                rows.append([fa[k] for k in PIECE_FEATURES] + [fb[k] for k in PIECE_FEATURES] + [dbin, float(a == b)])
    if not rows:
        return {}
    proba = item["model"].predict_proba(np.array(rows, dtype=float))[:, -1]
    out = {}
    for key, p in zip(keys, proba, strict=True):
        out[key] = max(out.get(key, 0.0), float(p))
    return out


class LearnedScorer:
    """Engine scorer: bottom-left, minus a bonus from the position model for the K leftmost candidates."""

    def __init__(self, models, weight=None, top_k=None):
        self.item = models.get("model_position")
        ml = section("ml")
        self.weight = ml["learned_weight"] if weight is None else weight
        self.top_k = ml["learned_top_k"] if top_k is None else top_k
        from nesting_core.engine.scoring import HugScorer

        self.hug = HugScorer()

    def __call__(self, layout, shape, pts):
        scores = pts[:, 0] + 1e-9 * pts[:, 1]
        if self.item is None or len(pts) == 0:
            return scores
        near = np.argsort(scores, kind="stable")[: self.top_k]
        feats = [candidateFeatures(layout, shape, (float(pts[k, 0]), float(pts[k, 1])), self.hug) for k in near]
        x = np.array([[f[c] for c in CANDIDATE_FEATURES] for f in feats])
        proba = self.item["model"].predict_proba(x)[:, -1]
        scores[near] -= self.weight * proba
        return scores


def aiGenomes(models, problem, candidates, n=8, seed=0):
    """Plan section 4: one genome = the model's best guess, the rest variants (swap a few pieces,
    2nd-3rd best angle). The GA adds random genomes itself (about 20 % of the population)."""
    from nesting_core.optimize import Genome

    order = predictOrder(models, problem)
    top = predictAngles(models, problem, 3) or {}
    if order is None and not top:
        return []

    def choice(i, rank):
        angles = top.get(i)
        if not angles or rank >= len(angles):
            return -1
        cands = candidates[i]
        return int(np.argmin([min(abs(a - angles[rank]) % 360, 360 - abs(a - angles[rank]) % 360) for a in cands]))

    base_order = tuple(order) if order is not None else tuple(range(len(problem.types)))
    genomes = [Genome(base_order, tuple(choice(i, 0) for i in range(len(problem.types))))]
    rng = random.Random(seed)
    while len(genomes) < n:
        o = list(base_order)
        for _ in range(rng.randint(1, 2)):
            a, b = rng.sample(range(len(o)), 2) if len(o) > 1 else (0, 0)
            o[a], o[b] = o[b], o[a]
        genomes.append(Genome(tuple(o), tuple(choice(i, rng.choice([0, 1, 2])) for i in range(len(problem.types)))))
    return genomes
