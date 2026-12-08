"""Git storage of the race (docs/chay-to-hop.md), no working tree, git plumbing only.

Two kinds of refs on the GitHub repo:

    race                      ONE file state.json: plan, stages, claims, done units. Changed only by a
                              transaction: fetch -> change -> commit on top of what was fetched -> push.
                              A push on top of an old head is refused by git (not a fast-forward), so two
                              runners can never both claim the same unit: the loser fetches again and sees
                              the winner's claim. This is the ONLY shared ref, and it changes only on
                              claim / done / release (a few times per runner-hour), never on progress.
    race-runs/<runner>        this runner's files only: rows/<code dir>.csv, crashes.json, beat.json.
                              Pushed by force by its owner alone (orphan commit: no history to grow), so
                              pushes of different runners never meet.

Rows of the old queue (branch `results`) are read too, as one more source, so finished work is kept.
Repository and token: env RESULTS_REPO / RESULTS_TOKEN / RESULTS_URL, like scripts/sync_results.py.
"""

import copy
import csv
import io
import json
import os
import random
import subprocess
import time
from pathlib import Path

STATE_REF = "race"
RUNS_PREFIX = "race-runs/"
LEGACY_REF = "results"
KEEP_FIELDS = ("combo", "file", "valid", "n", "n_max", "WA", "time_s", "host", "cpu_count", "engine_version", "strategy_version")
TRIES = 40


def _git(args, cwd, check=True, env=None, data=None):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=data is None, check=check, env=env, input=data)


class RaceStore:
    def __init__(self, git_dir, url, runner=None, instance=None):
        self.dir = Path(git_dir)
        self.url = url
        self.runner = runner
        self.instance = instance
        self._blobs = {}  # blob sha -> parsed rows (blobs never change)
        self.ident = [
            "-c",
            f"user.name={os.environ.get('RESULTS_USER', 'race-runner')}",
            "-c",
            f"user.email={os.environ.get('RESULTS_EMAIL', 'race-runner@users.noreply.github.com')}",
        ]

    # ---------- setup and fetch ----------

    def init(self):
        if not (self.dir / "HEAD").exists():
            self.dir.mkdir(parents=True, exist_ok=True)
            _git(["init", "-q", "--bare"], cwd=self.dir)
        _git(["remote", "remove", "origin"], cwd=self.dir, check=False)
        _git(["remote", "add", "origin", self.url], cwd=self.dir)
        return self

    def fetchState(self):
        """Fetch the state ref only (cheap, used inside transactions)."""
        spec = f"+refs/heads/{STATE_REF}:refs/remotes/origin/{STATE_REF}"
        return _git(["fetch", "-q", "origin", spec], cwd=self.dir, check=False).returncode == 0

    def fetchAll(self, legacy=True):
        """Fetch the state, every runner branch and (legacy=True) the old `results` branch.
        One spec per ref family, so a family that does not exist yet does not stop the others."""
        specs = [
            f"+refs/heads/{STATE_REF}:refs/remotes/origin/{STATE_REF}",
            f"+refs/heads/{RUNS_PREFIX}*:refs/remotes/origin/{RUNS_PREFIX}*",
        ]
        if legacy:
            specs.append(f"+refs/heads/{LEGACY_REF}:refs/remotes/origin/{LEGACY_REF}")
        ok = _git(["fetch", "-q", "--prune", "origin", *specs], cwd=self.dir, check=False).returncode == 0
        if not ok:  # some ref is missing on the remote: fetch the families one by one
            ok = all(
                [
                    _git(["fetch", "-q", "--prune", "origin", spec], cwd=self.dir, check=False).returncode == 0
                    for spec in specs[1:]
                ]
            )
            self.fetchState()
        return ok

    def _sha(self, ref):
        out = _git(["rev-parse", "--verify", "-q", ref], cwd=self.dir, check=False)
        return out.stdout.strip() if out.returncode == 0 else None

    def _show(self, ref, path):
        out = _git(["show", f"{ref}:{path}"], cwd=self.dir, check=False)
        return out.stdout if out.returncode == 0 else None

    # ---------- state transactions ----------

    def readState(self):
        """(head sha, state dict) of the fetched state ref; (None, None) when it does not exist."""
        head = self._sha(f"refs/remotes/origin/{STATE_REF}")
        if head is None:
            return None, None
        return head, json.loads(self._show(head, "state.json"))

    def _commitState(self, state, parent, message):
        blob = _git(
            ["hash-object", "-w", "--stdin"], cwd=self.dir, data=json.dumps(state, indent=1, sort_keys=True).encode()
        ).stdout
        blob = blob.decode().strip()
        tree = _git(["mktree"], cwd=self.dir, data=f"100644 blob {blob}\tstate.json\n".encode()).stdout.decode().strip()
        parents = ["-p", parent] if parent else []
        return _git([*self.ident, "commit-tree", tree, *parents, "-m", message], cwd=self.dir).stdout.strip()

    def transact(self, change, message):
        """change(state) -> new state (or None = nothing to write). Retried until the push wins.
        Returns the state written (or the unchanged state when change returned None)."""
        for attempt in range(TRIES):
            if not self.fetchState():
                time.sleep(2 + random.random() * 3)
                continue
            head, state = self.readState()
            if state is None:
                raise RuntimeError("no race state yet: run `race.py init` once")
            new = change(copy.deepcopy(state))
            if new is None:
                return state
            commit = self._commitState(new, head, message)
            if _git(["push", "-q", "origin", f"{commit}:refs/heads/{STATE_REF}"], cwd=self.dir, check=False).returncode == 0:
                _git(["update-ref", f"refs/remotes/origin/{STATE_REF}", commit], cwd=self.dir, check=False)
                return new
            time.sleep(random.uniform(0.2, 1.0 + attempt * 0.3))  # someone else won: read again
        raise RuntimeError("state push kept failing")

    def create(self, state, reset=False):
        """Write the first state (or replace it with reset=True)."""
        self.fetchState()
        head, old = self.readState()
        if old is not None and not reset:
            raise RuntimeError("race state already exists (use --reset to start over)")
        commit = self._commitState(state, head, "race: init")
        _git(["push", "-q", "origin", f"{commit}:refs/heads/{STATE_REF}"], cwd=self.dir)
        return state

    # ---------- rows of every runner ----------

    def _tree(self, ref):
        out = _git(["ls-tree", "-r", ref], cwd=self.dir, check=False)
        items = []
        for line in out.stdout.splitlines() if out.returncode == 0 else []:
            meta, path = line.split("\t", 1)
            items.append((meta.split()[2], path))
        return items

    def _readBlobs(self, shas):
        """{sha: text} for blobs not cached yet (one git cat-file --batch call)."""
        need = [s for s in dict.fromkeys(shas) if s not in self._blobs]
        if not need:
            return {}
        out = _git(["cat-file", "--batch"], cwd=self.dir, data=("\n".join(need) + "\n").encode()).stdout
        texts, pos = {}, 0
        for sha in need:
            end = out.index(b"\n", pos)
            size = int(out[pos:end].split()[2])
            texts[sha] = out[end + 1 : end + 1 + size].decode("utf-8")
            pos = end + 1 + size + 1
        return texts

    @staticmethod
    def _parseCsv(text):
        return [{k: r.get(k, "") for k in KEEP_FIELDS} for r in csv.DictReader(io.StringIO(text))]

    def runnerRefs(self):
        out = _git(["for-each-ref", "--format=%(refname)", f"refs/remotes/origin/{RUNS_PREFIX}"], cwd=self.dir, check=False)
        return [line.strip() for line in out.stdout.splitlines() if line.strip()]

    def rows(self, legacy_hosts=()):
        """[(source, row)] of every runner branch, plus the old `results` branch (only hosts starting with one
        of legacy_hosts) and the crash marks (crashes.json -> invalid rows with n = 0)."""
        found = []  # (source, kind, sha)
        for ref in self.runnerRefs():
            name = ref.split(RUNS_PREFIX, 1)[1]
            for sha, path in self._tree(ref):
                if path.startswith("rows/") and path.endswith(".csv"):
                    found.append((name, "csv", sha))
                elif path == "crashes.json":
                    found.append((name, "crash", sha))
        if legacy_hosts and self._sha(f"refs/remotes/origin/{LEGACY_REF}"):
            for sha, path in self._tree(f"refs/remotes/origin/{LEGACY_REF}"):
                host = Path(path).stem
                if path.startswith("combos/") and path.endswith(".csv") and host.startswith(tuple(legacy_hosts)):
                    found.append(("~legacy-" + host, "csv", sha))  # "~" sorts after runner names: new rows win
        texts = self._readBlobs([sha for _, _, sha in found])
        for sha, text in texts.items():
            kind = next(k for _, k, s in found if s == sha)
            self._blobs[sha] = self._parseCsv(text) if kind == "csv" else _crashRows(json.loads(text))
        return [(source, row) for source, _, sha in found for row in self._blobs[sha]]

    def beats(self):
        """{runner: (time, instance)} from beat.json of every runner branch."""
        out = {}
        for ref in self.runnerRefs():
            text = self._show(ref, "beat.json")
            if text:
                beat = json.loads(text)
                out[ref.split(RUNS_PREFIX, 1)[1]] = (float(beat.get("time", 0)), beat.get("instance"))
        return out

    # ---------- this runner's branch ----------

    def restoreOwn(self, staging):
        """Copy this runner's pushed files into an empty / partial staging folder (new machine, same name):
        rows are merged per file, so a force push later never throws earlier rows away."""
        ref = f"refs/remotes/origin/{RUNS_PREFIX}{self.runner}"
        if not self._sha(ref):
            return 0
        restored = 0
        for sha, path in self._tree(ref):
            if not (path.startswith("rows/") or path == "crashes.json"):
                continue
            text = self._readBlobs([sha]).get(sha) or _git(["cat-file", "-p", sha], cwd=self.dir).stdout
            target = Path(staging) / path
            target.parent.mkdir(parents=True, exist_ok=True)
            if path == "crashes.json":
                old = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
                for code, files in json.loads(text).items():
                    old.setdefault(code, {}).update(files)
                target.write_text(json.dumps(old, indent=1), encoding="utf-8")
                continue
            restored += _mergeCsv(target, text)
        return restored

    def pushOwn(self, staging, message="rows"):
        """Force-push the staging folder (rows/, crashes.json, beat.json) as this runner's branch."""
        staging = Path(staging)
        index = self.dir / f"index-{self.runner}"
        env = dict(os.environ, GIT_INDEX_FILE=str(index), GIT_WORK_TREE=str(staging), GIT_DIR=str(self.dir))
        index.unlink(missing_ok=True)
        try:
            subprocess.run(["git", "add", "-A", "."], cwd=staging, env=env, check=True, capture_output=True)
            tree = subprocess.run(
                ["git", "write-tree"], cwd=staging, env=env, check=True, capture_output=True, text=True
            ).stdout.strip()
            commit = _git([*self.ident, "commit-tree", tree, "-m", f"{self.runner}: {message}"], cwd=self.dir).stdout.strip()
            ref = f"refs/heads/{RUNS_PREFIX}{self.runner}"
            ok = _git(["push", "-q", "--force", "origin", f"{commit}:{ref}"], cwd=self.dir, check=False).returncode == 0
        except (subprocess.CalledProcessError, OSError) as exc:
            print(f"race: push of own rows failed, will retry ({exc})", flush=True)
            return False
        if not ok:
            print("race: push of own rows failed, will retry", flush=True)
        return ok


def _crashRows(crashes):
    """crashes.json {code: {file: reason}} -> invalid rows (a crash counts as n = 0)."""
    return [
        {
            "combo": code,
            "file": name,
            "valid": "False",
            "n": "0",
            "n_max": "0",
            "WA": "0",
            "time_s": "0",
            "host": "crash",
            "cpu_count": "",
            "engine_version": "*",
            "strategy_version": "*",
        }
        for code, files in crashes.items()
        for name in files
    ]


def _mergeCsv(target, text):
    """Add rows of `text` whose file is not in `target` yet; returns how many were added."""
    incoming = list(csv.DictReader(io.StringIO(text)))
    if not incoming:
        return 0
    if not target.exists():
        target.write_text(text, encoding="utf-8")
        return len(incoming)
    with open(target, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames
        have = {r["file"] for r in reader}
    new = [r for r in incoming if r["file"] not in have]
    if new:
        with open(target, "a", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
            writer.writerows(new)
    return len(new)
