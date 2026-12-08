"""Kaggle / Colab runner for the combination table: one cell, one call, rows pushed to the `results` branch.

Notebook cell (Kaggle: Add-ons > Secrets "RESULTS_TOKEN", Internet on; Colab: Secrets "RESULTS_TOKEN"):

    import os, subprocess
    try:
        from kaggle_secrets import UserSecretsClient
        os.environ["RESULTS_TOKEN"] = UserSecretsClient().get_secret("RESULTS_TOKEN")
    except ImportError:
        from google.colab import userdata
        os.environ["RESULTS_TOKEN"] = userdata.get("RESULTS_TOKEN")
    os.environ["RESULTS_REPO"] = "OWNER/REPO"
    subprocess.run(["git", "clone", "--depth", "1", f"https://github.com/{os.environ['RESULTS_REPO']}.git", "repo"])
    subprocess.run(["git", "-C", "repo", "pull"])
    !python repo/scripts/notebook_runner.py --runner kaggle-an --hours 11.5

--runner must be unique per notebook (e.g. kaggle-<name>, colab-<name>-1). Run the same cell again
after a session ends: the runner takes codes from the shared queue again (unfinished ones continue).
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
    parser.add_argument("--runner", required=True, help="unique name, e.g. kaggle-an or colab-binh-1")
    parser.add_argument("--hours", type=float, default=11.0, help="stop starting new files after this (session limit)")
    parser.add_argument("--slots", type=int, default=os.cpu_count() or 1)
    parser.add_argument("--engines", default="NB", help="engine letters to take (N first if time is short)")
    args = parser.parse_args(argv)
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
    env = dict(os.environ, BENCH_HOST=args.runner)
    cmd = [uv, "run", "python", "scripts/run_combos.py", "data/raw/train", "--queue", "--runner", args.runner]
    cmd += ["--engines", args.engines, "--files", "configs/eval500.txt", "--slots", str(args.slots)]
    cmd += ["--stop-after", str(args.hours * 3600), "--sync-dir", str(ROOT.parent / "results_repo")]
    cmd += ["--sync-every", "10"]
    run(cmd, cwd=ROOT, env=env)


if __name__ == "__main__":
    main()
