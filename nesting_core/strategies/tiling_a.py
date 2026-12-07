"""Strategy A: tile one compact cluster over the fabric (brief 04, sections 4-6).

1. Build a cluster: one whole set placed by the NFP engine with a "smallest bounding box" scorer.
2. Lattice: a = (0, dy) stacks clusters in a column; b = (dx, f*dy) moves to the next column.
   dy and dx are the smallest shifts where the cluster's collision hulls do not overlap
   (scan + bisection with shapely), so every copy keeps the 1 mm gap.
3. Copies whose true bounding box lies inside the fabric are added as whole sets.

Ideas (options):
    rot180   pair the cluster with a copy turned 180 deg and tile the pair (idea "xoay 180 xen kẽ")
    stagger  try column shifts f in (0, 1/4, 1/2, 3/4) of dy (idea "lệch hàng")
    turn90   also try the cluster turned by 90 deg
    optimizer  "none" (default), "sa" or "ga": search piece order / angles of the cluster
               for opt_frac of the time (brief 05)
The best lattice over all tried variants is kept (most sets, then least used length).
"""

import math
import time
from dataclasses import dataclass

import numpy as np
import shapely
from shapely import affinity

from ..engine import Layout
from .common import pieceOrder

STRATEGY_NAME = "tiling_a"
STRATEGY_VERSION = "002"  # bump when the results of this strategy change

SCAN_STEP = 4.0  # mm, coarse step when searching the smallest free shift
BISECT_TOL = 0.02  # mm, final precision of a shift (always on the free side)
EDGE_MARGIN = 1e-4  # mm kept from the fabric edges when placing copies
STAGGER_FRACS = (0.0, 0.25, 0.5, 0.75)
PAIR_OFFSET_STEPS = 12  # vertical offsets tried when pairing a cluster with its 180 deg copy


@dataclass
class Cluster:
    poses: list  # (type_index, theta_deg, (x, y)) with the true bounding box starting at (0, 0)
    sets: int  # whole sets inside the cluster
    width: float
    height: float
    hull: object  # union of collision hulls (shapely), same frame as poses


def _clusterFrom(shapes, poses, sets):
    hulls = []
    bounds = []
    for t, theta, (x, y) in poses:
        shape = shapes.get(t, theta)
        hulls.append(affinity.translate(shape.hull, x, y))
        b = shape.bounds
        bounds.append((b[0] + x, b[1] + y, b[2] + x, b[3] + y))
    b = np.array(bounds)
    x0, y0 = b[:, 0].min(), b[:, 1].min()
    poses = [(t, theta, (x - x0, y - y0)) for t, theta, (x, y) in poses]
    hull = affinity.translate(shapely.MultiPolygon(hulls), -x0, -y0)
    shapely.prepare(hull)
    return Cluster(poses, sets, float(b[:, 2].max() - x0), float(b[:, 3].max() - y0), hull)


def bboxScorer(layout, shape, pts):
    """Area of the cluster's bounding box after adding the piece at each candidate."""
    if not layout.placed:
        return pts[:, 0] + 1e-9 * pts[:, 1]
    tb = layout._true_bounds
    minx, miny, maxx, maxy = shape.bounds
    x0 = np.minimum(tb[:, 0].min(), pts[:, 0] + minx)
    y0 = np.minimum(tb[:, 1].min(), pts[:, 1] + miny)
    x1 = np.maximum(tb[:, 2].max(), pts[:, 0] + maxx)
    y1 = np.maximum(tb[:, 3].max(), pts[:, 1] + maxy)
    return (x1 - x0) * (y1 - y0) + 1e-6 * (pts[:, 0] + pts[:, 1])


def buildCluster(problem, sequence, angles=None, shapes=None, nfp_cache=None):
    """One set packed into a small bounding box; None if it does not fit the fabric."""
    layout = Layout(problem, engine="nfp", shapes=shapes, nfp_cache=nfp_cache)
    for t in sequence:
        piece_angles = angles.get(t) if angles else None
        if layout.place(t, 0, angles=piece_angles, scorer=bboxScorer) is None:
            return None
    poses = [(p.type_index, p.theta_deg, p.center) for p in layout.placed]
    return _clusterFrom(layout.shapes, poses, 1), layout.shapes


def turnCluster(shapes, cluster, degrees):
    t = math.radians(degrees)
    c, s = math.cos(t), math.sin(t)
    poses = [(k, (theta + degrees) % 360.0, (c * x - s * y, s * x + c * y)) for k, theta, (x, y) in cluster.poses]
    return _clusterFrom(shapes, poses, cluster.sets)


def _hits(a, b, dx, dy):
    return bool(shapely.intersects(a.hull, affinity.translate(b.hull, dx, dy)))


def smallestShift(collides, upper):
    """Smallest s in [0, upper] with collides(s) False, searched down from upper (free) in steps."""
    s = upper
    while s - SCAN_STEP > 0 and not collides(s - SCAN_STEP):
        s -= SCAN_STEP
    lo = max(s - SCAN_STEP, 0.0)  # colliding (or 0)
    if lo == 0.0 and not collides(0.0):
        return 0.0
    hi = s  # free
    while hi - lo > BISECT_TOL:
        mid = (lo + hi) / 2
        if collides(mid):
            lo = mid
        else:
            hi = mid
    return hi


def pairWith180(shapes, cluster):
    """Cluster + its 180 deg copy placed right of it, at the vertical offset giving the smallest box."""
    turned = turnCluster(shapes, cluster, 180.0)
    best = None
    h = cluster.height
    for k in range(-PAIR_OFFSET_STEPS // 2, PAIR_OFFSET_STEPS // 2 + 1):
        oy = k * h / PAIR_OFFSET_STEPS
        dx = smallestShift(lambda s, oy=oy: _hits(cluster, turned, s, oy), cluster.width + 2.0)
        width = max(cluster.width, dx + turned.width)
        height = max(h, oy + turned.height) - min(0.0, oy)
        if height > 0 and (best is None or width * height < best[0]):
            best = (width * height, dx, oy)
    _, dx, oy = best
    poses = cluster.poses + [(t, theta, (x + dx, y + oy)) for t, theta, (x, y) in turned.poses]
    return _clusterFrom(shapes, poses, cluster.sets * 2)


@dataclass
class Tiling:
    cluster: Cluster
    dx: float
    dy: float
    shift: float  # vertical shift between neighbouring columns
    origins: list  # (x, y) of each copy
    sets: int
    used_length: float


def latticeFor(cluster, L, W, frac):
    """Lattice with column step (dx, frac*dy); None if one cluster does not fit."""
    if cluster.width > L - 2 * EDGE_MARGIN or cluster.height > W - 2 * EDGE_MARGIN:
        return None
    dy = smallestShift(lambda s: _hits(cluster, cluster, 0.0, s), cluster.height + 2.0)
    shift = frac * dy

    def columnHits(s):
        for k in range(-2, 3):
            if _hits(cluster, cluster, s, shift + k * dy):
                return True
        return False

    dx = smallestShift(columnHits, cluster.width + 2.0)
    origins = []
    i = 0
    while EDGE_MARGIN + i * dx + cluster.width <= L - EDGE_MARGIN:
        y = (i * shift) % dy if dy > 0 else 0.0
        # the column may also start one step lower if that copy is still inside the fabric
        while y - dy >= 0:
            y -= dy
        while EDGE_MARGIN + y + cluster.height <= W - EDGE_MARGIN:
            origins.append((EDGE_MARGIN + i * dx, EDGE_MARGIN + y))
            y += dy
        i += 1
    if not origins:
        return None
    used = max(x for x, _ in origins) + cluster.width
    return Tiling(cluster, dx, dy, shift, origins, len(origins) * cluster.sets, used)


def bestTiling(problem, sequence, angles=None, rot180=True, stagger=True, turn90=True, shapes=None, nfp_cache=None):
    """Best Tiling over the enabled variants, or None."""
    built = buildCluster(problem, sequence, angles, shapes, nfp_cache)
    if built is None:
        return None
    base, shapes = built
    clusters = [base]
    if turn90:
        clusters.append(turnCluster(shapes, base, 90.0))
    if rot180:
        clusters += [pairWith180(shapes, c) for c in list(clusters)]
    fracs = STAGGER_FRACS if stagger else (0.0,)
    best = None
    for cluster in clusters:
        for frac in fracs:
            tiling = latticeFor(cluster, problem.L, problem.W, frac)
            if tiling is None:
                continue
            if best is None or (tiling.sets, -tiling.used_length) > (best.sets, -best.used_length):
                best = tiling
    return best


def layoutFromTiling(problem, tiling, shapes=None, nfp_cache=None, engine="nfp"):
    """Layout with every copy of the tiling added as whole sets (exact check per piece)."""
    layout = Layout(problem, engine=engine, shapes=shapes, nfp_cache=nfp_cache)
    per = len(tiling.cluster.poses) // tiling.cluster.sets
    set_id = 0
    for ox, oy in tiling.origins:
        for k in range(tiling.cluster.sets):
            ok = True
            for t, theta, (x, y) in tiling.cluster.poses[k * per : (k + 1) * per]:
                center = (x + ox, y + oy)
                shape = layout.shapes.get(t, theta)
                if not layout.isFree(shape, center):
                    ok = False
                    break
                layout.add(t, set_id, theta, center)
            if ok:
                set_id += 1
            else:
                layout.removeSet(set_id)
    return layout


def planTiling(problem, deadline, rot180=True, stagger=True, turn90=True, order=None, angles=None, optimizer="none", seed=0):
    """Best tiling: from the default order, or improved by an optimizer ("sa"/"ga") until the deadline.

    Returns (tiling or None, shapes, nfp_cache).
    """
    if optimizer and optimizer != "none":
        from ..optimize import OPTIMIZERS, ClusterProblem, Genome

        cp = ClusterProblem(problem, rot180=rot180, stagger=stagger, turn90=turn90, seed=seed)
        start = None
        if order is not None:  # idea "khởi tạo bằng AI": start from a given (e.g. model) order
            start = Genome(tuple(order), tuple(-1 for _ in problem.types))
        if optimizer == "ga":
            _, _, tiling = OPTIMIZERS["ga"](cp, deadline, seeds=[start] if start else None)
        else:
            _, _, tiling = OPTIMIZERS[optimizer](cp, deadline, start=start)
        return tiling, cp.shapes, cp.nfp_cache
    base = Layout(problem)
    tiling = bestTiling(problem, pieceOrder(problem, order), angles, rot180, stagger, turn90, base.shapes, base.nfp_cache)
    return tiling, base.shapes, base.nfp_cache


def solve(
    problem, deadline, rot180=True, stagger=True, turn90=True, order=None, angles=None, optimizer="none", opt_frac=0.85, seed=0
):
    t0 = time.perf_counter()
    opt_deadline = t0 + opt_frac * (deadline - t0)
    tiling, shapes, nfp_cache = planTiling(problem, opt_deadline, rot180, stagger, turn90, order, angles, optimizer, seed)
    if tiling is None:
        return Layout(problem, shapes=shapes, nfp_cache=nfp_cache)
    return layoutFromTiling(problem, tiling, shapes, nfp_cache)
