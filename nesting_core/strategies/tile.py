"""Direction 1: pack a small block of k sets as tightly as possible, tile it along L, fill the tail.

A block of k sets (k * pieces per set items) is a much smaller sparrow instance than the whole fabric, so the
same time buys a far deeper search. The block is the shortest strip of height W holding k sets; it is repeated
t = floor(L / (w_k + gap)) times, and the tail left over is filled by `strip` on a fabric of the tail length.
Several k are tried (each with its own share of time) and the k giving the most sets wins.

Options:
    ks          block sizes to try, e.g. "2;3;4" (';' separated, commas split bench options)
    block_frac  share of the time spent on the blocks (the rest fills the tail of the best k)
    angle_step  rotation step for sparrow (default 90)
"""

import dataclasses
import time

from ..checker import GAP
from .common import setCount
from .portfolio import _rawJson, layoutFromPoses
from .strip import _valid, makeUnits, packSets, truncate

STRATEGY_NAME = "tile"
STRATEGY_VERSION = "001"  # bump when the results of this strategy change

STEP_GAP = GAP + 1e-3


def _block(problem, k, seconds, angle_step, seed):
    """Shortest block of k sets: (width, poses with set ids 0..k-1) or None."""
    units = makeUnits(problem)
    width, poses = packSets(problem, k, seconds, seed, angle_step=angle_step, units=units)
    kept, sets = truncate(dataclasses.replace(problem, L=width + 1.0), poses)
    return (width, kept) if sets == k else None


def solve(problem, deadline, ks="2;3;4", block_frac=0.7, angle_step=90, seed=0):
    from . import getStrategy

    t0 = time.perf_counter()
    raw = _rawJson(problem)
    sizes = [int(v) for v in str(ks).split(";") if v]
    block_s = block_frac * (deadline - t0) / len(sizes)
    best = getStrategy("greedy_b").solve(problem, t0 + min(0.02 * (deadline - t0), 20.0))
    best_n, best_plan = setCount(best), None
    for k in sizes:
        found = _block(problem, k, block_s, angle_step, seed + k)
        if found is None:
            continue
        width, poses = found
        tiles = int((problem.L + STEP_GAP) // (width + STEP_GAP))
        tail = problem.L - tiles * (width + STEP_GAP)
        tail_guess = int(max(tail, 0) * problem.W // problem.A_set)
        print(f"tile: k={k} block={width:.1f} mm -> {tiles} tiles = {tiles * k} sets, tail {tail:.0f} mm", flush=True)
        if best_plan is None or tiles * k + tail_guess > best_plan[0]:
            best_plan = (tiles * k + tail_guess, k, width, poses, tiles, tail)
    if best_plan is None:
        return best
    _, k, width, poses, tiles, tail = best_plan
    full = []
    for i in range(tiles):
        full += [(t, s + i * k, th, (c[0] + i * (width + STEP_GAP), c[1])) for t, s, th, c in poses]
    sets = tiles * k
    if tail > 50:
        sub = dataclasses.replace(problem, L=tail - STEP_GAP, n_max=int((tail - STEP_GAP) * problem.W // problem.A_set))
        if sub.n_max >= 1:
            fill = getStrategy("strip").solve(sub, deadline - 2.0, angle_step=angle_step, tries=2, seed=seed)
            x0 = tiles * (width + STEP_GAP)
            extra = setCount(fill)
            full += [(p.type_index, p.set_id + sets, p.theta_deg, (p.center[0] + x0, p.center[1])) for p in fill.placed]
            sets += extra
    layout = layoutFromPoses(problem, full)
    ok, got = _valid(problem, layout, raw)
    print(f"tile: best k={k}, {sets} sets planned, valid={ok} n={got}", flush=True)
    if ok and got > best_n:
        layout.stats.update(tile_k=k, tile_count=tiles)
        return layout
    return best
