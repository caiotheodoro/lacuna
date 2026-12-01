"""The committed profile of the dataset tests, held to itself and to what is said of it.

`artifacts/dataset_tests/profile.json` is a record of one commit on one machine
(`scripts/dataset_tests_profile.py`, D141, D154, D162). At D162 the record is not yet
committed and the file skips whole, saying so. Nothing here runs the dataset
tests or needs the `dataset` dependency group, so `make validate` runs this file:

- the record agrees with itself (`record_problems`): both runs passed every collected
  test, the shares add up, the totals are the rows' own, the comparison is what the rows
  give, the tree it was made at was clean;
- the checker refuses each way the record could be made to say more than was seen;
- the sentences on it in docs/REPRODUCE.md are generated from it, to the character, and
  name any input changed since the record was made.

It does not show the record is fresh: a file changed since is named in the document, not
measured again. `make dataset-tests-profile-check` fails on a changed input.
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

# D162: the measurement had not ended when the branch was closed, so no record is committed
# and this file has nothing to hold. It is skipped whole, by name and with this reason,
# until the record exists; from then on every test here runs and none is skipped for it.
if not RECORD.is_file():
    pytest.skip(
        f"{REL} is not committed: the profile run was not finished (D162)",
        allow_module_level=True,
    )


@pytest.fixture(scope="module")
def body() -> dict:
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


def test_the_record_was_made_at_a_commit_of_this_history(body):
    commit = body["commit"]
    assert not commit.endswith("-dirty") and commit != "unknown"
    known = _git("cat-file", "-e", f"{commit}^{{commit}}")
    if known is None or known.returncode != 0:
        pytest.skip(f"{commit} is not in this copy's history (a shallow clone, or no git)")
    assert _git("merge-base", "--is-ancestor", commit, "HEAD").returncode == 0
    # The inputs it hashed are that commit's files, byte for byte.
    for rel, sha in body["inputs"].items():
        blob = subprocess.run(["git", "show", f"{commit}:{rel}"], cwd=ROOT, capture_output=True)
        assert blob.returncode == 0, rel
        assert profile.hashlib.sha256(blob.stdout).hexdigest() == sha, rel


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
    text = "\n".join(doc.lines(changed, moved=[]))
    assert "not run (`--memo-only`)" in text and "no evidence about the memo" in text
    assert "same outcome" not in text


def test_a_changed_input_is_named(body, tmp_path, monkeypatch):
    assert profile.moved_inputs({"inputs": profile.input_hashes()}) == []
    changed = copy.deepcopy(body)
    rel = profile.INPUTS[0]
    changed["inputs"] = {**profile.input_hashes(), rel: "0" * 64}
    assert profile.moved_inputs(changed) == [rel]
    del changed["inputs"][rel]
    assert profile.moved_inputs(changed) == [rel]
    said = doc.lines(body, moved=[rel])[-1]
    assert f"`{rel}`" in said and "another tree" in said and "not measured again" in said
    # The check of the record: a changed input fails it unless that is allowed, by name.
    changed["inputs"] = {**profile.input_hashes(), rel: "0" * 64}
    out = tmp_path / "profile.json"
    out.write_text(json.dumps(changed))
    assert profile.main(["--check", "--out", str(out)]) == 1
    assert profile.main(["--check", "--allow-moved", "--out", str(out)]) == 0
    _fail_a_test(changed)
    out.write_text(json.dumps(changed))
    assert profile.main(["--check", "--allow-moved", "--out", str(out)]) == 1


def test_the_lines_say_a_failure_and_a_missed_limit_as_such(body):
    changed = copy.deepcopy(body)
    changed["runs"]["memo"]["ok"] = False
    changed["runs"]["no_memo"]["finished_inside_default_timeout"] = False
    changed["comparison"]["same_outcomes"] = False
    changed["comparison"]["differing"] = ["a", "b"]
    text = "\n".join(doc.lines(changed, moved=[]))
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


def test_the_record_is_not_part_of_the_dataset():
    """A record about the checks, not a result: placed as not shipped in both scripts."""
    for name in ("build_dataset", "validate_dataset"):
        text = (SCRIPTS / f"{name}.py").read_text()
        assert '"dataset_tests/profile.json"' in text, name


def test_the_makefile_has_the_two_checks():
    text = (ROOT / "Makefile").read_text()
    assert "scripts/dataset_tests_profile.py --check" in text
    assert "scripts/dataset_tests_profile_doc.py --check" in text
