"""The owner's package for the indeterminate gate (D201): the exact test for a 0/0, the
two options on any number of witnesses, the record and its page, and `--apply`.

No sweep is run here. The record is the committed one; what is made again is what takes
seconds."""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import sim_gate_exact_cell as exact_cell  # noqa: E402
import sim_gate_exact_gate as exact_gate  # noqa: E402
import sim_gate_indeterminate as gi  # noqa: E402
import sim_gate_owner_package as pkg  # noqa: E402

from lacuna.estimators import diagnostics  # noqa: E402
from lacuna.estimators.loglinear import model_space  # noqa: E402


@pytest.fixture(scope="module")
def doc() -> dict:
    return json.loads(pkg.OUT.read_text())


@pytest.fixture(scope="module")
def choice() -> dict:
    return json.loads(pkg.CHOICE.read_text())


def test_exact_test_is_the_closed_form_on_every_three_witness_pattern(doc):
    got = exact_cell.exhaustive_three(gi.closed_form)
    assert got["patterns"] == 127 and got["comparisons"] == 127 * 7
    assert got["agree"] == got["comparisons"] and not got["disagreements"]
    assert got == doc["exact_test"]


def test_exact_test_needs_only_the_pattern_of_zeros():
    pairs = ((0, 1), (0, 2))
    a = exact_cell.classify([0, 3, 0, 6, 2, 3, 0, 15], pairs)
    b = exact_cell.classify([9, 1, 0, 1, 1, 1, 0, 1], pairs)
    assert a == b == exact_cell.UNDEFINED
    assert exact_cell.classify([0, 1, 1, 1, 1, 1, 1, 1], pairs) == exact_cell.DEFINED
    with pytest.raises(ValueError):
        exact_cell.classify([0, 1, 1], ())


def test_exact_test_against_a_linear_program_on_four_witnesses():
    """An independent answer to the same two questions, in floating point: maximise and
    minimise d[0] over the directions of recession inside a box."""
    optimize = pytest.importorskip("scipy.optimize")
    rng = np.random.default_rng(2026)
    space = model_space(4)
    for _ in range(60):
        zero = frozenset(int(h) for h in range(1, 16) if rng.random() < 0.4)
        if len(zero) == 15:
            continue
        pairs = space[int(rng.integers(len(space)))]
        rows = np.array(exact_cell.design_rows(4, pairs), dtype=float)
        pos = rows[[h - 1 for h in range(1, 16) if h not in zero]]
        zer = rows[[h - 1 for h in sorted(zero)]]
        p = rows.shape[1]

        def reach(sign, pos=pos, zer=zer, p=p):
            c = np.zeros(p)
            c[0] = -sign
            res = optimize.linprog(
                c,
                A_ub=zer if len(zer) else None,
                b_ub=np.zeros(len(zer)) if len(zer) else None,
                A_eq=pos,
                b_eq=np.zeros(len(pos)),
                bounds=[(-1, 1)] * p,
            )
            assert res.status == 0
            return -res.fun > 1e-7

        up, down = reach(1), reach(-1)
        want = {
            (True, True): exact_cell.UNDEFINED,
            (True, False): exact_cell.INF,
            (False, True): exact_cell.ZERO,
            (False, False): exact_cell.DEFINED,
        }[up, down]
        assert exact_cell.classify_pattern(4, tuple(pairs), zero) == want, (sorted(zero), pairs)


def test_nothing_is_adopted_and_the_default_is_to_leave(doc):
    assert doc["adopted"] is None and doc["decided_by"] is None
    assert doc["default"] == "leave"
    assert doc["conservative"]["is_a_choice"] is False
    assert doc["choices"] == list(pkg.CHOICES)


def test_page_is_the_records(doc):
    assert pkg.PAGE.read_text() == pkg.page(doc)
    assert pkg.check_pins(doc) == []


def test_the_exact_lists_are_the_closed_forms_on_three(doc, choice):
    assert doc["three_witness_summary"][pkg.EVERY3] is True
    for name, v in doc["three_witnesses"].items():
        assert (
            v["with_a_supported_0/0_model"] == choice["sweep"][name]["with_a_supported_0/0_model"]
        )
        assert v["a_supported_0/0_model_and_not_moving"] == []


def test_refusing_reports_only_what_dropping_reports(doc):
    listed = doc["listed_three_witness_tables"]
    assert listed[pkg.SUBSET] == listed["tables"]
    assert all(
        n == listed["tables"] for n in listed["decides_as_the_choice_records_function_on"].values()
    )
    for v in doc["four_witnesses"].values():
        assert v["a_report_of_refuse_tolerant_that_drop_tolerant_does_not_give"] == []
        # with no well-supported 0/0 model the two decide the same
        assert set(v["replicates_the_options_decide_differently"]) <= set(
            v["with_a_supported_0/0_model"]
        )


def test_the_gates_on_the_first_listed_tables(choice):
    got = pkg.listed_three(choice, 6)
    assert got["tables"] == 6 and got[pkg.SUBSET] == 6
    assert set(got["decides_as_the_choice_records_function_on"].values()) == {6}


def test_four_witness_tables_with_a_0_0_decide_as_recorded(doc):
    for v in doc["four_witnesses"].values():
        for t in v["listed"][:2]:
            table = np.array(t["table"])
            assert pkg._undefined(pkg.supported(table)) > 0
            again = json.loads(pkg.dump(pkg.four(table)))
            assert again == {k: t[k] for k in again}
            assert not exact_gate.lc_gated_refuse_exact(table).bounded


def test_rule_none_with_no_tolerance_is_the_registered_gate(choice):
    for row in choice["listed"]["rows"][:4]:
        table = np.array(row["table"])
        reg = diagnostics.lc_gated(table)
        got = exact_gate.gate(table, "none", "lc_gated", diagnostics.DELTA_BIC, 0.0, {})
        assert (got.point, got.lo, got.hi) == (reg.point, reg.lo, reg.hi)
    with pytest.raises(ValueError):
        exact_gate.gate(np.array(choice["listed"]["rows"][0]["table"]), "other", "x", 6.0, 0.0, {})


def test_upper_bound_is_clopper_pearson():
    assert pkg.upper_bound(0, 0) is None
    assert pkg.upper_bound(3, 3) == 1.0
    assert pkg.upper_bound(0, 76) == pytest.approx(1 - 0.05 ** (1 / 76), abs=1e-12)


def test_plan_prints_steps_for_every_choice(doc):
    for c in pkg.CHOICES:
        assert pkg.steps(c, doc)
    with pytest.raises(ValueError):
        pkg.steps("adopt", doc)


def test_apply_writes_new_files_only_and_signs_nothing(doc, tmp_path, choice):
    with pytest.raises(SystemExit):
        pkg.apply("new_name:refuse_tolerant", " ", tmp_path, doc)  # no owner
    with pytest.raises(SystemExit):
        pkg.apply("change_in_place:drop_tolerant", "x", tmp_path, doc)  # not by a script
    with pytest.raises(SystemExit):
        pkg.apply("adopt", "x", tmp_path, doc)
    assert not any(tmp_path.iterdir())

    written = pkg.apply("new_name:refuse_tolerant", "A Person", tmp_path, doc)
    rels = sorted(Path(w).relative_to(tmp_path).as_posix() for w in written)
    assert rels == sorted([*pkg.APPLIED.values(), pkg.ENTRY])
    text = (tmp_path / pkg.ENTRY).read_text()
    assert "A Person" in text and "D___" in text and "DATE" in text
    with pytest.raises(SystemExit):  # it edits no file that exists
        pkg.apply("new_name:drop_tolerant", "A Person", tmp_path, doc)

    # the written module runs as part of the package and decides as the one in scripts/
    import lacuna.estimators as est

    est.__path__.append(str(tmp_path / "src" / "lacuna" / "estimators"))
    try:
        mod = importlib.import_module("lacuna.estimators.gate_exact")
        table = np.array(choice["listed"]["rows"][0]["table"])
        a, b = mod.lc_gated_drop_exact(table), exact_gate.lc_gated_drop_exact(table)
        assert (a.point, a.lo, a.hi) == (b.point, b.lo, b.hi)
    finally:
        est.__path__.remove(str(tmp_path / "src" / "lacuna" / "estimators"))
        for name in ("lacuna.estimators.gate_exact", "lacuna.estimators.exact_cell"):
            sys.modules.pop(name, None)

    leave = tmp_path / "leave"
    assert [Path(w).name for w in pkg.apply("leave", "A Person", leave, doc)] == [pkg.ENTRY]
    assert "stays as registered" in (leave / pkg.ENTRY).read_text()


def test_the_package_changes_nothing_registered():
    """Neither module is under src/, neither option is a registered estimator."""
    from lacuna import coverage

    assert not any("exact" in k for k in coverage.PER_SET)
    for rel in pkg.APPLIED.values():
        assert not (ROOT / rel).exists()
