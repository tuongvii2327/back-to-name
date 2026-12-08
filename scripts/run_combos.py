"""Run many combination codes AT THE SAME TIME; each code runs its files one after another.

    uv run python scripts/run_combos.py data/raw/train --codes jobs/local.txt --slots 12
    uv run python scripts/run_combos.py data/raw/train --codes jobs/gh_03.txt --slots 4 --stop-after 19800

Every code is one `nesting_core.bench --code <code> --workers 1` process (files in sequence, so the
time a strategy gets does not depend on how many files run beside it). A code that starts its own
processes (portfolio, best_of) takes 2 or 3 of the `slots`. Results: results/combos/<code>_e.._s...csv
(one row per file: n, n_max, WA, time) and a total line in results/combos/logs/<code>.log. A run that is
stopped (--stop-after or killed) continues where it left off when started again.

With --sync-dir the CSVs live in a clone of the `results` branch under --job and are pushed every
--sync-every minutes and at the end, so every machine's results end up in one branch.
"""

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from nesting_core.combo import configFromSwitches, switchesFromCode  # noqa: E402

POLL_S = 2.0


def slotsFor(code):
    """CPU cores one code keeps busy: portfolio runs 2 tasks, best_of one process per member."""
    name, options, _ = configFromSwitches(switchesFromCode(code))
    if name == "portfolio":
        return 2
    if name == "best_of":
        return sum(2 if m == "portfolio" else 1 for m, _ in options["members"])
    return 1


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path, help="folder with set_*.json")
    parser.add_argument("--codes", type=Path, required=True, help="text file, one code per line")
    parser.add_argument("--slots", type=int, default=os.cpu_count() or 1, help="CPU cores to fill")
    parser.add_argument("--files", default=None, help="text file with the file names (default: every set_*.json)")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--time", type=float, default=None, help="time limit per file (default: constants.toml)")
    parser.add_argument("--stop-after", type=float, default=None, help="whole run budget in seconds")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "results" / "combos")
    parser.add_argument("--sync-dir", type=Path, default=None, help="clone of the `results` branch (scripts/sync_results.py)")
    parser.add_argument("--job", default="local/job", help="folder inside --sync-dir for this runner, e.g. gh/a1/job_03")
    parser.add_argument("--sync-every", type=float, default=20.0, help="minutes between pushes")
    args = parser.parse_args(argv)
    sync = None
    if args.sync_dir:
        import sync_results as sync

        sync.clone(args.sync_dir)
        args.out_dir = args.sync_dir / args.job
    last_sync = time.perf_counter()
    codes = [c.strip() for c in args.codes.read_text(encoding="utf-8").split() if c.strip()]
    queue = sorted(codes, key=lambda c: -slotsFor(c))  # heavy codes first so they do not wait at the end
    # logs stay out of the results branch (they repeat the CSV rows)
    logs = (ROOT / "results" / "combo_logs" / args.job) if sync else args.out_dir / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    running = []  # (code, slots, process, log handle)
    print(f"{len(codes)} codes, {args.slots} slots", flush=True)
    while queue or running:
        for item in list(running):
            if item[2].poll() is not None:
                item[3].close()
                running.remove(item)
                print(f"done {item[0]} (exit {item[2].returncode})", flush=True)
        left = None if args.stop_after is None else args.stop_after - (time.perf_counter() - started)
        free = args.slots - sum(s for _, s, _, _ in running)
        while queue and (left is None or left > 0):
            need = min(slotsFor(queue[0]), args.slots)
            if need > free:
                break
            code = queue.pop(0)
            cmd = [sys.executable, "-m", "nesting_core.bench", str(args.path), "--code", code, "--workers", "1"]
            cmd += ["--out-dir", str(args.out_dir)]
            for flag, value in (
                ("--files", args.files),
                ("--limit", args.limit or None),
                ("--time", args.time),
                ("--stop-after", left),
            ):
                if value is not None:
                    cmd += [flag, str(value)]
            handle = open(logs / f"{code}.log", "a", encoding="utf-8")
            running.append((code, need, subprocess.Popen(cmd, cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT), handle))
            free -= need
            print(f"start {code} ({need} slots, {len(queue)} waiting)", flush=True)
        if sync and time.perf_counter() - last_sync > args.sync_every * 60:
            sync.push(args.sync_dir, f"{args.job}: progress")
            last_sync = time.perf_counter()
        if left is not None and left <= 0 and not running:
            print(f"stop: budget used, {len(queue)} codes not started", flush=True)
            break
        time.sleep(POLL_S)
    if sync:
        sync.push(args.sync_dir, f"{args.job}: end of run")


if __name__ == "__main__":
    main()
