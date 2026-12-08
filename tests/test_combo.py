"""Tests for nesting_core.combo (combination codes, docs/ma-to-hop.md) and constants.toml."""

import time

import pytest

from nesting_core.checker import check
from nesting_core.combo import allCodes, codeFromSwitches, configFromSwitches, switchesFromCode
from nesting_core.constants import section, switches
from nesting_core.output import _formatNumbers
from nesting_core.preprocess import loadProblem
from nesting_core.strategies import getStrategy

SQUARE = [[0, 0], [40, 0], [40, 40], [0, 40]]
L_SHAPE = [[0, 0], [60, 0], [60, 20], [20, 20], [20, 60], [0, 60]]


def test_constants_has_every_switch():
    sw = switches()
    for key in ("engine", "hug", "bitmap", "pairs", "multires", "optimizer", "strategy_b", "strategy_a", "rot180"):
        assert key in sw
    assert section("checker")["gap"] == 1.0


def test_all_codes_count_and_unique():
    codes = allCodes()
    assert len(codes) == 2688 and len(set(codes)) == 2688
    assert len(allCodes("N")) == 1344
    assert all(len(c) == 9 and c.isalpha() for c in codes)


@pytest.mark.parametrize("code", ["NhmprXboT", "BHMPRQysT", "NhMpRSxlT", "NHmPrGasL"])
def test_code_roundtrip(code):
    assert codeFromSwitches(switchesFromCode(code)) == code


def test_bad_codes():
    for code in ("NhmprXbo", "ZhmprXboT", "NhmprXooT", "NhmprXbbT", "NhmprZboT"):
        with pytest.raises(ValueError):
            switchesFromCode(code)


def test_config_rules():
    name, opts, _ = configFromSwitches(switchesFromCode("NHmprXboT"))
    assert name == "greedy_b" and opts["scorer"] == "hug"
    name, opts, _ = configFromSwitches(switchesFromCode("NhmprXxoT"))  # rotate 180 alone -> A with rot180
    assert name == "tiling_a" and opts["rot180"] and not opts["stagger"]
    name, opts, _ = configFromSwitches(switchesFromCode("BhmprSbxT"))  # B + rotate 180 -> best of B and A(rot180)
    assert name == "best_of" and [m for m, _ in opts["members"]] == ["greedy_b", "tiling_a"]
    assert all(o.get("engine") == "blf" for _, o in opts["members"])
    name, opts, limit = configFromSwitches(switchesFromCode("NhmprXysL"))
    assert name == "best_of" and limit == section("run")["long_time_limit_s"]


@pytest.mark.parametrize("code", ["BHMPRXboT", "NHMPRXyoT", "NhmprXbsT", "BhmPrXalT"])
def test_codes_give_valid_layouts(code):
    data = {
        "L": 400,
        "W": 150,
        "pieces": [{"id": "L", "quantity": 2, "vertices": L_SHAPE}, {"id": "sq", "quantity": 1, "vertices": SQUARE}],
    }
    name, opts, _ = configFromSwitches(switchesFromCode(code))
    problem = loadProblem(data)
    layout = getStrategy(name).solve(problem, time.perf_counter() + 15, **opts)
    report = check(data, {"placements": _formatNumbers(layout.toPlacements())})
    assert report["valid"], report["errors"][:3]
    assert report["n"] >= 1


def test_main_table_154_codes():
    from nesting_core.combo import mainCodes

    codes = mainCodes()
    assert len(codes) == 154 and len(set(codes)) == 154
    assert all(c[0] == "N" and c[2] == "m" and c[4] == "r" for c in codes)
    assert open("configs/combos154.txt", encoding="utf-8").read().split() == codes


@pytest.mark.parametrize("code", ["NHmPrXAoT", "NhmprSbST", "NhmprQYST"])
def test_tiled_letters_turn_tiling_ideas_on(code):
    sw = switchesFromCode(code)
    assert sw["rot180"] and sw["stagger"]
    assert codeFromSwitches(sw) == code
    for _, opts in configFromSwitches(sw)[1].get("members", [[None, configFromSwitches(sw)[1]]]):
        if "rot180" in opts:
            assert opts["rot180"] and opts["stagger"]


def test_tiled_letters_not_mixed():
    for code in ("NhmprXaAT", "NhmprXxYT", "NhmprXySA"):
        with pytest.raises(ValueError):
            switchesFromCode(code)
