"""Labels from the label queue tags (branch exp/labels-1000).

    uv run python -m ml.ai.build_labels [--config c24]

data/ai/labels_n.csv      1 row = 1 file: file, config, n, n_max, ratio (= n / n_max), time_s, machine, has_poses
data/ai/labels_angle.csv  1 row = 1 piece type of 1 file (only results whose tag carries poses_gz):
                          file, type_index, count, angle_0/90/180/270 (share of the copies at that angle), best_angle
Results before the poses change (eval20/40/60) give n labels only; the c24p stage reruns those 60 files for
their layouts, and a file keeps the result that has a layout (then the higher n).
"""

import argparse
import json
import sys
from collections import Counter, defaultdict

from ml.ai.common import DATA_DIR, LABEL_CONFIG, ROOT, writeCsv

sys.path.insert(0, str(ROOT / "scripts"))

import label_poses  # noqa: E402
import label_queue  # noqa: E402

ANGLES = (0, 90, 180, 270)


def angleRows(stem, poses):
    by_type = defaultdict(Counter)
    for type_index, _set_id, angle, _center in poses:
        by_type[type_index][int(round(angle)) % 360] += 1
    rows = []
    for type_index, counts in sorted(by_type.items()):
        total = sum(counts.values())
        row = {"file": stem, "type_index": type_index, "count": total}
        row.update({f"angle_{a}": counts.get(a, 0) / total for a in ANGLES})
        # Any angle is legal, but the model only predicts the 4 grid angles:
        # count each copy at its nearest grid angle (about 2.5% of types sit off grid).
        snapped = Counter()
        for a, k in counts.items():
            snapped[int(round(a / 90.0)) % 4 * 90] += k
        row["best_angle"] = snapped.most_common(1)[0][0]
        row["off_grid"] = sum(k for a, k in counts.items() if a % 90) / total
        rows.append(row)
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default=LABEL_CONFIG)
    args = parser.parse_args(argv)
    best = {}  # file -> (row, info): <config>p reruns of a file (same config, run for the layout) count too
    for name, message in sorted(label_poses.resultMessages().items()):
        _, cfg, stem, rest = name.split("/", 3)
        if cfg not in (args.config, args.config + "p"):
            continue
        try:
            info = json.loads(message)
        except ValueError:
            continue
        if not info.get("valid"):
            continue
        n, n_max = int(info["n"]), int(info["n_max"])
        row = {
            "file": stem,
            "config": cfg,
            "n": n,
            "n_max": n_max,
            "ratio": n / n_max,
            "time_s": info.get("time_s"),
            "machine": rest.split("-", 4)[-1],
            "has_poses": int("poses_gz" in info),
        }
        old = best.get(stem)
        if old is None or (row["has_poses"], n) > (old[0]["has_poses"], old[0]["n"]):  # a layout first, then higher n
            best[stem] = (row, info)
    n_rows = [row for row, _ in best.values()]
    a_rows = []
    for row, info in best.values():
        if row["has_poses"]:
            a_rows += angleRows(row["file"], label_queue.unpackPoses(info["poses_gz"]))
    writeCsv(DATA_DIR / "labels_n.csv", n_rows)
    writeCsv(DATA_DIR / "labels_angle.csv", a_rows)
    print(f"{args.config}: {len(n_rows)} n labels, {sum(r['has_poses'] for r in n_rows)} with poses, {len(a_rows)} angle rows")


if __name__ == "__main__":
    main()
