"""What each option for the indeterminate gate costs, on more worlds and against the floor (D227).

No world is run whole here. The record is the committed one; what is made again is what
takes seconds: the worlds' laws in fractions, the draws, the summaries, the ledger against
the floor, the exact sums and the trade from the decisions on record, the page, and the
gates on a few listed tables."""

from __future__ import annotations

import json
import sys
from fractions import Fraction as F
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import sim_gate_owner_attack as atk  # noqa: E402
import sim_gate_owner_consequences as cons  # noqa: E402
import sim_gate_owner_package as pkg  # noqa: E402


@pytest.fixture(scope="module")
def doc() -> dict:
    return json.loads(cons.OUT.read_text())


@pytest.fixture(scope="module")
def attack() -> dict:
    return json.loads(atk.OUT.read_text())


def test_nothing_is_adopted_and_the_default_is_to_leave(doc):
    assert doc["adopted"] is None and doc["decided_by"] is None
    assert doc["default"] == "leave"
    assert set(doc["seeded"]) == set(cons.WORLDS)
    assert doc["reps"] == cons.REPS and doc["seed"] == cons.SEED
    assert all(w["reps"] == cons.REPS for w in doc["seeded"].values())


def test_the_worlds_are_not_registered_scenarios_and_no_option_is_an_estimator():
    from lacuna import coverage
    from lacuna.sim import SCENARIOS

    assert not set(cons.WORLDS) & set(SCENARIOS)
    assert not set(cons.WORLDS) & set(atk.WORLDS)
    assert not any("exact" in k or "tolerant" in k for k in coverage.PER_SET)
    for rel in pkg.APPLIED.values():
        assert not (ROOT / rel).exists()


def test_every_world_is_a_probability_and_every_pair_has_one_observed_law(doc):
    for w in cons.WORLDS.values():
        p = w.probs()
        assert len(p) == 1 << w.k and sum(p) == 1 and all(c >= 0 for c in p)
    for name, (u, a) in cons.PAIRS.items():
        assert cons.pair_has_one_observed_law((u, a))
        assert doc["pairs_with_one_observed_law"][name] is True
        assert cons.world_of(u).probs()[0] > 0 and cons.world_of(a).probs()[0] == 0
    # the scaled worlds are D221's with another count of actions and nothing else
    for scaled, first in (
        ("reach_unseen_n40", "reach_unseen"),
        ("reach_unseen_n800", "reach_unseen"),
        ("reach_all_seen_n22", "reach_all_seen"),
        ("reach_all_seen_n440", "reach_all_seen"),
    ):
        assert cons.WORLDS[scaled].probs() == atk.WORLDS[first].probs()
        assert cons.WORLDS[scaled].n_actions != atk.WORLDS[first].n_actions
    # the two worlds not of the family leave no cell empty by construction
    for name in ("hidden_class_filled", "independent_sparse_third"):
        assert doc["seeded"][name]["cells_empty_by_construction"] == []
        assert all(c > 0 for c in cons.WORLDS[name].probs())
    # a pair that is not a pair is seen
    assert not cons.pair_has_one_observed_law(("reach_unseen", "hidden_class_filled"))


def test_the_draws_are_not_d221s_and_are_the_records(doc):
    for name, w in doc["seeded"].items():
        full = cons.draws(name, w["reps"], doc["seed"])
        rows = cons.rows_of(w)
        assert [[0, *t[1:]] for t in full] == [r["table"] for r in rows]
        assert all(sum(t) == w["n_actions"] for t in full)
        assert w["seed"][1] >= cons.STREAM > len(atk.WORLDS)


def test_page_is_the_records_and_pins_hold(doc):
    assert cons.PAGE.read_text() == cons.page(doc)
    assert all(atk.sha256(rel) == was for rel, was in doc["pins"].items())
    assert cons.ATTACK in doc["pins"] and "scripts/sim_gate_owner_attack.py" in doc["pins"]


def test_summaries_ledger_and_counts_are_made_again_from_the_decisions_on_record(doc):
    for w in doc["seeded"].values():
        again = json.loads(atk.dump(cons.summarised(cons.rows_of(w))))
        for key, v in again.items():
            assert v == w[key], key


def test_the_floor_is_in_every_table_and_every_ledger_row_counts_every_table(doc):
    worlds = {**doc["worlds_of_D221"], **doc["seeded"]}
    assert set(doc["worlds_of_D221"]) == set(atk.WORLDS)
    for w in worlds.values():
        assert list(w["ledger"]) == list(atk.ROWS)
        for key, c in w["ledger"].items():
            n = sum(v for k, v in c.items() if k != "vs_union_bound")
            assert n == w["reps"], key
        floor = w["ledger"]["union_bound"]
        assert floor["unbounded_right"] == w["reps"] and floor["vs_union_bound"] == "the floor"
        # a refusal is the floor: a gate has no upper end exactly where it refuses
        for g in atk.GATES:
            c, d = w["ledger"][g], w["consequences"]["decisions"][g]
            assert c["bounded_right"] + c["bounded_wrong"] <= d["reports"]
    for w in doc["seeded"].values():
        assert list(w["estimators"]) == list(atk.ROWS)
        assert w["estimators"]["union_bound"]["coverage"] == 1.0
    text = cons.PAGE.read_text()
    for row in ("trust_trace", "union_count", "union_bound"):
        # section 2 once a world added, section 4 once a world of either record
        assert text.count(f"| `{row}` |") == len(doc["seeded"]) + len(worlds)


def test_the_ledger_of_d221s_worlds_is_its_records(doc, attack):
    for name, w in attack["seeded"].items():
        mine = doc["worlds_of_D221"][name]
        assert mine["consequences"] == w["consequences"]
        for g in atk.ROWS:
            c = mine["ledger"][g]
            covered = (c["bounded_right"] + c["unbounded_right"]) / w["reps"]
            assert round(covered, 4) == w["estimators"][g]["coverage"]


def test_the_two_options_differ_only_where_refuse_tolerant_refuses_for_a_0_0(doc):
    """What section 5 rests on: the trade reads the 0/0 tables and nothing else."""
    for w in [*doc["seeded"].values(), *doc["worlds_of_D221"].values()]:
        assert w["options_differ_on_a_table_without_a_0/0"] == 0
        c = w["consequences"]
        assert c["a_report_of_refuse_tolerant_that_drop_tolerant_does_not_give"] == 0
    assert all(str(t["tables_left_out"]) == "0" for t in doc["trade"].values())


def test_break_even_is_where_the_two_costs_are_equal(doc):
    assert set(doc["trade"]) == {*cons.PAIRS, cons.EXACT_PAIR}
    for t in doc["trade"].values():
        u, a = cons._rates_of(t)
        for c in cons.COSTS:
            b = cons.break_even(u, a, F(c))
            on_record = t["break_even"][str(c)]
            assert on_record["cheaper"] == b["cheaper"]
            if b["prior"] is None:
                assert on_record["prior"] is None
                at = cons.costs(u, a, F(c), F(1, 2))
                word = b["cheaper"].split(" ")[0]
                if word in at:
                    assert at[word] <= at[next(k for k in at if k != word)]
                continue
            assert F(on_record["prior"]["fraction"]) == b["prior"] and 0 < b["prior"] < 1
            at = cons.costs(u, a, F(c), b["prior"])
            assert at["refuse_tolerant"] == at["drop_tolerant"]
            below = cons.costs(u, a, F(c), b["prior"] / 2)
            first = b["cheaper"].split(" ")[0]
            assert below[first] < below[next(k for k in below if k != first)]


def test_break_even_on_made_up_rates():
    u = {"right": F(1, 10), "wrong": F(9, 10)}
    a = {"right": F(1), "wrong": F(0)}
    assert cons.break_even(u, a, F(1))["prior"] == F(5, 9)
    assert cons.break_even(u, a, F(0))["cheaper"] == "drop_tolerant at every prior"
    never = {"right": F(0), "wrong": F(1, 2)}
    assert cons.break_even(u, never, F(1))["cheaper"] == "refuse_tolerant at every prior"
    assert cons.nominal_prior(F(0), F(1)) == F(1, 20)
    assert cons.nominal_prior(F(1), F(1)) == F(1)
    assert cons.nominal_prior(F(0), F(9, 10)) is None


def test_the_exact_part_and_the_trade_are_made_again_from_the_two_records(doc, attack):
    again = json.loads(atk.dump(cons.build(doc["seeded"], attack)))
    for key in ("worlds_of_D221", "exact", "trade", "pairs_with_one_observed_law"):
        assert again[key] == doc[key], key


def test_the_exact_grid_holds_d221s_exact_worlds_and_the_floor(doc, attack):
    grid = doc["exact"]["grid"]
    assert len(grid) == len(cons.EXACT_NS) * len(cons.SHARES)
    for name, w in attack["exact"]["worlds"].items():
        mine = grid[f"{w['n_actions']}:{w['unseen_share']}"]["rows"]
        for key, e in w["estimators"].items():
            assert mine[key]["cover"] == pytest.approx(e["coverage"], abs=2e-6), (name, key)
            bounded = mine[key]["bounded_right"] + mine[key]["bounded_wrong"]
            assert bounded == pytest.approx(1 - e["unbounded_rate"], abs=3e-6), (name, key)
    for pt in grid.values():
        floor = pt["rows"]["union_bound"]
        assert floor["cover"] == 1.0 and floor["bounded_right"] == floor["bounded_wrong"] == 0
        # with nothing unseen the count seen is the truth; otherwise it is short unless
        # every action happened to be seen
        if pt["unseen_share"] == "0":
            assert pt["rows"]["union_count"]["cover"] == 1.0
        else:
            assert pt["rows"]["union_count"]["cover"] < 1.0
    # the family's law is D221's
    assert cons.family_probs(F(9, 20)) == atk.WORLDS["reach_unseen"].probs()
    assert cons.family_probs(F(0)) == atk.WORLDS["reach_all_seen"].probs()


def test_the_gates_on_listed_tables_decide_as_recorded(doc):
    for name in ("reach4_unseen", "hidden_class_filled"):
        w = doc["seeded"][name]
        for r in cons.rows_of(w)[:2]:
            line = cons._line({**r, "decision": atk.decide(r["table"])})
            assert json.loads(atk.dump(line)) == w["rows"][r["rep"]]


def test_tradeoff_prints_the_owners_values_and_chooses_nothing(doc, capsys):
    assert cons.main(["--tradeoff", "--cost", "19", "--prior", "1/20"]) == 0
    out = capsys.readouterr().out
    assert "nothing is adopted" in out
    for name in doc["trade"]:
        assert f"{name} (" in out
    assert cons.main(["--tradeoff", "--cost", "1", "--prior", "0.5", "--pair", "reach_n110"]) == 0
    out = capsys.readouterr().out
    assert "reach_n110 (" in out and "reach4_n110" not in out
    for bad in (
        ["--tradeoff"],
        ["--tradeoff", "--cost", "1"],
        ["--tradeoff", "--cost", "1", "--prior", "2"],
        ["--tradeoff", "--cost", "-1", "--prior", "0"],
        ["--tradeoff", "--cost", "x", "--prior", "0"],
        ["--tradeoff", "--cost", "1", "--prior", "0", "--pair", "adopt"],
    ):
        with pytest.raises(SystemExit):
            cons.main(bad)
    # at prior 0 nothing is unseen and at prior 1 the world with an unseen share is the case
    for r in cons.tradeoff_rows(doc, F(19), F(0)):
        t = doc["trade"][r["pair"]]["of_all_tables"]["no_unseen_world"]
        assert r["refuse_tolerant"] == F(t["right"]) and r["drop_tolerant"] == 19 * F(t["wrong"])


def test_the_package_drafts_the_trade_and_its_holders_are_its_records(doc, tmp_path):
    pdoc = json.loads(pkg.OUT.read_text())
    # the later records are not in the package's list of holders, which stays its record's
    assert pkg.pin_holders() == pdoc["records_that_pin_a_file_of_src"]
    assert "(D227)" in pkg._also_pinned("src/lacuna/estimators/diagnostics.py")
    assert "(D221)" in pkg._also_pinned("src/lacuna/estimators/diagnostics.py")
    blank = pkg.entry("leave", "A Person", pdoc)
    assert "**The trade**" in blank and "to be spared one wrong one: ___" in blank
    filled = pkg.entry("new_name:refuse_tolerant", "A Person", pdoc, None, "19", "1/20")
    rows = cons.tradeoff_rows(doc, F(19), F(1, 20))
    n = sum(r["cheaper"] == "refuse_tolerant" for r in rows)
    assert f"`refuse_tolerant` is the cheaper on {n} of {len(rows)} pairs" in filled
    assert "given up: 19." in filled and "same tables: 1/20." in filled
    other = pkg.entry("new_name:drop_tolerant", "A Person", pdoc, None, "19", "1/20")
    assert (
        f"`drop_tolerant` is the cheaper on {len(rows) - n} of {len(rows)} pairs" in other
        or any(r["cheaper"] == "neither" for r in rows)
    )
    with pytest.raises(SystemExit):
        pkg.entry("leave", "A Person", pdoc, None, "19", None)
    with pytest.raises(SystemExit):
        pkg.apply("leave", "A Person", tmp_path, pdoc, None, "19", "3")
    assert not list(tmp_path.iterdir())  # refused before anything was written
    written = pkg.apply("leave", "A Person", tmp_path, pdoc, None, "19", "1/20")
    assert [Path(w).name for w in written] == [pkg.ENTRY]
    assert "D___" in (tmp_path / pkg.ENTRY).read_text()
    assert pkg.PAGE.read_text() == pkg.page(pdoc)


def test_check_passes_on_the_tree():
    assert cons.check(listed=1) == []
