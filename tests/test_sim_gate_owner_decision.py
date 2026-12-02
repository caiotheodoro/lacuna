"""`scripts/sim_gate_owner_decision.py`: the owner's decision on the gate that compares a
0/0 (D165), laid out from the record of D175 and from nothing else (D178). The record and
the page are the script's output byte for byte, nothing is adopted, and the sentences the
page states without a number are held to the source record here."""

from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "sim_gate_owner_decision", ROOT / "scripts" / "sim_gate_owner_decision.py"
)
od = importlib.util.module_from_spec(spec)
spec.loader.exec_module(od)
L0, L2 = "l0_auditor_copies_trace", "l2_env_blind"


@pytest.fixture(scope="module")
def src() -> dict:
    return json.loads(od.SOURCE.read_text())


@pytest.fixture(scope="module")
def doc() -> dict:
    text = od.OUT.read_text()
    assert "/home/" not in text and "/Users/" not in text
    assert "Infinity" not in text and "NaN" not in text
    return json.loads(text)


def test_the_record_and_the_page_are_the_scripts_output(src, doc):
    assert od.check() == []
    built = od.build(src, od.sha256(od.SOURCE))
    assert od.OUT.read_text() == od.dump(built)
    assert od.PAGE.read_text() == od.page(built)
    assert doc["source"]["sha256"] == od.sha256(od.SOURCE)


def test_nothing_is_adopted_here_or_in_the_source(src, doc):
    assert src["adopted"] is None
    assert doc["adopted"] is None and doc["decided_by"] is None
    page = od.PAGE.read_text()
    assert "**No option is adopted**" in page
    assert "nothing is changed" in page


def test_the_gates_are_the_source_records_numbers(src, doc):
    assert list(doc["options"]) == list(src["options"])
    for o, t in doc["options"].items():
        fragile = {
            name: sc["options"][o]["replicates_a_moved_digit_decides_otherwise"]
            for name, sc in src["committed_seed"].items()
            if sc["options"][o]["replicates_a_moved_digit_decides_otherwise"]
        }
        assert t["moved_digit"] == {"pass": not fragile, "replicates": fragile}
        n = len(src["kernels"]["tables_decided_differently_between_kernels"][o])
        assert t["kernels"] == {"pass": n == 0, "tables_decided_differently": n}
        left = not fragile and n == 0
        assert t["decided_by_the_table_on_everything_tried"] is left
        assert (o in doc["left_by_the_two_gates"]) is left
        assert (o in doc["not_left"]) is not left
        if not left:
            assert doc["not_left"][o], o
    # Every option not left names a gate it fails, and the option the estimator is
    # (`as_is`, tests/test_sim_gate_decision.py) is among them: leaving the gate is a
    # choice with a known cost, not one the criteria pass.
    assert "as_is" in doc["not_left"]
    assert doc["choices"]["leave"]["options"] == ["as_is"]
    for name in ("new_name", "change_in_place"):
        assert doc["choices"][name]["options"] == doc["left_by_the_two_gates"]


def test_the_counts_are_the_source_records(src, doc):
    seed, rep = src["committed_seed"], src["replication"]["scenarios"]
    for o, t in doc["options"].items():
        cells = {
            n: sc["options"][o]["cells_differing_from_committed"]
            for n, sc in seed.items()
            if not sc["options"][o]["equals_committed"]
        }
        assert t["cells_moved"]["by_scenario"] == cells
        assert t["cells_moved"]["count"] == sum(len(v) for v in cells.values())
        rr = t["reports_refused"]
        total = sum(sc["with_a_supported_indeterminate_model"] for sc in rep.values())
        reported = sum(sc["reported_under"][o] for sc in rep.values())
        assert rr["other_seeds_with_a_supported_indeterminate_model"] == total
        assert rr["other_seeds_reported"] == reported
        assert rr["other_seeds_refused"] == total - reported
        assert rr["of_those_truth_inside_the_interval_other_seeds"] <= rr["other_seeds_refused"]
        assert rr["of_those_truth_inside_the_interval"] <= rr["at_the_artifacts_seed_count"]
        d = src["downstream"]["options"][o]
        assert t["tables_moved"]["paper_tables"] == d["paper_tables_changed"]
        assert t["tables_moved"]["sim_findings_rows"] == len(d["sim_findings_rows_changed"])


def test_the_negative_result_stays(src, doc):
    """No option gives the artifact's summary of the scenario D165 could not reproduce, so
    the page may not say that a choice reproduces it."""
    un = doc["unreproduced"]
    sc = src["committed_seed"][L0]
    assert un["scenario"] == L0 and not sc["here_equals_committed"]
    assert un["artifact"] == sc["summary_committed"]
    committed = json.loads((ROOT / "artifacts" / "sim_coverage.json").read_text())
    assert un["artifact"] == committed["scenarios"][L0]["estimators"][src["estimator"]]
    gives = [o for o in src["options"] if sc["options"][o]["equals_committed"]]
    assert un["options_that_give_the_artifacts_summary"] == gives == []
    assert doc["options_equal_to_the_artifact_in_every_scenario"] == []
    assert set(un["cells_no_rerun_gives"]) == {"unbounded_rate", "mean_width", "finite_points"}
    page = od.PAGE.read_text()
    assert "stay unreproduced" in page
    assert "is given by none of the six options" in page


def test_the_sentences_without_a_number_hold_on_the_source(src, doc):
    seed = src["committed_seed"]
    # "Neither cause is settled by one rule alone."
    for o in ("refuse", "drop"):
        fragile = doc["options"][o]["moved_digit"]["replicates"]
        assert set(fragile) == {L2}, "the rules without a tolerance fail on the tie alone"
    assert L0 in doc["options"]["as_is_tolerant"]["moved_digit"]["replicates"]
    assert not doc["options"]["as_is_tolerant"]["kernels"]["pass"]
    # "the source record finds none of them in the built paper for any option"
    for t in doc["options"].values():
        assert t["tables_moved"]["of_those_in_the_built_paper"] == []
    # The last limit: coverage is the same under the options left, in every scenario.
    left = doc["left_by_the_two_gates"]
    assert len(left) >= 2
    for sc in seed.values():
        assert len({sc["options"][o]["summary"]["coverage"] for o in left}) == 1
    # The choices cite lines of the source record's requirements, word for word.
    for c in doc["choices"].values():
        for r in c["requirements"]:
            assert r["text"] == src["requirements"][r["line"] - 1]
    # The page's count of trials is the record's.
    assert f"{src['jitter']['trials']} moved-digit trials" in od.PAGE.read_text()


def test_another_source_record_gives_another_answer(src):
    """The lists are computed, not written: an option made fragile is no longer left, and
    one that gave the artifact's summary would be named."""
    left = od.build(src, "0" * 64)["left_by_the_two_gates"]
    assert left
    other = copy.deepcopy(src)
    other["kernels"]["count"][left[0]] = 1
    again = od.build(other, "0" * 64)
    assert left[0] not in again["left_by_the_two_gates"]
    assert again["not_left"][left[0]] == ["kernels"]
    other = copy.deepcopy(src)
    sc = other["committed_seed"][L0]["options"][left[0]]
    sc["equals_committed"], sc["cells_differing_from_committed"] = True, {}
    again = od.build(other, "0" * 64)
    assert again["unreproduced"]["options_that_give_the_artifacts_summary"] == [left[0]]
    assert "is given by none" not in od.page(again)
