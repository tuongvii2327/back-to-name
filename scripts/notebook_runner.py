"""Kaggle / Colab runner for the combination table: one cell, one call, results pushed to the `results` branch.

Notebook cell (Kaggle: Add-ons > Secrets "RESULTS_TOKEN", Internet on; Colab: Secrets "RESULTS_TOKEN"):

    import os, subprocess
    try:
        from kaggle_secrets import UserSecretsClient
        os.environ["RESULTS_TOKEN"] = UserSecretsClient().get_secret("RESULTS_TOKEN")
    except ImportError:
        from google.colab import userdata
        os.environ["RESULTS_TOKEN"] = userdata.get("RESULTS_TOKEN")
    os.environ["RESULTS_REPO"] = "OWNER/REPO"
    url = f"https://x-access-token:{os.environ['RESULTS_TOKEN']}@github.com/{os.environ['RESULTS_REPO']}.git"
    subprocess.run(["git", "clone", "--depth", "1", url, "repo"], check=False)
    subprocess.run(["git", "-C", "repo", "pull"], check=False)
    !python repo/scripts/notebook_runner.py --job kaggle/k1 --hours 11.5

Run the same cell again after a session ends: it goes on from the CSVs already in the branch.
Uses only the standard library until the uv environment exists.
"""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATASET = "https://github.com/miqua2308/ITHackathon.git"


def run(cmd, **kw):
    print("+", " ".join(cmd), flush=True)
    return subprocess.run(cmd, check=True, **kw)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--job", required=True, help="kaggle/k1 ... colab/c5 (file jobs/<job>.txt)")
    parser.add_argument("--hours", type=float, default=11.0, help="stop starting new files after this (session limit)")
    parser.add_argument("--slots", type=int, default=os.cpu_count() or 1)
    args = parser.parse_args(argv)
    codes = ROOT / "jobs" / f"{args.job}.txt"
    if not codes.exists():
        sys.exit(f"no job file {codes}")
    if shutil.which("uv") is None:
        run([sys.executable, "-m", "pip", "install", "-q", "uv"])
    uv = shutil.which("uv") or "uv"
    run([uv, "sync", "--frozen"], cwd=ROOT)
    train = ROOT / "data" / "raw" / "train"
    if not train.exists():
        tmp = ROOT.parent / "dataset_tmp"
        if not tmp.exists():
            run(["git", "clone", "--depth", "1", DATASET, str(tmp)])
        train.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(tmp / "train", train)
    env = dict(os.environ, BENCH_HOST=args.job)
    cmd = [uv, "run", "python", "scripts/run_combos.py", "data/raw/train", "--codes", str(codes)]
    cmd += ["--files", "configs/eval500.txt", "--slots", str(args.slots), "--stop-after", str(args.hours * 3600)]
    cmd += ["--sync-dir", str(ROOT.parent / "results_repo"), "--job", args.job, "--sync-every", "15"]
    run(cmd, cwd=ROOT, env=env)


if __name__ == "__main__":
    main()
