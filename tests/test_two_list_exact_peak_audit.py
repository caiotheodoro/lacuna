"""scripts/two_list_exact_peak_audit.py: D183's listing against the library's top (D233)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import two_list_exact_coverage as base  # noqa: E402
import two_list_exact_peak_audit as pa  # noqa: E402

from lacuna import floor  # noqa: E402
from lacuna.estimators import loglinear  # noqa: E402


@pytest.fixture(scope="module")
def art() -> dict:
    return json.loads(pa.OUT.read_text())


@pytest.fixture(scope="module")
def listed() -> dict:
    return json.loads(pa.LISTED.read_text())


def test_the_quick_check_passes_on_the_committed_artifact_and_page(art):
    assert pa.cheap_check(art) == []


def test_the_page_is_the_artifacts_and_says_post_hoc(art):
    text = pa.PAGE.read_text()
    assert text == pa.page(art)
    assert "Post hoc (D233)" in text and "no verdict depends on it" in text
    assert "## What this does not show" in text


def test_nothing_of_d183_or_sealed_is_an_output():
    outs = {p.relative_to(ROOT).as_posix() for p in (pa.OUT, pa.PAGE)}
    assert not outs & {
        base.OUT.relative_to(ROOT).as_posix(),
        base.PAGE.relative_to(ROOT).as_posix(),
    }
    assert not any(o.startswith(("artifacts/study5/", "rig/")) for o in outs)


def test_every_world_d183_lists_but_the_span_is_audited_and_the_listed_figure_is_d183s(art, listed):
    worlds = pa._worlds(listed)
    rows = [*art["study5"], *art["sim_anchor"], *art["curve"]["rows"], *art["grid"]["rows"]]
    assert len(rows) == len(worlds) == art["totals"]["worlds"]
    assert len(art["curve"]["rows"]) == len(listed["curve"]["rows"])
    assert len(art["grid"]["rows"]) == len(listed["grid"]["rows"])
    for part in ("curve", "grid"):
        for mine, theirs in zip(art[part]["rows"], listed[part]["rows"], strict=True):
            assert (mine["n"], mine["p_logs"], mine["p_state"]) == (
                theirs["n"], theirs["p_logs"], theirs["p_state"]
            )  # fmt: skip
            for e in pa.ESTIMATORS:
                assert mine[e]["listed_coverage"] == theirs[e]["coverage"]
        for e in pa.ESTIMATORS:
            was, now = listed[part]["summary"][e], art[part]["summary"][e]["listed"]
            assert {k: was[k] for k in now} == now


def test_a_table_only_moves_out_and_the_library_agrees_wherever_it_was_asked(art):
    t = art["totals"]
    assert t["figures_the_library_puts_higher"] == 0
    assert t["verdicts_where_the_library_and_the_closed_form_differ"] == 0
    assert t["verdicts_asked_of_the_library"] > 0
    assert t["largest_mass_not_sent_to_the_library"] < 1e-7
    for r in [*art["curve"]["rows"], *art["grid"]["rows"]]:
        for e in pa.ESTIMATORS:
            v = r[e]
            assert v["coverage"] <= v["listed_coverage"]
            assert v["coverage"] == pytest.approx(v["listed_coverage"] - v["moved_mass"], abs=2e-6)


def test_the_four_tables_d222_named_are_found_and_the_library_says_what_the_audit_says():
    """Not through the artifact: the count D222 took, table by table, and the library."""
    n_true = 30
    mv = pa.moved_tables(n_true, 1.0, base.Lookup(loglinear.CAP_RATIO * n_true + 3))
    found = sorted(zip(mv["a"].tolist(), mv["b"].tolist(), mv["m"].tolist(), strict=True))
    assert found == [(2, 25, 3), (7, 12, 1), (12, 7, 1), (25, 2, 3)]
    for a, b, m in found:
        covered, _below, _open = base._library("anchor_g1", a, b, m, n_true, 1.0)
        assert not covered
        # and D183's own verdict on the table is "covers"
        _, _, _, out = base.verdicts(n_true, m, 1.0, base.Lookup(loglinear.CAP_RATIO * n_true + 3))
        assert bool(out["anchor_g1"][0][a, b]) and not bool(out["anchor_g1"][2][a, b])


def test_the_climb_finds_the_top_an_exhaustive_search_finds():
    n_true, m = 30, 1
    look = base.Lookup(loglinear.CAP_RATIO * n_true + 3)
    mv = pa.moved_tables(n_true, 1.0, look)
    for a, b, mm, top in zip(mv["a"], mv["b"], mv["m"], mv["top"], strict=True):
        if mm != m:
            continue
        n, na, nb = a + b + m, a + m, b + m
        x = np.arange(n, loglinear.CAP_RATIO * n + 1)
        ll = look.lg[x] - look.lg[x - n] + look.xlx[x - na] + look.xlx[x - nb] - 2 * look.xlx[x]
        assert int(x[np.argmax(ll)]) == int(top)


def test_the_floor_is_beside_every_row_and_read_by_the_rule(art):
    rows = [*art["study5"], *art["sim_anchor"], *art["curve"]["rows"], *art["grid"]["rows"]]
    for r in rows:
        assert all(name in r for name in floor.FLOOR)
        assert r["union_bound"]["coverage"] == 1.0
        for e, verdict in r["against_union_bound"].items():
            want = floor.against_union_bound(r[e], r["union_bound"], art["nominal"])
            assert verdict == want
    assert art["totals"]["union_bound_lowest_coverage"] == 1.0


def test_no_count_of_d183_the_readme_prints_changes_and_its_lowest_figure_does(art):
    """What the README's item says, held to the artifact."""
    for part in ("curve", "grid"):
        for e in pa.ESTIMATORS:
            s = art[part]["summary"][e]
            for k in ("below_nominal", "below_the_bar", "min_at"):
                assert s["listed"][k] == s["corrected"][k], (part, e, k)
            assert s["corrected"]["more_mass_below_than_above"] == s["cells"]
    g = art["grid"]["summary"]["anchor_g1"]
    assert round(g["corrected"]["min"], 4) < round(g["listed"]["min"], 4)
    c = art["curve"]["summary"]["anchor_g1"]
    assert c["cells_moved_at_four_places"] == 0 and c["cells_moved_at_six_places"] > 0
    assert art["totals"]["figures_moved_at_four_places"] > 0
    # study 5's own world and the simulator's scenarios do not move at the places printed
    for r in [*art["study5"], *art["sim_anchor"]]:
        for e in pa.ESTIMATORS:
            if e in r:
                assert r[e]["coverage"] == r[e]["listed_coverage"]
