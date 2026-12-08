"""Rename claims/<code>... and combos/<code>_e.._s.. folders of the `results` branch to case-safe names
(nesting_core.combo.pathName), without checking files out (works on Windows, where two codes that differ
only in case would land in the same folder).

    uv run python scripts/migrate_results_paths.py            # dry run: prints what would change
    uv run python scripts/migrate_results_paths.py --push     # commit on top of the branch and push

Safe to run again: names that are already case-safe are left alone. When an old and a new path would be
the same file, the new one is kept (claims) or the rows are joined (CSV).
"""

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import sync_results  # noqa: E402

from nesting_core.combo import pathName  # noqa: E402

BRANCH = sync_results.BRANCH


def git(args, cwd, stdin=None, env=None):
    done = subprocess.run(["git", *args], cwd=cwd, input=stdin, capture_output=True, check=True, env=env)
    return done.stdout


def newPath(path):
    parts = path.split("/")
    if len(parts) == 3 and parts[0] in ("claims", "combos") and parts[1] != pathName(parts[1]):
        parts[1] = pathName(parts[1])
    return "/".join(parts)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--push", action="store_true")
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "r.git"
        git(["clone", "-q", "--bare", "--single-branch", "--branch", BRANCH, sync_results.repoUrl(), str(repo)], tmp)
        head = git(["rev-parse", BRANCH], repo).decode().strip()
        entries = []  # (mode, sha, path)
        for line in git(["ls-tree", "-r", "-z", BRANCH], repo).split(b"\0"):
            if not line:
                continue
            meta, path = line.split(b"\t", 1)
            mode, _, sha = meta.decode().split()
            entries.append((mode, sha, path.decode()))
        target = {}
        moved = joined = 0
        for mode, sha, path in sorted(entries, key=lambda e: e[2] != newPath(e[2])):  # already-new paths first
            new = newPath(path)
            moved += new != path
            if new in target:
                if new.endswith(".csv"):  # join rows: header once
                    old_text = git(["cat-file", "blob", target[new][1]], repo).decode()
                    add = git(["cat-file", "blob", sha], repo).decode().split("\n", 1)[1]
                    blob = git(["hash-object", "-w", "--stdin"], repo, stdin=(old_text + add).encode()).decode().strip()
                    target[new] = (mode, blob)
                    joined += 1
                continue  # claims: keep the one already there
            target[new] = (mode, sha)
        print(f"{len(entries)} files, {moved} to rename, {joined} CSVs joined")
        if not moved or not args.push:
            return
        index = Path(tmp) / "index"
        env = dict(__import__("os").environ, GIT_INDEX_FILE=str(index))
        info = "".join(f"{mode} {sha}\t{path}\n" for path, (mode, sha) in sorted(target.items()))
        git(["update-index", "--index-info"], repo, stdin=info.encode(), env=env)
        tree = git(["write-tree"], repo, env=env).decode().strip()
        commit = (
            git(
                [
                    "-c",
                    "user.name=combo-runner",
                    "-c",
                    "user.email=combo-runner@users.noreply.github.com",
                    "commit-tree",
                    tree,
                    "-p",
                    head,
                    "-m",
                    "rename result folders to case-safe names",
                ],
                repo,
            )
            .decode()
            .strip()
        )
        git(["push", "-q", "origin", f"{commit}:refs/heads/{BRANCH}"], repo)
        print("pushed", commit[:7], "on top of", head[:7])


if __name__ == "__main__":
    main()
