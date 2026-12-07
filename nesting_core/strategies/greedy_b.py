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

from ..engine import Layout
from .common import fillSets, pieceOrder, placeSet, timeLeft

STRATEGY_NAME = "greedy_b"
STRATEGY_VERSION = "001"  # bump when the results of this strategy change


def _pairedFill(layout, sequence, deadline, scorer):
    """fillSets with the pair hint: b goes next to a at the paired pose when it is free."""
    from ..pairing import expandPose, findPairs, planPairs

    problem = layout.problem
    pairs, _ = planPairs(problem, findPairs(problem, shapes=layout.shapes, nfp_cache=layout.nfp_cache))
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


def solve(problem, deadline, engine="nfp", scorer="bottom_left", pairs=False, order=None, angles=None):
    layout = Layout(problem, engine=engine)
    sequence = pieceOrder(problem, order)
    if pairs:
        from ..engine import SCORERS

        _pairedFill(layout, sequence, deadline, SCORERS[scorer])
    else:
        fillSets(layout, 0, sequence, deadline, scorer, angles)
    return layout


__all__ = ["STRATEGY_NAME", "STRATEGY_VERSION", "solve", "placeSet"]
