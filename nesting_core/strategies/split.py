"""Cut the fabric into `parts` equal pieces along L, solve ONE part with an inner strategy and repeat it.

A smaller instance (half or a third of the pieces) lets sparrow search deeper in the same time; the price is
the straight cut between parts, where pieces cannot interlock. 1 mm is kept between parts (the gap rule).

Options:
    parts       number of parts along L (2, 3, ...)
    inner       strategy for one part ("chain" or "strip")
    inner_opts  options of the inner strategy (or pass them as i_<name>=value, e.g. i_angle_step=90)
"""

import dataclasses
import math

from ..checker import GAP
from .common import setCount
from .portfolio import _rawJson, layoutFromPoses
from .strip import _valid

STRATEGY_NAME = "split"
STRATEGY_VERSION = "001"  # bump when the results of this strategy change


def solve(problem, deadline, parts=2, inner="chain", inner_opts=None, **prefixed):
    from . import getStrategy

    part_l = math.floor((problem.L - (parts - 1) * (GAP + 1e-3)) / parts * 1000) / 1000
    sub = dataclasses.replace(problem, L=part_l, n_max=int(part_l * problem.W // problem.A_set))
    opts = dict(inner_opts or {}, **{k[2:]: v for k, v in prefixed.items() if k.startswith("i_")})
    layout = getStrategy(inner).solve(sub, deadline, **opts)
    m = setCount(layout)
    step = part_l + GAP + 1e-3
    poses = []
    for i in range(parts):
        for p in layout.placed:
            poses.append((p.type_index, p.set_id + i * m, p.theta_deg, (p.center[0] + i * step, p.center[1])))
    full = layoutFromPoses(problem, poses)
    ok, got = _valid(problem, full, _rawJson(problem))
    print(f"split: {parts} parts x {m} sets = {m * parts} (valid {ok})", flush=True)
    if not ok:
        return getStrategy("greedy_b").solve(problem, deadline)
    full.stats.update(split_parts=parts, split_sets=m)
    return full
