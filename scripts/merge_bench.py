"""Merge shard CSVs from scripts/engine_smoke.py into one CSV and print a Markdown summary.

    uv run python scripts/merge_bench.py parts/ --out results/run.csv --summary summary.md

The merged file is named from the version codes found in the rows:
results/run.csv -> results/run_e002_s001.csv. Mixed codes are an error.
"""

import argparse
import csv
import statistics
from pathlib import Path


def readRows(folder):
    rows = []
    for path in sorted(folder.rglob("*.csv")):
        with open(path, encoding="utf-8") as handle:
            rows.extend(csv.DictReader(handle))
    return rows


def summarize(rows, time_limit_s=100.0, hard_limit_s=120.0):
    n = [int(r["n"]) for r in rows]
    n_max = [int(r["n_max"]) for r in rows]
    times = [float(r["time_s"]) for r in rows]
    return {
        "files": len(rows),
        "invalid": sum(r["valid"] != "True" for r in rows),
        "n_zero": sum(v == 0 for v in n),
        "n_mean": statistics.mean(n),
        "n_total": sum(n),
        "ratio_mean": statistics.mean(a / b for a, b in zip(n, n_max, strict=True) if b > 0),
        "util_mean": statistics.mean(float(r["util"]) for r in rows),
        "time_mean": statistics.mean(times),
        "time_max": max(times),
        "time_limit": time_limit_s,
        "over_time_limit": sum(t > time_limit_s for t in times),
        "over_hard_limit": sum(t > hard_limit_s for t in times),
        "place_ms_median": statistics.median(float(r["place_ms"]) for r in rows),
    }


def toMarkdown(info, stats, rows):
    lines = [
        f"## Benchmark e{info['engine_version']} s{info['strategy_version']} ({info['strategy']})",
        "",
        f"engine `{info['engine']}` · scorer `{info['scorer']}` · commit `{info['git_commit']}` · "
        f"time limit {info['time_limit']} s",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Files | {stats['files']} |",
        f"| Invalid (checker) | {stats['invalid']} |",
        f"| n = 0 | {stats['n_zero']} |",
        f"| n mean / total | {stats['n_mean']:.3f} / {stats['n_total']} |",
        f"| n / n_max | {stats['ratio_mean']:.3f} |",
        f"| Utilization | {stats['util_mean']:.3f} |",
        f"| Time mean / max (s) | {stats['time_mean']:.1f} / {stats['time_max']:.1f} |",
        f"| Files > {stats['time_limit']:g} s / > 120 s | {stats['over_time_limit']} / {stats['over_hard_limit']} |",
        f"| Place median (ms) | {stats['place_ms_median']:.0f} |",
    ]
    bad = [r for r in rows if r["valid"] != "True"]
    if bad:
        lines += ["", "### Invalid files", ""]
        lines += [f"- `{r['file']}`: {r['first_error']}" for r in bad[:30]]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("parts", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--summary", type=Path, default=None)
    args = parser.parse_args()
    rows = readRows(args.parts)
    if not rows:
        raise SystemExit("no shard rows found")
    codes = {(r["engine_version"], r["strategy"], r["strategy_version"]) for r in rows}
    if len(codes) != 1:
        raise SystemExit(f"mixed version codes in shards: {sorted(codes)}")
    rows.sort(key=lambda r: r["file"])
    info = rows[0]
    out = args.out.with_name(f"{args.out.stem}_e{info['engine_version']}_s{info['strategy_version']}{args.out.suffix}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    text = toMarkdown(info, summarize(rows, float(info["time_limit"])), rows)
    print(text)
    print("wrote", out)
    if args.summary:
        args.summary.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
