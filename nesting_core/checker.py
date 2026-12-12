"""Local checker that mirrors the organizer's checker.

Usage:
    report = check(input_json, output_json)
    python -m nesting_core.check input.json output.json
"""

import json
import math
from collections import Counter, defaultdict

import numpy as np

from .constants import section
from .geometry import (
    circleDistance,
    fitRigid,
    polygonArea,
    polygonCircleDistance,
    polygonDistance,
)

_C = section("checker")
EPS = _C["eps"]  # tolerance used by the organizer checker
GAP = _C["gap"]  # required cut gap between any two pieces (mm)


def _isNumber(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _isPoint(value):
    return isinstance(value, (list, tuple)) and len(value) == 2 and all(_isNumber(v) for v in value)


def _loadJson(source):
    """Accept a dict, a JSON string, or a file path."""
    if isinstance(source, dict):
        return source
    if isinstance(source, str) and source.lstrip().startswith("{"):
        return json.loads(source)
    with open(source, encoding="utf-8") as handle:
        return json.load(handle)


def _parseProblem(problem):
    """Build piece type table and set area from the input JSON."""
    length = float(problem["L"])
    width = float(problem["W"])
    piece_types = {}
    set_area = 0.0
    for item in problem["pieces"] if "pieces" in problem else problem["items"]:
        piece_id = str(item["id"])
        quantity = int(item["quantity"])
        if item.get("radius") is not None:
            radius = float(item["radius"])
            piece_types[piece_id] = {"kind": "circle", "radius": radius, "quantity": quantity}
            set_area += quantity * math.pi * radius * radius
        else:
            vertices = np.asarray(item["vertices"], dtype=float)
            piece_types[piece_id] = {"kind": "polygon", "vertices": vertices, "quantity": quantity}
            set_area += quantity * polygonArea(vertices)
    return length, width, piece_types, set_area


def _error(errors, kind, set_id, piece_index, detail, other_index=None):
    entry = {"type": kind, "set_id": set_id, "piece_index": piece_index, "detail": detail}
    if other_index is not None:
        entry["other_index"] = other_index
    errors.append(entry)


def _buildShapes(placements, piece_types, errors):
    """Validate format, fit rigid copies, return list of fitted shapes."""
    shapes = []
    for index, placement in enumerate(placements):
        if not isinstance(placement, dict):
            _error(errors, "format", None, index, "placement is not an object")
            continue
        set_id = placement.get("set_id")
        if not isinstance(set_id, int) or isinstance(set_id, bool):
            _error(errors, "format", set_id, index, "set_id must be an integer")
            continue
        piece_id = placement.get("piece_id")
        piece_type = piece_types.get(str(piece_id)) if piece_id is not None else None
        if piece_type is None:
            _error(errors, "format", set_id, index, f"unknown piece_id {piece_id!r}")
            continue
        piece_id = str(piece_id)

        if piece_type["kind"] == "circle":
            center = placement.get("center")
            if not _isPoint(center):
                _error(errors, "format", set_id, index, "circle needs center [x, y]")
                continue
            shapes.append(
                {
                    "index": index,
                    "set_id": set_id,
                    "piece_id": piece_id,
                    "kind": "circle",
                    "center": (float(center[0]), float(center[1])),
                    "radius": piece_type["radius"],
                }
            )
            continue

        vertices = placement.get("vertices")
        original = piece_type["vertices"]
        if not isinstance(vertices, list) or len(vertices) != len(original) or not all(_isPoint(v) for v in vertices):
            _error(errors, "format", set_id, index, f"polygon needs exactly {len(original)} vertices [x, y]")
            continue
        submitted = np.asarray(vertices, dtype=float)
        fitted, deviation = fitRigid(original, submitted)
        if deviation > EPS:
            _error(
                errors, "rigid", set_id, index, f"not a rotation+translation of the original (max deviation {deviation:.3e} mm)"
            )
            continue
        shapes.append({"index": index, "set_id": set_id, "piece_id": piece_id, "kind": "polygon", "vertices": fitted})
    return shapes


def _bbox(shape):
    if shape["kind"] == "circle":
        cx, cy = shape["center"]
        r = shape["radius"]
        return cx - r, cy - r, cx + r, cy + r
    v = shape["vertices"]
    return float(v[:, 0].min()), float(v[:, 1].min()), float(v[:, 0].max()), float(v[:, 1].max())


def _checkBounds(shapes, length, width, errors):
    for shape in shapes:
        x0, y0, x1, y1 = shape["bbox"]
        if x0 < -EPS or y0 < -EPS or x1 > length + EPS or y1 > width + EPS:
            _error(
                errors,
                "bounds",
                shape["set_id"],
                shape["index"],
                f"outside fabric: bbox [{x0:.9f}, {y0:.9f}, {x1:.9f}, {y1:.9f}]",
            )


def _pairDistance(a, b):
    if a["kind"] == "polygon" and b["kind"] == "polygon":
        return polygonDistance(a["vertices"], b["vertices"])
    if a["kind"] == "circle" and b["kind"] == "circle":
        return circleDistance(a["center"], a["radius"], b["center"], b["radius"])
    poly, circ = (a, b) if a["kind"] == "polygon" else (b, a)
    return polygonCircleDistance(poly["vertices"], circ["center"], circ["radius"])


PREFILTER_MARGIN = 1e-5  # pairs shapely puts this much beyond the gap skip the exact numpy distance


def _candidatePairs(order):
    """(i, j) index pairs of order whose bboxes grown by the gap overlap (sweep over x, numpy filter on y)."""
    box = np.array([s["bbox"] for s in order], dtype=float)
    ends = np.searchsorted(box[:, 0], box[:, 2] + GAP, side="right")
    left, right = [], []
    for i in range(len(order)):
        j0, j1 = i + 1, int(ends[i])
        if j1 <= j0:
            continue
        near = box[j0:j1]
        hits = np.nonzero((near[:, 1] <= box[i, 3] + GAP) & (near[:, 3] >= box[i, 1] - GAP))[0]
        left.append(np.full(len(hits), i))
        right.append(hits + j0)
    if not left:
        return np.zeros(0, dtype=int), np.zeros(0, dtype=int)
    return np.concatenate(left).astype(int), np.concatenate(right).astype(int)


def _checkGaps(shapes, errors):
    """Every pair closer than the gap. Shapely (GEOS) measures all candidate pairs at once; a pair it finds
    close to or below the gap is measured again with the exact numpy distance, which alone decides."""
    import shapely

    order = sorted(shapes, key=lambda s: s["bbox"][0])
    if len(order) < 2:
        return
    first_idx, second_idx = _candidatePairs(order)
    if len(first_idx) == 0:
        return
    geoms = [
        shapely.Point(*s["center"]).buffer(s["radius"], 64) if s["kind"] == "circle" else shapely.Polygon(s["vertices"])
        for s in order
    ]
    geoms = np.array(geoms, dtype=object)
    rough = shapely.distance(geoms[first_idx], geoms[second_idx])
    is_circle = np.array([s["kind"] == "circle" for s in order])
    # circles are approximated in shapely: always measure pairs with a circle exactly
    close = (rough < GAP + PREFILTER_MARGIN) | is_circle[first_idx] | is_circle[second_idx]
    for i, j in zip(first_idx[close], second_idx[close], strict=True):
        a, b = order[int(i)], order[int(j)]
        distance = _pairDistance(a, b)
        if distance < GAP - EPS:
            first, second = sorted((a, b), key=lambda s: s["index"])
            _error(
                errors,
                "gap",
                first["set_id"],
                first["index"],
                f"distance {distance:.9f} mm < {GAP} mm to piece {second['index']}",
                other_index=second["index"],
            )


def _checkSets(shapes, placements_count, piece_types, errors):
    """Every set_id must hold exactly the required quantity of every piece type."""
    required = Counter({pid: t["quantity"] for pid, t in piece_types.items() if t["quantity"] > 0})
    by_set = defaultdict(Counter)
    for shape in shapes:
        by_set[shape["set_id"]][shape["piece_id"]] += 1
    for set_id, counts in sorted(by_set.items()):
        if counts != required:
            missing = {k: required[k] - counts[k] for k in required if counts[k] < required[k]}
            extra = {k: counts[k] - required[k] for k in counts if counts[k] > required[k]}
            _error(errors, "incomplete_set", set_id, None, f"missing {missing}, extra {extra}")
    return len(by_set)


def check(input_json, output_json):
    """Return {"valid", "n", "WA", "utilization", "errors"} like the organizer checker."""
    problem = _loadJson(input_json)
    solution = _loadJson(output_json)
    length, width, piece_types, set_area = _parseProblem(problem)
    fabric_area = length * width
    errors = []

    placements = solution.get("placements") if isinstance(solution, dict) else None
    if not isinstance(placements, list):
        _error(errors, "format", None, None, "'placements' must be a list")
        placements = []

    shapes = _buildShapes(placements, piece_types, errors)
    for shape in shapes:
        shape["bbox"] = _bbox(shape)
    _checkBounds(shapes, length, width, errors)
    _checkGaps(shapes, errors)
    set_count = _checkSets(shapes, len(placements), piece_types, errors)

    valid = not errors
    n = set_count if valid else 0
    return {
        "valid": valid,
        "n": n,
        "WA": fabric_area - n * set_area,
        "utilization": n * set_area / fabric_area if fabric_area > 0 else 0.0,
        "set_area": set_area,
        "errors": errors,
    }
