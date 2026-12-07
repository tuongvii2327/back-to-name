"""Tests for nesting_core.strategies (brief 04): every strategy must give checker-valid layouts."""

import json
import time

import pytest

from nesting_core.bench import parseOptions
from nesting_core.check import check
from nesting_core.output import _formatNumbers
from nesting_core.preprocess import loadProblem
from nesting_core.strategies import STRATEGY_MODULES, getStrategy

L_SHAPE = [[0, 0], [60, 0], [60, 20], [20, 20], [20, 60], [0, 60]]
SQUARE = [[0, 0], [30, 0], [30, 30], [0, 30]]
TRI = [[0, 0], [40, 0], [0, 25]]

SMALL = {
    "L": 400,
    "W": 150,
    "pieces": [
        {"id": "L", "quantity": 2, "vertices": L_SHAPE},
        {"id": "sq", "quantity": 1, "vertices": SQUARE},
        {"id": "tri", "quantity": 2, "vertices": TRI},
        {"id": "c", "quantity": 1, "radius": 8},
    ],
}


def runStrategy(name, data, seconds=20.0, **options):
    problem = loadProblem(json.loads(json.dumps(data)))
    layout = getStrategy(name).solve(problem, time.perf_counter() + seconds, **options)
    report = check(data, {"placements": _formatNumbers(layout.toPlacements())})
    return layout, report


@pytest.mark.parametrize("name", sorted(STRATEGY_MODULES))
def test_strategy_valid_and_nonzero(name):
    _, report = runStrategy(name, SMALL)
    assert report["valid"], report["errors"][:3]
    assert report["n"] >= 2


def test_greedy_b_pairs_valid():
    _, report = runStrategy("greedy_b", SMALL, pairs=True)
    assert report["valid"], report["errors"][:3]
    assert report["n"] >= 2


def test_deadline_respected():
    t0 = time.perf_counter()
    _, report = runStrategy("greedy_b", SMALL, seconds=0.3)
    assert time.perf_counter() - t0 < 3.0
    assert report["valid"]


def test_parse_options():
    assert parseOptions(["a=1,b=true", "c=hug", "d=0.5"]) == {"a": 1, "b": True, "c": "hug", "d": 0.5}
