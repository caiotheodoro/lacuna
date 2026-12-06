"""Study 6's decisions taken together (D160): nothing answered, nothing held, and the
arithmetic is the matrix's.

`scripts/study6_whatif.py` reads the tables of `scripts/study6_decisions.py` and works
out what sets of answers would bring. These tests hold it to five things: it answers and
ranks nothing; `--set` writes nothing; its counts of sets are what a plain enumeration
gives; its chain reduces to the matrix's independent figure and is exact on small cases;
and its files are what the committed inputs give.
"""

from __future__ import annotations

import itertools
import json
import math
import random
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study5_lib as lib  # noqa: E402
import study6_decisions as dm  # noqa: E402
import study6_registration as sr  # noqa: E402
import study6_runs as s6  # noqa: E402
import study6_whatif as wi  # noqa: E402


@pytest.fixture(scope="module")
def built() -> dict:
    return wi.build()


@pytest.fixture(scope="module")
def doc() -> dict:
    return wi.egp.load_compressed_json(wi.OUT.read_text(), str(wi.OUT))


def _keys(node) -> set[str]:
    if isinstance(node, dict):
        return set(node) | {k for v in node.values() for k in _keys(v)}
    if isinstance(node, list):
        return {k for v in node for k in _keys(v)}
    return set()


def test_the_committed_file_is_what_the_committed_inputs_give(built):
    assert wi.OUT.read_text() == wi.egp.dumps_compressed_ordered(built)
    assert wi.DOC.read_text() == wi.render(built)
    for name, digest in built["inputs_sha256"].items():
        assert s6.sha256_file(ROOT / name) == digest, name


def test_it_answers_nothing_ranks_nothing_and_holds_no_set(doc):
    assert doc["status"] == "draft" and doc["registered"] is False
    assert list(doc["answers"]) == list(s6.OWNER_DECISIONS)
    assert all(v is None for v in doc["answers"].values())
    banned = ("suggest", "recommend", "prefer", "decided", "chosen", "best", "rank", "score")
    assert not [k for k in _keys(doc) if any(b in k.lower() for b in banned)]
    page = wi.DOC.read_text().lower()
    for word in ("we recommend", "should choose", "the owner should", "is recommended"):
        assert word not in page
    assert "no decision answered, no set of answers ranked or held" in page
    # The groups are in the order of their names, not of anything that could be a merit.
    groups = [tuple(g["limits_left_standing"]) for g in doc["combinations"]["by_limits_left"]]
    assert groups == sorted(groups)
    # The one set shown is made by a rule, and it cannot stand: nobody can take it up.
    shown = doc["shown"]["output"]
    assert shown["cannot_stand_together"]
    assert list(shown["set"].values()) == ["a"] * len(s6.OWNER_DECISIONS)
    # The draft's own answers are untouched and the packet is still refused by the gate.
    draft = sr.load_record()
    assert all(d["answer"] is None and d["decided_by"] is None for d in draft["decisions"])
    assert not s6.PREREG.exists() and not s6.REGISTERED.exists()
    assert not wi.DOC.name.startswith("PREREG-")


def test_set_prints_and_writes_nothing():
    def tree() -> str:
        return subprocess.run(
            ["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout

    before = tree()
    held = {f: f.read_bytes() for f in (wi.OUT, wi.DOC, sr.OUT, dm.OUT)}
    run = subprocess.run(
        [sys.executable, "scripts/study6_whatif.py", "--json"]
        + ["--set", "OD1=b", "--set", "OD3=c@150", "--set", "OD4=a", "--set", "OD5=b"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        env={"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin"},
    )
    assert run.returncode == 0, run.stderr
    out = json.loads(run.stdout)
    assert out == wi.what_if({"OD1": "b", "OD3": "c@150", "OD4": "a", "OD5": "b"})
    assert tree() == before
    assert all(f.read_bytes() == b for f, b in held.items())


def test_what_if_reads_the_matrix_and_nothing_else():
    w = wi.what_if(wi.parse(["OD1=b", "OD3=c@150", "OD4=a", "OD5=b", "OD9=c"]))
    assert w["cannot_stand_together"] == []
    row = next(r for r in dm.scenarios()["rows"] if r["OD1"] == "b" and r["OD3"] == "c at 150")
    assert w["sessions_and_spend"] == [row]
    assert w["limits"]["L3"]["reading"] == "not left by any answer"
    assert w["limits"]["L5a"]["reading"] == "rests on a decision not in the set"
    assert w["limits"]["L5a"]["could_be_left_by"] == ["OD6"]
    assert w["r1_differs_from_s1_in"] == dm.CONSEQUENCES["OD1"]["b"]["r1"]
    assert set(w["files_it_would_change"]) == {
        p for od, x in (("OD4", "a"), ("OD5", "b")) for p in dm.CONSEQUENCES[od][x]["touches"]
    }
    assert w["prediction_slots"]["head_to_head_in_the_set"] is False
    assert "OD2-machine" in w["the_order_gives_next"]
    assert "F02" in w["freeze_items_waiting_for_a_decision_not_in_the_set"]
    assert "F01" in w["freeze_items_waiting_for_a_decision_not_in_the_set"]  # OD1 waits for OD7
    # A bare (c) lists both counts; an excluded pair is said both ways, as the matrix does.
    both = wi.what_if(wi.parse(["OD1=a", "OD3=c"]))
    assert [r["OD3"] for r in both["sessions_and_spend"]] == ["c at 150", "c at 300"]
    assert wi.what_if({"OD3": "a", "OD4": "a"})["cannot_stand_together"] == dm.conflicts(
        {"OD3": "a", "OD4": "a"}
    )
    # An unpriced option is flagged in the matrix's own words.
    w = wi.what_if({"OD7": "b"})
    assert (
        w["not_priced_by_scenarios"][0]["the_matrix_says"]
        == (dm.CONSEQUENCES["OD7"]["b"]["follows"])
    )
    assert wi.what_if({})["sessions_and_spend"] == []


@pytest.mark.parametrize(
    "bad", ["OD15=a", "OD1=z", "OD1", "OD1=a@150", "OD3=c@200", "od1=a", "OD3=b@150"]
)
def test_parse_refuses_what_the_draft_does_not_have(bad):
    with pytest.raises(ValueError):
        wi.parse([bad])


def test_parse_refuses_a_decision_given_twice():
    with pytest.raises(ValueError, match="twice"):
        wi.parse(["OD1=a", "OD1=b"])


def test_unpriced_options_are_ones_the_matrix_says_scenarios_does_not_price():
    for od, x in wi.UNPRICED:
        o = dm.CONSEQUENCES[od][x]
        text = (o["follows"] + " ".join(o.get("owes", []))).lower()
        assert any(w in text for w in ("scenarios", "criterion", "replay", "condition")), (od, x)


def test_the_counts_of_sets_are_what_a_plain_enumeration_gives(doc):
    c = doc["combinations"]
    ods = sorted(dm.OD, key=lambda k: int(k[2:]))
    assert c["sets"] == math.prod(len(dm.CONSEQUENCES[od]) for od in ods)
    # Decisions said not to bear on it have no exclusion and leave no limit.
    for od in ods:
        if od not in c["decisions_that_bear_on_it"]:
            for o in dm.CONSEQUENCES[od].values():
                assert not o.get("excludes") and not o.get("leaves"), od
    # Brute force over the decisions with an exclusion, multiplied out.
    excl = [od for od in ods if any("excludes" in o for o in dm.CONSEQUENCES[od].values())]
    stand = sum(
        not dm.conflicts(dict(zip(excl, letters, strict=True)))
        for letters in itertools.product(*(sorted(dm.CONSEQUENCES[od]) for od in excl))
    )
    others = math.prod(len(dm.CONSEQUENCES[od]) for od in ods if od not in excl)
    assert c["sets_that_stand"] == stand * others
    assert c["sets_excluded"] == c["sets"] - c["sets_that_stand"]
    assert sum(g["sets"] for g in c["by_limits_left"]) == c["sets_that_stand"]
    for g in c["by_limits_left"]:
        assert g["work_owed_items_least"] <= g["work_owed_items_most"]
        assert g["sessions_least"] <= g["sessions_most"]
        assert set(g["limits_left_standing"]) <= set(dm.LIMITS)
    # Whole sets sampled at random land in the group their own limits name.
    rng = random.Random(6)
    groups = {tuple(g["limits_left_standing"]): g for g in c["by_limits_left"]}
    seen = 0
    while seen < 200:
        answers = {od: rng.choice(sorted(dm.CONSEQUENCES[od])) for od in ods}
        if dm.conflicts(answers):
            continue
        seen += 1
        left = tuple(
            sorted(
                {x for od, o in answers.items() for x in dm.CONSEQUENCES[od][o].get("leaves", [])}
            )
        )
        g = groups[left]
        owed = sum(len(dm.CONSEQUENCES[od][o].get("owes", [])) for od, o in answers.items())
        assert g["work_owed_items_least"] <= owed <= g["work_owed_items_most"]
        assert answers["OD3"] in g["od3_options_in_it"]
        w = wi.what_if(answers)
        assert {k for k, v in w["limits"].items() if v["reading"] == "left standing"} == set(left)
        assert len(w["adds_to_the_work_owed"]) == owed
    triples = {(t["OD3"], t["OD4"], t["OD5"]): t["stand_together"] for t in c["od3_od4_od5"]}
    assert triples["a", "c", "c"] is True and triples["a", "a", "c"] is False


def test_the_family_is_the_registered_rule_multiplied(doc):
    f = doc["family"]
    assert f["bar"] == lib.COVERAGE_FLOOR
    frontier = {r["runs"]: r["chance_of_pass_at_the_bar"] for r in dm.frontier()["rows"]}
    for r in f["rows"]:
        counts = {c: n for c, (n, _) in s6.parse_counts(dm.OD3_PLANS[r["OD3"]]).items()}
        assert sorted(c for c in counts if c != "r0") == r["conditions_under_a_coverage_criterion"]
        for c, v in r["chance_of_pass_at_the_bar_each"].items():
            assert v == frontier[counts[c]]
        each = list(r["chance_of_pass_at_the_bar_each"].values())
        assert r["chance_at_least_one_passes_at_the_bar"] >= max(each)
        assert r["chance_at_least_one_passes_at_the_bar"] <= round(sum(each) + 1e-3, 4)


def _brute(n: int, q: float, stay: float) -> float:
    least = math.ceil(sr.LEFT_SHARE * n)
    enter = q * (1 - stay) / (1 - q)
    total = 0.0
    for seq in itertools.product((0, 1), repeat=n):
        if sum(seq) <= n - least:
            continue
        p = q if seq[0] else 1 - q
        for a, b in itertools.pairwise(seq):
            p *= (stay if b else 1 - stay) if a else (enter if b else 1 - enter)
        total += p
    return total


def test_the_chain_is_exact_on_small_cases_and_is_the_matrix_at_independence(doc):
    for n, q, stay in ((10, 0.2, 0.2), (10, 0.2, 0.6), (12, 0.1, 0.9), (11, 0.3, 0.0)):
        assert wi.chain_underpowered(n, q, stay) == pytest.approx(_brute(n, q, stay), abs=1e-12)
    with pytest.raises(ValueError):
        wi.chain_underpowered(10, 0.9, 0.0)  # no chain: the rate cannot be that high
    matrix = {
        (r["planned"], r["rate_set_aside"]): r["chance_underpowered"]
        for r in dm.set_aside()["rows"]
    }
    met = 0
    for r in doc["bunching"]["rows"]:
        chances = r["chance_underpowered_by_persistence"]
        ind = [x for x in chances if x["is"] == "independence"]
        assert len(ind) == 1
        key = (r["planned"], r["rate_set_aside"])
        if key in matrix:
            met += 1
            assert ind[0]["chance"] == matrix[key]
        # More persistence at the same rate never reaches the gate less often here.
        ordered = [x["chance"] for x in sorted(chances, key=lambda x: x["persistence"])]
        assert ordered == sorted(ordered)
        assert sum(x["is"] == "study 5's `s1`" for x in chances) == 1
    assert met >= 6


def test_what_study5_showed_is_read_from_its_summary(doc):
    confirm = json.loads(sr.CONFIRM.read_text())
    seen = doc["bunching"]["study5_seen"]
    matrix = dm.set_aside()["study5_seen"]
    for c, v in seen.items():
        assert v["planned"] == confirm["planned_by_condition"][c]
        assert v["set_aside"] == matrix[c]["set_aside"]
        assert v["set_aside"] == sum(r["condition"] == c for r in confirm["runs_set_aside"])
        assert v["of_them_next_also_set_aside"] <= v["set_aside_with_a_next_run"] <= v["set_aside"]
        assert 1 <= v["longest_unbroken"] <= v["set_aside"]
    assert "post hoc" in doc["bunching"]["study5_source"].lower()
    assert "post hoc" in doc["note"].lower()
