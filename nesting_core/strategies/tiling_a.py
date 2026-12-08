"""Strategy A: tile one compact cluster over the fabric (brief 04, sections 4-6).

1. Build a cluster: one whole set placed by the NFP engine with a "smallest bounding box" scorer.
2. Lattice from the NFP of the cluster with itself (union of member NFPs): dx = smallest step
   along a row, dy = smallest step to the next row (shifted by f*dx), read off the NFP boundary,
   so every copy keeps the 1 mm gap.
3. Copies whose true bounding box lies inside the fabric are added as whole sets.

Ideas (options):
    rot180   pair the cluster with a copy turned 180 deg and tile the pair (idea "xoay 180 xen kẽ")
    stagger  next row shifted by f*dx, f in (0, 1/4, 1/2, 3/4); keep the f with the smallest dy (idea "lệch hàng")
    pairs    build the cluster from pre-paired pieces (idea "tiền ghép cặp")
    hug      build the cluster with box area minus a contact bonus (idea "ôm sát")
    bitmap, multires  engine ideas used while building the cluster
    turn90   also try the cluster turned by 90 deg
    optimizer  "none" (default), "sa" or "ga": search piece order / angles of the cluster
               for opt_frac of the time (brief 05)
The best lattice over all tried variants is kept (most sets, then least used length).
"""

import math
import time
from dataclasses import dataclass

import numpy as np
import pyclipper
import shapely
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon

from ..constants import section
from ..engine import Layout
from ..engine.scoring import HugScorer
from ..engine.shapes import SCALE
from .common import pieceOrder

_HUG = HugScorer(dead_weight=0.0)

STRATEGY_NAME = "tiling_a"
STRATEGY_VERSION = "003"  # bump when the results of this strategy change

_C = section("strategy.tiling_a")
SHIFT_MARGIN = _C["shift_margin"]  # mm added to every shift read off the NFP boundary (touching hulls are allowed)
EDGE_MARGIN = _C["edge_margin"]  # mm kept from the fabric edges when placing copies
STAGGER_FRACS = tuple(_C["stagger_fracs"])
CLUSTER_HUG_WEIGHT = _C["cluster_hug_weight"]  # contact bonus, in units of the cluster box size
CLUSTER_HUG_TOP_K = _C["cluster_hug_top_k"]
PAIR_OFFSET_STEPS = _C["pair_offset_steps"]  # vertical offsets tried when pairing a cluster with its 180 deg copy
TURN90 = _C["turn90"]  # also try the cluster turned by 90 deg
OPT_FRAC = _C["opt_frac"]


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


def hugBboxScorer(layout, shape, pts):
    """Idea "ôm sát" for clusters: bounding-box area minus a bonus for outline in contact."""
    scores = bboxScorer(layout, shape, pts)
    if len(pts) == 0 or not layout.placed:
        return scores
    best = np.argsort(scores, kind="stable")[:CLUSTER_HUG_TOP_K]
    scale = max(float(np.sqrt(max(scores[best].min(), 1.0))), 1.0)  # mm, size of the current box
    for k in best:
        scores[k] -= CLUSTER_HUG_WEIGHT * scale * _HUG.contact(layout, shape, pts[k])
    return scores


def _placePair(layout, pair, set_id, scorer, angles=None):
    """Idea "tiền ghép cặp": place a, then b at its paired pose when free (else normally)."""
    from ..pairing import expandPose

    placed_a = layout.place(pair.type_a, set_id, angles=angles.get(pair.type_a) if angles else None, scorer=scorer)
    if placed_a is None:
        return False
    (_, _, _), (tb, theta_b, center_b) = expandPose(pair, placed_a.theta_deg, placed_a.center)
    shape_b = layout.shapes.get(tb, theta_b)
    if layout.isFree(shape_b, center_b) and not layout.hullHits(shape_b, center_b):
        layout.add(tb, set_id, theta_b, center_b)
        return True
    return layout.place(tb, set_id, angles=angles.get(tb) if angles else None, scorer=scorer) is not None


def buildCluster(
    problem, sequence, angles=None, shapes=None, nfp_cache=None, pairs=False, hug=False, layout_opts=None, pair_scores=None
):
    """One set packed into a small bounding box: (Cluster, shapes, nfp_cache), or None if it does not fit."""
    layout = Layout(problem, shapes=shapes, nfp_cache=nfp_cache, **({"engine": "nfp"} | (layout_opts or {})))
    scorer = hugBboxScorer if hug else bboxScorer
    plan = [("single", t) for t in sequence]
    if pairs:
        from ..pairing import findPairs, planPairs

        chosen, _ = planPairs(
            problem, findPairs(problem, shapes=layout.shapes, nfp_cache=layout.nfp_cache, pair_scores=pair_scores)
        )
        rest = list(sequence)
        plan = []
        for pair in chosen:
            rest.remove(pair.type_a)
            rest.remove(pair.type_b)
            plan.append(("pair", pair))
        plan += [("single", t) for t in rest]
        plan.sort(key=lambda it: -problem.types[it[1].type_a if it[0] == "pair" else it[1]].area)
    for kind, item in plan:
        if kind == "pair":
            if not _placePair(layout, item, 0, scorer, angles):
                return None
        elif layout.place(item, 0, angles=angles.get(item) if angles else None, scorer=scorer) is None:
            return None
    poses = [(p.type_index, p.theta_deg, p.center) for p in layout.placed]
    return _clusterFrom(layout.shapes, poses, 1), layout.shapes, layout.nfp_cache


def turnCluster(shapes, cluster, degrees):
    t = math.radians(degrees)
    c, s = math.cos(t), math.sin(t)
    poses = [(k, (theta + degrees) % 360.0, (c * x - s * y, s * x + c * y)) for k, theta, (x, y) in cluster.poses]
    return _clusterFrom(shapes, poses, cluster.sets)


def clusterNfp(shapes, nfp_cache, a, b):
    """Translations t where cluster b (moved by t) overlaps cluster a: union of member NFPs (brief 04, section 4)."""
    paths = []
    for ta, tha, (xa, ya) in a.poses:
        sa = shapes.get(ta, tha)
        for tb, thb, (xb, yb) in b.poses:
            sb = shapes.get(tb, thb)
            member_paths, _ = nfp_cache.get(sa, sb)
            off = np.array([round((xa - xb) * SCALE), round((ya - yb) * SCALE)], dtype=np.int64)
            paths.extend((pp + off).tolist() for pp in member_paths)
    pc = pyclipper.Pyclipper()
    pc.AddPaths(paths, pyclipper.PT_SUBJECT, True)
    tree = pc.Execute2(pyclipper.CT_UNION, pyclipper.PFT_NONZERO, pyclipper.PFT_NONZERO)
    polys = []

    def walk(node):
        for child in node.Childs:  # outer rings; their children are holes
            shell = np.asarray(child.Contour, dtype=float) / SCALE
            holes = [np.asarray(h.Contour, dtype=float) / SCALE for h in child.Childs]
            polys.append(Polygon(shell, holes))
            for h in child.Childs:
                walk(h)

    walk(tree)
    geom = shapely.union_all(polys)
    shapely.prepare(geom)
    return geom


def freeIntervals(forbid, origin, direction, length):
    """Sorted (s0, s1) along origin + s*direction, s in [0, length], lying outside the forbidden region."""
    ox, oy = origin
    dx, dy = direction
    line = LineString([(ox, oy), (ox + dx * length, oy + dy * length)])
    free = line.difference(forbid)
    out = []
    for seg in getattr(free, "geoms", [free]):
        if seg.is_empty or seg.length <= 0:
            continue
        cs = np.asarray(seg.coords)
        proj = (cs[:, 0] - ox) * dx + (cs[:, 1] - oy) * dy
        out.append((float(proj.min()) + SHIFT_MARGIN, float(proj.max())))
    return sorted(i for i in out if i[1] >= i[0])


def _intersect(a, b):
    out = []
    for a0, a1 in a:
        for b0, b1 in b:
            lo, hi = max(a0, b0), min(a1, b1)
            if lo <= hi:
                out.append((lo, hi))
    return sorted(out)


def _isFree(forbid, x, y):
    return not forbid.contains(Point(x, y))


def pairWith180(shapes, nfp_cache, cluster):
    """Cluster + its 180 deg copy placed right of it (NFP), at the vertical offset giving the smallest box."""
    turned = turnCluster(shapes, cluster, 180.0)
    forbid = clusterNfp(shapes, nfp_cache, cluster, turned)
    best = None
    h = cluster.height
    for k in range(-PAIR_OFFSET_STEPS // 2, PAIR_OFFSET_STEPS // 2 + 1):
        oy = k * h / PAIR_OFFSET_STEPS
        free = [iv for iv in freeIntervals(forbid, (0.0, oy), (1.0, 0.0), 2 * cluster.width + 10) if iv[1] > 0]
        if not free:
            continue
        dx = max(free[0][0], 0.0)
        width = max(cluster.width, dx + turned.width)
        height = max(h, oy + turned.height) - min(0.0, oy)
        if best is None or width * height < best[0]:
            best = (width * height, dx, oy)
    if best is None:
        return None
    _, dx, oy = best
    poses = cluster.poses + [(t, theta, (x + dx, y + oy)) for t, theta, (x, y) in turned.poses]
    return _clusterFrom(shapes, poses, cluster.sets * 2)


@dataclass
class Tiling:
    cluster: Cluster
    dx: float  # step inside a row
    dy: float  # step between rows
    shift: float  # horizontal offset of each next row (idea "lệch hàng")
    origins: list  # (x, y) of each copy
    sets: int
    used_length: float


def _rowStep(forbid, width):
    """Smallest dx > 0 with every multiple k*dx (k = 1..K) outside the cluster NFP."""
    reach = 4 * width + 10
    for s0, s1 in freeIntervals(forbid, (0.0, 0.0), (1.0, 0.0), reach):
        s = max(s0, 1e-3)
        if s > s1:
            continue
        kmax = int(width // s) + 2
        if all(_isFree(forbid, k * s, 0.0) for k in range(2, kmax + 1)):
            return s
    return width + 2.0


def _rowGap(forbid, dx, shift, height, width):
    """Smallest dy > 0 so the next row (moved by shift) and the rows after it stay clear of this row."""
    span = int(width // dx) + 2
    free = None
    for k in range(-span, span + 1):
        iv = freeIntervals(forbid, (shift + k * dx, 0.0), (0.0, 1.0), 2 * height + 10)
        free = iv if free is None else _intersect(free, iv)
        if not free:
            return height + 2.0
    for s0, s1 in free:
        s = max(s0, 1e-3)
        if s > s1:
            continue
        # rows m = 2, 3, ... up must also be clear while m * dy is below the cluster height
        rows_up = range(2, int((height + 2.0) // s) + 2)
        if all(_isFree(forbid, m * shift + k * dx, m * s) for m in rows_up for k in range(-span - m, span + 1)):
            return s
    return height + 2.0


def latticeFor(shapes, nfp_cache, cluster, L, W, fracs):
    """Rows of clusters (step dx); each next row shifted by f*dx, f in fracs, keeping the f with the smallest dy
    (plan, idea "lệch hàng"). None if one cluster does not fit."""
    if cluster.width > L - 2 * EDGE_MARGIN or cluster.height > W - 2 * EDGE_MARGIN:
        return None
    forbid = clusterNfp(shapes, nfp_cache, cluster, cluster)
    dx = _rowStep(forbid, cluster.width)
    best = None
    for f in fracs:
        dy = _rowGap(forbid, dx, f * dx, cluster.height, cluster.width)
        if best is None or dy < best[0] - 1e-9:
            best = (dy, f * dx)
    dy, shift = best
    origins = []
    j = 0
    while EDGE_MARGIN + j * dy + cluster.height <= W - EDGE_MARGIN:
        x = (j * shift) % dx if dx > 0 else 0.0
        while EDGE_MARGIN + x + cluster.width <= L - EDGE_MARGIN:
            origins.append((EDGE_MARGIN + x, EDGE_MARGIN + j * dy))
            x += dx
        j += 1
    if not origins:
        return None
    used = max(x for x, _ in origins) + cluster.width
    return Tiling(cluster, dx, dy, shift, origins, len(origins) * cluster.sets, used)


def bestTiling(
    problem,
    sequence,
    angles=None,
    rot180=True,
    stagger=True,
    turn90=TURN90,
    shapes=None,
    nfp_cache=None,
    pairs=False,
    hug=False,
    layout_opts=None,
    pair_scores=None,
):
    """Best Tiling over the enabled variants, or None."""
    built = buildCluster(problem, sequence, angles, shapes, nfp_cache, pairs, hug, layout_opts, pair_scores)
    if built is None:
        return None
    base, shapes, nfp_cache = built
    clusters = [base]
    if turn90:
        clusters.append(turnCluster(shapes, base, 90.0))
    if rot180:
        clusters += [c for c in (pairWith180(shapes, nfp_cache, c) for c in list(clusters)) if c is not None]
    fracs = STAGGER_FRACS if stagger else (0.0,)
    best = None
    for cluster in clusters:
        tiling = latticeFor(shapes, nfp_cache, cluster, problem.L, problem.W, fracs)
        if tiling is None:
            continue
        if best is None or (tiling.sets, -tiling.used_length) > (best.sets, -best.used_length):
            best = tiling
    return best


def layoutFromTiling(problem, tiling, shapes=None, nfp_cache=None, engine="nfp", layout_opts=None):
    """Layout with every copy of the tiling added as whole sets (exact check per piece)."""
    layout = Layout(problem, shapes=shapes, nfp_cache=nfp_cache, **({"engine": engine} | (layout_opts or {})))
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


def tilingOptions(
    rot180=True,
    stagger=True,
    turn90=TURN90,
    pairs=False,
    hug=False,
    bitmap=False,
    multires=False,
    pair_scores=None,
    engine="nfp",
):
    """Options shared by bestTiling / ClusterProblem."""
    layout_opts = {"bitmap": bitmap, "multires": multires, "engine": engine}
    return {
        "rot180": rot180,
        "stagger": stagger,
        "turn90": turn90,
        "pairs": pairs,
        "hug": hug,
        "layout_opts": layout_opts,
        "pair_scores": pair_scores,
    }


def planTiling(problem, deadline, tiling_opts=None, order=None, angles=None, optimizer="none", seed=0, seeds=None):
    """Best tiling: from the default order, or improved by an optimizer until the deadline.

    Returns (tiling or None, shapes, nfp_cache).
    """
    tiling_opts = tiling_opts or tilingOptions()
    if optimizer and optimizer != "none":
        from ..optimize import ClusterProblem, Genome, runOptimizer

        cp = ClusterProblem(problem, seed=seed, **tiling_opts)
        start = list(seeds) if seeds else None  # idea "khởi tạo GA bằng AI"
        if start is None and order is not None:  # idea "khởi tạo bằng AI": start from a given (e.g. model) order
            start = Genome(tuple(order), tuple(-1 for _ in problem.types))
        _, _, tiling = runOptimizer(optimizer, cp, deadline, start)
        return tiling, cp.shapes, cp.nfp_cache
    base = Layout(problem, **tiling_opts["layout_opts"])
    tiling = bestTiling(problem, pieceOrder(problem, order), angles, shapes=base.shapes, nfp_cache=base.nfp_cache, **tiling_opts)
    return tiling, base.shapes, base.nfp_cache


def solve(
    problem,
    deadline,
    rot180=True,
    stagger=True,
    turn90=TURN90,
    pairs=False,
    hug=False,
    bitmap=False,
    multires=False,
    order=None,
    angles=None,
    optimizer="none",
    opt_frac=OPT_FRAC,
    seed=0,
    seeds=None,
    pair_scores=None,
    engine="nfp",
):
    t0 = time.perf_counter()
    opts = tilingOptions(rot180, stagger, turn90, pairs, hug, bitmap, multires, pair_scores, engine)
    tiling, shapes, nfp_cache = planTiling(problem, t0 + opt_frac * (deadline - t0), opts, order, angles, optimizer, seed, seeds)
    if tiling is None:
        return Layout(problem, shapes=shapes, nfp_cache=nfp_cache)
    return layoutFromTiling(problem, tiling, shapes, nfp_cache, layout_opts=opts["layout_opts"])
