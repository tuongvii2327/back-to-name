"""Run the label units that configs/labels/plan.json gives to ONE machine (no other machine has them).

    uv run python scripts/label_worker.py --machine kaggle_a_03 --data data/raw/train --out results/labels \
        [--resume old_results ...] [--max-hours 11.5] [--slots 1]

Rows go to <out>/<machine>/slot<j>/<config id>_e<engine>_s<strategy>.csv as soon as each file is done (columns of
nesting_core.bench plus label_cfg, label_machine, plan_version); valid solutions with poses go to
<out>/<machine>/solutions/<config id>/. Units found in any CSV under --out or --resume are skipped, so a machine
that stopped (session limit) continues where it was by running the same command with its old results.
--slots k runs k parts of the machine's own list at once, each with NESTING_CPUS = cores / k (default 4 cores
each). No unit starts when it cannot finish inside --max-hours.
"""

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from label_plan import doneUnits  # noqa: E402

from nesting_core.bench import _appendRow, gitCommit, hostInfo, safeRunOne  # noqa: E402
from nesting_core.engine import ENGINE_VERSION  # noqa: E402
from nesting_core.strategies import getStrategy  # noqa: E402

MARGIN_S = 120.0


def runSlot(args, plan, configs, slot, slots):
    machine = args.machine
    units = plan["units"][machine][slot::slots]
    done = doneUnits([args.out, *args.resume])
    todo = [u.split("|") for u in units if tuple(u.split("|")) not in done]
    print(f"{machine} slot {slot}/{slots}: {len(todo)} of {len(units)} units to run (plan {plan['version']})", flush=True)
    started = time.perf_counter()
    budget = args.max_hours * 3600
    for cfg_id, name in todo:
        cfg = configs[cfg_id]
        if time.perf_counter() - started + cfg["time_limit"] + MARGIN_S > budget:
            print("stop: time budget used; run again with the results to continue", flush=True)
            break
        if cfg["needs_cli"] and not Path(os.environ.get("SPARROW_BIN", "")).is_file():
            raise SystemExit(f"{cfg_id} needs the sparrow CLI (env SPARROW_BIN); this machine must not have it")
        strategy = getStrategy(cfg["strategy"])
        out_dir = Path(args.out) / machine
        os.environ["BENCH_SAVE_DIR"] = str(out_dir / "solutions" / cfg_id)
        result = safeRunOne(Path(args.data) / name, cfg["strategy"], cfg["time_limit"], dict(cfg["options"]))
        row = {
            "label_cfg": cfg_id,
            "label_machine": machine,
            "plan_version": plan["version"],
            "engine_version": ENGINE_VERSION,
            "strategy": cfg["strategy"],
            "strategy_version": strategy.STRATEGY_VERSION,
            "git_commit": gitCommit(),
            "run_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "options": json.dumps(cfg["options"], sort_keys=True),
            "tag": cfg["tag"],
            "time_limit": cfg["time_limit"],
            "workers": 1,
            **hostInfo(),
            **result,
        }
        csv_path = out_dir / f"slot{slot}" / f"{cfg_id}_e{ENGINE_VERSION}_s{strategy.STRATEGY_VERSION}.csv"
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        _appendRow(csv_path, row)
        print(f"{cfg_id} {name} valid={row['valid']} n={row['n']}/{row['n_max']} {row['time_s']} s", flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--machine", required=True)
    parser.add_argument("--data", default=str(ROOT / "data" / "raw" / "train"))
    parser.add_argument("--out", default=str(ROOT / "results" / "labels"))
    parser.add_argument("--resume", nargs="*", default=[])
    parser.add_argument("--plan", default=str(ROOT / "configs" / "labels" / "plan.json"))
    parser.add_argument("--max-hours", type=float, default=1e6)
    parser.add_argument("--slots", type=int, default=1)
    parser.add_argument("--slot", type=int, default=None, help="internal: run one slot")
    args = parser.parse_args(argv)
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    if args.machine not in plan["units"]:
        raise SystemExit(f"machine {args.machine} is not in plan {plan['version']}")
    configs = {c["id"]: c for c in json.loads((ROOT / "configs/labels/configs.json").read_text(encoding="utf-8"))["configs"]}
    if args.slot is not None or args.slots == 1:
        os.environ.setdefault("NESTING_CPUS", str(max((os.cpu_count() or 4) // args.slots, 1)))
        os.environ.setdefault("BENCH_HOST", args.machine)
        runSlot(args, plan, configs, args.slot or 0, args.slots)
        return
    cores = os.environ.get("NESTING_CPUS") or str(max((os.cpu_count() or 4) // args.slots, 1))
    procs = []
    for j in range(args.slots):
        cmd = [sys.executable, __file__, *(argv if argv is not None else sys.argv[1:]), "--slot", str(j)]
        procs.append(subprocess.Popen(cmd, env={**os.environ, "NESTING_CPUS": cores, "BENCH_HOST": args.machine}))
    sys.exit(max(p.wait() for p in procs))


if __name__ == "__main__":
    main()
