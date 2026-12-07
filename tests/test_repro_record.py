"""The recorded reruns of `make sim` and `make rig-smoke` (scripts/repro_record.py) say
what the tree they name holds: the sweep they compared is the committed one, the rig they
ran is the committed rig, and neither says more than its own fields do."""

from __future__ import annotations

import importlib.util
import json
import re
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
    assert RIG_RECORDS == [
        "rig_smoke.json",
        "rig_smoke_2781158.json",
        "rig_smoke_43c0f17.json",
        "rig_smoke_61f205b.json",
        "rig_smoke_7e63ea4.json",
        "rig_smoke_8879672.json",
        "rig_smoke_a729ad9.json",
        "rig_smoke_ef56b0e.json",
        "rig_smoke_f00de30.json",
    ]
    text = (ROOT / "docs" / "REPRODUCE.md").read_text()
    for name in RIG_RECORDS:
        rec = _load(name)
        row = next(ln for ln in text.splitlines() if f"`tests/fixtures/repro/{name}`" in ln)
        assert "`make rig-smoke`" in row and f"`{rec['commit'][:7]}`" in row, name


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
    # A record that ran these is said to have run this tree; change one and it is not,
    # and the status says on which side the change is.
    rec = {"commit": "c" * 40, **tree}
    same = {
        "commit": "c" * 40,
        "ran_this_tree": True,
        "differs": [],
        "same_in_the_containers": True,
        "same_on_the_host": True,
    }
    assert rr.rig_status(rec, tree) == same
    assert set(rr.RIG_INPUTS) == set(tree)
    for key in tree:
        got = rr.rig_status({**rec, key: "x"}, tree)
        assert got["differs"] == [key] and got["ran_this_tree"] is False
        in_containers = rr.RIG_INPUTS[key] == "containers"
        assert got["same_in_the_containers"] is not in_containers
        assert got["same_on_the_host"] is in_containers
    # Running this tree is about the four hashes, not the commit: both are said.
    assert rr.rig_status(rec, tree, "c" * 40) == {**same, "commit_is_head": True}
    assert rr.rig_status(rec, tree, "d" * 40) == {**same, "commit_is_head": False}


def test_what_the_status_calls_host_side_never_enters_the_image():
    # The status says a record differing in the driver or the lock file alone ran the
    # containers this tree would. That holds while the image is built from the hashed
    # requirements and `src` and nothing else, and compose mounts only rig/config and
    # the run's own files.
    rig = ROOT / "rig"
    build = (rig / "Dockerfile").read_text()
    copies = [ln.split()[1] for ln in build.splitlines() if ln.startswith(("COPY", "ADD"))]
    assert copies == ["rig/requirements.txt", "src"]
    assert "uv.lock" not in build and "scripts" not in build
    lines = (rig / "compose.yaml").read_text().splitlines()
    compose = "\n".join(ln for ln in lines if not ln.lstrip().startswith("#"))
    assert "uv.lock" not in compose and "rig_run" not in compose
    mounts = re.findall(r"^\s*(?:volumes: \[\"|- )(\S+?):/", compose, re.M)
    assert mounts and all(m.startswith(("./config/", "${RUN_DIR:?}/")) for m in mounts), mounts
    assert {"containers", "host"} == set(rr.RIG_INPUTS.values())


def test_the_status_report_says_what_it_compared_and_what_it_did_not():
    tree = rr.rig_tree()
    records = rr.rig_records()
    report = rr.rig_status_report(records, tree, "e" * 40)
    assert set(report["records"]) == set(RIG_RECORDS)
    assert report["compared"] == rr.RIG_INPUTS and report["not_compared"] == rr.NOT_COMPARED
    assert "nothing is started" in report["not_compared"][0]
    by = report["records"]
    assert report["a_record_ran_this_tree"] is any(s["ran_this_tree"] for s in by.values())
    assert not any(s["commit_is_head"] for s in by.values())
    for s in by.values():
        assert s["ran_this_tree"] is (s["same_in_the_containers"] and s["same_on_the_host"])
    # With no record of these inputs the command exits 1, and with one it exits 0.
    none = rr.rig_status_report({"r": {"commit": "c" * 40}}, tree, "e" * 40)
    assert none["a_record_ran_this_tree"] is False
    assert none["a_record_ran_these_containers"] is False
    host_only = {"commit": "c" * 40, **tree, "lock_sha256": "x"}
    part = rr.rig_status_report({"r": host_only}, tree, "e" * 40)
    assert part["a_record_ran_this_tree"] is False
    assert part["a_record_ran_these_containers"] is True


def test_the_records_of_the_two_integrated_tips_ran_one_set_of_containers():
    # What D164 and D173 say of the two: the lock file is the only thing that moved.
    a, b = _load("rig_smoke_ef56b0e.json"), _load("rig_smoke_61f205b.json")
    for key in ("source_sha256", "driver_sha256", "configs", "images", "params", "headline"):
        assert a[key] == b[key], key
    assert a["lock_sha256"] != b["lock_sha256"]


def test_the_record_of_the_wave_6_tip_ran_what_the_one_of_the_wave_5_tip_ran():
    # What D184 says: between the two tips nothing a run hashes moved, the lock file
    # included, and the image built and the counts printed are the same.
    a, b = _load("rig_smoke_61f205b.json"), _load("rig_smoke_7e63ea4.json")
    assert a["commit"] != b["commit"]
    keys = ("source_sha256", "driver_sha256", "lock_sha256", "configs", "images", "params")
    for key in (*keys, "headline", "integrity", "agent_exit_codes"):
        assert a[key] == b[key], key


def test_the_record_of_the_wave_7_tip_ran_what_the_one_of_the_wave_6_tip_ran():
    # What D187 says: between the two tips nothing a run hashes moved, and the image
    # built and the counts printed are the same. One attempt at this tip, kept.
    a, b = _load("rig_smoke_7e63ea4.json"), _load("rig_smoke_f00de30.json")
    assert a["commit"] != b["commit"]
    keys = ("source_sha256", "driver_sha256", "lock_sha256", "configs", "images", "params")
    for key in (*keys, "headline", "integrity", "agent_exit_codes"):
        assert a[key] == b[key], key
    assert b["source_worktree_dirty"] is False
    assert b["timing"]["command"] == "make rig-smoke" and b["timing"]["exit_status"] == 0
    assert "One attempt" in b["note"] and "not a release holder" in b["note"]
    assert not (FIXTURES / "rig_failed_f00de30.json").exists()


def test_the_record_of_the_first_wave_9_holder_ran_what_the_one_of_the_wave_7_tip_ran():
    # What D213 says: between the two nothing a run hashes moved, and the image built
    # and the counts printed are the same. One attempt at this holder, kept.
    a, b = _load("rig_smoke_f00de30.json"), _load("rig_smoke_a729ad9.json")
    assert a["commit"] != b["commit"] and b["commit"].startswith("a729ad9")
    keys = ("source_sha256", "driver_sha256", "lock_sha256", "configs", "images", "params")
    for key in (*keys, "headline", "integrity", "agent_exit_codes"):
        assert a[key] == b[key], key
    assert b["source_worktree_dirty"] is False
    assert b["timing"]["command"] == "make rig-smoke" and b["timing"]["exit_status"] == 0
    assert not (FIXTURES / "rig_failed_a729ad9.json").exists()


def test_the_record_of_the_first_wave_12_holder_ran_what_the_one_of_the_wave_9_holder_ran():
    # What D248 says: between the two nothing a run hashes moved, and the image built
    # and the counts printed are the same. One attempt at this holder, kept.
    a, b = _load("rig_smoke_a729ad9.json"), _load("rig_smoke_8879672.json")
    assert a["commit"] != b["commit"] and b["commit"].startswith("8879672")
    keys = ("source_sha256", "driver_sha256", "lock_sha256", "configs", "images", "params")
    for key in (*keys, "headline", "integrity", "agent_exit_codes"):
        assert a[key] == b[key], key
    assert b["source_worktree_dirty"] is False
    assert b["timing"]["command"] == "make rig-smoke" and b["timing"]["exit_status"] == 0
    assert not (FIXTURES / "rig_failed_8879672.json").exists()


def test_the_record_of_the_first_wave_14_holder_ran_what_the_one_of_the_wave_12_holder_ran():
    # D273: nothing a run hashes moved between the two. One attempt, kept.
    a, b = _load("rig_smoke_8879672.json"), _load("rig_smoke_43c0f17.json")
    assert a["commit"] != b["commit"] and b["commit"].startswith("43c0f17")
    keys = ("source_sha256", "driver_sha256", "lock_sha256", "configs", "images", "params")
    for key in (*keys, "headline", "integrity", "agent_exit_codes"):
        assert a[key] == b[key], key
    assert b["source_worktree_dirty"] is False
    assert b["timing"]["command"] == "make rig-smoke" and b["timing"]["exit_status"] == 0
    assert not (FIXTURES / "rig_failed_43c0f17.json").exists()


def test_a_release_holder_moves_nothing_a_rig_record_is_compared_on():
    # D187. A holder is a release commit plus the two records about it and no other
    # change (D148). Neither file is one a run hashes, is copied into the image, is
    # mounted by compose, or is read by the driver or the rig's source. So making the
    # holder leaves `ran_this_tree` of every record as it was; `commit_is_head` alone
    # turns false, since the holder is a later commit than the one a record names.
    spec = importlib.util.spec_from_file_location("rb_", ROOT / "scripts/release_bundle.py")
    rb = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = rb
    spec.loader.exec_module(rb)
    holder = [Path(p) for p in rb.NOT_PACKED]
    assert sorted(p.as_posix() for p in holder) == [
        "artifacts/release/manifest.json",
        "artifacts/release/rehearsal.json",
    ]
    assert all((ROOT / p).is_file() for p in holder)
    hashed = [Path("src"), Path("rig"), Path("scripts/rig_run.py"), Path("uv.lock")]
    for p in holder:
        assert not any(p == h or h in p.parents for h in hashed), p
    # The four things compared are exactly the ones those paths hold.
    tree = rr.rig_tree()
    assert set(tree) == set(rr.RIG_INPUTS)
    assert all(not name.startswith("..") and "artifacts" not in name for name in tree["configs"])
    readers = [ROOT / "scripts" / "rig_run.py", ROOT / "rig" / "Dockerfile"]
    readers += [ROOT / "rig" / "compose.yaml", *(ROOT / "src" / "lacuna" / "rig").rglob("*.py")]
    for f in readers:
        assert "artifacts/release" not in f.read_text(), f
    # The status of a record of this tree, read at the record's commit and at a later one.
    rec = {"commit": "c" * 40, **tree}
    at_it, later = rr.rig_status(rec, tree, "c" * 40), rr.rig_status(rec, tree, "d" * 40)
    assert at_it["commit_is_head"] is True and later["commit_is_head"] is False
    assert {k: v for k, v in at_it.items() if k != "commit_is_head"} == {
        k: v for k, v in later.items() if k != "commit_is_head"
    }
    assert later["ran_this_tree"] is True


def test_a_failed_run_is_read_as_failed_and_a_passed_one_is_refused():
    failed = "Traceback\nRuntimeError: x\nCommand exited with non-zero status 2\n"
    failed += "\tUser time (seconds): 3.5\n"
    failed += "\tElapsed (wall clock) time (h:mm:ss or m:ss): 6:00.00\n\tExit status: 2\n"
    assert rr.rig_failure_from_log(failed) == {
        "command": "make rig-smoke",
        "exit_status": 2,
        "gnu_time": {"elapsed_wall_clock": "6:00.00", "user_seconds": 3.5},
    }
    for passed in (
        failed.replace("Exit status: 2", "Exit status: 0"),
        ' "integrity": "ok"\n' + failed,
        failed.replace("Elapsed (wall clock)", "Elapsed"),
        failed.replace("\tExit status: 2\n", ""),
    ):
        with pytest.raises(SystemExit):
            rr.rig_failure_from_log(passed)
    # And the passing reader refuses the failed log: one log is one or the other.
    with pytest.raises(SystemExit):
        rr.rig_timing_from_log(failed)


def test_a_failed_run_is_written_from_its_own_files_and_never_among_the_records(tmp_path):
    run, log = tmp_path / "smoke", tmp_path / "smoke.log"
    run.mkdir()
    manifest = {
        "commit": "c" * 40,
        "dirty": False,
        **rr.rig_tree(),
        "images": {"kernel": "sha256:x"},
        "params": {"condition": "none"},
        "warmup_s": {"agent-a": 0.5},
    }
    (run / "manifest.json").write_text(json.dumps(manifest))
    problems = {"ok": False, "problems": ["the run driver stopped: RuntimeError: x"]}
    (run / "events.json").write_text(json.dumps({"integrity": problems}))
    home = "/" + "home" + "/"  # a traceback's path, as a failed run's log holds one
    log.write_text(
        f'File "{home}someone/scripts/rig_run.py", line 1\n'
        "\tElapsed (wall clock) time (h:mm:ss or m:ss): 1:00.00\n\tExit status: 2\n"
    )
    rec = rr.rig_failed_record(run, "a note", log)
    assert rec["integrity"] == problems and rec["timing"]["exit_status"] == 2
    assert rec["reached_the_start"] is False and rec["summary_written"] is False
    assert "headline" not in rec and "agent_exit_codes" not in rec
    assert "/home/" not in json.dumps(rec)  # the traceback's paths are not kept
    # The status compares it with the tree as it would a record; it is not given one.
    assert rr.rig_status(rec)["ran_this_tree"] is True
    assert not any(name.startswith("rig_failed") for name in rr.rig_records())
    # A run whose integrity check is ok is not a failed run, whatever the log says.
    (run / "events.json").write_text(json.dumps({"integrity": {"ok": True, "problems": []}}))
    with pytest.raises(SystemExit):
        rr.rig_failed_record(run, None, log)
    # The command writes only under the failed name.
    with pytest.raises(SystemExit):
        rr.main(["rig-failed", "--run", str(run), "--log", str(log), "--out", "rig_smoke_x.json"])


FAILED_RUNS = sorted(p.name for p in FIXTURES.glob("rig_failed_*.json"))


def test_the_failed_runs_on_file_are_the_ones_the_documents_name():
    assert FAILED_RUNS == ["rig_failed_7e63ea4.json"]
    text = (ROOT / "docs" / "REPRODUCE.md").read_text()
    for name in FAILED_RUNS:
        rec = _load(name)
        row = next(ln for ln in text.splitlines() if f"`tests/fixtures/repro/{name}`" in ln)
        assert "`make rig-smoke`" in row and f"`{rec['commit'][:7]}`" in row, name
        assert "did not pass" in row, name


def test_the_failed_attempt_at_the_wave_6_tip_is_of_the_inputs_that_then_passed():
    # D184: the first attempt stopped before its start, the second passed, and nothing
    # a run hashes differs between them. So the failure is not of a changed input.
    failed, passed = _load("rig_failed_7e63ea4.json"), _load("rig_smoke_7e63ea4.json")
    keys = ("commit", "source_sha256", "driver_sha256", "lock_sha256", "configs", "images")
    for key in (*keys, "params", "source_worktree_dirty"):
        assert failed[key] == passed[key], key
    assert failed["integrity"]["ok"] is False and len(failed["integrity"]["problems"]) == 1
    assert "originators were not up before the start" in failed["integrity"]["problems"][0]
    # It stopped before any session: no start, no summary, so no count to report.
    assert failed["reached_the_start"] is False and failed["summary_written"] is False
    assert "headline" not in failed
    assert failed["timing"]["command"] == "make rig-smoke"
    assert failed["timing"]["exit_status"] != 0
    assert "rig_failed_7e63ea4.json" in passed["note"]
    assert "rig_smoke_7e63ea4.json" in failed["note"]


def test_the_record_target_refuses_an_uncommitted_change_and_keeps_no_failed_run():
    recipe = (ROOT / "Makefile").read_text().split("\nrig-smoke-record:", 1)[1].split("\n\n", 1)[0]
    assert "git status --porcelain -- src rig scripts uv.lock" in recipe
    assert "/usr/bin/time -v $(MAKE) --no-print-directory rig-smoke" in recipe
    assert "test ! -e $(RIG_RECORD_OUT)" in recipe
    assert "no record written" in recipe and "repro_record.py rig-smoke --log" in recipe
    status = (ROOT / "Makefile").read_text().split("\nrig-status:", 1)[1].split("\n\n", 1)[0]
    assert status.split("\n", 1)[1].strip() == "uv run python scripts/repro_record.py rig-status"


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
