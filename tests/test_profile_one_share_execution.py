"""D254's choices for the one-share record of the dataset tests, each as a package (D265).

Nothing here runs a dataset test, and no choice is made in the working tree: a removal is
computed in memory or written in a copy, and the rehearsal works in a clone under a
temporary directory with the profiler replaced by a function that writes a file.

Held here: that the committed record and page are what the tree gives; that neither reads
`artifacts/dataset_tests/profile.json` (the package is computed in a copy without it) nor
holds a verdict about the tree's commit; that the removal takes out the rows, the targets
and the files it names and nothing else, and refuses a tree that is not shaped as it
expects without writing; that what a removal leaves is classified and holds no removed
file; that a choice is refused without an owner and an entry that names it, and that the
two entries that decide nothing are not accepted; that the three choices, rehearsed in a
clone, change the package's paths and no other and are taken back to the byte, before
the commit and after it; and that the rehearsal on file does not contradict itself.

Not held here: that the rehearsal on file is of this tree (the script says, and fails
nothing: it is a dated record). That a refresh or a removal was ever made on this
repository. Neither was (D254, D265).
"""

from __future__ import annotations

import ast
import importlib.util
import json
import shutil
import subprocess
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
dec = _load("profile_one_share_decision")
ex = _load("profile_one_share_execution")

NEEDED = (*ex.GONE, ex.BUILDER, ex.VALIDATOR, ex.MAKEFILE)


@pytest.fixture(scope="module")
def body() -> dict:
    return ex.package()


@pytest.fixture
def copy(tmp_path) -> Path:
    """The files a removal reads, and no other: the record on file is not among them."""
    for rel in NEEDED:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, tmp_path / rel)
    return tmp_path


def _status() -> str:
    return subprocess.run(
        ["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, check=False
    ).stdout


def test_the_committed_record_and_page_are_what_the_tree_gives(body):
    if body["choices"]["remove"]["left_naming"] is None:
        pytest.skip("git does not answer here: the files that name the record are not known")
    stale = "stale: make dataset-tests-one-share-execution"
    assert (ROOT / ex.RECORD).read_text() == ex.text_of(body), f"{ex.RECORD} is {stale}"
    assert (ROOT / ex.PAGE).read_text() == ex.page(body), f"{ex.PAGE} is {stale}"


def test_the_package_does_not_read_the_record_on_file(copy, body):
    # D260: the first timing made after D254 could not be placed because a page moved with
    # it. This one is computed where that record does not exist.
    assert not (copy / dec.ON_FILE).exists()
    there = ex.package(copy)
    assert there["choices"]["remove"]["left_naming"] is None  # no git in the copy
    for name in ex.CHOICES:
        mine, theirs = body["choices"][name], there["choices"][name]
        for key in (
            "paths",
            "hashed_inputs_moved",
            "runs_owed",
            "cost",
            "evidence_effect",
            "tree_bytes",
            "freshness",
            "rollback",
        ):
            assert mine[key] == theirs[key], (name, key)


def test_no_verdict_seconds_or_commit_of_the_profile_is_stored(body):
    text = ex.text_of(body) + ex.page(body)
    on_file = json.loads((ROOT / dec.ON_FILE).read_text())
    assert str(on_file["commit"]) not in text
    for run in on_file["runs"].values():
        if run:
            assert str(run["wall_s"]) not in text and str(run["cpu_s"]) not in text
    assert "is STALE for" not in text and "CURRENT" not in text
    assert "the owner has not chosen" in ex.page(body)
    assert tuple(body["choices"]) == dec.OPTIONS


def test_the_removal_takes_out_the_rows_the_targets_and_the_files_and_nothing_else(copy):
    plan = ex.removal(copy)
    assert plan["removed"] == list(ex.GONE)
    for rel in (ex.BUILDER, ex.VALIDATOR):
        before, after = (copy / rel).read_text(), plan["edited"][rel]
        ast.parse(after)
        assert plan["taken_out"][rel]["rows"] == sorted(ex.ROWS)
        assert not any(row in after for row in ex.ROWS)
        # every line that is left is a line that was there, in order
        kept, it = after.splitlines(), iter(before.splitlines())
        assert all(line in it for line in kept)
        dropped = len(before.splitlines()) - len(kept)
        assert dropped >= len(ex.ROWS)
    make_before, make_after = (copy / ex.MAKEFILE).read_text(), plan["edited"][ex.MAKEFILE]
    targets = plan["taken_out"][ex.MAKEFILE]["targets"]
    assert targets and ex.REPEAT_SCRIPT not in make_after
    phony = next(line for line in make_after.splitlines() if line.startswith(".PHONY:"))
    was = next(line for line in make_before.splitlines() if line.startswith(".PHONY:"))
    assert set(was.split()) - set(phony.split()) == set(targets)
    for name in targets:
        assert f"\n{name}:" in make_before and f"\n{name}:" not in make_after
    # the targets of other scripts stand
    assert "\ndataset-tests-one-share-decision:" in make_after
    assert "\ndataset-records-status:" in make_after


def test_the_removal_writes_what_it_computed(copy):
    plan = ex.removal(copy)
    ex.write_removal(copy)
    assert not any((copy / rel).exists() for rel in ex.GONE)
    for rel, text in plan["edited"].items():
        assert (copy / rel).read_text() == text
    with pytest.raises(ex.Unplaced):
        ex.removal(copy)  # a second removal finds nothing to take out


@pytest.mark.parametrize("rel", [ex.BUILDER, ex.VALIDATOR])
def test_a_tree_not_shaped_as_expected_is_refused_and_nothing_is_written(copy, rel):
    path = copy / rel
    path.write_text(path.read_text().replace(f'"{ex.ROWS[0]}"', '"dataset_tests/other.json"'))
    before = {r: (copy / r).read_bytes() for r in NEEDED}
    with pytest.raises(ex.Unplaced):
        ex.write_removal(copy)
    assert {r: (copy / r).read_bytes() for r in NEEDED} == before


def test_a_row_that_shares_its_line_is_refused():
    with pytest.raises(ex.Unplaced):
        ex.without_rows('T = ("a/x.json", "b")\n', ("a/x.json",), "t.py")
    text, found = ex.without_rows('T = (\n    # of x\n    "a/x.json",\n)\n', ("a/x.json",), "t.py")
    assert found == ["a/x.json"] and text == "T = (\n)\n"  # the comment over it goes too
    text, _ = ex.without_rows(
        'T = (\n    # of both\n    "a/x.json",\n    "b",\n)\n', ("a/x.json",), "t.py"
    )
    assert "# of both" in text  # it still stands over a row


def test_what_a_removal_leaves_is_classified_and_holds_no_removed_file(body):
    left = body["choices"]["remove"]["left_naming"]
    if left is None:
        pytest.skip("git does not answer here")
    by = {row["path"]: row for row in left}
    assert not set(by) & set(ex.GONE)
    assert {row["kind"] for row in left} <= set(ex.KINDS_OF_LEFT)
    assert by[ex.DECISIONS]["kind"] == "history"
    assert by[dec.PAGE]["kind"] == "generated" and by[dec.PAGE]["command"]
    assert by["scripts/profile_one_share_decision.py"]["kind"] == "loads-the-removed-script"
    assert by["docs/REPRODUCE.md"]["kind"] == "by-hand"
    # the edited files are read as edited: the rows are out of the two tables
    assert ex.BUILDER not in by and ex.VALIDATOR not in by
    # no line number is stored: one moves with every edit above it
    assert all("lines" not in row for row in left)
    with_lines = ex.left_naming(lines=True)
    assert [r["path"] for r in with_lines] == list(by) and all(r["lines"] for r in with_lines)


def test_freshness_is_each_records_own_list_of_what_it_reads(body):
    def moved(choice: str) -> dict:
        return {r["record"]: r for r in body["choices"][choice]["freshness"]}

    keep, refresh, remove = moved("keep-dated"), moved("refresh"), moved("remove")
    assert all(not r["reads_moved"] and not r["record_written"] for r in keep.values())
    assert body["choices"]["keep-dated"]["runs_owed"] == []
    # a refresh moves no file the profile holds a hash of; a removal moves two
    assert refresh["profile"]["reads_moved"] == []
    assert body["choices"]["refresh"]["hashed_inputs_moved"] == []
    assert refresh["one-share"]["record_written"] and refresh["repeat"]["record_written"]
    hashed = body["choices"]["remove"]["hashed_inputs_moved"]
    assert hashed == sorted(p for p in (ex.BUILDER, ex.VALIDATOR) if p in profile.INPUTS)
    assert remove["profile"]["reads_moved"] == hashed and hashed
    assert remove["one-share"]["record_removed"] and remove["repeat"]["record_removed"]
    assert not remove["profile"]["record_removed"]
    # the two records with no list are said to have none
    assert not remove["dry-run"]["decided_by_a_list_of_files"]
    assert remove["dry-run"]["reads_moved"] is None
    owed = body["choices"]["remove"]["runs_owed"]
    assert [r["when"].split(":")[0] for r in owed] == ["always"]
    assert [r["shares"] for r in body["choices"]["refresh"]["runs_owed"]][0] == 1


def test_a_choice_is_refused_without_an_owner_and_an_entry_that_names_it(tmp_path):
    (tmp_path / "docs").mkdir()
    # made-up numbers, built so that no entry of the real file is cited by this one
    chose, other, absent = ("D" + n for n in ("900", "901", "999"))
    (tmp_path / ex.DECISIONS).write_text(
        f"**{chose}. The owner chose `remove` for profile_one_share (a made-up entry).** x\n\n"
        f"**{other}. Something else.** y `remove`\n"
    )

    def asked(choice, decision, by):
        return ex.decision_problems(choice, decision, by, tmp_path)

    assert asked("remove", chose, "the owner") == []
    assert any("--decided-by" in p for p in asked("remove", chose, None))
    assert any("--decided-by" in p for p in asked("remove", chose, "  "))
    assert any("no entry" in p for p in asked("remove", absent, "the owner"))
    assert any("does not name" in p for p in asked("refresh", chose, "the owner"))
    assert any("does not name" in p for p in asked("remove", other, "the owner"))
    assert any("not the number" in p for p in asked("remove", "nine", "the owner"))
    for nothing in (ex.OF, ex.DECISION, ex.DEEPENED):
        assert any("decides nothing" in p for p in asked("remove", nothing, "the owner"))


def test_apply_without_a_decision_writes_nothing(capsys):
    before = _status()
    for choice in ex.CHOICES:
        assert ex.apply(choice, None, None, []) == ex.REFUSED_EXIT
        assert ex.apply(choice, ex.DECISION, "an AI assistant", []) == ex.REFUSED_EXIT
    assert "refused, nothing was done" in capsys.readouterr().out
    assert _status() == before
    assert all((ROOT / rel).is_file() for rel in ex.GONE)


def test_the_plan_of_each_choice_says_what_holds_now_and_stores_nothing():
    before = _status()
    for choice in ex.CHOICES:
        said = "\n".join(ex.plan_said(choice))
        assert "nothing is run or written" in said
        assert "taken back" in said
    keep = "\n".join(ex.plan_said("keep-dated"))
    refresh = "\n".join(ex.plan_said("refresh"))
    remove = "\n".join(ex.plan_said("remove"))
    assert "owed: no run of the dataset tests" in keep
    assert "not a forecast" in refresh
    assert "docs/REPRODUCE.md:" in remove
    for said in (keep, refresh, remove):
        assert "tree bytes now:" in said and "owner-attestation boundary:" in said
        assert "exact cost shape:" in said and "evidence effect:" in said
    assert "collected-test rows" in refresh and "plus one validation" in refresh
    assert _status() == before


def test_exact_costs_evidence_bytes_and_boundaries(body):
    unit = body["cost_unit"]
    assert unit["validator_validations_of_a_clean_build"] == 1
    assert unit["dataset_test_passes"] == 2 and unit["pass_modes"] == list(dec.KINDS)
    keep, refresh, remove = (body["choices"][c] for c in ex.CHOICES)
    assert keep["cost"]["at_most"] == 0
    assert refresh["cost"]["profiler_invocations"] == {
        "always": 1,
        "if_the_profile_on_file_is_not_current": 1,
        "rollback_after_a_profile_was_timed_again": 0,
    }
    assert remove["cost"]["at_most"] == 2
    assert refresh["evidence_effect"]["dataset_profile_inputs_moved"] == []
    assert remove["evidence_effect"]["dataset_profile"] == "stale until timed again"
    assert all(
        not c["evidence_effect"]["one_share_counts_as_release_evidence"]
        for c in (keep, refresh, remove)
    )
    rb = remove["tree_bytes"]
    assert rb["net_bytes"] == rb["bytes_after"] - rb["bytes_before"] < 0
    assert "the decision entry" in rb["not_in_this_count"]
    assert refresh["tree_bytes"]["record_bytes_before"] == sum(
        (ROOT / p).stat().st_size for p in (dec.PAIRED, dec.ONE_SHARE, dec.REPEAT)
    )
    assert "not proof of owner assent" in body["owner_attestation"]["boundary"]
    assert any("does not erase the choice" in x for x in body["rollback_boundaries"])
    pressure = ex.tree_pressure()
    if pressure is not None:
        assert pressure["headroom"] == pressure["limit"] - pressure["tracked_bytes"]
    assert "tracked_bytes" not in ex.text_of(body)


def test_the_three_choices_rehearsed_in_a_clone_are_taken_back_to_the_byte(tmp_path):
    before = _status()
    try:
        got = ex.rehearse(scratch=tmp_path / "clone", measure=False, run_tests=False)
    except subprocess.CalledProcessError as exc:
        pytest.skip(f"git cannot clone this copy: {exc}")
    assert _status() == before and not (tmp_path / "clone").exists()
    assert tuple(got["choices"]) == ex.CHOICES
    for name, choice in got["choices"].items():
        assert all(choice["holds"].values()), (name, choice["holds"])
    keep, refresh, remove = (got["choices"][c] for c in ex.CHOICES)
    assert keep["paths_changed"] == [] and list(keep["holds"]) == [
        "the paths changed are the package's, no more and no fewer"
    ]
    assert refresh["paths_changed"] == sorted([dec.PAIRED, dec.ONE_SHARE, dec.REPEAT])
    assert refresh["made"]["exit"] == 0
    assert remove["paths_changed"] == sorted(NEEDED)
    for choice in (refresh, remove):
        assert len(choice["holds"]) >= 4
    # after a refresh D254's page is owed and the comparison holds; after a removal the
    # comparison's script is gone
    assert refresh["checks_after"] == {
        f"{ex.OF}'s page is what the tree gives": False,
        "the comparison is what its records give": True,
    }
    assert remove["checks_after"]["the comparison is what its records give"] is None
    assert got["every_check_held"]


def test_the_rehearsal_on_file_does_not_contradict_itself():
    path = ROOT / ex.REHEARSAL
    if not path.is_file():
        pytest.skip("no rehearsal is on file")
    body = json.loads(path.read_text())
    assert ex.rehearsal_problems(body) == []
    assert body["measured"] and body["tests_run"]
    # negative results stay: the record is kept whether or not every check held
    assert isinstance(body["every_check_held"], bool)
    bad = dict(body, every_check_held=not body["every_check_held"])
    assert ex.rehearsal_problems(bad)
    assert ex.rehearsal_problems(dict(body, commit="854f2f6"))
    assert ex.rehearsal_problems(dict(body, working_copy_differed_from_the_commit=True))
    # no figure of a timing is in it: the stand-ins are not measurements
    text = path.read_text()
    assert "wall_s" not in text and "cpu_s" not in text
