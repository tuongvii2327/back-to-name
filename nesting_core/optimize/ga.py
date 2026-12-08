"""Genetic algorithm over cluster genomes (brief 05, section 4).

Population with one default genome (largest first) + random ones (or seeds, e.g. from a model),
tournament selection, order crossover, mutation, elitism; stops at the deadline.
"""

import time

from ..constants import section

_C = section("optimize.ga")
GA_POPULATION = _C["population"]
GA_TOURNAMENT = _C["tournament"]
GA_ELITE = _C["elite"]
GA_MUTATION = _C["mutation"]
GA_RANDOM_SHARE = _C["random_share"]  # plan section 4: keep about 20 % random genomes for diversity


def runGa(cluster_problem, deadline, seeds=None, population=GA_POPULATION):
    """Best (fitness, genome, tiling) found before the deadline."""
    rng = cluster_problem.rng
    max_seeds = max(population - 1 - int(round(GA_RANDOM_SHARE * population)), 0)
    pop = [cluster_problem.defaultGenome()] + list(seeds or [])[:max_seeds]
    while len(pop) < population:
        pop.append(cluster_problem.randomGenome())
    scored = []
    for g in pop:
        if time.perf_counter() >= deadline and scored:
            break
        fit, tiling = cluster_problem.fitness(g)
        scored.append((fit, g, tiling))
    best = max(scored, key=lambda s: s[0])
    while time.perf_counter() < deadline:
        scored.sort(key=lambda s: -s[0])
        nxt = scored[:GA_ELITE]
        while len(nxt) < population and time.perf_counter() < deadline:
            mother = max(rng.sample(scored, min(GA_TOURNAMENT, len(scored))), key=lambda s: s[0])[1]
            father = max(rng.sample(scored, min(GA_TOURNAMENT, len(scored))), key=lambda s: s[0])[1]
            child = cluster_problem.crossover(mother, father)
            if rng.random() < GA_MUTATION:
                child = cluster_problem.mutate(child)
            fit, tiling = cluster_problem.fitness(child)
            nxt.append((fit, child, tiling))
            if fit > best[0]:
                best = (fit, child, tiling)
        scored = nxt
    return best
