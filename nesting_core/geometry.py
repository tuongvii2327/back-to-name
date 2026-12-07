"""Exact vector geometry helpers for the checker (numpy only, IEEE double)."""

import numpy as np


def polygonArea(points):
    """Absolute shoelace area of a simple polygon given as (m, 2) array."""
    x = points[:, 0]
    y = points[:, 1]
    return abs(float(np.dot(x, np.roll(y, -1)) - np.dot(np.roll(x, -1), y))) / 2.0


def fitRigid(original, submitted):
    """Best rotation + translation from original to submitted (complex-number fit).

    Returns (fitted, max_deviation). Mirror or scaled copies give a large deviation.
    """
    p = original[:, 0] + 1j * original[:, 1]
    q = submitted[:, 0] + 1j * submitted[:, 1]
    p_mean = p.mean()
    q_mean = q.mean()
    s = np.sum(np.conj(p - p_mean) * (q - q_mean))
    rotation = s / abs(s) if abs(s) > 0 else 1.0 + 0j  # unit complex = Rot(theta)
    fitted_c = q_mean + rotation * (p - p_mean)
    fitted = np.column_stack([fitted_c.real, fitted_c.imag])
    max_deviation = float(np.max(np.abs(q - fitted_c)))
    return fitted, max_deviation


def _edges(points):
    """Return segment start points and end points of a closed polygon."""
    return points, np.roll(points, -1, axis=0)


def _pointSegmentDistance(points, seg_a, seg_b):
    """Distance from every point (n,2) to every segment (m,2)-(m,2) -> (n, m)."""
    d = seg_b - seg_a  # (m, 2)
    len_sq = np.einsum("ij,ij->i", d, d)  # (m,)
    len_sq = np.where(len_sq > 0, len_sq, 1.0)
    rel = points[:, None, :] - seg_a[None, :, :]  # (n, m, 2)
    t = np.clip(np.einsum("nmk,mk->nm", rel, d) / len_sq, 0.0, 1.0)
    closest = seg_a[None, :, :] + t[:, :, None] * d[None, :, :]
    diff = points[:, None, :] - closest
    return np.sqrt(np.einsum("nmk,nmk->nm", diff, diff))


def _cross(o, a, b):
    """2D cross product (a - o) x (b - o), broadcasting."""
    return (a[..., 0] - o[..., 0]) * (b[..., 1] - o[..., 1]) - (a[..., 1] - o[..., 1]) * (b[..., 0] - o[..., 0])


def _anySegmentsCross(a1, a2, b1, b2):
    """True if any segment of set A strictly crosses any segment of set B."""
    A1 = a1[:, None, :]
    A2 = a2[:, None, :]
    B1 = b1[None, :, :]
    B2 = b2[None, :, :]
    d1 = _cross(B1, B2, A1)
    d2 = _cross(B1, B2, A2)
    d3 = _cross(A1, A2, B1)
    d4 = _cross(A1, A2, B2)
    return bool(np.any((d1 * d2 < 0) & (d3 * d4 < 0)))


def pointInPolygon(point, polygon):
    """Ray casting; boundary points may go either way (callers handle distance 0)."""
    x, y = point
    xi = polygon[:, 0]
    yi = polygon[:, 1]
    xj = np.roll(xi, 1)
    yj = np.roll(yi, 1)
    crosses = (yi > y) != (yj > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        x_hit = (xj - xi) * (y - yi) / (yj - yi) + xi
    return bool(np.count_nonzero(crosses & (x < x_hit)) % 2 == 1)


def polygonDistance(poly_a, poly_b):
    """Minimum Euclidean distance between two polygons (0 if they overlap or nest)."""
    a1, a2 = _edges(poly_a)
    b1, b2 = _edges(poly_b)
    if _anySegmentsCross(a1, a2, b1, b2):
        return 0.0
    if pointInPolygon(poly_a[0], poly_b) or pointInPolygon(poly_b[0], poly_a):
        return 0.0
    d_ab = _pointSegmentDistance(poly_a, b1, b2).min()
    d_ba = _pointSegmentDistance(poly_b, a1, a2).min()
    return float(min(d_ab, d_ba))


def polygonCircleDistance(polygon, center, radius):
    """Distance from a true circle to a polygon (<= 0 means overlap)."""
    c = np.asarray(center, dtype=float)
    if pointInPolygon(c, polygon):
        return -radius
    a1, a2 = _edges(polygon)
    boundary = float(_pointSegmentDistance(c[None, :], a1, a2).min())
    return boundary - radius


def circleDistance(center_a, radius_a, center_b, radius_b):
    """Distance between two true circles (<= 0 means overlap)."""
    return float(np.hypot(center_a[0] - center_b[0], center_a[1] - center_b[1])) - radius_a - radius_b
