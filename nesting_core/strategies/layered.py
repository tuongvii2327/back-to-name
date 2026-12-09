"""Layered by size (idea of the user): for a target n, place the n copies of the biggest piece first (one per set),
then the n copies of the second biggest, ..., down to the smallest; small pieces land in the gaps the big ones
leave. Target n = n_max - d for d = d_min, d_min + 1, ... (stops at the first n that fits; a smaller d is tried
first because it is worth more). Placement: our NFP engine, every piece on the whole fabric.

Options:
    d_min, d_max  range of d (n = n_max - d)
    scorer        engine scorer ("bottom_left" or "hug")
    dense         True: many angles per piece (slower, tighter)
"""

import time

from .common import setCount
from .greedy_b import denseAngles
from .portfolio import _rawJson

STRATEGY_NAME = "layered"
STRATEGY_VERSION = "001"  # bump when the results of this strategy change


def _tryN(problem, n, deadline, scorer, dense):
    from ..engine import SCORERS, Layout

    layout = Layout(problem)
    score_fn = SCORERS[scorer]
    angles = denseAngles(problem) if dense else {}
    order = sorted(range(len(problem.types)), key=lambda t: -problem.types[t].area)
    for t in order:
        for copy in range(problem.types[t].quantity * n):
            if time.perf_counter() > deadline:
                return None
            set_id = copy % n  # copy k of type t goes to set k mod n: every set gets quantity copies
            if layout.place(t, set_id, angles=angles.get(t), scorer=score_fn) is None:
                return None
    return layout


def solve(problem, deadline, d_min=2, d_max=6, scorer="bottom_left", dense=False):
    from . import getStrategy
    from .strip import _valid

    t0 = time.perf_counter()
    raw = _rawJson(problem)
    best = getStrategy("greedy_b").solve(problem, t0 + min(0.02 * (deadline - t0), 20.0))
    best_n = setCount(best)
    targets = [problem.n_max - d for d in range(d_min, d_max + 1) if problem.n_max - d > best_n]
    for k, n in enumerate(targets):
        left = deadline - time.perf_counter()
        if left < 5:
            break
        layout = _tryN(problem, n, time.perf_counter() + left / (len(targets) - k), scorer, dense)
        ok = False
        if layout is not None:
            ok, got = _valid(problem, layout, raw)
            if ok and got > best_n:
                best, best_n = layout, got
        print(f"layered: n={n} fits={ok}", flush=True)
        if ok:
            break  # targets go down: the first n that fits is the best one
    best.stats.update(layered_n=best_n)
    return best
