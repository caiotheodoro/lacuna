"""Study 6S: the plan, the registration check and the analysis, on synthetic records.

No container is started. The analysis functions are given records with known answers.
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
import study6_runs as s6  # noqa: E402
import study6s_analysis as an  # noqa: E402
import study6s_lib as s  # noqa: E402
import study6s_runs as runs  # noqa: E402


def est(lo: float, hi: float, n_true: int, point: float | None = None) -> dict:
    return s.interval_row((lo + hi) / 2 if point is None else point, lo, hi, n_true)


def record(run: str, n: int = 300, union: int = 270, covers: bool = True, outage: float = 30.0,
           lost: tuple[int, int, int, int] = (40, 20, 260, 150)) -> dict:  # fmt: skip
    lo, hi = (n - 10, n + 10) if covers else (n + 5, n + 25)
    names = (s.PRIMARY, "chapman_te", "ll_bic", "trust_trace", "union_count", "union_bound")
    return {
        "run": run, "actions": n, "union_count": union, "union_missed_share": 1 - union / n,
        "span_relay_outage_s": outage,
        "tables": {"a": [0, 10, 10, 20, 10, 20, 20, 45], "b": [0, 10, 10, 20, 10, 20, 20, 45]},
        "lost_by_both": dict(zip(lib.LOST_KEYS, (*lost, 0), strict=True)),
        "estimates": {k: est(lo, hi, n) for k in names},
    }  # fmt: skip


# --- the plan ------------------------------------------------------------------------


def test_the_plan_has_the_registered_counts_and_no_shared_session():
    plan = runs.plan()
    assert len(plan) == sum(c["runs"] for c in runs.CONDITIONS.values())
    assert runs.plan_problems(plan) == []
    seeds = [x for r in plan for x in range(r["seed0"], r["seed0"] + runs.SESSIONS)]
    assert len(seeds) == len(set(seeds)) == len(plan) * runs.SESSIONS
    assert {r["lane"] for r in plan} == set(range(runs.LANES))


def test_pilot_and_registered_runs_share_no_session_stress_seed_or_name():
    plan, pilot = runs.plan(), runs.plan(pilot=True)
    assert runs.plan_problems(plan + pilot) == []
    assert all(r["run"].startswith("p6s-") for r in pilot)
    assert all(r["run"].startswith("s6s-") for r in plan)


def test_a_shared_session_is_a_problem():
    plan = runs.plan()
    plan[1] = {**plan[1], "seed0": plan[0]["seed0"] + 1}
    assert any("session seed" in p for p in runs.plan_problems(plan))


def test_conditions_are_interleaved_and_every_schedule_exists():
    from lacuna.rig.stress import CONDITIONS

    plan = runs.plan()
    assert {r["condition"] for r in plan[:12]} == set(runs.CONDITIONS)
    assert all(c["driver"] in CONDITIONS for c in runs.CONDITIONS.values())


def test_stress_seeds_are_not_study_5s_or_study_6s():
    seeds = {r["seed"] for r in runs.plan() + runs.plan(pilot=True)}
    assert min(seeds) > 83_999  # study 6's placeholders end below 84000; study 5's below 73000


def test_argv_names_the_lane_port_and_the_condition():
    r = runs.plan()[5]
    args = runs.argv(r, Path("/x"))
    assert args[args.index("--kernel-port") + 1] == str(runs.KERNEL_PORT + r["lane"])
    assert args[args.index("--seed0") + 1] == str(r["seed0"])
    assert args[args.index("--condition") + 1] == runs.CONDITIONS[r["condition"]]["driver"]
    assert "--sessions-file" not in args


def test_made_as_planned_reads_the_manifest(tmp_path):
    r = runs.plan()[0]
    spec = runs.CONDITIONS[r["condition"]]
    params = {"env": runs.ENV, "sessions": runs.SESSIONS, "seed0": r["seed0"],
              "tickets": spec["tickets"], "pace": spec["pace"], "timeline": True,
              "stagger": spec["stagger"], "condition": spec["driver"],
              "stress_seed": r["seed"], "lead": runs.LEAD}  # fmt: skip
    assert runs.made_as_planned(r, tmp_path) == ["the driver left no readable manifest"]
    (tmp_path / "manifest.json").write_text(json.dumps({"params": params}))
    assert runs.made_as_planned(r, tmp_path) == []
    (tmp_path / "manifest.json").write_text(json.dumps({"params": {**params, "pace": 0.1}}))
    assert runs.made_as_planned(r, tmp_path) == [f"pace is 0.1, not {spec['pace']!r}"]


def test_go_refuses_without_a_registration():
    assert runs.registration_problems(None) == ["no readable registration"]
    bad = {"files_sha256": {}, "plan": [], "prereg_commit": None}
    problems = runs.registration_problems(bad)
    assert "the plan is not the registered one" in problems
    assert "the registration does not hash the files this script names" in problems


def test_study_6s_is_not_the_owners_study_6():
    assert not (ROOT / "docs" / "PREREG-STUDY6.md").exists()
    assert runs.REGISTERED != s6.REGISTERED
    assert "not** the owner's study 6" in (runs.__doc__ or "")


# --- the analysis --------------------------------------------------------------------


def test_itt_counts_a_missing_run_as_not_covered():
    recs = [record(f"r{i}") for i in range(140)]
    assert s.itt(recs, 140)["reading"] == "pass"
    out = s.itt(recs, 150)
    assert (out["covered"], out["planned"]) == (140, 150)
    assert out["coverage"] == round(140 / 150, 4)
    assert out["wilson_lo"] == round(lib.wilson(140, 150)[0], 4)
    assert out["reading"] == "not shown"


def test_itt_thresholds_match_the_design_table():
    """`artifacts/study6/registration-draft.json`: 143 of 150, 96 of 100, 59 of 60."""
    for k, n in ((143, 150), (96, 100), (59, 60)):
        full = [record(f"r{i}") for i in range(k)] + [record(f"m{i}", covers=False)
                                                       for i in range(n - k)]  # fmt: skip
        assert s.itt(full, n)["reading"] == "pass"
        assert s.itt(full[1:], n)["reading"] != "pass"


def test_itt_missed_when_the_upper_end_is_below_the_floor():
    recs = [record(f"r{i}", covers=i < 20) for i in range(36)]
    assert s.itt(recs, 36)["reading"] == "missed"


def test_itt_unbounded_clause():
    recs = [record(f"r{i}") for i in range(60)]
    for r in recs[:10]:
        r["estimates"][s.PRIMARY] = s.interval_row(math.inf, 270, math.inf, 300)
    out = s.itt(recs, 60)
    assert out["unbounded"] == 10 and out["clauses"]["unbounded"] == "missed"
    assert out["clauses"]["coverage"] == "pass" and out["reading"] == "missed"


def test_interval_score_is_width_plus_the_penalty():
    assert s.interval_score(est(290, 310, 300), 300) == 20
    assert s.interval_score(est(305, 325, 300), 300) == 20 + 40 * 5
    assert s.interval_score(est(270, 290, 300), 300) == 20 + 40 * 10
    assert s.interval_score(s.interval_row(math.inf, 270, math.inf, 300), 300) == math.inf


def test_sign_test_and_holm():
    assert s.binom_two_sided(0, 0) == 1.0
    assert s.binom_two_sided(5, 10) == 1.0
    assert s.binom_two_sided(0, 10) == pytest.approx(2 / 1024)
    assert s.binom_two_sided(10, 10) == pytest.approx(2 / 1024)
    h = s.holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert h == pytest.approx({"a": 0.03, "c": 0.06, "b": 0.06})


def test_placebo_is_the_primarys_width_on_the_union_count():
    r = s.add_table_estimators(record("r", n=300, union=270))
    p = r["estimates"]["placebo_width"]
    assert (p["lo"], p["hi"]) == (270, 290) and not p["covers"]
    assert {"ll_independence", "ll_bic_extended"} <= set(r["estimates"])
    wide = record("w")
    wide["estimates"][s.PRIMARY] = s.interval_row(math.inf, 270, math.inf, 300)
    assert not s.add_table_estimators(wide)["estimates"]["placebo_width"]["bounded"]


def test_table_estimators_see_the_pooled_table_without_the_hidden_cell():
    r = record("r")
    r["tables"]["a"][0] = 999
    assert s.pooled(r)[0] == 0 and int(s.pooled(r).sum()) == 270


def test_outage_line_leaves_the_run_out_and_recovers_a_line():
    recs = [record(f"r{i}", n=270 + 2 * i, union=270, outage=float(i)) for i in range(20)]
    out = s.add_outage_line(recs)
    for i, r in enumerate(out):
        e = r["estimates"]["outage_line"]
        assert e["point"] == pytest.approx(270 + 2 * i, abs=1e-6) and e["covers"]
    # The run's own truth is not read: change it and its own estimate is the same.
    moved = [dict(r) for r in recs]
    moved[7] = {**moved[7], "actions": 999}
    assert s.add_outage_line(moved)[7]["estimates"]["outage_line"]["point"] == pytest.approx(
        out[7]["estimates"]["outage_line"]["point"], abs=1e-6
    )
    assert not s.add_outage_line(moved)[7]["estimates"]["outage_line"]["covers"]


def test_outage_line_without_an_outage_or_runs_is_unbounded():
    recs = [{**record(f"r{i}"), "span_relay_outage_s": None} for i in range(5)]
    assert not any(r["estimates"]["outage_line"]["bounded"] for r in s.add_outage_line(recs))
    assert not s.add_outage_line([record("a"), record("b")])[0]["estimates"]["outage_line"][
        "bounded"
    ]


def test_head_to_head_separates_a_worse_comparator_and_not_an_equal_one():
    recs = []
    for i in range(40):
        r = record(f"r{i}")
        for name in s.COMPARATORS:
            r["estimates"][name] = est(290, 310, 300)
        r["estimates"]["ll_independence"] = est(250, 260, 300)
        recs.append(r)
    out = s.head_to_head(recs)
    assert out["ll_independence"]["interval_score"]["reading"] == "primary better"
    assert out["ll_independence"]["coverage_paired"]["reading"] == "primary covers more"
    assert out["chapman_te"]["interval_score"]["reading"] == "not separated"
    assert out["chapman_te"]["interval_score"]["ties"] == 40
    assert out["ll_independence"]["interval_score"]["p_holm"] <= 6 * 2 / 2**40 * 1.01


def test_head_to_head_reports_a_comparator_that_wins():
    recs = []
    for i in range(40):
        r = record(f"r{i}")
        for name in s.COMPARATORS:
            r["estimates"][name] = est(295, 305, 300)
        recs.append(r)
    out = s.head_to_head(recs)
    assert all(v["interval_score"]["reading"] == "comparator better" for v in out.values())


def test_block_bootstrap_is_wider_when_misses_cluster():
    spread = {i: i % 10 != 0 for i in range(150)}
    clustered = {i: i >= 15 for i in range(150)}
    a, b = s.block_bootstrap(spread, 150), s.block_bootstrap(clustered, 150)
    assert a["coverage"] == b["coverage"] == 0.9
    assert a["lower_2_5"] == a["upper_97_5"] == 0.9  # one miss in every block
    assert b["lower_2_5"] < 0.9 < b["upper_97_5"]
    assert a["design_effect"] == 0.0 and b["design_effect"] > 1
    assert s.block_bootstrap(spread, 150) == a  # the seed is fixed


def test_block_bootstrap_counts_an_unmade_run_as_not_covered():
    assert s.block_bootstrap({i: True for i in range(140)}, 150)["coverage"] == round(140 / 150, 4)
    assert s.block_bootstrap({}, 0)["reading"] == "not shown"


def test_manipulation_reading():
    same = [record(f"r{i}", lost=(40, 24, 260, 156)) for i in range(5)]
    less = [record(f"r{i}", lost=(40, 12, 260, 156)) for i in range(5)]
    assert s.manipulation(same)["reading"] == "not achieved"
    out = s.manipulation(less)
    assert out["reading"] == "achieved" and out["rest_minus_lost"] == 0.3
    assert out["direction"] == "the lost are shown less"
    more = s.manipulation([record(f"r{i}", lost=(40, 36, 260, 156)) for i in range(5)])
    assert more["reading"] == "achieved" and more["direction"] == "the lost are shown more"
    assert s.manipulation([record("r", lost=(0, 0, 300, 200))])["reading"] == (
        "no action lost by both"
    )


# --- which runs are analysed ---------------------------------------------------------


def _ledger(tmp_path: Path, plan: list[dict], ends: dict[str, dict]) -> None:
    for r in plan:
        out = tmp_path / f"lane{r['lane']}"
        if r["run"] not in ends:
            continue
        s6.append(out / s6.LEDGER, {"event": "started", "run": r["run"]})
        if ends[r["run"]] is not None:
            s6.append(out / s6.LEDGER, {"run": r["run"], **ends[r["run"]]})
    for lane in range(runs.LANES):
        (tmp_path / f"lane{lane}").mkdir(exist_ok=True)
        (tmp_path / f"lane{lane}" / s6.LEDGER).touch()


def _folder(tmp_path: Path, r: dict, ok: bool = True) -> None:
    spec = runs.CONDITIONS[r["condition"]]
    folder = tmp_path / f"lane{r['lane']}" / r["run"]
    folder.mkdir(parents=True)
    params = {"env": runs.ENV, "sessions": runs.SESSIONS, "seed0": r["seed0"],
              "tickets": spec["tickets"], "pace": spec["pace"], "timeline": True,
              "stagger": spec["stagger"], "condition": spec["driver"],
              "stress_seed": r["seed"], "lead": runs.LEAD}  # fmt: skip
    (folder / "manifest.json").write_text(json.dumps({"params": params}))
    (folder / "events.json").write_text(
        json.dumps({"integrity": {"ok": ok, "problems": [] if ok else ["a call was late"]}})
    )
    names = [{"session": f"s{k}", "plane": p}
             for k in range(r["seed0"], r["seed0"] + 2) for p in "ab"]  # fmt: skip
    (folder / "sessions.json").write_text(json.dumps(names))


def test_dispositions_set_aside_everything_but_a_clean_finished_run(tmp_path):
    plan = runs.plan()[:6]
    fin = {"event": "finished", "exit": 0, "set_aside": [], "not_the_planned_run": []}
    ends = {
        plan[0]["run"]: fin,
        plan[1]["run"]: {**fin, "exit": 1},
        plan[2]["run"]: {**fin, "set_aside": ["a sleep"]},
        plan[3]["run"]: {"event": "interrupted"},
        plan[4]["run"]: None,
    }
    _ledger(tmp_path, plan, ends)
    _folder(tmp_path, plan[0])
    _folder(tmp_path, plan[1], ok=False)
    _folder(tmp_path, plan[2])
    d = an.dispositions(plan, tmp_path)
    assert [d[r["run"]]["analysed"] for r in plan] == [True, False, False, False, False, False]
    assert d[plan[1]["run"]]["why"] == ["integrity: a call was late"]
    assert d[plan[2]["run"]]["why"] == ["ledger: set_aside", "machine: a sleep"]
    assert d[plan[3]["run"]]["why"] == ["ledger: interrupted"]
    assert d[plan[4]["run"]]["why"] == ["ledger: started"]
    assert d[plan[5]["run"]]["why"] == ["ledger: not_made"]


def test_shared_sessions_are_found_from_the_folders(tmp_path):
    plan = runs.plan()[:2]
    _folder(tmp_path, plan[0])
    _folder(tmp_path, plan[1])
    assert an.shared_sessions(plan, tmp_path) == []
    other = tmp_path / f"lane{plan[1]['lane']}" / plan[1]["run"] / "sessions.json"
    other.write_text(json.dumps([{"session": f"s{plan[0]['seed0']}", "plane": "a"}]))
    assert len(an.shared_sessions(plan, tmp_path)) == 1


def test_folder_hash_changes_with_a_byte(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "x.json").write_text("1")
    before = an.folder_hash(tmp_path / "a")
    (tmp_path / "a" / "x.json").write_text("2")
    assert an.folder_hash(tmp_path / "a") != before


def test_summarise_gives_every_registered_reading():
    plan = runs.plan()
    recs = []
    for r in plan:
        rec = s.add_table_estimators(record(r["run"]))
        recs.append({**rec, "lane": r["lane"], "index": r["index"]})
    disp = {r["run"]: {"analysed": True, "why": []} for r in plan}
    out = an.summarise(plan, disp, recs)
    assert out["readings"]["H1_q1_itt"] == "pass"
    assert out["readings"]["H3_q3_manipulation"] == "achieved"  # 0.5 against 0.577
    assert set(out["readings"]["H5_q1_comparators"]) == set(s.COMPARATORS)
    for cond, c in out["conditions"].items():
        assert c["planned"] == runs.CONDITIONS[cond]["runs"]
        for floor in an.FLOORS:  # AGENTS.md rule 5
            assert floor in c["per_protocol"] and floor in c["itt_by_estimator"]
    # Drop ten q1 runs: the reading is no longer a pass and the reasons are listed.
    gone = [r["run"] for r in plan if r["condition"] == "q1"][:10]
    for g in gone:
        disp[g] = {"analysed": False, "why": ["integrity: late"]}
    out = an.summarise(plan, disp, [r for r in recs if r["run"] not in gone])
    assert out["conditions"]["q1"]["itt"]["covered"] == 140
    assert out["readings"]["H1_q1_itt"] == "not shown"
    assert set(out["not_analysed"]) == set(gone)


def test_a_stress_event_that_took_effect_late_sets_the_run_aside(tmp_path):
    ev = [{"at_s": 10.0, "action": "kill", "service": "otelcol-gw", "done_at_s": 11.0,
           "ok": True}]  # fmt: skip
    assert an.late_events({"events": ev}) == []
    assert an.late_events({}) == []
    ev[0]["done_at_s"] = 52.9
    assert an.late_events({"events": ev}) == ["kill of otelcol-gw took effect 42.9 s late"]
    ev[0]["ok"] = False
    assert an.late_events({"events": ev}) == ["kill of otelcol-gw did not happen"]
    plan = runs.plan()[:1]
    fin = {"event": "finished", "exit": 0, "set_aside": [], "not_the_planned_run": []}
    _ledger(tmp_path, plan, {plan[0]["run"]: fin})
    _folder(tmp_path, plan[0])
    folder = tmp_path / f"lane{plan[0]['lane']}" / plan[0]["run"]
    ev[0].update(ok=True, done_at_s=40.0)
    (folder / "events.json").write_text(
        json.dumps({"integrity": {"ok": True, "problems": []}, "events": ev})
    )
    d = an.dispositions(plan, tmp_path)[plan[0]["run"]]
    assert d == {"analysed": False, "why": ["schedule: kill of otelcol-gw took effect 30.0 s late"]}
