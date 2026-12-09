"""The publisher runs the dataset tests in shares. No share may drop, repeat or excuse a test.

The split and the check on it are tried here on a small test file made on the spot, not on
the dataset tests themselves: `scripts/publish_dataset.py` runs those, and they would start
this file's pytest processes again inside each of theirs.

Nothing here needs the `dataset` dependency group: the publisher imports no optional
package until it validates or uploads, and the project these tests run is made on the
spot. So `make install` and `make validate` run this file, and the split and its refusals
are held by the gate every commit passes, not only by `make dataset` (D154).
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


def _load(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


publish = _load("publish_dataset")
shard = _load("pytest_shard")

IDS = [f"tests/t.py::test_{i}" for i in range(11)]


def _reports(collected: list[str], count: int, outcome: str = "passed") -> list[dict]:
    return [
        {
            "shard": {"index": i, "count": count},
            "collect_only": False,
            "finished": True,
            "collected": list(collected),
            "selected": collected[i::count],
            "results": {
                n: {"outcome": outcome, "cpu_s": 0.0, "wall_s": 0.0} for n in collected[i::count]
            },
        }
        for i in range(count)
    ]


# --- the split ----------------------------------------------------------------


def test_the_shares_of_any_count_are_disjoint_and_cover_the_collection_in_order():
    for n in range(0, 40):
        ids = [f"t::{i}" for i in range(n)]
        for count in range(1, 12):
            shares = [shard.share(ids, i, count) for i in range(count)]
            assert sorted(x for s in shares for x in s) == sorted(ids)
            assert sum(len(s) for s in shares) == n
            assert max(len(s) for s in shares) - min(len(s) for s in shares) <= 1
            for i, s in enumerate(shares):
                # Fixed by position alone, and each share keeps the collection's order.
                assert s == [x for p, x in enumerate(ids) if p % count == i]


@pytest.mark.parametrize("text", ["", "3", "a/b", "-1/3", "3/3", "4/3", "0/0", "1/", "/2", "1/2/3"])
def test_a_malformed_share_is_an_error_and_never_a_default(text):
    with pytest.raises(ValueError):
        shard.parse_shard(text)


def test_a_well_formed_share_is_read_as_written():
    assert shard.parse_shard("0/1") == (0, 1)
    assert shard.parse_shard("7/8") == (7, 8)


# --- the check on the shares ---------------------------------------------------


@pytest.mark.parametrize("count", [1, 2, 3, 8, 11])
def test_shares_that_add_up_to_one_green_run_have_no_problem(count):
    assert publish.shard_problems(IDS, _reports(IDS, count), [0] * count) == []
    skipped = _reports(IDS, count, "skipped")
    assert publish.shard_problems(IDS, skipped, [0] * count) == []


def _drop_a_test(reps):
    del reps[1]["results"][IDS[1]]


def _drop_a_test_and_its_selection(reps):
    del reps[1]["results"][IDS[1]]
    reps[1]["selected"].remove(IDS[1])


def _run_a_test_twice(reps):
    reps[0]["results"][IDS[1]] = {"outcome": "passed"}


def _move_a_test(reps):
    reps[0]["results"][IDS[1]] = reps[1]["results"].pop(IDS[1])
    reps[0]["selected"].append(IDS[1])
    reps[1]["selected"].remove(IDS[1])


def _fail_a_test(reps):
    reps[2]["results"][IDS[2]]["outcome"] = "failed"


def _leave_a_test_unrun(reps):
    reps[2]["results"][IDS[2]]["outcome"] = "not run"


def _lose_an_outcome(reps):
    del reps[2]["results"][IDS[2]]["outcome"]


def _collect_fewer(reps):
    reps[0]["collected"] = reps[0]["collected"][:-1]


def _collect_in_another_order(reps):
    reps[0]["collected"] = reps[0]["collected"][::-1]


def _collect_only(reps):
    reps[1]["collect_only"] = True


def _stop_early(reps):
    reps[1]["finished"] = False


def _no_word_on_finishing(reps):
    del reps[1]["finished"]


def _wrong_share(reps):
    reps[1]["shard"] = {"index": 0, "count": 3}


def _wrong_count(reps):
    reps[1]["shard"] = {"index": 1, "count": 4}


def _no_report(reps):
    reps[2] = None


def _empty_results(reps):
    reps[0]["results"] = {}


@pytest.mark.parametrize(
    "mutate",
    [
        _drop_a_test,
        _drop_a_test_and_its_selection,
        _run_a_test_twice,
        _move_a_test,
        _fail_a_test,
        _leave_a_test_unrun,
        _lose_an_outcome,
        _collect_fewer,
        _collect_in_another_order,
        _collect_only,
        _stop_early,
        _no_word_on_finishing,
        _wrong_share,
        _wrong_count,
        _no_report,
        _empty_results,
    ],
    ids=lambda f: f.__name__.lstrip("_"),
)
def test_shares_that_do_not_add_up_are_a_failure(mutate):
    reps = _reports(IDS, 3)
    mutate(reps)
    assert publish.shard_problems(IDS, reps, [0, 0, 0])


def test_a_share_that_exits_nonzero_is_a_failure_whatever_its_report_says():
    for code in (1, 2, 5, -9):
        assert publish.shard_problems(IDS, _reports(IDS, 3), [0, code, 0])


def test_an_empty_or_repeated_collection_is_never_a_pass():
    assert publish.shard_problems([], _reports([], 1), [0])
    twice = [*IDS, IDS[0]]
    assert publish.shard_problems(twice, _reports(twice, 2), [0, 0])


def test_the_commit_binding_of_the_shares_is_one_hash_or_a_refusal():
    one, other = "a" * 40, "b" * 40

    def bound(head, shape=None):
        reps = _reports(IDS, 3)
        for rep in reps:
            rep["commit"] = shape if shape is not None else {"head": head, "dirty": False}
        return reps

    def problems(reps):
        return publish.shard_problems(IDS, reps, [0, 0, 0])

    # Unbound reports are the older schema; agreeing and head-less bindings pass.
    assert problems(_reports(IDS, 3)) == problems(bound(one)) == problems(bound(None)) == []
    reps = bound(one)
    reps[1]["commit"] = {"head": other, "dirty": False}
    assert any("not of one commit" in p for p in problems(reps))
    for bad in ("123", one.upper(), one + "0", 42):
        assert any("is not a commit hash" in p for p in problems(bound(bad))), bad
    assert any("not one object" in p for p in problems(bound(None, "x")))


def test_version_three_commit_binding_is_strict_and_legacy_versions_are_not_rewritten():
    one, other = "a" * 40, "b" * 40

    def strict(head=one, dirty=False, end_head=None, end_dirty=False):
        reps = _reports(IDS, 3)
        for rep in reps:
            rep["version"] = 3
            rep["by"] = "position"
            rep["exitstatus"] = 0
            rep["commit"] = {
                "head": head,
                "dirty": dirty,
                "end_head": head if end_head is None else end_head,
                "end_dirty": end_dirty,
            }
        return reps

    def problems(reps, require=False):
        return publish.shard_problems(IDS, reps, [0, 0, 0], require_strict_commit=require)

    assert problems(strict()) == []
    assert any("starts with a dirty" in p for p in problems(strict(dirty=True)))
    assert any("finishes with a dirty" in p for p in problems(strict(end_dirty=True)))
    assert any("no same-HEAD finish" in p for p in problems(strict(end_head=other)))
    reps = strict()
    reps[1]["version"] = 2
    reps[1]["commit"] = {"head": one, "dirty": False}
    assert any("needs report version 3" in p for p in problems(reps))
    # Explicitly requested strict evidence is not read back into the historical schema.
    legacy = _reports(IDS, 3)
    assert problems(legacy) == []
    assert any("needs report version 3" in p for p in problems(legacy, require=True))
    # A version this checker does not know is never read as the older schema.
    newer = _reports(IDS, 3)
    newer[0]["version"] = 4
    assert any("not supported" in p for p in problems(newer))


def test_report_json_with_a_duplicate_key_is_ambiguous_and_unread(tmp_path):
    path = tmp_path / "share.json"
    path.write_text('{"finished": true, "finished": true}')
    assert publish._read(path) is None


def test_the_number_of_shares_is_a_whole_number_in_range_or_a_refusal(monkeypatch):
    monkeypatch.delenv("LACUNA_DATASET_TESTS_SHARDS", raising=False)
    assert 1 <= publish.tests_shards() <= publish.SHARDS_DEFAULT_MAX == 8
    for good in ("1", "3", str(publish.SHARDS_MAX)):
        monkeypatch.setenv("LACUNA_DATASET_TESTS_SHARDS", good)
        assert publish.tests_shards() == int(good)
    # Nothing here turns the tests off: zero, a negative or a word is refused, not read as
    # "none".
    for bad in ("0", "-1", "none", "2.5", str(publish.SHARDS_MAX + 1)):
        monkeypatch.setenv("LACUNA_DATASET_TESTS_SHARDS", bad)
        with pytest.raises(SystemExit):
            publish.tests_shards()


# --- end to end, on a test file made here ---------------------------------------

SEVEN = "\n".join(f"def test_{c}():\n    assert True\n" for c in "abcdefg")


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A tree with one test file, which the publisher runs in place of the dataset tests."""
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    monkeypatch.setattr(publish, "ROOT", tmp_path)
    monkeypatch.setattr(publish, "TESTS", ("tests/test_small.py",))
    monkeypatch.delenv("LACUNA_DATASET_TESTS_TIMEOUT", raising=False)
    monkeypatch.setenv("LACUNA_DATASET_TESTS_SHARDS", "3")

    def write(body: str) -> Path:
        path = tmp_path / "tests" / "test_small.py"
        path.write_text(body)
        return path

    return write


def test_every_test_runs_once_across_the_shares(project):
    project(SEVEN)
    ok, tail = publish.run_tests()
    assert ok, tail
    last = publish.LAST_TESTS
    ids = [f"tests/test_small.py::test_{c}" for c in "abcdefg"]
    assert list(last["per_test"]) == ids
    assert {row["outcome"] for row in last["per_test"].values()} == {"passed"}
    assert (last["collected"], last["passed"], last["skipped"], last["shards"]) == (7, 7, 0, 3)
    assert [s["tests"] for s in last["per_shard"]] == [3, 2, 2]
    assert [s["exit"] for s in last["per_shard"]] == [0, 0, 0]
    assert last["problems"] == [] and last["finished_inside_timeout"] is True
    assert "7 passed" in tail and "all 7 collected" in tail and "3 shares" in tail


def test_the_split_is_the_same_on_every_run_and_for_one_share_is_the_whole_run(
    project, monkeypatch
):
    project(SEVEN)
    assert publish.run_tests()[0]
    first = {k: v["outcome"] for k, v in publish.LAST_TESTS["per_test"].items()}
    counts = [s["tests"] for s in publish.LAST_TESTS["per_shard"]]
    assert publish.run_tests()[0]
    assert {k: v["outcome"] for k, v in publish.LAST_TESTS["per_test"].items()} == first
    assert [s["tests"] for s in publish.LAST_TESTS["per_shard"]] == counts
    monkeypatch.setenv("LACUNA_DATASET_TESTS_SHARDS", "1")
    assert publish.run_tests()[0]
    assert {k: v["outcome"] for k, v in publish.LAST_TESTS["per_test"].items()} == first
    assert [s["tests"] for s in publish.LAST_TESTS["per_shard"]] == [7]


def test_more_shares_than_tests_leaves_no_empty_share(project, monkeypatch):
    project(SEVEN)
    monkeypatch.setenv("LACUNA_DATASET_TESTS_SHARDS", "32")
    ok, tail = publish.run_tests()
    assert ok, tail
    assert publish.LAST_TESTS["shards"] == 7
    assert [s["tests"] for s in publish.LAST_TESTS["per_shard"]] == [1] * 7


def test_one_failing_test_in_one_share_fails_the_phase_and_is_named(project):
    project(SEVEN.replace("def test_e():\n    assert True", "def test_e():\n    assert False"))
    ok, tail = publish.run_tests()
    assert not ok
    assert "tests/test_small.py::test_e: failed" in tail
    assert publish.LAST_TESTS["per_test"]["tests/test_small.py::test_e"]["outcome"] == "failed"
    assert sorted(s["exit"] for s in publish.LAST_TESTS["per_shard"]) == [0, 0, 1]


def test_a_failing_fixture_or_teardown_fails_the_phase(project):
    body = (
        "import pytest\n\n\n@pytest.fixture\ndef broken():\n    {}\n\n\n"
        "def test_uses_it(broken):\n    assert True\n\n" + SEVEN
    )
    for fixture in ("raise RuntimeError('setup')", "yield\n    raise RuntimeError('teardown')"):
        project(body.format(fixture))
        ok, tail = publish.run_tests()
        assert not ok and "test_uses_it: failed" in tail, tail


def test_a_skipped_test_is_counted_and_not_called_passed(project):
    project("import pytest\n\n\ndef test_s():\n    pytest.skip('not here')\n\n\n" + SEVEN)
    ok, tail = publish.run_tests()
    assert ok, tail
    assert (publish.LAST_TESTS["passed"], publish.LAST_TESTS["skipped"]) == (7, 1)
    assert "7 passed, 1 skipped, all 8 collected" in tail


def test_a_file_that_does_not_collect_fails_before_any_share_runs(project):
    project("def test_a(:\n")
    ok, tail = publish.run_tests()
    assert not ok and tail.startswith("collection failed")
    project("")
    ok, tail = publish.run_tests()
    assert not ok and tail.startswith("collection failed")


def test_a_share_that_dies_without_a_report_fails_the_phase(project):
    project(
        SEVEN.replace(
            "def test_e():\n    assert True", "def test_e():\n    import os\n    os._exit(0)"
        )
    )
    ok, tail = publish.run_tests()
    assert not ok and "stopped before its session ended" in tail, tail


def test_the_wait_covers_all_shares_and_stops_them_when_it_runs_out(project, tmp_path, monkeypatch):
    mark = tmp_path / "pids"
    mark.mkdir()
    project(
        "import os, time\nfrom pathlib import Path\n\n\n"
        "def test_sleeps():\n"
        f"    Path({str(mark)!r}, str(os.getpid())).write_text('')\n"
        "    time.sleep(600)\n\n" + SEVEN
    )
    monkeypatch.setattr(publish, "tests_timeout", lambda: 20)
    began = time.monotonic()
    ok, tail = publish.run_tests()
    # On a machine too busy to collect in that time the wait runs out earlier, and says so.
    assert not ok and "outlasted 20 s" in tail, tail
    assert time.monotonic() - began < 200
    if "collecting" not in tail:
        assert "of 8 done" in tail
        stopped = [s for s in publish.LAST_TESTS["per_shard"] if s["exit"] != 0]
        assert stopped and all(s["finished"] is False for s in stopped)
        assert publish.LAST_TESTS["finished_inside_timeout"] is False
    # Whatever had started is gone, the sleeping test with it.
    for pid in mark.iterdir():
        with pytest.raises(ProcessLookupError):
            os.kill(int(pid.name), 0)


def test_the_plugin_alone_runs_its_share_and_reports_the_whole_collection(project, tmp_path):
    path = project(SEVEN)
    out = tmp_path / "report.json"
    env = {**os.environ, "PYTHONPATH": str(SCRIPTS)}
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "pytest_shard"]
    done = subprocess.run(
        [*cmd, "--shard", "1/3", "--shard-report", str(out), str(path)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    rep = json.loads(out.read_text())
    assert [n.rsplit("::", 1)[1] for n in rep["collected"]] == [f"test_{c}" for c in "abcdefg"]
    assert [n.rsplit("::", 1)[1] for n in rep["selected"]] == ["test_b", "test_e"]
    assert list(rep["results"]) == rep["selected"]
    assert rep["finished"] is True and rep["exitstatus"] == 0 and rep["collect_only"] is False
    assert "2 passed, 5 deselected" in done.stdout
    bad = subprocess.run(
        [*cmd, "--shard", "3/3", str(path)], cwd=tmp_path, env=env, capture_output=True, text=True
    )
    assert bad.returncode == 4 and "0 <= I < K" in bad.stderr


def test_the_publisher_still_runs_both_dataset_test_files_whole():
    assert publish.TESTS == ("tests/test_dataset.py", "tests/test_dataset_mutations.py")
    src = (SCRIPTS / "publish_dataset.py").read_text()
    # Nothing narrows what pytest is given: no -k, no -m, no --deselect, no -x.
    call = src[src.index("def _pytest(") : src.index("def _stop(")]
    for flag in ('"-k"', '"-m"', '"--deselect"', '"-x"', '"--lf"', '"--ignore"'):
        assert flag not in src.replace('"-m", "pytest"', ""), flag
    assert "*TESTS" in call


def test_this_file_runs_without_the_dataset_group():
    """It was skipped whole where `yaml` was absent, which is every `make install` (D154)."""
    src = Path(__file__).read_text()
    assert "import" + "orskip" not in src
    for name in ("yaml", "datasets", "huggingface_hub"):
        assert f"\nimport {name}" not in src and f"\nfrom {name} " not in src
    # The publisher module itself asks for an optional package only inside a function.
    top = [
        line
        for line in (SCRIPTS / "publish_dataset.py").read_text().splitlines()
        if line.startswith(("import ", "from "))
    ]
    assert not [
        line for line in top if "huggingface" in line or "yaml" in line or "datasets" in line
    ]
