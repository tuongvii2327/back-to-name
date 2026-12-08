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
Two runners must never use the same runner name (they would write the same files).
"""

import os
import random
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BRANCH = "results"
PUSH_TRIES = 25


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


def _repair(path):
    """Undo a half-finished git state (interrupted rebase, stale index.lock) so the next sync can work."""
    gitdir = Path(path) / ".git"
    if (gitdir / "rebase-merge").exists() or (gitdir / "rebase-apply").exists():
        if _git(["rebase", "--abort"], cwd=path, check=False).returncode != 0:
            _git(["rebase", "--quit"], cwd=path, check=False)
    lock = gitdir / "index.lock"
    if lock.exists() and time.time() - lock.stat().st_mtime > 60:
        lock.unlink(missing_ok=True)


def _remoteHasBranch(path):
    out = _git(["ls-remote", "--heads", "origin", BRANCH], cwd=path, check=False)
    return out.returncode == 0 and bool(out.stdout.strip())


def _rebaseOnRemote(path):
    """Replay local commits on the remote branch. Rows being written meanwhile are stashed and put back
    (--autostash). Nothing local is ever thrown away: on failure the rebase is undone and False returned."""
    if not _remoteHasBranch(path):
        return True  # first push will create the branch
    done = _git(["pull", "--rebase", "--autostash", "-q", "origin", BRANCH], cwd=path, check=False)
    if done.returncode == 0:
        return True
    _git(["rebase", "--abort"], cwd=path, check=False)
    print(f"sync: pull failed, will retry ({done.stderr.strip()[:200]})", flush=True)
    return False


def pull(path):
    """Get the newest branch (local commits are replayed on top). Never raises: a failed pull is retried later."""
    try:
        return _pull(path)
    except (subprocess.CalledProcessError, OSError) as exc:
        print(f"sync: pull error, will retry ({exc})", flush=True)
        _repair(path)
        return Path(path)


def _pull(path):
    _repair(path)
    _identity(path)
    if _git(["rev-parse", "--verify", "-q", "HEAD"], cwd=path, check=False).returncode != 0:
        if _remoteHasBranch(path):  # fresh repo, nothing local yet
            _git(["pull", "-q", "origin", BRANCH], cwd=path, check=False)
        return Path(path)
    _git(["add", "-A"], cwd=path, check=False)
    if _git(["diff", "--cached", "--quiet"], cwd=path, check=False).returncode != 0:
        _git(["commit", "-q", "-m", "local rows"], cwd=path, check=False)
    _rebaseOnRemote(path)
    return Path(path)


def _aheadOfRemote(path):
    """True when HEAD has commits the remote branch does not have (or the branch does not exist yet)."""
    if _git(["rev-parse", "--verify", "-q", "HEAD"], cwd=path, check=False).returncode != 0:
        return False
    if not _remoteHasBranch(path):
        return True
    _git(["fetch", "-q", "origin", BRANCH], cwd=path, check=False)
    out = _git(["rev-list", "--count", "FETCH_HEAD..HEAD"], cwd=path, check=False)
    return out.returncode != 0 or out.stdout.strip() != "0"


def push(path, message="results"):
    """Commit everything under path and push; retry with rebase when another runner pushed first.
    Never raises: on any git error it repairs the clone and returns False (rows go out with the next push)."""
    try:
        return _push(path, message)
    except (subprocess.CalledProcessError, OSError) as exc:
        print(f"sync: push error, will retry ({exc})", flush=True)
        _repair(path)
        return False


def _push(path, message):
    _repair(path)
    _identity(path)
    _git(["add", "-A"], cwd=path, check=False)
    if _git(["diff", "--cached", "--quiet"], cwd=path, check=False).returncode != 0:
        done = _git(["commit", "-q", "-m", message], cwd=path, check=False)
        if done.returncode != 0:
            print(f"sync: commit failed, will retry ({(done.stderr or done.stdout).strip()[:200]})", flush=True)
            _repair(path)
            return False
    if not _aheadOfRemote(path):
        return True  # nothing new here (commits made by pull() count as new: they go out now)
    if not _rebaseOnRemote(path):
        time.sleep(2)
    for _ in range(PUSH_TRIES):
        if _git(["push", "-q", "origin", f"HEAD:{BRANCH}"], cwd=path, check=False).returncode == 0:
            return True
        # rejected: another runner pushed first. Every runner writes only its own files, so fetch +
        # rebase is always clean; do it at once (a slow machine that waits only falls further behind)
        time.sleep(random.uniform(0.0, 1.5))
        if _git(["fetch", "-q", "origin", BRANCH], cwd=path, check=False).returncode != 0:
            time.sleep(3)
            continue
        if _git(["rebase", "-q", "--autostash", "FETCH_HEAD"], cwd=path, check=False).returncode != 0:
            _git(["rebase", "--abort"], cwd=path, check=False)
            time.sleep(2)
    print("sync: push failed, results stay local and go out with the next push", flush=True)
    return False


def ownPaths(runner):
    """Pathspecs of the files one queue runner writes (and nobody else does)."""
    return [f":(glob)claims/*/{runner}.json", f":(glob)combos/*/{runner}.csv"]


def pushOwn(path, runner, message="results"):
    """Queue runners: put THIS runner's files on top of the newest remote branch and push, without a rebase
    or a checkout (git plumbing on a temporary index), so one try takes only the network round trips and a
    slow machine still wins its turn when many runners push. Never raises; False = try again later."""
    try:
        return _pushOwn(Path(path), runner, message)
    except (subprocess.CalledProcessError, OSError) as exc:
        print(f"sync: push error, will retry ({exc})", flush=True)
        return False


def _pushOwn(path, runner, message):
    index = path / ".git" / f"index-{runner}"
    env = dict(os.environ, GIT_INDEX_FILE=str(index))
    ident = ["-c", f"user.name={os.environ.get('RESULTS_USER', 'combo-runner')}"]
    ident += ["-c", f"user.email={os.environ.get('RESULTS_EMAIL', 'combo-runner@users.noreply.github.com')}"]
    for _ in range(PUSH_TRIES):
        has_remote = _remoteHasBranch(path)
        if has_remote and _git(["fetch", "-q", "origin", BRANCH], cwd=path, check=False).returncode != 0:
            time.sleep(3)
            continue
        base = ["FETCH_HEAD"] if has_remote else []
        run = lambda args: subprocess.run(["git", *args], cwd=path, capture_output=True, text=True, env=env)  # noqa: E731
        if base:
            run(["read-tree", "FETCH_HEAD"])
        else:
            index.unlink(missing_ok=True)
        run(["add", "-A", "--", *ownPaths(runner)])
        tree = run(["write-tree"]).stdout.strip()
        if base and tree == _git(["rev-parse", "FETCH_HEAD^{tree}"], cwd=path).stdout.strip():
            return True  # nothing of ours is new
        parents = ["-p", "FETCH_HEAD"] if base else []
        commit = _git([*ident, "commit-tree", tree, *parents, "-m", message], cwd=path).stdout.strip()
        if _git(["push", "-q", "origin", f"{commit}:refs/heads/{BRANCH}"], cwd=path, check=False).returncode == 0:
            return True
        time.sleep(random.uniform(0.0, 1.0))  # another runner pushed first: take the new branch and go again
    print("sync: push failed, results stay local and go out with the next push", flush=True)
    return False


def pullView(path):
    """Queue runners: make the clone show the newest remote branch (other runners' claims and rows).
    This runner's own rows live in its staging folder and are copied back before each push. Never raises."""
    try:
        path = Path(path)
        if not _remoteHasBranch(path) or _git(["fetch", "-q", "origin", BRANCH], cwd=path, check=False).returncode:
            return path
        _repair(path)
        if _git(["reset", "-q", "--hard", "FETCH_HEAD"], cwd=path, check=False).returncode != 0:
            _git(["checkout", "-q", "-B", BRANCH, "FETCH_HEAD"], cwd=path, check=False)
    except (subprocess.CalledProcessError, OSError) as exc:
        print(f"sync: pull error, will retry ({exc})", flush=True)
    return Path(path)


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
