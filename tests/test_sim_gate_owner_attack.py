"""The two options for the indeterminate gate on worlds built to attack each (D221).

No world is run whole here. The record is the committed one; what is made again is what
takes seconds: the worlds' laws in fractions, the draws, the summaries and the exact sums
from the decisions on record, the page, and the gates on a few listed tables."""

from __future__ import annotations

import json
import math
import sys
from fractions import Fraction as F
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import sim_gate_exact_cell as exact_cell  # noqa: E402
import sim_gate_owner_attack as atk  # noqa: E402
import sim_gate_owner_package as pkg  # noqa: E402

from lacuna.estimators import diagnostics  # noqa: E402


@pytest.fixture(scope="module")
def doc() -> dict:
    return json.loads(atk.OUT.read_text())


def test_nothing_is_adopted_and_the_default_is_to_leave(doc):
    assert doc["adopted"] is None and doc["decided_by"] is None
    assert doc["default"] == "leave"
    assert set(doc["seeded"]) == set(atk.WORLDS)
    assert doc["reps"] == atk.REPS and doc["seed"] == atk.SEED


def test_the_worlds_are_not_registered_scenarios_and_no_option_is_an_estimator():
    from lacuna import coverage
    from lacuna.sim import SCENARIOS

    assert not set(atk.WORLDS) & set(SCENARIOS)
    assert not any("exact" in k or "tolerant" in k for k in coverage.PER_SET)
    for rel in pkg.APPLIED.values():
        assert not (ROOT / rel).exists()


def test_every_world_is_a_probability_and_the_family_has_one_observed_law(doc):
    for w in atk.WORLDS.values():
        p = w.probs()
        assert sum(p) == 1 and all(c >= 0 for c in p)
    assert atk.family_has_one_observed_law()
    assert doc["family"]["the_same_observed_law_in_every_world"] is True
    shares = [atk.WORLDS[n].probs()[0] for n in atk.FAMILY]
    assert len(set(shares)) == len(shares) and F(0) in shares
    # the expected count seen is the same in the three seeded worlds
    seen = {atk.WORLDS[n].n_actions * (1 - atk.WORLDS[n].probs()[0]) for n in atk.FAMILY}
    assert len(seen) == 1
    # a leak world is not of the family: its law fills a cell the family leaves empty
    assert atk.WORLDS["reach_unseen_leak"].observed_law()[3] > 0
    assert atk.WORLDS["reach_all_seen_leak"].observed_law()[5] > 0


def test_given_the_count_seen_a_table_has_one_probability_in_every_family_world():
    """The statement of section 2, on every table of the family with four actions seen."""
    worlds = [atk.WORLDS[n] for n in atk.FAMILY]
    tables = [t for t in atk.exact_tables(4) if sum(t) == 4]
    assert tables
    for t in tables:
        cond = set()
        for w in worlds:
            p = w.probs()
            n = 6
            seen = math.comb(n, 4) * (1 - p[0]) ** 4 * p[0] ** (n - 4)
            if seen == 0:  # nothing is unseen in this world: six actions give six seen
                n, seen = 4, F(1)
            cond.add(atk.probability(t, n, p) / seen)
        assert len(cond) == 1


def test_the_models_missing_cell_is_0_0_on_every_family_table():
    pairs = ((0, 1), (0, 2))
    for name in atk.FAMILY:
        t = [0, *[1 if c > 0 else 0 for c in atk.WORLDS[name].observed_law()]]
        assert exact_cell.classify(t, pairs) == exact_cell.UNDEFINED
    assert exact_cell.classify([0, 1, 1, 1, 1, 1, 0, 1], pairs) == exact_cell.INF
    assert exact_cell.classify([0, 1, 1, 1, 0, 1, 1, 1], pairs) == exact_cell.ZERO


def test_page_is_the_records(doc):
    assert atk.PAGE.read_text() == atk.page(doc)
    assert atk.check_pins(doc) == []


def test_the_seed_draws_the_tables_on_record(doc):
    for name, w in doc["seeded"].items():
        full = atk.draws(name, w["reps"], doc["seed"])
        assert [[0, *t[1:]] for t in full] == [r["table"] for r in w["rows"]]
        assert [sum(t) for t in full] == [r["n_true"] for r in w["rows"]]
        assert all(r["n_true"] == w["n_actions"] for r in w["rows"])


def test_a_report_of_refuse_tolerant_is_a_report_of_drop_tolerant(doc):
    for w in doc["seeded"].values():
        c = w["consequences"]
        assert c["a_report_of_refuse_tolerant_that_drop_tolerant_does_not_give"] == 0
        for r in w["rows"]:
            d = r["decision"]
            if d["supported_0/0"] == 0:  # no such model: the two decide the same
                assert d["refuse_tolerant"] == d["drop_tolerant"] == d["tolerance_alone"]
            else:
                assert d["refuse_tolerant"] == "0/0"
    tables, decisions = atk.exact_rows(doc["exact"])
    for d in decisions:
        assert not (d["refuse_tolerant"] == atk.REPORTS and d["drop_tolerant"] != atk.REPORTS)


def test_the_floor_and_every_gate_are_in_every_table(doc):
    for w in [*doc["seeded"].values(), *doc["exact"]["worlds"].values()]:
        assert list(w["estimators"]) == list(atk.ROWS)
        floor = w["estimators"]["union_bound"]
        assert floor["coverage"] == 1.0 and floor["unbounded_rate"] == 1.0
    text = atk.PAGE.read_text()
    for row in ("trust_trace", "union_count", "union_bound"):
        assert text.count(f"| `{row}` |") == len(doc["seeded"]) + len(doc["exact"]["worlds"])


def test_the_exact_sums_are_made_again_from_the_decisions_on_record(doc):
    exact = doc["exact"]
    tables, decisions = atk.exact_rows(exact)
    assert tables == atk.exact_tables(exact["n_max"]) and len(tables) == exact["tables"]
    for name, w in exact["worlds"].items():
        assert json.loads(atk.dump(atk.exact_world(name, w["n_actions"], tables, decisions))) == w


def test_section_4_is_made_again_from_the_decisions_on_record(doc):
    again = atk.resummarise(json.loads(atk.OUT.read_text()))
    assert again == doc
    for w in doc["seeded"].values():
        c = w["consequences"]
        assert (
            c["of_the_outside_truth_above_the_upper_end"]
            + c["of_the_outside_truth_below_the_lower_end"]
            == c["of_those_the_truth_is_outside"]
        )


def test_the_leak_sentences_count_the_tables_beside_the_0_0(doc):
    for name, cell in (("reach_unseen_leak", 4), ("reach_all_seen_leak", 6)):
        rows = [r for r in doc["seeded"][name]["rows"] if r["table"][cell] > 0]
        text = atk._beside(doc["seeded"], name, cell)
        assert f"filled on {len(rows)} of" in text and text in atk.PAGE.read_text()
        # where the cell is filled the model's missing cell is not 0/0
        t = [0, 1, 1, 1, 0, 1, 0, 1]
        t[cell] = 1
        assert exact_cell.classify(t, ((0, 1), (0, 2))) != exact_cell.UNDEFINED


def test_the_worlds_do_what_they_were_built_for(doc):
    """Not a number of the page: the direction of each attack, so that a record in which
    an attack did not bite cannot be committed under this page's words."""
    unseen = doc["seeded"]["reach_unseen"]["consequences"]
    assert unseen["of_those_the_truth_is_outside"] > 0
    assert unseen["of_those_the_truth_is_inside"] < unseen["of_those_the_truth_is_outside"]
    seen = doc["seeded"]["reach_all_seen"]["consequences"]
    assert seen["of_those_the_truth_is_inside"] > seen["of_those_the_truth_is_outside"]
    # with nothing unseen an interval can only miss by starting above the count seen
    assert seen["of_the_outside_truth_above_the_upper_end"] == 0
    assert unseen["of_the_outside_truth_below_the_lower_end"] == 0
    est = doc["seeded"]["reach_unseen"]["estimators"]
    assert est["refuse_tolerant"]["coverage"] > est["drop_tolerant"]["coverage"]


def test_the_gates_on_listed_tables_decide_as_recorded(doc):
    for name in ("reach_unseen", "near_complete_trace"):
        for r in doc["seeded"][name]["rows"][:2]:
            assert json.loads(atk.dump(atk.decide(r["table"]))) == r["decision"]


def test_the_registered_gate_handed_lcs_answer_is_the_registered_gate(doc):
    """`decide` runs `diagnostics.lc_gated` with the latent-class answer of the table given
    to it; the function as registered, with its own fit, decides the same."""
    for r in doc["seeded"]["reach_unseen"]["rows"][:2]:
        table = np.array(r["table"])
        reg = diagnostics.lc_gated(table)
        word = atk.REASONS[reg.detail["refused"]] if "refused" in reg.detail else atk.REPORTS
        assert word == r["decision"]["registered"]
        if word == atk.REPORTS:
            assert [reg.point, reg.lo, reg.hi] == r["decision"]["lc"]
    assert diagnostics.latent_class.__module__ == "lacuna.estimators.latent_class"


def test_one_sided_limits_are_clopper_pearson():
    assert atk.clopper_pearson(0, 0) is None
    lo, hi = atk.clopper_pearson(0, 76)
    assert lo == 0.0 and hi == pytest.approx(pkg.upper_bound(0, 76), abs=1e-6)
    lo, hi = atk.clopper_pearson(76, 76)
    assert hi == 1.0 and lo == pytest.approx(0.05 ** (1 / 76), abs=1e-6)


def test_criteria_lead_to_choices_of_the_package(doc, capsys):
    assert set(doc["criteria"]) == set(atk.CRITERIA)
    for name, c in doc["criteria"].items():
        assert c["choice"] in pkg.CHOICES
        text = atk.show_criterion(name, doc)
        assert c["choice"] in text and "nothing is adopted" in text
    with pytest.raises(SystemExit):
        atk.show_criterion("adopt", doc)
    assert atk.main(["--criterion", "never_report_on_a_0/0"]) == 0
    assert "new_name:refuse_tolerant" in capsys.readouterr().out


def test_show_table_prints_and_writes_nothing(doc):
    before = atk.OUT.read_bytes(), atk.PAGE.read_bytes()
    text = atk.show_table("0,10,10,40,0,10,0,40")
    assert "0/0" in text and "refuse_tolerant: refuses (0/0)" in text
    assert "nothing is adopted" in text
    assert (atk.OUT.read_bytes(), atk.PAGE.read_bytes()) == before
    with pytest.raises(ValueError):
        atk.show_table("0,1,2")


def test_the_packages_draft_entry_states_the_criterion(doc, tmp_path):
    """`sim_gate_owner_package.py --apply CHOICE --criterion NAME` (D221)."""
    pdoc = json.loads(pkg.OUT.read_text())
    assert pkg.attack_criteria() == doc["criteria"]
    with pytest.raises(SystemExit):  # a criterion that leads to the other option
        pkg.apply(
            "new_name:drop_tolerant", "A Person", tmp_path, pdoc, criterion="never_report_on_a_0/0"
        )
    with pytest.raises(SystemExit):
        pkg.apply("new_name:drop_tolerant", "A Person", tmp_path, pdoc, criterion="no such")
    assert not any(tmp_path.iterdir())

    crit = "no_report_given_up_unless_shown_wrong"
    pkg.apply("new_name:drop_tolerant", "A Person", tmp_path, pdoc, criterion=crit)
    text = (tmp_path / pkg.ENTRY).read_text()
    against = doc["criteria"][crit]["against"][0]
    assert crit in text and "D___" in text and "docs/SIM-GATE-OWNER-ATTACK.md" in text
    assert f"`{against['world']}`" in text
    assert f"outside {against['of_those_the_truth_is_outside']}" in text

    # without a criterion the draft leaves it blank and still shows both sides
    other = tmp_path / "other"
    pkg.apply("new_name:refuse_tolerant", "A Person", other, pdoc)
    text = (other / pkg.ENTRY).read_text()
    assert "to be for: ___" in text and "`reach_all_seen`" in text

    leave = tmp_path / "leave"
    pkg.apply("leave", "A Person", leave, pdoc, criterion="nothing_changes_without_a_signature")
    assert "stays as registered" in (leave / pkg.ENTRY).read_text()


def test_the_attack_record_is_not_counted_among_the_packages_holders():
    pdoc = json.loads(pkg.OUT.read_text())
    assert pkg.pin_holders() == pdoc["records_that_pin_a_file_of_src"]
    assert "D221" in pkg._also_pinned("src/lacuna/estimators/diagnostics.py")
    assert pkg._also_pinned("src/lacuna/sim.py") == ""
