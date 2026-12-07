"""Idea "lai A + B" (brief 04, section 7): tile most of the fabric, fill the tail with strategy B.

The tiling (strategy A) is laid first. Then the engine only searches right of x_floor
(about one cluster width before the end of the tiling, so notches of the last column can
still be used) and greedy B adds whole sets there until the deadline.
"""

import time

from ..engine import Layout
from .common import fillSets, pieceOrder
from .tiling_a import bestTiling, layoutFromTiling

STRATEGY_NAME = "hybrid"
STRATEGY_VERSION = "001"  # bump when the results of this strategy change

TAIL_BACKOFF = 1.0  # x_floor = end of tiling - TAIL_BACKOFF * cluster width


def solve(
    problem, deadline, rot180=True, stagger=True, turn90=True, scorer="bottom_left", order=None, angles=None, backoff=TAIL_BACKOFF
):
    sequence = pieceOrder(problem, order)
    base = Layout(problem)
    tiling = bestTiling(problem, sequence, angles, rot180, stagger, turn90, base.shapes, base.nfp_cache)
    if tiling is None:
        fillSets(base, 0, sequence, deadline, scorer, angles)
        return base
    layout = layoutFromTiling(problem, tiling, base.shapes, base.nfp_cache)
    if time.perf_counter() >= deadline:
        return layout
    layout.x_floor = max(0.0, tiling.used_length - backoff * tiling.cluster.width)
    layout.forbidden.clear()
    first = 1 + max((p.set_id for p in layout.placed), default=-1)
    fillSets(layout, first, sequence, deadline, scorer, angles)
    return layout
