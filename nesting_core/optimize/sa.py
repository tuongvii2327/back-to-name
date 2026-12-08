"""Simulated annealing over cluster genomes (brief 05, section 5)."""

import math
import time

from ..constants import section

_C = section("optimize.sa")
SA_T0 = _C["t0"]  # start temperature, in fitness units (1.0 = one set)
SA_T1 = _C["t1"]  # end temperature


def runSa(cluster_problem, deadline, start=None):
    """Best (fitness, genome, tiling) found before the deadline."""
    rng = cluster_problem.rng
    current = start or cluster_problem.defaultGenome()
    cur_fit, cur_tiling = cluster_problem.fitness(current)
    best = (cur_fit, current, cur_tiling)
    t_start = time.perf_counter()
    span = max(deadline - t_start, 1e-6)
    while time.perf_counter() < deadline:
        progress = (time.perf_counter() - t_start) / span
        temp = SA_T0 * (SA_T1 / SA_T0) ** progress
        cand = cluster_problem.mutate(current)
        fit, tiling = cluster_problem.fitness(cand)
        if fit >= cur_fit or rng.random() < math.exp((fit - cur_fit) / temp):
            current, cur_fit = cand, fit
            if fit > best[0]:
                best = (fit, cand, tiling)
    return best
