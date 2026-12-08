"""Idea "lai A + B" (brief 04, section 7): tile most of the fabric, fill the tail and the top edge with B.

1. The tiling (strategy A) is laid first (cluster optimized for opt_frac of the time when an optimizer is set).
2. Tail: the engine only searches right of x_floor (about one cluster width before the end of the
   tiling, so notches of the last column can still be used); greedy B adds whole sets there.
3. Top edge: then only above y_floor (about one cluster height below the top row of the tiling);
   greedy B adds whole sets there until the deadline.
"""

import time

from ..constants import section
from ..engine import Layout
from .common import fillSets, pieceOrder
from .tiling_a import TURN90, layoutFromTiling, planTiling, tilingOptions

STRATEGY_NAME = "hybrid"
STRATEGY_VERSION = "003"  # bump when the results of this strategy change

_C = section("strategy.hybrid")
TAIL_BACKOFF = _C["tail_backoff"]  # x_floor = end of tiling - TAIL_BACKOFF * cluster width (same for the top edge)


def fillTailAndTop(layout, tiling, sequence, deadline, scorer="bottom_left", angles=None, backoff=TAIL_BACKOFF):
    """B on the tail strip, then on the top strip of a tiled layout. Returns the sets added."""
    added = 0
    top = max(y for _, y in tiling.origins) + tiling.cluster.height
    strips = [
        (max(0.0, tiling.used_length - backoff * tiling.cluster.width), 0.0),
        (0.0, max(0.0, top - backoff * tiling.cluster.height)),
    ]
    for x_floor, y_floor in strips:
        if time.perf_counter() >= deadline:
            break
        layout.x_floor, layout.y_floor = x_floor, y_floor
        layout.forbidden.clear()
        first = 1 + max((p.set_id for p in layout.placed), default=-1)
        added += fillSets(layout, first, sequence, deadline, scorer, angles)
    layout.x_floor = layout.y_floor = 0.0
    layout.forbidden.clear()
    return added


def solve(
    problem,
    deadline,
    rot180=True,
    stagger=True,
    turn90=TURN90,
    pairs=False,
    hug=False,
    bitmap=False,
    multires=False,
    scorer="bottom_left",
    order=None,
    angles=None,
    backoff=TAIL_BACKOFF,
    optimizer="none",
    opt_frac=_C["opt_frac"],
    seed=0,
    seeds=None,
    pair_scores=None,
    engine="nfp",
):
    t0 = time.perf_counter()
    sequence = pieceOrder(problem, order)
    opts = tilingOptions(rot180, stagger, turn90, pairs, hug, bitmap, multires, pair_scores, engine)
    tiling, shapes, nfp_cache = planTiling(problem, t0 + opt_frac * (deadline - t0), opts, order, angles, optimizer, seed, seeds)
    if tiling is None:
        base = Layout(problem, shapes=shapes, nfp_cache=nfp_cache, **opts["layout_opts"])
        fillSets(base, 0, sequence, deadline, scorer, angles)
        return base
    layout = layoutFromTiling(problem, tiling, shapes, nfp_cache, layout_opts=opts["layout_opts"])
    fillTailAndTop(layout, tiling, sequence, deadline, scorer, angles, backoff)
    return layout
