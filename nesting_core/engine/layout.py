"""Layout: placed pieces plus a one-piece-at-a-time placement API (brief 03, section 1).

layout = Layout(problem, engine="nfp")
placement = layout.place(type_index, set_id)      # commits on success, None if no room
layout.removeSet(set_id)                           # drop a partial set
records = layout.toPlacements()                    # output JSON records
"""

from dataclasses import dataclass

import numpy as np
import shapely
from shapely import affinity

from ..checker import GAP
from ..constants import section
from ..geometry import circleDistance, polygonCircleDistance
from ..preprocess import placementFromPose
from .bitmap import OccupancyGrid, corePoints
from .blf import findBlf
from .nfp import ForbiddenCache, NfpCache, findNfp
from .scoring import bottomLeft
from .shapes import SCALE, ShapeCache

_C = section("engine.layout")
COARSE_SIMPLIFY_TOL = _C["coarse_simplify_tol"]  # mm, coarse hulls of the multi-resolution search
TIGHTEN_REACH_MM = _C["tighten_reach_mm"]  # how far a coarse pose may slide left / down on exact geometry
TIGHTEN_TOL_MM = _C["tighten_tol_mm"]

CLEARANCE = _C["clearance"]  # mm kept above the gap in the exact check
BOUNDS_EPS = _C["bounds_eps"]  # mm tolerance on fabric bounds in the exact check


@dataclass
class Placement:
    type_index: int
    set_id: int
    theta_deg: float
    center: tuple[float, float]
    center_int: tuple[int, int]
    hull: object  # placed hull (shapely), world coordinates
    true_poly: object  # placed true piece (shapely), world coordinates
    true_xy: np.ndarray | None  # placed true vertices for polygons
    radius: float | None


class Layout:
    ENGINES = {"nfp": findNfp, "blf": findBlf}

    def __init__(self, problem, engine="nfp", shapes=None, nfp_cache=None, bitmap=False, multires=False):
        """bitmap: idea "lọc nhanh bitmap" (sure collisions rejected on a coarse grid first).
        multires: idea "đa phân giải" (search on coarser hulls, then tighten on the true shapes)."""
        self.problem = problem
        self.multires = multires
        if shapes is None and multires:
            shapes = ShapeCache(problem, simplify_tol=COARSE_SIMPLIFY_TOL)
        self.grid = OccupancyGrid(problem.L, problem.W) if bitmap else None
        self._cores = {}
        self.L = problem.L
        self.W = problem.W
        self.engine = engine
        self.shapes = shapes if shapes is not None else ShapeCache(problem)
        self.nfp_cache = nfp_cache if nfp_cache is not None else NfpCache()
        self.placed = []
        self.x_floor = 0.0  # new pieces must lie right of this x (mm); lets strategies fill only a tail strip
        self.y_floor = 0.0  # ... and above this y (mm); lets strategies fill only a top strip
        self.forbidden = ForbiddenCache()
        self._hull_bounds = np.empty((0, 4))
        self._true_bounds = np.empty((0, 4))
        self.stats = {"place_calls": 0, "clipper_s": 0.0, "candidates": 0, "rejected": 0}

    # ---------- queries ----------

    def coreOf(self, shape):
        key = (shape.type_index, shape.theta_deg)
        core = self._cores.get(key)
        if core is None:
            core = corePoints(shape.hull)
            self._cores[key] = core
        return core

    def surelyHits(self, shape, center):
        """Bitmap sieve: True only when a collision is certain (False means: check exactly)."""
        return self.grid is not None and bool(self.placed) and self.grid.surelyHits(self.coreOf(shape), center)

    def hullHits(self, shape, center):
        """True when the hull at center overlaps any placed hull."""
        if not self.placed:
            return False
        if self.surelyHits(shape, center):
            return True
        minx, miny, maxx, maxy = shape.hull.bounds
        b = self._hull_bounds
        mask = (b[:, 0] <= maxx + center[0]) & (b[:, 2] >= minx + center[0])
        mask &= (b[:, 1] <= maxy + center[1]) & (b[:, 3] >= miny + center[1])
        idx = np.flatnonzero(mask)
        if len(idx) == 0:
            return False
        hull = affinity.translate(shape.hull, center[0], center[1])
        others = [self.placed[i].hull for i in idx]
        return bool(shapely.intersects(hull, others).any())

    def isFree(self, shape, center):
        """Exact check with the TRUE shape: inside the fabric and >= GAP from every placed piece."""
        cx, cy = center
        minx, miny, maxx, maxy = shape.bounds
        if minx + cx < -BOUNDS_EPS or miny + cy < -BOUNDS_EPS:
            return False
        if maxx + cx > self.L + BOUNDS_EPS or maxy + cy > self.W + BOUNDS_EPS:
            return False
        if not self.placed:
            return True
        b = self._true_bounds
        reach = GAP + CLEARANCE
        mask = (b[:, 0] < maxx + cx + reach) & (b[:, 2] > minx + cx - reach)
        mask &= (b[:, 1] < maxy + cy + reach) & (b[:, 3] > miny + cy - reach)
        idx = np.flatnonzero(mask)
        if len(idx) == 0:
            return True
        piece = self.problem.types[shape.type_index]
        if piece.kind == "circle":
            for i in idx:
                other = self.placed[i]
                if other.radius is not None:
                    d = circleDistance(center, piece.radius, other.center, other.radius)
                else:
                    d = polygonCircleDistance(other.true_xy, center, piece.radius)
                if d < reach:
                    return False
            return True
        mine = affinity.translate(shape.true_poly, cx, cy)
        my_xy = None
        poly_others = []
        for i in idx:
            other = self.placed[i]
            if other.radius is not None:
                if my_xy is None:
                    my_xy = np.asarray(mine.exterior.coords)[:-1]
                if polygonCircleDistance(my_xy, other.center, other.radius) < reach:
                    return False
            else:
                poly_others.append(other.true_poly)
        if poly_others and float(shapely.distance(mine, poly_others).min()) < reach:
            return False
        return True

    # ---------- updates ----------

    def find(self, type_index, angles=None, scorer=bottomLeft, x_major=True):
        """Best (theta_deg, center) for one piece without committing it, or None."""
        if angles is None:
            angles = self.problem.types[type_index].candidate_angles_deg or [0.0, 90.0, 180.0, 270.0]
        return self.ENGINES[self.engine](self, type_index, angles, scorer, x_major)

    def add(self, type_index, set_id, theta_deg, center):
        shape = self.shapes.get(type_index, theta_deg)
        piece = self.problem.types[type_index]
        hull = affinity.translate(shape.hull, center[0], center[1])
        true_poly = affinity.translate(shape.true_poly, center[0], center[1])
        true_xy = None if piece.kind == "circle" else np.asarray(true_poly.exterior.coords)[:-1]
        center_int = (int(round(center[0] * SCALE)), int(round(center[1] * SCALE)))
        placement = Placement(
            type_index,
            set_id,
            shape.theta_deg,
            (float(center[0]), float(center[1])),
            center_int,
            hull,
            true_poly,
            true_xy,
            piece.radius if piece.kind == "circle" else None,
        )
        tb = np.array(shape.bounds) + np.array([center[0], center[1], center[0], center[1]])
        self.placed.append(placement)
        if self.grid is not None:
            self.grid.mark(hull)
        self._hull_bounds = np.vstack([self._hull_bounds, hull.bounds])
        self._true_bounds = np.vstack([self._true_bounds, tb])
        return placement

    def place(self, type_index, set_id, angles=None, scorer=bottomLeft, x_major=True):
        """Find and commit the best pose for one piece; None if it does not fit."""
        self.stats["place_calls"] += 1
        found = self.find(type_index, angles, scorer, x_major)
        if found is None:
            return None
        center = found[1]
        if self.multires:
            center = self.tighten(self.shapes.get(type_index, found[0]), center)
        return self.add(type_index, set_id, found[0], center)

    def tighten(self, shape, center):
        """Slide a pose found on coarse hulls down, then left, while the TRUE shape stays free
        (never past x_floor / y_floor)."""
        minx, miny = shape.bounds[0], shape.bounds[1]
        for dx, dy in ((0.0, -1.0), (-1.0, 0.0), (0.0, -1.0)):
            room = center[0] + minx - self.x_floor if dx else center[1] + miny - self.y_floor
            lo, hi = 0.0, min(TIGHTEN_REACH_MM, max(room, 0.0))
            if hi <= 0.0:
                continue
            if self.isFree(shape, (center[0] + dx * hi, center[1] + dy * hi)):
                lo = hi
            else:
                while hi - lo > TIGHTEN_TOL_MM:
                    mid = (lo + hi) / 2
                    if self.isFree(shape, (center[0] + dx * mid, center[1] + dy * mid)):
                        lo = mid
                    else:
                        hi = mid
            center = (center[0] + dx * lo, center[1] + dy * lo)
        return center

    def removeSet(self, set_id):
        keep = [i for i, p in enumerate(self.placed) if p.set_id != set_id]
        self.placed = [self.placed[i] for i in keep]
        self.forbidden.clear()
        if self.grid is not None:
            self.grid.clear()
            for p in self.placed:
                self.grid.mark(p.hull)
        self._hull_bounds = self._hull_bounds[keep].reshape(-1, 4)
        self._true_bounds = self._true_bounds[keep].reshape(-1, 4)

    # ---------- output ----------

    def toPlacements(self):
        """Output records computed from the original vertices."""
        return [placementFromPose(self.problem.types[p.type_index], p.set_id, p.theta_deg, p.center) for p in self.placed]

    def usedLength(self):
        return float(self._true_bounds[:, 2].max()) if self.placed else 0.0
