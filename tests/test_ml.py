"""Smoke tests for the ML helpers (skipped without the ml dependency group)."""

from pathlib import Path

import numpy as np
import pytest

from ml.features import PIECE_FEATURES, SET_FEATURES, pieceRows, setFeatures
from nesting_core.preprocess import loadProblem

TRAIN = sorted((Path(__file__).resolve().parents[1] / "data" / "raw" / "train").glob("set_*.json"))
SMALL = {
    "L": 400,
    "W": 150,
    "pieces": [
        {"id": "sq", "quantity": 2, "vertices": [[0, 0], [30, 0], [30, 30], [0, 30]]},
        {"id": "tri", "quantity": 1, "vertices": [[0, 0], [40, 0], [0, 25]]},
    ],
}


def test_features_complete():
    problem = loadProblem(SMALL)
    s = setFeatures(problem)
    assert set(SET_FEATURES) <= set(s)
    rows = pieceRows(problem)
    assert len(rows) == 2 and set(PIECE_FEATURES) <= set(rows[0])


def test_cluster_env_random_episode(tmp_path):
    pytest.importorskip("gymnasium")
    import json

    from ml.rl.env import ClusterEnv

    path = tmp_path / "set_x.json"
    path.write_text(json.dumps(SMALL), encoding="utf-8")
    env = ClusterEnv([path], seed=0)
    obs, _ = env.reset(seed=0)
    assert obs.shape == env.observation_space.shape
    rng = np.random.default_rng(0)
    done = False
    total = 0.0
    while not done:
        action = rng.choice(np.flatnonzero(env.action_masks()))
        obs, reward, done, _, _ = env.step(action)
        total += reward
    assert 0.0 < total <= 1.0
