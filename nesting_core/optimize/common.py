"""Genome and fitness for optimizing the tiling cluster (brief 05, sections 2-3).

Genome = (order of piece types, angle choice per type). An angle choice k >= 0 fixes the
type to its k-th candidate angle; -1 lets the engine try every candidate angle.

Fitness (higher is better) = sets of the best tiling + lattice density (< 1), so more sets
always wins and, at equal sets, a denser cluster lattice wins.
"""

import random
from dataclasses import dataclass

from ..engine import Layout
from ..strategies.tiling_a import bestTiling


@dataclass(frozen=True)
class Genome:
    order: tuple  # permutation of type indices
    angle_choice: tuple  # per type index: -1 (all candidates) or index into candidate angles

    def key(self):
        return (self.order, self.angle_choice)


class ClusterProblem:
    """Evaluates genomes by building and tiling a cluster; caches results by genome."""

    def __init__(self, problem, rot180=True, stagger=True, turn90=True, seed=0):
        self.problem = problem
        self.options = {"rot180": rot180, "stagger": stagger, "turn90": turn90}
        base = Layout(problem)
        self.shapes = base.shapes
        self.nfp_cache = base.nfp_cache
        self.rng = random.Random(seed)
        self.candidates = [t.candidate_angles_deg or [0.0, 90.0, 180.0, 270.0] for t in problem.types]
        self._memo = {}
        self.evaluations = 0

    def defaultGenome(self):
        order = tuple(sorted(range(len(self.problem.types)), key=lambda i: -self.problem.types[i].area))
        return Genome(order, tuple(-1 for _ in self.problem.types))

    def randomGenome(self):
        order = list(range(len(self.problem.types)))
        self.rng.shuffle(order)
        choice = tuple(self.rng.randrange(-1, len(c)) for c in self.candidates)
        return Genome(tuple(order), choice)

    def sequence(self, genome):
        return [i for i in genome.order for _ in range(self.problem.types[i].quantity)]

    def angles(self, genome):
        return {i: ([self.candidates[i][k]] if k >= 0 else None) for i, k in enumerate(genome.angle_choice) if k >= 0}

    def tiling(self, genome):
        return bestTiling(
            self.problem,
            self.sequence(genome),
            self.angles(genome),
            shapes=self.shapes,
            nfp_cache=self.nfp_cache,
            **self.options,
        )

    def fitness(self, genome):
        """(fitness, tiling); fitness = -1 when the cluster cannot be built."""
        cached = self._memo.get(genome.key())
        if cached is not None:
            return cached
        self.evaluations += 1
        tiling = self.tiling(genome)
        if tiling is None:
            result = (-1.0, None)
        else:
            cell = tiling.dx * tiling.dy
            density = min(self.problem.A_set * tiling.cluster.sets / cell, 0.999) if cell > 0 else 0.0
            result = (tiling.sets + density, tiling)
        self._memo[genome.key()] = result
        return result

    # ---------- variation operators ----------

    def mutate(self, genome):
        order = list(genome.order)
        choice = list(genome.angle_choice)
        if self.rng.random() < 0.5 and len(order) > 1:
            a, b = self.rng.sample(range(len(order)), 2)
            order[a], order[b] = order[b], order[a]
        else:
            t = self.rng.randrange(len(choice))
            choice[t] = self.rng.randrange(-1, len(self.candidates[t]))
        return Genome(tuple(order), tuple(choice))

    def crossover(self, mother, father):
        """Order crossover (OX) on the order; uniform crossover on angle choices."""
        n = len(mother.order)
        if n < 2:
            return mother
        a, b = sorted(self.rng.sample(range(n), 2))
        middle = mother.order[a:b]
        rest = [g for g in father.order if g not in middle]
        order = tuple(rest[:a]) + middle + tuple(rest[a:])
        choice = tuple(m if self.rng.random() < 0.5 else f for m, f in zip(mother.angle_choice, father.angle_choice, strict=True))
        return Genome(order, choice)
