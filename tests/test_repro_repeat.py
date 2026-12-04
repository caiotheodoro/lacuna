"""Two reports of a clone set beside one another (scripts/repro_repeat.py, D253).

Every report here is made in the test: no clone is run. The reports of this
repository are read once, to hold that none is a copy of another of its commit.
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import repro_repeat as rr  # noqa: E402

COMMIT = "a" * 40
READING = {
    "shards_tests": "2 passed",
    "tests": "TESTS: PASS (2 passed, 0 skipped, all 2 collected, in 1 shares)",
    "built_files": 2,
    "built_digest_without_card": "d" * 64,
}


def _report(seconds: float = 10.0, dataset: bool = True, reading: bool = True) -> dict:
    steps = [
        {"step": "install", "command": "make install", "status": "passed", "exit_status": 0},
        {
            "step": "test",
            "command": "make test",
            "status": "passed",
            "exit_status": 0,
            "output_tail": [
                "dataset mutation tests, run in shares: 4 passed, 0 skipped, all 4 collected, "
                f"in 2 shares, {int(seconds)} s",
                f"30 passed, 2 skipped in {seconds}s (0:00:10)",
            ],
            "pytest": {"marks": 32, "failure_marks": 0, "error_marks": 0},
        },
        {
            "step": "repro-headline",
            "command": "uv run python scripts/repro_headline.py",
            "status": "passed",
            "exit_status": 0,
            "headline": {"outcome": "envelope", "drift_within_envelope": ["a.b"], "failures": []},
        },
    ]
    if dataset:
        step = {"step": "dataset", "command": "make dataset", "status": "passed", "exit_status": 0}
        steps.append(step | {"changed": []} | ({"dataset": dict(READING)} if reading else {}))
    for i, s in enumerate(steps):
        s["seconds"] = seconds + i
    return {
        "commit": COMMIT,
        "verdict": "reproduced",
        "exit_status": 0,
        "scope": [s["step"] for s in steps],
        "not_requested": [] if dataset else ["dataset"],
        "steps": steps,
        "machine": {"system": "Linux", "machine": "x86_64"},
        "environment": {"python": "3.15.2", "numpy": "2.0"},
        "load": {"cpus": 8, "before": [0.1, 0.1, 0.1], "quiet_at_start": True},
        "disclosed": [],
    }


def test_two_runs_that_hold_the_same_results_agree_and_their_seconds_are_not_judged():
    r = rr.compare([("a.json", _report(10.0)), ("b.json", _report(300.0))])
    assert r["verdict"] == "agree" and rr.EXIT["agree"] == 0
    assert r["results_differ"] == [] and r["results_absent_in_some"] == []
    # The counts were compared without the seconds printed beside them.
    assert "test: counted" in r["results_same"]
    assert "test: dataset mutation tests" in r["results_same"]
    assert "dataset: built_digest_without_card" in r["results_same"]
    assert r["seconds"]["test"] == {"a.json": 11.0, "b.json": 301.0}
    assert r["dataset_step"] == "passed in every report"
    assert r["dataset_reading_in"] == ["a.json", "b.json"]
    assert "not judged" in "\n".join(rr.lines(r))


@pytest.mark.parametrize(
    "change, names",
    [
        (lambda b: b.update(verdict="failed"), "verdict"),
        (lambda b: b["steps"][1].update(status="failed", exit_status=2), "test: status"),
        (
            lambda b: b["steps"][1]["output_tail"].__setitem__(1, "29 passed, 3 skipped in 9s"),
            "test: counted",
        ),
        (lambda b: b["steps"][2]["headline"].update(outcome="exact"), "repro-headline: outcome"),
        (
            lambda b: b["steps"][2]["headline"].update(drift_within_envelope=["a.c"]),
            "repro-headline: cells inside the envelope",
        ),
        (
            lambda b: b["steps"][3]["dataset"].update(built_digest_without_card="e" * 64),
            "dataset: built_digest_without_card",
        ),
        (lambda b: b["steps"][3].update(changed=[" M uv.lock"]), "dataset: changed"),
    ],
)
def test_a_result_that_differs_is_named_with_both_values(change, names):
    second = _report(20.0)
    change(second)
    r = rr.compare([("a.json", _report()), ("b.json", second)])
    assert r["verdict"] == "differ" and rr.EXIT["differ"] == 1
    assert names in [d["result"] for d in r["results_differ"]]
    (d,) = [d for d in r["results_differ"] if d["result"] == names]
    assert set(d["values"]) == {"a.json", "b.json"}
    assert d["values"]["a.json"] != d["values"]["b.json"]
    assert f"DIFFERS: {names}" in "\n".join(rr.lines(r))


def test_a_condition_that_differs_is_not_a_disagreement():
    second = _report(20.0)
    second["environment"] = {"python": "3.11.9", "numpy": "2.0"}
    second["load"] = {"cpus": 4, "before": [9.0, 9.0, 9.0], "quiet_at_start": False}
    second["disclosed"] = ["the rig ran beside it"]
    r = rr.compare([("a.json", _report()), ("b.json", second)])
    assert r["verdict"] == "agree"
    assert [d["condition"] for d in r["conditions_differ"]] == [
        "environment",
        "processors",
        "quiet at the start",
        "said of the machine",
    ]
    assert "condition differs (not a disagreement): quiet at the start" in "\n".join(rr.lines(r))


def test_a_copy_is_one_attempt_whatever_its_name_or_spacing():
    one = _report()
    again = json.loads(json.dumps(one, indent=4))
    r = rr.compare([("a.json", one), ("copy.json", again)])
    assert r["verdict"] == "one-attempt" and rr.EXIT["one-attempt"] == 2
    assert "results_same" not in r  # nothing is compared
    # A report that holds no seconds is not told from a copy.
    bare = copy.deepcopy(one)
    for s in bare["steps"]:
        del s["seconds"]
    r = rr.compare([("a.json", bare), ("b.json", copy.deepcopy(bare))])
    assert r["verdict"] == "one-attempt" and "no seconds" in r["why"]
    # Three files, the third a copy of the first: still one attempt too few.
    r = rr.compare([("a.json", one), ("b.json", _report(20.0)), ("c.json", again)])
    assert r["verdict"] == "one-attempt"


def test_reports_of_two_commits_or_of_other_steps_or_one_alone_are_not_compared():
    other = _report(20.0) | {"commit": "b" * 40}
    assert rr.compare([("a.json", _report()), ("b.json", other)])["verdict"] == "not-comparable"
    short = _report(20.0) | {"commit": COMMIT[:7]}
    r = rr.compare([("a.json", _report() | {"commit": COMMIT[:7]}), ("b.json", short)])
    assert r["verdict"] == "not-comparable" and "whole id" in r["why"]
    r = rr.compare([("a.json", _report()), ("b.json", _report(20.0, dataset=False))])
    assert r["verdict"] == "not-comparable" and "same steps" in r["why"]
    assert rr.compare([("a.json", _report())])["verdict"] == "not-comparable"
    assert rr.compare([("a.json", _report()), ("a.json", _report(20.0))])["verdict"] == (
        "not-comparable"
    )
    r = rr.compare([("a.json", _report()), ("b.json", {"integrity": {}})])
    assert r["verdict"] == "not-comparable" and rr.EXIT["not-comparable"] == 2


def test_two_reports_without_the_dataset_step_agree_on_nothing_about_it():
    r = rr.compare([("a.json", _report(dataset=False)), ("b.json", _report(20.0, dataset=False))])
    assert r["verdict"] == "agree" and r["not_asked_for_in_any"] == ["dataset"]
    assert r["dataset_step"] == "not passed in every report" and r["dataset_reading_in"] == []
    assert not any(k.startswith("dataset") for k in r["results_same"])
    assert "not asked for in any" in "\n".join(rr.lines(r))


def test_a_reading_one_report_alone_holds_is_absent_in_the_other_and_not_an_agreement():
    """A report made before D253 has the step's status and no reading of it."""
    r = rr.compare([("old.json", _report(reading=False)), ("new.json", _report(20.0))])
    assert r["verdict"] == "agree" and r["dataset_reading_in"] == ["new.json"]
    absent = {a["result"]: a["absent_in"] for a in r["results_absent_in_some"]}
    assert absent["dataset: built_digest_without_card"] == ["old.json"]
    assert "dataset: built_digest_without_card" not in r["results_same"]
    assert "dataset: status" in r["results_same"]
    old = _report(reading=False)
    del old["load"], old["disclosed"]
    r = rr.compare([("old.json", old), ("new.json", _report(20.0))])
    said = {d["condition"]: d["values"]["old.json"] for d in r["conditions_differ"]}
    assert said["quiet at the start"] == rr.ABSENT and said["said of the machine"] == rr.ABSENT


def test_the_command_reads_files_and_exits_on_the_verdict(tmp_path, capsys):
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    a.write_text(json.dumps(_report()))
    b.write_text(json.dumps(_report(20.0)))
    assert rr.main([str(a), str(b)]) == 0
    assert "AGREE" in capsys.readouterr().out
    second = _report(20.0)
    second["steps"][1]["status"] = "failed"
    b.write_text(json.dumps(second))
    assert rr.main([str(a), str(b), "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["verdict"] == "differ"
    assert rr.main([str(a), str(a)]) == 2 and rr.main([str(a)]) == 2
    b.write_text("not json")
    assert rr.main([str(a), str(b)]) == 2
    assert "not JSON" in capsys.readouterr().err
    assert rr.main([str(a), str(tmp_path / "none.json")]) == 2


def test_no_report_in_this_tree_is_a_copy_of_another_of_its_commit():
    """Two reports of one commit in the tree are two runs or they are not both there.

    Until D261 this held the tree to no second run of any commit, which was so when D253
    wrote it and which the first real repeat ended (D260): the attempt could not be
    placed. A repeat may be on file, agreeing or differing; a run that differs is kept
    like any other. What may not be is a copy under a second name: the count of records
    (`repeated`, scripts/evidence_completeness.py) would take it for a second run."""
    by_commit: dict[str, list[tuple[str, dict]]] = {}
    for p in sorted((ROOT / "tests/fixtures/repro").glob("fresh_clone*.json")):
        body = json.loads(p.read_text())
        by_commit.setdefault(body["commit"], []).append((p.name, body))
    for found in by_commit.values():
        if len(found) > 1:
            assert rr.compare(found)["verdict"] != "one-attempt", [n for n, _ in found]


def test_a_copy_placed_beside_a_report_is_what_that_rule_refuses():
    a = _report(10.0)
    assert rr.compare([("r.json", a), ("r_attempt1.json", copy.deepcopy(a))])["verdict"] == (
        "one-attempt"
    )
    assert rr.compare([("r.json", a), ("r_attempt1.json", _report(11.0))])["verdict"] == "agree"


def test_the_makefile_has_the_target_and_names_it_phony():
    text = (ROOT / "Makefile").read_text()
    phony = next(ln for ln in text.splitlines() if ln.startswith(".PHONY:")).split()
    assert "repro-repeat" in phony
    assert "uv run python scripts/repro_repeat.py $(FILES)" in text
