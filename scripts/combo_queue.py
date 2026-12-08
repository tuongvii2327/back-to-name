"""Shared work queue for the combination table, kept in the `results` branch (no server needed).

Every runner only writes its OWN files, so pushes from many runners never conflict:
    claims/<code>/<runner>.json             {"since", "time", "done"}: this runner works on / finished the code
    combos/<code>_e<E>_s<S>/<runner>.csv    rows of the files this runner finished for that code

Rules:
- A code is finished when the union of its CSVs has a row for every file (or a claim says done).
- The owner of a code is the live claim (heartbeat newer than LEASE_S) with the oldest `since`.
  A runner writes its claim, pushes, pulls and keeps the code only if it is the owner; otherwise it
  deletes its claim and tries the next code. Two runners asking at the same time: one wins.
- A runner refreshes `time` on every push. A runner that sleeps, is closed or loses its session stops
  refreshing; after LEASE_S its code is free and the next runner continues from the first file that
  has no row yet (in any runner's CSV).
"""

import csv
import json
import shutil
import time
from pathlib import Path

import sync_results

LEASE_S = 45 * 60
PULL_EVERY_S = 60


class ComboQueue:
    def __init__(self, repo_dir, runner, codes, files, dir_name, staging):
        """codes: every code, in the order to hand out; files: names every code must run; dir_name(code);
        staging: folder OUTSIDE the git clone where bench writes this runner's rows (copied in at each push,
        so git never sees a file that is being written)."""
        self.repo = Path(repo_dir)
        self.staging = Path(staging)
        self.runner = runner
        self.codes = list(codes)
        self.files = list(files)
        self.dir_name = dir_name
        self.mine = {}  # code -> since
        self._pulled = 0.0
        # a new session of the same runner (fresh staging folder): start from its rows already pushed
        for path in (self.repo / "combos").glob(f"*/{runner}.csv"):
            local = self.staging / "combos" / path.parent.name / path.name
            if not local.exists():
                local.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, local)

    # ---------- paths and reads ----------

    def codeDir(self, code):
        return self.repo / "combos" / self.dir_name(code)

    def myCsv(self, code):
        return self.staging / "combos" / self.dir_name(code) / f"{self.runner}.csv"

    def claimPath(self, code, runner=None):
        return self.repo / "claims" / code / f"{runner or self.runner}.json"

    def doneFiles(self, code):
        done = set()
        paths = list(self.codeDir(code).glob("*.csv"))
        if self.myCsv(code).exists():
            paths.append(self.myCsv(code))
        for path in paths:
            with open(path, newline="", encoding="utf-8") as handle:
                done |= {row["file"] for row in csv.DictReader(handle)}
        return done

    def todoFiles(self, code):
        done = self.doneFiles(code)
        return [f for f in self.files if f not in done]

    def claims(self, code):
        out = {}
        for path in (self.repo / "claims" / code).glob("*.json"):
            try:
                out[path.stem] = json.loads(path.read_text(encoding="utf-8"))
            except ValueError:
                continue
        return out

    def isFinished(self, code):
        if any(c.get("done") for c in self.claims(code).values()):
            return True
        return not self.todoFiles(code)

    def owner(self, code, now=None):
        """Runner holding the code now (oldest live claim), or None."""
        now = now or time.time()
        claims = self.claims(code).items()
        live = [(float(c.get("since", 0)), r) for r, c in claims if now - float(c.get("time", 0)) <= LEASE_S]
        return min(live)[1] if live else None

    # ---------- writes (own files only) ----------

    def writeClaim(self, code, done=False):
        path = self.claimPath(code)
        path.parent.mkdir(parents=True, exist_ok=True)
        since = self.mine.get(code, time.time())
        path.write_text(json.dumps({"since": since, "time": time.time(), "done": done}), encoding="utf-8")

    def dropClaim(self, code):
        self.claimPath(code).unlink(missing_ok=True)

    # ---------- queue ----------

    def pull(self, force=False):
        if force or time.time() - self._pulled > PULL_EVERY_S:
            sync_results.pull(self.repo)
            self._pulled = time.time()

    def isFree(self, code, now):
        if code in self.mine or self.isFinished(code):
            return False
        holder = self.owner(code, now)
        return holder is None or holder == self.runner

    def claim(self, fits):
        """Claim the first free code with fits(code) True; None when nothing fits now."""
        tried = set()
        for _ in range(8):
            self.pull()
            now = time.time()
            code = next((c for c in self.codes if c not in tried and fits(c) and self.isFree(c, now)), None)
            if code is None:
                return None
            self.mine[code] = now
            self.writeClaim(code)
            sync_results.push(self.repo, f"{self.runner}: claim {code}")
            self.pull(force=True)
            if self.owner(code) == self.runner:
                return code
            del self.mine[code]  # someone claimed it first
            self.dropClaim(code)
            sync_results.push(self.repo, f"{self.runner}: give up {code}")
            tried.add(code)
        return None

    def lost(self, code):
        """True when another runner owns a code this runner is still running (it slept past its lease)."""
        holder = self.owner(code)
        return holder is not None and holder != self.runner

    def stage(self):
        """Copy this runner's CSVs from the staging folder into the git clone (before a push)."""
        for path in (self.staging / "combos").glob(f"*/{self.runner}.csv"):
            target = self.repo / "combos" / path.parent.name / path.name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)

    def heartbeat(self):
        for code in self.mine:
            self.writeClaim(code)

    def finish(self, code):
        """Code stopped here: mark done when every file has a row, else release it for others."""
        self.mine.pop(code, None)
        self.stage()
        if not self.todoFiles(code):
            self.writeClaim(code, done=True)
        else:
            self.dropClaim(code)

    def remaining(self):
        return [c for c in self.codes if not self.isFinished(c)]
