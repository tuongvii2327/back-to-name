"""Shared pieces of the AI training (brief 07, section 9b): paths, tables, split, runs.

Data flow
    data/raw/train/set_*.json --build_features--> data/ai/set_features.csv, data/ai/piece_features.csv
    GitHub ld/* tags          --build_labels-->   data/ai/labels_n.csv, data/ai/labels_angle.csv
    fast strategy runs (CSV)  ----------------->  data/ai/strategy_runs.csv          (model_strategy)
Every train.py writes ml/ai/runs/<model>/<run id>/ with config.json, cv.csv, metrics.json, train.log, model.joblib.
"""

import csv
import json
import logging
import time
from pathlib import Path

import numpy as np
from sklearn.model_selection import GroupKFold

ROOT = Path(__file__).resolve().parents[2]
TRAIN_DIR = ROOT / "data" / "raw" / "train"
DATA_DIR = ROOT / "data" / "ai"
RUNS_DIR = ROOT / "ml" / "ai" / "runs"
VAL_LIST = ROOT / "configs" / "val200.txt"
LABEL_CONFIG = "c24"  # the config whose results are the labels (eval20/40/60 winner)


def readCsv(path):
    with open(path, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def writeCsv(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    keys = list(rows[0]) if rows else []
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)


def valFiles():
    """Hold-out files (never trained on): configs/val200.txt, names without .json."""
    return {n.strip().removesuffix(".json") for n in VAL_LIST.read_text(encoding="utf-8").split() if n.strip()}


def splitHoldout(rows, key="file"):
    """(train rows, hold-out rows) by file."""
    val = valFiles()
    return [r for r in rows if r[key] not in val], [r for r in rows if r[key] in val]


def foldsByFile(rows, n_folds=5, key="file"):
    """GroupKFold indices over the train rows: rows of one file never sit on both sides."""
    groups = [r[key] for r in rows]
    n = min(n_folds, len(set(groups)))
    return list(GroupKFold(n_splits=n).split(np.zeros(len(rows)), groups=groups)) if n >= 2 else []


def matrix(rows, columns):
    return np.array([[float(r[c]) for c in columns] for r in rows], dtype=float)


def startRun(model, config):
    """New run folder + a logger that writes to train.log and the console."""
    run_id = time.strftime("%Y%m%d_%H%M%S")
    run_dir = RUNS_DIR / model / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "config.json").write_text(json.dumps(config, indent=1), encoding="utf-8")
    log = logging.getLogger(f"ai.{model}.{run_id}")
    log.setLevel(logging.INFO)
    for handler in (logging.FileHandler(run_dir / "train.log", encoding="utf-8"), logging.StreamHandler()):
        handler.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S"))
        log.addHandler(handler)
    log.info("run %s/%s", model, run_id)
    return run_dir, log


def saveMetrics(run_dir, metrics):
    (run_dir / "metrics.json").write_text(json.dumps(metrics, indent=1), encoding="utf-8")


def loadConfig(model):
    return json.loads((Path(__file__).resolve().parent / model / "config.json").read_text(encoding="utf-8"))
