"""The floor on the canary arm's own draws (docs/DECISIONS.md D167).

`scripts/floor_rows_canary.py` runs the cheaper-checks battery's own `one_rep` and keeps
`trust_trace`, `union_count` and `union_bound` of the table each canary variant's
`ll_bic@canary_world` was fitted on. These tests hold what makes those rows the battery's
draws: the fit moves no random number, a cell that is not the stored draw is refused, and
the stored files still agree with the artifacts they shadow. They also hold the finding
that came with it: the battery kept one `ll_bic@canary_world` block per cell, the last
variant's. The battery is not run in full here; two replicates of one cell are.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest

from lacuna.floor import FLOOR

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def _script(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def frc():
    return _script("floor_rows_canary")


@pytest.fixture(scope="module")
def docs(frc):
    return {w: json.loads((frc.OUT / Path(rel).name).read_text()) for w, rel in frc.SOURCES.items()}


def _variants(doc):
    for name, cell in doc["rows"].items():
        for lk, got in cell["linkage"].items():
            for v, row in got.items():
                yield name, lk, v, row


def test_the_stored_files_are_whole_and_agree_with_their_sources(frc, docs):
    assert frc.check() == []
    for which, doc in docs.items():
        d = doc["draw_check"]
        assert doc["post_hoc"] is True and doc["decision"] == "D167" and doc["refit"] is True
        assert doc["source"] == f"artifacts/{frc.SOURCES[which]}" and doc["only"] is None
        cells = frc.canary_cells(which)
        assert d["mismatched"] == 0 and d["cells"] == d["canary_cells_in_source"] == len(cells)
        assert set(doc["rows"]) == {c.name for c in cells}
        want = sum(len(c.canary_variants) for c in cells) * len(frc.bb.LINKAGES)
        assert d["variant_draws"] == want == sum(1 for _ in _variants(doc))


def test_every_row_is_a_floor_matched_on_its_own_variants_stored_blocks(frc, docs):
    """Each variant's draw is identified by the two stored canary blocks of that variant,
    and the three rows are floors: no gap is ever claimed, the lower bound has no upper
    end, and `hidden` is the stored canary block's."""
    for which, doc in docs.items():
        src = json.loads((frc.ART / frc.SOURCES[which]).read_text())
        for name, lk, v, row in _variants(doc):
            est = src["cells"][name]["linkage"][lk]["estimators"]
            matched = row["draw"]["stored_blocks_matched"]
            assert {f"canary_joint@{v}", f"canary_indep@{v}"} <= set(matched), (name, lk, v)
            for k in (f"canary_joint@{v}", f"canary_indep@{v}"):
                assert est[k]["reps"] == row["draw"]["reps"] == 500
                assert est[k]["hidden"] == row["draw"]["hidden"]
            for f in FLOOR:
                assert row[f]["detects_gap"] == 0.0 and row[f]["hidden"] == row["draw"]["hidden"]
            assert row["union_bound"]["unbounded_rate"] == 1.0
            assert row["union_count"]["unbounded_rate"] == 0.0
            assert row["union_count"]["bias"] == -row["draw"]["hidden"]
            # the canary world's draw is not the plain world's: its floor is not the stored one
            # by construction, only by chance in a field or two
            assert row["trust_trace"]["reps"] == est["trust_trace"]["reps"]


def test_the_battery_kept_one_ll_bic_per_cell_the_last_variants(frc, docs):
    """What the draw found: in a cell with two canary variants the stored
    `ll_bic@canary_world` is the second variant's, and the first variant's fit is in no
    stored artifact. The refit reproduces every block that was stored."""
    lost, differ = {}, {}
    for which, doc in docs.items():
        src = json.loads((frc.ART / frc.SOURCES[which]).read_text())
        cells = {c.name: list(c.canary_variants) for c in frc.canary_cells(which)}
        for name, lk, v, row in _variants(doc):
            stored = src["cells"][name]["linkage"][lk]["estimators"][frc.LL]
            ll = row[frc.LL]
            assert ll["stored"] == (ll["block"] == stored), (name, lk, v)
            assert ll["block"]["hidden"] == row["draw"]["hidden"]
            if ll.get("solver_sensitive"):
                # D121's coupled configuration: the block is stored, this machine's solver
                # gives another, both are kept, and the difference is not a pass.
                assert name in frc.SOLVER_SENSITIVE and v == cells[name][-1]
                assert not ll["stored"] and ll["source_block"] == stored
                assert ll["source_block"]["hidden"] == ll["block"]["hidden"]
                differ.setdefault(which, []).append(f"{name}/{lk}/{v}")
                continue
            assert ll["stored"] == (v == cells[name][-1]), (name, lk, v)
            if not ll["stored"]:
                lost.setdefault(which, []).append(f"{name}/{lk}/{v}")
        assert sorted(lost.get(which, [])) == doc["ll_bic_canary_world_not_in_the_source"]
        assert sorted(differ.get(which, [])) == doc["refit_differs_at_solver_sensitive_cells"]
        assert set(doc["solver_sensitive_cells"]) == frc.SOLVER_SENSITIVE & set(cells)
    assert frc.SOLVER_SENSITIVE == {"coupled_rho100"}
    assert frc.bb.HELDOUT[1].name == "fin_mid_rho100"  # the configuration D121 is about
    assert not differ.get("bypass")
    two = [c.name for c in frc.canary_cells("main") if len(c.canary_variants) == 2]
    assert sorted(two) == ["hidden_key_x1.8", "mnar_op_x1.2", "mnar_op_x1.8"]
    assert len(lost["main"]) == len(two) * len(frc.bb.LINKAGES)
    assert "bypass" not in lost  # one variant per cell there


def test_the_fit_moves_no_draw(frc):
    """Two replicates of a two-variant cell, with the battery's real methods and with the
    patched ones that fit nothing: the same true count and union in every world, and the
    floor kept is that of the table the canary world's `ll_bic` was handed."""
    bb, replay = frc.bb, frc.replay
    cell = next(c for c in bb.SETS["main"]() if c.name == "mnar_op_x1.8")

    def two(patch):
        real = dict(replay.ESTIMATORS)
        replay.ESTIMATORS.update(patch)
        try:
            rng = np.random.default_rng(bb.SEED0)
            return [bb.one_rep(cell, rng) for _ in range(2)], rng.random()
        finally:
            replay.ESTIMATORS.update(real)

    (a, ra), (b, rb) = two({}), two(frc.patched(refit=False))
    assert ra == rb  # the generator is where it was
    keys = {f"{lk}/{w}" for lk in bb.LINKAGES for w in ("plain", "canary_episode_mix")}
    assert keys <= set(a[0]) == set(b[0])
    for x, y in zip(a, b, strict=True):
        for key in x:
            (rx,), (ry,) = x[key], y[key]
            assert (rx["n"], rx["union"]) == (ry["n"], ry["union"]), key
            if "canary" in key:
                fl = ry[frc.LL].detail[frc._FLOOR]
                assert fl["union_count"].point == fl["union_bound"].lo == ry["union"]
                assert fl["trust_trace"].point <= ry["union"]
                v = key.split("canary_")[1]
                for m in ("canary_joint", "canary_indep"):  # computed without a fit: equal
                    assert rx[f"{m}@{v}"] == ry[f"{m}@{v}"]
            else:
                for k in frc.UNFITTED:
                    assert rx[k] == ry[k], k
    (c, _) = two(frc.patched(refit=True))
    for x, z in zip(a, c, strict=True):
        for key in (k for k in x if "canary" in k):
            ex, ez = x[key][0][frc.LL], z[key][0][frc.LL]
            assert (ex.point, ex.lo, ex.hi) == (ez.point, ez.lo, ez.hi)


def _as_run(frc, which, name, lk, doc, src):
    """What `run_cell` returns for one cell and linkage, rebuilt from the stored files."""
    s = src["cells"][name]["linkage"][lk]
    return {
        "mean_n_true": s["mean_n_true"],
        "mean_union": s["mean_union"],
        "plain": {k: s["estimators"][k] for k in frc.UNFITTED},
        "variants": {
            v: {
                "floor": {f: row[f] for f in FLOOR},
                "mean_union": row["draw"]["mean_union"],
                "canary": {
                    f"{m}@{v}": s["estimators"][f"{m}@{v}"]
                    for m in ("canary_joint", "canary_indep")
                },
                frc.LL: row[frc.LL]["block"],
            }
            for v, row in doc["rows"][name]["linkage"][lk].items()
        },
    }


def test_a_cell_that_is_not_the_stored_draw_is_refused(frc, docs):
    which, name, lk = "main", "hidden_key_x1.8", "oracle"
    doc = docs[which]
    src = json.loads((frc.ART / frc.SOURCES[which]).read_text())
    cell = next(c for c in frc.canary_cells(which) if c.name == name)
    stored = src["cells"][name]["linkage"][lk]
    good = _as_run(frc, which, name, lk, doc, src)
    rows, bad = frc.match(cell, good, stored, True)
    assert bad == [] and rows == doc["rows"][name]["linkage"][lk]

    def refused(edit) -> list[str]:
        got = copy.deepcopy(good)
        edit(got)
        return frc.match(cell, got, stored, True)[1]

    def plain_block(g):
        g["plain"]["union_count"]["hidden"] += 0.01

    def canary_block(g):
        g["variants"]["inside_key"]["canary"]["canary_joint@inside_key"]["coverage"] -= 0.002

    def last_fit(g):
        g["variants"]["outside_key"][frc.LL]["bias"] += 0.01

    def mean_union(g):
        g["mean_union"] += 0.1

    assert any("plain union_count" in x for x in refused(plain_block))
    assert any("canary_joint@inside_key" in x for x in refused(canary_block))
    assert any("outside_key" in x for x in refused(last_fit))
    assert any("mean_union" in x for x in refused(mean_union))


def test_the_canary_table_prints_the_floor_of_each_rows_own_draw(frc, docs):
    """`paper/tables/cheaper_canary.tex` carries the three rows, and its two marked
    figures are the fits the battery did not keep."""
    tex = (ROOT / "paper" / "tables" / "cheaper_canary.tex").read_text()
    for f in FLOOR:
        assert "\\texttt{" + f.replace("_", "\\_") + "}" in tex
    body = [x for x in tex.splitlines() if x.endswith("\\\\") and "&" in x][1:]
    assert len(body) == 9
    marked = [x for x in body if "$^{*}$" in x]
    assert [x.split(" & ")[0] for x in marked] == [
        "1.8 times, matched mix",
        "third-action loss, canaries in the key",
    ]
    rows = docs["main"]["rows"]
    for line, (name, v) in zip(
        marked, (("mnar_op_x1.8", "episode_mix"), ("hidden_key_x1.8", "inside_key")), strict=True
    ):
        row = rows[name]["linkage"]["oracle"][v]
        assert row[frc.LL]["stored"] is False
        cols = line.rstrip("\\ ").split(" & ")
        assert cols[2].startswith(f"{row[frc.LL]['block']['coverage']:.3f} (")
        assert cols[3:6] == [f"{row[f]['coverage']:.3f}" for f in FLOOR]
        assert cols[6] == f"{row['draw']['hidden']:.1f}"
