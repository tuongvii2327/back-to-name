"""Pure logic of the race (successive halving) over combination codes: stages, units, scores, ranking.

No git, no processes: scripts/race_store.py moves the data, scripts/race.py runs the work.

Stage k runs the codes still in the race on the first sizes[k] files of the file order; the best keep[k]
codes go on to stage k + 1. Two metrics (plan["metric"]):
    "ratio" (default, best labels for training): sum(n_eff) / sum(n_max) over the files
    "wa"    (contest score): sum(n_eff * A_set), i.e. the lowest total WA
n_eff = n when the row is valid (and time_s <= timeout_s when timeout_s > 0), else 0.
"""

import math

TIE_EPS = 0.01  # mm2: two totals closer than this are equal (contest rule)


def fileOrder(files, parts=10):
    """Interleaved order: files[0::parts] first, then files[1::parts], ... (the old queue's parts 0, 1, ...),
    so a stage of 37 * j files reuses the parts that are already done."""
    return [f for k in range(parts) for f in files[k::parts]]


def stageFiles(plan, k):
    return plan["files"][: plan["sizes"][k]]


def newFiles(plan, k):
    start = plan["sizes"][k - 1] if k else 0
    return plan["files"][start : plan["sizes"][k]]


def splitEven(items, size):
    """Split into ceil(len / size) blocks of nearly equal length (no tiny last block)."""
    if not items:
        return []
    count = math.ceil(len(items) / size)
    base, extra = divmod(len(items), count)
    out, start = [], 0
    for b in range(count):
        end = start + base + (1 if b < extra else 0)
        out.append(items[start:end])
        start = end
    return out


def unitId(k, code, b):
    return f"{k}:{code}:{b}"


def parseUnit(unit):
    k, code, b = unit.split(":")
    return int(k), code, int(b)


def stageUnits(plan, k, codes):
    """{unit id: [files]} of stage k for these codes (only the files new in this stage)."""
    blocks = splitEven(newFiles(plan, k), plan["block"])
    return {unitId(k, code, b): files for code in codes for b, files in enumerate(blocks)}


def isLate(row, timeout_s):
    return bool(timeout_s) and float(row.get("time_s", 0) or 0) > timeout_s


def effectiveN(row, timeout_s):
    ok = str(row.get("valid")) == "True" and not isLate(row, timeout_s)
    return int(row.get("n", 0) or 0) if ok else 0


def setArea(row):
    """A_set from a row with n > 0 (WA = L * W - n * A_set), else None."""
    n = int(row.get("n", 0) or 0)
    if n <= 0 or str(row.get("valid")) != "True":
        return None
    return (row.get("LW", 6000 * 1500) - float(row["WA"])) / n


def buildTable(rows):
    """rows: iterable of (source, row). One row per (code, file): the row of the first source in sorted order,
    so every reader that sees the same rows picks the same one."""
    table = {}
    for _source, row in sorted(rows, key=lambda item: item[0]):
        table.setdefault((row["combo"], row["file"]), row)
    return table


def areas(table):
    out = {}
    for (_, name), row in table.items():
        area = setArea(row)
        if area is not None:
            out.setdefault(name, area)
    return out


def score(table, code, files, area_of, timeout_s):
    """(sum n_eff * A_set, files with a row, late files, invalid files, total time, sum n_eff, sum n_max)."""
    total = have = late = bad = n_sum = n_max_sum = 0
    seconds = 0.0
    for name in files:
        row = table.get((code, name))
        if row is None:
            continue
        have += 1
        t = float(row.get("time_s", 0) or 0)
        seconds += t
        late += isLate(row, timeout_s)
        bad += str(row.get("valid")) != "True"
        n = effectiveN(row, timeout_s)
        n_sum += n
        n_max_sum += int(row.get("n_max", 0) or 0)
        if n:
            total += n * area_of.get(name, 0.0)
    return total, have, late, bad, seconds, n_sum, n_max_sum


def rank(table, codes, files, timeout_s, metric="ratio"):
    """Codes sorted best first: higher score, then less total time, then code.
    score = n/n_max ratio (metric "ratio") or sum n_eff * A_set (metric "wa", ties within TIE_EPS mm2)."""
    area_of = areas(table)
    out = []
    for code in codes:
        total, have, late, bad, seconds, n_sum, n_max_sum = score(table, code, files, area_of, timeout_s)
        ratio = n_sum / n_max_sum if n_max_sum else 0.0
        value = ratio if metric == "ratio" else total
        out.append(
            {
                "code": code,
                "score": value,
                "ratio": ratio,
                "n": n_sum,
                "n_max": n_max_sum,
                "wa_score": total,
                "files": have,
                "late": late,
                "invalid": bad,
                "time_s": seconds,
            }
        )
    eps = 1e-9 if metric == "ratio" else TIE_EPS
    out.sort(key=lambda r: (-round(r["score"] / eps), r["time_s"], r["code"]))
    return out


def keepBest(ranking, keep, eps=TIE_EPS):
    """First `keep` codes, plus every code tied with the last one kept."""
    if len(ranking) <= keep:
        return [r["code"] for r in ranking]
    cut = ranking[keep - 1]["score"]
    return [r["code"] for i, r in enumerate(ranking) if i < keep or abs(r["score"] - cut) < eps]


def missing(table, codes, files):
    return [(c, f) for c in codes for f in files if (c, f) not in table]
