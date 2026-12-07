"""Idea "song song A / B / lai" (brief 04, section 8): run several strategies, keep the best valid one.

Each member runs in its own process with its own deadline (os.cpu_count() decides how many run
at once). With fewer cores than members only the first `cores` members run (list order =
priority). Every result goes through the local checker; the most sets wins.

Options:
    members  list of [strategy name, options dict] (default: DEFAULT_MEMBERS)
    workers  processes (default: os.cpu_count())
"""

import json
import os
import time
from concurrent.futures import ProcessPoolExecutor

from ..check import check
from ..engine import Layout
from ..output import _formatNumbers

STRATEGY_NAME = "portfolio"
STRATEGY_VERSION = "002"  # bump when the results of this strategy change

DEFAULT_MEMBERS = [
    ["greedy_b", {"restarts": True, "gap_fill": True}],
    ["hybrid", {"optimizer": "sa"}],
    ["tiling_a", {"optimizer": "sa"}],
]
CHECK_MARGIN_S = 6.0  # time kept for collecting results and the final checks


def _runMember(problem_json, name, options, deadline_s):
    """Child process: solve and return plain poses (picklable)."""
    from ..preprocess import loadProblem
    from . import getStrategy

    problem = loadProblem(problem_json)
    layout = getStrategy(name).solve(problem, time.perf_counter() + deadline_s, **options)
    return [(p.type_index, p.set_id, p.theta_deg, p.center) for p in layout.placed]


def layoutFromPoses(problem, poses):
    layout = Layout(problem)
    for t, set_id, theta, center in poses:
        layout.add(t, set_id, theta, center)
    return layout


def _rawJson(problem):
    """Input JSON rebuilt from the problem (original vertices), for the checker and the children."""
    pieces = []
    for t in problem.types:
        item = {"id": t.id, "quantity": t.quantity}
        if t.kind == "circle":
            item["radius"] = t.radius
        else:
            item["vertices"] = t.original.tolist()
        pieces.append(item)
    return {"L": problem.L, "W": problem.W, "pieces": pieces}


def solve(problem, deadline, members=None, workers=None):
    members = members or DEFAULT_MEMBERS
    raw = _rawJson(problem)
    budget = deadline - time.perf_counter() - CHECK_MARGIN_S
    workers = workers or os.cpu_count() or 1
    results = []
    # Fewer cores than members: keep only the first `workers` members (list order = priority),
    # each still gets the full time. Measured on 2 cores: splitting the time lost sets.
    members = members[: max(1, workers)]
    if len(members) == 1:
        name, opts = members[0]
        results.append((name, _runMember(raw, name, opts, budget)))
    else:
        with ProcessPoolExecutor(max_workers=len(members)) as pool:
            futures = [pool.submit(_runMember, raw, name, opts, budget) for name, opts in members]
            for (name, _), fut in zip(members, futures, strict=True):
                try:
                    results.append((name, fut.result()))
                except Exception as exc:  # a failing member must not sink the others
                    print(f"portfolio member {name} failed: {exc}")
    best = None
    for name, poses in results:
        layout = layoutFromPoses(problem, poses)
        report = check(json.loads(json.dumps(raw)), {"placements": _formatNumbers(layout.toPlacements())})
        if report["valid"] and (best is None or report["n"] > best[0]):
            best = (report["n"], name, layout)
    if best is None:
        return Layout(problem)
    best[2].stats["winner"] = best[1]
    return best[2]
