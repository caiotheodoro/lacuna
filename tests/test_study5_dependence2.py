"""scripts/study5_dependence2.py: the runs set aside, the order made, the session share (D159)."""

from __future__ import annotations

import hashlib
import itertools
import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study5_dependence2 as dep2  # noqa: E402
import study5_dependence2_kernels as kern  # noqa: E402
import study5_posthoc6 as post6  # noqa: E402
import study5_runs  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "robustness" / "study5-dependence-setaside.json"
D145 = ROOT / "artifacts" / "robustness" / "study5-dependence-sensitivity.json"
POST6 = ROOT / "artifacts" / "robustness" / "study5-posthoc6.json"
CONFIRM = ROOT / "artifacts" / "study5" / "confirm.json"
DOC = ROOT / "docs" / "STUDY5-DEPENDENCE-2.md"
FROZEN = ROOT / "tests" / "fixtures" / "frozen-sha256.json"


@pytest.fixture(scope="module")
def wrote(tmp_path_factory) -> tuple[dict, str]:
    """What the script writes on this machine, as it writes it."""
    d = tmp_path_factory.mktemp("dependence2")
    dep2.main(["--out", str(d / "a.json"), "--doc", str(d / "a.md")])
    return json.loads((d / "a.json").read_text()), (d / "a.md").read_text()


@pytest.fixture(scope="module")
def made(wrote) -> tuple[dict, str]:
    """The same with the two figures a BLAS kernel can move set to the committed ones,
    once each is inside the envelope its ties allow (D169): the sealed function they come
    from counts a tied permutation by the kernel's last bit. A figure outside its envelope
    fails here, and no other cell is touched."""
    out, _ = wrote
    out = kern.pinned(out, str(ARTIFACT.relative_to(ROOT)))
    return out, dep2.render(out)


def test_the_artifact_and_the_document_are_what_the_script_writes(wrote, made):
    """Cell for cell, on any kernel, but for the two figures of D169, which are held to
    their envelopes; on a kernel that gives the committed two, byte for byte."""
    (raw, raw_doc), (out, doc) = wrote, made
    assert raw_doc == dep2.render(raw)
    assert json.loads(ARTIFACT.read_text()) == out
    assert DOC.read_text() == doc
    moved = [p for p in kern._differing(raw, out)]
    assert {"/".join(p) for p in moved} <= {
        f"by_condition/{c}/did_being_set_aside_go_with_the_overlap_or_the_sessions/"
        "set_aside_against_sessions/p_one_sided"
        for c in dep2.CONDITIONS
    }
    if not moved:
        assert raw_doc == DOC.read_text()


def test_it_says_it_is_post_hoc_and_what_it_is_not(made):
    out, doc = made
    assert out["post_hoc"] is True
    assert out["note"].startswith("Post hoc") and "no registered criterion" in out["note"]
    assert "No verdict depends on it" in out["note"]
    assert "not an estimate with them in" in out["note"]
    assert any("new ties" in x for x in out["limits"])
    assert any("does not show that the set-aside was at random" in x for x in out["limits"])
    assert out["note"] in doc and all(x in doc for x in out["limits"])


def test_the_runs_are_the_plan_s_kept_and_set_aside(made):
    out, _ = made
    confirm = json.loads(CONFIRM.read_text())
    for c in dep2.CONDITIONS:
        b = out["by_condition"][c]
        kept = sum(r["condition"] == c for r in confirm["runs"])
        aside = sum(r["condition"] == c for r in confirm["runs_set_aside"])
        assert b["runs_planned"] == study5_runs.CONDITIONS[c][0] == kept + aside
        assert (b["runs_kept"], b["runs_set_aside"]) == (kept, aside)
        assert sum(b["runs_set_aside_by_pool"].values()) == aside
        w = b["did_being_set_aside_go_with_the_overlap_or_the_sessions"]
        assert sum(w["set_aside_by_quarter_of_overlap"]) == aside


def test_the_runs_kept_alone_give_the_figures_of_d133_and_d145(made):
    out, _ = made
    post = json.loads(POST6.read_text())["by_condition"]
    d145 = json.loads(D145.read_text())["by_condition"]
    for c in dep2.CONDITIONS:
        for label, name in dep2.ESTIMATORS:
            e = out["by_condition"][c]["by_estimator"][label]
            assert e["estimator"] == name
            k = e["runs_kept_only"]
            assert k["spearman_rho"] == post[c][label]["overlap_against_error"]["spearman_rho"]
            was = d145[c]["by_estimator"][label]["permuted_within_pools"]
            assert k["rho_of_ranks_within_pools"] == was["rho_of_ranks_within_pools"]


def test_the_interval_holds_the_kept_runs_rho_and_the_random_placements(made):
    out, _ = made
    for b in out["by_condition"].values():
        for e in b["by_estimator"].values():
            k, s = e["runs_kept_only"], e["set_aside_runs_put_back"]
            for key, at in (
                ("ranks_over_all_runs", "spearman_rho"),
                ("ranks_within_pools", "rho_of_ranks_within_pools"),
            ):
                i = s[key]
                assert i["rho_lowest"] < k[at] < i["rho_highest"]
                if i["rho_lowest"] <= 0 <= i["rho_highest"]:
                    assert not i["sign_fixed"] and i["largest_p_over_completions"] is None
                    assert "not fixed" in i["reading"]
                else:
                    near = "lowest" if i["rho_lowest"] > 0 else "highest"
                    far = "highest" if near == "lowest" else "lowest"
                    assert i["sign_fixed"]
                    assert i["largest_p_over_completions"] == i[f"p_two_sided_at_the_{near}"]
                    assert i[f"p_two_sided_at_the_{far}"] <= i["largest_p_over_completions"]
                    assert ("below 0.05 whatever" in i["reading"]) == (
                        i["largest_p_over_completions"] < dep2.ALPHA
                    )
            r, i = s["errors_placed_at_random"], s["ranks_over_all_runs"]
            assert i["rho_lowest"] <= r["rho_2.5_percent"] <= r["rho_median"]
            assert r["rho_median"] <= r["rho_97.5_percent"] <= i["rho_highest"]
    # The registered estimate's rho was near zero on the runs kept: no bound makes it more.
    for c in dep2.CONDITIONS:
        s = out["by_condition"][c]["by_estimator"]["registered"]["set_aside_runs_put_back"]
        assert not s["ranks_over_all_runs"]["sign_fixed"]


def _every_placement(x_kept, y_kept, x_new):
    """Spearman's rho at every way to put the new outcomes among the kept ones, untied."""
    values = sorted(set(y_kept))
    dense = {v: i + 1.0 for i, v in enumerate(values)}
    m = len(x_new)
    slots = [g + (j + 1) / (m + 1) for g in range(len(values) + 1) for j in range(m)]
    x = list(x_kept) + list(x_new)
    yk = [dense[v] for v in y_kept]
    return [post6.spearman(x, yk + list(ys)) for ys in itertools.permutations(slots, m)]


@pytest.mark.parametrize("seed", range(6))
def test_the_dynamic_programme_finds_what_trying_every_placement_finds(seed):
    rng = np.random.default_rng(seed)
    x_kept = [float(v) for v in rng.integers(0, 6, 6)]  # ties in x
    y_kept = [float(v) for v in rng.integers(0, 5, 6)]  # ties in the kept outcomes
    x_new = [float(v) for v in rng.integers(0, 6, 3)]
    if len(set(x_kept + x_new)) == 1 or len(set(y_kept)) == 1:
        y_kept[0] += 10.0
        x_kept[0] += 10.0
    every = _every_placement(x_kept, y_kept, x_new)
    for up, want in ((True, max(every)), (False, min(every))):
        yk, yn = dep2.complete(x_kept, y_kept, x_new, up)
        assert len(set(yn)) == len(yn) and not set(yn) & set(yk)
        # the kept outcomes keep their order and their ties
        assert post6._ranks(yk) == post6._ranks(y_kept)
        assert post6.spearman(x_kept + x_new, yk + yn) == pytest.approx(want, abs=1e-12)


def test_the_merge_refuses_weights_out_of_order_and_places_none_as_none():
    with pytest.raises(ValueError):
        dep2.best_merge([1.0], [1], [2.0, 1.0])
    total, order = dep2.best_merge([3.0, 1.0], [1, 2], [])
    assert order == [-1, -1] and total == pytest.approx(3.0 * 1 + 1.0 * 2.5)


def test_completions_within_pools_are_made_pool_by_pool():
    rows = []
    for pool, shift in (("a", 0.0), ("b", 100.0)):
        for i in range(5):
            rows.append({"kept": i != 2, "pool": pool, "overlap": shift + i})
    errors = [-(r["overlap"]) for r in rows if r["kept"]]
    x, y, pool = dep2.completed(rows, errors, up=False, within=True)
    assert dep2.dep.within_pool_rho(x, y, pool) == pytest.approx(-1.0)
    x, y, pool = dep2.completed(rows, errors, up=True, within=True)
    assert -1.0 < dep2.dep.within_pool_rho(x, y, pool) < 0


def test_blocks_are_consecutive_and_near_equal():
    place = np.array([30, 10, 20, 50, 40, 60, 70])
    label = dep2.blocks_of(place, 3)
    assert [int(v) for v in label[np.argsort(place)]] == [0, 0, 0, 1, 1, 2, 2]


def test_the_order_made_is_read_within_blocks(made):
    out, _ = made
    assert out["blocks"] == list(dep2.BLOCKS)
    for b in out["by_condition"].values():
        d = b["order_made"]
        assert set(d["overlap_against_order_made"]) == {"rho", "p_two_sided", "seed"}
        for e in d["by_estimator"].values():
            by = e["permuted_within_blocks_of_consecutive_runs"]
            assert [int(k) for k in by] == out["blocks"]
            assert all(c["smallest_block"] >= 2 for c in by.values())
            ps = [c["p_two_sided"] for c in by.values()]
            ps.append(e["permuted_within_pool_and_quarter_of_the_sequence"]["p_two_sided"])
            assert e["largest_p_over_the_blockings"] == max(ps)


def test_where_the_session_share_sits_on_the_grid(made):
    assert "above 1" in dep2.on_the_grid(1.2, 2.0)
    assert "past the grid's end" in dep2.on_the_grid(0.4, 1.2)
    assert "or below it" in dep2.on_the_grid(-0.1, 0.2)
    out, doc = made
    for b in out["by_condition"].values():
        for e in b["by_estimator"].values():
            f = e["session_share_of_the_error"]
            assert f["against_d145_s_grid"] == dep2.on_the_grid(f["rho_s"], f["rho_s_upper_95"])
            assert f["rho_s"] <= f["rho_s_upper_95"]
    assert "no adjustment for there being four" in doc


def test_a_run_neither_kept_nor_set_aside_is_refused():
    confirm = json.loads(CONFIRM.read_text())
    less = {**confirm, "runs_set_aside": confirm["runs_set_aside"][:-1]}
    with pytest.raises(SystemExit):
        dep2.planned_rows(less, confirm["runs_set_aside"][-1]["condition"])


def test_the_sealed_files_and_the_earlier_artifacts_are_read_and_not_written():
    frozen = json.loads(FROZEN.read_text())["sha256"]
    for name in ("artifacts/study5/confirm.json", "artifacts/study5/posthoc3.json"):
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == frozen[name]
    source = (ROOT / "scripts" / "study5_dependence2.py").read_text()
    assert source.count("write_text") == 2  # the artifact and the document, nothing else
    out = str(dep2.OUT.relative_to(ROOT))
    assert "artifacts/study5/" not in out and dep2.OUT not in (D145, POST6)
    assert dep2.DOC.name != "STUDY5-DEPENDENCE.md"


def test_the_decision_entry_quotes_the_artifact(made):
    out, _ = made
    text = (ROOT / "docs" / "DECISIONS.md").read_text()
    entry = text[text.index("**D159. ") :]
    for b in out["by_condition"].values():
        w = b["did_being_set_aside_go_with_the_overlap_or_the_sessions"]
        figures = [
            b["runs_set_aside"],
            dep2._p(w["set_aside_against_overlap"]["p_two_sided"]),
            dep2._p(w["set_aside_against_sessions"]["p_one_sided"]),
        ]
        e = b["by_estimator"]["without_the_end_state"]
        s = e["set_aside_runs_put_back"]
        for key in ("ranks_over_all_runs", "ranks_within_pools"):
            i = s[key]
            assert i["sign_fixed"] and i["largest_p_over_completions"] < dep2.ALPHA
            figures += [i["rho_lowest"], i["rho_highest"]]
            figures.append(dep2._p(i["largest_p_over_completions"]))
        d = b["order_made"]["by_estimator"]["without_the_end_state"]
        figures.append(dep2._p(d["largest_p_over_the_blockings"]))
        f = e["session_share_of_the_error"]
        figures += [f["rho_s"], f["rho_s_upper_95"], dep2._p(f["p_one_sided"])]
        for figure in figures:
            assert str(figure) in entry, figure
    assert "Post hoc" in entry and "Reversal" in entry
