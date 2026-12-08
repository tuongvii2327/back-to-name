"""Strip packing of all pieces of n sets at once (sparrow, via the MIT-licensed `spyrrow` package).

Key point of the problem: a set is only a COUNT of pieces per type (same set_id), its pieces do not have to sit
together. So "n sets fit" is the same as "n * quantity copies of every type fit in L x W". This strategy asks
sparrow (overlap minimisation + guided local search, state of the art for strip packing) for the shortest strip
of height W that holds every piece of n sets, with any rotation and >= 1 mm between pieces; n sets fit when
that length is <= L. It starts from the n of a short greedy B run and tries n + 1, n + 2, ... while time is left.

Options:
    b_frac       share of the time for the greedy B start (also the fallback result)
    start_ratio  first guess n = start_ratio * n_max; then n moves by n * L / length reached
    tries        attempts that share the time; the last one gets all the time left, and a failed n
                 that is still the next one is tried again with a new seed
    angles       None = free rotation; or a list of allowed angles in degrees
    angle_step   e.g. 90 -> angles 0, 90, 180, 270 (overrides angles)
    fill_frac    share of the time for filling the holes with one more set (our NFP engine, many angles)
    early_stop   let sparrow stop before its time is up (default False: use all of it)
    transpose    pack along the 1500 mm side (strip L high) instead of along the 6000 mm side
    seed         first sparrow seed
"""

import math
import time

from ..checker import GAP, check
from ..constants import cpuCount
from ..engine import Layout
from ..output import _formatNumbers
from .common import setCount
from .portfolio import _rawJson, layoutFromPoses

STRATEGY_NAME = "strip"
STRATEGY_VERSION = "005"  # bump when the results of this strategy change

SEPARATION_MM = GAP + 5e-4  # sparrow's minimum distance between items: a little more than the 1 mm gap
CIRCLE_SIDES = 64
MIN_TRY_S = 5
B_MAX_S = 60.0  # greedy B start: at most this long


def _shape(piece):
    """Item outline around the reference point G (so a placement maps to Layout.add(theta, center))."""
    if piece.kind == "circle":
        r = piece.radius / math.cos(math.pi / CIRCLE_SIDES)  # polygon around the true circle
        return [
            (r * math.cos(2 * math.pi * k / CIRCLE_SIDES), r * math.sin(2 * math.pi * k / CIRCLE_SIDES))
            for k in range(CIRCLE_SIDES)
        ]
    return [(float(x), float(y)) for x, y in list(piece.poly.exterior.coords)[:-1]]


def packSets(problem, n, seconds, seed=0, angles=None, workers=None, angle_step=None, transpose=False, early_stop=False):
    """(strip length sparrow reached, poses [(type, set_id, theta, center)]) for all pieces of n sets.
    transpose: the strip is L high and grows along W; the layout is turned -90 deg back onto the fabric
    (a rotation, never a mirror). The returned length is then compared with W instead of L."""
    import spyrrow

    if angle_step:  # 0, step, 2 * step, ... (step divides 360)
        items = [
            spyrrow.Item(str(i), _shape(t), demand=t.quantity * n, allowed_orientations=None, rotation_step=float(angle_step))
            for i, t in enumerate(problem.types)
        ]
    else:  # angles None = free rotation
        items = [
            spyrrow.Item(str(i), _shape(t), demand=t.quantity * n, allowed_orientations=angles)
            for i, t in enumerate(problem.types)
        ]
    instance = spyrrow.StripPackingInstance("sets", float(problem.L if transpose else problem.W), items)
    config = spyrrow.StripPackingConfig(
        total_computation_time=max(int(seconds), 1),
        min_items_separation=SEPARATION_MM,
        seed=seed,
        num_workers=workers or cpuCount(),
        early_termination=early_stop,  # False: sparrow uses all the seconds it gets
    )
    solution = instance.solve(config)
    seen = [0] * len(problem.types)
    poses = []
    for item in solution.placed_items:
        t = int(item.id)
        set_id = seen[t] // problem.types[t].quantity
        seen[t] += 1
        u, v = float(item.translation[0]), float(item.translation[1])
        if transpose:  # turn the whole strip by -90 deg: (u, v) -> (v, width - u)
            poses.append((t, set_id, (float(item.rotation) - 90.0) % 360.0, (v, float(solution.width) - u)))
        else:
            poses.append((t, set_id, float(item.rotation) % 360.0, (u, v)))
    return float(solution.width), poses


def truncate(problem, poses):
    """Keep only the pieces that lie inside the fabric and regroup them into whole sets: a set is just a count
    of pieces per type, so any piece of type t can go to any set. Returns (poses of whole sets, sets)."""
    layout = layoutFromPoses(problem, [(t, 0, th, c) for t, _, th, c in poses])
    inside = [[] for _ in problem.types]
    for pose, placed in zip(poses, layout.placed, strict=True):
        minx, miny, maxx, maxy = placed.true_poly.bounds
        if maxx <= problem.L + 1e-7 and maxy <= problem.W + 1e-7 and minx >= -1e-7 and miny >= -1e-7:
            inside[pose[0]].append(pose)
    sets = min(len(inside[t]) // q.quantity for t, q in enumerate(problem.types))
    out = []
    for t, q in enumerate(problem.types):
        for k, (_, _, th, c) in enumerate(inside[t][: sets * q.quantity]):
            out.append((t, k // q.quantity, th, c))
    return out, sets


def _fillHoles(problem, layout, n, deadline, raw):
    """Our NFP engine tries to put whole extra sets into the holes left by sparrow (pieces anywhere, many
    angles). Kept only when the checker agrees. Returns (layout, sets)."""
    from .greedy_b import gapFill

    poses = [(p.type_index, p.set_id, p.theta_deg, p.center) for p in layout.placed]
    added = gapFill(layout, deadline)
    print(f"strip: hole filling added {added} set(s)", flush=True)
    if added:
        ok, got = _valid(problem, layout, raw)
        if ok and got > n:
            return layout, got
        return layoutFromPoses(problem, poses), n  # the filled layout failed the checker: back to the packed one
    return layout, n


def _valid(problem, layout, raw):
    report = check(raw, {"placements": _formatNumbers(layout.toPlacements())})
    return report["valid"], report["n"]


def solve(
    problem,
    deadline,
    b_frac=0.05,
    start_ratio=0.8,
    tries=4,
    angles=None,
    angle_step=None,
    transpose=False,
    early_stop=False,
    fill_frac=0.15,
    seed=0,
):
    """Guess n, pack, and move n by what the strip length says: n_next ~ n * L / length.
    Each attempt gets an equal share of the time left over the attempts left."""
    from . import getStrategy

    t0 = time.perf_counter()
    raw = _rawJson(problem)
    fill_s = fill_frac * (deadline - t0)  # kept for the final "one more set in the holes" step
    pack_deadline = deadline - fill_s
    best = getStrategy("greedy_b").solve(problem, t0 + min(b_frac * (deadline - t0), B_MAX_S))
    best_n = setCount(best)
    start_n = best_n
    limit = problem.W if transpose else problem.L
    failed = problem.n_max + 1  # smallest n that did not fit yet
    n = max(best_n + 1, math.floor(start_ratio * problem.n_max))
    k = 0
    while best_n < problem.n_max:
        left = pack_deadline - time.perf_counter() - 2.0
        if left < MIN_TRY_S:
            break
        # the next n: never below best + 1; a failed n is tried again (new seed, more time) when it is the next one
        n = max(min(n, failed - 1), best_n + 1)
        seconds = left if k >= tries - 1 else max(MIN_TRY_S, left / (tries - k))
        length, poses = packSets(
            problem, n, seconds, seed + k, angles, angle_step=angle_step, transpose=transpose, early_stop=early_stop
        )
        k += 1
        print(f"strip: n={n} length={length:.1f} (limit {limit}) in {seconds:.0f} s", flush=True)
        kept, sets = truncate(problem, poses)  # also a failed attempt gives whole sets
        if sets > best_n:
            layout = layoutFromPoses(problem, kept)
            ok, got = _valid(problem, layout, raw)
            if ok and got > best_n:
                best, best_n = layout, got
        if length <= limit:
            n = max(best_n + 1, math.floor(n * limit / length))
        else:
            failed = n
            n = math.floor(n * limit / length)
    best = best if best is not None else Layout(problem)
    packed_n = best_n
    if fill_s > 1 and best_n < problem.n_max:
        best, best_n = _fillHoles(problem, best, best_n, deadline - 1.0, raw)
    best.stats.update(strip_start_n=start_n, strip_n=packed_n, fill_n=best_n)
    return best
