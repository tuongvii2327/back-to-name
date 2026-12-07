"""Position scorers for Layout.place (lower score is better).

bottomLeft: smallest x, then smallest y (the default).
HugScorer (idea "hàm chấm ôm sát", brief 03 section 5): prefer positions where the
new piece's outline lies along other pieces or the fabric edges, so fewer thin
unusable gaps are left behind:

    score = x - hug_weight * contact_mm

contact_mm = length of the hull outline that lies within `touch_mm` of another hull
or of a fabric edge, estimated by sampling the outline every `sample_mm`.
Only candidates within `x_slack_mm` of the leftmost one are scored this way, so the
layout still grows from left to right.
"""

import numpy as np
import shapely
from shapely import affinity


def bottomLeft(layout, shape, pts):
    """Smallest x, ties broken by smallest y."""
    return pts[:, 0] + 1e-9 * pts[:, 1]


class HugScorer:
    def __init__(self, hug_weight=0.5, touch_mm=0.3, sample_mm=4.0, x_slack_mm=60.0, top_k=6):
        self.hug_weight = hug_weight
        self.touch_mm = touch_mm
        self.sample_mm = sample_mm
        self.x_slack_mm = x_slack_mm
        self.top_k = top_k

    def __call__(self, layout, shape, pts):
        scores = bottomLeft(layout, shape, pts)
        if len(pts) == 0:
            return scores
        near = np.flatnonzero(pts[:, 0] <= pts[:, 0].min() + self.x_slack_mm)
        near = near[np.argsort(scores[near], kind="stable")[: self.top_k]]
        for k in near:
            scores[k] -= self.hug_weight * self.contact(layout, shape, pts[k])
        return scores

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
