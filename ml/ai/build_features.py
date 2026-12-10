"""Feature tables for every training file (input of all three models).

    uv run python -m ml.ai.build_features [--train data/raw/train] [--limit 0]

Writes data/ai/set_features.csv (1 row = 1 file: ml.features.SET_FEATURES) and data/ai/piece_features.csv
(1 row = 1 piece type of 1 file: type_index + PIECE_FEATURES + SET_FEATURES). Same code as the solver uses
at run time, so train and test features match (brief 07, section 7).
"""

import argparse
from pathlib import Path

from ml.ai.common import DATA_DIR, TRAIN_DIR, writeCsv
from ml.features import FEATURE_VERSION, pieceRows, setFeatures
from nesting_core.preprocess import loadProblem


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--train", default=str(TRAIN_DIR))
    parser.add_argument("--limit", type=int, default=0, help="first N files only (quick test)")
    args = parser.parse_args(argv)
    paths = sorted(Path(args.train).glob("set_*.json"))
    if args.limit:
        paths = paths[: args.limit]
    set_rows, piece_rows = [], []
    for k, path in enumerate(paths, 1):
        problem = loadProblem(path)
        base = {"file": path.stem, "feature_version": FEATURE_VERSION}
        set_rows.append({**base, **setFeatures(problem)})
        piece_rows += [{**base, **row} for row in pieceRows(problem)]
        if k % 100 == 0:
            print(f"{k}/{len(paths)} files", flush=True)
    writeCsv(DATA_DIR / "set_features.csv", set_rows)
    writeCsv(DATA_DIR / "piece_features.csv", piece_rows)
    print(f"{len(set_rows)} files, {len(piece_rows)} piece types -> {DATA_DIR}")


if __name__ == "__main__":
    main()
