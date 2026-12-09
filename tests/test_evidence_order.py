"""The order of the evidence as a table, and the checks that hold a change to it (D268).

Four parts. The table against the scripts and the runbook of this tree, and against
tables made wrong on purpose. The walk read from git on a toy repository: the order of
D202 walked whole, walked with a kind left behind (what the thirteenth wave's tip is),
and walked with a record of another commit. The prediction on a toy repository with
stand-ins for the tests: a test that flips when a record is placed is found, named new
or owed, and the working copy is left as it was. And partial copies: every way found of
making a commit of records that is not whole is put in a working copy and must be named.

Nothing here clones this repository, runs a test of it, or is evidence that a run
passes. The one prediction made on this repository is a record on file; its test holds
the record to itself and to its commit and runs nothing.
"""

from __future__ import annotations

import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import evidence_growth_policy as egp  # noqa: E402
import evidence_order as eo  # noqa: E402
import release_evidence as ev  # noqa: E402
import test_release_evidence as te  # noqa: E402
import test_repro_repeat as trr  # noqa: E402

repo, order, at_holder = te.repo, te.order, te.at_holder
_git, _commit, _holder = te._git, te._commit, te._holder

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")

RECORDS = sorted((ROOT / "tests/fixtures/release").glob("evidence_order_predict_*.json"))
# A page made from a record that no commit of records may change. Until D261 this was
# D254's page itself, docs/PROFILE-ONE-SHARE-DECISION.md; D261 made that one a path of
# evidence, so the cases below stand on a page of the same kind that is in no list (D271).
PAGE = "docs/A-PAGE-MADE-FROM-A-RECORD.md"


def _has(problems: list[str], text: str) -> bool:
    return any(text in p for p in problems)


# The table ------------------------------------------------------------------------------


def test_the_table_the_scripts_and_the_runbook_of_this_tree_say_one_order():
    assert eo.model_problems() == []
    assert eo.linear()[0] == "work" and eo.linear()[-1] == "observation"
    assert eo.STEPS["profile"]["needs"] == ("holder-1", "clone")
    assert eo.linear().index("clone") < eo.linear().index("profile")
    assert set(eo.OPTIONAL) <= set(eo.STEPS)


def _steps(**changes: dict) -> dict:
    steps = copy.deepcopy(eo.STEPS)
    for name, change in changes.items():
        steps[name.replace("_", "-")].update(change)
    return steps


@pytest.mark.parametrize(
    ("steps", "said"),
    [
        (_steps(work={"needs": ("holder-2",)}), "a loop among"),
        (_steps(collect={"needs": ("clone", "upload")}), "needs upload, which is no step"),
        # The records committed before the runs that write them.
        (_steps(evidence={"rows": ("R2",)}, holder_1={"rows": ("R1",)}), "takes evidence before"),
        # The second holder made before the commit it holds.
        (
            _steps(holder_2={"rows": ("R8",)}, evidence={"rows": ("R9", "R10")}),
            "takes holder-2 before evidence",
        ),
        (_steps(profile={"writes": "working-copy"}), "profile is a run and writes into the"),
        (_steps(rig={"kind": "upload"}), "rig runs upload, which release_evidence does not run"),
        (_steps(rig={"kind": "repro-fresh"}), "rig-smoke is run by release_evidence and is in no"),
        (_steps(observation={"rows": ("R11", "R12")}), "row R13 of"),
        (_steps(observation={"rows": ("R11", "R12", "R13", "R14")}), "names row R14"),
    ],
)
def test_a_table_made_wrong_is_said_to_be(steps, said):
    assert _has(eo.model_problems(steps=steps), said)


def test_a_registering_command_that_writes_outside_the_paths_of_evidence_is_named(monkeypatch):
    """What D254 added, had it been listed: a page made from the timing that the commit
    of records may not change."""
    page = {"target": "dataset-tests-one-share-decision", "writes": (PAGE,)}
    monkeypatch.setitem(
        eo.GENERATORS, "scripts/profile_one_share_decision.py", page | {"kinds": ("rig-smoke",)}
    )
    assert _has(eo.model_problems(), f"writes {PAGE}, which a commit of records may not change")
    monkeypatch.setattr(ev, "REGISTRATION", (*ev.REGISTRATION, PAGE))
    generated = [
        (name, script, write, check, (PAGE,) if script == SCRIPT_PAGE else paths)
        for name, script, write, check, paths in ev.GENERATED
    ]
    monkeypatch.setattr(ev, "GENERATED", tuple(generated))
    assert eo.model_problems() == []


def test_the_prediction_and_the_walk_cannot_keep_diverging_registering_tables(monkeypatch):
    """D272's miss: the prediction ran a hand-kept list and the walk ran
    release_evidence.GENERATED. The model now compares the shared fields directly."""
    assert eo.model_problems() == []
    missing = ev.GENERATED[-1][1]
    monkeypatch.setattr(ev, "GENERATED", ev.GENERATED[:-1])
    assert _has(eo.model_problems(), f"{missing} is a prediction generator")
    monkeypatch.undo()
    script = ev.GENERATED[0][1]
    wrong = dict(eo.GENERATORS[script], target="not-the-make-target")
    monkeypatch.setitem(eo.GENERATORS, script, wrong)
    assert _has(eo.model_problems(), f"{script} differs in GENERATORS")


def test_a_release_record_made_a_path_of_evidence_and_a_placed_path_that_is_no_record(monkeypatch):
    monkeypatch.setattr(ev, "REGISTRATION", (*ev.REGISTRATION, "artifacts/release/manifest.json"))
    assert _has(eo.model_problems(), "is a release record and a path of evidence at once")
    monkeypatch.undo()
    monkeypatch.setitem(ev.KINDS["dataset-profile"], "tree_path", "artifacts/elsewhere.json")
    assert _has(eo.model_problems(), "places artifacts/elsewhere.json, which is not a record")


def test_every_owed_test_is_in_the_tree_and_its_entry_is_in_the_log():
    """A test that was renamed or removed would leave a line that waives nothing."""
    for test, why in eo.OWED.items():
        path, name = test.split("::")
        assert f"def {name}(" in (ROOT / path).read_text(), test
        assert why["placement"] in eo.PLACEMENTS
        assert f"**{why['said_in']}." in (ROOT / "docs/DECISIONS.md").read_text()


@pytest.mark.parametrize(
    ("roles", "said"),
    [
        (["holder"], None),
        (["holder", "observation", "evidence", "holder", "observation"], None),
        (["holder", "evidence", "holder", "evidence", "holder"], None),
        (["evidence", "holder"], "`evidence` after `work`"),
        (["holder", "evidence"], "has no holder on it"),
        (["holder", "holder"], "`holder` after `holder`"),
        (["observation"], "`observation` after `work`"),
        (["holder", "evidence", "observation"], "`observation` after `evidence`"),
    ],
)
def test_the_roles_above_the_work_follow_the_grammar_or_are_named(roles, said):
    problems = eo.grammar_problems(roles)
    assert (problems == []) if said is None else _has(problems, said)


def test_the_makefile_has_the_targets_and_names_them_phony():
    text = (ROOT / "Makefile").read_text()
    phony = next(ln for ln in text.splitlines() if ln.startswith(".PHONY:")).split()
    for target in (
        "evidence-order-model",
        "evidence-order-walk",
        "evidence-order-predict",
        "evidence-order-closure",
        "evidence-order-predict-check",
    ):
        assert target in phony and f"\n{target}:" in text, target


# The walk in the history ----------------------------------------------------------------


def test_the_order_walked_whole_is_in_order_and_every_kind_is_placed(order):
    r = eo.walk(order["repo"])
    assert r["verdict"] == "in order" and r["order_problems"] == [] and r["regressed"] == []
    assert [c["role"] for c in r["commits"]] == ["holder", "evidence", "holder"]
    assert {k["state"] for k in r["kinds"].values()} == {"placed"}
    placed = r["commits"][1]["records"]
    assert len(placed) == 3 and all(p["of_the_holder_under_it"] for p in placed)
    assert all(p["of"] == order["H1"] for p in placed)


def _second_walk(order: dict, records: dict[str, str] | None) -> Path:
    """Work that moves a file the timing hashes, its holder, and then either no commit
    of records or one that holds `records`, with its holder."""
    toy = order["repo"]
    c2 = _commit(toy, {"scripts/build_dataset.py": "build = 2\n"}, "work")
    h3 = _holder(toy, c2)
    if records is not None:
        made = {k: v.replace("{H}", h3) for k, v in records.items()}
        _holder(toy, _commit(toy, made | {"docs/DECISIONS.md": "log\nentry\n"}, "evidence"))
    return toy


def test_a_kind_left_behind_by_a_walk_is_regressed_and_the_one_placed_is_not(order):
    """The thirteenth wave's tip: the clone's report placed, the timing not."""
    toy = _second_walk(order, {te.FRESH.format("new"): te._fresh("{H}")})
    r = eo.walk(toy)
    assert r["before_this_walk"] == order["H2"] and r["before_was_ok"] is True
    assert r["order_problems"] == [] and r["regressed"] == ["dataset-profile"]
    assert r["verdict"] == "regressed"
    assert r["kinds"]["repro-fresh"]["state"] == "placed"
    assert r["kinds"]["rig-smoke"]["state"] == "stands on an earlier record"
    assert _has(eo.walk_lines(r), "REGRESSED: dataset-profile had a record that held")
    assert eo.walk(toy, against=order["H1"])["regressed"] == []


def test_a_holder_with_no_commit_of_records_regresses_every_kind_whose_files_moved(order):
    r = eo.walk(_second_walk(order, None))
    assert r["regressed"] == ["repro-fresh", "dataset-profile"]
    assert r["kinds"]["rig-smoke"]["counting"][0]["word"] == "inputs-equal"


def test_a_record_placed_that_is_of_another_commit_is_out_of_order(order):
    toy = order["repo"]
    first = _git(toy, "rev-list", "--max-parents=0", "HEAD")
    toy = _second_walk(order, {te.FRESH.format("old"): te._fresh(first)})
    r = eo.walk(toy)
    assert r["verdict"] == "out of order"
    assert _has(r["order_problems"], "whose files are not those of the commit under it")


def test_at_a_commit_of_work_nothing_is_placed_and_the_tip_before_is_compared(order):
    toy = order["repo"]
    _commit(toy, {"src/a.py": "a = 2\n"}, "work")
    r = eo.walk(toy)
    assert r["commits"] == [] and r["is_holder"] is False
    assert r["before_this_walk"] == order["H2"]
    # No walk has been made above the work: what held before is owed, not lost.
    assert r["regressed"] == [] and "repro-fresh" in r["owed_to_the_walk"]
    assert r["kinds"]["repro-fresh"]["state"] == "owed to the walk"
    assert r["verdict"].startswith("a commit of work") and r["order_problems"] == []
    assert _has(eo.walk_lines(r), "owed: repro-fresh had a record that held")


def test_an_interrupted_first_holder_is_not_the_regression_baseline(order):
    toy = order["repo"]
    c2 = _commit(toy, {"src/a.py": "a = 2\n"}, "work")
    _holder(toy, c2)  # interrupted before its evidence walk completes
    c3 = _commit(toy, {"src/a.py": "a = 3\n"}, "correction")
    _holder(toy, c3)
    r = eo.walk(toy)
    assert r["before_this_walk"] == order["H2"] and "repro-fresh" in r["regressed"]


# The prediction -------------------------------------------------------------------------

SCRIPT_PAGE = "scripts/profile_one_share_decision.py"
TOY_TESTS = {
    "tests/test_page.py": 'P = "artifacts/dataset_tests/profile.json"\n',
    "tests/test_far.py": "import reader\n",
    "tests/test_other.py": "x = 1\n",
    "scripts/reader.py": "import holder\n",
    "scripts/holder.py": 'P = ROOT / "artifacts" / "dataset_tests" / "profile.json"\n',
    PAGE: "of the record on file\n",
}


def _runner(seen: list):
    """Stands in for pytest: the page's test passes while the timing is the one the
    commit holds; every other test passes."""

    def run(tree: Path, files: list[str]) -> dict[str, str]:
        seen.append(list(files))
        placed = (tree / te.PROFILE).read_text() != "{}\n"
        out = {f"{f}::test_it": "passed" for f in files}
        if placed and "tests/test_page.py" in files:
            out["tests/test_page.py::test_it"] = "failed"
        return out

    return run


def _placements() -> dict:
    def make(tree: Path, commit: str) -> dict[str, str]:
        return {te.PROFILE: f'{{"commit": "{commit}"}}\n'}

    return {"profile": {"kind": "dataset-profile", "make": make}}


def _no_command(tree: Path, kinds: set[str]) -> list[str]:
    return []


@pytest.fixture
def work(repo):
    return repo, _commit(repo, te.WORK | TOY_TESTS, "work")


def test_a_test_that_flips_when_a_record_is_placed_is_found_and_is_new_unless_owed(work):
    toy, c = work
    kw = {"run": _runner([]), "registers": _no_command, "placements": _placements()}
    r = eo.predict(toy, owed={}, **kw)
    assert r["commit"] == c and r["files"] == ["tests/test_page.py"]
    assert r["not_run"] == {"tests/test_far.py": "2 names from a record, beyond --depth 1"}
    assert r["new"] == ["tests/test_page.py::test_it"] and eo.exit_code(r) == 1
    assert r["verdict"] == "a record cannot be placed, and no entry says so"
    assert _has(eo.predict_lines(r), "(NEW: in no entry)")
    # The working copy is the commit still, and the worktree is gone.
    assert ev.dirty(toy) == [] and _git(toy, "rev-parse", "HEAD") == c
    assert _git(toy, "worktree", "list").count("\n") == 0
    owed = {"tests/test_page.py::test_it": {"placement": "profile", "said_in": "D260"}}
    r = eo.predict(toy, owed=owed, **kw)
    assert r["new"] == [] and eo.exit_code(r) == 0
    assert r["verdict"] == "a record cannot be placed, as an entry says"
    assert _has(eo.predict_lines(r), "(owed, D260)")


def test_an_owed_test_that_no_longer_flips_is_named_so_its_line_is_taken_out(work):
    toy, _ = work
    owed = {
        "tests/test_page.py::test_gone": {"placement": "profile", "said_in": "D260"},
        "tests/test_far.py::test_it": {"placement": "profile", "said_in": "D260"},
        "tests/test_page.py::test_of_another": {"placement": "repeat", "said_in": "D260"},
    }
    r = eo.predict(
        toy,
        owed=owed,
        run=lambda tree, files: {
            f"{f}::{t}": "passed" for f in files for t in ("test_it", "test_gone")
        },
        registers=_no_command,
        placements=_placements(),
    )
    assert r["settled"] == ["tests/test_page.py::test_gone"]
    assert r["owed_and_not_run"] == ["tests/test_far.py::test_it"]
    assert r["owed_and_not_passing_at_the_commit"] == []
    assert r["verdict"] == "every made-up record can be placed" and eo.exit_code(r) == 0
    assert _has(eo.predict_lines(r), "its line in OWED is taken out")


@pytest.mark.parametrize("outcome", ["failed", "error", None])
def test_an_owed_test_that_does_not_pass_at_the_commit_is_not_judged_and_not_settled(work, outcome):
    """What `predict` met at 79f4412: D254's page was stale at the commit, so its test
    failed before any record was placed. A test that fails cannot flip; calling it
    settled would take a line out of OWED that is still owed."""
    toy, _ = work
    test = "tests/test_page.py::test_it"

    def run(tree: Path, files: list[str]) -> dict[str, str]:
        out = {f"{f}::test_other": "passed" for f in files}
        return out | ({test: outcome} if outcome else {})

    r = eo.predict(
        toy,
        owed={test: {"placement": "profile", "said_in": "D260"}},
        run=run,
        registers=_no_command,
        placements=_placements(),
    )
    assert r["settled"] == [] and r["flipped"] == {} and r["new"] == []
    assert r["owed_and_not_passing_at_the_commit"] == [test]
    assert _has(eo.predict_lines(r), "does not pass at the commit, so it cannot flip")
    assert not _has(eo.predict_lines(r), "its line in OWED is taken out")


def test_every_file_that_reaches_a_record_is_run_at_any_depth(work):
    toy, _ = work
    seen: list = []
    r = eo.predict(
        toy, depth=None, run=_runner(seen), registers=_no_command, placements=_placements(), owed={}
    )
    assert r["files"] == ["tests/test_far.py", "tests/test_page.py"] and r["not_run"] == {}
    assert seen[0] == r["files"]


def test_a_file_that_could_not_be_collected_is_listed_and_never_a_flip(work):
    toy, _ = work
    owed = {"tests/test_page.py::test_it": {"placement": "profile", "said_in": "D260"}}
    r = eo.predict(
        toy,
        run=lambda tree, files: {f: "error" for f in files},
        registers=_no_command,
        placements=_placements(),
        owed=owed,
    )
    assert r["not_collected"] == ["tests/test_page.py"] and r["flipped"] == {}
    assert r["owed_and_not_run"] == list(owed) and r["settled"] == []
    assert _has(eo.predict_lines(r), "could not be collected on this machine")


def test_a_path_the_registering_commands_change_outside_the_evidence_is_said(work):
    """A command that wrote D254's page would leave a change the commit of records
    refuses."""
    toy, _ = work

    def registers(tree: Path, kinds: set[str]) -> list[str]:
        (tree / PAGE).write_text("of the new record\n")
        return []

    kw = {"run": lambda tree, files: {f"{f}::t": "passed" for f in files}, "owed": {}}
    r = eo.predict(toy, registers=registers, placements=_placements(), **kw)
    assert r["outside"] == [PAGE] and r["flipped"] == {} and eo.exit_code(r) == 1
    assert _has(eo.predict_lines(r), f"CHANGED and not a path of evidence: {PAGE}")
    r = eo.predict(toy, registers=lambda t, k: ["x.py exited 1"], placements=_placements(), **kw)
    assert r["registering_commands_failed"] == ["x.py exited 1"] and eo.exit_code(r) == 1


def test_a_made_up_record_that_crosses_the_tree_limit_cannot_be_placed(work, monkeypatch):
    """D273 found the size refusal only after real runs. The prediction now prices the
    tree git would see with the made-up record in it, before the holder is made."""
    toy, _ = work
    monkeypatch.setattr(eo.hygiene, "MAX_TREE_BYTES", 1)
    r = eo.predict(
        toy,
        run=lambda tree, files: {f"{f}::test_it": "passed" for f in files},
        registers=_no_command,
        placements=_placements(),
        owed={},
    )
    assert r["placements_over_tree_limit"] == ["profile"] and eo.exit_code(r) == 1
    assert r["placements"]["profile"]["tree_bytes_above_slim_limit"] > 0
    assert r["verdict"] == "a record cannot be placed, and no entry says so"
    assert _has(eo.predict_lines(r), "VISIBLE TREE TOO LARGE WITH IT")


def test_a_placement_that_cannot_be_made_up_predicts_nothing(work):
    toy, _ = work

    def cannot(tree: Path, commit: str) -> dict[str, str]:
        raise eo.OrderError("no report of a clone on file passed")

    with pytest.raises(eo.OrderError):
        eo.predict(
            toy,
            run=lambda tree, files: {},
            placements={"repeat": {"kind": "repro-fresh", "make": cannot}},
            owed={},
        )
    assert ev.dirty(toy) == [] and _git(toy, "worktree", "list").count("\n") == 0


def test_a_made_up_second_attempt_is_two_attempts_that_agree_and_a_copy_is_not():
    first = trr._report()
    again = eo.second_attempt(first)
    assert again != first and first == trr._report()
    assert trr.rr.compare([("a.json", first), ("b.json", again)])["verdict"] == "agree"
    assert trr.rr.compare([("a.json", first), ("b.json", first)])["verdict"] == "one-attempt"


# This repository's tree: read, never run ------------------------------------------------


def test_the_tests_owed_are_within_the_default_depth_and_the_heavy_files_are_left_out():
    found = eo.reach(ROOT)
    files, left = eo.chosen(found, 1)
    for test in eo.OWED:
        assert test.split("::")[0] in files, test
    assert set(eo.LEFT_OUT) & set(files) == set()
    assert all(t in left for t in eo.LEFT_OUT if t in found)
    every, beyond = eo.chosen(found, None)
    assert set(files) <= set(every) and set(beyond) <= set(eo.LEFT_OUT)
    # A file that holds a path itself is at distance 0 of that kind.
    assert found["tests/test_repro_repeat.py"]["repro-fresh"] == 0
    assert found["tests/test_profile_one_share_decision.py"]["dataset-profile"] == 1


def test_the_made_up_timing_of_this_tree_is_a_record_that_does_not_contradict_itself():
    head = "0123456789abcdef0123456789abcdef01234567"
    ((path, text),) = eo.made_up_profile(ROOT, head).items()
    on_file = egp.read_json_representation(ROOT / path)
    made = egp.load_json_representation(text, path)
    assert path == eo.PROFILE and made["commit"] == head[: len(on_file["commit"])]
    assert made["written_utc"] > on_file["written_utc"]
    moved = {k for k in made if made[k] != on_file[k]}
    assert {"commit", "commit_at_start", "written_utc"} <= moved
    assert moved <= {"commit", "commit_at_start", "written_utc", "inputs"}
    # No second is made up.
    assert made["runs"] == on_file["runs"] and made["comparison"] == on_file["comparison"]


@pytest.mark.parametrize("path", RECORDS, ids=lambda p: p.name)
def test_a_prediction_on_file_agrees_with_itself_and_with_its_commit(path, tmp_path):
    body = egp.read_json_representation(path)
    known = subprocess.run(
        ["git", "-C", str(ROOT), "cat-file", "-e", f"{body['commit']}^{{commit}}"],
        capture_output=True,
    )
    if known.returncode != 0:
        pytest.skip(f"the commit of {path.name} is not in this clone")
    assert eo.check(path) == []
    bad = tmp_path / path.name
    bad.write_text(json.dumps(body | {"new": ["tests/test_x.py::test_y"]}))
    assert _has(eo.check(bad), "`new` is not the flips that no entry names")
    bad.write_text(json.dumps(body | {"files": body["files"][1:]}))
    assert _has(eo.check(bad), "the files it ran are not those its commit gives")


def test_a_file_that_is_no_record_of_a_prediction_is_refused(tmp_path):
    (tmp_path / "x.json").write_text("{}")
    assert _has(eo.check(tmp_path / "x.json"), "not a record of `predict`")
    assert _has(eo.check(tmp_path / "none.json"), "not read")


# Partial copies -------------------------------------------------------------------------


def _not_stale(repo: Path, kinds: set[str]) -> list[str]:
    return []


def _clone(commit: str, seconds: float = 10.0) -> str:
    return json.dumps(trr._report(seconds) | {"commit": commit, "source_worktree_dirty": False})


def _whole(at_holder: dict) -> tuple[Path, str, str, str]:
    """A whole placement at H1: the report, its first attempt, the timing, the lines."""
    toy, h1 = at_holder["repo"], at_holder["H1"]
    last = te.FRESH.format(h1[:7])
    first = last.replace(".json", "_attempt1.json")
    for path, text in {
        last: _clone(h1, 20.0),
        first: _clone(h1, 10.0),
        te.PROFILE: te._profile(toy, h1),
        "docs/REPRODUCE.md": "runs\nof it\n",
        "docs/DECISIONS.md": "log\nan entry\n",
    }.items():
        (toy / path).parent.mkdir(parents=True, exist_ok=True)
        (toy / path).write_text(text)
    return toy, h1, last, first


def test_a_whole_copy_has_nothing_against_it(at_holder):
    toy, _, _, _ = _whole(at_holder)
    assert eo.closure_problems(toy, stale=_not_stale) == []
    seen: list = []
    eo.closure_problems(toy, stale=lambda r, kinds: seen.append(kinds) or [])
    assert seen == [{"repro-fresh", "dataset-profile"}]


def test_a_copy_without_an_entry_in_the_log(at_holder):
    toy, _, _, _ = _whole(at_holder)
    _git(toy, "checkout", "--", "docs/DECISIONS.md")
    assert eo.closure_problems(toy, stale=_not_stale) == [
        "docs/DECISIONS.md is unchanged: a record is registered with an entry"
    ]


def test_a_first_attempt_copied_without_the_report_it_repeats(at_holder):
    """What `collect --repeats` leaves if the last report is taken out again."""
    toy, _, last, first = _whole(at_holder)
    (toy / last).unlink()
    (problem,) = eo.closure_problems(toy, stale=_not_stale)
    assert first in problem and f"the report it repeats, {last}, is not there" in problem


def test_a_copy_of_the_report_under_the_name_of_an_attempt_is_not_a_repeat(at_holder):
    toy, _, last, first = _whole(at_holder)
    shutil.copyfile(toy / last, toy / first)
    (problem,) = eo.closure_problems(toy, stale=_not_stale)
    assert "is `one-attempt` by scripts/repro_repeat.py" in problem
    assert "hold the same seconds for every step" in problem


def test_an_attempt_that_differs_in_a_result_or_is_of_another_commit(at_holder):
    toy, _, _, first = _whole(at_holder)
    body = json.loads((toy / first).read_text())
    body["steps"][1]["status"] = "failed"
    (toy / first).write_text(json.dumps(body))
    assert _has(eo.closure_problems(toy, stale=_not_stale), "is `differ` by")
    other = _git(toy, "rev-list", "--max-parents=0", "HEAD")
    (toy / first).write_text(_clone(other, 10.0))
    problems = eo.closure_problems(toy, stale=_not_stale)
    assert _has(problems, "is `not-comparable` by") and _has(problems, "whose files are not HEAD's")


def test_a_copy_that_crosses_the_tree_limit_is_named_before_the_commit(at_holder, monkeypatch):
    clean = eo.hygiene.visible_tree_bytes(at_holder["repo"])
    toy, _, _, _ = _whole(at_holder)
    monkeypatch.setattr(eo.hygiene, "MAX_TREE_BYTES", clean + 1)
    problems = eo.closure_problems(toy, stale=_not_stale)
    assert _has(problems, "above the slim-release limit")
    assert _has(problems, "the evidence commit would fail hygiene")


def test_a_record_copied_without_the_generated_lines_that_carry_it(at_holder):
    toy, _, _, _ = _whole(at_holder)

    def stale(r: Path, kinds: set[str]) -> list[str]:
        return [f"lines of {k}" for k in sorted(kinds)]

    assert eo.closure_problems(toy, stale=stale) == [
        "lines of dataset-profile",
        "lines of repro-fresh",
    ]
    # The timing alone: only its command is asked.
    for path in ev.dirty(toy):
        if ev.path_class(path) == "record" and path != te.PROFILE:
            (toy / path).unlink()
    assert eo.closure_problems(toy, stale=stale) == ["lines of dataset-profile"]


def test_a_page_that_follows_from_the_record_copied_with_it_is_a_gap_of_the_order(at_holder):
    """D260: the timing in place, D254's page made again from it. The commit of records
    refuses the page; without the page a test of it fails at the second holder."""
    toy, h1, _, _ = _whole(at_holder)
    (toy / PAGE).write_text("of the new record\n")
    problems = eo.closure_problems(toy, stale=_not_stale)
    assert _has(problems, f"1 changes outside the paths of evidence: {PAGE}")
    assert _has(problems, "the order cannot place the record (rule 7)")
    assert ev.commit(toy, say=lambda _: None) == 1 and _git(toy, "rev-parse", "HEAD") == h1


def test_the_lines_and_the_entry_copied_with_no_record(at_holder):
    toy, _, _, _ = _whole(at_holder)
    for path in ev.dirty(toy):
        if ev.path_class(path) == "record":
            _git(toy, "checkout", "--", path) if path == te.PROFILE else (toy / path).unlink()
    assert eo.closure_problems(toy, stale=_not_stale) == ["no record of a run is added or changed"]


def test_a_record_of_the_holder_copied_after_the_holder_moved(at_holder):
    """The files were written at H1; work was committed before they were copied."""
    toy, h1, last, _ = _whole(at_holder)
    _git(toy, "stash", "-u", "-q")
    _commit(toy, {"src/a.py": "a = 5\n"}, "work")
    _git(toy, "stash", "pop", "-q")
    problems = eo.closure_problems(toy, stale=_not_stale)
    assert sum("whose files are not HEAD's" in p for p in problems) == 3
    assert _has(problems, f"{last} is of {h1[:12]}")


def test_a_test_changed_with_the_attempt_it_would_fail_on_is_a_gap_of_the_order(at_holder):
    """D260's other case: the first attempt in place, and D253's test, which holds the
    tree to no real repeat, changed so that it passes. A test is not a path of evidence."""
    toy, h1, _, _ = _whole(at_holder)
    held = "tests/test_repro_repeat.py"
    (toy / held).parent.mkdir(parents=True, exist_ok=True)
    (toy / held).write_text("# changed to let the attempt in\n")
    problems = eo.closure_problems(toy, stale=_not_stale)
    assert _has(problems, f"{held}: changed with a record and not a path of evidence")
    assert ev.commit(toy, say=lambda _: None) == 1 and _git(toy, "rev-parse", "HEAD") == h1


def test_a_record_on_file_taken_out_by_the_copy_is_named(at_holder):
    """A copy that replaces: the timing on file removed while new records are added."""
    toy, _, _, _ = _whole(at_holder)
    assert te.PROFILE in _git(toy, "ls-files", "--", te.PROFILE)
    (toy / te.PROFILE).unlink()
    (problem,) = eo.closure_problems(toy, stale=_not_stale)
    assert problem.startswith(f"{te.PROFILE} is a record on file and is taken out")


@pytest.mark.parametrize("which", ["last", "first", "timing"])
def test_a_record_cut_short_by_the_copy_is_named(at_holder, which):
    """Half of the bytes of a record: a copy that was interrupted."""
    toy, _, last, first = _whole(at_holder)
    path = {"last": last, "first": first, "timing": te.PROFILE}[which]
    whole = (toy / path).read_bytes()
    (toy / path).write_bytes(whole[: len(whole) // 2])
    problems = eo.closure_problems(toy, stale=_not_stale)
    assert problems and _has(problems, "is not JSON")
    assert ev.commit(toy, say=lambda _: None) == 1


def test_the_entry_alone_or_the_lines_alone_is_no_commit_of_records(at_holder):
    toy, _, _, _ = _whole(at_holder)
    for path in ev.dirty(toy):
        if path != "docs/DECISIONS.md":
            _git(toy, "checkout", "--", path) if _git(toy, "ls-files", "--", path) else (
                toy / path
            ).unlink()
    assert ev.dirty(toy) == ["docs/DECISIONS.md"]
    assert eo.closure_problems(toy, stale=_not_stale) == ["no record of a run is added or changed"]


def test_a_record_copied_one_commit_late_is_of_no_holder(at_holder):
    """A report of H1 left behind by a first copy and copied on the commit of records:
    that commit's files are no longer H1's, so the record is of another tree."""
    toy, h1, _, _ = _whole(at_holder)
    assert ev.commit(toy, say=lambda _: None) == 0
    made = _git(toy, "rev-parse", "HEAD")
    late = te.FRESH.format("late")
    (toy / late).write_text(_clone(h1, 30.0))
    (toy / "docs/DECISIONS.md").write_text("log\nan entry\nanother\n")
    (problem,) = eo.closure_problems(toy, stale=_not_stale)
    assert problem.startswith(f"{late} is of {h1[:12]}, whose files are not HEAD's")
    assert ev.commit(toy, say=lambda _: None) == 1 and _git(toy, "rev-parse", "HEAD") == made


# The history of this repository ---------------------------------------------------------

W12_TIP = "1c9c8dc960b1"
W13_TIP = "854f2f6e65dc167fe9bbdd0bf36d08cb8a8e982e"


def _in_this_clone(commit: str) -> bool:
    r = subprocess.run(
        ["git", "-C", str(ROOT), "cat-file", "-e", f"{commit}^{{commit}}"], capture_output=True
    )
    shallow = subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "--is-shallow-repository"],
        capture_output=True,
        text=True,
    )
    return r.returncode == 0 and shallow.stdout.strip() == "false"


def test_the_tip_of_the_thirteenth_wave_is_said_to_have_regressed_and_the_twelfth_not():
    """What the verifier of the thirteenth wave found by hand (N1), read from git: the
    walk under 854f2f6 is in the order's grammar, places the clone's report, and leaves
    the timing, which held at the tip before it, with no record that holds."""
    if not (_in_this_clone(W13_TIP) and _in_this_clone(W12_TIP)):
        pytest.skip("the history of the twelfth and thirteenth waves is not in this clone")
    try:
        r, before = eo.walk(ROOT, W13_TIP), eo.walk(ROOT, W12_TIP)
    except (ev.EvidenceError, eo.OrderError, eo.rh.HolderError) as e:
        pytest.skip(f"the history could not be read: {e}")
    assert [c["role"] for c in r["commits"]] == [
        "holder",
        "observation",
        "evidence",
        "holder",
        "observation",
    ]
    assert r["order_problems"] == [] and r["regressed"] == ["dataset-profile"]
    assert r["kinds"]["repro-fresh"]["state"] == "placed" and r["repeat_placed"] == []
    assert r["before_was_ok"] is True and r["status_ok"] is False
    assert before["verdict"] == "in order" and before["regressed"] == []
    assert {k["state"] for k in before["kinds"].values()} == {"placed"}


def test_the_stale_lines_are_asked_of_the_command_of_each_kind_and_of_no_other(tmp_path):
    """With a stand-in for python that always fails, each kind names its own commands."""
    fails = tmp_path / "fails"
    fails.write_text("#!/bin/sh\nexit 1\n")
    fails.chmod(0o755)
    # Since D272 the timing also names D254's page, and every kind D258's packets.
    packets = (
        "tests/fixtures/repro/owner_decision_packets.json, docs/OWNER-DECISION-PACKETS.md "
        "does not carry the lines of the records on file: `make owner-decision-packets`"
    )
    assert eo.stale_generated(ROOT, {"dataset-profile"}, python=str(fails)) == [
        "docs/REPRODUCE.md does not carry the lines of the records on file: "
        "`make dataset-tests-profile-doc`",
        packets,
        "docs/PROFILE-ONE-SHARE-DECISION.md does not carry the lines of the records on file: "
        "`make dataset-tests-one-share-decision`",
    ]
    rig = eo.stale_generated(ROOT, {"rig-smoke"}, python=str(fails))
    assert len(rig) == 3 and rig[-1] == packets
    assert not any("one-share" in line for line in rig)
    assert eo.stale_generated(ROOT, set(), python=str(fails)) == []
