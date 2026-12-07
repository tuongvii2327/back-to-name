"""Shared helpers for strategies (brief 04, section 2).

Every strategy is a function solve(problem, deadline, **options) -> Layout, where deadline
is an absolute time.perf_counter() value. Sets are committed whole: a set that cannot be
completed is removed again with Layout.removeSet.
"""

import time

from ..engine import SCORERS


def pieceOrder(problem, order=None):
    """Flat list of type indices for one set (each type repeated by its quantity).

    Default: largest area first. `order` overrides the type order (a permutation of type indices).
    """
    types = order if order is not None else sorted(range(len(problem.types)), key=lambda i: -problem.types[i].area)
    return [i for i in types for _ in range(problem.types[i].quantity)]


def timeLeft(deadline):
    return deadline - time.perf_counter()


def placeSet(layout, set_id, sequence, deadline, scorer="bottom_left", angles=None):
    """Place one whole set; on failure (no room or out of time) remove it and return False."""
    score_fn = SCORERS[scorer] if isinstance(scorer, str) else scorer
    for type_index in sequence:
        if timeLeft(deadline) <= 0:
            layout.removeSet(set_id)
            return False
        piece_angles = angles.get(type_index) if angles else None
        if layout.place(type_index, set_id, angles=piece_angles, scorer=score_fn) is None:
            layout.removeSet(set_id)
            return False
    return True


def fillSets(layout, first_set_id, sequence, deadline, scorer="bottom_left", angles=None, max_sets=None):
    """Greedy: add whole sets until one fails. Returns the number of sets added."""
    added = 0
    set_id = first_set_id
    while timeLeft(deadline) > 0 and (max_sets is None or added < max_sets):
        if not placeSet(layout, set_id, sequence, deadline, scorer, angles):
            break
        added += 1
        set_id += 1
    return added


def setCount(layout):
    return len({p.set_id for p in layout.placed})
