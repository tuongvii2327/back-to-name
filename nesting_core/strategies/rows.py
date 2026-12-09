"""Direction 2: big pieces first as a tight backbone (sparrow, 0/180 deg), small pieces into the gaps (NFP engine).

Long trouser panels decide most of the waste. Sparrow packs only the big pieces of n sets (area >= big_frac x the
largest piece), then our NFP engine places every small piece of those n sets anywhere in the holes, largest first,
with many angles. n fits when every piece found a place; n is searched like `strip` (guess, then +-1).

Options:
    big_frac    pieces with area >= big_frac * largest are "big"
    big_step    rotation step of the big pieces for sparrow (180 = only 0 / 180 deg)
    scorer      engine scorer for the small pieces ("hug" = hug the neighbours)
    start_ratio first n = start_ratio * n_max
"""

import math
import time

from .common import setCount
from .greedy_b import denseAngles
from .portfolio import _rawJson, layoutFromPoses
from .strip import _valid, makeUnits, packSets

STRATEGY_NAME = "rows"
STRATEGY_VERSION = "001"  # bump when the results of this strategy change


def _attempt(problem, n, seconds, big, big_step, seed, deadline, scorer="bottom_left"):
    units = [u for u in makeUnits(problem) if u[2][0][0] in big]
    width, poses = packSets(problem, n, seconds, seed, angle_step=big_step, units=units)
    if width > problem.L:
        return None, width
    counters = {}
    placed = []
    for t, _, th, c in poses:
        k = counters.get(t, 0)
        counters[t] = k + 1
        placed.append((t, k // problem.types[t].quantity, th, c))
    layout = layoutFromPoses(problem, placed)
    from ..engine import SCORERS

    dense = denseAngles(problem)
    small = sorted((t for t in range(len(problem.types)) if t not in big), key=lambda t: -problem.types[t].area)
    for t in small:
        for k in range(problem.types[t].quantity * n):
            if time.perf_counter() > deadline:
                return None, width
            if layout.place(t, k // problem.types[t].quantity, angles=dense[t], scorer=SCORERS[scorer]) is None:
                return None, width
    return layout, width


def solve(problem, deadline, big_frac=0.4, big_step=180, start_ratio=0.8, tries=4, scorer="bottom_left", seed=0):
    from . import getStrategy

    t0 = time.perf_counter()
    raw = _rawJson(problem)
    largest = max(t.area for t in problem.types)
    big = {i for i, t in enumerate(problem.types) if t.area >= big_frac * largest}
    best = getStrategy("greedy_b").solve(problem, t0 + min(0.02 * (deadline - t0), 20.0))
    best_n = setCount(best)
    failed = problem.n_max + 1
    n = max(best_n + 1, math.floor(start_ratio * problem.n_max))
    for k in range(tries):
        n = max(min(n, failed - 1), best_n + 1)
        left = deadline - time.perf_counter() - 2.0
        if n > problem.n_max or left < 10:
            break
        share = left / (tries - k)
        layout, width = _attempt(problem, n, share * 0.5, big, big_step, seed + k, time.perf_counter() + share, scorer)
        ok = False
        if layout is not None:
            ok, got = _valid(problem, layout, raw)
            if ok and got > best_n:
                best, best_n = layout, got
        print(f"rows: n={n} big width={width:.1f} fits={ok}", flush=True)
        if ok:
            n += 1
        else:
            failed = n
            n -= 1
    best.stats.update(rows_n=best_n, rows_big=len(big))
    return best
