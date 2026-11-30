"""The floor cannot be left out (AGENTS.md rule 5; docs/DECISIONS.md D123)."""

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
    assert c["robustness/new-loss.json"]["with_floor"] == 0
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
    assert len(DEBT["paper_tables"]) <= 40  # D123's count; it goes down, not up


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
