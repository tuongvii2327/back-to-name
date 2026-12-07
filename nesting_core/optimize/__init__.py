"""Metaheuristics over (piece order, piece angle) for the tiling cluster (brief 05).

Both optimizers share Genome / ClusterProblem from .common and return the best Genome
with its Tiling. The NFP cache is shared between all evaluations.
"""

from .common import ClusterProblem, Genome
from .ga import runGa
from .sa import runSa

OPTIMIZERS = {"sa": runSa, "ga": runGa}

__all__ = ["ClusterProblem", "Genome", "OPTIMIZERS", "runGa", "runSa"]
