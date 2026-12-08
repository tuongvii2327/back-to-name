"""Train / validation split by FILE (brief 07, section 7): files listed in configs/val200.txt are validation;
when none of the rows are in it, a fixed 80/20 split by file is used instead."""

from pathlib import Path

import numpy as np

VAL_LIST = Path(__file__).resolve().parents[1] / "configs" / "val200.txt"


def splitFiles(files, seed=2026):
    files = sorted(set(files))
    val = set(VAL_LIST.read_text(encoding="utf-8").split()) if VAL_LIST.exists() else set()
    val &= set(files)
    if not val:
        rng = np.random.default_rng(seed)
        val = set(rng.choice(files, size=max(1, len(files) // 5), replace=False))
    return [f for f in files if f not in val], sorted(val)


def splitRows(rows, key="file"):
    train_files, val_files = splitFiles([r[key] for r in rows])
    val = set(val_files)
    return [r for r in rows if r[key] not in val], [r for r in rows if r[key] in val]
