"""Split every distinct combination code into job files, one per runner, so all runners end together.

    uv run python scripts/plan_jobs.py --colab-slots 8            # writes jobs/<platform>/... + jobs/plan.md

Runners (defaults = the team's machines):
    local             1 runner,  --local-slots cores (this PC)
    gh/a<k>/job_XX    --gh-accounts x --gh-jobs runners, --gh-slots cores each (GitHub Actions, 4 vCPU)
    kaggle/k<k>       --kaggle runners, --kaggle-slots cores each
    colab/c<k>        --colab runners, --colab-slots cores each (measure os.cpu_count() on the runtime first)

A code goes to the runner that would finish earliest with it (load / slots), heaviest codes first.
The cost of a code = estimated seconds per file x cores it keeps busy (scripts/run_combos.slotsFor).
Re-running this script with other numbers moves codes between runners: do it before the runs start.
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from list_combos import estimateSeconds  # noqa: E402
from run_combos import slotsFor  # noqa: E402

from nesting_core.combo import allCodes, uniqueCodes  # noqa: E402

JOBS = ROOT / "jobs"


def runners(args):
    out = [("local", args.local_slots)] if args.local_slots else []
    out += [(f"gh/a{a}/job_{j:02d}", args.gh_slots) for a in range(1, args.gh_accounts + 1) for j in range(1, args.gh_jobs + 1)]
    out += [(f"kaggle/k{k}", args.kaggle_slots) for k in range(1, args.kaggle + 1)]
    out += [(f"colab/c{k}", args.colab_slots) for k in range(1, args.colab + 1)]
    return out


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--files", type=int, default=500, help="files per code (for the hour estimate)")
    parser.add_argument("--local-slots", type=int, default=14)
    parser.add_argument("--gh-accounts", type=int, default=5)
    parser.add_argument("--gh-jobs", type=int, default=20, help="parallel jobs per GitHub account (free plan: 20)")
    parser.add_argument("--gh-slots", type=int, default=4)
    parser.add_argument("--kaggle", type=int, default=5)
    parser.add_argument("--kaggle-slots", type=int, default=4)
    parser.add_argument("--colab", type=int, default=5)
    parser.add_argument("--colab-slots", type=int, default=8)
    parser.add_argument("--engines", default="NB")
    args = parser.parse_args(argv)
    every = allCodes(args.engines)
    same = uniqueCodes(every)
    codes = [c for c in every if c not in same]
    jobs = [{"name": n, "slots": s, "load": 0.0, "codes": []} for n, s in runners(args)]

    def cost(code):
        return estimateSeconds(code) * slotsFor(code)

    for code in sorted(codes, key=lambda c: (-cost(c), c)):
        fits = [j for j in jobs if j["slots"] >= slotsFor(code)]
        target = min(fits, key=lambda j: ((j["load"] + cost(code)) / j["slots"], j["name"]))
        target["load"] += cost(code)
        target["codes"].append(code)
    for old in JOBS.rglob("*.txt"):
        old.unlink()
    lines = [
        "# Phân job chạy bảng tổ hợp",
        "",
        f"{len(codes)} mã khác nhau × {args.files} file. Sinh bằng `uv run python scripts/plan_jobs.py` "
        f"(local {args.local_slots} nhân, GitHub {args.gh_accounts}×{args.gh_jobs}×{args.gh_slots}, "
        f"Kaggle {args.kaggle}×{args.kaggle_slots}, Colab {args.colab}×{args.colab_slots}).",
        "",
        "| Runner | Nhân | Số mã | Giờ ước tính (chạy liên tục) |",
        "|---|---|---|---|",
    ]
    for j in jobs:
        path = JOBS / f"{j['name']}.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(j["codes"]) + "\n", encoding="utf-8")
        hours = j["load"] * args.files / j["slots"] / 3600
        j["hours"] = hours
        lines.append(f"| `{j['name']}` | {j['slots']} | {len(j['codes'])} | {hours:.1f} |")
    total = sum(j["load"] for j in jobs) * args.files / 3600
    worst = max(j["hours"] for j in jobs)
    lines += ["", f"Tổng ≈ {total:,.0f} giờ-nhân; runner lâu nhất ≈ {worst:.1f} giờ."]
    (JOBS / "plan.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(codes)} codes -> {len(jobs)} runners; total {total:,.0f} core-hours; longest runner {worst:.1f} h")


if __name__ == "__main__":
    main()
