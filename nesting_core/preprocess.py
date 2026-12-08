"""Preprocessing: JSON input -> normalized shapes, offsets, features, n_max.

Reference point G of each polygon is the VERTEX MEAN of the original vertices,
the same point output.placePolygon rotates around, so a pose (theta, C) found on
the normalized shape maps straight to output vertices: Q = C + Rot(theta)(P - G).
"""

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from shapely import affinity
from shapely.geometry import Point, Polygon

from .checker import GAP
from .constants import section
from .output import circlePlacement, polygonPlacement

_C = section("preprocess")
OFFSET_MARGIN = _C["offset_margin"]  # extra buffer to cover chord error of the round buffer (mm)
OFFSET_DISTANCE = GAP / 2.0 + OFFSET_MARGIN
QUAD_SEGS = _C["quad_segs"]  # segments per quarter circle for buffers and circles
BASE_ANGLES_DEG = tuple(_C["base_angles_deg"])


@dataclass
class PieceType:
    id: str
    quantity: int
    kind: str  # "poly" or "circle"
    original: np.ndarray | None  # input vertices (m, 2), CCW, input coordinates
    poly: Polygon  # true shape moved so G sits at (0, 0); circles use a fine polygon for display only
    radius: float | None
    G: tuple[float, float]  # reference point in input coordinates
    area: float  # exact area (pi r^2 for circles)
    offset: Polygon  # poly grown by gap/2 + margin, for collision tests
    simple: Polygon | None = None
    candidate_angles_deg: list[float] = field(default_factory=list)
    features: dict = field(default_factory=dict)


@dataclass
class Problem:
    L: int
    W: int
    types: list[PieceType]
    A_set: float
    n_max: int

    @property
    def pieces_per_set(self):
        return sum(t.quantity for t in self.types)


def _shoelaceSigned(points):
    x = points[:, 0]
    y = points[:, 1]
    return float(np.dot(x, np.roll(y, -1)) - np.dot(np.roll(x, -1), y)) / 2.0


def _buildPolygonType(raw):
    points = np.asarray(raw["vertices"], dtype=float)
    if points.ndim != 2 or points.shape[1] != 2 or len(points) < 3:
        raise ValueError(f"piece {raw['id']}: bad vertices")
    if _shoelaceSigned(points) <= 0:
        raise ValueError(f"piece {raw['id']}: vertices are not counter-clockwise")
    g = points.mean(axis=0)
    shape = Polygon(points - g)
    if not shape.is_valid:
        raise ValueError(f"piece {raw['id']}: polygon is not simple")
    offset = shape.buffer(OFFSET_DISTANCE, quad_segs=QUAD_SEGS, join_style="round")
    return PieceType(
        id=str(raw["id"]),
        quantity=int(raw["quantity"]),
        kind="poly",
        original=points,
        poly=shape,
        radius=None,
        G=(float(g[0]), float(g[1])),
        area=float(shape.area),
        offset=offset,
    )


def _buildCircleType(raw):
    radius = float(raw["radius"])
    if radius <= 0:
        raise ValueError(f"piece {raw['id']}: radius must be positive")
    # Offset polygon must contain the true grown circle: scale up for chord error.
    n_seg = 4 * QUAD_SEGS
    grow = 1.0 / math.cos(math.pi / n_seg)
    return PieceType(
        id=str(raw["id"]),
        quantity=int(raw["quantity"]),
        kind="circle",
        original=None,
        poly=Point(0, 0).buffer(radius, quad_segs=QUAD_SEGS),
        radius=radius,
        G=(0.0, 0.0),
        area=math.pi * radius * radius,
        offset=Point(0, 0).buffer((radius + OFFSET_DISTANCE) * grow, quad_segs=QUAD_SEGS),
    )


def candidateAngles(piece):
    """Angles (deg) worth trying first: 4 base angles, longest edge on x, min rotated rect sides."""
    if piece.kind == "circle":
        return [0.0]
    angles = list(BASE_ANGLES_DEG)
    f = piece.features
    for base in (-f["longest_edge_angle"], -f["mrr_angle"]):
        for k in range(4):
            angles.append(base + 90.0 * k)
    result = []
    for a in angles:
        a = round(a % 360.0, 6) % 360.0
        if all(min(abs(a - b), 360.0 - abs(a - b)) > 1e-3 for b in result):
            result.append(a)
    return result


def _polygonFeatures(piece):
    shape = piece.poly
    hull_area = shape.convex_hull.area
    mrr = np.asarray(shape.minimum_rotated_rectangle.exterior.coords)[:4]
    e1 = mrr[1] - mrr[0]
    e2 = mrr[2] - mrr[1]
    len1 = float(np.hypot(*e1))
    len2 = float(np.hypot(*e2))
    long_edge = e1 if len1 >= len2 else e2
    pts = np.asarray(shape.exterior.coords)[:-1]
    edges = np.roll(pts, -1, axis=0) - pts
    lengths = np.hypot(edges[:, 0], edges[:, 1])
    k = int(np.argmax(lengths))
    return {
        "perimeter": float(shape.length),
        "concavity": float((hull_area - shape.area) / hull_area) if hull_area > 0 else 0.0,
        "mrr_w": max(len1, len2),
        "mrr_h": min(len1, len2),
        "mrr_ratio": max(len1, len2) / max(min(len1, len2), 1e-12),
        "mrr_angle": math.degrees(math.atan2(long_edge[1], long_edge[0])) % 180.0,
        "longest_edge_len": float(lengths[k]),
        "longest_edge_angle": math.degrees(math.atan2(edges[k, 1], edges[k, 0])) % 360.0,
        "max_radius": float(np.hypot(pts[:, 0], pts[:, 1]).max()),
        "n_vertices": len(pts),
    }


def _circleFeatures(piece):
    r = piece.radius
    return {
        "perimeter": 2 * math.pi * r,
        "concavity": 0.0,
        "mrr_w": 2 * r,
        "mrr_h": 2 * r,
        "mrr_ratio": 1.0,
        "mrr_angle": 0.0,
        "longest_edge_len": 0.0,
        "longest_edge_angle": 0.0,
        "max_radius": r,
        "n_vertices": 0,
    }


def extractFeatures(problem):
    """Fill piece.features and piece.candidate_angles_deg; return one dict row per piece type.

    The single feature function shared by training and solving.
    """
    order = sorted(range(len(problem.types)), key=lambda i: -problem.types[i].area)
    rank = {idx: r for r, idx in enumerate(order)}
    rows = []
    for i, piece in enumerate(problem.types):
        f = _circleFeatures(piece) if piece.kind == "circle" else _polygonFeatures(piece)
        f.update(
            {
                "kind": piece.kind,
                "area": piece.area,
                "quantity": piece.quantity,
                "area_share": piece.area * piece.quantity / problem.A_set,
                "rank_by_area": rank[i],
            }
        )
        piece.features = f
        piece.candidate_angles_deg = candidateAngles(piece)
        rows.append({"piece_id": piece.id, **f})
    return rows


def loadProblem(source, with_features=True):
    """Read a problem from a path, JSON string or dict."""
    if isinstance(source, dict):
        data = source
    elif isinstance(source, Path) or (isinstance(source, str) and not source.lstrip().startswith("{")):
        data = json.loads(Path(source).read_text(encoding="utf-8"))
    else:
        data = json.loads(source)
    types = []
    for raw in data["pieces"]:
        types.append(_buildCircleType(raw) if "radius" in raw and raw["radius"] is not None else _buildPolygonType(raw))
    length = int(data["L"])
    width = int(data["W"])
    a_set = sum(t.quantity * t.area for t in types)
    problem = Problem(L=length, W=width, types=types, A_set=a_set, n_max=int(length * width // a_set))
    if with_features:
        extractFeatures(problem)
    return problem


def placedShape(piece, theta_deg, center, use_offset=False):
    """Shapely shape of a piece rotated by theta_deg about G and moved so G lands on center."""
    shape = piece.offset if use_offset else piece.poly
    if piece.kind == "poly" and theta_deg:
        shape = affinity.rotate(shape, theta_deg, origin=(0, 0))
    return affinity.translate(shape, center[0], center[1])


def placementFromPose(piece, set_id, theta_deg, center):
    """Output record computed from the ORIGINAL vertices (never from transformed copies)."""
    if piece.kind == "circle":
        return circlePlacement(set_id, piece.id, center)
    return polygonPlacement(set_id, piece.id, piece.original, math.radians(theta_deg), center)
