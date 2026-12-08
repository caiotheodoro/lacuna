"""The committed profile of the dataset tests, held to itself and to what is said of it.

`artifacts/dataset_tests/profile.json` is a record of one commit on one machine
(`scripts/dataset_tests_profile.py`, D141, D154, D197, D198, D199). Nothing here runs the dataset
tests or needs the `dataset` dependency group, so `make validate` runs this file, and no
test here is skipped for want of the record: a tree without it fails.

- the record agrees with itself (`record_problems`): both runs passed every collected
  test, the shares add up, the totals are the rows' own, the comparison is what the rows
  give, the tree it was made at was a clean commit and stayed one;
- each run's verdict on quiet is what its rows give under the rule the record names, and
  the lines read each wall time by that verdict (D198);
- the record holds no path under a home directory, a test id included, and passes the
  tree's own check of such paths with no allowance there (D199);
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
egp = _load("evidence_growth_policy")


@pytest.fixture(scope="module")
def body() -> dict:
    assert RECORD.is_file(), f"{REL} is not in the tree: run `make dataset-tests-profile`"
    return egp.read_json_representation(RECORD)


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
    memo = body["runs"]["memo"]
    files = {nodeid.split("::", 1)[0] for nodeid in memo["per_test"]}
    assert files == set(memo["tests"])
    assert memo["ok"] is True and memo["passed"] + memo["skipped"] == memo["collected"]
    # Against the tree's publisher only while the publisher is the file the record was
    # made with: after a merge that edits it, the record is of another tree, which is
    # `make dataset-tests-profile-check`'s to say and not this file's (D198).
    if "scripts/publish_dataset.py" not in profile.moved_inputs(body):
        publish = _load("publish_dataset")
        assert memo["tests"] == list(publish.TESTS)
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


def _flip_quiet(b):
    quiet = b["runs"]["memo"]["quiet"]
    quiet["quiet_enough"] = not quiet["quiet_enough"]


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
    "a run is said quiet against its rows": _flip_quiet,
    "the verdict on quiet is dropped": _set("runs.memo.quiet", None),
    "the slowing is understated": _set("runs.no_memo.quiet.wall_over_cpu", 1.0),
    "the rule on quiet is dropped": _set("quiet_rule", None),
    "the rule on quiet is loosened after the run": _set("quiet_rule.max_wall_over_cpu", 1e6),
    "the processes used less than their tests": _set("runs.memo.children_cpu_s", 0.0),
    "the processes' processor seconds are dropped": _set("runs.no_memo.children_cpu_s", None),
    "a wait is said to have found quiet above the load it wanted": _set(
        "runs.memo.waited_for_quiet",
        {
            "asked_s": 60.0,
            "waited_s": 1.0,
            "load_1m_wanted": 2.0,
            "load_1m_found": 9.0,
            "found": True,
        },
    ),
    "a wait gave up before the time it was given": _set(
        "runs.memo.waited_for_quiet",
        {
            "asked_s": 60.0,
            "waited_s": 1.0,
            "load_1m_wanted": 2.0,
            "load_1m_found": 9.0,
            "found": False,
        },
    ),
    "the count of ids written without a directory's name is wrong": _set(
        "runs.memo.test_ids.renamed", 10**6
    ),
    "the count of ids written without a directory's name is dropped": _set(
        "runs.no_memo.test_ids", None
    ),
    "a path under a home directory is in the record": _set(
        "runs.memo.tail", "/" + "home" + "/someone/x.json"
    ),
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
    monkeypatch.setattr(profile, "one_run", lambda no_memo, **kw: ran.append("tests"))
    out = tmp_path / "profile.json"
    for stamp in ("abc1234-dirty", "unknown"):
        monkeypatch.setattr(profile.build_dataset, "git_commit", lambda stamp=stamp: stamp)
        assert profile.main(["--out", str(out)]) == 2
    assert ran == [] and not out.exists()


def _fake_run(no_memo: bool, wait_quiet_s: float | None = None) -> dict:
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
    monkeypatch.setattr(profile, "one_run", lambda no_memo, **kw: ran.append("tests"))
    out = tmp_path / "profile.json"
    assert profile.main(["--out", str(out)]) == 1
    assert ran == [] and not out.exists()


def _planted(top: str) -> str:
    # Built here, not written: this file is scanned by scripts/hygiene.py like any other.
    return f"/{top}/someone/x.json"


def test_a_home_directorys_name_is_left_out_of_every_string_and_no_row_is_lost():
    """D199. Two tests of the privacy check are parametrized by such a path and pytest puts
    it in their ids; the record must pass scripts/hygiene.py with no allowance there."""
    hygiene = _load("hygiene")
    assert profile.HOME_PATH.pattern == hygiene.HOME_PATH.pattern
    assert not hygiene.HOME_PATH.search(f"/home/{profile.HOME_NAME}/")
    row = {"outcome": "passed", "cpu_s": 1.0, "wall_s": 1.0}
    ids = [
        f"t.py::test_p[{_planted('Users')}]",
        "t.py::test_q",
        f"t.py::test_p[{_planted('home')}]",
    ]
    run = {"per_test": {i: dict(row) for i in ids}, "tail": f"saw {_planted('home')}", "n": [1]}
    out = profile.without_home_paths(run)
    assert not hygiene.HOME_PATH.search(json.dumps(out))
    # The rows are the same rows in the same order; the two ids stay two.
    assert list(out["per_test"].values()) == list(run["per_test"].values())
    assert list(out["per_test"]) == [
        f"t.py::test_p[/Users/{profile.HOME_NAME}/x.json]",
        "t.py::test_q",
        f"t.py::test_p[/home/{profile.HOME_NAME}/x.json]",
    ]
    assert out["tail"] == f"saw /home/{profile.HOME_NAME}/x.json" and out["n"] == [1]
    assert profile.renamed_ids(out) == 2 and profile.renamed_ids(run) == 0
    # Two ids that differ in the directory's name alone would become one row: refused.
    with pytest.raises(ValueError):
        profile.without_home_paths(
            {_planted("home"): 1, _planted("home").replace("some", "any"): 2}
        )


def test_the_committed_record_passes_the_trees_check_of_private_paths(body):
    hygiene = _load("hygiene")
    assert REL not in hygiene.HOME_PATHS_KNOWN, "the record needs no allowance, and has none"
    text = RECORD.read_text()
    assert hygiene.key_findings(text, REL) == []
    assert hygiene.compressed_privacy_findings(text, REL) == []
    for name, run in body["runs"].items():
        assert run["test_ids"]["renamed"] == profile.renamed_ids(run), name
        assert f"{run['test_ids']['renamed']} in `runs.{name}`" in doc.block(body)


def _rows(*pairs: tuple[float, float]) -> dict:
    return {
        "shards": 2,
        "per_test": {str(i): {"cpu_s": c, "wall_s": w} for i, (c, w) in enumerate(pairs)},
    }


def test_quiet_enough_is_the_slowest_share_against_the_rule():
    # Positions 0 and 2 are share 0, 1 and 3 are share 1: 20 over 10, and 9 over 6.
    quiet = profile.quietness(_rows((4.0, 8.0), (2.0, 3.0), (6.0, 12.0), (4.0, 6.0)))
    assert quiet["share_wall_over_cpu"] == {"least": 1.5, "greatest": 2.0}
    assert quiet["wall_over_cpu"] == round(29.0 / 16.0, 2) and quiet["tests_wall_s"] == 29.0
    assert quiet["max_wall_over_cpu"] == profile.QUIET_MAX_WALL_OVER_CPU == 2.0
    assert quiet["quiet_enough"] is True
    # One share slowed past the rule is enough, whatever the whole run's ratio is.
    slowed = profile.quietness(_rows((4.0, 8.1), (2.0, 2.0), (6.0, 12.0), (4.0, 4.0)))
    assert slowed["wall_over_cpu"] < 2.0 and slowed["quiet_enough"] is False
    # The rule a record is judged by is the record's own, not a later constant.
    assert profile.quietness(_rows((4.0, 8.1), (2.0, 2.0)), most=5.0)["quiet_enough"] is True
    # Rows that cannot say are not quiet: no verdict, which the checker refuses.
    assert profile.quietness({"shards": 2, "per_test": {}}) is None
    assert profile.quietness(_rows((0.0, 1.0), (1.0, 1.0))) is None


def test_the_committed_runs_verdicts_are_their_rows(body):
    most = body["quiet_rule"]["max_wall_over_cpu"]
    for name in ("memo", "no_memo"):
        run = body["runs"][name]
        assert run["quiet"] == profile.quietness(run, most), name
        cpu = sum(row["cpu_s"] for row in run["per_test"].values())
        wall = sum(row["wall_s"] for row in run["per_test"].values())
        assert run["quiet"]["wall_over_cpu"] == round(wall / cpu, 2), name
        # The processes' own processor seconds hold their tests' and what starts them.
        assert run["children_cpu_s"] + 1.0 >= run["cpu_s"], name


def test_waiting_for_quiet_stops_when_the_load_falls_or_the_time_is_up(monkeypatch):
    monkeypatch.setattr(profile.publish, "_cpus", lambda: 8)
    loads = iter([[30.0, 9.0, 9.0], [5.0, 9.0, 9.0], [1.9, 9.0, 9.0]])
    slept = []
    got = profile.wait_for_quiet(3600.0, sleep=slept.append, load=lambda: next(loads))
    assert got["found"] is True and got["load_1m_found"] == 1.9 and len(slept) == 2
    assert got["load_1m_wanted"] == 8 * profile.QUIET_START_LOAD_PER_CPU
    gave_up = profile.wait_for_quiet(0.0, sleep=slept.append, load=lambda: [30.0, 9.0, 9.0])
    assert gave_up["found"] is False and gave_up["load_1m_found"] == 30.0 and len(slept) == 2
    # No load average to read (not every system has one) is not quiet.
    assert profile.wait_for_quiet(0.0, sleep=slept.append, load=lambda: None)["found"] is False


def test_require_quiet_runs_nothing_on_a_busy_machine(monkeypatch, tmp_path):
    ran = []
    monkeypatch.setattr(profile.build_dataset, "git_commit", lambda: "abc1234")
    monkeypatch.setattr(profile, "validator_profile", lambda: {"validate_cpu_s": 0.0, "failed": []})
    monkeypatch.setattr(profile, "one_run", lambda no_memo, **kw: ran.append("tests"))
    monkeypatch.setattr(profile, "_load", lambda: [99.0, 99.0, 99.0])
    out = tmp_path / "profile.json"
    assert profile.main(["--out", str(out), "--wait-quiet", "0", "--require-quiet"]) == 3
    assert ran == [] and not out.exists()
    with pytest.raises(SystemExit):
        profile.main(["--out", str(out), "--require-quiet"])


def test_the_lines_read_a_wall_time_by_the_verdict_on_quiet(body):
    changed = copy.deepcopy(body)
    memo, no_memo = changed["runs"]["memo"], changed["runs"]["no_memo"]
    memo["quiet"]["quiet_enough"], memo["finished_inside_default_timeout"] = True, True
    no_memo["quiet"]["quiet_enough"], no_memo["finished_inside_default_timeout"] = False, False
    no_memo["waited_for_quiet"] = {
        "asked_s": 600.0,
        "waited_s": 600.2,
        "load_1m_wanted": 2.0,
        "load_1m_found": 31.5,
        "found": False,
    }
    text = "\n".join(doc.lines(changed))
    assert "`runs.memo` was quiet enough: its wall time is the phase's on this machine" in text
    assert "`runs.no_memo` was not quiet enough" in text
    assert "being outside the limit says nothing about the tests" in text
    assert "it did not (it was 31.5), and the run went ahead" in text
    no_memo["finished_inside_default_timeout"] = True
    assert "holds all the more on a quiet one" in "\n".join(doc.lines(changed))
    # The committed lines carry each run's own verdict and ratios.
    have = doc.block(body)
    for run in body["runs"].values():
        quiet = run["quiet"]
        said = "quiet enough" if quiet["quiet_enough"] else "NOT quiet enough"
        assert f"{said}: {quiet['wall_over_cpu']} over all tests" in have
        assert str(run["children_cpu_s"]) in have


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


def _dealt(cpus: list[float]) -> dict:
    rows = {str(i): {"cpu_s": c, "wall_s": c} for i, c in enumerate(cpus)}
    return {"shards": 1, "collected": len(cpus), "collect_wall_s": 2.0, "per_test": rows}


def test_other_counts_of_shares_are_the_rows_dealt_again_and_are_not_runs():
    made_up = {
        "default_timeout_s": 100,
        "machine": {"cpus": 3},
        "runs": {
            "memo": _dealt([1.0, 2.0, 3.0, 4.0, 5.0, 6.0]),
            "no_memo": _dealt([10.0, 20.0, 30.0, 40.0, 50.0, 60.0]),
        },
    }
    rows = {r["shares"]: r for r in doc.other_share_counts(made_up)}
    # 1, 2 and 4 of the fixed counts and the machine's 3; 8 is more shares than tests.
    assert sorted(rows) == [1, 2, 3, 4]
    assert [r["run_in_the_record"] for r in rows.values()] == [True, False, False, False]
    assert rows[1]["memo_rows_greatest_share_cpu_s"] == 21.0
    assert rows[2]["memo_rows_greatest_share_cpu_s"] == 12.0  # positions 1, 3, 5
    assert rows[3]["no_memo_rows_greatest_share_cpu_s"] == 90.0  # positions 2, 5
    assert rows[4]["no_memo_rows_greatest_share_cpu_s"] == 80.0  # positions 1, 5
    assert rows[2]["limit_over_collection_plus_no_memo_rows"] == round(100 / (2.0 + 120.0), 2)
    # Without the comparator the record gives nothing a share would not exceed, and says so.
    made_up["runs"]["no_memo"] = None
    alone = doc.other_share_counts(made_up)
    assert all(r["no_memo_rows_greatest_share_cpu_s"] is None for r in alone)
    assert all(r["limit_over_collection_plus_no_memo_rows"] is None for r in alone)
    text = "\n".join(doc._other_counts_lines(alone, compared=False))
    assert "| not run | not run |" in text
    assert "gives nothing that such a share would not exceed" in text


def test_the_committed_records_own_count_of_shares_is_its_own_row(body):
    rows = doc.timeout_analysis(body)["other_share_counts"]
    assert [r["shares"] for r in rows] == sorted({r["shares"] for r in rows})
    own = [r for r in rows if r["run_in_the_record"]]
    assert len(own) == 1 and own[0]["shares"] == body["runs"]["memo"]["shards"]
    for name in ("memo", "no_memo"):
        most = max(s["cpu_s"] for s in body["runs"][name]["per_shard"])
        assert abs(own[0][f"{name}_rows_greatest_share_cpu_s"] - most) <= 0.1, name
    have = doc.block(body)
    assert "Other counts of shares, not run" in have
    assert "None of these counts but the record's was run" in have
    for r in rows:
        mark = " (the record)" if r["run_in_the_record"] else ""
        assert (
            f"| {r['shares']}{mark} | {r['memo_rows_greatest_share_cpu_s']} "
            f"| {r['no_memo_rows_greatest_share_cpu_s']} "
            f"| {r['limit_over_collection_plus_no_memo_rows']} |"
        ) in have


def test_a_count_of_shares_set_by_hand_is_said_to_be(body):
    said = "no run in that count is in the record"
    changed = copy.deepcopy(body)
    changed["environment"]["LACUNA_DATASET_TESTS_SHARDS"] = "3"
    text = "\n".join(doc.lines(changed))
    assert said in text and "`LACUNA_DATASET_TESTS_SHARDS=3`" in text
    assert "as `make dataset` runs it with the variables above set" in text
    changed["environment"] = dict.fromkeys(changed["environment"])
    text = "\n".join(doc.lines(changed))
    assert said not in text and "as `make dataset` runs it;" in text
    # The committed lines say it exactly when the committed record's run was so made.
    by_hand = body["environment"].get("LACUNA_DATASET_TESTS_SHARDS") is not None
    assert (said in doc.block(body)) is by_hand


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
