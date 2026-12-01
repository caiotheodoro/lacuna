"""scripts/study5_dependence.py: what shared sessions do to posthoc6's p-values (D145)."""

from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study5_dependence as dep  # noqa: E402
import study5_dependence2_kernels as kern  # noqa: E402
import study5_posthoc6 as post6  # noqa: E402
import study5_runs  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "robustness" / "study5-dependence-sensitivity.json"
POST6 = ROOT / "artifacts" / "robustness" / "study5-posthoc6.json"
CONFIRM = ROOT / "artifacts" / "study5" / "confirm.json"
DOC = ROOT / "docs" / "STUDY5-DEPENDENCE.md"
FROZEN = ROOT / "tests" / "fixtures" / "frozen-sha256.json"


@pytest.fixture(scope="module")
def wrote(tmp_path_factory) -> tuple[dict, str]:
    """What the script writes on this machine, as it writes it."""
    d = tmp_path_factory.mktemp("dependence")
    dep.main(["--out", str(d / "a.json"), "--doc", str(d / "a.md")])
    return json.loads((d / "a.json").read_text()), (d / "a.md").read_text()


@pytest.fixture(scope="module")
def made(wrote) -> tuple[dict, str]:
    """The same with the one figure a BLAS kernel can move set to the committed one, once
    it is inside the envelope its one tie allows (D169). No kernel tried has moved it; the
    sealed function it comes from counts a tied permutation by the kernel's last bit. A
    figure outside the envelope fails here, and no other cell is touched."""
    out, _ = wrote
    out = kern.pinned(out, str(ARTIFACT.relative_to(ROOT)))
    return out, dep.render(out)


def test_the_artifact_and_the_document_are_what_the_script_writes(wrote, made):
    (raw, raw_doc), (out, doc) = wrote, made
    assert raw_doc == dep.render(raw)
    assert json.loads(ARTIFACT.read_text()) == out
    assert DOC.read_text() == doc
    moved = kern._differing(raw, out)
    assert {"/".join(p) for p in moved} <= {
        "by_condition/s2/is_the_overlap_drawn_apart_from_the_sessions/"
        "session_dependence_of_the_overlap_itself/p_one_sided"
    }
    if not moved:
        assert raw_doc == DOC.read_text()


def test_it_says_it_is_post_hoc_and_what_it_rests_on(made):
    out, doc = made
    assert out["post_hoc"] is True
    assert out["note"].startswith("Post hoc") and "no registered criterion" in out["note"]
    assert "No verdict depends on it" in out["note"]
    assert "none is over a subset" in out["note"]
    assert any("set aside" in x for x in out["limits"])
    assert any("additive session model" in x for x in out["limits"])
    assert out["note"] in doc and all(x in doc for x in out["limits"])


def test_the_p_values_it_examines_are_posthoc6_s(made):
    out, _ = made
    post = json.loads(POST6.read_text())
    for c in dep.CONDITIONS:
        for label, name in dep.ESTIMATORS:
            was = post["by_condition"][c][label]["overlap_against_error"]
            now = out["by_condition"][c]["by_estimator"][label]
            assert now["estimator"] == name
            for key in ("spearman_rho", "p_two_sided", "permutations", "seed"):
                assert now["runs_taken_as_independent"][key] == was[key]


def test_the_rows_are_the_sealed_runs_and_no_subset_of_them(made):
    out, _ = made
    confirm = json.loads(CONFIRM.read_text())
    for c in dep.CONDITIONS:
        n = sum(r["condition"] == c for r in confirm["runs"])
        b = out["by_condition"][c]
        assert b["runs"] == n == sum(b["runs_by_pool"].values())
        assert b["runs_planned"] == study5_runs.CONDITIONS[c][0]
        assert b["runs_planned_and_not_in_the_rows"] == b["runs_planned"] - n


def test_the_grid_runs_from_no_session_term_to_nothing_else(made):
    out, _ = made
    assert out["rho_s_grid"][0] == 0 and out["rho_s_grid"][-1] == 1
    for b in out["by_condition"].values():
        for e in b["by_estimator"].values():
            sim = e["session_model_with_the_overlaps_as_they_are"]["simulated"]
            assert set(sim) == set(dep.FAMILIES)
            for fam in sim.values():
                assert [float(k) for k in fam] == out["rho_s_grid"]
            ps = [c["p_two_sided"] for fam in sim.values() for c in fam.values()]
            assert len(ps) == out["p_values_simulated_for_each_estimate"]
            assert e["session_model_with_the_overlaps_as_they_are"][
                "largest_p_over_the_grid_and_both_families"
            ] == max(ps)


def test_the_worst_arrangement_s_p_rises_with_the_session_share(made):
    out, _ = made
    for b in out["by_condition"].values():
        assert b["largest_alignment_any_overlap_could_have"] >= 0 >= b["mean_alignment"]
        for e in b["by_estimator"].values():
            w = e["worst_arrangement_of_the_overlap"]
            ps = [w["by_rho_s"][f"{r:.1f}"]["p_two_sided_normal"] for r in out["rho_s_grid"]]
            assert ps == sorted(ps)
            assert w["p_at_rho_s_1"] == ps[-1]
            drawn = [w["by_rho_s"][f"{r:.1f}"] for r in out["rho_s_grid"]]
            assert w["largest_p_in_the_draws_over_the_grid"] == max(
                c["p_two_sided_in_the_draws"] for c in drawn
            )
            assert drawn[0]["variance_inflation"] == 1
            assert abs(drawn[0]["variance_inflation_in_the_draws"] - 1) < 0.1
            at = w["rho_s_at_which_p_reaches_0.05"]
            if "every" in w["reading"]:
                assert at is None and ps[-1] < dep.ALPHA
            elif "independence included" in w["reading"]:
                assert at is None and ps[0] >= dep.ALPHA
            else:
                assert 0 <= at <= 1 and ps[0] < dep.ALPHA <= ps[-1]


def test_ranks_within_pools_ignore_a_pool_s_level():
    pool = np.array(["a"] * 4 + ["b"] * 4)
    x = np.array([1.0, 2, 3, 4, 1, 2, 3, 4])
    y = np.array([1.0, 2, 3, 4, 101, 102, 103, 104])
    assert dep.within_pool_rho(x, y, pool) == pytest.approx(1.0)
    assert dep.within_pool_rho(x, -y, pool) == pytest.approx(-1.0)
    # a level that differs by pool and nothing else: overall Spearman is not zero, this is
    xs = np.array([1.0, 2, 3, 4, 11, 12, 13, 14])
    ys = np.array([2.0, 1, 4, 3, 13, 14, 11, 12])
    assert post6.spearman(list(xs), list(ys)) > 0.5
    assert abs(dep.within_pool_rho(xs, ys, pool)) < 1e-12
    got = dep.stratified_permutation(x, y, pool, seed=1)
    assert got == dep.stratified_permutation(x, y, pool, seed=1)
    assert got["rho_of_ranks_within_pools"] == 1 and 0 < got["p_two_sided"] <= 1


def test_the_normal_p_value():
    assert dep.normal_p_two_sided(dep.Z_TWO_SIDED_95) == pytest.approx(0.05, abs=1e-9)
    assert dep.normal_p_two_sided(0) == 1


def _toy(rng: np.random.Generator, runs: int = 40, sessions: int = 12, per_run: int = 4):
    m = np.zeros((runs, sessions))
    for i in range(runs):
        m[i, rng.choice(sessions, per_run, replace=False)] = 1.0
    w = m @ m.T / per_run
    np.fill_diagonal(w, 0.0)
    return m, w


def test_the_alignments_are_the_eigenvalues_of_the_centred_shared_weights():
    rng = np.random.default_rng(3)
    _, w = _toy(rng)
    pool = np.array(["a"] * 40)
    g_max, g_mean = dep.alignments(w, pool)
    c = np.eye(40) - 1 / 40
    eig = np.linalg.eigvalsh(c @ w @ c)
    assert g_max == pytest.approx(eig[-1]) and g_mean == pytest.approx(eig.sum() / 39)
    for _ in range(200):  # no centred scores do worse than the bound
        a = rng.standard_normal(40)
        a -= a.mean()
        assert dep.alignment(a, w) <= g_max + 1e-9
    assert dep.inflation(0.0, g_max, g_mean) == 1
    assert dep.inflation(1.0, g_max, g_mean) == pytest.approx((1 + g_max) / (1 + g_mean))


def test_the_inflation_formula_is_what_the_model_gives_at_the_worst_arrangement():
    """Outcomes drawn under the session model, scores set to the worst direction: the
    variance of the correlation is the formula's, and it is well above independence."""
    rng = np.random.default_rng(5)
    per_run = 4
    m, w = _toy(rng, per_run=per_run)
    n = len(m)
    c = np.eye(n) - 1 / n
    vals, vecs = np.linalg.eigh(c @ w @ c)
    a = vecs[:, -1]
    g_max, g_mean = dep.alignments(w, np.array(["a"] * n))
    for rho_s in (0.0, 0.5, 1.0):
        y = rng.standard_normal((40_000, m.shape[1])) @ m.T * math.sqrt(rho_s / per_run)
        y += rng.standard_normal((40_000, n)) * math.sqrt(1 - rho_s)
        y -= y.mean(axis=1, keepdims=True)
        r = y @ a / np.sqrt((y**2).sum(axis=1) * float(a @ a))
        want = dep.inflation(rho_s, g_max, g_mean)
        # a ratio of expectations: exact with no session term, and with one it sits
        # at or above the draws by a margin that the artifact reports beside it
        got = r.var() * (n - 1)
        assert got == pytest.approx(want, rel=0.03 if rho_s == 0 else 0.2)
        assert got <= want * 1.03
    assert dep.inflation(1.0, g_max, g_mean) > 2


def test_the_worst_scores_have_the_largest_alignment_and_their_null_is_wider():
    rng = np.random.default_rng(9)
    per_run = dep.PER_RUN
    m = np.zeros((60, 72))
    for i in range(60):
        m[i, rng.choice(36, per_run, replace=False) + (36 if i >= 30 else 0)] = 1.0
    pool = np.array(["a"] * 30 + ["b"] * 30)
    w = dep.shared_weight(m)
    a = dep.worst_scores(w, pool)
    g_max, _ = dep.alignments(w, pool)
    assert dep.alignment(a, w) == pytest.approx(g_max)
    for p in ("a", "b"):
        assert abs(a[pool == p].sum()) < 1e-9
    none = dep.worst_null(a, pool, m, 0.0, seed=1, draws=4000)
    full = dep.worst_null(a, pool, m, 1.0, seed=1, draws=4000)
    assert (none == np.sort(none)).all() and (none >= 0).all()
    assert (none**2).mean() * 58 == pytest.approx(1.0, abs=0.1)
    assert (full**2).mean() > 1.3 * (none**2).mean()
    assert (full == dep.worst_null(a, pool, m, 1.0, seed=1, draws=4000)).all()


def test_the_simulated_null_at_no_session_term_is_the_permutation_s():
    rng = np.random.default_rng(7)
    m, _ = _toy(rng)
    pool = np.array(["a"] * 20 + ["b"] * 20)
    x, y = rng.standard_normal(40), rng.standard_normal(40)
    got = dep.simulated_null(x, y, pool, m, 0.0, "normal", seed=11, draws=20_000)
    assert got == dep.simulated_null(x, y, pool, m, 0.0, "normal", seed=11, draws=20_000)
    assert got["variance_against_independent_runs"] == pytest.approx(1.0, abs=0.05)
    assert 0 < got["p_two_sided"] <= 1
    with pytest.raises(ValueError):
        dep.simulated_null(x, y, pool, m, 0.0, "cauchy", seed=11, draws=10)


def test_a_record_that_is_not_the_planned_run_is_refused():
    confirm = json.loads(CONFIRM.read_text())
    run = next(r for r in confirm["runs"] if r["condition"] == "s2")
    bad = {"runs": [{**run, "pool": "ds" if run["pool"] != "ds" else "glm"}]}
    with pytest.raises(SystemExit):
        dep.rows(bad, "s2")


def test_the_sealed_files_are_read_and_not_written():
    frozen = json.loads(FROZEN.read_text())["sha256"]
    for name in ("artifacts/study5/confirm.json", "artifacts/study5/posthoc3.json"):
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == frozen[name]
    source = (ROOT / "scripts" / "study5_dependence.py").read_text()
    assert source.count("write_text") == 2  # the artifact and the document, nothing else
    assert "artifacts/study5/" not in str(dep.OUT.relative_to(ROOT))


def test_the_decision_entry_quotes_the_artifact(made):
    out, _ = made
    text = (ROOT / "docs" / "DECISIONS.md").read_text()
    entry = text[text.index("**D145. ") :]
    s1, s2 = out["by_condition"]["s1"], out["by_condition"]["s2"]
    alone = "without_the_end_state"
    for b in (s1, s2):
        e = b["by_estimator"][alone]
        w = e["worst_arrangement_of_the_overlap"]
        s = e["session_model_with_the_overlaps_as_they_are"]
        chk = b["is_the_overlap_drawn_apart_from_the_sessions"]
        for figure in (
            e["permuted_within_pools"]["rho_of_ranks_within_pools"],
            w["largest_alignment"],
            w["by_rho_s"]["1.0"]["variance_inflation"],
            s["variance_against_independent_runs_least"],
            s["variance_against_independent_runs_most"],
            b["mean_alignment"],
            chk["session_dependence_of_the_overlap_itself"]["rho"],
            chk["session_dependence_of_the_overlap_itself"]["p_one_sided"],
        ):
            assert str(figure) in entry, figure
        assert "every" in w["reading"]
        assert str(w["by_rho_s"]["1.0"]["variance_inflation_in_the_draws"]) in entry
        assert dep._p(w["largest_p_in_the_draws_over_the_grid"]) in entry
    assert (
        dep._p(s2["by_estimator"][alone]["worst_arrangement_of_the_overlap"]["p_at_rho_s_1"])
        in entry
    )
    assert "Post hoc" in entry and "Reversal" in entry
