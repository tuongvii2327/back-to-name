"""Gymnasium environment for the RL branch (brief 07b): learn to build one compact cluster.

Episode = one set. Action = (piece type, angle index) flattened to one integer; the NFP engine
chooses the position (smallest bounding box, as in strategy A). Pieces already used up are
masked (action_masks() for sb3-contrib MaskablePPO).

Observation = per type [remaining share, area share, concavity, mrr ratio] + a coarse raster
(RASTER x RASTER) of the cluster's occupied cells - for the agent only, never for collisions.
Reward = compactness at the end (set area / cluster bounding box area), minus a small penalty
when a step grows the bounding box.
"""

import random
from pathlib import Path

import numpy as np

try:
    import gymnasium as gym
    from gymnasium import spaces
except ImportError:  # the env needs the "ml" dependency group
    gym = None

from nesting_core.constants import section
from nesting_core.engine import Layout
from nesting_core.preprocess import loadProblem
from nesting_core.strategies.tiling_a import bboxScorer

_RL = section("ml.rl")
N_ANGLES = _RL["n_angles"]  # discrete angles: k * 45 deg
MAX_TYPES = _RL["max_types"]  # organizer limit on types per set
RASTER = _RL["raster"]
GROW_PENALTY = _RL["grow_penalty"]


class ClusterEnv(gym.Env if gym else object):
    metadata = {"render_modes": []}

    def __init__(self, files, seed=0):
        if gym is None:
            raise ImportError("install the ml dependency group: uv sync --group ml")
        self.files = [Path(f) for f in files]
        self.rng = random.Random(seed)
        self.action_space = spaces.Discrete(MAX_TYPES * N_ANGLES)
        self.observation_space = spaces.Box(0.0, 1.0, shape=(MAX_TYPES * 4 + RASTER * RASTER,), dtype=np.float32)
        self.problem = None

    # ---------- helpers ----------

    def _bbox(self):
        tb = self.layout._true_bounds
        if len(tb) == 0:
            return 0.0, 0.0, 0.0, 0.0
        return tb[:, 0].min(), tb[:, 1].min(), tb[:, 2].max(), tb[:, 3].max()

    def _obs(self):
        feats = np.zeros((MAX_TYPES, 4), dtype=np.float32)
        for i, t in enumerate(self.problem.types[:MAX_TYPES]):
            feats[i] = [
                self.left[i] / max(t.quantity, 1),
                t.area * t.quantity / self.problem.A_set,
                t.features["concavity"],
                min(t.features["mrr_ratio"] / 10.0, 1.0),
            ]
        raster = np.zeros((RASTER, RASTER), dtype=np.float32)
        x0, y0, x1, y1 = self._bbox()
        span = max(x1 - x0, y1 - y0, 1e-6)
        for b in self.layout._true_bounds:
            i0, j0 = int((b[0] - x0) / span * (RASTER - 1)), int((b[1] - y0) / span * (RASTER - 1))
            i1, j1 = int((b[2] - x0) / span * (RASTER - 1)), int((b[3] - y0) / span * (RASTER - 1))
            raster[j0 : j1 + 1, i0 : i1 + 1] = 1.0
        return np.concatenate([feats.ravel(), raster.ravel()])

    def action_masks(self):
        mask = np.zeros(MAX_TYPES * N_ANGLES, dtype=bool)
        for i, n in enumerate(self.left[:MAX_TYPES]):
            if n > 0:
                mask[i * N_ANGLES : (i + 1) * N_ANGLES] = True
        return mask

    # ---------- gym API ----------

    def reset(self, seed=None, options=None):
        if seed is not None:
            self.rng.seed(seed)
        self.problem = loadProblem(self.rng.choice(self.files))
        self.layout = Layout(self.problem)
        self.left = [t.quantity for t in self.problem.types]
        self.area_done = 0.0
        return self._obs(), {}

    def step(self, action):
        t, k = divmod(int(action), N_ANGLES)
        if t >= len(self.left) or self.left[t] <= 0:
            return self._obs(), -1.0, True, False, {"invalid": True}
        x0, y0, x1, y1 = self._bbox()
        before = (x1 - x0) * (y1 - y0)
        placed = self.layout.place(t, 0, angles=[k * 360.0 / N_ANGLES], scorer=bboxScorer)
        if placed is None:
            return self._obs(), -1.0, True, False, {"failed": True}
        self.left[t] -= 1
        self.area_done += self.problem.types[t].area
        x0, y0, x1, y1 = self._bbox()
        after = (x1 - x0) * (y1 - y0)
        reward = -GROW_PENALTY * max(after - before, 0.0) / self.problem.A_set
        done = sum(self.left) == 0
        if done:
            reward += self.area_done / after
        return self._obs(), float(reward), done, False, {}
