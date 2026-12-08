"""Genome and fitness for optimizing the tiling cluster (brief 05, sections 2-3).

Genome = (order of piece types, angle choice per type). An angle choice k >= 0 fixes the
type to its k-th candidate angle; -1 lets the engine try every candidate angle.

Fitness = sets + w1 * (1 - used length / L) + w2 * (1 - cluster box / fabric), w from [optimize.fitness]:
more sets always wins; at equal sets less fabric used, then a smaller cluster (plan section 4).
"""

import random
from dataclasses import dataclass

from ..constants import section
from ..engine import Layout
from ..strategies.tiling_a import bestTiling

_FIT = section("optimize.fitness")
UNUSED_LENGTH_WEIGHT = _FIT["unused_length_weight"]
CLUSTER_BOX_WEIGHT = _FIT["cluster_box_weight"]


def clusterFitness(problem, tiling):
    """Plan section 4: most sets; ties -> least fabric length used; then smallest cluster box (brief 05, 3)."""
    used = 1.0 - tiling.used_length / problem.L
    box = 1.0 - tiling.cluster.width * tiling.cluster.height / (problem.L * problem.W)
    return tiling.sets + UNUSED_LENGTH_WEIGHT * used + CLUSTER_BOX_WEIGHT * box


@dataclass(frozen=True)
class Genome:
    order: tuple  # permutation of type indices
    angle_choice: tuple  # per type index: -1 (all candidates) or index into candidate angles

    def key(self):
        return (self.order, self.angle_choice)


class ClusterProblem:
    """Evaluates genomes by building and tiling a cluster; caches results by genome."""

    def __init__(self, problem, seed=0, **tiling_opts):
        """tiling_opts: as tiling_a.tilingOptions() (rot180, stagger, turn90, pairs, hug, layout_opts)."""
        from ..strategies.tiling_a import tilingOptions

        self.problem = problem
        self.options = tilingOptions() | tiling_opts
        base = Layout(problem, **self.options["layout_opts"])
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
            result = (clusterFitness(self.problem, tiling), tiling)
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


class OrderProblem(ClusterProblem):
    """Genomes for strategy B (plan section 4: "với B: thứ tự trong bộ"): the same (order, angle choice)
    encoding, evaluated by running greedy B on the whole fabric. Expensive, so each evaluation has
    its own time cap; NFPs are shared through one cache."""

    def __init__(self, problem, seed=0, eval_cap_s=20.0, layout_opts=None, scorer="bottom_left"):
        self.problem = problem
        self.options = {"layout_opts": layout_opts or {}}
        base = Layout(problem, **self.options["layout_opts"])
        self.shapes = base.shapes
        self.nfp_cache = base.nfp_cache
        self.rng = random.Random(seed)
        self.candidates = [t.candidate_angles_deg or [0.0, 90.0, 180.0, 270.0] for t in problem.types]
        self._memo = {}
        self.evaluations = 0
        self.eval_cap_s = eval_cap_s
        self.scorer = scorer
        self.deadline = float("inf")

    def tiling(self, genome):  # not a tiling here: a filled layout
        import time

        from ..strategies.common import fillSets

        layout = Layout(self.problem, shapes=self.shapes, nfp_cache=self.nfp_cache, **self.options["layout_opts"])
        cap = min(time.perf_counter() + self.eval_cap_s, self.deadline)
        fillSets(layout, 0, self.sequence(genome), cap, self.scorer, self.angles(genome))
        return layout

    def fitness(self, genome):
        cached = self._memo.get(genome.key())
        if cached is not None:
            return cached
        self.evaluations += 1
        layout = self.tiling(genome)
        sets = len({p.set_id for p in layout.placed})
        result = (sets + UNUSED_LENGTH_WEIGHT * (1.0 - layout.usedLength() / self.problem.L), layout)
        self._memo[genome.key()] = result
        return result
