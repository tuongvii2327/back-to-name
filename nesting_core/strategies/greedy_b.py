"""Strategy B: greedy set by set (brief 04, section 3).

Sets 1, 2, 3, ... are placed piece by piece with the engine (largest piece first)
until one set cannot be completed. The partial set is removed. The time is checked
before every piece, so the run stops close to the deadline.

Options:
    engine  "nfp" (default) or "blf"
    scorer  "bottom_left" (default) or "hug"
    pairs   True: idea "tiền ghép cặp" - after placing piece a of a good pair, try b at its
            paired pose first (falls back to a normal placement when it does not fit)
"""

from ..constants import section
from ..engine import Layout
from .common import fillSets, pieceOrder, timeLeft

STRATEGY_NAME = "greedy_b"
STRATEGY_VERSION = "005"  # bump when the results of this strategy change


def _pairedFill(layout, sequence, deadline, scorer, pair_scores=None):
    """fillSets with the pair hint: b goes next to a at the paired pose when it is free."""
    from ..pairing import expandPose, findPairs, planPairs

    problem = layout.problem
    pairs, _ = planPairs(problem, findPairs(problem, shapes=layout.shapes, nfp_cache=layout.nfp_cache, pair_scores=pair_scores))
    if not pairs:
        return fillSets(layout, 0, sequence, deadline, scorer)
    pending = list(sequence)
    plan = []  # ("pair", pair) or ("single", type)
    for pair in pairs:
        pending.remove(pair.type_a)
        pending.remove(pair.type_b)
        plan.append(("pair", pair))
    plan += [("single", t) for t in pending]
    plan.sort(key=lambda item: -problem.types[item[1].type_a if item[0] == "pair" else item[1]].area)
    set_id = 0
    while timeLeft(deadline) > 0:
        ok = True
        for kind, item in plan:
            if timeLeft(deadline) <= 0:
                ok = False
                break
            if kind == "single":
                if layout.place(item, set_id, scorer=scorer) is None:
                    ok = False
                    break
                continue
            placed_a = layout.place(item.type_a, set_id, scorer=scorer)
            if placed_a is None:
                ok = False
                break
            (_, _, _), (tb, theta_b, center_b) = expandPose(item, placed_a.theta_deg, placed_a.center)
            shape_b = layout.shapes.get(tb, theta_b)
            if layout.isFree(shape_b, center_b) and not layout.hullHits(shape_b, center_b):
                layout.add(tb, set_id, theta_b, center_b)
            elif layout.place(tb, set_id, scorer=scorer) is None:
                ok = False
                break
        if not ok:
            layout.removeSet(set_id)
            break
        set_id += 1
    return set_id


_C = section("strategy.greedy_b")
RESTART_KEYS = tuple(_C["restart_keys"])  # piece orders tried by restarts (descending)
GAP_FILL_STEP_DEG = _C["gap_fill_step_deg"]  # extra angles tried by gap fill


def _orderBy(problem, key):
    return sorted(range(len(problem.types)), key=lambda i: -problem.types[i].features.get(key, problem.types[i].area))


def denseAngles(problem, step=GAP_FILL_STEP_DEG):
    """Candidate angles plus every `step` degrees, per type."""
    out = {}
    for i, t in enumerate(problem.types):
        base = list(t.candidate_angles_deg or [0.0, 90.0, 180.0, 270.0])
        extra = [k * step for k in range(int(360 / step)) if all(abs(k * step - a) > 1e-6 for a in base)]
        out[i] = base + (extra if t.kind == "poly" else [])
    return out


def _placeTimed(layout, type_index, set_id, angles, deadline, scorer):
    """Like Layout.place over many angles, but checks the clock between angles."""
    best = None
    for theta in angles:
        if timeLeft(deadline) <= 0:
            break
        found = layout.find(type_index, [theta], scorer=scorer)
        if found is not None:
            score = found[1][0] + 1e-9 * found[1][1]
            if best is None or score < best[0]:
                best = (score, found)
    if best is None:
        return None
    return layout.add(type_index, set_id, best[1][0], best[1][1])


def gapFill(layout, deadline, scorer="bottom_left", order=None):
    """Idea "lấp khe cuối": try more whole sets with many more angles; pieces may go anywhere."""
    from ..engine import SCORERS

    score_fn = SCORERS[scorer] if isinstance(scorer, str) else scorer
    problem = layout.problem
    sequence = pieceOrder(problem, order)
    dense = denseAngles(problem)
    added = 0
    set_id = 1 + max((p.set_id for p in layout.placed), default=-1)
    while timeLeft(deadline) > 0:
        for t in sequence:
            if _placeTimed(layout, t, set_id, dense[t], deadline, score_fn) is None:
                layout.removeSet(set_id)
                return added
        added += 1
        set_id += 1
    return added


def _optimized(
    problem, deadline, optimizer, opt_frac, eval_cap_s, seed, scorer, order, bitmap, multires, gap_fill, seeds=None, engine="nfp"
):
    """GA / SA / GA+SA over (piece order, angle per type) for B; best layout kept (plan section 4)."""
    import time

    from ..optimize import Genome, OrderProblem, runOptimizer

    t0 = time.perf_counter()
    op = OrderProblem(
        problem,
        seed=seed,
        eval_cap_s=eval_cap_s,
        layout_opts={"bitmap": bitmap, "multires": multires, "engine": engine},
        scorer=scorer,
    )
    op.deadline = deadline
    start = list(seeds) if seeds else None  # idea "khởi tạo GA bằng AI"
    if start is None and order is not None:
        start = Genome(tuple(order), tuple(-1 for _ in problem.types))
    from .common import setCount

    _, genome, evaluated = runOptimizer(optimizer, op, t0 + opt_frac * (deadline - t0), start)
    # final run of the winner with all the remaining time (evaluations were capped)
    layout = Layout(problem, engine=engine, shapes=op.shapes, nfp_cache=op.nfp_cache, bitmap=bitmap, multires=multires)
    fillSets(layout, 0, op.sequence(genome), deadline, scorer, op.angles(genome))
    if evaluated is not None and setCount(evaluated) > setCount(layout):
        layout = evaluated  # the final run had less time than the capped evaluation
    if gap_fill and timeLeft(deadline) > 0:
        gapFill(layout, deadline, scorer, list(genome.order))
    return layout


def solve(
    problem,
    deadline,
    engine="nfp",
    scorer="bottom_left",
    pairs=False,
    order=None,
    angles=None,
    restarts=None,
    gap_fill=False,
    bitmap=False,
    multires=False,
    optimizer="none",
    opt_frac=None,
    eval_cap_s=None,
    seed=0,
    seeds=None,
    pair_scores=None,
):
    """Greedy B. restarts: re-run with other piece orders while time is left, keep the most sets.
    gap_fill: after that, try extra sets with dense angles."""
    import time

    from .common import setCount

    opt_frac = _C["opt_frac"] if opt_frac is None else opt_frac
    restarts = _C["restarts"] if restarts is None else restarts
    eval_cap_s = _C["eval_cap_s"] if eval_cap_s is None else eval_cap_s
    if optimizer and optimizer != "none":
        return _optimized(
            problem, deadline, optimizer, opt_frac, eval_cap_s, seed, scorer, order, bitmap, multires, gap_fill, seeds, engine
        )
    layout = Layout(problem, engine=engine, bitmap=bitmap, multires=multires)
    sequence = pieceOrder(problem, order)
    if pairs:
        from ..engine import SCORERS

        _pairedFill(layout, sequence, deadline, SCORERS[scorer] if isinstance(scorer, str) else scorer, pair_scores)
    else:
        fillSets(layout, 0, sequence, deadline, scorer, angles)
    best = layout
    if restarts and order is None:
        t_first = None
        for key in RESTART_KEYS[1:]:
            t0 = time.perf_counter()
            # a restart is only worth it if it can finish: estimate from the first run
            need = t_first if t_first is not None else 0.0
            if timeLeft(deadline) <= need * 0.8:
                break
            trial = Layout(
                problem, engine=engine, shapes=layout.shapes, nfp_cache=layout.nfp_cache, bitmap=bitmap, multires=multires
            )
            fillSets(trial, 0, pieceOrder(problem, _orderBy(problem, key)), deadline, scorer, angles)
            t_first = time.perf_counter() - t0
            if setCount(trial) > setCount(best):
                best = trial
    if gap_fill and timeLeft(deadline) > 0:
        gapFill(best, deadline, scorer, order)
    return best
