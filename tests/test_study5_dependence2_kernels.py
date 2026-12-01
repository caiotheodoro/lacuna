"""scripts/study5_dependence2_kernels.py: the ties behind two figures a BLAS kernel moves (D169)."""

from __future__ import annotations

import hashlib
import json
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study5_dependence2_kernels as kern  # noqa: E402
import study5_posthoc3 as post3  # noqa: E402

RECORD = ROOT / "tests" / "fixtures" / "repro" / "study5_dependence2_kernels.json"
SETASIDE = "artifacts/robustness/study5-dependence-setaside.json"
D145 = "artifacts/robustness/study5-dependence-sensitivity.json"
FROZEN = ROOT / "tests" / "fixtures" / "frozen-sha256.json"
ASIDE = "did_being_set_aside_go_with_the_overlap_or_the_sessions/set_aside_against_sessions"
MOVABLE = {f"by_condition/{c}/{ASIDE}/p_one_sided" for c in ("s1", "s2")}


@pytest.fixture(scope="module")
def rec() -> dict:
    return json.loads(RECORD.read_text())


def test_the_exact_part_of_the_record_is_what_the_script_gives(rec):
    """Counted again here, on this machine's kernel, whichever it is: whole numbers."""
    assert kern.build(rec["kernels"]) == rec


def test_it_says_it_is_post_hoc_and_changes_no_figure(rec):
    assert rec["post_hoc"] is True
    assert rec["note"].startswith("Post hoc") and "No verdict depends on it" in rec["note"]
    assert "it changes no figure" in rec["note"]
    assert any("one x86-64 Linux machine" in x for x in rec["limits"])
    assert ">=" in rec["cause"] and "no tolerance" in rec["cause"]


def test_the_cells_are_the_six_the_script_takes_from_the_sealed_function(rec):
    artifact = json.loads((ROOT / SETASIDE).read_text())
    found = {"/".join(p) for p in _paths(artifact) if p[-1] == "p_one_sided"}
    assert {c["cell"] for c in rec["cells"]} == found and len(found) == 6
    for c in rec["cells"]:
        assert c["envelope"]["committed"] == kern._at(artifact, c["cell"].split("/"))


def _paths(tree, path=()):
    if isinstance(tree, dict):
        for key, value in tree.items():
            yield from _paths(value, (*path, key))
    else:
        yield path


def test_every_committed_figure_is_inside_its_envelope_and_ties_are_what_move_one(rec):
    for c in rec["cells"] + rec["same_function_elsewhere"]:
        e = c["envelope"]
        n = c["permutations"]
        assert e["committed_is_inside"] and e["lowest"] <= e["committed"] <= e["highest"]
        assert e["highest"] == c["p_one_sided_with_every_tie_counted"]
        assert e["highest"] == kern._p(c["above_the_observed"] + c["tied_with_the_observed"], n)
        assert e["lowest"] == kern._p(c["above_the_observed"], n)
        assert c["kernel_can_move_the_figure"] == (e["lowest"] != e["highest"])
        assert c["kernel_can_move_the_figure"] <= (c["tied_with_the_observed"] > 0)
        # Whatever was within the band was settled in whole numbers, ties among it; the
        # nearest that is not tied is far outside what rounding reaches.
        assert c["permutations_settled_in_whole_numbers"] >= c["tied_with_the_observed"]
        assert c["nearest_not_tied_relative_gap"] > 1e-10
    assert {c["cell"] for c in rec["cells"] if c["kernel_can_move_the_figure"]} == MOVABLE
    for c in rec["cells"]:
        if c["cell"] in MOVABLE:
            assert c["distinct_values_of_the_outcome"] == 2
    # The sealed artifact's three figures have no tie; one of D145's has one.
    sealed = [
        c for c in rec["same_function_elsewhere"] if c["file"].startswith("artifacts/study5/")
    ]
    assert len(sealed) == 3 and not any(c["kernel_can_move_the_figure"] for c in sealed)
    assert sum(c["kernel_can_move_the_figure"] for c in rec["same_function_elsewhere"]) == 1


def test_the_kernels_record(rec):
    """Every kernel run on record gave figures inside the envelopes, moved no cell but the
    ones the ties allow, and counted no permutation that is not tied on the wrong side."""
    k = rec["kernels"]
    assert k["date"] == kern.DATE and len(k["commit"]) == 40
    assert [r["OPENBLAS_CORETYPE"] for r in k["runs"]] == list(kern.CORETYPES)
    ran = [r for r in k["runs"] if r["ran"]]
    assert len(ran) >= 4
    cells = {c["cell"]: c for c in rec["cells"]}
    names = {f"{c['file']}:{c['cell']}": c for c in rec["same_function_elsewhere"]}
    for r in ran:
        differ = r["cells_that_differ_from_the_committed_artifact"]
        assert set(differ) <= MOVABLE
        assert r["document_is_the_committed_one"] == (not differ)
        assert set(r["ties"]) == set(cells) | set(names)
        for name, t in r["ties"].items():
            c = cells.get(name) or names[name]
            assert t["not_tied_and_counted_on_the_wrong_side"] == 0
            ties = t["ties_counted_by_the_floating_point_comparison"]
            assert 0 <= ties <= c["tied_with_the_observed"]
            assert t["p_one_sided"] == kern._p(c["above_the_observed"] + ties, c["permutations"])
            e = c["envelope"]
            assert e["lowest"] <= t["p_one_sided"] <= e["highest"]
            if name in cells:  # what the script itself wrote in that process
                gave = differ[name]["here"] if name in differ else e["committed"]
                assert gave == t["p_one_sided"]
                if name in differ:
                    assert differ[name]["committed"] == e["committed"] != gave
    assert any(r["cells_that_differ_from_the_committed_artifact"] for r in ran)
    assert any(not r["cells_that_differ_from_the_committed_artifact"] for r in ran)
    kernels = {r["blas_kernel"] for r in ran}
    assert len(kernels) >= 3


def _by_fractions(y, pool, k, per_run, permutations, seed):
    """The count with every quantity a Fraction: slow, and nothing to round."""
    y = [Fraction(float(v)) for v in y]
    pools = np.unique(pool)
    idx = [np.flatnonzero(pool == p) for p in pools]
    c = list(y)
    x = [[Fraction(0)] * len(y) for _ in y]
    for i in idx:
        mean = sum(y[r] for r in i) / len(i)
        off = [(r, s) for r in i for s in i if r != s]
        level = sum(Fraction(int(k[r, s]), per_run) for r, s in off) / len(off)
        for r in i:
            c[r] = y[r] - mean
        for r, s in off:
            x[r][s] = Fraction(int(k[r, s]), per_run) - level

    def form(v):
        return sum(v[r] * x[r][s] * v[s] for i in idx for r in i for s in i)

    observed = form(c)
    rng = np.random.default_rng(seed)
    above = tied = 0
    for _ in range(permutations):
        d = list(c)
        for i in idx:
            for r, to in zip(i, rng.permutation(i), strict=True):
                d[r] = c[to]
        q = form(d)
        above += q > observed
        tied += q == observed
    return above, tied


@pytest.mark.parametrize("seed", range(4))
@pytest.mark.parametrize("kind", ["zero_one", "halves", "floats"])
def test_the_whole_number_count_is_the_count_in_fractions(seed, kind):
    rng = np.random.default_rng(seed)
    pool = np.array(["a"] * 5 + ["b"] * 6 + ["c"] * 4)
    n = len(pool)
    k = np.zeros((n, n))
    for r in range(n):
        for s in range(r + 1, n):
            if pool[r] == pool[s]:
                k[r, s] = k[s, r] = int(rng.integers(0, 4))
    if kind == "zero_one":
        y = np.array([0.0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0])[rng.permutation(n)]
    elif kind == "halves":
        y = rng.integers(0, 6, n) / 2
    else:
        y = rng.normal(size=n)
    got = kern.exact(y, pool, k, per_run=24, permutations=150, seed=seed)
    above, tied = _by_fractions(y, pool, k, 24, 150, seed)
    assert (got["above_the_observed"], got["tied_with_the_observed"]) == (above, tied)
    assert got["p_one_sided_with_every_tie_counted"] == kern._p(above + tied, 150)
    here = got["here"]
    assert here["not_tied_and_counted_on_the_wrong_side"] == 0
    # The sealed function, on this machine, is the exact count with some of the ties.
    sealed = post3.dependence(y, pool, k, per_run=24, permutations=150, seed=seed)
    assert sealed["p_one_sided"] == here["p_one_sided"]
    assert (
        got["p_one_sided_with_no_tie_counted"]
        <= sealed["p_one_sided"]
        <= got["p_one_sided_with_every_tie_counted"]
    )
    if kind == "zero_one":
        assert tied > 0, "a 0/1 outcome in small pools ties with itself often"


def test_whole_numbers_lose_nothing():
    assert kern.whole(np.array([0.5, 0.25, 3.0]), "x") == ([2, 1, 12], 4)
    values = np.random.default_rng(0).normal(size=5)
    ints, scale = kern.whole(values, "x")
    assert [Fraction(i, scale) for i in ints] == [Fraction(float(v)) for v in values]


def test_a_figure_is_pinned_only_inside_its_envelope_and_only_where_ties_allow(rec):
    artifact = json.loads((ROOT / SETASIDE).read_text())
    moved = next(c for c in rec["cells"] if c["cell"] in MOVABLE)
    fixed = next(c for c in rec["cells"] if c["cell"] not in MOVABLE)
    e = moved["envelope"]
    assert e["lowest"] < e["highest"]

    def with_cell(cell: str, value: float) -> dict:
        out = json.loads(json.dumps(artifact))
        *path, last = cell.split("/")
        kern._at(out, path)[last] = value
        return out

    for inside in (e["lowest"], e["highest"]):
        assert kern.pinned(with_cell(moved["cell"], inside), SETASIDE, rec) == artifact
    for outside in (round(e["lowest"] - 0.0001, 4), round(e["highest"] + 0.0001, 4)):
        with pytest.raises(ValueError, match="outside"):
            kern.pinned(with_cell(moved["cell"], outside), SETASIDE, rec)
    # A cell with no tie is left as the script gave it, so the comparison still fails.
    other = with_cell(fixed["cell"], round(fixed["envelope"]["committed"] + 0.0001, 4))
    assert kern.pinned(other, SETASIDE, rec) == other != artifact
    # The other file's one figure is found by the file's name.
    other = json.loads((ROOT / D145).read_text())
    assert kern.pinned(other, D145, rec) == other


def test_the_sealed_files_are_read_and_not_written():
    frozen = json.loads(FROZEN.read_text())["sha256"]
    for name in ("artifacts/study5/confirm.json", "artifacts/study5/posthoc3.json"):
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == frozen[name]
    source = (ROOT / "scripts" / "study5_dependence2_kernels.py").read_text()
    assert source.count("write_text") == 1  # the record, nothing else
    assert kern.OUT == RECORD and "artifacts" not in kern.OUT.parts


def test_the_decision_entry_quotes_the_record(rec):
    text = (ROOT / "docs" / "DECISIONS.md").read_text()
    entry = text[text.index("**D169. ") :]
    for c in rec["cells"]:
        if c["cell"] not in MOVABLE:
            continue
        e = c["envelope"]
        for figure in (
            c["tied_with_the_observed"],
            f"{e['lowest']:.4f}",
            f"{e['highest']:.4f}",
            f"{e['committed']:.4f}",
        ):
            assert str(figure) in entry, figure
    for r in rec["kernels"]["runs"]:
        for d in (r.get("cells_that_differ_from_the_committed_artifact") or {}).values():
            assert f"{d['here']:.4f}" in entry
    assert "Post hoc" in entry and "Reversal" in entry
