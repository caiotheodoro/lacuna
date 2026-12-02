"""scripts/study5_dependence2_envs.py: D169's envelope in other environments (D179)."""

from __future__ import annotations

import copy
import json
import re
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study5_dependence2_envs as envs  # noqa: E402
import study5_posthoc3 as post3  # noqa: E402

RECORD = ROOT / "tests" / "fixtures" / "repro" / "study5_dependence2_envs.json"
WORKFLOW = ROOT / ".github" / "workflows" / "kernel-envelope.yml"
FROZEN = ROOT / "tests" / "fixtures" / "frozen-sha256.json"
ASIDE = "did_being_set_aside_go_with_the_overlap_or_the_sessions/set_aside_against_sessions"
MOVABLE = {
    f"{envs.SETASIDE}:by_condition/s1/{ASIDE}/p_one_sided",
    f"{envs.SETASIDE}:by_condition/s2/{ASIDE}/p_one_sided",
    f"{envs.D145}:by_condition/s2/is_the_overlap_drawn_apart_from_the_sessions"
    "/session_dependence_of_the_overlap_itself/p_one_sided",
}


@pytest.fixture(scope="module")
def rec() -> dict:
    return json.loads(RECORD.read_text())


def _ran(rec):
    return [(e, r) for e in rec["environments"] for r in e["runs"] if r["ran"]]


def test_the_record_is_what_the_script_makes_of_its_runs(rec):
    """The summary, the text and every figure's count, read again; no run is made here."""
    assert envs.problems(rec) == []


def test_it_says_it_is_post_hoc_and_changes_no_figure(rec):
    assert rec["post_hoc"] is True
    assert rec["note"].startswith("Post hoc") and "No verdict depends on it" in rec["note"]
    assert "it changes no figure" in rec["note"]
    assert any("Nothing here says which figure is right" in x for x in rec["limits"])
    assert any("it is a bound" in x or "The bound is for" in x for x in rec["limits"])
    assert any("measured, not bounded" in x for x in rec["limits"])


def test_the_cells_that_ties_can_move_are_the_three_d169_names(rec):
    cells = rec["summary"]["cells"]
    assert len(cells) == 11
    assert {n for n, c in cells.items() if c["lowest"] != c["highest"]} == MOVABLE
    assert {n for n, c in cells.items() if c["tied_with_the_observed"]} == MOVABLE


def test_every_run_on_record_is_inside_the_envelopes(rec):
    """Run by run, not from the summary: the figure is the exact count plus the ties that
    process counted, it is inside the envelope, nothing that is not tied is on the wrong
    side, and no cell but the ones ties can move differs from the committed artifacts."""
    ref = envs._reference()
    ran = _ran(rec)
    assert ran
    for e, r in ran:
        where = f"{e['label']} {r['setting']}"
        for name, g in r["cells"].items():
            c = ref[name]
            assert g["above_the_observed"] == c["above_the_observed"], where
            assert g["tied_with_the_observed"] == c["tied_with_the_observed"], where
            assert g["not_tied_and_counted_on_the_wrong_side"] == 0, where
            assert c["envelope"]["lowest"] <= g["p_one_sided"] <= c["envelope"]["highest"], where
            assert g["rounding"]["margin"] > 1, where
        for file in (envs.SETASIDE, envs.D145):
            differ = r[file]["cells_that_differ_from_the_committed_artifact"]
            assert {f"{file}:{cell}" for cell in differ} <= MOVABLE, where
    assert rec["summary"]["envelope_held_in_every_run"] is True
    assert rec["summary"]["cells_that_differed_and_are_not_ones_ties_can_move"] == []


def test_the_record_is_of_more_than_the_machine_and_library_d169_tried(rec):
    """What D169 says it did not try: another machine, arm64 on its own processor, macOS,
    another numpy, and a BLAS that is not OpenBLAS."""
    s = rec["summary"]
    assert s["runs_on_another_machine"] > 0
    assert {"x86_64"} < set(s["architectures_on_their_own_processor"])
    assert {"Linux", "Darwin"} <= set(s["systems"])
    assert len(s["numpy_versions"]) >= 3
    built = " ".join(s["numpy_built_with"]).lower() + " ".join(s["blas_libraries"]).lower()
    assert "accelerate" in built
    assert len(s["openblas_kernels_dispatched"]) >= 5
    # Some run gave the committed artifacts and some run did not: the record is of a
    # figure that moves, and the envelope is what held, not equality.
    assert 0 < s["runs_that_gave_both_committed_artifacts"] < s["runs_that_ran"]
    for name in MOVABLE - {n for n in MOVABLE if n.startswith(envs.D145)}:
        assert len(s["cells"][name]["figures_seen"]) > 1


def test_an_emulated_processor_is_named_and_another_machine_names_its_run(rec):
    for e in rec["environments"]:
        machines = {r["identity"]["machine"] for r in e["runs"] if r["ran"]}
        if e["host"] == envs.LOCAL:
            assert machines <= {"x86_64"} or e["emulated"], e["label"]
        else:
            assert re.search(r"run \d+", e["host"]), e["label"]
            assert not e["emulated"], e["label"]
    s = rec["summary"]
    emulated = sum(bool(e["emulated"]) for e, _ in _ran(rec))
    assert s["runs_emulated"] == emulated


def test_a_changed_figure_or_a_path_is_a_problem_of_the_record(rec):
    name = sorted(MOVABLE)[1]
    changed = copy.deepcopy(rec)
    run = next(r for e in changed["environments"] for r in e["runs"] if r["ran"])
    run["cells"][name]["p_one_sided"] = 0.5
    changed = envs.build(changed["environments"])  # the summary follows; the count does not
    assert any("the figure is not the count" in p for p in envs.problems(changed))
    assert changed["summary"]["envelope_held_in_every_run"] is False

    stale = copy.deepcopy(rec)
    stale["summary"]["envelope_held_in_every_run"] = not rec["summary"][
        "envelope_held_in_every_run"
    ]
    assert any("not what the script makes" in p for p in envs.problems(stale))

    path = copy.deepcopy(rec)
    run = next(r for e in path["environments"] for r in e["runs"] if r["ran"])
    run["identity"]["blas_libraries_loaded"] = ["/" + "home" + "/someone/libopenblas.so"]
    assert any("a path in the identity" in p for p in envs.problems(path))


def test_a_run_outside_an_envelope_is_said_by_the_summary_and_is_not_hidden(rec):
    """The record cannot pass over a finding: a figure outside the envelope with a count
    that agrees with it makes `envelope_held_in_every_run` false."""
    out = copy.deepcopy(rec["environments"])
    name = sorted(MOVABLE)[1]
    ref = envs._reference()[name]
    run = next(r for e in out for r in e["runs"] if r["ran"])
    cell = run["cells"][name]
    cell["above_the_observed"] = ref["above_the_observed"] + ref["tied_with_the_observed"] + 1
    cell["ties_counted"] = 0
    cell["p_one_sided"] = envs.kern._p(cell["above_the_observed"], ref["permutations"])
    s = envs.summary(out)
    assert s["cells"][name]["runs_outside_the_envelope"] == 1
    assert s["cells"][name]["runs_whose_exact_count_is_not_the_record_s"] == 1
    assert s["envelope_held_in_every_run"] is False


# --- the bound ----------------------------------------------------------------------------


def _small(seed: int, binary: bool):
    rng = np.random.default_rng(seed)
    pool = np.repeat(np.array(["a", "b", "c"]), [5, 6, 4])
    n = len(pool)
    k = np.zeros((n, n))
    for p in np.unique(pool):
        i = np.flatnonzero(pool == p)
        block = rng.integers(0, 25, size=(len(i), len(i)))
        block = np.triu(block, 1)
        k[np.ix_(i, i)] = block + block.T
    y = rng.integers(0, 2, size=n).astype(float) if binary else rng.normal(size=n)
    return y, pool, k


def _exact_form(y, pool, k, per_run, order):
    """c'xc for the outcome permuted by `order`, every quantity a Fraction."""
    total = norm_c = norm_x = Fraction(0)
    for p in np.unique(pool):
        i = np.flatnonzero(pool == p)
        n = len(i)
        ys = [Fraction(float(y[r])) for r in i]
        mean = sum(ys) / n
        c = {r: Fraction(float(y[r])) - mean for r in i}
        d = {r: c[order[r]] for r in i}
        off = [(r, s) for r in i for s in i if r != s]
        level = sum(Fraction(int(k[r, s]), per_run) for r, s in off) / len(off)
        for r, s in off:
            x = Fraction(int(k[r, s]), per_run) - level
            total += d[r] * x * d[s]
            norm_x += x * x
        norm_c += sum(v * v for v in c.values())
    return total, norm_c, norm_x


@pytest.mark.parametrize("binary", [True, False])
@pytest.mark.parametrize("seed", [0, 1, 2])
def test_the_bound_holds_on_small_cases_counted_in_fractions(seed, binary):
    """What this machine's BLAS returns for a form is within the bound of the exact one,
    for the observed order and for permutations within pools; and the bound is not so
    loose that it says nothing (it is far below D169's 1e-9 band)."""
    per_run = 24
    y, pool, k = _small(seed, binary)
    if np.ptp(y) == 0:
        y[0] = 1 - y[0]
    p = envs.perturbation(y, pool, k, per_run)
    assert 0 <= p["a"] < 1e-14 and 0 <= p["b"] < 1e-14
    assert p["needed"] == 2 * p["form"] + 8 * envs.U
    assert p["form"] < 1e-12 < 1e-9
    cf = post3._centred(y, pool)
    xf, _ = post3._design(k, pool, per_run)
    rng = np.random.default_rng(seed + 100)
    idx = [np.flatnonzero(pool == q) for q in np.unique(pool)]
    for trial in range(40):
        order = np.arange(len(y))
        if trial:
            for i in idx:
                order[i] = rng.permutation(i)
        exact, c2, x2 = _exact_form(y, pool, k, per_run, order)
        got = Fraction(float(cf[order] @ xf @ cf[order]))
        scale = c2 * Fraction(np.sqrt(float(x2)))
        assert abs(got - exact) <= Fraction(p["form"]) * scale * Fraction(1001, 1000)


def test_the_bound_grows_with_each_of_its_terms_and_is_zero_for_nothing():
    base = envs.bound(100, 1e-16, 1e-16)
    assert envs.bound(200, 1e-16, 1e-16)["form"] > base["form"]
    assert envs.bound(100, 1e-15, 1e-16)["form"] > base["form"]
    assert envs.bound(100, 1e-16, 1e-15)["form"] > base["form"]
    assert base["needed"] > 2 * base["form"]
    # With exact inputs what is left is the products' own term.
    n = 100
    g = 2 * n * envs.U / (1 - 2 * n * envs.U)
    assert envs.bound(n, 0.0, 0.0)["form"] == g


def test_the_distance_from_a_rounding_boundary_is_exact():
    assert envs._from_boundary(0.5, 0) == 0
    assert envs._from_boundary(0.25, 1) == 0  # 0.25 is a double; 2.5 is on the boundary
    assert envs._from_boundary(0.125, 2) == 0
    assert envs._from_boundary(1.0, 3) == Fraction(1, 2)
    d = envs._from_boundary(0.44515, 4)  # the double nearest 0.44515, not 0.44515
    assert 0 < d < Fraction(1, 10**9)
    assert d == abs(Fraction(0.44515) * 10**4 - 4451 - Fraction(1, 2))


def test_reading_what_is_rounded_changes_no_value_and_leaves_no_trace():
    """`round` is set in the tree's modules for the length of a call and taken out again;
    the sealed module is among them, is not edited, and returns what it returned."""
    y, pool, k = _small(3, binary=False)
    plain = post3.dependence(y, pool, k, permutations=50, seed=1)
    out, seen = envs._rounded(lambda: post3.dependence(y, pool, k, permutations=50, seed=1))
    assert out == plain
    assert "round" not in vars(post3) and "round" not in vars(envs.dep2)
    floats = [v for v in plain.values() if isinstance(v, float)]
    assert seen["floats_rounded"] == len(floats) == 9
    assert len(seen["sha256_of_their_bits"]) == 64
    assert 0 < len(seen["nearest_a_boundary"]) <= envs.NEAREST
    for v in seen["nearest_a_boundary"]:
        assert v["in"] == "dependence" and v["rounds_to"] in floats
        assert 0 <= v["from_a_boundary_in_units_of_the_last_place"] <= 0.5

    def fails():
        raise RuntimeError

    with pytest.raises(RuntimeError):
        envs._rounded(fails)
    assert "round" not in vars(post3)


def test_the_sealed_script_is_the_frozen_one():
    import hashlib

    frozen = json.loads(FROZEN.read_text())
    text = json.dumps(frozen)
    name = "scripts/study5_posthoc3.py"
    assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() in text


# --- the workflow -------------------------------------------------------------------------


def test_the_workflow_is_not_a_gate_and_asks_only_for_settings_the_script_knows():
    text = WORKFLOW.read_text()
    assert "workflow_dispatch" in text and "pull_request" not in text
    assert "contents: read" in text and "secrets." not in text
    assert "fail-fast: false" in text
    assert "scripts/study5_dependence2_envs.py" in text and "--add" in text
    for name in re.findall(r"--setting (\w+)=", text):
        assert name in envs.KNOBS
    labels = re.findall(r"- label: (\S+)", text)
    assert len(labels) == len(set(labels)) and all(lab.startswith("hosted-") for lab in labels)
    # validate.yml, the gate, does not read it.
    assert "kernel-envelope" not in (WORKFLOW.parent / "validate.yml").read_text()


def test_every_environment_of_another_machine_is_a_job_of_the_workflow(rec):
    labels = set(re.findall(r"- label: (\S+)", WORKFLOW.read_text()))
    for e in rec["environments"]:
        if e["host"] != envs.LOCAL:
            job, _, run = e["label"].partition("@run-")
            assert job in labels
            assert not run or f"run {run}" in e["host"]  # an earlier run says which


def test_the_figures_d178_quotes_are_the_record_s(rec):
    """docs/DECISIONS.md D179 quotes these; a record made again that moves one fails here."""
    s = rec["summary"]
    assert (s["environments"], s["runs"], s["runs_that_ran"]) == (34, 162, 157)
    assert s["runs_on_another_machine"] == 157 and s["runs_emulated"] == 0
    assert s["runs_that_gave_both_committed_artifacts"] == 13
    assert len(s["runs_whose_two_counts_in_one_process_differ"]) == 3
    assert all("macos-x86-64" in x for x in s["runs_whose_two_counts_in_one_process_differ"])
    s1, s2, d145 = (s["cells"][n] for n in sorted(MOVABLE, key=lambda n: (envs.D145 in n, n)))
    assert (min(s1["figures_seen"]), max(s1["figures_seen"])) == ("0.4451", "0.4454")
    assert (min(s2["figures_seen"]), max(s2["figures_seen"])) == ("0.3517", "0.3539")
    assert (s2["fewest_ties_counted"], s2["most_ties_counted"]) == (11, 33)
    assert d145["figures_seen"] == {"0.2033": 157}
    assert min(c["least_margin"] for c in s["cells"].values()) >= 1e4
