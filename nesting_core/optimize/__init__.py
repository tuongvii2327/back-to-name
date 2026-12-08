"""Metaheuristics over (piece order, piece angle) for the tiling cluster (brief 05).

Both optimizers share Genome / ClusterProblem from .common and return the best Genome
with its Tiling. The NFP cache is shared between all evaluations.
"""

from ..constants import section
from .common import ClusterProblem, Genome, OrderProblem
from .ga import runGa
from .sa import runSa

OPTIMIZERS = {"sa": runSa, "ga": runGa}
GA_SHARE_IN_GA_SA = section("optimize")["ga_share_in_ga_sa"]  # "ga_sa": GA for this share of the time, then SA from the GA winner


def runOptimizer(name, problem, deadline, start=None):
    """Run "sa", "ga" or "ga_sa" (GA then SA) on a ClusterProblem / OrderProblem; best (fitness, genome, result).

    start: one Genome or a list of Genomes (GA seeds, e.g. from the models; SA starts from the first).
    """
    import time

    seeds = start if isinstance(start, list) else ([start] if start else [])
    start = seeds[0] if seeds else None
    if name == "sa":
        return runSa(problem, deadline, start=start)
    if name == "ga":
        return runGa(problem, deadline, seeds=seeds or None)
    if name == "ga_sa":
        t0 = time.perf_counter()
        mid = t0 + GA_SHARE_IN_GA_SA * (deadline - t0)
        fit, genome, result = runGa(problem, mid, seeds=seeds or None)
        best = runSa(problem, deadline, start=genome)
        return best if best[0] >= fit else (fit, genome, result)
    raise KeyError(f"unknown optimizer {name!r}")


__all__ = ["ClusterProblem", "Genome", "OrderProblem", "OPTIMIZERS", "runGa", "runOptimizer", "runSa"]
