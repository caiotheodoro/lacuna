"""Whether the committed profile of the dataset tests is a record of this tree (D203).

`scripts/dataset_tests_profile_staleness.py` answers from the record, the tree's hashed
inputs and git; it runs no test and stores no answer. Nothing here runs the dataset tests
or needs the `dataset` dependency group.

Held here: the rule (current when the record agrees with itself, every hashed input is
the file it was made with, and its commit is an ancestor; stale otherwise), what a moved
file is called, the exit codes, and that files the record holds no hash of decide nothing.

Not held here, on purpose: that the committed record is current. A merge may touch a test
file, and D197 keeps that out of `make test`; `make dataset-tests-profile-check` is the
check that fails on a stale record. This file holds the script's answer about the
committed record to the profiler's own list of moved inputs, whatever that list is.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


def _load(name: str):
    if name in sys.modules:
        return sys.modules[name]
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


profile = _load("dataset_tests_profile")
stale = _load("dataset_tests_profile_staleness")
egp = _load("evidence_growth_policy")

TEST_FILE = "tests/test_dataset_mutations.py"
PROFILER = "scripts/dataset_tests_profile.py"


@pytest.fixture(scope="module")
def body() -> dict:
    assert stale.RECORD.is_file(), "run `make dataset-tests-profile`"
    return egp.read_json_representation(stale.RECORD)


def _past(**changed) -> dict:
    return {
        "tree_commit": "abc1234",
        "record_commit_known": True,
        "ancestor": True,
        "commits_since_the_record": 3,
        "unhashed_files_changed": 0,
        **changed,
    }


@pytest.fixture
def no_git(monkeypatch):
    """The answers below are of the rule, not of this copy's history."""
    monkeypatch.setattr(stale, "history", lambda record_commit, tree_rev: _past())
    monkeypatch.setattr(stale, "_lines", lambda *args: ["feed123"])


def test_every_hashed_input_has_a_kind_and_the_profiler_alone_is_measuring():
    assert set(stale.MEASURING) <= set(profile.INPUTS)
    kinds = {rel: stale.kind(rel) for rel in profile.INPUTS}
    assert kinds[PROFILER] == "measuring"
    assert all(k == "measured" for rel, k in kinds.items() if rel != PROFILER)
    assert {TEST_FILE, "scripts/validate_dataset.py"} <= set(kinds)


def test_a_record_whose_inputs_are_the_trees_is_current(body, no_git):
    answer = stale.status(body, tree_hashes=dict(body["inputs"]))
    assert answer["verdict"] == "current" and answer["must_run_again"] is False
    assert answer["moved_inputs"] == [] and answer["reasons"] == []
    assert answer["what_to_do"] is None
    text = "\n".join(stale.said(answer))
    assert "CURRENT" in text and "STALE" not in text
    # current is said with its condition, in words and in the JSON, and only then
    assert stale.WHILE in text and answer["current_only_while"] == stale.WHILE
    assert "run again at the final tree" in stale.WHILE
    assert f"the record of {body['commit']}" in text


def test_a_moved_test_file_makes_the_record_stale_and_is_named_as_measured(body, no_git):
    answer = stale.status(body, tree_hashes={**body["inputs"], TEST_FILE: "0" * 64})
    assert answer["verdict"] == "stale" and answer["must_run_again"] is True
    assert answer["moved_inputs"] == [
        {
            "path": TEST_FILE,
            "kind": "measured",
            "in_the_tree": True,
            "commits_since_the_record": ["feed123"],
        }
    ]
    assert len(answer["reasons"]) == 1 and TEST_FILE in answer["reasons"][0]
    assert "make dataset-tests-profile" in answer["what_to_do"]
    text = "\n".join(stale.said(answer))
    assert "STALE" in text and "CURRENT" not in text
    assert stale.WHILE not in text and answer["current_only_while"] is None
    assert "record of another tree" in text and "feed123" in text
    assert "clean clone" in text


def test_a_moved_profiler_alone_is_stale_and_is_not_called_a_change_of_the_tests(body, no_git):
    answer = stale.status(body, tree_hashes={**body["inputs"], PROFILER: "0" * 64})
    assert answer["verdict"] == "stale"
    assert [m["kind"] for m in answer["moved_inputs"]] == ["measuring"]
    assert len(answer["reasons"]) == 1
    assert "the script that timed" in answer["reasons"][0]
    assert "the tests timed" not in answer["reasons"][0]


def test_an_input_the_tree_no_longer_holds_or_the_record_never_hashed_is_moved(body, no_git):
    gone = stale.status(body, tree_hashes={**body["inputs"], TEST_FILE: None})
    assert gone["verdict"] == "stale"
    assert gone["moved_inputs"][0]["in_the_tree"] is False
    assert "does not hold it" in "\n".join(stale.said(gone))
    added = stale.status(body, tree_hashes={**body["inputs"], "tests/test_new.py": "1" * 64})
    assert added["verdict"] == "stale"
    assert [m["path"] for m in added["moved_inputs"]] == ["tests/test_new.py"]


def test_a_record_of_a_commit_that_is_not_an_ancestor_is_stale(body, monkeypatch):
    monkeypatch.setattr(stale, "history", lambda a, b: _past(ancestor=False))
    answer = stale.status(body, tree_hashes=dict(body["inputs"]))
    assert answer["verdict"] == "stale" and answer["moved_inputs"] == []
    assert "not an ancestor" in answer["reasons"][0]


def test_where_git_cannot_say_the_hashes_decide_and_the_answer_says_so(body, monkeypatch):
    unknown = {
        "tree_commit": None,
        "record_commit_known": False,
        "ancestor": None,
        "commits_since_the_record": None,
        "unhashed_files_changed": None,
    }
    monkeypatch.setattr(stale, "history", lambda a, b: dict(unknown))
    same = stale.status(body, tree_hashes=dict(body["inputs"]))
    assert same["verdict"] == "current"
    assert "git cannot say" in "\n".join(stale.said(same))
    moved = stale.status(body, tree_hashes={**body["inputs"], TEST_FILE: "0" * 64})
    assert moved["verdict"] == "stale"
    assert moved["moved_inputs"][0]["commits_since_the_record"] is None


def test_files_the_record_holds_no_hash_of_are_counted_and_decide_nothing(body, monkeypatch):
    monkeypatch.setattr(stale, "history", lambda a, b: _past(unhashed_files_changed=7))
    answer = stale.status(body, tree_hashes=dict(body["inputs"]))
    assert answer["verdict"] == "current" and answer["unhashed_files_changed"] == 7
    assert "decides nothing" in "\n".join(stale.said(answer))
    assert not set(stale.UNHASHED) & set(profile.INPUTS)


def test_a_record_that_contradicts_itself_is_of_no_tree_whatever_is_allowed(
    body, tmp_path, no_git, monkeypatch, capsys
):
    broken = copy.deepcopy(body)
    broken["runs"]["memo"]["ok"] = False
    answer = stale.status(broken, tree_hashes=dict(body["inputs"]))
    assert answer["verdict"] == "contradicts itself" and answer["must_run_again"] is True
    out = tmp_path / "profile.json"
    out.write_text(json.dumps(broken))
    monkeypatch.setattr(profile, "input_hashes", lambda: dict(body["inputs"]))
    assert stale.main(["--record", str(out), "--allow-stale"]) == 1
    assert "not a record of any tree" in capsys.readouterr().out


def test_the_exit_codes(body, tmp_path, no_git, monkeypatch, capsys):
    out = tmp_path / "profile.json"
    out.write_text(json.dumps(body))
    monkeypatch.setattr(profile, "input_hashes", lambda: dict(body["inputs"]))
    assert stale.main(["--record", str(out)]) == 0
    monkeypatch.setattr(profile, "input_hashes", lambda: {**body["inputs"], TEST_FILE: "0" * 64})
    assert stale.main(["--record", str(out)]) == stale.STALE_EXIT == 4
    assert stale.main(["--record", str(out), "--allow-stale"]) == 0
    capsys.readouterr()
    assert stale.main(["--record", str(out), "--allow-stale", "--json"]) == 0
    answer = json.loads(capsys.readouterr().out)
    assert answer["verdict"] == "stale" and answer["must_run_again"] is True
    assert stale.main(["--record", str(tmp_path / "none.json")]) == 1
    assert stale.main(["--record", str(out), "--rev", "no-such-revision-here"]) == 2


def test_the_answer_about_the_committed_record_is_the_profilers_own_list(body):
    """Not that the record is current: that the script says of this tree what the
    profiler's check says, and asks for another run exactly when something is named."""
    answer = stale.status(body)
    assert answer["record_problems"] == []
    assert [m["path"] for m in answer["moved_inputs"]] == profile.moved_inputs(body)
    if answer["ancestor"] is not False:
        assert (answer["verdict"] == "stale") == bool(profile.moved_inputs(body))
    assert answer["must_run_again"] == (answer["verdict"] != "current")


def test_the_committed_record_is_current_for_the_commit_it_names(body):
    """Read from git: the files of the record's own commit are the ones it hashed."""
    commit = body["commit"]
    if stale._known(commit) is None:
        pytest.skip(f"{commit} is not in this copy's history (a shallow clone, or no git)")
    answer = stale.status(body, rev=commit)
    assert answer["verdict"] == "current", answer["reasons"]
    assert answer["commits_since_the_record"] == 0 and answer["ancestor"] is True


def test_the_script_is_not_an_input_of_the_record_and_the_makefile_names_it():
    assert "scripts/dataset_tests_profile_staleness.py" not in profile.INPUTS
    text = (ROOT / "Makefile").read_text()
    assert "\ndataset-tests-profile-status:" in text
    assert "scripts/dataset_tests_profile_staleness.py --allow-stale" in text
    check = text.split("\ndataset-tests-profile-check:")[1].split("\n\n")[0]
    assert "\tuv run python scripts/dataset_tests_profile_staleness.py\n" in check + "\n"
    phony = next(ln for ln in text.splitlines() if ln.startswith(".PHONY:")).split()
    assert "dataset-tests-profile-status" in phony


# The forecast: D203's rule asked of branches before they are merged (D219).


def _answer(verdict: str, moved=(), ancestor=True) -> dict:
    return {
        "tree_commit": "abc1234",
        "verdict": verdict,
        "ancestor": ancestor,
        "moved_inputs": [{"path": p, "kind": stale.kind(p)} for p in moved],
    }


@pytest.fixture
def branches(monkeypatch):
    """Answers by branch name, with no git: no branch is behind the record's commit."""
    table: dict[str, dict] = {}
    monkeypatch.setattr(stale, "status", lambda body, rev=None, record=None: table[rev])
    monkeypatch.setattr(stale, "_git", lambda *args: None)
    return table


def test_branches_that_move_no_input_leave_the_record_current(body, branches):
    branches.update(a=_answer("current"), b=_answer("current"))
    got = stale.forecast(body, ["a", "b"])
    assert got["merge"] == "current" and got["must_run_again_after_the_merges"] is False
    assert got["inputs_moved_by_a_branch"] == [] and got["branches_moving_an_input"] == []
    said = "\n".join(stale.forecast_said(got))
    assert "stays CURRENT for a merge of these 2 branches" in said
    assert stale.AFTER_THE_MERGES in said


def test_one_branch_that_moves_an_input_makes_the_merge_stale_and_is_named(body, branches):
    branches.update(a=_answer("current"), b=_answer("stale", ["tests/test_dataset.py"]))
    got = stale.forecast(body, ["a", "b"])
    assert got["merge"] == "stale" and got["must_run_again_after_the_merges"] is True
    assert got["inputs_moved_by_a_branch"] == ["tests/test_dataset.py"]
    assert got["branches_moving_an_input"] == ["b"]
    said = "\n".join(stale.forecast_said(got))
    assert "b at abc1234: STALE: moves tests/test_dataset.py (measured)" in said
    assert "will be STALE for a merge that takes b" in said and stale.AFTER_THE_MERGES in said


def test_no_branch_or_one_that_does_not_descend_says_nothing_of_the_merge(body, branches):
    assert stale.forecast(body, [])["merge"] == "unknown"
    assert stale.forecast(body, [])["must_run_again_after_the_merges"] is None
    branches.update(a=_answer("stale", ancestor=False))
    got = stale.forecast(body, ["a"])
    assert got["merge"] == "unknown" and got["branches_moving_an_input"] == []
    assert "nothing can be said" in "\n".join(stale.forecast_said(got))


def test_a_branch_the_records_commit_descends_from_is_behind_and_counted_on_no_side(
    body, branches, monkeypatch
):
    class Yes:
        returncode = 0

    monkeypatch.setattr(stale, "_git", lambda *args: Yes())
    branches.update(
        old=_answer("stale", ["tests/test_dataset.py"], ancestor=False), new=_answer("current")
    )
    got = stale.forecast(body, ["new", "old"])
    assert [row["behind"] for row in got["branches"]] == [False, True]
    assert got["merge"] == "current" and got["inputs_moved_by_a_branch"] == []
    assert "old at abc1234: BEHIND" in "\n".join(stale.forecast_said(got))


def test_the_forecast_of_the_records_own_commit_in_git_is_current(body):
    commit = body["commit"]
    if stale._known(commit) is None:
        pytest.skip(f"{commit} is not in this copy's history (a shallow clone, or no git)")
    got = stale.forecast(body, [commit])
    assert got["merge"] == "current"
    assert got["branches"][0]["behind"] is False and got["branches"][0]["moved_inputs"] == []


def test_the_forecast_exit_codes(body, branches, monkeypatch, capsys):
    monkeypatch.setattr(stale, "branches", lambda pattern: ["a"])
    branches.update(a=_answer("stale", ["scripts/dataset_tests_profile.py"]))
    assert stale.main(["--branches", "x"]) == stale.STALE_EXIT
    assert stale.main(["--branches", "x", "--allow-stale"]) == 0
    capsys.readouterr()
    assert stale.main(["--branches", "x", "--allow-stale", "--json"]) == 0
    got = json.loads(capsys.readouterr().out)
    assert got["branches"][0]["moved_inputs"][0]["kind"] == "measuring"
    branches.update(a=_answer("current"))
    assert stale.main(["--branches", "x"]) == 0
    capsys.readouterr()


def test_the_makefile_names_the_forecast():
    text = (ROOT / "Makefile").read_text()
    phony = next(ln for ln in text.splitlines() if ln.startswith(".PHONY:")).split()
    assert "\ndataset-tests-profile-forecast:" in text
    assert "dataset-tests-profile-forecast" in phony
    assert "scripts/dataset_tests_profile_staleness.py --branches" in text
