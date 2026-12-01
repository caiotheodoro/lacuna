"""The floor of the tables that are drawn from summaries (docs/DECISIONS.md D151).

Two ways, and neither types a number. Where the summary was computed from cells of an
artifact that stores the floor, `scripts/paper_tables.py` reads those cells, holds them to
the summary's own figures and prints their floor. Where it was computed from a seeded draw
that kept no floor, `scripts/floor_rows_summary.py` draws the floor on the same replicates
and writes it only if the draw is the stored one. No battery is run whole here.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from lacuna.floor import FLOOR

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
TABLES = ROOT / "paper" / "tables"
ART = ROOT / "artifacts"
UNDER = "\\par\\medskip"  # a table's lower block starts here


def _script(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def frs():
    return _script("floor_rows_summary")


@pytest.fixture(scope="module")
def stored(frs):
    return {p.stem: json.loads(p.read_text()) for p in sorted(frs.OUT.glob("*.json"))}


def _tex(name: str) -> str:
    return (TABLES / f"{name}.tex").read_text()


def _tt(name: str) -> str:
    return "\\texttt{" + name.replace("_", "\\_") + "}"


# --- drawn again ------------------------------------------------------------------------


def test_the_stored_files_agree_with_their_sources(frs, stored):
    assert set(stored) == set(frs.SOURCES)
    assert frs.check() == []
    for name, doc in stored.items():
        d = doc["draw_check"]
        assert doc["post_hoc"] is True and doc["decision"] == "D151", name
        assert d["mismatched"] == 0 and d["cells"] == d["cells_in_source"] > 0, name
        assert doc["source"] == f"artifacts/{frs.SOURCES[name][1]}"
        for path, c in frs.fr.cells(doc["rows"]):
            assert c["union_bound"]["unbounded_rate"] == 1.0, (name, path)
            assert c["union_bound"]["coverage"] >= c["union_count"]["coverage"], (name, path)
            assert all(c[f]["detects_gap"] == 0.0 for f in FLOOR), (name, path)
            assert c["union_count"]["hidden"] == c["draw"]["hidden"], (name, path)


def test_a_source_that_moved_is_told_apart(frs, stored, tmp_path, monkeypatch):
    """`check` fails when a cell's draw fields are no longer the source's."""
    doc = json.loads(json.dumps(stored["transfer-mechanism"]))
    run = next(iter(doc["rows"]["runs"]))
    v = next(iter(doc["rows"]["runs"][run]["variants"]))
    doc["rows"]["runs"][run]["variants"][v]["draw"]["mean_w1w2_overlap"] += 0.01
    (tmp_path / "transfer-mechanism.json").write_text(json.dumps(doc))
    monkeypatch.setattr(frs, "OUT", tmp_path)
    bad = frs.check()
    assert len(bad) == 1 and "is not this draw" in bad[0]


def test_the_mechanism_stand_in_moves_no_draw(frs):
    """The tables the stand-in run hands out are the real run's, variant for variant, so
    the floor drawn from them is the floor of the replicates `ll_bic` was fitted on."""
    import numpy as np
    import transfer_robustness as tr

    cfg = tr.TRANSFER["transfer_mid"]
    episodes = tr.episodes_with_seeds("transfer")
    variants = {"signature": tr.sig, "exact (oracle)": tr.exact}
    real = tr.keyed_replicates(episodes, cfg, variants, 2, 13_000)
    keep = tr.loglinear.best_bic
    tr.loglinear.best_bic = lambda _t: None
    try:
        again = tr.keyed_replicates(episodes, cfg, variants, 2, 13_000)
    finally:
        tr.loglinear.best_bic = keep
    assert tr.loglinear.best_bic is keep
    for a, b in zip(real, again, strict=True):
        assert a["n"] == b["n"]
        for v in variants:
            assert np.array_equal(a[v][0], b[v][0])
            assert a[v][1] is not None and b[v][1] is None


def test_the_power_curve_file_is_of_the_stored_curve(stored):
    kept = json.loads((ART / "derived.json").read_text())["power_curve"]
    cells = stored["power-curve"]["rows"]["power_curve"]
    assert list(cells) == [str(r["episodes"]) for r in kept["rows"]]
    for r in kept["rows"]:
        c = cells[str(r["episodes"])]
        assert (c["draw"]["reps"], c["draw"]["n_mean"]) == (kept["reps"], r["n_mean"])
        assert all(c[f]["reps"] == kept["reps"] for f in FLOOR)


def test_power_and_transfer_mech_print_the_drawn_floor(stored):
    power = stored["power-curve"]["rows"]["power_curve"]
    tex = _tex("power")
    for size, c in power.items():
        line = next(x for x in tex.splitlines() if x.startswith(f"{size} & "))
        tail = " & ".join(
            [*(f"{c[f]['coverage']:.3f}" for f in FLOOR), f"{c['draw']['hidden']:.1f}"]
        )
        assert line.endswith(f"& {tail} \\\\"), size
    mech = stored["transfer-mechanism"]["rows"]["runs"]["transfer"]["variants"]
    tex = _tex("transfer_mech")
    body = [x for x in tex.splitlines() if x.count("&") == 7 and "records matched" not in x]
    assert len(body) == len(mech)
    tails = {
        " & ".join([*(f"{c[f]['coverage']:.3f}" for f in FLOOR), f"{c['draw']['hidden']:.1f}"])
        for c in mech.values()
    }
    for line in body:
        assert any(line.endswith(f"& {t} \\\\") for t in tails), line
    for name in ("power", "transfer_mech"):
        assert all(_tt(f) in _tex(name) for f in FLOOR), name
        assert "D151" in _tex(name) and "post hoc" in _tex(name)


# --- read from the artifact the summary was computed from ----------------------------------


def _cell(rel: str, key: str) -> dict:
    return json.loads((ART / rel).read_text())["configs"][key]


def _floor_row(tex: str, label: str) -> list[str]:
    line = next(x for x in tex.splitlines() if x.startswith(f"{label} & "))
    return [x.strip() for x in line.removesuffix("\\\\").split("&")]


def test_hypotheses_prints_the_floor_of_the_cells_its_verdicts_were_computed_on():
    tex = _tex("hypotheses")
    for cfg, label in (
        ("fin_mid", _tt("fin_mid") + ", signature (H1 to H4)"),
        ("fin_mid_rho100", _tt("fin_mid_rho100") + ", signature (H3)"),
    ):
        c = _cell("thinning/confirm.json", f"{cfg}/signature")
        row = _floor_row(tex, label)
        assert row[1] == "1"
        assert row[2:5] == [f"{c['estimators'][f]['coverage']:.3f}" for f in FLOOR]
        assert row[5] == f"{c['mean_unseen_by_w1w2w3']:.1f}"
    # the cell is the one the verdict file was written from
    h = json.loads((ART / "hypotheses.json").read_text())
    bic = _cell("thinning/confirm.json", "fin_mid/signature")["estimators"]["ll_bic"]
    assert (
        h["hypotheses"]["H1 recovery"]["detail"] == f"ll_bic coverage {bic['coverage']:.3f} >= 0.90"
    )


def test_supplement_prints_the_floor_of_every_seed_it_summarises():
    v = json.loads((ART / "supplement-variance.json").read_text())
    tex = _tex("supplement")
    files = {
        "21 eps (registered)": ("confirm", "var-confirm-s{}", "registered, 21 episodes"),
        "24 eps (supplement)": ("confirm-plus-supp", "var-supp-s{}", "lost episodes restored, 24"),
    }
    for pool, (base, pattern, label) in files.items():
        for cfg in ("fin_mid", "fin_mid_rho100"):
            cs = [
                _cell(
                    f"thinning/{base if s == 4242 else pattern.format(s)}.json", f"{cfg}/signature"
                )
                for s in v[pool]["seeds"]
            ]
            if cfg == "fin_mid":
                assert [c["estimators"]["ll_bic"]["coverage"] for c in cs] == v[pool]["coverage"]
            row = _floor_row(tex, f"{label}, {_tt(cfg)}")
            assert row[1] == str(len(cs)) == "4"
            for i, f in enumerate(FLOOR):
                vals = {f"{c['estimators'][f]['coverage']:.3f}" for c in cs}
                assert len(vals) == 1 and row[2 + i] == vals.pop(), (pool, cfg, f)
            hid = [c["mean_unseen_by_w1w2w3"] for c in cs]
            assert row[5] == f"{min(hid):.1f}--{max(hid):.1f}"


def test_worst_prints_trust_trace_by_the_reduction_derived_json_used():
    d = json.loads((ART / "derived.json").read_text())["worst_case"]
    b = json.loads((ROOT / d["source"]).read_text())
    tex = _tex("worst")
    line = next(x for x in tex.splitlines() if x.startswith(_tt("trust_trace") + " & "))
    got = [x.strip() for x in line.removesuffix("\\\\").split("&")]
    want = [_tt("trust_trace")]
    for lk in ("oracle", "signature"):
        at = [
            (c["estimators"]["trust_trace"], k.split("/")[0])
            for k, c in b["configs"].items()
            if k.endswith(f"/{lk}")
        ]
        assert len(at) == d[lk]["configs"]
        low = min(at, key=lambda r: r[0]["coverage"])
        widths = [r[0]["mean_width"] for r in at]
        want += [f"{low[0]['coverage']:.3f}", _tt(low[1]), f"{sum(widths) / len(widths):.1f}"]
        # the same reduction gives the floor row derived.json does keep
        uc = [
            (c["estimators"]["union_count"]["coverage"], k.split("/")[0])
            for k, c in b["configs"].items()
            if k.endswith(f"/{lk}")
        ]
        assert min(uc)[0] == d[lk]["union_count"]["worst_coverage"]
        assert min(uc, key=lambda r: r[0])[1] == d[lk]["union_count"]["worst_config"]
    assert got == want


def test_no_table_of_the_built_paper_was_given_a_block():
    """The built paper's sources are hashed; none of its tables carries a D151 block."""
    built = set(
        __import__("re").findall(
            r"\\input\{tables/([A-Za-z0-9_]+)\}", (ROOT / "paper" / "lacuna-v1.tex").read_text()
        )
    )
    assert built
    for name in built:
        assert "D151" not in _tex(name), name


# --- study 4: the control worlds, and the tables of verdicts ---------------------------------


def test_the_study4_control_stand_in_moves_no_draw():
    """`n` and each arm's union of every replicate of a control world are the same under
    the real `estimate_all` and under the one that returns the floor."""
    import bypass_analysis as ba
    import study4_lib as s4

    frb = _script("floor_rows_bypass")
    cfg = next(c for c in ba.CONFIGS if c.name == "fin_mid")
    for kind in ("text_parsed", "text_parsed_flat"):
        eps = s4.world("s4-l2", kind)
        real = s4.run_world_seed(eps, cfg, 98_500, 2, s4.CONTROL_ARMS, ("union_count",))
        (_, _, _), again = frb._job(("control", "s4-l2", kind, "fin_mid", 98_500, 2))
        assert ba.estimate_all is not frb.floor_all
        assert [(r["n"], r["union"]) for r in real] == [(r["n"], r["union"]) for r in again]
        for a, b in zip(real, again, strict=True):
            for arm in s4.CONTROL_ARMS:
                assert set(b["est"][arm]) == set(FLOOR)
                assert a["est"][arm]["union_count"].point == b["est"][arm]["union_count"].point


def test_every_estimator_cell_of_study4_has_its_floor_drawn():
    """`cells` and the three control blocks of each adversary analysis, and the
    replication's `cells`: no estimator cell of study 4 is left without drawn rows."""
    frb = _script("floor_rows_bypass")
    fr = _script("floor_rows")
    want = {"study4-replication-s4-qwen-backoffice": 2}
    want |= {f"study4-adversary-s4-{r}": 9 + 6 + 4 + 4 for r in ("l2", "neutral", "qwen-bypass")}
    for name, n in want.items():
        src = json.loads((ART / "robustness" / f"{name}.json").read_text())
        doc = json.loads((fr.OUT / f"{name}.json").read_text())
        have = dict(fr.cells(doc["rows"]))
        todo = frb.plan(name, src)
        assert len(todo) == n == len(have) == doc["draw_check"]["cells"], name
        for path, _, kept in todo:
            assert frb.differs(have[path], kept) == {}, (name, path)


def test_the_study4_tables_print_the_floor_of_the_cells_their_figures_come_from():
    fr = _script("floor_rows")
    v = json.loads((ART / "robustness" / "study4-verdicts.json").read_text())["tests"]
    cells = {
        "R1": ("replication-s4-qwen-backoffice", ("cells", "fin_mid/callid")),
        "R1s": ("replication-s4-qwen-backoffice", ("cells", "fin_mid/signature")),
        "Q1": ("adversary-s4-qwen-bypass", ("cells", "fin_mid/callid")),
        "A1": ("adversary-s4-l2", ("cells", "fin_mid/callid")),
        "A1n": ("adversary-s4-neutral", ("cells", "fin_mid/callid")),
        "A2": ("adversary-s4-l2", ("text_parsed_control", "worlds", "fin_mid", "callid")),
        "A2n": ("adversary-s4-neutral", ("text_parsed_control", "worlds", "fin_mid", "callid")),
        "A2o": ("adversary-s4-l2", ("parsed_scripts_control", "worlds", "fin_mid", "callid")),
    }
    for table, tests in (
        ("study4_verdicts", tuple(cells)),
        ("study4_short", ("R1", "Q1", "A2", "A2n")),
    ):
        tex = _tex(table)
        assert "post hoc" in tex and "D151" in tex
        for k in tests:
            stem, path = cells[k]
            src = json.loads((ART / "robustness" / f"study4-{stem}.json").read_text())
            c = json.loads((fr.OUT / f"study4-{stem}.json").read_text())["rows"]
            for p in path:
                src, c = src[p], c[p]
            # the cell is the one the verdict's coverage was computed on
            assert src["estimators"]["ll_bic"]["coverage"] == v[k]["coverage"], k
            want = [*(f"{c[f]['coverage']:.3f}" for f in FLOOR), f"{c['draw']['hidden']:.1f}"]
            assert _floor_row(tex.split(UNDER)[1], k)[1:] == want, (table, k)
    tex = _tex("study4_clustered").split(UNDER)[1]
    under = [x for x in tex.splitlines() if ": " in x.split("&")[0] and x.count("&") == 4]
    assert len(under) == 12


def test_bypass_verdicts_prints_the_floor_of_the_cell_its_tests_were_computed_on():
    fr = _script("floor_rows")
    v = json.loads((ART / "robustness" / "bypass-verdicts.json").read_text())["B1"]
    tex = _tex("bypass_verdicts").split(UNDER)[1]
    for label, stem, printed in (
        ("B1 to B3, the bypass run", "bypass-llm", v["coverage"]),
        ("B1, the run with no bypass", "confirm", v["reference"]["coverage"]),
    ):
        name = f"bypass-analysis-{stem}.json"
        src = json.loads((ART / "robustness" / name).read_text())["cells"][v["cell"]]
        c = json.loads((fr.OUT / name).read_text())["rows"]["cells"][v["cell"]]
        assert src["estimators"]["ll_bic"]["coverage"] == printed, label
        want = [*(f"{c[f]['coverage']:.3f}" for f in FLOOR), f"{c['draw']['hidden']:.1f}"]
        assert _floor_row(tex, label)[1:] == want, label
