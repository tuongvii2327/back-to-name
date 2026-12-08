"""Position scorers for Layout.place (lower score is better).

bottomLeft: smallest x, then smallest y (the default).
HugScorer (idea "hàm chấm ôm sát", brief 03 section 5): prefer positions where the
new piece's outline lies along other pieces or the fabric edges, so fewer thin
unusable gaps are left behind:

    score = x - hug_weight * contact_mm + dead_weight * dead_mm2

dead_mm2 ("khoảng trống chết") = area of the free pockets next to the new piece that are too
narrow for the smallest piece of the set (pocket shrunk by half its width disappears).

contact_mm = length of the hull outline that lies within `touch_mm` of another hull
or of a fabric edge, estimated by sampling the outline every `sample_mm`.
Only candidates within `x_slack_mm` of the leftmost one are scored this way, so the
layout still grows from left to right.
"""

import numpy as np
import shapely
from shapely import affinity

from ..constants import section

_HUG = section("engine.hug")


def bottomLeft(layout, shape, pts):
    """Smallest x, ties broken by smallest y."""
    return pts[:, 0] + 1e-9 * pts[:, 1]


class HugScorer:
    def __init__(
        self,
        hug_weight=_HUG["hug_weight"],
        touch_mm=_HUG["touch_mm"],
        sample_mm=_HUG["sample_mm"],
        x_slack_mm=_HUG["x_slack_mm"],
        top_k=_HUG["top_k"],
        dead_weight=_HUG["dead_weight"],
    ):
        self.hug_weight = hug_weight
        self.touch_mm = touch_mm
        self.sample_mm = sample_mm
        self.x_slack_mm = x_slack_mm
        self.top_k = top_k
        self.dead_weight = dead_weight

    def __call__(self, layout, shape, pts):
        scores = bottomLeft(layout, shape, pts)
        if len(pts) == 0:
            return scores
        near = np.flatnonzero(pts[:, 0] <= pts[:, 0].min() + self.x_slack_mm)
        near = near[np.argsort(scores[near], kind="stable")[: self.top_k]]
        for k in near:
            scores[k] -= self.hug_weight * self.contact(layout, shape, pts[k])
            if self.dead_weight:
                scores[k] += self.dead_weight * self.deadArea(layout, shape, pts[k])
        return scores

    def deadArea(self, layout, shape, center):
        """Area (mm^2) of free pockets around the piece that cannot hold the smallest piece."""
        width = min(t.features.get("mrr_h", 2 * (t.radius or 1)) for t in layout.problem.types)
        hull = affinity.translate(shape.hull, float(center[0]), float(center[1]))
        minx, miny, maxx, maxy = hull.bounds
        x0, y0 = max(minx - width, 0.0), max(miny - width, 0.0)
        x1, y1 = min(maxx + width, layout.L), min(maxy + width, layout.W)
        window = shapely.box(x0, y0, x1, y1)
        parts = [hull]
        if layout.placed:
            b = layout._hull_bounds
            mask = (b[:, 0] <= x1) & (b[:, 2] >= x0) & (b[:, 1] <= y1) & (b[:, 3] >= y0)
            parts += [layout.placed[i].hull for i in np.flatnonzero(mask)]
        free = window.difference(shapely.union_all(parts))
        if free.is_empty:
            return 0.0
        dead = 0.0
        for poly in getattr(free, "geoms", [free]):
            if poly.area > 0 and poly.buffer(-width / 2).is_empty:
                # only pockets closed in by pieces count, not strips open to the unused fabric
                if poly.bounds[2] < x1 - 1e-6:
                    dead += poly.area
        return dead

    def contact(self, layout, shape, center):
        """Outline length (mm) of the hull at center that touches other hulls or fabric edges."""
        cx, cy = float(center[0]), float(center[1])
        ring = affinity.translate(shape.hull.exterior, cx, cy)
        samples = shapely.get_coordinates(shapely.segmentize(ring, self.sample_mm))[:-1]
        if len(samples) == 0:
            return 0.0
        step = ring.length / len(samples)
        # Hull grows past the true piece by about (gap/2 + simplify tol); the true piece may touch the edge.
        grow = float(-shape.hull.bounds[0] + shape.bounds[0])
        edge = grow + self.touch_mm
        touching = (samples[:, 0] <= edge) | (samples[:, 1] <= edge) | (samples[:, 1] >= layout.W - edge)
        touching |= samples[:, 0] >= layout.L - edge
        if layout.placed:
            minx, miny, maxx, maxy = ring.bounds
            b = layout._hull_bounds
            reach = self.touch_mm
            mask = (b[:, 0] <= maxx + reach) & (b[:, 2] >= minx - reach)
            mask &= (b[:, 1] <= maxy + reach) & (b[:, 3] >= miny - reach)
            idx = np.flatnonzero(mask)
            if len(idx):
                others = shapely.union_all([layout.placed[i].hull for i in idx])
                rest = ~touching
                if rest.any():
                    d = shapely.distance(shapely.points(samples[rest]), others)
                    touching[np.flatnonzero(rest)[d <= reach]] = True
        return float(touching.sum() * step)


SCORERS = {"bottom_left": bottomLeft, "hug": HugScorer()}
