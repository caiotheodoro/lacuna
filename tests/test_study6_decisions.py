"""Study 6's decision matrix (D146): it answers nothing, and it is what the tree gives.

`scripts/study6_decisions.py` works out what each option of the draft's open owner
decisions brings. These tests hold it to four things: no decision is answered and no
option is recommended; its dependencies are an order; its arithmetic is the registered
rule; and its files are what the committed inputs give.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study5_lib as lib  # noqa: E402
import study6_decisions as dm  # noqa: E402
import study6_design as sd  # noqa: E402
import study6_registration as sr  # noqa: E402
import study6_runs as s6  # noqa: E402


@pytest.fixture(scope="module")
def built() -> dict:
    return dm.build()


@pytest.fixture(scope="module")
def doc() -> dict:
    return json.loads(dm.OUT.read_text())


def test_the_committed_matrix_is_what_the_committed_inputs_give(built):
    assert dm.OUT.read_text() == json.dumps(built, separators=(",", ":")) + "\n"
    assert dm.DOC.read_text() == dm.render(built)
    for name, digest in built["inputs_sha256"].items():
        assert s6.sha256_file(ROOT / name) == digest, name


def _keys(node) -> set[str]:
    if isinstance(node, dict):
        return set(node) | {k for v in node.values() for k in _keys(v)}
    if isinstance(node, list):
        return {k for v in node for k in _keys(v)}
    return set()


def test_it_answers_nothing_and_recommends_nothing(doc):
    assert doc["status"] == "draft" and doc["registered"] is False
    assert list(doc["answers"]) == list(s6.OWNER_DECISIONS)
    assert all(v is None for v in doc["answers"].values())
    assert [d["id"] for d in doc["consequences"]] == list(s6.OWNER_DECISIONS)
    assert all(d["answer"] is None for d in doc["consequences"])
    # No field that could hold a choice, and none of the drafter's suggestions carried over.
    banned = ("suggest", "recommend", "prefer", "decided", "chosen", "best_option")
    assert not [k for k in _keys(doc) if any(b in k.lower() for b in banned)]
    page = dm.DOC.read_text().lower()
    assert "answer: none." in page and "suggested:" not in page
    for word in ("we recommend", "should choose", "the owner should", "is recommended"):
        assert word not in page
    assert "no decision answered, no option" in page
    # It is not the registration and cannot be taken for one.
    assert not s6.PREREG.exists() and not s6.REGISTERED.exists()
    assert not dm.DOC.name.startswith("PREREG-")
    assert s6.registration_problems(doc, s6.runs({"r1": (2, 81000)}))


def test_every_option_of_the_draft_has_its_consequences_and_no_other(doc):
    draft = json.loads(sr.OUT.read_text())
    for d, mine in zip(draft["decisions"], doc["consequences"], strict=True):
        assert set(mine["options"]) == set(d["options"]), d["id"]
        for k, o in mine["options"].items():
            assert o["as_drafted"] == d["options"][k]
            assert o["what_follows"].endswith(".")
            assert set(o["limits_left_standing"]) <= set(dm.LIMITS)
            for other, letters in o["cannot_stand_beside"].items():
                options = next(x for x in draft["decisions"] if x["id"] == other)["options"]
                assert other != d["id"] and set(letters) <= set(options)
    # A matrix that lists an option the draft does not have is refused, not written.
    extra = json.loads(json.dumps(draft))
    extra["decisions"][0]["options"]["z"] = "an option nobody drafted"
    with pytest.raises(ValueError, match="OD1"):
        dm.consequences(extra)


def test_exclusions_are_mutual_and_conflicts_finds_them():
    for od, options in dm.CONSEQUENCES.items():
        for letter, o in options.items():
            for other, letters in o.get("excludes", {}).items():
                for x in letters:
                    back = dm.CONSEQUENCES[other][x].get("excludes", {}).get(od, [])
                    assert letter in back, f"{od}({letter}) excludes {other}({x}) one way only"
    assert dm.conflicts({"OD3": "a", "OD4": "c", "OD5": "c"}) == []
    assert dm.conflicts({"OD3": "c", "OD4": "a", "OD5": "b"}) == []
    assert len(dm.conflicts({"OD3": "a", "OD4": "a", "OD5": "c"})) == 2  # each side says it
    assert dm.conflicts({"OD3": "b", "OD4": "c", "OD5": "d"})


def test_the_order_is_an_order(doc):
    order = doc["order"]
    place = {k: i for i, layer in enumerate(order["layers"]) for n in layer for k in n}
    assert sorted(place, key=lambda k: int(k[2:])) == list(dm.OD)
    for k, needs in order["needs"].items():
        for d in needs:
            assert place[d] < place[k], (k, d)
    assert place["OD14"] == len(order["layers"]) - 1
    assert order["a_change_reopens"]["OD14"] == []
    assert "OD12" in order["a_change_reopens"]["OD3"]
    assert all(k not in v for k, v in order["a_change_reopens"].items())


def test_a_circular_dependency_is_an_error(monkeypatch):
    monkeypatch.setitem(dm.NEEDS, "OD2", {"OD14": "made circular for the test"})
    with pytest.raises(ValueError, match="circular"):
        dm.order()


def test_files_are_read_from_the_frozen_check_and_study5s_registration(doc):
    by_path = doc["files"]["by_path"]
    assert by_path["rig/compose.yaml"]["frozen_path"] is True
    assert by_path["src/lacuna/rig/stress.py"] == {
        "exists": True,
        "frozen_path": False,
        "in_a_hash_study5_registered": True,
    }
    for od in doc["consequences"]:
        for o in od["options"].values():
            assert set(o["files_it_would_change"]) <= set(by_path)
    # No option changes a frozen file that exists except OD5 (d), which says it is not
    # in this study.
    changes_frozen = [
        (od["id"], k)
        for od in doc["consequences"]
        for k, o in od["options"].items()
        if any(
            by_path[p]["frozen_path"] and by_path[p]["exists"] for p in o["files_it_would_change"]
        )
    ]
    assert changes_frozen == [("OD5-r3-definition", "d")]


def test_scenarios_are_the_plans_own_sessions_and_the_pools_own_price(doc):
    s = doc["scenarios"]
    cost = sd.sessions_and_cost()["study5_pools"]
    assert len(s["rows"]) == len(dm.OD3_PLANS) * len(dm.OD1_SIZES)
    drafted = {
        (tuple(sorted(r["runs_by_condition"].items())), r["sessions_a_run"]): r
        for r in json.loads(sr.OUT.read_text())["plans"]["rows"]
    }
    for r in s["rows"]:
        assert r["sessions"] == r["runs"] * r["sessions_a_run"]
        assert r["runs"] == sum(r["runs_by_condition"].values())
        one = r["sessions"] * cost["spent_usd"] / cost["sessions_recorded"]
        assert r["usd_at_multiples_of_the_assumed_price"]["1"] == round(one, 2)
        assert r["usd_at_multiples_of_the_assumed_price"]["3"] == round(3 * one, 2)
        for c, k in r["coverage_passes_at_or_above"].items():
            n = r["runs_by_condition"][c]
            assert lib.wilson(k, n)[0] >= lib.COVERAGE_FLOOR > lib.wilson(k - 1, n)[0]
        # The same plan as the draft prices it.
        other = drafted[(tuple(sorted(r["runs_by_condition"].items())), r["sessions_a_run"])]
        assert other["sessions"] == r["sessions"]
        assert (
            other["usd_at_study5_assumed_price"] == r["usd_at_multiples_of_the_assumed_price"]["1"]
        )


def test_the_frontier_is_the_registered_bound(doc):
    for r in doc["tradeoffs"]["frontier"]["rows"]:
        n, k = r["runs"], r["pass_at_or_above"]
        assert lib.wilson(k, n)[0] >= lib.COVERAGE_FLOOR > lib.wilson(k - 1, n)[0]
        last = 0.0
        for w, p in r["true_coverage_for_a_chance_of_pass_of"].items():
            assert sd.tail(k, n, p) >= float(w) > sd.tail(k, n, p - 1e-4)
            assert p > last
            last = p
        assert r["chance_of_pass_at_the_bar"] < 0.025  # the lower end of a 95% interval


def test_set_aside_against_a_direct_sum(doc):
    a = doc["tradeoffs"]["set_aside"]
    confirm = json.loads(sr.CONFIRM.read_text())
    assert a["study5_seen"]["s1"] == {
        "planned": confirm["planned_by_condition"]["s1"],
        "passing_integrity": len(sr.analysed("s1")),
        "set_aside": confirm["planned_by_condition"]["s1"] - len(sr.analysed("s1")),
    }
    row = next(r for r in a["rows"] if r["planned"] == 150 and r["rate_set_aside"] == 0.1)
    n, q, least = 150, 0.1, 135
    under = sum(math.comb(n, s) * q**s * (1 - q) ** (n - s) for s in range(n - least + 1, n + 1))
    assert row["chance_underpowered"] == round(under, 4)
    # No chance of a pass is above the best any number of runs left gives.
    for r in a["rows"]:
        for p, chance in r["chance_of_pass_by_true_coverage"].items():
            ceiling = max(
                sd.tail(sr.reading_bounds(m, lib.COVERAGE_FLOOR)[0], m, float(p))
                for m in range(math.ceil(0.9 * r["planned"]), r["planned"] + 1)
            )
            assert 0 <= chance <= ceiling + 1e-4, r
    assert sum(r["is_study5_s1_rate"] for r in a["rows"]) == len(dm.SET_ASIDE_PLANNED)


def test_the_unbounded_clause_and_the_failure_readings_are_study5s_rule(doc):
    for r in doc["tradeoffs"]["unbounded"]["rows"]:
        most, n = r["most_unbounded_for_a_pass"], r["runs"]
        assert most / n < lib.UNBOUNDED_MAX <= (most + 1) / n
    seen = doc["tradeoffs"]["unbounded"]["study5_seen"]["s1"]
    assert seen["runs"] == len(sr.analysed("s1"))
    drafted = {r["runs"]: r for r in json.loads(sr.OUT.read_text())["readings"]["by_runs"]}
    for r in doc["tradeoffs"]["failure"]["rows"]:
        n = r["runs"]
        assert lib.wilson(r["missed_at_or_below"], n)[1] < lib.COVERAGE_FLOOR
        assert lib.wilson(r["missed_at_or_below"] + 1, n)[1] >= lib.COVERAGE_FLOOR
        for chance in r["chance_by_true_coverage"].values():
            assert abs(sum(chance.values()) - 1) < 2e-4
        # At the same counts the draft gives the same chances.
        for p in ("0.70", "0.80", "0.85", "0.90"):
            assert r["chance_by_true_coverage"][p] == drafted[n]["chance_if_independent"][p]


def test_r2_overlap_reads_the_schedules_under_r2s_seeds(doc):
    r2 = doc["tradeoffs"]["r2_overlap"]
    assert r2["s1_shortest_outage_s"] == 15.0
    for block in r2["by_option_of_OD4"].values():
        last = (0, 0)
        for r in block["by_runs"]:
            assert 0 <= r["no_overlap"] <= r["overlap_under_s1s_shortest_outage"] <= r["runs"]
            now = (r["no_overlap"], r["overlap_under_s1s_shortest_outage"])
            assert now[0] >= last[0] and now[1] >= last[1]  # the seeds are nested
            last = now
    draft = json.loads(sr.OUT.read_text())
    od4 = next(d for d in draft["decisions"] if d["id"].startswith("OD4-"))
    assert "`relays` schedule" in od4["options"]["a"]
    assert r2["by_option_of_OD4"]["a"]["schedule_read"] == "relays"


def test_the_checklist_reads_the_tree_and_does_not_open(doc):
    fc = doc["freeze_checklist"]
    assert fc["may_freeze"] is False
    assert {i["state"] for i in fc["items"]} <= {"done", "open", "not readable from the tree"}
    answers = [i for i in fc["items"] if i["what"].startswith("OD")]
    assert len(answers) == len(s6.OWNER_DECISIONS) and all(i["state"] == "open" for i in answers)
    assert [i["id"] for i in fc["items"]] == [f"F{n:02d}" for n in range(1, len(fc["items"]) + 1)]
    assert [i["what"] for i in fc["items"] if i["state"] == "done"] == [
        "the code-only checks of `pilot_only` hold",
        "the draft packet is what the committed inputs give",
    ]
    # Every blocker the draft lists has an item here.
    text = " ".join(i["what"] + " " + i["how_it_is_seen"] for i in fc["items"])
    for needle in ("`r2`", "`r3`", "PREREG-STUDY6.md", "pools", "registered.json"):
        assert needle in text, needle
    for needle in ("--register", "study6_analysis.py"):
        assert needle in text, needle
    assert fc["must_stay_as_they_are"]["changed_in_this_tree"] == []
    assert fc["must_stay_as_they_are"]["files"] > 0


def test_a_filled_answer_moves_its_item_and_nothing_else(doc):
    draft = json.loads(sr.OUT.read_text())
    draft["decisions"][1] |= {"answer": "x", "decided_by": "owner", "decision_entry": "D999"}
    fc = dm.freeze_checklist(draft, doc["pilot_only"])
    moved = [
        a["what"]
        for a, b in zip(fc["items"], doc["freeze_checklist"]["items"], strict=True)
        if a["state"] != b["state"]
    ]
    assert moved == ["OD2-machine answered by the owner in a dated decision entry"]
    assert fc["may_freeze"] is False


def test_the_code_only_checks_hold_and_the_rest_are_not_run(doc):
    po = doc["pilot_only"]
    by_id = {v["id"]: v for v in po["run_here"]}
    assert list(by_id) == ["V1", "V2", "V3", "V4", "V5"]
    assert all(by_id[k]["holds"] is True for k in ("V1", "V2", "V4", "V5"))
    assert len(by_id["V1"]["cases"]) == len(dm.OD3_PLANS) * len(dm.OD1_SIZES)
    assert by_id["V2"]["most_runs_a_condition_before_seeds_collide"] == 1000
    # V3 is a count and claims no verdict; at study 5's size of run nothing is refused.
    v3 = by_id["V3"]
    assert v3["holds"] is None and "not a pass or a fail" in v3["reading"]
    for rows in (v3["scripted_sessions"], v3["study5_recorded_sessions"]):
        assert [r["sessions_a_run"] for r in rows] == [24, 12, 8]
        assert rows[0]["refused"] == 0
        for r in rows:
            assert r["refused"] <= r["last_call_due_before_the_latest_restart"] <= r["runs"]
    assert all(r["other_problems"] == [] for r in v3["scripted_sessions"])
    for n in po["not_run"]:
        assert n["state"] == "not run" and n["never_read_as"] and n["why_not_here"]
    informed = {k for v in (*po["run_here"], *po["not_run"]) for k in v["informs"]}
    assert {f"OD{i}" for i in (1, 2, 3, 4, 5, 8, 9, 10, 11, 12, 14)} <= informed


def test_v3_counts_runs_the_check_refuses_for_a_late_restart():
    plan_runs = s6.runs({"r1": (30, s6.COUNTS["r1"][1])})
    pools = s6.rehearsal_pools(plan_runs, 8, 4, 0.5)
    for why in s6.check(plan_runs, pools, 8).values():
        assert all("is killed at" in w for w in why)


def test_it_reads_no_run_and_writes_only_its_two_files():
    source = (ROOT / "scripts" / "study6_decisions.py").read_text()
    for banned in ("subprocess", "urllib", "requests", "RUNS_DIR", "os.environ"):
        assert banned not in source, banned
    assert source.count("write_whole(") == 2
    assert dm.OUT.parent == sr.OUT.parent and dm.DOC.parent == sr.DOC.parent


def test_the_matrix_is_placed_as_not_shipped():
    import build_dataset as build
    import validate_dataset as gate

    name = "study6/decision-matrix.json"
    assert name in build.NOT_SHIPPED and name in gate.NOT_SHIPPED
    assert name not in build.SHIPPED_RESULTS and name not in gate.SHIPPED_RESULTS
    assert "D146" in build.NOT_SHIPPED[name] and "not a result" in build.NOT_SHIPPED[name]
