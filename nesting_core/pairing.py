"""Idea "tiền ghép cặp" (brief 02, section 4): pre-join two pieces into a near-convex super piece.

For a pair (type a, type b) and a relative angle phi of b:
    a sits at angle 0 with its reference point at (0, 0);
    every vertex of NFP(a, b@phi) is a position where b just touches a's collision hull;
    each candidate is re-checked with the TRUE shapes (gap >= 1 mm) and scored by
    convexity = (area_a + area_b) / area(convex hull of a and b).
The best pose per (a, b) is kept when convexity >= threshold and the pair fits the fabric width.

A pair placed at (theta, center) expands back to two ordinary poses with expandPose,
so the output is still computed from the original vertices.
"""

import math
from dataclasses import dataclass

import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import MultiPolygon

from .checker import GAP
from .constants import section
from .engine.nfp import NfpCache
from .engine.shapes import SCALE, ShapeCache

PAIRING_VERSION = "001"  # bump when pair search or selection changes results
_C = section("pairing")
CONVEXITY_MIN = _C["convexity_min"]
SELF_ANGLES_DEG = tuple(_C["self_angles_deg"])  # same type: b is a copy of a turned half a turn
CROSS_ANGLES_DEG = tuple(_C["cross_angles_deg"])
CROSS_TOP_K = _C["cross_top_k"]  # cross pairs only among the K largest polygon types
CLEARANCE = _C["clearance"]  # mm above the gap required in the exact check
CLOSING_MM = _C["closing_mm"]  # small closing so the pair hull is one polygon
SAMPLE_MM = _C["sample_mm"]  # spacing of candidate points along NFP edges
REFINE_TOP = _C["refine_top"]  # coarse winners refined on a finer grid
REFINE_STEPS = _C["refine_steps"]  # fine points from a winner to each neighbour


@dataclass
class PiecePair:
    type_a: int
    type_b: int
    theta_b_deg: float  # angle of b when a is at angle 0
    offset_b: tuple[float, float]  # reference point of b relative to a's, a at angle 0
    convexity: float
    gain: float  # convexity of the pair minus the area-weighted convexity of the parts
    true_poly: MultiPolygon  # both true pieces, a at (0, 0)
    hull: object  # one conservative collision polygon for the pair, a at (0, 0)
    width_min: float  # smallest extent of the pair over 0/90 deg (checked against W)

    @property
    def is_self(self):
        return self.type_a == self.type_b


def expandPose(pair, theta_deg, center):
    """Two (type_index, theta_deg, center) poses for a pair placed with a's reference at center."""
    t = math.radians(theta_deg)
    c, s = math.cos(t), math.sin(t)
    dx, dy = pair.offset_b
    center_b = (center[0] + c * dx - s * dy, center[1] + s * dx + c * dy)
    return [
        (pair.type_a, theta_deg % 360.0, (float(center[0]), float(center[1]))),
        (pair.type_b, (theta_deg + pair.theta_b_deg) % 360.0, center_b),
    ]


def _convexity(area_sum, geom):
    hull_area = geom.convex_hull.area
    return area_sum / hull_area if hull_area > 0 else 0.0


def _samplePath(path, step):
    """Points along a closed path: every vertex plus points every `step` mm on each edge."""
    a = path
    b = np.roll(path, -1, axis=0)
    out = []
    for p, q in zip(a, b, strict=True):
        n = max(1, int(np.hypot(*(q - p)) // step))
        t = np.arange(n)[:, None] / n
        out.append(p + t * (q - p))
    return np.vstack(out)


def _nfpCandidates(nfp_cache, shape_a, shape_b, step=SAMPLE_MM):
    """Touching positions of b's reference relative to a's (outer boundary and notches), in mm.

    Vertices alone are not enough: two edges sliding along each other give one long NFP edge
    whose best point (e.g. two right triangles forming a rectangle) lies inside the edge.
    """
    paths, _ = nfp_cache.get(shape_a, shape_b)
    return np.vstack([_samplePath(p.astype(float) / SCALE, step) for p in paths])


def _scorePoints(shape_a, shape_b, pts, area_sum):
    """Convexity per candidate; -1 where the true gap is below GAP."""
    moved = np.array([affinity.translate(shape_b.true_poly, x, y) for x, y in pts], dtype=object)
    dist = shapely.distance(shape_a.true_poly, moved)
    conv = np.full(len(pts), -1.0)
    ok = dist >= GAP + CLEARANCE
    if ok.any():
        unions = shapely.union(shape_a.true_poly.convex_hull, shapely.convex_hull(moved[ok]))
        conv[ok] = area_sum / shapely.area(shapely.convex_hull(unions))
    return conv


def _bestPose(problem, shapes, nfp_cache, ia, ib, angles):
    shape_a = shapes.get(ia, 0.0)
    area_sum = problem.types[ia].area + problem.types[ib].area
    best = None
    for phi in angles:
        shape_b = shapes.get(ib, phi)
        pts = _nfpCandidates(nfp_cache, shape_a, shape_b)
        conv = _scorePoints(shape_a, shape_b, pts, area_sum)
        # refine around the best few coarse points on the chord to their neighbours
        for k in np.argsort(-conv)[:REFINE_TOP]:
            if conv[k] < 0:
                break
            lo = pts[(k - 1) % len(pts)]
            hi = pts[(k + 1) % len(pts)]
            t = np.linspace(0.0, 1.0, REFINE_STEPS)[:, None]
            fine = np.vstack([pts[k] + t * (lo - pts[k]), pts[k] + t * (hi - pts[k])])
            fine_conv = _scorePoints(shape_a, shape_b, fine, area_sum)
            pts = np.vstack([pts, fine])
            conv = np.concatenate([conv, fine_conv])
        k = int(np.argmax(conv))
        if conv[k] > 0 and (best is None or conv[k] > best[0]):
            best = (float(conv[k]), phi, (float(pts[k, 0]), float(pts[k, 1])))
    return best


def _buildPair(problem, shapes, ia, ib, conv, phi, offset):
    pa = problem.types[ia]
    pb = problem.types[ib]
    shape_a = shapes.get(ia, 0.0)
    shape_b = shapes.get(ib, phi)
    true_b = affinity.translate(shape_b.true_poly, *offset)
    true_poly = MultiPolygon([shape_a.true_poly, true_b])
    hull_b = affinity.translate(shape_b.hull, *offset)
    try:
        joined = shapely.union(shape_a.hull, hull_b)
        closed = joined.buffer(CLOSING_MM, join_style="mitre").buffer(-CLOSING_MM, join_style="mitre")
        hull = shapely.union(closed, joined)  # union again so the pair hull always covers both hulls
    except shapely.errors.GEOSException:
        return None  # GEOS cannot build this hull (e.g. side location conflict): skip the pair
    if hull.geom_type != "Polygon":
        return None
    hull = shapely.Polygon(hull.exterior)  # fill closed holes: only grows the hull
    minx, miny, maxx, maxy = true_poly.bounds
    width_min = min(maxx - minx, maxy - miny)
    parts = pa.area * _convexity(pa.area, pa.poly) + pb.area * _convexity(pb.area, pb.poly)
    gain = conv - parts / (pa.area + pb.area)
    return PiecePair(ia, ib, float(phi), offset, conv, float(gain), true_poly, hull, float(width_min))


def findPairs(problem, convexity_min=CONVEXITY_MIN, cross_top_k=CROSS_TOP_K, shapes=None, nfp_cache=None, pair_scores=None):
    """Best pair for every candidate (a, b), sorted by convexity (best first).

    pair_scores: optional {(a, b): probability} from the pair model ("model cặp ghép"); then the cross
    pairs tried are the best-scored ones instead of those among the K largest types."""
    shapes = shapes if shapes is not None else ShapeCache(problem)
    nfp_cache = nfp_cache if nfp_cache is not None else NfpCache()
    polys = [i for i, t in enumerate(problem.types) if t.kind == "poly"]
    jobs = [(i, i, SELF_ANGLES_DEG) for i in polys if problem.types[i].quantity >= 2]
    if pair_scores:
        cross = sorted(((p, a, b) for (a, b), p in pair_scores.items() if a != b), reverse=True)
        jobs += [(a, b, CROSS_ANGLES_DEG) for _, a, b in cross[: cross_top_k * (cross_top_k - 1) // 2]]
    else:
        big = sorted(polys, key=lambda i: -problem.types[i].area)[:cross_top_k]
        jobs += [(a, b, CROSS_ANGLES_DEG) for k, a in enumerate(big) for b in big[k + 1 :]]
    pairs = []
    for ia, ib, angles in jobs:
        found = _bestPose(problem, shapes, nfp_cache, ia, ib, angles)
        if found is None or found[0] < convexity_min:
            continue
        pair = _buildPair(problem, shapes, ia, ib, *found)
        if pair is not None and pair.width_min <= problem.W:
            pairs.append(pair)
    pairs.sort(key=lambda p: -p.convexity)
    return pairs


def planPairs(problem, pairs):
    """Choose pairs for ONE set without exceeding quantities.

    Returns (chosen pairs, leftover counts per type). Greedy by convexity; odd pieces stay single.
    """
    left = [t.quantity for t in problem.types]
    chosen = []
    for pair in pairs:
        need_a = 2 if pair.is_self else 1
        while left[pair.type_a] >= need_a and left[pair.type_b] >= 1:
            left[pair.type_a] -= 1
            left[pair.type_b] -= 1
            chosen.append(pair)
            if not pair.is_self:
                break  # one cross pair per (a, b); keep the rest for other pairs
    return chosen, left
