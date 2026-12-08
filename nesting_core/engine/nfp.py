"""No-Fit Polygon engine (brief 03, section 3).

For a new piece B at angle theta:
    forbidden = union over placed A of NFP(A, B) = A_hull (+) (-B_hull)
    feasible  = IFP(B) - forbidden
Candidates are the vertices of the feasible region. All clipper work is in
integer units (shapes.SCALE per mm); the winner is re-checked with exact geometry.
"""

import time

import numpy as np
import pyclipper

from ..constants import section
from .shapes import BOUNDS_SAFETY, SCALE

_C = section("engine.nfp")
X_FLOOR_MARGIN = _C["floor_margin_mm"]  # mm; placed hulls this far before x_floor / y_floor are skipped
MAX_VERIFY = _C["max_verify"]  # candidates checked exactly per angle before giving up


class NfpCache:
    """NFP paths relative to the reference point of A, keyed by (type A, angle A, type B, angle B)."""

    def __init__(self):
        self._store = {}
        self.hits = 0
        self.misses = 0

    def get(self, shape_a, shape_b):
        key = (shape_a.type_index, shape_a.theta_deg, shape_b.type_index, shape_b.theta_deg)
        item = self._store.get(key)
        if item is not None:
            self.hits += 1
            return item
        self.misses += 1
        pattern = -shape_b.hull_int
        sweep = pyclipper.MinkowskiSum(pattern.tolist(), shape_a.hull_int.tolist(), True)
        # The sweep is only a band around A's boundary; add one copy of A to fill the core,
        # so only true holes (B fits inside a notch of A) stay open.
        core = (shape_a.hull_int + pattern[0]).tolist()
        pc = pyclipper.Pyclipper()
        pc.AddPaths(sweep, pyclipper.PT_SUBJECT, True)
        pc.AddPath(core, pyclipper.PT_CLIP, True)
        paths = pc.Execute(pyclipper.CT_UNION, pyclipper.PFT_NONZERO, pyclipper.PFT_NONZERO)
        paths = [np.asarray(p, dtype=np.int64) for p in paths if len(p) >= 3]
        allp = np.vstack(paths)
        bbox = (int(allp[:, 0].min()), int(allp[:, 1].min()), int(allp[:, 0].max()), int(allp[:, 1].max()))
        item = (paths, bbox)
        self._store[key] = item
        return item

    def __len__(self):
        return len(self._store)


def ifpRect(layout, shape):
    """Integer range of the reference point so the TRUE piece stays inside the fabric."""
    minx, miny, maxx, maxy = shape.bounds
    x0 = int(np.ceil((-minx + BOUNDS_SAFETY) * SCALE))
    y0 = int(np.ceil((-miny + BOUNDS_SAFETY) * SCALE))
    x1 = int(np.floor((layout.L - maxx - BOUNDS_SAFETY) * SCALE))
    y1 = int(np.floor((layout.W - maxy - BOUNDS_SAFETY) * SCALE))
    x0 = max(x0, int(np.ceil((layout.x_floor - minx) * SCALE)))
    y0 = max(y0, int(np.ceil((layout.y_floor - miny) * SCALE)))
    if x0 > x1 or y0 > y1:
        return None
    return x0, y0, x1, y1


class ForbiddenCache:
    """Union of NFPs of all placed pieces, per (type, angle) of the new piece, grown incrementally.

    Holds (number of placed pieces already merged, union paths). Cleared when pieces are removed.
    """

    def __init__(self):
        self._store = {}

    def clear(self):
        self._store.clear()

    def get(self, layout, shape):
        key = (shape.type_index, shape.theta_deg)
        done, union = self._store.get(key, (0, []))
        if done == len(layout.placed):
            return union
        clips = []
        skip_x = layout.x_floor - X_FLOOR_MARGIN
        skip_y = layout.y_floor - X_FLOOR_MARGIN
        for placed in layout.placed[done:]:
            hb = placed.hull.bounds
            if hb[2] < skip_x or hb[3] < skip_y:
                continue  # cannot reach a piece that must lie right of x_floor
            paths, _ = layout.nfp_cache.get(layout.shapes.get(placed.type_index, placed.theta_deg), shape)
            offset = np.array(placed.center_int, dtype=np.int64)
            clips.extend((p + offset).tolist() for p in paths)
        pc = pyclipper.Pyclipper()
        if union:
            pc.AddPaths(union, pyclipper.PT_SUBJECT, True)
            pc.AddPaths(clips, pyclipper.PT_CLIP, True)
        else:
            pc.AddPaths(clips, pyclipper.PT_SUBJECT, True)
        union = pc.Execute(pyclipper.CT_UNION, pyclipper.PFT_NONZERO, pyclipper.PFT_NONZERO)
        self._store[key] = (len(layout.placed), union)
        return union


def _feasibleVertices(layout, shape, rect):
    """Vertices (int, shape (k, 2)) of rect minus the forbidden region."""
    x0, y0, x1, y1 = rect
    subject = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
    union = layout.forbidden.get(layout, shape) if layout.placed else []
    if not union:
        return np.array(subject, dtype=np.int64)
    pc = pyclipper.Pyclipper()
    pc.AddPath(subject, pyclipper.PT_SUBJECT, True)
    pc.AddPaths(union, pyclipper.PT_CLIP, True)
    result = pc.Execute(pyclipper.CT_DIFFERENCE, pyclipper.PFT_NONZERO, pyclipper.PFT_NONZERO)
    if not result:
        return np.empty((0, 2), dtype=np.int64)
    return np.vstack([np.asarray(r, dtype=np.int64) for r in result])


def _bestInRect(layout, shape, rect, scorer):
    """Best exactly-valid candidate (score, center) inside rect for one oriented shape."""
    t0 = time.perf_counter()
    verts = _feasibleVertices(layout, shape, rect)
    layout.stats["clipper_s"] += time.perf_counter() - t0
    if len(verts) == 0:
        return None
    layout.stats["candidates"] += len(verts)
    pts = verts.astype(float) / SCALE
    scores = scorer(layout, shape, pts)
    for k in np.argsort(scores, kind="stable")[:MAX_VERIFY]:
        center = (float(pts[k, 0]), float(pts[k, 1]))
        if layout.surelyHits(shape, center):
            layout.stats["rejected"] += 1
            continue
        if layout.isFree(shape, center):
            return float(scores[k]), center
        layout.stats["rejected"] += 1
    return None


def findNfp(layout, type_index, angles, scorer, x_major=True):
    """Best (theta_deg, center) over all angles, or None when the piece does not fit anywhere."""
    shapes = []
    for theta in angles:
        shape = layout.shapes.get(type_index, theta)
        rect = ifpRect(layout, shape)
        if rect is not None:
            shapes.append((shape, rect))
    if not shapes:
        return None
    best = None
    for shape, rect in shapes:
        found = _bestInRect(layout, shape, rect, scorer)
        if found is not None and (best is None or found[0] < best[0]):
            best = (found[0], shape.theta_deg, found[1])
    if best is not None:
        return best[1], best[2]
    return None
