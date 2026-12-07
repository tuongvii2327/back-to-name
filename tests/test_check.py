"""Test table from context/briefs/01-checker.md section 5."""

import math
import time

import numpy as np
import pytest

from nesting_core import check

SQUARE = [[0, 0], [10, 0], [10, 10], [0, 10]]
L_SHAPE = [[0, 0], [30, 0], [30, 10], [10, 10], [10, 30], [0, 30]]


def problem(pieces, length=100, width=50):
    return {"L": length, "W": width, "pieces": pieces}


def place(points, dx=0.0, dy=0.0, theta=0.0):
    c, s = math.cos(theta), math.sin(theta)
    return [[x * c - y * s + dx, x * s + y * c + dy] for x, y in points]


def poly(set_id, pid, verts):
    return {"set_id": set_id, "piece_id": pid, "vertices": verts}


TWO_SQUARES = problem([{"id": "A", "quantity": 2, "vertices": SQUARE}])


def test_empty_is_valid():
    r = check(TWO_SQUARES, {"placements": []})
    assert r["valid"] and r["n"] == 0 and r["WA"] == 100 * 50


def test_one_and_two_sets():
    out = {
        "placements": [
            poly(0, "A", place(SQUARE)),
            poly(0, "A", place(SQUARE, 20)),
            poly(1, "A", place(SQUARE, 40)),
            poly(1, "A", place(SQUARE, 60, 0, 0.7)),
        ]
    }
    r = check(TWO_SQUARES, out)
    assert r["valid"], r["errors"]
    assert r["n"] == 2 and r["WA"] == pytest.approx(5000 - 400)


def test_gap_exactly_one_mm_is_valid():
    out = {"placements": [poly(0, "A", place(SQUARE)), poly(0, "A", place(SQUARE, 11))]}
    assert check(TWO_SQUARES, out)["valid"]


def test_gap_0999_is_error():
    out = {"placements": [poly(0, "A", place(SQUARE)), poly(0, "A", place(SQUARE, 10.999))]}
    r = check(TWO_SQUARES, out)
    assert not r["valid"] and r["n"] == 0 and r["errors"][0]["type"] == "gap"


def test_overlap_and_nesting_are_errors():
    big = problem(
        [
            {"id": "B", "quantity": 1, "vertices": [[0, 0], [40, 0], [40, 40], [0, 40]]},
            {"id": "A", "quantity": 1, "vertices": SQUARE},
        ]
    )
    out = {"placements": [poly(0, "B", place(big["pieces"][0]["vertices"])), poly(0, "A", place(SQUARE, 15, 15))]}
    assert [e["type"] for e in check(big, out)["errors"]] == ["gap"]


def test_piece_in_l_notch_one_mm_is_valid():
    prob = problem([{"id": "L", "quantity": 1, "vertices": L_SHAPE}, {"id": "A", "quantity": 1, "vertices": SQUARE}])
    out = {"placements": [poly(0, "L", place(L_SHAPE)), poly(0, "A", place(SQUARE, 11, 11))]}
    assert check(prob, out)["valid"]


def test_touching_edge_is_valid_and_outside_is_error():
    prob = problem([{"id": "A", "quantity": 1, "vertices": SQUARE}])
    assert check(prob, {"placements": [poly(0, "A", place(SQUARE, 90, 40))]})["valid"]
    r = check(prob, {"placements": [poly(0, "A", place(SQUARE, 90.001, 0))]})
    assert [e["type"] for e in r["errors"]] == ["bounds"]


def test_mirror_is_rigid_error():
    tri = [[0, 0], [10, 0], [2, 5]]
    prob = problem([{"id": "T", "quantity": 1, "vertices": tri}])
    mirrored = [[-x + 20, y] for x, y in tri]
    assert check(prob, {"placements": [poly(0, "T", mirrored)]})["errors"][0]["type"] == "rigid"


def test_reordered_vertices_is_rigid_error():
    tri = [[0, 0], [10, 0], [2, 5]]
    prob = problem([{"id": "T", "quantity": 1, "vertices": tri}])
    moved = place(tri, 20, 20)
    assert check(prob, {"placements": [poly(0, "T", moved[1:] + moved[:1])]})["errors"][0]["type"] == "rigid"


def test_rounding_to_9_decimals_is_fine():
    prob = problem([{"id": "L", "quantity": 1, "vertices": L_SHAPE}])
    verts = [[round(x, 9), round(y, 9)] for x, y in place(L_SHAPE, 50, 5, 1.234)]
    assert check(prob, {"placements": [poly(0, "L", verts)]})["valid"]


def test_missing_piece_invalidates_everything():
    out = {"placements": [poly(0, "A", place(SQUARE)), poly(0, "A", place(SQUARE, 20)), poly(1, "A", place(SQUARE, 40))]}
    r = check(TWO_SQUARES, out)
    assert not r["valid"] and r["n"] == 0 and r["errors"][0]["type"] == "incomplete_set"


def test_circle_one_mm_from_polygon_is_valid():
    prob = problem([{"id": "A", "quantity": 1, "vertices": SQUARE}, {"id": "C", "quantity": 1, "radius": 5}])
    # Corner (10,10); circle center on the diagonal so the true distance is exactly 1.
    d = 6 / math.sqrt(2)
    ok = {"placements": [poly(0, "A", place(SQUARE)), {"set_id": 0, "piece_id": "C", "center": [10 + d, 10 + d]}]}
    assert check(prob, ok)["valid"]
    bad = {"placements": [poly(0, "A", place(SQUARE)), {"set_id": 0, "piece_id": "C", "center": [15.99, 5]}]}
    assert check(prob, bad)["errors"][0]["type"] == "gap"


def test_circle_circle_and_bounds():
    prob = problem([{"id": "C", "quantity": 2, "radius": 5}])
    ok = {"placements": [{"set_id": 0, "piece_id": "C", "center": [5, 5]}, {"set_id": 0, "piece_id": "C", "center": [16, 5]}]}
    assert check(prob, ok)["valid"]
    out = {"placements": [{"set_id": 0, "piece_id": "C", "center": [4.99, 5]}, {"set_id": 0, "piece_id": "C", "center": [30, 5]}]}
    assert check(prob, out)["errors"][0]["type"] == "bounds"


def test_speed_hundreds_of_pieces():
    # 64-vertex near-circles on a grid, ~300 pieces
    angles = np.linspace(0, 2 * np.pi, 64, endpoint=False)
    shape = np.column_stack([np.cos(angles), np.sin(angles)]) * 10
    prob = {"L": 6000, "W": 1500, "pieces": [{"id": "P", "quantity": 1, "vertices": shape.tolist()}]}
    placements = []
    k = 0
    for i in range(240):
        for j in range(2):
            if k >= 300:
                break
            placements.append(poly(k, "P", place(shape.tolist(), 10 + i * 21.5, 10 + j * 21.5, 0.3 * k)))
            k += 1
    start = time.perf_counter()
    r = check(prob, {"placements": placements})
    assert r["valid"] and r["n"] == 300
    assert time.perf_counter() - start < 2.0


def test_output_writer_roundtrip(tmp_path):
    import json

    from nesting_core.output import polygonPlacement, writeSolution

    prob = problem([{"id": "L", "quantity": 1, "vertices": L_SHAPE}])
    path = tmp_path / "out.json"
    writeSolution([polygonPlacement(0, "L", L_SHAPE, 2.5, [50, 25])], path)
    assert check(prob, json.loads(path.read_text()))["valid"]


def test_worst_case_speed():
    # Limit from the statement: 256 vertices, packed as densely as possible (~600 pieces).
    angles = np.linspace(0, 2 * np.pi, 256, endpoint=False)
    shape = (np.column_stack([np.cos(angles), np.sin(angles)]) * 40).tolist()
    prob = {"L": 6000, "W": 1500, "pieces": [{"id": "P", "quantity": 1, "vertices": shape}]}
    placements = [poly(k, "P", place(shape, 41 + (k % 73) * 82, 41 + (k // 73) * 82, 0.1 * k)) for k in range(73 * 18)]
    start = time.perf_counter()
    r = check(prob, {"placements": placements})
    assert r["valid"], r["errors"][:3]
    assert time.perf_counter() - start < 10.0


def test_matches_shapely_distance():
    pytest.importorskip("shapely")
    from shapely.geometry import Point, Polygon

    from nesting_core.geometry import polygonCircleDistance, polygonDistance

    rng = np.random.default_rng(0)
    for _ in range(200):
        a = np.array(place(L_SHAPE, *rng.uniform(0, 60, 2), rng.uniform(0, 6.3)))
        b = np.array(place(L_SHAPE, *rng.uniform(0, 60, 2), rng.uniform(0, 6.3)))
        assert polygonDistance(a, b) == pytest.approx(Polygon(a).distance(Polygon(b)), abs=1e-9)
        c = rng.uniform(0, 60, 2)
        expected = Polygon(a).distance(Point(c)) - 3
        assert max(polygonCircleDistance(a, c, 3), -3) == pytest.approx(expected, abs=1e-9)
