"""CI deals `make test` to several machines; the last job must refuse anything short of
the whole green run. Held here on made-up and real small-project shares: the split by
file, every refusal, the workflow wiring, and that the checker starts no test (D170)."""

from __future__ import annotations

import copy
import importlib.util
import inspect
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
WORKFLOW = ROOT / ".github" / "workflows" / "validate.yml"


def _load(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


shares = _load("test_shares")
shard = _load("pytest_shard")

IDS = [f"tests/t{f}.py::test_{i}" for f, n in enumerate([3, 1, 2, 1, 3, 1]) for i in range(n)]
GATE = (IDS[4],)


def _reports(collected: list[str], count: int) -> list[dict]:
    return [
        {
            "version": 1,
            "shard": {"index": i, "count": count},
            "by": "file",
            "finished": True,
            "exitstatus": 0,
            "collect_only": False,
            "collected": list(collected),
            "selected": shard.share_by_file(collected, i, count),
            "results": {
                n: {"outcome": "passed", "cpu_s": 0.5, "wall_s": 1.0}
                for n in shard.share_by_file(collected, i, count)
            },
        }
        for i in range(count)
    ]


def _write(folder: Path, reports: list[dict | None]) -> Path:
    folder.mkdir(exist_ok=True)
    for i, rep in enumerate(reports):
        if rep is not None:
            (folder / f"share-{i}.json").write_text(json.dumps(rep))
    return folder


# the split by file


def test_the_split_by_file_is_a_partition_that_keeps_every_file_whole():
    assert shard.files_of(IDS) == [f"tests/t{f}.py" for f in range(6)]
    assert shard.share_by_file(IDS, 0, 4) == IDS[0:3] + IDS[7:10]
    assert shard.share_by_file(IDS, 1, 4) == [IDS[3], IDS[10]]
    assert shard.share_by_file(IDS, 2, 4) == IDS[4:6]
    assert shard.share_by_file(IDS, 3, 4) == [IDS[6]]
    # A repeated file stays in the share of its first test.
    mixed = [IDS[0], IDS[3], IDS[1], IDS[4], IDS[2]]
    for ids in (IDS, mixed):
        for count in range(1, 9):
            dealt = [shard.share_by_file(ids, i, count) for i in range(count)]
            assert sorted(n for part in dealt for n in part) == sorted(ids)
            owner = {}
            for i, part in enumerate(dealt):
                assert part == [n for n in ids if n in set(part)]
                for n in part:
                    assert owner.setdefault(n.split("::")[0], i) == i
    assert shard.share_by_file([], 0, 3) == []
    assert shard.SPLITS == {"position": shard.share, "file": shard.share_by_file}


# what the check refuses


@pytest.mark.parametrize("count", [1, 2, 4, 6])
def test_every_share_green_is_not_refused(tmp_path, count):
    folder = _write(tmp_path / "r", _reports(IDS, count))
    problems, found = shares.check(folder, count, IDS, GATE)
    assert problems == [] and found["problems"] == []
    assert found["passed"] == found["collected"] == found["with_an_outcome"] == len(IDS)
    dealt = [len(shard.share_by_file(IDS, i, count)) for i in range(count)]
    assert [row["tests"] for row in found["per_share"]] == dealt


def test_a_skipped_test_is_listed_and_is_not_a_refusal_unless_it_must_pass(tmp_path):
    reports = _reports(IDS, 4)
    reports[1]["results"][IDS[3]]["outcome"] = "skipped"
    folder = _write(tmp_path / "r", reports)
    problems, found = shares.check(folder, 4, IDS, GATE)
    assert problems == [] and found["skipped"] == [IDS[3]] and found["passed"] == len(IDS) - 1
    assert found["skip_causes"]["unknown"] == 1
    # The same skip on a test that runs other tests is a refusal.
    problems, _ = shares.check(folder, 4, IDS, (IDS[3],))
    assert problems == [f"{IDS[3]}: skipped, and it must pass"]


def _lose_a_report(reports):
    reports[2] = None


def _stop_a_share_early(reports):
    reports[1]["finished"], reports[1]["exitstatus"] = False, None
    del reports[1]["results"][IDS[10]]


def _finish_with_no_exit_status(reports):
    reports[0]["exitstatus"] = None


def _exit_status_true_is_not_zero(reports):
    reports[0]["exitstatus"] = False


def _exit_nonzero(reports):
    reports[3]["exitstatus"] = 1


def _fail_a_test(reports):
    reports[3]["results"][IDS[6]]["outcome"] = "failed"
    reports[3]["exitstatus"] = 1


def _fail_a_test_and_exit_zero(reports):
    reports[3]["results"][IDS[6]]["outcome"] = "failed"


def _leave_a_test_not_run(reports):
    reports[0]["results"][IDS[8]]["outcome"] = "not run"


def _drop_a_test(reports):
    del reports[0]["results"][IDS[8]]


def _deselect_a_test(reports):
    del reports[0]["results"][IDS[8]]
    reports[0]["selected"].remove(IDS[8])


def _run_a_test_twice(reports):
    reports[0]["results"][IDS[3]] = {"outcome": "passed"}


def _split_by_position(reports):
    for i, rep in enumerate(reports):
        rep["by"] = "position"
        rep["selected"] = IDS[i::4]
        rep["results"] = {n: {"outcome": "passed"} for n in IDS[i::4]}


def _say_by_position_and_run_by_file(reports):
    reports[2]["by"] = "position"


def _no_word_on_the_split(reports):
    del reports[2]["by"]


def _split_one_file_over_two_shares(reports):
    moved = reports[0]["results"].pop(IDS[9])
    reports[0]["selected"].remove(IDS[9])
    reports[3]["results"][IDS[9]] = moved
    reports[3]["selected"].append(IDS[9])


def _send_the_same_share_twice(reports):
    reports[2] = copy.deepcopy(reports[1])


def _shares_of_another_count(reports):
    reports[:] = _reports(IDS, 5)[:4]


def _collect_fewer(reports):
    for rep in reports:
        rep["collected"] = IDS[:-1]


def _collect_more_in_one_share(reports):
    reports[1]["collected"] = [*IDS, "tests/t.py::test_new"]


def _collect_only(reports):
    reports[0]["collect_only"] = True


def _skip_the_gate(reports):
    reports[2]["results"][IDS[4]]["outcome"] = "skipped"


def _empty_results(reports):
    for rep in reports:
        rep["results"], rep["selected"] = {}, []


@pytest.mark.parametrize(
    "spoil",
    [
        _lose_a_report,
        _stop_a_share_early,
        _finish_with_no_exit_status,
        _exit_status_true_is_not_zero,
        _exit_nonzero,
        _fail_a_test,
        _fail_a_test_and_exit_zero,
        _leave_a_test_not_run,
        _drop_a_test,
        _deselect_a_test,
        _run_a_test_twice,
        _split_by_position,
        _say_by_position_and_run_by_file,
        _no_word_on_the_split,
        _split_one_file_over_two_shares,
        _send_the_same_share_twice,
        _shares_of_another_count,
        _collect_fewer,
        _collect_more_in_one_share,
        _collect_only,
        _skip_the_gate,
        _empty_results,
    ],
    ids=lambda f: f.__name__.lstrip("_"),
)
def test_shares_that_are_not_the_whole_run_green_are_refused(tmp_path, spoil):
    reports = _reports(IDS, 4)
    spoil(reports)
    folder = _write(tmp_path / "r", reports)
    problems, found = shares.check(folder, 4, IDS, GATE)
    assert problems and found["problems"] == problems


# the commit binding (D322)

OTHER = "0" * 40


def _bind(reports, head, dirty=False, version=2):
    for rep in reports:
        rep["version"] = version
        rep["commit"] = {"head": head, "dirty": dirty}


def _strict_bind(reports, head, dirty=False, end_head=None, end_dirty=False):
    for rep in reports:
        rep["version"] = 3
        rep["commit"] = {
            "head": head,
            "dirty": dirty,
            "end_head": head if end_head is None else end_head,
            "end_dirty": end_dirty,
        }


def test_unbound_reports_are_the_old_schema_and_bound_ones_are_named(tmp_path):
    folder = _write(tmp_path / "r", _reports(IDS, 4))
    problems, found = shares.check(folder, 4, IDS, GATE)
    assert problems == [] and found["commit"]["bound"] == [] and found["commit"]["strict"] is False
    assert isinstance(found["commit"]["tree"], str)  # this repository is a git tree
    reports = _reports(IDS, 4)
    _bind(reports, shares.repo_head(ROOT), dirty=True)
    problems, found = shares.check(_write(tmp_path / "b", reports), 4, IDS, GATE)
    assert problems == [] and found["commit"]["bound"] == [shares.repo_head(ROOT)]
    assert found["commit"]["strict"] is False  # version 2's dirty flag stays historical metadata


def test_wrong_or_malformed_commit_bindings_are_refused(tmp_path):
    here = shares.repo_head(ROOT)

    def problems_of(reports):
        return shares.check(_write(tmp_path / "r", reports), 4, IDS, GATE)[0]

    reports = _reports(IDS, 4)  # all of one other commit
    _bind(reports, OTHER)
    assert any("the shares are of commit" in p for p in problems_of(reports))
    reports = _reports(IDS, 4)  # disagreeing
    _bind(reports, here)
    reports[2]["commit"] = {"head": OTHER, "dirty": False}
    assert any("not of one commit" in p for p in problems_of(reports))
    reports = _reports(IDS, 4)  # not a hash, and not one object
    _bind(reports, "123" + "0" * 40)
    reports[1]["commit"] = "not a dict"
    problems = problems_of(reports)
    assert any("is not a commit hash" in p for p in problems)
    assert any("the commit binding is not one object" in p for p in problems)
    # git cannot say outside a git tree.
    assert shares.repo_head(tmp_path) is None and isinstance(here, str)


def test_version_three_strict_reports_pass_only_clean_at_the_same_head(tmp_path, monkeypatch):
    monkeypatch.setattr(shares, "repo_dirty", lambda root, exclude=(): False)
    here = shares.repo_head(ROOT)
    reports = _reports(IDS, 4)
    _strict_bind(reports, here)
    folder = _write(tmp_path / "strict", reports)
    problems, found = shares.check(folder, 4, IDS, GATE)
    assert problems == [] and found["commit"]["strict"] is True
    assert found["commit"]["transient_edit_revert"] == "not excluded"
    assert found["commit"]["external_monitor"] == "none claimed"
    boundary = found["commit"]["endpoint_boundary"]
    assert boundary == shares.endpoint_evidence()
    assert boundary["schema"] == "lacuna-endpoint-evidence-boundary/1"
    assert boundary["evidence_ceiling"] == "endpoint_only"
    assert boundary["transient_edit_revert"] == "not excluded"
    assert boundary["external_monitor"] == "none claimed"
    assert boundary["establishes_continuous_integrity"] is False
    assert boundary["establishes_holder_validation"] is False
    assert boundary["establishes_release_evidence"] is False

    def problems_of(mutate) -> list[str]:
        reps = _reports(IDS, 4)
        _strict_bind(reps, here)
        mutate(reps)
        return shares.check(_write(tmp_path / "bad", reps), 4, IDS, GATE)[0]

    assert any(
        "starts with a dirty" in p for p in problems_of(lambda r: _strict_bind(r, here, dirty=True))
    )
    assert any(
        "finishes with a dirty" in p
        for p in problems_of(lambda r: _strict_bind(r, here, end_dirty=True))
    )
    assert any(
        "no same-HEAD finish" in p
        for p in problems_of(lambda r: _strict_bind(r, here, end_head=OTHER))
    )

    def unbound(reps):
        for rep in reps:
            rep["commit"] = {"head": None, "dirty": None, "end_head": None, "end_dirty": None}

    assert problems_of(unbound)

    def no_commit(reps):
        del reps[0]["commit"]

    assert any("no commit binding" in p for p in problems_of(no_commit))

    def monitor_claim(reps):
        reps[0]["commit"]["external_monitor"] = "present"
        reps[1]["transient_edit_revert"] = "excluded"

    key_problems = problems_of(monitor_claim)
    assert sum("strict endpoint commit keys differ" in p for p in key_problems) == 1
    assert sum("strict endpoint report keys differ" in p for p in key_problems) == 1

    def missing_end_key(reps):
        del reps[3]["commit"]["end_dirty"]

    assert any("missing ['end_dirty']" in p for p in problems_of(missing_end_key))

    def mixed_legacy(reps):
        reps[2]["version"] = 2
        reps[2]["commit"] = {"head": here, "dirty": False}

    assert any("needs report version 3" in p for p in problems_of(mixed_legacy))
    # Strictness is attached to schema version 3 itself: it cannot be weakened by a legacy caller.
    reps = _reports(IDS, 4)
    _strict_bind(reps, here, dirty=True)
    assert shares.check(_write(tmp_path / "legacy-caller", reps), 4, IDS, GATE)[0]


def test_a_nested_monitor_field_is_a_strict_refusal_not_ignored_metadata(tmp_path, monkeypatch):
    monkeypatch.setattr(shares, "repo_dirty", lambda root, exclude=(): False)
    reports = _reports(IDS, 4)
    _strict_bind(reports, shares.repo_head(ROOT))
    for rep in reports:
        rep["shard"]["external_monitor"] = "present"
        first = next(iter(rep["results"]))
        rep["results"][first]["transient_edit_revert"] = "excluded"
    problems, _ = shares.check(_write(tmp_path / "strict", reports), 4, IDS, GATE)
    assert any("strict endpoint shard keys differ" in p for p in problems)
    assert any("strict endpoint result rows have bad keys" in p for p in problems)


def test_duplicate_report_keys_are_refused_as_ambiguous(tmp_path, monkeypatch):
    monkeypatch.setattr(shares, "repo_dirty", lambda root, exclude=(): False)
    reports = _reports(IDS, 4)
    _strict_bind(reports, shares.repo_head(ROOT))
    folder = _write(tmp_path / "strict", reports)
    text = json.dumps(reports[0])
    assert text.count('"finished": true') == 1
    duplicated = text.replace('"finished": true', '"finished": true, "finished": true', 1)
    (folder / "share-0.json").write_text(duplicated)
    problems = shares.check(folder, 4, IDS, GATE)[0]
    assert any("duplicate JSON object key 'finished'" in p for p in problems)


def test_explicit_strict_mode_does_not_reinterpret_historical_reports(tmp_path):
    here = shares.repo_head(ROOT)
    reports = _reports(IDS, 4)
    _bind(reports, here, dirty=False, version=2)
    folder = _write(tmp_path / "r", reports)
    assert shares.check(folder, 4, IDS, GATE)[0] == []
    problems = shares.check(folder, 4, IDS, GATE, require_strict_commit=True)[0]
    assert any("needs report version 3" in p for p in problems)
    # An unknown later schema is never read as legacy by this checker.
    reports = _reports(IDS, 4)
    for rep in reports:
        rep["version"] = 4
    assert any(
        "version 4" in p for p in shares.check(_write(tmp_path / "newer", reports), 4, IDS, GATE)[0]
    )


def test_the_report_file_itself_is_not_what_makes_a_strict_tree_dirty(tmp_path):
    def git(*args):
        return subprocess.run(["git", "-C", str(tmp_path), *args], capture_output=True, text=True)

    assert git("init", "-q").returncode == 0
    assert (
        git(
            "-c",
            "user.email=t@t",
            "-c",
            "user.name=t",
            "commit",
            "-q",
            "--allow-empty",
            "-m",
            "one",
        ).returncode
        == 0
    )
    report = tmp_path / "share-0.json"
    report.write_text("{}")
    assert shard.commit_state(tmp_path)["dirty"] is True
    assert shard.commit_state(tmp_path, report)["dirty"] is False
    (tmp_path / "other.txt").write_text("x")
    assert shard.commit_state(tmp_path, report)["dirty"] is True


def test_the_plugin_binds_a_git_tree_and_leaves_a_plain_folder_unbound(project, tmp_path):
    folder = project(SEVEN, 2)
    report = json.loads((folder / "share-0.json").read_text())
    # The small project is no git tree: the binding is present, unbound, and legacy.
    assert report["commit"] == {"head": None, "dirty": None}
    assert report["version"] == shard.LEGACY_REPORT_VERSION == 2

    def git(*args):
        return subprocess.run(
            ["git", "-C", str(project.root), *args], capture_output=True, text=True
        ).returncode

    assert git("init", "-q") == 0
    assert git("add", ".") == 0
    assert git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "one") == 0
    head = subprocess.run(
        ["git", "-C", str(project.root), "rev-parse", "HEAD"], capture_output=True, text=True
    ).stdout.strip()
    # A change the commit does not hold, there before the session starts, is the dirty flag.
    (project.root / "dirty.txt").write_text("x")
    folder = project(SEVEN, 2)
    report = json.loads((folder / "share-0.json").read_text())
    assert report["version"] == shard.REPORT_VERSION == 3
    assert report["commit"] == {"head": head, "dirty": True, "end_head": head, "end_dirty": True}
    collected, why = shares.collect(project.root)
    assert why == ""
    dirty_problems = shares.check(folder, 2, collected, (), root=project.root)[0]
    assert any("starts with a dirty" in p for p in dirty_problems)
    assert any("finishes with a dirty" in p for p in dirty_problems)
    # Clean at both ends, the same version-3 reports are strict evidence of the commit.
    (project.root / "dirty.txt").unlink()
    folder = project(SEVEN, 2)
    report = json.loads((folder / "share-0.json").read_text())
    assert report["commit"] == {"head": head, "dirty": False, "end_head": head, "end_dirty": False}
    assert shares.check(folder, 2, collected, (), root=project.root)[0] == []
    # A dirty comparison tree is also refused: otherwise collection could read content the
    # bound commit does not contain even though the share reports themselves are clean.
    (project.root / "checkdirty.txt").write_text("x")
    assert any(
        "dirty or unknown tree" in p
        for p in shares.check(folder, 2, collected, (), root=project.root)[0]
    )
    (project.root / "checkdirty.txt").unlink()
    # Bound to another commit than the tree checked against, the same reports are refused.
    one = json.loads((folder / "share-0.json").read_text())
    one["commit"] = {"head": OTHER, "dirty": False, "end_head": OTHER, "end_dirty": False}
    (folder / "share-0.json").write_text(json.dumps(one))
    assert shares.check(folder, 2, collected, (), root=project.root)[0]


def test_what_is_in_the_folder_must_be_the_shares_and_nothing_else(tmp_path):
    folder = _write(tmp_path / "r", _reports(IDS, 4))
    assert shares.check(folder, 4, IDS, GATE)[0] == []
    assert any("share-3.json is not" in p for p in shares.check(folder, 3, IDS, GATE)[0])
    (folder / "share-04.json").write_text("{}")
    assert any("share-04.json is not" in p for p in shares.check(folder, 4, IDS, GATE)[0])
    (folder / "share-04.json").unlink()
    (folder / "share-2.json").write_text("not json")
    assert any("share 2/4: no report" in p for p in shares.check(folder, 4, IDS, GATE)[0])
    (folder / "share-2.json").write_text("[]")
    assert any("share 2/4: no report" in p for p in shares.check(folder, 4, IDS, GATE)[0])
    assert any("not a folder" in p for p in shares.check(tmp_path / "none", 4, IDS, GATE)[0])
    (tmp_path / "empty").mkdir()
    assert len(shares.check(tmp_path / "empty", 4, IDS, GATE)[0]) >= 4
    green = _write(tmp_path / "g", _reports([], 1))
    assert any("no test was collected" in p for p in shares.check(green, 1, [], ())[0])


def test_exit_codes_read_nothing_absent_as_zero():
    reports = [
        {"exitstatus": 0},
        {"exitstatus": 1},
        {},
        None,
        {"exitstatus": "0"},
        {"exitstatus": 0.0},
    ]
    assert shares.exit_codes(reports) == [0, 1, 1, 1, 1, 1]
    assert shares.exit_codes([{"exitstatus": False}, {"exitstatus": None}]) == [1, 1]


# end to end

SEVEN = "\n".join(f"def test_{c}():\n    assert True\n" for c in "abcdefg")
MORE = "def test_x():\n    assert True\n\n\ndef test_y():\n    assert True\n"


@pytest.fixture
def project(tmp_path):
    """A tree with one test file and this repository's plugin, run in real shares."""
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "pyproject.toml").write_text('[tool.pytest.ini_options]\ntestpaths = ["tests"]\n')
    (tmp_path / ".gitignore").write_text(".test-shares/\n.pytest_cache/\n__pycache__/\n")
    env = {k: v for k, v in os.environ.items() if k != "PYTEST_ADDOPTS"}
    env["PYTHONPATH"] = os.pathsep.join([str(tmp_path / "src"), str(SCRIPTS)])
    folder = tmp_path / ".test-shares"
    folder.mkdir()
    for i in range(3):
        (tmp_path / "tests" / f"test_more_{i}.py").write_text(MORE)

    def run(body: str, count: int, only: tuple[int, ...] | None = None, extra: tuple = ()) -> Path:
        (tmp_path / "tests" / "test_small.py").write_text(body)
        for i in range(count) if only is None else only:
            cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]
            cmd += ["-p", "pytest_shard", "--shard", f"{i}/{count}", "--shard-by", "file"]
            cmd += ["--shard-report", str(folder / f"share-{i}.json"), *extra]
            subprocess.run(cmd, cwd=tmp_path, env=env, capture_output=True, text=True, timeout=300)
        return folder

    run.root = tmp_path
    return run


def _checked(project, folder: Path, count: int, must_pass: tuple[str, ...] = ()) -> list[str]:
    collected, why = shares.collect(project.root)
    assert why == "" and collected, why
    return shares.check(folder, count, collected, must_pass)[0]


def test_real_shares_of_a_small_green_file_pass(project):
    folder = project(SEVEN, 3)
    collected, why = shares.collect(project.root)
    small = [f"tests/test_small.py::test_{c}" for c in "abcdefg"]
    more = [f"tests/test_more_{i}.py::test_{c}" for i in range(3) for c in "xy"]
    assert why == "" and collected == more + small
    problems, found = shares.check(folder, 3, collected, (collected[0],))
    assert problems == []
    assert [row["tests"] for row in found["per_share"]] == [9, 2, 2]
    assert [row["exit"] for row in found["per_share"]] == [0, 0, 0]
    ran = json.loads((folder / "share-0.json").read_text())["results"]
    assert list(ran) == more[:2] + small


def test_a_share_that_never_ran_is_refused(project):
    folder = project(SEVEN, 3, only=(0, 2))
    assert any("share 1/3: no report" in p for p in _checked(project, folder, 3))


def test_a_failing_test_in_one_share_is_refused_and_named(project):
    folder = project(
        SEVEN.replace("def test_e():\n    assert True", "def test_e():\n    assert 0"), 3
    )
    found = _checked(project, folder, 3)
    assert any("test_e: failed" in p for p in found) and any("pytest exited 1" in p for p in found)


def test_a_share_narrowed_by_an_option_is_refused(project):
    project(SEVEN, 3)
    folder = project(SEVEN, 3, only=(0,), extra=("-k", "not test_b"))
    assert any("share 0/3: did not run its own tests" in p for p in _checked(project, folder, 3))


def test_a_share_dealt_by_position_is_refused(project):
    project(SEVEN, 3)
    folder = project(SEVEN, 3, only=(1,), extra=("--shard-by", "position"))
    found = _checked(project, folder, 3)
    assert any("share 1/3: split by 'position', not by file" in p for p in found), found
    assert any("share 1/3: did not run its own tests" in p for p in found), found


def test_more_shares_than_files_is_refused_and_not_read_as_an_empty_pass(project):
    folder = project(SEVEN, 5)
    found = _checked(project, folder, 5)
    assert any("share 4/5: pytest exited 5" in p for p in found), found


def test_a_share_given_a_narrower_path_is_refused(project):
    project(SEVEN, 2)
    folder = project(SEVEN, 2, only=(0,), extra=("tests/test_small.py",))
    found = _checked(project, folder, 2)
    assert any("share 0/2: collected other tests" in p for p in found), found


def test_a_test_added_after_the_shares_ran_is_refused(project):
    folder = project(SEVEN, 3)
    (project.root / "tests" / "test_small.py").write_text(
        SEVEN + "\ndef test_h():\n    assert True\n"
    )
    assert any("collected other tests" in p for p in _checked(project, folder, 3))


def test_a_file_that_cannot_be_imported_fails_the_collection_and_the_check(project):
    folder = project(SEVEN, 2)
    (project.root / "tests" / "test_broken.py").write_text("import no_such_package_here\n")
    collected, why = shares.collect(project.root)
    assert collected == [] and "collection failed" in why
    assert shares.check(folder, 2, collected, ())[0]


def test_a_must_pass_test_that_skipped_is_refused(project):
    body = "import pytest\n\n\ndef test_s():\n    pytest.skip('not here')\n\n\n" + SEVEN
    folder = project(body, 2)
    assert _checked(project, folder, 2) == []
    found = _checked(project, folder, 2, ("tests/test_small.py::test_s",))
    assert found == ["tests/test_small.py::test_s: skipped, and it must pass"]


def test_main_exits_1_on_an_empty_folder_and_2_on_a_count_out_of_range(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(shares, "collect", lambda: (IDS, ""))
    (tmp_path / "r").mkdir()
    assert shares.main(["--check", str(tmp_path / "r"), "--shares", "4"]) == 1
    assert "TEST SHARES: FAIL" in capsys.readouterr().err
    assert shares.main(["--check", str(tmp_path / "r"), "--shares", "0"]) == 2
    monkeypatch.setattr(shares, "MUST_PASS", GATE)
    folder = _write(tmp_path / "g", _reports(IDS, 4))
    out = tmp_path / "summary.json"
    assert shares.main(["--check", str(folder), "--shares", "4", "--summary", str(out)]) == 0
    shown = capsys.readouterr().out
    assert "TEST SHARES: PASS (11 passed, 0 skipped, all 11 collected" in shown
    assert "commit unbound legacy" in shown
    assert "skip causes: none" in shown
    summary = json.loads(out.read_text())
    assert summary["problems"] == [] and summary["skip_causes"]["word"] == "none"
    assert summary["commit"]["strict"] is False
    assert shares.main(["--check", str(folder), "--shares", "4", "--strict-commit-binding"]) == 1
    # A collection that failed is a failure whatever the reports say.
    monkeypatch.setattr(shares, "collect", lambda: ([], "collection failed (pytest exited 2): x"))
    assert shares.main(["--check", str(folder), "--shares", "4"]) == 1


# tests that must pass


def test_the_tests_that_must_pass_exist_and_are_the_ones_that_run_other_tests():
    for nodeid in shares.MUST_PASS:
        path, name = nodeid.split("::")
        assert re.search(rf"(?m)^def {re.escape(name)}\(", (ROOT / path).read_text()), nodeid
    # The mutation gate is the one test of the folder that runs tests the folder's own
    # collection leaves out (tests/conftest.py).
    conftest = (ROOT / "tests" / "conftest.py").read_text()
    assert re.search(r'RUN_IN_SHARES = \("test_dataset_mutations.py",\)', conftest)
    assert [n.split("::")[0] for n in shares.MUST_PASS] == ["tests/test_mutations_in_validate.py"]


def test_the_check_is_the_publishers_and_starts_no_test():
    publish = _load("publish_dataset")
    # The same function of the same file (the module may have been loaded twice, once by
    # name and once by path, so the two objects need not be one).
    assert shares.shard_problems.__module__ == "publish_dataset"
    assert inspect.getsource(shares.shard_problems) == inspect.getsource(publish.shard_problems)
    assert inspect.getsource(shares.share_by_file) == inspect.getsource(shard.share_by_file)
    assert "require_strict_commit=strict" in (SCRIPTS / "test_shares.py").read_text()
    text = (SCRIPTS / "test_shares.py").read_text()
    # One pytest is started, and it collects; the other subprocesses are git reading HEAD
    # and the strict comparison tree's dirty state.
    assert text.count('"pytest"') == 1 and text.count("subprocess.run(") == 3
    assert '"git", "-C", str(root), "rev-parse", "HEAD"' in text
    assert '"--collect-only", "--shard", "0/1", "--shard-by", "file"' in text
    for word in ("-k", "--deselect", "-m ", "--ignore", 'PYTEST_ADDOPTS"]'):
        assert word not in text.replace('-m", "pytest', ""), word


# the workflow


def _makefile_value(name: str) -> str:
    return re.search(rf"(?m)^{name} \?= (.+)$", (ROOT / "Makefile").read_text()).group(1).strip()


@pytest.fixture(scope="module")
def jobs() -> dict:
    return yaml.safe_load(WORKFLOW.read_text())["jobs"]


def test_the_workflow_has_two_jobs_and_the_matrix_is_every_share_of_the_makefile(jobs):
    assert sorted(jobs) == ["tests", "validate"]
    count = int(_makefile_value("SHARES"))
    assert count >= 2
    strategy = jobs["tests"]["strategy"]
    assert strategy["matrix"] == {"share": list(range(count))}
    # One failing share does not stop the others: one run shows every failure.
    assert strategy["fail-fast"] is False
    runs = [s["run"] for s in jobs["tests"]["steps"] if "run" in s]
    # SHARES is not passed: the Makefile's value is the one both jobs use.
    assert runs == ["make install", "make test-share SHARE=${{ matrix.share }}"]


def test_each_share_uploads_its_report_whatever_happened_and_the_last_job_reads_them(jobs):
    folder = _makefile_value("SHARE_REPORTS")
    (upload,) = [s for s in jobs["tests"]["steps"] if "upload-artifact" in s.get("uses", "")]
    assert upload["if"] == "always()"
    assert upload["with"]["path"] == f"{folder}/share-${{{{ matrix.share }}}}.json"
    assert upload["with"]["name"] == "test-share-${{ matrix.share }}"
    assert upload["with"]["if-no-files-found"] == "error"
    assert upload["with"]["include-hidden-files"] is True
    (download,) = [s for s in jobs["validate"]["steps"] if "download-artifact" in s.get("uses", "")]
    assert download["with"] == {"pattern": "test-share-*", "path": folder, "merge-multiple": True}
    assert f"{folder}/" in (ROOT / ".gitignore").read_text().splitlines()


def test_the_last_job_always_runs_and_cannot_pass_when_a_share_did_not(jobs):
    last = jobs["validate"]
    assert last["needs"] == "tests"
    # Without this a failed share would leave the job skipped, which a required check
    # reads as passed.
    assert last["if"] == "always()"
    steps = last["steps"]
    runs = [s["run"] for s in steps if "run" in s]
    assert runs == [
        "make install",
        "make validate-shares",
        'test "${{ needs.tests.result }}" = success',
    ]
    names = [s.get("name") or s.get("uses") for s in steps]
    assert names.index("Fetch the reports") < names.index("Validate")
    # The word on the share jobs is asked even if the check before it failed, and the
    # check runs on the reports there are even if a share job failed.
    assert steps[-1]["if"] == "always()" and "if" not in steps[names.index("Validate")]


def test_nothing_in_the_workflow_lets_a_failure_through(jobs):
    text = WORKFLOW.read_text()
    for word in (
        "continue-on-error",
        "|| true",
        "|| :",
        "set +e",
        "paths-ignore",
        "branches-ignore",
    ):
        assert word not in text, word
    for name, job in jobs.items():
        assert job["runs-on"] == "ubuntu-latest", name
        assert isinstance(job["timeout-minutes"], int) and 5 <= job["timeout-minutes"] <= 60, name
        for step in job["steps"]:
            assert step.get("if", "always()") == "always()", step
            assert "continue-on-error" not in step


def test_every_job_checks_out_the_history_and_the_tags(jobs):
    """The dataset validator's freeze check reads the history and the tags: in a checkout
    of one commit the mutation gate fails (the wave-5 review's finding)."""
    for name, job in jobs.items():
        (checkout,) = [s for s in job["steps"] if s.get("uses", "").startswith("actions/checkout@")]
        assert checkout["with"]["fetch-depth"] == 0, name
        assert checkout["with"]["fetch-tags"] is True, name
        (setup,) = [s for s in job["steps"] if s.get("uses", "").startswith("astral-sh/setup-uv@")]
        assert setup["with"]["python-version"] == "3.11", name


def test_validate_in_shares_is_validate_but_for_the_test_step():
    makefile = (ROOT / "Makefile").read_text()

    def recipe(target: str) -> list[str]:
        body = re.search(rf"(?m)^{re.escape(target)}:.*\n((?:\t.*\n)+)", makefile).group(1)
        return [line.strip() for line in body.splitlines()]

    whole = recipe("validate")
    assert whole == [
        "$(MAKE) lint",
        "$(MAKE) tree-cap-integration-check",
        "$(MAKE) test",
        "$(MAKE) privacy-gate",
    ]
    assert recipe("validate-shares") == [
        "$(MAKE) test-shares-check" if line == "$(MAKE) test" else line for line in whole
    ]
    assert recipe("test-shares-check") == [
        "uv run python scripts/test_shares.py --check $(SHARE_REPORTS) --shares $(SHARES) "
        "--strict-commit-binding"
    ]
