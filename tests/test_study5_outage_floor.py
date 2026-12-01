"""scripts/study5_outage_floor.py: two floors that know the rig, beside the registered
estimate. Post hoc (D141). The artifact and its document are what the script writes, the
registered figures in it are the registered ones, and the comparators never see the pool
they predict.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study5_lib as lib  # noqa: E402
import study5_outage_floor as post  # noqa: E402

CONFIRM = ROOT / "artifacts" / "study5" / "confirm.json"


@pytest.fixture(scope="module")
def confirm() -> dict:
    return json.loads(CONFIRM.read_text())


@pytest.fixture(scope="module")
def made() -> dict:
    return json.loads(post.OUT.read_text())


def _run(pool, actions, union, outage):
    return {"pool": pool, "actions": actions, "union_count": union, post.OUTAGE: outage}


def _toy(slope=2.0, intercept=1.0):
    """Hidden count exactly `slope * outage + intercept`, three pools of four runs."""
    runs = []
    for j, pool in enumerate(("a", "b", "c")):
        for i in range(4):
            outage = 10.0 + 3 * i + j
            runs.append(_run(pool, 100 + int(slope * outage + intercept), 100, outage))
    return runs


# --- the comparators -----------------------------------------------------------------


def test_a_line_is_recovered_and_its_interval_is_then_a_point():
    c = post.columns(_toy())
    ests, fits = post.comparator_estimates(c, "outage_fit")
    assert all(abs(e["error"]) < 1e-9 and e["covers"] for e in ests)
    assert all(
        f["slope_actions_per_s"] == 2.0 and f["intercept_actions"] == 1.0 for f in fits.values()
    )
    assert all(f["interval_half_width"] < 1e-6 for f in fits.values())


def test_the_constant_is_the_median_of_the_other_pools_and_reads_no_outage():
    runs = _toy()
    c = post.columns(runs)
    fit = post.leave_one_pool_out(c, "pool_constant")
    others = [r["actions"] - r["union_count"] for r in runs if r["pool"] != "a"]
    assert fit["fits"]["a"]["slope_actions_per_s"] == 0.0
    assert fit["fits"]["a"]["intercept_actions"] == float(np.median(others))
    assert set(fit["pred"][c["pool"] == "a"]) == {float(np.median(others))}


def test_a_pool_is_predicted_without_its_own_runs():
    """Changing the truth of pool a moves the predictions for b and c and not for a."""
    runs = _toy()
    base = post.leave_one_pool_out(post.columns(runs), "outage_fit")
    moved = [dict(r, actions=r["actions"] + 50) if r["pool"] == "a" else r for r in runs]
    after = post.leave_one_pool_out(post.columns(moved), "outage_fit")
    a = post.columns(runs)["pool"] == "a"
    assert np.array_equal(base["pred"][a], after["pred"][a])
    assert np.array_equal(base["half"][a], after["half"][a])
    assert not np.allclose(base["pred"][~a], after["pred"][~a])
    assert base["fits"]["a"]["fitted_on_runs"] == 8 and base["fits"]["a"]["predicted_runs"] == 4


def test_one_pool_alone_is_refused_and_so_is_an_unknown_comparator():
    c = post.columns([r for r in _toy() if r["pool"] == "a"])
    with pytest.raises(ValueError, match="second pool"):
        post.leave_one_pool_out(c, "outage_fit")
    with pytest.raises(ValueError, match="unknown comparator"):
        post.leave_one_pool_out(post.columns(_toy()), "oracle")


def test_paired_counts_closer_and_discordant_runs():
    def e(err, covers):
        return {
            "point": 100 + err,
            "lo": 0,
            "hi": 0,
            "covers": covers,
            "bounded": True,
            "error": err,
        }

    p = [e(1.0, True), e(-3.0, True), e(2.0, False), e(0.5, True)]
    o = [e(2.0, True), e(1.0, False), e(2.0, True), e(-4.0, False)]
    d = post.paired(p, o)
    a = d["abs_error"]
    assert (a["primary_closer"], a["other_closer"], a["ties"]) == (2, 1, 1)
    assert a["sign_test_p"] == 1.0
    cv = d["coverage"]
    assert (cv["both_cover"], cv["only_primary_covers"], cv["only_other_covers"]) == (1, 2, 1)
    assert cv["neither_covers"] == 0
    assert post.two_sided_half(0, 5) == pytest.approx(2 / 32) and post.two_sided_half(0, 0) == 1.0


# --- the artifact ---------------------------------------------------------------------


def test_the_artifact_is_what_the_script_gives(made, confirm):
    assert made == json.loads(json.dumps(post.summarise(confirm)))
    assert post.main(["--check"]) == 0


def test_the_document_is_what_the_script_writes(made):
    assert post.DOC.read_text() == post.render(made)


def test_a_stale_artifact_fails_the_check(tmp_path, made):
    out, doc = tmp_path / "o.json", tmp_path / "d.md"
    assert post.main(["--check", "--out", str(out), "--doc", str(doc)]) == 1  # absent
    assert post.main(["--out", str(out), "--doc", str(doc)]) == 0
    assert post.main(["--check", "--out", str(out), "--doc", str(doc)]) == 0
    edited = json.loads(out.read_text())
    edited["by_condition"]["s1"]["methods"]["outage_fit"]["covered"] += 1
    out.write_text(json.dumps(edited, indent=1) + "\n")
    assert post.main(["--check", "--out", str(out), "--doc", str(doc)]) == 1


def test_it_says_it_is_post_hoc_what_it_read_and_what_the_comparators_know(made):
    assert made["status"] == "post hoc" and "D141" in made["note"]
    assert made["reads"] == "artifacts/study5/confirm.json" and made["random_draws"] == 0
    doc = post.DOC.read_text()
    assert "post hoc" in doc.splitlines()[0] and "Every table here is post hoc" in doc
    for text in (made["what_the_comparators_know"], made["independence"]):
        assert text in doc
    assert "Neither is a method an auditor could run" in made["what_the_comparators_know"]


def test_the_registered_rows_are_the_registered_figures(made, confirm):
    """`ll_sa_hom` and the floors are copied through, not recomputed into something else."""
    for cond in post.STRESSED:
        reg = confirm["by_condition"][cond]["estimators"]
        for name in (post.PRIMARY, *lib.FLOORS):
            m = made["by_condition"][cond]["methods"][name]
            assert (m["covered"], m["runs"]) == (reg[name]["covered"], reg[name]["runs"])
            assert m["wilson"][0] == pytest.approx(reg[name]["wilson_lo"], abs=1e-4)
            assert m["median_abs_error"] == pytest.approx(reg[name]["median_abs_error"], abs=1e-3)
            assert m["mean_error"] == pytest.approx(reg[name]["mean_error"], abs=1e-3)


def test_the_floors_and_both_comparators_are_in_every_table(made):
    for block in made["by_condition"].values():
        assert set(block["methods"]) == {post.PRIMARY, *post.COMPARATORS, *lib.FLOORS}
        assert set(block["paired_against_primary"]) == {*post.COMPARATORS, *lib.FLOORS}
        for name, d in block["paired_against_primary"].items():
            a, cv = d["abs_error"], d["coverage"]
            assert a["primary_closer"] + a["other_closer"] + a["ties"] == block["runs"], name
            assert sum(v for k, v in cv.items() if k != "mcnemar_p") == block["runs"], name
        assert sum(block["runs_by_pool"].values()) == block["runs"]


def test_the_pairing_with_union_count_matches_the_registered_pairing(made, confirm):
    reg = confirm["by_condition"]["s1"]["paired"][post.PRIMARY]["union_count"]
    a = made["by_condition"]["s1"]["paired_against_primary"]["union_count"]["abs_error"]
    assert (a["primary_closer"], a["ties"]) == (reg["wins"], reg["ties"])


def test_the_outage_line_from_scratch(made, confirm):
    """An independent recomputation with numpy.polyfit, not the script's own solver."""
    runs = [r for r in confirm["runs"] if r["condition"] == "s1"]
    pools = np.array([r["pool"] for r in runs])
    x = np.array([r[post.OUTAGE] for r in runs])
    y = np.array([r["actions"] - r["union_count"] for r in runs], dtype=float)
    err, covered = np.zeros(len(runs)), 0
    for pool in set(pools.tolist()):
        test = pools == pool
        slope, intercept = np.polyfit(x[~test], y[~test], 1)
        q = np.quantile(np.abs(slope * x[~test] + intercept - y[~test]), 0.95)
        err[test] = np.abs(slope * x[test] + intercept - y[test])
        covered += int((err[test] <= q).sum())
    m = made["by_condition"]["s1"]["methods"]["outage_fit"]
    assert m["median_abs_error"] == pytest.approx(float(np.median(err)), abs=1e-4)
    assert m["covered"] == covered
    primary = np.array([abs(r["estimates"][post.PRIMARY]["error"]) for r in runs])
    a = made["by_condition"]["s1"]["paired_against_primary"]["outage_fit"]["abs_error"]
    assert a["other_closer"] == int((err < primary).sum())


def test_the_script_writes_two_files_and_no_sealed_one(tmp_path):
    def state():
        status = subprocess.run(
            ["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout
        sealed = sorted((ROOT / "artifacts" / "study5").glob("*.json"))
        return status, [hashlib.sha256(p.read_bytes()).hexdigest() for p in sealed]

    before = state()
    out, doc = tmp_path / "o.json", tmp_path / "d.md"
    assert post.main(["--out", str(out), "--doc", str(doc)]) == 0
    assert state() == before
    assert doc.read_text().startswith("# Study 5")
