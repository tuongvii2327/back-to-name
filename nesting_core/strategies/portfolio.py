"""Idea "song song A / B / lai" (plan section 2, brief 04 section 8).

Tasks, each in its own process with its own deadline:
    "b"        strategy B starts right away
    "cluster"  optimizes ONE cluster (SA by default) and builds BOTH A (tiling only) and the hybrid
               (tiling + B on tail / top edge) from it, so A and hybrid share the optimized cluster
Spare cores (more than the 2 base tasks) run extra tasks: B with other piece orders and cluster
optimizers with other seeds / GA. With fewer cores the tasks run one after another in priority
order (b, cluster), sharing the time by `weights`. cpuCount() (os.cpu_count() or env NESTING_CPUS) decides. Every result goes
through the local checker; the most sets wins.

Options:
    b_options        options for greedy_b (default: restarts)
    cluster_options  options for the cluster task (optimizer, rot180, stagger, turn90, pairs, hug, ...)
    workers          processes (default: cpuCount())
    weights          time shares in sequential mode (default: b 0.5, cluster 0.5)
"""

import json
import time
from concurrent.futures import ProcessPoolExecutor

from ..checker import check
from ..constants import cpuCount, section
from ..engine import Layout
from ..output import _formatNumbers

STRATEGY_NAME = "portfolio"
STRATEGY_VERSION = "004"  # bump when the results of this strategy change

_C = section("strategy.portfolio")
DEFAULT_B = {}  # greedy_b defaults (restarts from [strategy.greedy_b])
DEFAULT_CLUSTER = {"optimizer": _C["cluster_optimizer"], "opt_frac": _C["cluster_opt_frac"]}
EXTRA_B_KEYS = tuple(_C["extra_b_keys"])
CHECK_MARGIN_S = _C["check_margin_s"]  # time kept for collecting results and the final checks
WORKERS = _C["workers"]  # 0 = os.cpu_count()


def _poses(layout):
    return [(p.type_index, p.set_id, p.theta_deg, p.center) for p in layout.placed]


def _runTask(problem_json, kind, options, seconds):
    """Child process: returns [(name, poses), ...]."""
    from ..preprocess import loadProblem
    from . import getStrategy

    problem = loadProblem(problem_json)
    t0 = time.perf_counter()
    deadline = t0 + seconds
    if kind == "b":
        opts = dict(options)
        key = opts.pop("order_key", None)
        if key:
            opts["order"] = sorted(range(len(problem.types)), key=lambda i: -problem.types[i].features.get(key, 0.0))
            opts["restarts"] = False
        return [("greedy_b" + (f"[{key}]" if key else ""), _poses(getStrategy("greedy_b").solve(problem, deadline, **opts)))]
    # cluster task: one optimized tiling -> A and hybrid
    from .common import pieceOrder
    from .hybrid import fillTailAndTop
    from .tiling_a import layoutFromTiling, planTiling, tilingOptions

    opts = dict(options)
    optimizer = opts.pop("optimizer", "sa")
    opt_frac = opts.pop("opt_frac", _C["cluster_opt_frac"])
    seed = opts.pop("seed", 0)
    scorer = opts.pop("scorer", "bottom_left")
    tiling_opts = tilingOptions(**opts)
    tiling, shapes, nfp_cache = planTiling(problem, t0 + opt_frac * seconds, tiling_opts, None, None, optimizer, seed)
    if tiling is None:
        return []
    layout = layoutFromTiling(problem, tiling, shapes, nfp_cache, layout_opts=tiling_opts["layout_opts"])
    out = [("tiling_a", _poses(layout))]
    fillTailAndTop(layout, tiling, pieceOrder(problem), deadline, scorer)
    out.append(("hybrid", _poses(layout)))
    return out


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


def planTasks(workers, b_options, cluster_options):
    """Base tasks first (priority order), then extras for spare cores."""
    tasks = [("b", dict(b_options)), ("cluster", dict(cluster_options))]
    extras = [("b", dict(b_options, order_key=k)) for k in EXTRA_B_KEYS]
    if cluster_options.get("optimizer", "none") != "none":  # other seeds only matter when the cluster is optimized
        extras += [("cluster", dict(cluster_options, seed=s)) for s in range(1, 8)]
    return tasks + extras[: max(0, workers - len(tasks))]


def solve(problem, deadline, b_options=None, cluster_options=None, workers=None, weights=None):
    raw = _rawJson(problem)
    budget = deadline - time.perf_counter() - CHECK_MARGIN_S
    workers = workers or WORKERS or cpuCount()
    tasks = planTasks(workers, b_options or DEFAULT_B, cluster_options or DEFAULT_CLUSTER)
    results = []
    if workers >= 2:
        with ProcessPoolExecutor(max_workers=len(tasks)) as pool:
            futures = [pool.submit(_runTask, raw, kind, opts, budget) for kind, opts in tasks]
            for (kind, _), fut in zip(tasks, futures, strict=True):
                try:
                    results.extend(fut.result())
                except Exception as exc:  # a failing task must not sink the others
                    print(f"portfolio task {kind} failed: {exc}")
    else:  # one core: run the base tasks one after another in priority order
        weights = weights or list(_C["weights"])
        for (kind, opts), w in zip(tasks[:2], weights, strict=True):
            share = max(budget * w, 0.0) if kind == "b" else max(deadline - CHECK_MARGIN_S - time.perf_counter(), 0.0)
            try:
                results.extend(_runTask(raw, kind, opts, share))
            except Exception as exc:
                print(f"portfolio task {kind} failed: {exc}")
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
