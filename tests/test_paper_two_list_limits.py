"""The paper's limitation on the two-list interval under its own model and with lists
that are not independent (docs/DECISIONS.md D201; the findings are D183's and D193's).

The figures of the item are bound, one by one, to cells of
`artifacts/robustness/two-list-exact-coverage.json` and
`artifacts/robustness/two-list-dependence.json` by `BODY_CLAIMS` of `tests/test_paper.py`,
and `tests/test_paper_number_ledger.py` fails on a numeral of the section that no claim
binds. This file holds what those two cannot: that the item is there once and where, that
it is fenced as post hoc, that each sentence against the method is in it, that the gate
fires on a figure moved in the item, and that the README says where the finding is said.
"""

from __future__ import annotations

import json
import re

import claims_lib
import pytest
import test_paper as t

ROOT = t.ROOT
HEAD = "\\item \\textbf{The interval under its own model, and with lists that are not independent.}"
EXACT = ROOT / t.TWO_LIST
DEPENDENCE = ROOT / t.TWO_DEP


def _limits() -> str:
    return t._section(t.V1.read_text(), t.S_LIMITS)


def _item() -> str:
    body = _limits()
    assert body.count(HEAD) == 1, "the item is not in the paper's limitations exactly once"
    return body.split(HEAD, 1)[1].split("\\item ", 1)[0]


def _claims() -> list[dict]:
    return [c for c in t.BODY_CLAIMS[t.S_LIMITS] if c["source"] in (t.TWO_LIST, t.TWO_DEP)]


def test_the_item_is_in_the_limitations_once_and_is_fenced():
    item = _item()
    assert item.lstrip().startswith("Post hoc, with no criterion; no verdict, table or estimator")
    # The registered share is pointed at, not quoted again: the gates on the pass
    # (the runs set aside, the placebo beside it) have nothing new to hold here.
    assert not t.PASS.search(item)
    assert "\\S\\ref{sec:s5results}" in item


# Each is against the method or bounds what was shown, and each stays.
NEGATIVE = (
    "under its 95\\% level",
    "and not of a nominal interval doing better than nominal",
    "under the bar of 0.90",
    "A table of two lists cannot show dependence between them",
    "the misses there end below the true count",
    "an interval under its level loses to it",
    "The grids were chosen after every result was known",
    "no other interval was tried",
    "the dispersion is held fixed where the estimator estimates it",
    "bursts and shared sessions are not tables of this kind and are not listed",
)


@pytest.mark.parametrize("sentence", NEGATIVE)
def test_the_item_keeps_each_sentence_against_the_method(sentence):
    assert sentence in _item()


def test_the_floor_is_in_the_item_with_how_to_read_it():
    """AGENTS.md rule 5. The floor is named, with what it does not give."""
    item = _item()
    assert "\\texttt{union\\_bound}, which has no upper end" in item
    assert "That does not make the floor the better answer" in item
    floor = json.loads(DEPENDENCE.read_text())["floor"]
    assert floor["blocks"] == floor["blocks_where_union_bound_covers_1"], (
        "the item says the floor holds the count in each world listed"
    )
    assert sum(floor["readings"].values()) == floor["interval_readings"]


def test_the_words_that_rest_on_the_artifacts_are_true_of_them():
    """Sentences of the item that hold no figure and are still claims."""
    exact = json.loads(EXACT.read_text())
    dep = json.loads(DEPENDENCE.read_text())
    world = exact["study5"]["world"]
    # "above one in every scored run"
    assert world["phi_runs_at_1"] == 0 and world["phi_median"] > 1
    # "under its 95% level" and the level the claims call nominal
    assert exact["nominal"] == 0.95 == dep["nominal"]
    assert exact["study5"]["exact"]["phi_1"]["ll_sa_hom"]["coverage"] < exact["nominal"]
    # "holds the unscaled interval as anchor_g1": one interval under two names
    plain = exact["study5"]["exact"]["phi_1"]
    assert plain["anchor_g1"] == plain["ll_sa_hom"]
    # "in one of them": one scenario under the bar, which the sweep's draws did not show
    assert len(exact["sim_anchor_summary"]["exact_below_the_bar"]) == 1
    assert exact["sim_anchor_summary"]["simulated_below_the_bar"] == []
    # "only from ... to ...": the grid points at or above the bar are one run of the grid,
    # and the bar is the same one in both artifacts
    for name in ("ll_sa_hom", "ll_sa_hom_scaled"):
        assert dep["dependence"]["summary"][name]["those_are_one_run_of_the_grid"] is True
    assert dep["bar"] == exact["bar"] == 0.9
    # "scaled by the median dispersion": the dependence grid's scale is that median
    assert {r["phi_scaled"] for r in dep["dependence"]["rows"]} == {world["phi_median"]}
    # "at the same count and rates"
    for key in ("n", "p_logs", "p_state"):
        assert dep["world"][key] == world[key]


def test_every_figure_of_the_item_is_bound_to_one_of_the_two_artifacts():
    """No numeral of the item is a name or a bounded occurrence of the ledger: each but
    the level's 95 and the study's 5 is under a claim on one of the two artifacts."""
    body = _limits()
    start = body.index(HEAD)
    end = start + len(HEAD) + len(_item())
    bound = {claims_lib.locate(body, c["context"])[0] for c in _claims()}
    loose = [
        m.group()
        for m in re.finditer(t.NUMBER, body)
        if start <= m.start() < end and m.start() not in bound
    ]
    assert sorted(loose) == ["5", "95"], loose
    assert len(bound) == len(_claims()) >= 20


# A figure of the item moved to a value another cell of the same artifacts holds.
MOVED = (
    ("with probability 0.947, under its", "with probability 0.989, under its"),
    ("same listing gives 0.989.", "same listing gives 0.947."),
    ("it covers 0.884, under the bar", "it covers 0.908, under the bar"),
    ("two lists is 1.04.", "two lists is 1.03."),
    ("only from 0.8 to 1.1 on", "only from 0.7 to 1.1 on"),
    ("they cover 0.301 and 0.538", "they cover 0.454 and 0.538"),
    ("it: 130 of the 141 readings", "it: 11 of the 141 readings"),
    ("under 0.95 in 4 of the 4 scenarios", "under 0.95 in 3 of the 4 scenarios"),
)


@pytest.mark.parametrize("written,changed", MOVED)
def test_the_gate_fires_on_a_figure_moved_in_the_item(written, changed):
    body = _limits()
    assert body.count(written) == 1
    claims = t.BODY_CLAIMS[t.S_LIMITS]
    assert not t._body_problems(body, claims)
    assert t._body_problems(body.replace(written, changed), claims)


def _nudged(number: str) -> str:
    """The figure with its last digit one higher (or one lower, at a 9)."""
    last = int(number[-1])
    return number[:-1] + str(last + 1 if last < 9 else last - 1)


def test_each_claim_of_the_item_reads_its_cell_and_no_neighbouring_figure():
    """Moving words breaks a claim by its context alone. This asks the cell: the figure as
    written is what the cell reads, and the figure one step off in its last digit is not."""
    body = _limits()
    for claim in _claims():
        _, quoted = claims_lib.locate(body, claim["context"])
        assert t._claim_problem(claim, quoted) is None, claim["context"]
        assert t._claim_problem(claim, _nudged(quoted)), claim["context"]


def test_the_gate_fires_on_a_figure_added_to_the_item_with_no_claim():
    body = _limits()
    added = body.replace("are not listed.", "are not listed. Its coverage is 0.951.", 1)
    assert added != body
    assert any("0.951" in p for p in t._body_problems(added, t.BODY_CLAIMS[t.S_LIMITS]))


def test_the_readme_says_where_the_finding_is_said_and_that_it_repeats_itself():
    """The README said the paper did not carry the finding; it now says the paper does,
    and that the README itself says it three times. Neither sentence may outlive what
    it describes: the three places are counted here."""
    readme = " ".join((ROOT / "README.md").read_text().split())
    assert "The paper's text does not say this yet." not in readme
    assert "The paper's limitations say this and the dependence finding below" in readme
    assert "This file says the finding in three places" in readme
    assert "They repeat one another and none is the source; the two artifacts are." in readme
    places = (
        "That interval is not a nominal interval doing better than nominal (D183, post hoc",
        "<!-- two-list-exact:begin",
        "**The two-list interval under its own model, and off it.**",
    )
    for place in places:
        assert readme.count(place) == 1, place
