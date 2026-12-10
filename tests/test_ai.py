import numpy as np

from ml.ai import build_labels, common
from ml.ai.model_n.train import nPred, pieceError
from ml.ai.model_strategy.train import winner


def testAngleRowsCountCopiesPerType():
    poses = [[0, 0, 0.0, [1, 1]], [0, 1, 180.0, [2, 2]], [0, 2, 0.0, [3, 3]], [1, 0, 90.0, [4, 4]]]
    rows = build_labels.angleRows("set_x", poses)
    assert rows[0]["best_angle"] == 0 and abs(rows[0]["angle_180"] - 1 / 3) < 1e-9
    assert rows[1]["type_index"] == 1 and rows[1]["best_angle"] == 90


def testNPredFloorsAndCaps():
    rows = [{"n_max": "10", "n": "8"}, {"n_max": "10", "n": "10"}]
    assert list(nPred([0.85, 1.2], rows)) == [8, 10]
    assert pieceError(None, np.array([0.85, 1.2]), rows) == 0.0


def testWinnerPrefersHigherNThenFaster():
    assert winner({"a": (10, 100.0), "b": (10, 50.0), "c": (9, 1.0)}) == "b"


def testFoldsNeverSplitAFile():
    rows = [{"file": f"f{i // 3}"} for i in range(30)]
    for train_idx, test_idx in common.foldsByFile(rows):
        assert not {rows[i]["file"] for i in train_idx} & {rows[i]["file"] for i in test_idx}
