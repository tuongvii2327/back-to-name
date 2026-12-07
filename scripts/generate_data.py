"""Training data for the models (brief 06): run several solver "arms" per file and record the results.

    uv run python scripts/generate_data.py data/raw/train --files configs/gen_files.txt --arm-time 30 \
        --out data/processed/gen --workers 4 [--shard i/n]

Arms (each with its own time budget):
    b_area, b_mrr_w, b_perimeter, b_max_radius   greedy B with the piece order sorted by that key
    hybrid_sa, tiling_sa                         hybrid / tiling with SA on the cluster

Writes (appended after every file, so the script can be stopped and re-run):
    <out>/runs_by_file.csv  one row per file: set features, n_<arm>, t_<arm>, best_arm, best_n, versions
    <out>/pieces.csv        one row per piece type: piece + set features, order_rank, best_angle (sin/cos)
    <out>/best/<file>       best solution JSON (checker-valid)
"""

import argparse
import csv
import json
import math
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ml.features import FEATURE_VERSION, pieceRows, setFeatures  # noqa: E402
from nesting_core.bench import gitCommit, listFiles  # noqa: E402
from nesting_core.check import check  # noqa: E402
from nesting_core.engine import ENGINE_VERSION  # noqa: E402
from nesting_core.output import _formatNumbers  # noqa: E402
from nesting_core.preprocess import loadProblem  # noqa: E402
from nesting_core.strategies import getStrategy  # noqa: E402

ORDER_KEYS = ("area", "mrr_w", "perimeter", "max_radius")
ARMS = {f"b_{k}": ("greedy_b", {"order_key": k}) for k in ORDER_KEYS}
ARMS["hybrid_sa"] = ("hybrid", {"optimizer": "sa"})
ARMS["tiling_sa"] = ("tiling_a", {"optimizer": "sa"})


def orderFor(problem, key):
    return sorted(range(len(problem.types)), key=lambda i: -problem.types[i].features.get(key, problem.types[i].area))


def runArm(problem, raw, arm, seconds):
    name, opts = ARMS[arm]
    opts = dict(opts)
    key = opts.pop("order_key", None)
    if key:
        opts["order"] = orderFor(problem, key)
    t0 = time.perf_counter()
    layout = getStrategy(name).solve(problem, t0 + seconds, **opts)
    elapsed = time.perf_counter() - t0
    solution = {"placements": _formatNumbers(layout.toPlacements())}
    report = check(raw, solution)
    n = report["n"] if report["valid"] else 0
    return n, elapsed, layout, solution


def processFile(path, arm_time, arms):
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    problem = loadProblem(raw)
    row = {"file": Path(path).name, **setFeatures(problem)}
    best = None
    for arm in arms:
        n, elapsed, layout, solution = runArm(problem, raw, arm, arm_time)
        row[f"n_{arm}"] = n
        row[f"t_{arm}"] = round(elapsed, 2)
        if best is None or n > best[0] or (n == best[0] and elapsed < best[1]):
            best = (n, elapsed, arm, layout, solution)
    row["best_arm"] = best[2]
    row["best_n"] = best[0]
    # piece labels from the first set of the best layout: placement order and angle
    first = [p for p in best[3].placed if p.set_id == 0]
    rank = {}
    angle = {}
    for k, p in enumerate(first):
        rank.setdefault(p.type_index, k / max(len(first) - 1, 1))
        angle.setdefault(p.type_index, p.theta_deg)
    pieces = []
    for r in pieceRows(problem):
        t = r["type_index"]
        theta = math.radians(angle.get(t, 0.0))
        pieces.append(
            {
                "file": row["file"],
                **r,
                "order_rank": round(rank.get(t, 1.0), 4),
                "best_angle": round(angle.get(t, 0.0), 6),
                "angle_sin": round(math.sin(theta), 6),
                "angle_cos": round(math.cos(theta), 6),
            }
        )
    return row, pieces, best[4]


def appendRows(path, rows):
    if not rows:
        return
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        if new:
            writer.writeheader()
        writer.writerows(rows)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    parser.add_argument("--files", default=None)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--shard", default="0/1")
    parser.add_argument("--arm-time", type=float, default=30.0)
    parser.add_argument("--arms", default=",".join(ARMS))
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "processed" / "gen")
    args = parser.parse_args(argv)
    arms = [a for a in args.arms.split(",") if a]
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "best").mkdir(exist_ok=True)
    runs_csv = args.out / "runs_by_file.csv"
    done = set()
    if runs_csv.exists():
        with open(runs_csv, encoding="utf-8") as handle:
            done = {r["file"] for r in csv.DictReader(handle)}
    files = [f for f in listFiles(args.path, args.limit, args.shard, args.files) if f.name not in done]
    info = {
        "engine_version": ENGINE_VERSION,
        "git_commit": gitCommit(),
        "feature_version": FEATURE_VERSION,
        "arm_time": args.arm_time,
    }
    print(f"{len(files)} files to run ({len(done)} done)", info, flush=True)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(processFile, f, args.arm_time, arms): f for f in files}
        for fut in as_completed(futures):
            row, pieces, solution = fut.result()
            row.update(info)
            appendRows(runs_csv, [row])
            appendRows(args.out / "pieces.csv", pieces)
            (args.out / "best" / row["file"]).write_text(json.dumps(solution), encoding="utf-8")
            print(row["file"], "best", row["best_arm"], row["best_n"], {a: row[f"n_{a}"] for a in arms}, flush=True)


if __name__ == "__main__":
    main()
