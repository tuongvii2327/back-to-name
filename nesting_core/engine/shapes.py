"""Rotated piece shapes shared by every engine, cached per (type, angle).

Every shape is in local coordinates: the reference point G of the piece sits at (0, 0),
so a pose is just (theta_deg, center).

The collision shape ("hull") is a CONSERVATIVE offset of the true piece:
    true piece grown by >= gap/2 + margin
Two hulls that do not overlap mean the true pieces are >= 1 mm apart. Hulls are
built from a simplified outline with mitre joins so NFPs stay small; the extra
growth covers the simplification error, and a mitre offset always contains the
round offset.
"""

import math
from dataclasses import dataclass

import numpy as np
from shapely import affinity
from shapely.geometry import Polygon

from ..constants import section
from ..preprocess import OFFSET_DISTANCE

_C = section("engine.shapes")
SCALE = _C["scale"]  # clipper integer units per mm
SIMPLIFY_TOL = _C["simplify_tol"]  # mm, Douglas-Peucker tolerance for the hull outline
HULL_MITRE_LIMIT = _C["hull_mitre_limit"]  # mitre joins contain the round offset with fewer vertices
CIRCLE_HULL_SIDES = _C["circle_hull_sides"]  # sides of the polygon that circumscribes a grown circle
BOUNDS_SAFETY = _C["bounds_safety"]  # mm kept away from the fabric edges


@dataclass
class OrientedShape:
    type_index: int
    theta_deg: float
    true_poly: Polygon  # exact piece (fine polygon for circles), local coordinates
    hull: Polygon  # conservative collision shape, local coordinates
    hull_int: np.ndarray  # hull vertices in clipper units, shape (m, 2), CCW
    bounds: tuple[float, float, float, float]  # bounds of the TRUE piece (circles: +-r)


def _buildHull(piece, simplify_tol):
    if piece.kind == "circle":
        radius = (piece.radius + OFFSET_DISTANCE) / math.cos(math.pi / CIRCLE_HULL_SIDES)
        angles = np.arange(CIRCLE_HULL_SIDES) * 2 * math.pi / CIRCLE_HULL_SIDES
        return Polygon(np.column_stack([radius * np.cos(angles), radius * np.sin(angles)]))
    outline = piece.poly.simplify(simplify_tol, preserve_topology=True) if simplify_tol > 0 else piece.poly
    grow = OFFSET_DISTANCE + simplify_tol
    hull = outline.buffer(grow, join_style="mitre", mitre_limit=HULL_MITRE_LIMIT)
    if hull.geom_type != "Polygon":  # should not happen for a simple polygon
        hull = hull.convex_hull
    return Polygon(hull.exterior)  # buffer of a hole-free polygon has no holes


def _toInt(polygon):
    coords = np.asarray(polygon.exterior.coords)[:-1]
    if not polygon.exterior.is_ccw:
        coords = coords[::-1]
    return np.rint(coords * SCALE).astype(np.int64)


class ShapeCache:
    """Lazily builds OrientedShape objects for one problem."""

    def __init__(self, problem, simplify_tol=SIMPLIFY_TOL):
        self.problem = problem
        self.simplify_tol = simplify_tol
        self._hulls = {}
        self._shapes = {}

    def get(self, type_index, theta_deg):
        piece = self.problem.types[type_index]
        if piece.kind == "circle":
            theta_deg = 0.0
        key = (type_index, round(theta_deg % 360.0, 9))
        shape = self._shapes.get(key)
        if shape is not None:
            return shape
        if type_index not in self._hulls:
            self._hulls[type_index] = _buildHull(piece, self.simplify_tol)
        hull = self._hulls[type_index]
        true_poly = piece.poly
        if piece.kind == "poly" and theta_deg:
            hull = affinity.rotate(hull, theta_deg, origin=(0, 0))
            true_poly = affinity.rotate(true_poly, theta_deg, origin=(0, 0))
        if piece.kind == "circle":
            r = piece.radius
            bounds = (-r, -r, r, r)
        else:
            bounds = true_poly.bounds
        shape = OrientedShape(type_index, key[1], true_poly, hull, _toInt(hull), bounds)
        self._shapes[key] = shape
        return shape
