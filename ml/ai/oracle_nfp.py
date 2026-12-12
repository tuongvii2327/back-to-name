"""Oracle test: does greedy B (NFP) beat the fast strip strategy when it gets perfect hints from the c24 layouts?

    uv run python -m ml.ai.oracle_nfp [--files configs/val200.txt] [--count 60] [--time 110] [--jobs 10]

Hints taken from the c24 label layout of the same file (what a perfect imitation model would predict):
    angles  per type, the 2 angles most of its copies take in the layout
    order   types sorted by the mean x of their copies (the layout fills the strip from the left)
Variants: plain (no hint), angles, angles+order. Output: data/ai/oracle_nfp.csv and a summary next to f24.
If even these hints do not beat f24, no imitation model of order/angle can make NFP the better strategy.
"""

import argparse
import csv
import json
import os
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from ml.ai.common import DATA_DIR, ROOT, readCsv, writeCsv

sys.path.insert(0, str(ROOT / "scripts"))

import label_poses  # noqa: E402
import label_queue  # noqa: E402

VARIANTS = ("plain", "angles", "angles_order")


def layoutPoses():
    """{file stem: poses} of the c24 / c24p results that carry a layout (c24p first)."""
    out = {}
    for name, message in sorted(label_poses.resultMessages().items()):
        _, cfg, stem, _rest = name.split("/", 3)
        if cfg not in ("c24", "c24p"):
            continue
        try:
            info = json.loads(message)
        except ValueError:
            continue
        if info.get("valid") and "poses_gz" in info and (stem not in out or cfg == "c24p"):
            out[stem] = info["poses_gz"]
    return out


def hints(poses):
    """(angles {type: [2 angles]}, order [types by mean x]) from one layout."""
    by_angle = defaultdict(Counter)
    xs = defaultdict(list)
    for type_index, _set_id, angle, center in poses:
        by_angle[type_index][float(angle) % 360.0] += 1
        xs[type_index].append(center[0])
    angles = {t: [a for a, _ in c.most_common(2)] for t, c in by_angle.items()}
    order = sorted(xs, key=lambda t: sum(xs[t]) / len(xs[t]))
    return angles, order


def runOneVariant(job):
    path, variant, time_limit, angles, order = job
    os.environ["NESTING_CPUS"] = "1"
    from nesting_core.bench import safeRunOne

    options = {"engine": "nfp"}
    if variant != "plain":
        options["angles"] = {int(k): v for k, v in angles.items()}
    if variant == "angles_order":
        options["order"] = order
    result = safeRunOne(path, "greedy_b", time_limit, options)
    return {"file": Path(path).stem, "variant": variant, **{k: result[k] for k in ("n", "n_max", "valid", "time_s")}}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--files", default="configs/val200.txt")
    parser.add_argument("--count", type=int, default=60)
    parser.add_argument("--time", type=float, default=110.0)
    parser.add_argument("--jobs", type=int, default=10)
    parser.add_argument("--data", default=str(ROOT / "data" / "raw" / "train"))
    args = parser.parse_args(argv)
    poses = layoutPoses()
    names = [n for n in (ROOT / args.files).read_text().split() if Path(n).stem in poses][: args.count]
    jobs = []
    for name in names:
        angles, order = hints(label_queue.unpackPoses(poses[Path(name).stem]))
        for v in VARIANTS:
            jobs.append((str(Path(args.data) / name), v, args.time, angles, order))
    print(f"{len(names)} files x {len(VARIANTS)} variants, {args.time:.0f} s each, {args.jobs} jobs", flush=True)
    rows = []
    with ProcessPoolExecutor(args.jobs) as pool:
        for row in pool.map(runOneVariant, jobs):
            rows.append(row)
            print(row, flush=True)
            writeCsv(DATA_DIR / "oracle_nfp.csv", rows)
    f24 = {r["file"]: r for r in readCsv(DATA_DIR / "strategy_runs.csv") if r["strategy"] == "f24"}
    stems = sorted({r["file"] for r in rows})
    print("variant        sets   ratio  invalid")
    for v in (*VARIANTS, "f24"):
        sel = [r for r in rows if r["variant"] == v] if v != "f24" else [f24[s] for s in stems if s in f24]
        n = [int(r["n"]) if str(r["valid"]) in ("1", "True") else 0 for r in sel]
        ratio = sum(a / int(r["n_max"]) for a, r in zip(n, sel, strict=True)) / max(len(sel), 1)
        bad = sum(str(r["valid"]) not in ("1", "True") for r in sel)
        print(f"{v:<14} {sum(n):>5}  {ratio:.4f}  {bad}")


if __name__ == "__main__":
    csv.field_size_limit(10**8)
    main()
