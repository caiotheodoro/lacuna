"""Study 7S before and after its runs: the plan, the added rows, the registration."""

import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
S7S = ROOT / "artifacts" / "study7s"
sys.path.insert(0, str(ROOT / "scripts"))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


runs7 = _load("study7s_runs")
runs6 = _load("study6s_runs")
s7 = _load("study7s_lib")


def test_the_conditions_are_study_6s_argument_for_argument():
    for cond, spec in runs7.CONDITIONS.items():
        theirs = runs6.CONDITIONS[cond]
        assert {k: v for k, v in spec.items() if k != "runs"} == {
            k: v for k, v in theirs.items() if k != "runs"
        }
    assert (runs7.ENV, runs7.SESSIONS, runs7.LANES, runs7.LEAD) == (
        runs6.ENV, runs6.SESSIONS, runs6.LANES, runs6.LEAD,
    )  # fmt: skip
    a = runs7.argv(runs7.plan()[0], Path("x"))
    b = runs6.argv({**runs7.plan()[0]}, Path("x"))
    assert a[2:-1] == b[2:-1]  # everything but the interpreter, the driver and the port


def test_the_plan_is_96_runs_that_share_nothing_with_each_other_or_an_earlier_study():
    plan = runs7.plan()
    assert len(plan) == 96 and not runs7.plan_problems(plan)
    assert sum(r["condition"] == "q1" for r in plan) == 60
    assert sum(r["condition"] == "q3" for r in plan) == 36

    def seeds(rows, sessions):
        return {s for r in rows for s in range(r["seed0"], r["seed0"] + sessions)}

    mine = seeds(plan, runs7.SESSIONS)
    others = [runs6.plan(), runs6.plan(pilot=True), runs7.plan(pilot=True)]
    for other in others:
        assert not mine & seeds(other, runs6.SESSIONS)
        assert not {r["seed"] for r in plan} & {r["seed"] for r in other}
    for lane in range(runs7.LANES):
        conds = [r["condition"] for r in plan if r["lane"] == lane]
        assert (conds.count("q1"), conds.count("q3")) == (15, 9)
    assert not {runs7.KERNEL_PORT + i for i in range(4)} & {runs6.KERNEL_PORT + i for i in range(4)}


def _record(tables, actions, union, lo, hi):
    est = {"point": (lo + hi) / 2, "lo": lo, "hi": hi, "covers": lo <= actions <= hi,
           "bounded": True, "abs_error": 0, "error": 0.0, "detail": {"phi": 1.0}}  # fmt: skip
    return {"tables": {"a": tables}, "actions": actions, "union_count": union,
            "estimates": {"ll_sa_hom": est}}  # fmt: skip


def test_the_rules_are_the_registered_ones_and_use_only_the_count_seen():
    r = s7.add_rows(_record([0, 20, 20, 40, 9, 30, 30, 60], 230, 209, 215, 240))
    ratio, add = r["estimates"]["rule_ratio"], r["estimates"]["rule_add"]
    assert (ratio["lo"], ratio["hi"]) == (209, round(1.2 * 209, 3))
    assert (add["lo"], add["hi"]) == (209, 259)
    assert ratio["covers"] and add["covers"]
    far = s7.add_rows(_record([0, 20, 20, 40, 9, 30, 30, 60], 300, 209, 215, 240))
    assert not far["estimates"]["rule_ratio"]["covers"]
    assert not far["estimates"]["rule_add"]["covers"]


def test_the_gate_keeps_the_interval_when_quiet_and_drops_the_upper_end_when_fired():
    quiet = s7.add_rows(_record([0, 20, 20, 40, 9, 30, 30, 60], 230, 209, 215, 240))
    assert quiet["fit_check"]["fires"] is False
    g, p = quiet["estimates"]["ll_sa_hom_gated"], quiet["estimates"]["ll_sa_hom"]
    assert (g["lo"], g["hi"], g["covers"]) == (p["lo"], p["hi"], p["covers"])
    loud = s7.add_rows(_record([0, 40, 40, 20, 9, 10, 10, 80], 300, 209, 215, 240))
    assert loud["fit_check"]["fires"] is True
    g = loud["estimates"]["ll_sa_hom_gated"]
    assert g["hi"] == "inf" and not g["bounded"] and g["covers"] and g["lo"] == 209
    nothing = s7.add_rows(_record([0, 0, 0, 124, 0, 0, 0, 176], 300, 300, 300, 301))
    assert nothing["fit_check"]["fires"] is None and not s7.fires(nothing)
    assert nothing["estimates"]["ll_sa_hom_gated"]["bounded"]


def test_fisher_one_sided_against_a_table_worked_by_hand():
    # [[3, 1], [1, 3]]: P(X >= 3) = (C(4,3) C(4,1) + C(4,4) C(4,0)) / C(8,4) = 17 / 70
    assert s7.fisher_greater(3, 1, 1, 3) == pytest.approx(17 / 70)
    assert s7.fisher_greater(0, 5, 5, 0) == 1.0
    assert s7.fisher_greater(5, 0, 0, 5) == pytest.approx(1 / math.comb(10, 5))
    assert s7.fisher_greater(0, 0, 2, 3) == 1.0


def test_one_holm_correction_covers_every_test():
    fam = s7.family({"a": 0.01, "b": 0.02, "c": 0.5})
    assert fam["a"]["p_holm"] == pytest.approx(0.03) and fam["a"]["below_alpha"]
    assert fam["b"]["p_holm"] == pytest.approx(0.04) and fam["b"]["below_alpha"]
    assert not fam["c"]["below_alpha"]
    assert s7.family({"a": 0.02, "b": 0.03, "c": 0.04})["c"]["p_holm"] == pytest.approx(0.06)


def test_the_design_figures_are_what_study_6s_records_give():
    design = _load("study7s_design")
    assert (S7S / "design-6s.json").read_text() == json.dumps(
        design.build(), indent=1, sort_keys=True
    ) + "\n"


def test_the_prediction_basis_in_the_registration_is_in_the_design_file():
    c = json.loads((S7S / "design-6s.json").read_text())["conditions"]
    text = " ".join((ROOT / "docs" / "PREREG-STUDY7S.md").read_text().split())
    f1, f3 = c["q1"]["fit_check"], c["q3"]["fit_check"]
    assert f"Basis: {f1['fired']} of {f1['runs']} " in text
    assert f"Basis: {f3['fired']} of {f3['runs']} against {f1['fired']} of {f1['runs']}" in text
    assert (
        f"{f3['primary_missed_when_fired'][0]} missed of {f3['primary_missed_when_fired'][1]} "
        f"fired, {f3['primary_missed_when_quiet'][0]} missed of "
        f"{f3['primary_missed_when_quiet'][1]} quiet"
    ) in text
    g = c["q3"]["gate"]
    assert f"Basis: {g['answered_covered']} of {g['answered']} " in text
    h = c["q1"]["head_to_head_rules"]
    assert f"{h['rule_add']['interval_score']['primary_better']} of {h['rule_add']['runs']}" in text
    assert f"{h['rule_ratio']['interval_score']['primary_better']} of 149" in text
    cov = c["q1"]["covered_of_analysed"]
    assert f"coverage was {cov['ll_sa_hom']}, {cov['rule_add']} and {cov['rule_ratio']}" in text
    h3 = c["q3"]["head_to_head_rules"]
    assert (
        f"Basis: {h3['rule_add']['interval_score']['primary_better']} of 35 and "
        f"{h3['rule_ratio']['interval_score']['primary_better']} of 35"
    ) in text


def test_the_registration_was_frozen_before_the_runs_and_not_edited():
    reg = json.loads((S7S / "registered.json").read_text())
    assert set(reg["files_sha256"]) == set(runs7.FILES_HASHED)
    for rel, want in reg["files_sha256"].items():
        assert hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() == want, rel
    assert reg["plan"] == runs7.plan()
