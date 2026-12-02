"""The floor cannot be left out (AGENTS.md rule 5; docs/DECISIONS.md D125)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest

from lacuna import floor
from lacuna.coverage import run_once
from lacuna.sim import SCENARIOS

ROOT = Path(__file__).resolve().parents[1]
DEBT = json.loads((ROOT / "tests" / "floor_debt.json").read_text())


def _script(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def report_mod():
    return _script("floor_report")


@pytest.fixture(scope="module")
def report(report_mod):
    return report_mod.build()


# --- capture diagnostics ----------------------------------------------------------


def test_capture_diagnostics_by_hand():
    # K=3. cells: 1=trace only, 2=proxy only, 3=trace+proxy, 4=env only, 7=all three.
    t = np.array([5, 4, 3, 2, 1, 0, 0, 10])
    d = floor.capture_diagnostics(t, truth_known=True)
    assert d["union"] == 20 and d["n_true"] == 25 and d["unseen_by_all"] == 5
    assert d["witnesses"]["trace"] == {
        "seen": 16,
        "only": 4,
        "missed_of_union": 4,
        "share_of_union": 0.8,
        "missed_of_truth": 9,
        "share_of_truth": 0.64,
    }
    assert d["witnesses"]["env"]["seen"] == 11 and d["witnesses"]["env"]["only"] == 1
    assert d["f1"] == 8 and d["f2"] == 2
    assert d["overlap_fraction"] == 0.6
    assert d["chao_lower_unseen"] == 16.0  # 8^2 / (2*2)
    assert d["union_coverage_of_truth"] == 0.8


def test_capture_diagnostics_never_reads_cell_zero_unless_told():
    t = np.array([999, 4, 3, 2, 1, 0, 0, 10])
    d = floor.capture_diagnostics(t)
    assert "unseen_by_all" not in d and "n_true" not in d
    assert d == floor.capture_diagnostics(np.array([0, 4, 3, 2, 1, 0, 0, 10]))


def test_chao_with_no_doubletons_and_empty_table():
    assert floor.capture_diagnostics(np.array([0, 3, 0, 0]))["chao_lower_unseen"] == 3.0
    d = floor.capture_diagnostics(np.zeros(8, dtype=int))
    assert d["union"] == 0 and d["overlap_fraction"] is None


def test_each_witness_missed_plus_seen_is_the_union():
    rng = np.random.default_rng(3)
    for s in SCENARIOS.values():
        t = s.sample(rng)
        d = floor.capture_diagnostics(t, truth_known=True)
        for w in d["witnesses"].values():
            assert w["seen"] + w["missed_of_union"] == d["union"]
            assert w["seen"] + w["missed_of_truth"] == d["n_true"] == int(t.sum())


# --- the guard ----------------------------------------------------------------------


def test_require_floor_raises_on_each_missing_row():
    full = ["trust_trace", "union_count@a+b", "union_bound@a+b", "ll_bic@a+b"]
    floor.require_floor(full, "t")
    for gone in floor.FLOOR:
        with pytest.raises(floor.FloorOmitted, match=gone):
            floor.require_floor([n for n in full if not n.startswith(gone)], "t")
    with pytest.raises(floor.FloorOmitted, match="auditor_count"):
        floor.require_floor(full, "t", auditor=True)


def test_every_simulated_table_carries_the_floor():
    rng = np.random.default_rng(0)
    for s in SCENARIOS.values():
        _, ests = run_once(s, rng)
        for ws, rows in floor.split_sets({k: {"coverage": 0} for k in ests}).items():
            floor.require_floor(rows, f"{s.name}@{ws}", auditor=s.k == 4)


# --- verdicts -----------------------------------------------------------------------


def _m(cov, unb=0.0, rmse=1.0, mcse=0.01):
    return {"coverage": cov, "coverage_mcse": mcse, "unbounded_rate": unb, "rmse": rmse}


def test_verdicts():
    rows = {
        "trust_trace": _m(0.0, rmse=9),
        "union_count": _m(0.0, rmse=5),
        "union_bound": _m(1.0, unb=1.0, rmse=5),
        "good": _m(0.94, rmse=2),  # within 2 MCSE of 0.95
        "undercovers": _m(0.90, rmse=7),
        "always_refuses": _m(1.0, unb=1.0, rmse=5),
    }
    c = floor.compare_to_floor(rows)
    assert c["floor_missing"] == []
    m = c["methods"]
    assert m["good"]["vs_union_bound"] == floor.BEATS
    assert m["good"]["vs_union_count_rmse"] == floor.BEATS
    assert m["undercovers"]["vs_union_bound"] == floor.LOSES
    assert m["undercovers"]["vs_union_count_rmse"] == floor.LOSES
    assert m["always_refuses"]["vs_union_bound"] == floor.NO_MORE
    assert m["always_refuses"]["vs_union_count_rmse"] == "ties"
    assert c["lost_to_union_bound"] == ["undercovers"]
    assert set(m) == {"good", "undercovers", "always_refuses"}  # the floor is not a method


def test_a_method_that_loses_is_reported_as_losing_not_dropped():
    c = floor.compare_to_floor({"union_bound": _m(1.0, 1.0), "bad": _m(0.1)})
    assert c["floor_missing"] == ["trust_trace", "union_count"]
    assert c["methods"]["bad"]["vs_union_bound"] == floor.LOSES
    assert c["methods"]["bad"]["vs_union_count_rmse"] is None


def test_under_nominal_where_the_floor_is_too_is_its_own_verdict():
    # Signature linkage can overcount, so union_bound can miss; a method no worse than it
    # is not called a loss to it, and is not called a win either.
    c = floor.compare_to_floor({"union_bound": _m(0.5, 1.0), "x": _m(0.6)})
    assert c["methods"]["x"]["vs_union_bound"] == floor.NOT_WORSE


def test_wilson_is_used_where_no_mcse_is_stored():
    lo = {"coverage": 0.93, "wilson_hi": 0.97, "unbounded_rate": 0.0}
    hi = {"coverage": 0.80, "wilson_hi": 0.90, "unbounded_rate": 0.0}
    c = floor.compare_to_floor({"union_bound": {"coverage": 1.0}, "a": lo, "b": hi})
    assert c["methods"]["a"]["vs_union_bound"] == floor.BEATS
    assert c["methods"]["b"]["vs_union_bound"] == floor.LOSES


# --- the report ---------------------------------------------------------------------


def test_report_files_are_current(report, report_mod):
    """artifacts/floor/report.json and docs/FLOOR-REPORT.md are what the script writes now."""
    assert json.loads(report_mod.OUT_JSON.read_text()) == json.loads(json.dumps(report))
    assert report_mod.OUT_MD.read_text() == report_mod.markdown(report)


def test_the_redraw_is_the_artifacts_tables(report):
    """The redrawn simulator tables are the ones sim_coverage.json scored: in every scenario
    and witness set the mean hidden count is minus union_count's stored bias."""
    n = 0
    for s in report["sim_capture"]["scenarios"].values():
        for d in s["sets"].values():
            assert d["redraw_matches_artifact"]
            n += 1
    assert n == 8


def test_union_count_never_exceeds_the_truth_in_the_recorded_episodes(report):
    for run, e in report["episode_capture"]["runs"].items():
        d = e["trace+proxy+env"]
        assert d["union"] + d["unseen_by_all"] == d["n_true"], run
        assert e["trace+proxy+env+auditor"]["n_true"] == d["n_true"], run


def test_census_names_every_artifact_block_without_the_floor(report, report_mod):
    """Every artifact with an estimator block is in the census, and the ones known to lack
    the floor are there as lacking it: the gap is listed, not filtered."""
    c = report["census"]
    assert c["sim_coverage.json"]["with_floor"] == c["sim_coverage.json"]["blocks"]
    assert c["thinning/confirm.json"]["without_floor"] == 0
    # the artifact stores no floor row: what it has was drawn again (D158) and is counted so
    new_loss = c["robustness/new-loss.json"]
    assert new_loss["floor_drawn_again"] == new_loss["with_floor"] == new_loss["blocks"]
    # one that is still without it is listed as without it
    assert c["robustness/selection-coverage.json"]["with_floor"] == 0
    md = report_mod.OUT_MD.read_text()
    for rel, row in c.items():
        if row["with_floor"] != row["blocks"]:
            assert f"`artifacts/{rel}`" in md, rel


def test_comparisons_keep_the_losers(report):
    """In the registered held-out replay the methods that lose to the floor are in the
    report by name, with the verdict."""
    cells = report["comparisons"]["thinning/confirm.json"]["cells"]
    assert len(cells) == 4
    for cell in cells.values():
        assert set(cell["floor"]) == set(floor.FLOOR)
        assert cell["floor_missing"] == []
        for name in cell["lost_to_union_bound"]:
            assert cell["methods"][name]["vs_union_bound"] == floor.LOSES
    assert any(c["lost_to_union_bound"] for c in cells.values())


# --- the paper's tables: no new omission ----------------------------------------------


def test_no_paper_table_newly_omits_the_floor(report):
    debt = DEBT["paper_tables"]
    new = {
        name: t["floor_not_shown"]
        for name, t in report["paper_tables"].items()
        if set(t["floor_not_shown"]) - set(debt.get(name, []))
    }
    assert not new, (
        f"paper tables report a method without floor rows: {new}. Print the floor in the "
        "table; tests/floor_debt.json is not extended without a docs/DECISIONS.md entry."
    )


def test_the_debt_list_only_shrinks(report):
    """An entry for a table that now prints its floor, or no longer exists, is stale."""
    tables = report["paper_tables"]
    stale = {
        name: rows
        for name, rows in DEBT["paper_tables"].items()
        if name not in tables or set(rows) != set(tables[name]["floor_not_shown"])
    }
    assert not stale, f"tests/floor_debt.json is stale for: {stale}"
    # D167's count (D158: 2, D144: 18, D135: 32, D125: 40); it goes down, not up
    assert len(DEBT["paper_tables"]) <= 0


def test_the_ledger_is_the_debt_list_and_every_row_has_a_computed_class(report, report_mod):
    """Section 6 of the report has one row per table on the debt list, no other, and each
    row's class follows from what its source artifacts hold."""
    led = report["debt"]["tables"]
    assert set(led) == set(DEBT["paper_tables"])
    census = report["census"]
    for name, row in led.items():
        assert set(row["left_out"]) == set(DEBT["paper_tables"][name]), name
        held = row["source_blocks"]
        assert all(census[a]["blocks"] == b["blocks"] for a, b in held.items()), name
        whole = any(b["with_floor"] for b in held.values())
        part = any(b["part_present"] for b in held.values())
        want = (
            report_mod.IN_SOURCE
            if whole
            else report_mod.PART
            if part
            else report_mod.NONE
            if held
            else report_mod.SUMMARY
        )
        assert row["class"] == want, name
        if not whole and not part:
            assert row["printable_without_a_rerun"] == [], name
    assert sum(report["debt"]["tally"].values()) == len(led)


def test_a_floor_held_and_not_printed_needs_a_reason_in_words(report, report_mod):
    """Where a source artifact does hold the floor the omission is a choice, so it carries
    its reason; a table whose sources hold none needs no words and may not borrow any."""
    led = report["debt"]["tables"]
    held = {n for n, r in led.items() if r["class"] == report_mod.IN_SOURCE}
    assert set(DEBT["why"]) == held
    for name in held:
        assert len(DEBT["why"][name]["why"]) > 80, name
        assert led[name]["why"] == DEBT["why"][name]["why"]
        assert f"- `{name}`: " in report_mod.OUT_MD.read_text()


def test_no_table_of_the_built_paper_leaves_the_floor_out(report, report_mod):
    """Every table paper/lacuna-v1.tex reads that reports a method prints the three rows
    (D167). The table of registered predictions was the last without them: its block is
    the registered analysis's own floor cells on the runs its results are read on, the
    same figures as the rows of `study5_s1` in the same paper."""
    d = report["debt"]
    assert d["in_built_paper"] == [] and d["tables"] == {}
    built = {n: t for n, t in report["paper_tables"].items() if report_mod.BUILT in t["read_by"]}
    assert "study5_predictions" in built and "study5_s1" in built
    for name, t in built.items():
        assert not t["reports_method"] or t["floor_shown"] == list(floor.FLOOR), name
    v = json.loads((ROOT / "artifacts/robustness/study5-verdicts.json").read_text())
    c = json.loads((ROOT / "artifacts/study5/confirm.json").read_text())
    est = c["by_condition"][v["condition"]]["estimators"]
    ctl = c["by_condition"][v["control"]["condition"]]["estimators"]
    assert set(v["floors"]) == set(floor.FLOOR)
    s1 = (ROOT / "paper/tables/study5_s1.tex").read_text().splitlines()
    pred = (ROOT / "paper/tables/study5_predictions.tex").read_text().splitlines()
    for name, m in v["floors"].items():
        assert m == est[name], name
        tex = "\\texttt{" + report_mod.TEX_FLOOR[name] + "}"
        line = next(x for x in s1 if x.startswith(f"{tex} & floor & "))
        assert line.startswith(f"{tex} & floor & {m['covered']} & "), name
        # the predictions table: covered, Wilson interval, unbounded, covered in the control
        wilson = f"{m['wilson_lo']:.3f} to {m['wilson_hi']:.3f}"
        want = f"{tex} & {m['covered']} & {wilson} & {m['unbounded']} & {ctl[name]['covered']} \\\\"
        assert want in pred, name
        assert wilson in line  # and the two tables of the paper agree
    runs = v["primary"]["coverage"]["runs"]
    assert any(f"covered of {runs} in" in x for x in pred)
    # the unflattering rows are printed as they are: the lower bound covers and says nothing
    assert v["floors"]["union_bound"]["unbounded"] == runs == v["floors"]["union_bound"]["covered"]


def test_a_configuration_name_is_not_read_as_a_method(report_mod):
    assert not report_mod.TEX_METHOD.search("\\texttt{full\\_mid\\_hidden}")
    assert report_mod.TEX_METHOD.search("\\texttt{ll\\_bic}")


@pytest.mark.parametrize(
    "name", ["sim", "live", "coupling", "mnar", "mnar_strat", "falsepos", "cheaper_checks"]
)
def test_tables_that_gained_the_floor_keep_it(report, name):
    """D135 printed the floor in these from the artifact each already read."""
    t = report["paper_tables"][name]
    assert t["floor_shown"] == list(floor.FLOOR) and t["status"] == "floor shown"


def test_every_paper_table_is_classified(report):
    for name, t in report["paper_tables"].items():
        if t["reports_method"]:
            assert t["sources"], f"{name}: reports a method and no source artifact was found"


# --- the markdown renderers -----------------------------------------------------------

RENDERERS = {
    "sim_table": [],
    "thin_table": ["long-30"],
    "headline_tables": ["long-30.bootstrap"],
    "transfer_table": ["results", "transfer"],
}


@pytest.mark.parametrize("name", sorted(RENDERERS))
def test_renderer_prints_the_floor(name, capsys):
    _script(name).main(RENDERERS[name])
    out = capsys.readouterr().out
    for row in floor.FLOOR:
        assert f"`{row}" in out, f"scripts/{name}.py printed no {row} row"


def test_every_table_script_is_gated():
    scripts = {p.stem for p in (ROOT / "scripts").glob("*table*.py")}
    # paper_tables.py is held by the debt list above. A renderer known to leave floor rows
    # out is named in tests/floor_debt.json; a new table script has to be gated here.
    owed = {Path(k.split()[0]).stem for k in DEBT["renderers"]}
    assert owed == {"transfer_table", "mnar_tables"}
    assert scripts == set(RENDERERS) | {"paper_tables"} | owed


def test_sim_table_refuses_an_artifact_without_the_floor(tmp_path):
    src = json.loads((ROOT / "artifacts" / "sim_coverage.json").read_text())
    for sc in src["scenarios"].values():
        sc["estimators"] = {
            k: v for k, v in sc["estimators"].items() if not k.startswith("union_bound")
        }
    p = tmp_path / "no_floor.json"
    p.write_text(json.dumps(src))
    with pytest.raises(floor.FloorOmitted, match="union_bound"):
        _script("sim_table").main([str(p)])


def test_sim_findings_table_is_the_scripts_output(capsys):
    _script("sim_table").main([])
    out = capsys.readouterr().out
    assert out in (ROOT / "docs" / "SIM-FINDINGS.md").read_text()


def test_env_findings_floor_table_is_the_scripts_output(capsys):
    _script("headline_tables").main([])
    floor_table = capsys.readouterr().out.split("\n\n")[-1]
    assert floor_table.startswith("| configuration | `trust_trace` coverage")
    assert floor_table in (ROOT / "docs" / "ENV-FINDINGS.md").read_text()


# --- the census knows a method by its name: what it does not know is listed (D214) -------


def test_no_summary_leaves_the_census_by_its_name(report, report_mod):
    """A key with a coverage is read as an estimator's or is listed with a reason. Before
    D214 a name the pattern did not know was dropped in silence: `tier_bic` and the five
    intervals of two-list-alt-intervals.json sat beside the floor and were in no tally."""
    listed = report["not_read"]
    assert listed["artifacts"] == report_mod.not_read()
    kinds = {kind for _rx, kind, _why in report_mod.NOT_READ}
    assert set(listed["reasons"]) == kinds and report_mod.UNCLASSIFIED not in kinds
    md = report_mod.OUT_MD.read_text()
    for rel, rows in listed["artifacts"].items():
        assert set(rows) <= kinds, (rel, sorted(set(rows) - kinds))
        assert f"`artifacts/{rel}`" in md, rel
        for row in rows.values():
            assert row["summaries"] >= len(row["keys"]) >= 1
            assert not any(report_mod.ESTIMATOR.match(k) for k in row["keys"])
    # Nothing a reason covers is also a name the census reads: a pattern of NOT_READ that
    # swallowed an estimator's name would hide it again.
    read = {
        name
        for c in report["comparisons"].values()
        for cell in c["cells"].values()
        for name in (*cell["methods"], *cell["floor"])
    }
    assert read
    for name in read:
        assert not any(rx.match(name.split("@")[0]) for rx, _kind, _why in report_mod.NOT_READ)


def test_a_method_under_an_unknown_name_is_named_as_unclassified(report_mod, tmp_path, monkeypatch):
    art = tmp_path / "artifacts"
    art.mkdir()
    floor_rows = {n: {"coverage": 1.0, "unbounded_rate": 1.0} for n in floor.FLOOR}
    (art / "new.json").write_text(
        json.dumps({"cell": {**floor_rows, "wald_new": {"coverage": 0.5}, "note": {"x": 1}}})
    )
    monkeypatch.setattr(report_mod, "ART", art)
    got = report_mod.not_read()
    assert got == {"new.json": {report_mod.UNCLASSIFIED: {"summaries": 1, "keys": ["wald_new"]}}}


def test_the_other_two_list_intervals_and_the_tier_repair_are_read_against_the_floor(report):
    """The page of D208 says `anchor_g1`'s interval loses to `union_bound` in every world it
    lists and the four others beat it; the floor report printed no verdict for that
    artifact. Its tally is now the artifact's own reading, world by world."""
    rel = "robustness/two-list-alt-intervals.json"
    stored = json.loads((ROOT / "artifacts" / rel).read_text())
    cmp = report["comparisons"][rel]
    worlds = [*stored["scenarios"], stored["study5"]]
    assert len(cmp["cells"]) == len(worlds) == stored["summary"]["worlds"]
    own = stored["summary"]["against_union_bound"]
    for cell in cmp["cells"].values():
        assert cell["floor_missing"] == []
        for name, verdicts in own.items():
            assert [cell["methods"][name]["vs_union_bound"]] == verdicts, name
    assert cmp["vs_union_bound_tally"] == {
        floor.LOSES: len(worlds),
        floor.BEATS: len(worlds) * (len(own) - 1),
    }
    # Its grid, its curve and its draws store no floor row, as D183's record does not, and
    # are listed as without it.
    census = report["census"][rel]
    assert census["with_floor"] == len(worlds) and census["without_floor"] > 0
    assert report["census"]["robustness/two-list-exact-coverage.json"]["with_floor"] == 0
    # `tier_bic`, the repair the README quotes as not a default, is read where it is stored.
    tiers = {
        (rel2, path, name): m["vs_union_bound"]
        for rel2 in ("robustness/final-controls.json", "robustness/session-and-phase.json")
        for path, cell in report["comparisons"][rel2]["cells"].items()
        for name, m in cell["methods"].items()
        if name.startswith("tier_bic")
    }
    shared = "robustness/session-and-phase.json"
    assert tiers[(shared, "/cells/shared/confirm", "tier_bic")] == floor.LOSES
    assert tiers[(shared, "/cells/shared/transfer", "tier_bic")] == floor.LOSES
    # D214 says it loses in every cell that stores it but one.
    assert sorted(set(tiers.values())) == sorted([floor.BEATS, floor.LOSES])
    assert list(tiers.values()).count(floor.BEATS) == 1
