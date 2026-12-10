"""Labels from the label queue tags (branch exp/labels-1000).

    uv run python -m ml.ai.build_labels [--config c24]

data/ai/labels_n.csv      1 row = 1 file: file, config, n, n_max, ratio (= n / n_max), time_s, machine, has_poses
data/ai/labels_angle.csv  1 row = 1 piece type of 1 file (only results whose tag carries poses_gz):
                          file, type_index, count, angle_0/90/180/270 (share of the copies at that angle), best_angle
Results before the poses change (eval20/40/60) give n labels only.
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
        row["best_angle"] = counts.most_common(1)[0][0]
        rows.append(row)
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default=LABEL_CONFIG)
    args = parser.parse_args(argv)
    n_rows, a_rows = [], []
    for name, message in sorted(label_poses.resultMessages().items()):
        _, cfg, stem, rest = name.split("/", 3)
        if cfg != args.config:
            continue
        try:
            info = json.loads(message)
        except ValueError:
            continue
        if not info.get("valid"):
            continue
        n, n_max = int(info["n"]), int(info["n_max"])
        has_poses = "poses_gz" in info
        n_rows.append(
            {
                "file": stem,
                "config": cfg,
                "n": n,
                "n_max": n_max,
                "ratio": n / n_max,
                "time_s": info.get("time_s"),
                "machine": rest.split("-", 4)[-1],
                "has_poses": int(has_poses),
            }
        )
        if has_poses:
            a_rows += angleRows(stem, label_queue.unpackPoses(info["poses_gz"]))
    writeCsv(DATA_DIR / "labels_n.csv", n_rows)
    writeCsv(DATA_DIR / "labels_angle.csv", a_rows)
    print(f"{args.config}: {len(n_rows)} n labels, {sum(r['has_poses'] for r in n_rows)} with poses, {len(a_rows)} angle rows")


if __name__ == "__main__":
    main()
