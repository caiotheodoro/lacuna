"""Two records of the dataset tests read against each other (D220).

`scripts/dataset_tests_profile_repeat.py` runs no test: it reads the committed record
and a second one made in one share, and writes `artifacts/dataset_tests/repeat.json`.
Nothing here runs the dataset tests or needs the `dataset` dependency group.

Held here: what is refused (a record that contradicts itself, two records of different
files, a second record not made in one share) and what is not (a test whose outcome or
processor time differs is said, not refused); that the committed comparison is what the
two committed records give, byte for byte, and names their bytes; that the second record
agrees with itself, was made in one share, and is current for the commit it names. The
forecast over branches is held in `tests/test_dataset_profile_staleness.py`.

Not held here: that either record is current for this tree (D197, D203), and any size of
a ratio. No threshold is set on one.
"""

from __future__ import annotations

import copy
import hashlib
import importlib.util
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
repeat = _load("dataset_tests_profile_repeat")
egp = _load("evidence_growth_policy")


@pytest.fixture(scope="module")
def first() -> dict:
    return egp.read_json_representation(repeat.FIRST)


@pytest.fixture(scope="module")
def second() -> dict:
    assert repeat.SECOND.is_file(), "the one-share record is not on file"
    return egp.read_json_representation(repeat.SECOND)


@pytest.fixture
def one_share(first, monkeypatch) -> dict:
    """The first record with its count of shares written as one. Not a record: the
    profiler's own check of it is switched off here, and only here."""
    body = copy.deepcopy(first)
    for run in body["runs"].values():
        run["shards"] = 1
    monkeypatch.setattr(profile, "record_problems", lambda body: [])
    return body


def test_a_record_that_contradicts_itself_is_refused(first, second):
    broken = copy.deepcopy(second)
    broken["commit"] = "abc1234-dirty"
    found = repeat.refusals(first, broken)
    assert found and all(line.startswith("the second record: ") for line in found)
    with pytest.raises(ValueError):
        repeat.comparison(first, broken)


def test_records_of_different_files_are_refused(first, one_share):
    one_share["inputs"]["tests/test_dataset.py"] = "0" * 64
    assert repeat.refusals(first, one_share) == [
        "the two records hash different files: tests/test_dataset.py"
    ]


def test_a_second_record_in_more_than_one_share_is_refused(first):
    found = repeat.refusals(first, copy.deepcopy(first))
    if first["runs"]["memo"]["shards"] == 1:
        assert found == []
    else:
        assert found == [
            "the second record's run `memo` was not made in one share",
            "the second record's run `no_memo` was not made in one share",
        ]


def test_the_same_rows_give_ratios_of_one_and_no_difference(first, one_share):
    got = repeat.comparison(first, one_share, repeat.FIRST, repeat.FIRST)
    assert got["same_tests_in_the_same_order_in_all_four_runs"] is True
    assert got["same_outcomes_in_all_four_runs"] is True and got["differing"] == {}
    for name in repeat.KINDS:
        assert got["runs"][name]["cpu_s_second_over_first"] == 1.0
        assert got["dealt_again"][name]["one_share_over_dealt"] == 1.0
        assert got["dealt_again"][name]["one_share_is_not_over_dealt"] is True
        size = got["runs"][name]["per_test_cpu"]["size_of_relative_difference"]
        assert size == {"median": 0.0, "nine_in_ten_under": 0.0, "greatest": 0.0}


def test_a_differing_outcome_is_said_and_not_refused(first, one_share):
    name = next(iter(one_share["runs"]["no_memo"]["per_test"]))
    one_share["runs"]["no_memo"]["per_test"][name]["outcome"] = "failed"
    got = repeat.comparison(first, one_share, repeat.FIRST, repeat.FIRST)
    assert got["same_outcomes_in_all_four_runs"] is False
    assert list(got["differing"]) == [name]
    assert got["differing"][name]["second.no_memo"] == "failed"
    assert got["differing"][name]["first.no_memo"] == got["differing"][name]["first.memo"]


def test_a_test_that_took_longer_moves_the_per_test_figures_and_small_tests_are_left_out(
    first, one_share
):
    rows = one_share["runs"]["memo"]["per_test"]
    big = [k for k, row in rows.items() if row.get("cpu_s", 0.0) >= repeat.FLOOR_CPU_S]
    small = [k for k, row in rows.items() if row.get("cpu_s", 0.0) < repeat.FLOOR_CPU_S]
    assert big and small
    rows[big[0]]["cpu_s"] *= 2
    rows[small[0]]["cpu_s"] = rows[small[0]].get("cpu_s", 0.0) + 1000.0
    got = repeat.comparison(first, one_share, repeat.FIRST, repeat.FIRST)
    per = got["runs"]["memo"]["per_test_cpu"]
    assert per["tests"] == len(big) and per["second_higher"] == 1 and per["second_lower"] == 0
    assert per["relative_difference"]["greatest"] == 1.0


def test_the_committed_comparison_is_what_the_two_committed_records_give(first, second):
    assert repeat.refusals(first, second) == []
    body = repeat.comparison(first, second)
    assert repeat.OUT.read_text() == repeat.text(body), "make dataset-tests-profile-repeat"
    for which, path in (("first", repeat.FIRST), ("second", repeat.SECOND)):
        assert body[which]["sha256"] == hashlib.sha256(egp.read_json_payload(path)[0]).hexdigest()
        assert body[which]["path"] == str(path.relative_to(ROOT))
    assert repeat.main(["--check"]) == 0


def test_the_second_record_agrees_with_itself_and_was_made_in_one_share(second):
    assert profile.record_problems(second) == []
    assert second["environment"]["LACUNA_DATASET_TESTS_SHARDS"] == "1"
    assert {run["shards"] for run in second["runs"].values()} == {1}
    payload = egp.read_json_payload(repeat.SECOND)[0].decode()
    assert not profile.HOME_PATH.search(payload)


def test_the_second_record_is_current_for_the_commit_it_names(second):
    commit = second["commit"]
    if stale._known(commit) is None:
        pytest.skip(f"{commit} is not in this copy's history (a shallow clone, or no git)")
    answer = stale.status(
        second, rev=commit, record="artifacts/dataset_tests/profile_one_share.json"
    )
    assert answer["verdict"] == "current", answer["reasons"]
    assert answer["record"] == "artifacts/dataset_tests/profile_one_share.json"


def test_check_fails_on_a_comparison_that_is_not_the_records(first, second, tmp_path, capsys):
    out = tmp_path / "repeat.json"
    assert repeat.main(["--check", "--out", str(out)]) == 1
    assert repeat.main(["--out", str(out)]) == 0
    assert repeat.main(["--check", "--out", str(out)]) == 0
    body = egp.read_json_representation(out)
    body["runs"]["memo"]["cpu_s_second_over_first"] = 0.0
    out.write_text(repeat.text(body))
    assert repeat.main(["--check", "--out", str(out)]) == 1
    assert repeat.main(["--second", str(tmp_path / "none.json"), "--out", str(out)]) == 1
    capsys.readouterr()


def test_the_scripts_are_not_inputs_of_a_record_and_the_makefile_names_them():
    assert "scripts/dataset_tests_profile_repeat.py" not in profile.INPUTS
    text = (ROOT / "Makefile").read_text()
    phony = next(ln for ln in text.splitlines() if ln.startswith(".PHONY:")).split()
    for target in (
        "dataset-tests-profile-repeat",
        "dataset-tests-profile-repeat-check",
    ):
        assert f"\n{target}:" in text and target in phony
    assert "\tuv run python scripts/dataset_tests_profile_repeat.py --check\n" in text
