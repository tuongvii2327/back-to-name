import json
from pathlib import Path

from scripts.label_plan import makePlan

ROOT = Path(__file__).resolve().parents[1]


def testPlanGivesEveryUnitToExactlyOneMachine():
    configs = json.loads((ROOT / "configs/labels/configs.json").read_text(encoding="utf-8"))["configs"]
    machines = json.loads((ROOT / "configs/labels/machines.json").read_text(encoding="utf-8"))
    files = [f"set_{i:06d}.json" for i in range(30)]
    units, _ = makePlan(configs, machines, files)
    flat = [u for us in units.values() for u in us]
    assert len(flat) == len(set(flat))
    wanted = {f"{c['id']}|{f}" for c in configs if not c.get("external_run") for f in files}
    assert set(flat) == wanted
    cli = {c["id"] for c in configs if c["needs_cli"]}
    assert not any(u.split("|")[0] in cli for u in units["local_00"])


def testSavedPlanHasNoDuplicate():
    plan = json.loads((ROOT / "configs/labels/plan.json").read_text(encoding="utf-8"))
    flat = [u for us in plan["units"].values() for u in us]
    assert len(flat) == len(set(flat)) == 40000
