"""Two reports of a clone set beside one another (scripts/repro_repeat.py, D253).

Every report compared here is made in the test and no clone is run. What the tree
itself holds of one commit is held to `tree_problems` (D261): nothing, a copy, or a
whole repeat that agrees.
"""

from __future__ import annotations

import copy
import json
import re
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


def test_reports_touching_at_one_second_are_not_told_to_be_successive():
    a, b = _report(), _report(20.0)
    a["clock"] = {"each_start_utc": ["2000-01-01T10:00:00Z"], "ended_utc": "2000-01-01T10:10:00Z"}
    b["clock"] = {"each_start_utc": ["2000-01-01T10:10:00Z"], "ended_utc": "2000-01-01T10:20:00Z"}
    r = rr.compare([("a.json", a), ("b.json", b)], {"successive": True})
    assert r["load"]["touching_at_a_second"] == [["a.json", "b.json"]]
    assert not r["load"]["at_once"] and not r["load"]["one_after_the_other"]
    assert r["criteria"][0]["met"] is False and rr.exit_status(r) == rr.NOT_AS_ASKED
    assert "overlap not told" in "\n".join(rr.lines(r))


def test_a_repeat_count_asks_for_successive_runs_and_load_disclosure():
    a, b = _report(), _report(20.0)
    for body, hour in ((a, 10), (b, 12)):
        body["clock"] = {
            "each_start_utc": [f"2000-01-01T{hour}:00:00Z"],
            "ended_utc": f"2000-01-01T{hour}:10:00Z",
        }
        body["disclosed"] = ["the starter knew of nothing else running"]
        body["load"]["refused_before"] = {"kept": True, "times": 0}
    r = rr.compare(
        [("a.json", a), ("b.json", b)],
        {"successive": True, "load_told": True, "refusals_told": True, "disclosure_told": True},
    )
    assert [c["met"] for c in r["criteria"]] == [True, True, True, True]
    assert rr.exit_status(r) == 0
    b["disclosed"] = []  # silence is not a statement that nothing else ran
    r = rr.compare([("a.json", a), ("b.json", b)], {"disclosure_told": True})
    assert r["criteria"][0]["met"] is False and rr.exit_status(r) == rr.NOT_AS_ASKED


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


FIXTURES = ROOT / "tests/fixtures/repro"


def _tree() -> list[tuple[str, dict]]:
    return rr.read(sorted(FIXTURES.glob("fresh_clone*.json")))


def test_the_reports_in_this_tree_of_one_commit_are_copies_or_a_whole_repeat_that_agrees():
    """What the tree holds of one commit is a copy kept under another name, or an
    attempt under the name `collect --repeats` gives it, whole and agreeing (D261).
    Until D261 this test held the tree to no repeat at all, which a real one ended
    (D260). It passes with none and with a whole one, and with no part of one."""
    assert rr.tree_problems(_tree()) == []


def _pair(short: str = COMMIT[:7]) -> list[tuple[str, dict]]:
    return [
        (f"fresh_clone_lanes_{short}_attempt1.json", _report(seconds=10.0)),
        (f"fresh_clone_lanes_{short}.json", _report(seconds=14.0)),
    ]


def test_a_whole_repeat_that_agrees_is_no_problem():
    assert rr.tree_problems(_pair()) == []
    three = [*_pair(), (f"fresh_clone_lanes_{COMMIT[:7]}_attempt2.json", _report(seconds=12.0))]
    assert rr.tree_problems(three) == []


def _alone(found):
    return found[:1]


def _copied(found):
    return [(found[0][0], copy.deepcopy(found[1][1])), found[1]]


def _differing(found):
    body = copy.deepcopy(found[0][1])
    body["steps"][1]["exit_status"] = 1
    return [(found[0][0], body), found[1]]


def _failed(found):
    return [(found[0][0], found[0][1] | {"verdict": "failed", "exit_status": 1}), found[1]]


def _of_another_commit(found):
    return [(found[0][0], found[0][1] | {"commit": "b" * 40}), found[1]]


def _named_for_another(found):
    return [("fresh_clone_lanes_bbbbbbb_attempt1.json", found[0][1]), found[1]]


def _other_steps(found):
    return [(found[0][0], _report(seconds=10.0, dataset=False)), found[1]]


def _not_a_report(found):
    return [(found[0][0], {"commit": COMMIT}), found[1]]


def _under_another_name(found):
    return [("fresh_clone_again.json", found[0][1]), found[1]]


@pytest.mark.parametrize(
    ("part", "says"),
    [
        (_alone, "an attempt without the report it came before"),
        (_copied, "one-attempt"),
        (_differing, "differ"),
        (_failed, "did not pass"),
        (_of_another_commit, "is not of the commit"),
        (_named_for_another, "an attempt without the report it came before"),
        (_other_steps, "not-comparable"),
        (_not_a_report, "is not a report of a clone"),
        (_under_another_name, "neither is named as `collect --repeats` names an attempt"),
    ],
)
def test_a_part_of_a_repeat_is_a_problem_whatever_part_it_is(part, says):
    (problem,) = rr.tree_problems(part(_pair()))
    assert says in problem, problem


def test_a_part_of_a_repeat_put_into_this_trees_reports_is_found():
    """The same on the reports on file: the last report of the tree copied under the
    name of an attempt is a copy and is said; with its seconds changed and one result
    changed it differs; with its seconds alone changed it would read as a repeat that
    agrees, which is why no test can tell a made-up attempt from a real one and the
    commit of records takes attempts from the note of the runs alone
    (scripts/release_evidence.py, `collect --repeats`)."""
    found = _tree()
    lanes = [(n, b) for n, b in found if re.fullmatch(r"fresh_clone_lanes_[0-9a-f]{7}\.json", n)]
    name, body = next((n, b) for n, b in reversed(lanes) if b.get("verdict") == "reproduced")
    attempt = name.replace(".json", "_attempt1.json")
    if any(n == attempt for n, _ in found):
        pytest.skip("the tree holds an attempt of its last report that reproduced")
    (problem,) = rr.tree_problems([*found, (attempt, copy.deepcopy(body))])
    assert "one-attempt" in problem
    moved = copy.deepcopy(body)
    for s in moved["steps"]:
        if isinstance(s.get("seconds"), (int, float)):
            s["seconds"] += 1.0
    moved["steps"][0]["exit_status"] = 1
    (problem,) = rr.tree_problems([*found, (attempt, moved)])
    assert "differ" in problem and "exit_status differs" in problem
    orphan = [(n, b) for n, b in found if n != name]
    (problem,) = rr.tree_problems([*orphan, (attempt, moved)])
    assert "an attempt without the report it came before" in problem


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
