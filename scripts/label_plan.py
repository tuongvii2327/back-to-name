"""Split the label run (configs x files) over machines so that no unit is given to two machines.

    uv run python scripts/label_plan.py                    # write configs/labels/plan.json
    uv run python scripts/label_plan.py --done results/labels   # new plan for the units not done yet

A unit is (config id, file). Units go in priority order (configs.json order, then file name) to the machine
with the least load / weight, among the machines that can run it (chain/split need the sparrow CLI).
Every machine id appears once; each unit is in exactly one machine list (checked before writing).
"""

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LABELS = ROOT / "configs" / "labels"
OVERHEAD_S = 30.0  # load, checker, save


def machineIds(machines):
    out = []
    for g in machines["groups"]:
        for i in range(g["count"]):
            out.append({"id": f"{g['group']}_{i:02d}", "weight": g["weight"], "cli": g["cli"]})
    return out


def allFiles(files_list):
    return [n.strip() for n in Path(files_list).read_text(encoding="utf-8").split() if n.strip()]


def makePlan(configs, machines, files, done=frozenset()):
    ids = machineIds(machines)
    load = {m["id"]: 0.0 for m in ids}
    units = {m["id"]: [] for m in ids}
    for cfg in configs:
        if cfg.get("external_run"):
            continue
        cost = cfg["time_limit"] + OVERHEAD_S
        able = [m for m in ids if m["cli"] or not cfg["needs_cli"]]
        for f in files:
            if (cfg["id"], f) in done:
                continue
            m = min(able, key=lambda m: ((load[m["id"]] + cost) / m["weight"], m["id"]))
            load[m["id"]] += cost
            units[m["id"]].append(f"{cfg['id']}|{f}")
    seen = {}
    for mid, us in units.items():
        for u in us:
            assert u not in seen, f"unit {u} in {seen[u]} and {mid}"
            seen[u] = mid
    hours = {m["id"]: round(load[m["id"]] / m["weight"] / 3600, 1) for m in ids}
    return units, hours


def doneUnits(folders):
    import csv

    done = set()
    for folder in folders:
        for path in Path(folder).rglob("*.csv"):
            with open(path, newline="", encoding="utf-8") as handle:
                for row in csv.DictReader(handle):
                    if row.get("label_cfg"):
                        done.add((row["label_cfg"], row["file"]))
    return done


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--files", default=str(ROOT / "configs" / "labels" / "files1000.txt"))
    parser.add_argument("--done", nargs="*", default=[], help="result folders: their units are left out")
    parser.add_argument("--out", default=str(LABELS / "plan.json"))
    args = parser.parse_args(argv)
    configs = json.loads((LABELS / "configs.json").read_text(encoding="utf-8"))["configs"]
    machines = json.loads((LABELS / "machines.json").read_text(encoding="utf-8"))
    units, hours = makePlan(configs, machines, allFiles(args.files), doneUnits(args.done))
    body = json.dumps(units, sort_keys=True)
    plan = {"version": hashlib.sha1(body.encode()).hexdigest()[:8], "hours": hours, "units": units}
    Path(args.out).write_text(json.dumps(plan, indent=0), encoding="utf-8")
    total = sum(len(v) for v in units.values())
    print(
        f"plan {plan['version']}: {total} units on {len(units)} machines, longest {max(hours.values())} h, "
        f"shortest {min(hours.values())} h"
    )


if __name__ == "__main__":
    main()
