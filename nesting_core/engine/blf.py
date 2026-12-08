"""Bottom-Left Fill engine (brief 03, section 2). Baseline for the NFP engine.

Drop the piece at the top-right corner, then repeat: slide down as far as
possible, slide left as far as possible, until it no longer moves. The slide
distance is found by bisection on hull collisions.
"""

import numpy as np

from ..constants import section
from .nfp import ifpRect
from .shapes import SCALE

_C = section("engine.blf")
BISECT_TOL = _C["bisect_tol"]  # mm, stop bisection when the bracket is this small
MOVE_TOL = _C["move_tol"]  # mm, stop sliding when a full down+left pass moves less than this
MAX_PASSES = _C["max_passes"]


def _slide(layout, shape, center, direction, limit):
    """Largest step t in [0, limit] along direction found by bisection (free at t=0)."""
    dx, dy = direction
    if limit <= 0:
        return 0.0
    if not layout.hullHits(shape, (center[0] + dx * limit, center[1] + dy * limit)):
        return limit
    lo, hi = 0.0, limit
    while hi - lo > BISECT_TOL:
        mid = (lo + hi) / 2
        if layout.hullHits(shape, (center[0] + dx * mid, center[1] + dy * mid)):
            hi = mid
        else:
            lo = mid
    return lo


def _dropOne(layout, shape):
    rect = ifpRect(layout, shape)
    if rect is None:
        return None
    x0, y0, x1, y1 = (v / SCALE for v in rect)
    center = (x1, y1)
    if layout.hullHits(shape, center):
        return None
    for _ in range(MAX_PASSES):
        down = _slide(layout, shape, center, (0.0, -1.0), center[1] - y0)
        center = (center[0], center[1] - down)
        left = _slide(layout, shape, center, (-1.0, 0.0), center[0] - x0)
        center = (center[0] - left, center[1])
        if down + left < MOVE_TOL:
            break
    return center


def findBlf(layout, type_index, angles, scorer, x_major=True):
    """Best (theta_deg, center) over all angles, or None."""
    best = None
    for theta in angles:
        shape = layout.shapes.get(type_index, theta)
        center = _dropOne(layout, shape)
        if center is None or not layout.isFree(shape, center):
            continue
        score = float(scorer(layout, shape, np.array([center]))[0])
        if best is None or score < best[0]:
            best = (score, shape.theta_deg, center)
    return None if best is None else (best[1], best[2])
