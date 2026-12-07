"""Idea "lai A + B" (brief 04, section 7): tile most of the fabric, fill the tail with strategy B.

The tiling (strategy A) is laid first. Then the engine only searches right of x_floor
(about one cluster width before the end of the tiling, so notches of the last column can
still be used) and greedy B adds whole sets there until the deadline.
With optimizer="sa"/"ga" the cluster is first optimized for opt_frac of the time.
"""

import time

from ..engine import Layout
from .common import fillSets, pieceOrder
from .tiling_a import layoutFromTiling, planTiling

STRATEGY_NAME = "hybrid"
STRATEGY_VERSION = "002"  # bump when the results of this strategy change

TAIL_BACKOFF = 1.0  # x_floor = end of tiling - TAIL_BACKOFF * cluster width


def solve(
    problem,
    deadline,
    rot180=True,
    stagger=True,
    turn90=True,
    scorer="bottom_left",
    order=None,
    angles=None,
    backoff=TAIL_BACKOFF,
    optimizer="none",
    opt_frac=0.4,
    seed=0,
):
    t0 = time.perf_counter()
    sequence = pieceOrder(problem, order)
    opt_deadline = t0 + opt_frac * (deadline - t0)
    tiling, shapes, nfp_cache = planTiling(problem, opt_deadline, rot180, stagger, turn90, order, angles, optimizer, seed)
    if tiling is None:
        base = Layout(problem, shapes=shapes, nfp_cache=nfp_cache)
        fillSets(base, 0, sequence, deadline, scorer, angles)
        return base
    layout = layoutFromTiling(problem, tiling, shapes, nfp_cache)
    if time.perf_counter() >= deadline:
        return layout
    layout.x_floor = max(0.0, tiling.used_length - backoff * tiling.cluster.width)
    layout.forbidden.clear()
    first = 1 + max((p.set_id for p in layout.placed), default=-1)
    fillSets(layout, first, sequence, deadline, scorer, angles)
    return layout
