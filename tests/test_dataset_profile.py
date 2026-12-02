"""The committed profile of the dataset tests, held to itself and to what is said of it.

`artifacts/dataset_tests/profile.json` is a record of one commit on one machine
(`scripts/dataset_tests_profile.py`, D141, D154, D178). Nothing here runs the dataset
tests or needs the `dataset` dependency group, so `make validate` runs this file, and no
test here is skipped for want of the record: a tree without it fails.

- the record agrees with itself (`record_problems`): both runs passed every collected
  test, the shares add up, the totals are the rows' own, the comparison is what the rows
  give, the tree it was made at was a clean commit and stayed one;
- the checker refuses each way the record could be made to say more than was seen;
- the sentences on it in docs/REPRODUCE.md are generated from it, to the character, and
  the arithmetic on the limit in them is the record's.

It does not show the record is fresh, and is not meant to: the record is of the commit it
names, and a later edit to a test file does not fail this file (a merge may touch one).
`make dataset-tests-profile-check` is the check that fails on a changed input.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
RECORD = ROOT / "artifacts" / "dataset_tests" / "profile.json"
REL = "artifacts/dataset_tests/profile.json"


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
doc = _load("dataset_tests_profile_doc")


@pytest.fixture(scope="module")
def body() -> dict:
    assert RECORD.is_file(), f"{REL} is not in the tree: run `make dataset-tests-profile`"
    return json.loads(RECORD.read_text())


def _git(*args: str) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    except OSError:
        return None


def test_the_record_is_committed():
    assert RECORD.is_file()
    listed = _git("ls-files", "--error-unmatch", REL)
    if listed is None or _git("rev-parse", "--git-dir").returncode != 0:
        pytest.skip("this copy of the tree is not a git checkout")
    assert listed.returncode == 0, f"{REL} is on disk and not in the index"


def test_the_record_agrees_with_itself(body):
    assert profile.record_problems(body) == []


def test_the_record_is_of_the_two_test_files_and_of_both_runs(body):
    publish = _load("publish_dataset")
    memo = body["runs"]["memo"]
    assert memo["tests"] == list(publish.TESTS)
    files = {nodeid.split("::", 1)[0] for nodeid in memo["per_test"]}
    assert files == set(publish.TESTS)
    assert memo["ok"] is True and memo["passed"] + memo["skipped"] == memo["collected"]
    assert body["default_timeout_s"] == publish.TESTS_TIMEOUT_S
    # The committed record is the whole measurement, not the --memo-only one: the
    # comparison is what D141 said the artifact would hold.
    no_memo, cmp = body["runs"]["no_memo"], body["comparison"]
    assert no_memo is not None and body["no_memo_not_run"] is None
    assert no_memo["ok"] is True
    assert list(no_memo["per_test"]) == list(memo["per_test"])
    assert cmp["same_outcomes"] is True and cmp["differing"] == []
    assert cmp["tests"] == memo["collected"] == no_memo["collected"]


def test_the_inputs_the_record_hashed_are_the_files_of_the_commit_it_names(body):
    """Read from git, so it holds whatever the tree's files are now. A copy without that
    commit (a shallow clone, an archive) cannot ask and says so."""
    commit = body["commit"]
    assert not commit.endswith("-dirty") and commit != "unknown"
    assert body["commit_at_start"] == commit
    known = _git("cat-file", "-e", f"{commit}^{{commit}}")
    if known is None or known.returncode != 0:
        pytest.skip(f"{commit} is not in this copy's history (a shallow clone, or no git)")
    for rel, sha in body["inputs"].items():
        blob = subprocess.run(["git", "show", f"{commit}:{rel}"], cwd=ROOT, capture_output=True)
        assert blob.returncode == 0, rel
        assert profile.hashlib.sha256(blob.stdout).hexdigest() == sha, rel


def test_the_load_was_read_while_each_run_went(body):
    for name in ("memo", "no_memo"):
        run = body["runs"][name]
        during = run["load_average_1m_during"]
        # One reading at the start and one every `every_s` after: a run of w seconds has
        # about w / every_s of them, and never fewer than half that.
        assert during["samples"] >= max(1, run["wall_s"] / during["every_s"] / 2), name
        assert during["min"] <= during["median"] <= during["max"], name


def _first(run: dict) -> str:
    return next(iter(run["per_test"]))


def _fail_a_test(b):
    b["runs"]["memo"]["per_test"][_first(b["runs"]["memo"])]["outcome"] = "failed"


def _drop_a_test(b):
    del b["runs"]["no_memo"]["per_test"][_first(b["runs"]["no_memo"])]


def _differ(b):
    run = b["runs"]["no_memo"]
    run["per_test"][_first(run)]["outcome"] = "skipped"
    run["passed"] -= 1
    run["skipped"] += 1


def _flip_the_limit(b):
    run = b["runs"]["memo"]
    run["finished_inside_default_timeout"] = not run["finished_inside_default_timeout"]


def _set(path: str, value):
    def change(b):
        *keys, last = path.split(".")
        for key in keys:
            b = b[int(key) if key.isdigit() else key]
        b[last] = value

    return change


MUTATIONS = {
    "a test failed": _fail_a_test,
    "a test has no row": _drop_a_test,
    "an outcome differs between the runs": _differ,
    "the run with the memo did not pass": _set("runs.memo.ok", False),
    "the run without the memo did not pass": _set("runs.no_memo.ok", False),
    "the shares found a problem": _set("runs.memo.problems", ["a test ran twice"]),
    "a share was killed": _set("runs.memo.per_shard.0.exit", -9),
    "a share did not finish": _set("runs.no_memo.per_shard.0.finished", False),
    "more tests are claimed than ran": _set("runs.memo.collected", 10**6),
    "more passes are claimed than rows": _set("runs.memo.passed", 10**6),
    "the processor seconds are not the rows'": _set("runs.memo.cpu_s", 0.0),
    "the wait was outlasted": _set("runs.no_memo.finished_inside_timeout", False),
    "the default limit is said held, or missed, against the clock": _flip_the_limit,
    "the load is not recorded": _set("runs.memo.load_average_before", None),
    "the load during the run is not recorded": _set("runs.no_memo.load_average_1m_during", None),
    "the load during the run has no reading": _set("runs.memo.load_average_1m_during.samples", 0),
    "HEAD moved while the runs went": _set("commit_at_start", "0000000"),
    "the environment is not recorded": _set("environment", None),
    "the comparison is not the rows'": _set("comparison.cpu_ratio_no_memo_over_memo", 99.0),
    "the comparison says the same of fewer tests": _set("comparison.tests", 1),
    "the tree was not clean": _set("commit", "abc1234-dirty"),
    "the commit is unknown": _set("commit", "unknown"),
    "an input is not named": _set("inputs", {}),
    "the validator failed a check": _set("validator.failed", ["privacy"]),
    "another script wrote it": _set("written_by", "by hand"),
    "the comparison is dropped": _set("comparison", None),
    "a reason for not running stands beside the run": _set("no_memo_not_run", "not run"),
}


@pytest.mark.parametrize("name", sorted(MUTATIONS))
def test_the_checker_refuses_a_record_that_says_more_than_was_seen(body, name):
    changed = copy.deepcopy(body)
    MUTATIONS[name](changed)
    assert profile.record_problems(changed), name


def test_a_memo_only_record_must_say_that_it_compares_nothing(body):
    changed = copy.deepcopy(body)
    changed["runs"]["no_memo"], changed["comparison"] = None, None
    assert profile.record_problems(changed)
    changed["no_memo_not_run"] = profile.NOT_RUN
    assert profile.record_problems(changed) == []
    text = "\n".join(doc.lines(changed))
    assert "not run (`--memo-only`)" in text and "no evidence about the memo" in text
    assert "same outcome" not in text
    assert doc.timeout_analysis(changed)["no_memo"] is None


def test_a_changed_input_fails_the_check_and_not_the_lines(body, tmp_path, monkeypatch):
    assert profile.moved_inputs({"inputs": profile.input_hashes()}) == []
    changed = copy.deepcopy(body)
    rel = profile.INPUTS[0]
    changed["inputs"] = {**profile.input_hashes(), rel: "0" * 64}
    assert profile.moved_inputs(changed) == [rel]
    del changed["inputs"][rel]
    assert profile.moved_inputs(changed) == [rel]
    # The check of the record: a changed input fails it unless that is allowed, by name.
    changed["inputs"] = {**profile.input_hashes(), rel: "0" * 64}
    out = tmp_path / "profile.json"
    out.write_text(json.dumps(changed))
    assert profile.main(["--check", "--out", str(out)]) == 1
    assert profile.main(["--check", "--allow-moved", "--out", str(out)]) == 0
    _fail_a_test(changed)
    out.write_text(json.dumps(changed))
    assert profile.main(["--check", "--allow-moved", "--out", str(out)]) == 1
    # The lines are the record's and do not read the tree: an input edited after the record
    # (here every one of them, as the check sees it) changes no character of them, so a
    # merge that touches a test file does not fail `make test`. They name the check that does.
    before = doc.block(body)
    monkeypatch.setattr(profile, "input_hashes", lambda: {r: "f" * 64 for r in profile.INPUTS})
    assert profile.moved_inputs(body) == sorted(profile.INPUTS)
    assert doc.block(body) == before
    assert "`make dataset-tests-profile-check` fails" in before


def test_the_profiler_runs_nothing_in_a_tree_that_is_not_a_clean_commit(monkeypatch, tmp_path):
    """The clean build is stamped with the commit and the validator checks the stamp against
    HEAD, so a tree being edited fails `card regenerates` and the record is of no commit.
    D168 lists a record that failed that way as the reason no profile was merged."""
    ran = []
    monkeypatch.setattr(profile, "validator_profile", lambda: ran.append("validator"))
    monkeypatch.setattr(profile, "one_run", lambda no_memo: ran.append("tests"))
    out = tmp_path / "profile.json"
    for stamp in ("abc1234-dirty", "unknown"):
        monkeypatch.setattr(profile.build_dataset, "git_commit", lambda stamp=stamp: stamp)
        assert profile.main(["--out", str(out)]) == 2
    assert ran == [] and not out.exists()


def _fake_run(no_memo: bool) -> dict:
    row = {"outcome": "passed", "cpu_s": 1.0, "wall_s": 2.0}
    return {
        "ok": True,
        "tail": "said",
        "cpu_s": 1.0,
        "wall_s": 2.0,
        "per_test": {"tests/test_dataset.py::test_x": dict(row)},
    }


def test_the_profiler_writes_nothing_if_head_moved_while_it_ran(monkeypatch, tmp_path):
    stamps = iter(["abc1234", "def5678"])
    monkeypatch.setattr(profile.build_dataset, "git_commit", lambda: next(stamps))
    monkeypatch.setattr(profile, "validator_profile", lambda: {"validate_cpu_s": 0.0, "failed": []})
    monkeypatch.setattr(profile, "one_run", _fake_run)
    out = tmp_path / "profile.json"
    progress = tmp_path / "progress.json"
    assert profile.main(["--out", str(out), "--progress", str(progress)]) == 1
    assert not out.exists()
    # What --progress leaves says it is not the record, and the checker refuses it.
    left = json.loads(progress.read_text())
    assert left["not_the_record"] is True and profile.record_problems(left)


def test_the_profiler_stops_before_the_tests_if_the_validator_fails_the_clean_build(
    monkeypatch, tmp_path
):
    ran = []
    monkeypatch.setattr(profile.build_dataset, "git_commit", lambda: "abc1234")
    monkeypatch.setattr(
        profile,
        "validator_profile",
        lambda: {"validate_cpu_s": 0.0, "failed": ["card regenerates"]},
    )
    monkeypatch.setattr(profile, "one_run", lambda no_memo: ran.append("tests"))
    out = tmp_path / "profile.json"
    assert profile.main(["--out", str(out)]) == 1
    assert ran == [] and not out.exists()


def test_the_arithmetic_on_the_limit_is_the_records(body):
    analysis = doc.timeout_analysis(body)
    default = body["default_timeout_s"]
    for name in ("memo", "no_memo"):
        run, a = body["runs"][name], analysis[name]
        cpu = [s["cpu_s"] for s in run["per_shard"]]
        assert a["limit_s"] == default and a["wall_s"] == run["wall_s"]
        assert a["share_of_the_limit_used"] == round(run["wall_s"] / default, 3)
        assert a["critical_cpu_s"] == round(run["collect_wall_s"] + max(cpu), 1)
        assert a["slowdown"] == round(run["wall_s"] / a["critical_cpu_s"], 2)
        assert a["slowdown_the_limit_bears"] == round(default / a["critical_cpu_s"], 2)
        # Inside the limit, said by the run and by the arithmetic, is one statement.
        inside = run["finished_inside_default_timeout"]
        assert (run["wall_s"] <= default) is inside, name
        # The shares' wall seconds are the rows', dealt as the publisher deals the tests.
        walls = [0.0] * run["shards"]
        for p, row in enumerate(run["per_test"].values()):
            walls[p % run["shards"]] += row["wall_s"]
        assert a["share_tests_wall_s"]["greatest"] == round(max(walls), 1)
        assert a["share_tests_wall_s"]["greatest"] <= run["wall_s"]
        assert a["one_process_cpu_s"] == run["cpu_s"]


def test_the_arithmetic_on_a_made_up_run():
    run = {
        "wall_s": 300.0,
        "collect_wall_s": 10.0,
        "cpu_s": 240.0,
        "shards": 2,
        "per_shard": [{"cpu_s": 90.0}, {"cpu_s": 150.0}],
        "per_test": {
            "a": {"wall_s": 100.0},
            "b": {"wall_s": 200.0},
            "c": {"wall_s": 20.0},
            "d": {"wall_s": 50.0},
        },
    }
    a = doc.run_analysis(run, 1200)
    assert a["share_of_the_limit_used"] == 0.25
    assert a["share_cpu_s"] == {"least": 90.0, "greatest": 150.0}
    assert a["share_tests_wall_s"] == {"least": 120.0, "greatest": 250.0}
    assert a["critical_cpu_s"] == 160.0
    assert a["slowdown"] == 1.88 and a["slowdown_the_limit_bears"] == 7.5
    assert a["one_process_share_of_the_limit"] == 0.2


def test_the_lines_say_a_failure_and_a_missed_limit_as_such(body):
    changed = copy.deepcopy(body)
    changed["runs"]["memo"]["ok"] = False
    changed["runs"]["no_memo"]["finished_inside_default_timeout"] = False
    changed["comparison"]["same_outcomes"] = False
    changed["comparison"]["differing"] = ["a", "b"]
    text = "\n".join(doc.lines(changed))
    assert "| `runs.memo` | FAILED" in text
    assert "would have failed on the clock" in text
    assert "DIFFER on 2 tests" in text


def test_the_lines_in_the_document_are_the_records(body):
    """No figure about the profile is typed: docs/REPRODUCE.md holds the generated lines."""
    have = doc.placed(doc.DOC.read_text())
    assert have is not None, "the markers are not in docs/REPRODUCE.md, once each and in order"
    assert have == doc.block(body), "run scripts/dataset_tests_profile_doc.py"
    # Every figure of the record a reader is given is in those lines.
    memo, no_memo = body["runs"]["memo"], body["runs"]["no_memo"]
    for run in (memo, no_memo):
        for key in ("passed", "collected", "wall_s", "cpu_s"):
            assert str(run[key]) in have
    assert f"`{body['commit']}`" in have
    assert str(body["comparison"]["cpu_ratio_no_memo_over_memo"]) in have
    for a in (doc.timeout_analysis(body)[name] for name in ("memo", "no_memo")):
        assert f"| {a['slowdown']} | {a['slowdown_the_limit_bears']} |" in have


def test_the_record_is_not_part_of_the_dataset():
    """A record about the checks, not a result: placed as not shipped in both scripts."""
    for name in ("build_dataset", "validate_dataset"):
        text = (SCRIPTS / f"{name}.py").read_text()
        assert '"dataset_tests/profile.json"' in text, name


def test_the_makefile_has_the_two_checks():
    text = (ROOT / "Makefile").read_text()
    assert "scripts/dataset_tests_profile.py --check" in text
    assert "scripts/dataset_tests_profile_doc.py --check" in text
