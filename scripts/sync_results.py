"""Keep combination results in ONE place: the orphan branch `results` of the GitHub repo.

Every runner (local, GitHub Actions, Kaggle, Colab) clones that branch, writes its CSVs under
<platform>/<job>/ and pushes from time to time. Paths never overlap, so pushes from many runners
only need a rebase. A runner that starts again finds its finished files there and goes on.

    uv run python scripts/sync_results.py clone results_repo            # clone (or create) the branch
    uv run python scripts/sync_results.py push results_repo "msg"       # commit + push with retries
    uv run python scripts/sync_results.py pull results_repo             # get everything (to summarize)

Repository and token: env RESULTS_REPO (owner/name, default: the origin of this checkout) and
RESULTS_TOKEN (a token allowed to push to that repo; not needed when git already has credentials).
RESULTS_URL overrides both with a full URL (or a local path, for tests).
"""

import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BRANCH = "results"
PUSH_TRIES = 8


def _git(args, cwd=None, check=True):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=check)


def repoUrl():
    if os.environ.get("RESULTS_URL"):  # full URL or local path (tests)
        return os.environ["RESULTS_URL"]
    token = os.environ.get("RESULTS_TOKEN")
    repo = os.environ.get("RESULTS_REPO")
    if repo is None:
        origin = _git(["remote", "get-url", "origin"], cwd=ROOT).stdout.strip()
        if not token:
            return origin
        repo = origin.split("github.com")[-1].strip(":/").removesuffix(".git")
    auth = f"x-access-token:{token}@" if token else ""
    return f"https://{auth}github.com/{repo}.git"


def clone(path):
    path = Path(path)
    if (path / ".git").exists():
        return pull(path)
    url = repoUrl()
    done = _git(["clone", "--branch", BRANCH, "--single-branch", url, str(path)], check=False)
    if done.returncode != 0:  # branch does not exist yet: start it
        path.mkdir(parents=True, exist_ok=True)
        _git(["init", "-b", BRANCH], cwd=path)
        _git(["remote", "add", "origin", url], cwd=path)
    _identity(path)
    return path


def _identity(path):
    _git(["config", "user.name", os.environ.get("RESULTS_USER", "combo-runner")], cwd=path)
    _git(["config", "user.email", os.environ.get("RESULTS_EMAIL", "combo-runner@users.noreply.github.com")], cwd=path)


def pull(path):
    _git(["pull", "--rebase", "origin", BRANCH], cwd=path, check=False)
    return Path(path)


def push(path, message="results"):
    """Commit everything under path and push; retry with rebase when another runner pushed first."""
    _identity(path)
    _git(["add", "-A"], cwd=path)
    if _git(["diff", "--cached", "--quiet"], cwd=path, check=False).returncode == 0:
        return True
    _git(["commit", "-q", "-m", message], cwd=path)
    for k in range(PUSH_TRIES):
        _git(["pull", "--rebase", "-q", "origin", BRANCH], cwd=path, check=False)
        if _git(["push", "-q", "origin", f"HEAD:{BRANCH}"], cwd=path, check=False).returncode == 0:
            return True
        time.sleep(2 + 3 * k)
    print("sync: push failed, results stay local and go out with the next push", flush=True)
    return False


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) < 2 or argv[0] not in ("clone", "push", "pull"):
        print(__doc__)
        return 2
    action, path = argv[0], argv[1]
    if action == "clone":
        clone(path)
    elif action == "pull":
        pull(path)
    else:
        push(path, argv[2] if len(argv) > 2 else "results")
    return 0


if __name__ == "__main__":
    sys.exit(main())
