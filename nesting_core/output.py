"""Build and write solution JSON from the ORIGINAL polygons (no chained transforms)."""

import json
import math

import numpy as np

from .constants import section

DECIMALS = section("run")["decimals"]  # organizer advises >= 9 decimals


def placePolygon(original, theta, translation):
    """Q = T + Rot(theta) @ (P - G), with G = vertex mean of the original polygon."""
    points = np.asarray(original, dtype=float)
    center = points.mean(axis=0)
    c = math.cos(theta)
    s = math.sin(theta)
    rotation = np.array([[c, -s], [s, c]])
    return (points - center) @ rotation.T + np.asarray(translation, dtype=float)


def polygonPlacement(set_id, piece_id, original, theta, translation):
    return {"set_id": int(set_id), "piece_id": piece_id, "vertices": placePolygon(original, theta, translation).tolist()}


def circlePlacement(set_id, piece_id, center):
    return {"set_id": int(set_id), "piece_id": piece_id, "center": [float(center[0]), float(center[1])]}


def _formatNumbers(value):
    """Round floats so JSON keeps a fixed number of decimals."""
    if isinstance(value, float):
        return round(value, DECIMALS)
    if isinstance(value, list):
        return [_formatNumbers(v) for v in value]
    if isinstance(value, dict):
        return {k: _formatNumbers(v) for k, v in value.items()}
    return value


def writeSolution(placements, path):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({"placements": _formatNumbers(placements)}, handle)
