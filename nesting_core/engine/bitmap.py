"""Idea "lọc nhanh bằng bitmap" (brief 03, section 6): a coarse grid that rejects poses that surely collide.

A cell is marked occupied only when the whole cell lies inside a placed collision hull
(cell centres tested against the hull shrunk by half the cell diagonal). Each oriented shape
keeps a few "core" points that lie inside its own hull. If any core point of a candidate pose
falls in an occupied cell, the two hulls overlap for sure -> reject without exact geometry.
The grid never says "free": a pose that passes still goes through the exact vector check.
"""

import math

import numpy as np
import shapely

from ..constants import section

_C = section("engine.bitmap")
CELL_MM = _C["cell_mm"]  # grid step
CORE_STEP_MM = _C["core_step_mm"]  # spacing of core points inside a hull


class OccupancyGrid:
    def __init__(self, length, width, cell=CELL_MM):
        self.cell = cell
        self.nx = int(math.ceil(length / cell)) + 1
        self.ny = int(math.ceil(width / cell)) + 1
        self.grid = np.zeros((self.ny, self.nx), dtype=bool)
        xs = (np.arange(self.nx) + 0.5) * cell
        ys = (np.arange(self.ny) + 0.5) * cell
        self._cx, self._cy = np.meshgrid(xs, ys)
        self.rejected = 0

    def clear(self):
        self.grid[:] = False

    def mark(self, hull):
        """Mark cells that lie completely inside the hull."""
        inner = hull.buffer(-self.cell * math.sqrt(0.5))
        if inner.is_empty:
            return
        minx, miny, maxx, maxy = inner.bounds
        i0, i1 = max(int(minx // self.cell), 0), min(int(maxx // self.cell) + 1, self.nx)
        j0, j1 = max(int(miny // self.cell), 0), min(int(maxy // self.cell) + 1, self.ny)
        if i0 >= i1 or j0 >= j1:
            return
        inside = shapely.contains_xy(inner, self._cx[j0:j1, i0:i1], self._cy[j0:j1, i0:i1])
        self.grid[j0:j1, i0:i1] |= inside

    def surelyHits(self, core, center):
        """True when a core point of the shape at center lies in an occupied cell."""
        if len(core) == 0:
            return False
        ix = np.floor((core[:, 0] + center[0]) / self.cell).astype(int)
        iy = np.floor((core[:, 1] + center[1]) / self.cell).astype(int)
        ok = (ix >= 0) & (ix < self.nx) & (iy >= 0) & (iy < self.ny)
        if ok.any() and self.grid[iy[ok], ix[ok]].any():
            self.rejected += 1
            return True
        return False


def corePoints(hull, step=CORE_STEP_MM):
    """Grid points (local coordinates) strictly inside the hull."""
    minx, miny, maxx, maxy = hull.bounds
    xs = np.arange(minx + step / 2, maxx, step)
    ys = np.arange(miny + step / 2, maxy, step)
    if len(xs) == 0 or len(ys) == 0:
        c = hull.representative_point()
        return np.array([[c.x, c.y]])
    gx, gy = np.meshgrid(xs, ys)
    inside = shapely.contains_xy(hull, gx, gy)
    pts = np.column_stack([gx[inside], gy[inside]])
    if len(pts) == 0:
        c = hull.representative_point()
        pts = np.array([[c.x, c.y]])
    return pts
