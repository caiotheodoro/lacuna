"""The recorded reruns of `make sim` and `make rig-smoke` (scripts/repro_record.py) say
what the tree they name holds: the sweep they compared is the committed one, the rig they
ran is the committed rig, and neither says more than its own fields do."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from lacuna.rig.manifest import config_hashes

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "repro"
spec = importlib.util.spec_from_file_location("repro_record", ROOT / "scripts/repro_record.py")
rr = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = rr
spec.loader.exec_module(rr)


def _load(name: str) -> dict:
    path = FIXTURES / name
    if not path.exists():
        pytest.skip(f"no {name} on record")
    text = path.read_text()
    # No path of the machine that ran it, and no user name, is in the record.
    assert "/home/" not in text and "/Users/" not in text
    return json.loads(text)


def test_compare_counts_what_differs_and_reports_identical_as_identical():
    a = {"x": {"y": [1, 2.0, "s"]}, "z": 1}
    assert rr.compare(a, a)["differing"] == 0 and rr.compare(a, a)["max_abs_difference"] is None
    b = {"x": {"y": [1, 2.5, "t"]}, "w": 1}
    d = rr.compare(a, b)
    assert (d["differing"], d["max_abs_difference"]) == (2, 0.5)
    assert (d["only_in_committed"], d["only_in_rerun"]) == (1, 1)


SIM_RECORDS = ("sim_rerun.json", "sim_rerun_checkpointed.json")


def test_the_time_of_a_plain_sweep_is_read_from_its_own_output():
    log = "x [L0] N=200\n\nwrote /somewhere/out.json in 12.5s\n"
    assert rr.timing_from_log(log) == {
        "mode": "serial",
        "jobs": 1,
        "wall_seconds_this_session": 12.5,
    }
    timed = log + "\tUser time (seconds): 11.25\n\tPercent of CPU this job got: 14%\n"
    assert rr.timing_from_log(timed)["gnu_time"] == {"user_seconds": 11.25, "percent_of_cpu": 14.0}
    with pytest.raises(SystemExit):
        rr.timing_from_log("killed before it wrote\n")


@pytest.mark.parametrize("name", SIM_RECORDS)
def test_the_sim_record_is_about_the_committed_sweep_and_is_consistent(name):
    rec = _load(name)
    sim = ROOT / "artifacts" / "sim_coverage.json"
    committed = json.loads(sim.read_text())
    assert rec["committed_sha256"] == rr.sha256(sim)
    assert (rec["reps"], rec["seed"]) == (committed["reps"], committed["seed"])
    d = rec["difference"]
    same = d["differing"] == 0 and d["only_in_committed"] == 0 and d["only_in_rerun"] == 0
    assert rec["byte_identical"] == (rec["committed_sha256"] == rec["rerun_sha256"])
    if rec["byte_identical"]:
        assert same
    assert d["leaves"] == sum(1 for _ in rr.leaves(committed))
    # A record that says how long the rerun took says it of a whole sweep: every
    # replicate is accounted for, resumed or computed, across the sessions it names.
    took = rec.get("timing")
    if took and took["mode"] == "checkpointed":
        total = rec["reps"] * len(committed["scenarios"])
        assert took["replicates"] == total
        assert took["resumed_from_checkpoint"] + took["computed_this_session"] == total
        assert sum(s["replicates"] for s in took["sessions"]) == total
        assert set(took["replicate_cpu_seconds_by_scenario"]) == set(committed["scenarios"])


def test_the_profile_names_every_estimator_the_sweep_scores():
    prof = _load("sim_profile.json")
    committed = json.loads((ROOT / "artifacts" / "sim_coverage.json").read_text())
    assert set(prof["scenarios"]) == set(committed["scenarios"])
    for name, sc in prof["scenarios"].items():
        assert set(sc["by_estimator"]) == set(committed["scenarios"][name]["estimators"]), name
    assert abs(sum(prof["share_by_estimator_family"].values()) - 1) < 0.01
    p = prof["projection"]
    per_rep = prof["cpu_seconds_per_replicate_all_scenarios"]
    assert p["projected_cpu_seconds"] == round(per_rep * p["sweep_reps"], 1)


RIG_RECORDS = sorted(p.name for p in FIXTURES.glob("rig_smoke*.json"))


def test_the_rig_records_on_file_are_the_ones_the_documents_name():
    # docs/REPRODUCE.md names each by its file; a record added or removed is named there.
    assert RIG_RECORDS == ["rig_smoke.json", "rig_smoke_61f205b.json", "rig_smoke_ef56b0e.json"]
    text = (ROOT / "docs" / "REPRODUCE.md").read_text()
    for name in RIG_RECORDS:
        rec = _load(name)
        row = next(ln for ln in text.splitlines() if f"`tests/fixtures/repro/{name}`" in ln)
        assert "`make rig-smoke`" in row and f"`{rec['commit'][:7]}`" in row, name


def test_a_rig_record_made_by_the_makefile_is_named_for_the_commit_it_ran():
    # `make rig-smoke-record` names its file by the short commit (D169); a record on file
    # that was made so carries that commit. The first record predates the target.
    for name in RIG_RECORDS:
        if name != "rig_smoke.json":
            assert name == f"rig_smoke_{_load(name)['commit'][:7]}.json"


def test_the_record_target_times_the_smoke_target_and_records_from_that_same_log():
    recipe = (ROOT / "Makefile").read_text().split("\nrig-smoke-record:", 1)[1].split("\n\n", 1)[0]
    log = "artifacts/rig/runs/smoke.time.log"
    # The run is the Makefile's own target, under GNU time, and its status is the recipe's.
    assert f"/usr/bin/time -v $(MAKE) rig-smoke > {log} 2>&1; s=$$?" in recipe
    assert "exit $$s" in recipe
    # The record is read from the log of that run, and is never written over one on file.
    assert f"scripts/repro_record.py rig-smoke --log {log} --out $(RIG_RECORD_OUT)" in recipe
    assert "test ! -e $(RIG_RECORD_OUT)" in recipe
    # The log is under a folder git ignores: it holds the machine's paths.
    assert "artifacts/rig/runs/" in (ROOT / ".gitignore").read_text().splitlines()


def test_the_time_of_a_rig_smoke_run_is_read_from_a_log_that_shows_it_passed():
    ok = ' "integrity": "ok"\n}\n\tElapsed (wall clock) time (h:mm:ss or m:ss): 0:50.00\n'
    ok += "\tUser time (seconds): 2.5\n\tExit status: 0\n"
    assert rr.rig_timing_from_log(ok) == {
        "command": "make rig-smoke",
        "exit_status": 0,
        "gnu_time": {"elapsed_wall_clock": "0:50.00", "user_seconds": 2.5},
    }
    for broken in (
        ok.replace('"ok"', '"failed"'),
        ok.replace("Exit status: 0", "Exit status: 2"),
        ok.replace("Elapsed (wall clock)", "Elapsed"),
    ):
        with pytest.raises(SystemExit):
            rr.rig_timing_from_log(broken)


def test_the_tree_hashes_of_the_status_are_the_ones_the_run_driver_takes():
    spec = importlib.util.spec_from_file_location("rig_run_for_status", ROOT / "scripts/rig_run.py")
    drv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(drv)
    tree = rr.rig_tree()
    assert tree["source_sha256"] == drv.tree_hash(ROOT, drv.source_files())
    assert tree["driver_sha256"] == drv.sha256_file(ROOT / "scripts" / "rig_run.py")
    rig = ROOT / "rig"
    files = [drv.COMPOSE, rig / "Dockerfile", rig / "requirements.txt", *rig.glob("config/*")]
    assert tree["configs"] == drv.config_hashes(rig, files)
    # A record that ran these is said to have run this tree; change one and it is not.
    rec = {"commit": "c" * 40, **tree}
    assert rr.rig_status(rec, tree) == {"commit": "c" * 40, "ran_this_tree": True, "differs": []}
    for key in tree:
        other = {**rec, key: "x"}
        assert rr.rig_status(other, tree)["differs"] == [key]
        assert rr.rig_status(other, tree)["ran_this_tree"] is False


@pytest.mark.parametrize("name", RIG_RECORDS)
def test_the_rig_smoke_record_ran_the_committed_rig_with_the_pinned_images(name):
    rec = _load(name)
    rig = ROOT / "rig"
    paths = [rig / name for name in rec["configs"]]
    assert rec["configs"] == config_hashes(rig, paths)
    assert rec["source_worktree_dirty"] is False
    pinned = (rig / "compose.yaml").read_text()
    for service in ("backend", "otelcol-gw", "otelcol-node", "agentgateway"):
        assert rec["images"][service] in pinned, service
    # The smoke run is the Makefile's: unstressed.
    assert rec["params"]["condition"] == "none" and rec["params"]["sessions"] == 4
    assert rec["integrity"] == {"ok": True, "problems": []}
    assert set(rec["agent_exit_codes"].values()) == {0}
    h = rec["headline"]
    assert h["actions_in_ledger"] == h["plane_a"]["actions"] + h["plane_b"]["actions"]
    assert h["union_count"] <= h["actions_in_ledger"]
    # The three services built from this repository ran one image.
    assert len({rec["images"][s] for s in ("kernel", "mcp-a", "mcp-b")}) == 1
    took = rec.get("timing")
    if took:
        assert took["command"] == "make rig-smoke" and took["exit_status"] == 0
        assert "elapsed_wall_clock" in took["gnu_time"]
