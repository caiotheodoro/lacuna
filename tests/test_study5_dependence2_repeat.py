"""scripts/study5_dependence2_repeat.py: is a figure of D169's envelope a function of the
process that makes it (D189)."""

from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study5_dependence2_repeat as rep  # noqa: E402
import study5_posthoc3 as post3  # noqa: E402

envs = rep.envs
RECORD = ROOT / "tests" / "fixtures" / "repro" / "study5_dependence2_repeat.json"
WORKFLOW = ROOT / ".github" / "workflows" / "kernel-repeat.yml"
FROZEN = ROOT / "tests" / "fixtures" / "frozen-sha256.json"
S2 = (
    f"{envs.SETASIDE}:by_condition/s2/did_being_set_aside_go_with_the_overlap_or_the_sessions"
    "/set_aside_against_sessions/p_one_sided"
)


@pytest.fixture(scope="module")
def rec() -> dict:
    return json.loads(RECORD.read_text())


def _ran(rec):
    return [(e, r) for e in rec["environments"] for r in e["runs"] if r["ran"]]


def _small(seed: int = 3, n: int = 12) -> dict:
    """A call with ties: a 0/1 outcome in two pools, whole shared sessions."""
    rng = np.random.default_rng(seed)
    pool = np.array(["a"] * (n // 2) + ["b"] * (n - n // 2))
    k = rng.integers(0, 5, size=(n, n)).astype(float)
    k = np.triu(k, 1) + np.triu(k, 1).T
    return {"y": (rng.random(n) < 0.4).astype(float), "pool": pool, "k": k, "seed": seed}


# What docs/DECISIONS.md D189 quotes of the record.
QUOTED = {
    "runs": (18, 48, 46),
    "moves": 16,
    "two": 5,
    "intel_runs": 8,
    "intel_s2": [0.3534, 0.3539],
    "intel_reach": (25, 33),
    "earlier": (108, 33, 7),
}

# --- the record ---------------------------------------------------------------------------


def test_the_record_is_what_the_script_makes_of_its_runs(rec):
    """The summary, the reading of D179's record and every figure's count, made again from
    the runs and the committed records; no run is made here."""
    assert rep.problems(rec) == []


def test_it_says_it_is_post_hoc_and_changes_no_figure(rec):
    assert rec["post_hoc"] is True
    assert rec["note"].startswith("Post hoc") and "No verdict depends on it" in rec["note"]
    assert "it changes no figure" in rec["note"]
    assert any("Nothing here says which figure is right" in x for x in rec["limits"])
    assert any("not a thing measured" in x for x in rec["limits"])


def test_every_figure_on_record_is_inside_its_envelope(rec):
    """Run by run, not from the summary: every call of the sealed function and the count on
    one buffer are the exact count plus the ties counted, and inside D169's envelope."""
    ref = envs._reference()
    ran = _ran(rec)
    assert ran
    for e, r in ran:
        for name, c in r["cells"].items():
            lo, hi = ref[name]["envelope"]["lowest"], ref[name]["envelope"]["highest"]
            for s in (*c["sealed_repeats"], c["counted_again_on_one_buffer"]):
                assert lo <= s["p_one_sided"] <= hi, (e["label"], r["setting"], name)
    assert rec["summary"]["every_figure_inside_its_envelope"] is True
    assert rec["summary"]["figures_outside_an_envelope"] == []


def test_where_the_buffers_begin_accounts_for_every_call_on_record(rec):
    """D189's finding, read run by run. At one pair of beginnings the value was the same
    every time; the table predicted the ties of every sealed call; and no process gave two
    figures without a value that moves with a beginning."""
    s = rec["summary"]
    for e, r in _ran(rec):
        where = (e["label"], r["setting"])
        for c in r["cells"].values():
            a = c["alignment"]
            assert a["same_bits_every_time_at_one_pair"] is True, where
            figures = {x["p_one_sided"] for x in c["sealed_repeats"]}
            figures.add(c["counted_again_on_one_buffer"]["p_one_sided"])
            if a["vectors_whose_value_moves_with_a_beginning"] == 0:
                assert len(figures) == 1, where
                assert a["fewest_ties_counted"] == a["most_ties_counted"], where
            for x in c["sealed_repeats"]:
                assert x["ties_the_table_predicts"] == x["ties_counted"], where
                assert x["values_the_table_gives_bit_for_bit"] == x["values_compared"], where
                assert a["fewest_ties_counted"] <= x["ties_counted"] <= a["most_ties_counted"]
    assert s["runs_where_one_pair_of_beginnings_gave_two_values"] == []
    assert s["runs_where_the_table_missed_a_sealed_call"] == []
    assert s["runs_with_a_beginning_the_table_has_no_row_for"] == []
    assert s["runs_with_two_figures_where_no_value_moves_with_a_beginning"] == []
    assert len(s["runs_where_the_table_predicted_every_sealed_call"]) == s["runs_that_ran"]


def test_the_libraries_whose_value_moves_are_the_ones_the_entry_names(rec):
    """Accelerate on both processors and MKL left to itself move with the address; OpenBLAS,
    BLIS and MKL told a code path do not. The two-figure runs are Accelerate on Intel."""
    s = rec["summary"]
    moves = s["runs_where_a_value_moves_with_where_a_buffer_begins"]
    assert moves and all("accelerate" in x or "conda-mkl" in x for x in moves)
    assert not any("MKL_CBWR" in x for x in moves)
    by = s["by_run"]
    for where, v in by.items():
        if v["openblas_kernel"] is not None or "conda-blis" in where:
            assert where not in moves, where
        if v["numpy_built_with"].startswith("accelerate"):
            assert where in moves, where
    differ = s["runs_whose_sealed_calls_and_the_count_on_one_buffer_differ"]
    assert differ and all("macos-x86-64-accelerate" in x for x in differ)
    assert set(differ) <= set(moves)
    # Every run of the pin's library and kernel gave the committed figure in every call.
    pinned = [
        v
        for v in by.values()
        if v["openblas_kernel"] == "Haswell" and v["numpy_built_with"].startswith("scipy-openblas")
    ]
    assert pinned
    ref = envs._reference()
    for v in pinned:
        for name, c in v["cells"].items():
            assert c["figures_of_the_sealed_calls"] == [ref[name]["envelope"]["committed"]]


def test_what_it_reads_of_d179_s_record_is_that_record_s(rec):
    """`earlier_record` is made from tests/fixtures/repro/study5_dependence2_envs.json."""
    e = rec["earlier_record"]
    assert e == json.loads(json.dumps(rep.earlier()))
    old = json.loads(envs.OUT.read_text())["summary"]
    assert e["runs"] == old["runs_that_ran"]
    assert e["runs_with_two_figures_in_one_process"] == len(
        old["runs_whose_two_counts_in_one_process_differ"]
    )
    several = e["of_them_with_more_than_one_figure_between_runs"]
    # One environment run again gave another figure only on Accelerate on the Intel Mac
    # and on MKL left to choose its own code path: the two libraries D189 finds to move.
    assert several
    for g in several:
        mkl = any(p.startswith("mkl ") for p in g["conda_packages"]) and not g["asked"]
        assert mkl or (g["numpy_built_with"], g["machine"]) == ("accelerate unknown", "x86_64")
    assert sum(g["runs_with_two_figures_in_one_process"] > 0 for g in several) == 1
    pin = e["haswell_kernel_of_openblas_in_numpy_2_5_4"]
    assert pin["runs"] > 0 and pin["gave_both_committed_artifacts"] == pin["runs"]
    assert len(pin["systems"]) > 1 and len(pin["processors"]) > 1
    # The kernel's name alone is not the pin: an older numpy's Haswell gives another figure.
    by_numpy = e["haswell_kernel_of_openblas_by_numpy"]
    assert all(len(v) == 1 for v in by_numpy.values())
    assert len({tuple(map(tuple, v)) for v in by_numpy.values()}) > 1


def test_a_changed_figure_or_a_path_is_a_problem_of_the_record(rec):
    changed = copy.deepcopy(rec)
    run = next(r for e in changed["environments"] for r in e["runs"] if r["ran"])
    run["cells"][S2]["sealed_repeats"][0]["p_one_sided"] = 0.5
    assert any("not what the script makes" in x for x in rep.problems(changed))
    changed["summary"] = rep.summary(changed["environments"])
    assert any("a figure is not its count" in x for x in rep.problems(changed))
    pathed = copy.deepcopy(rec)
    run = next(r for e in pathed["environments"] for r in e["runs"] if r["ran"])
    run["identity"]["processor"] = "/home/someone"
    assert any("a path in the identity" in x for x in rep.problems(pathed))


def test_the_figures_d187_quotes_are_the_record_s(rec):
    """docs/DECISIONS.md D189 quotes these; a record made again that moves one fails here."""
    s, e = rec["summary"], rec["earlier_record"]
    assert (s["environments"], s["runs"], s["runs_that_ran"]) == QUOTED["runs"]
    assert len(s["runs_where_a_value_moves_with_where_a_buffer_begins"]) == QUOTED["moves"]
    assert len(s["runs_whose_sealed_calls_and_the_count_on_one_buffer_differ"]) == QUOTED["two"]
    assert s["runs_with_more_than_one_figure_among_the_sealed_calls"] == []
    intel = [v for w, v in s["by_run"].items() if "macos-x86-64-accelerate" in w]
    assert len(intel) == QUOTED["intel_runs"]
    assert (
        sorted({p for v in intel for p in v["cells"][S2]["figures_of_the_sealed_calls"]})
        == (QUOTED["intel_s2"])
    )
    assert {
        (
            v["cells"][S2]["fewest_ties_placing_can_count"],
            v["cells"][S2]["most_ties_placing_can_count"],
        )
        for v in intel
    } == {QUOTED["intel_reach"]}
    assert (
        e["environments_as_far_as_the_record_knows_them"],
        e["of_them_run_more_than_once"],
        e["haswell_kernel_of_openblas_in_numpy_2_5_4"]["runs"],
    ) == QUOTED["earlier"]


# --- the script ---------------------------------------------------------------------------


def test_the_ties_found_in_fractions_are_the_ones_the_whole_number_count_finds():
    """`ties` against D169's count, which is another program, on a small case."""
    for seed in (3, 4, 5):
        call = _small(seed)
        t = rep.ties(call, per_run=24, permutations=300)
        e = rep.kern.exact(call["y"], call["pool"], call["k"], 24, 300, call["seed"])
        assert (t["above"], len(t["tied"])) == (
            e["above_the_observed"],
            e["tied_with_the_observed"],
        )
    assert any(rep.ties(_small(s), per_run=24, permutations=300)["tied"] for s in (3, 4, 5))


def test_a_copy_is_placed_where_it_is_asked_and_holds_the_same_numbers():
    a = np.arange(35, dtype=float).reshape(5, 7) / 3
    for start in rep.STARTS:
        b = rep.placed(a, start)
        assert b.ctypes.data % rep.LINE == start
        assert b.flags.c_contiguous and b.flags.aligned and np.array_equal(a, b)
        assert not np.shares_memory(a, b)


def test_watching_the_sealed_function_changes_nothing_and_is_taken_out_again():
    call = _small()
    sealed = post3.slope
    plain = post3.dependence(call["y"], call["pool"], call["k"], per_run=24, permutations=50)
    out, seen = rep.watched({**call, "seed": post3.SEED}, permutations=50)
    assert post3.slope is sealed
    assert len(seen) == 51 and all(v % 8 == 0 and m % 8 == 0 for v, m, _ in seen)
    # per_run is the sealed default inside `watched`; the same call made plainly agrees.
    again = post3.dependence(call["y"], call["pool"], call["k"], permutations=50)
    assert out == again and plain["permutations"] == 50

    def fails(*a, **k):
        raise RuntimeError

    post3_dependence, post3.dependence = post3.dependence, fails
    try:
        with pytest.raises(RuntimeError):
            rep.watched(call)
    finally:
        post3.dependence = post3_dependence
    assert post3.slope is sealed


def test_the_sealed_script_is_the_frozen_one():
    import hashlib

    name = "scripts/study5_posthoc3.py"
    digest = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
    assert digest in json.dumps(json.loads(FROZEN.read_text()))


# --- the workflow -------------------------------------------------------------------------


def test_the_workflow_is_started_by_hand_and_is_not_a_gate():
    text = WORKFLOW.read_text()
    on = text[text.index("\non:") : text.index("\npermissions:")]
    assert "workflow_dispatch" in on and "push" not in on and "pull_request" not in on
    assert "contents: read" in text and "secrets." not in text
    assert "fail-fast: false" in text
    assert "scripts/study5_dependence2_repeat.py" in text and "--add" in text
    for name in re.findall(r"--setting (\w+)=", text):
        assert name in envs.KNOBS
    labels = re.findall(r"- label: (\S+)", text)
    assert len(labels) == len(set(labels)) and all(lab.startswith("hosted-") for lab in labels)
    assert "kernel-repeat" not in (WORKFLOW.parent / "validate.yml").read_text()


def test_every_environment_of_another_machine_is_a_job_of_the_workflow(rec):
    labels = set(re.findall(r"- label: (\S+)", WORKFLOW.read_text()))
    for e in rec["environments"]:
        if e["host"] != rep.LOCAL:
            job, _, run = e["label"].partition("@run-")
            assert job in labels
            assert not run or f"run {run}" in e["host"]
