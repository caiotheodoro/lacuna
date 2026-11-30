"""scripts/study6_runs.py and scripts/study6_design.py: a design's tooling, not a study.

What is held: no session is in two runs; a pool too small is refused and never shared; a
stopped sequence is resumed without making a run twice; the machine's rule sets a run
aside for a sleep or a battery; and the committed design arithmetic is what the committed
inputs give, however often its job was stopped.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study5_lib as lib  # noqa: E402
import study5_runs as s5  # noqa: E402
import study6_design as sd  # noqa: E402
import study6_runs as s6  # noqa: E402

from lacuna.rig.stress import CONDITIONS  # noqa: E402

AC = {"wall": 1000.0, "monotonic": 50.0, "boottime": 50.0, "power": "ac"}


def later(state: dict, awake: float, asleep: float = 0.0, power: str = "ac") -> dict:
    return {
        "wall": state["wall"] + awake + asleep,
        "monotonic": state["monotonic"] + awake,
        "boottime": state["boottime"] + awake + asleep,
        "power": power,
    }


def names(n: int, tag: str = "") -> list[str]:
    return [f"{tag}s{i}" for i in range(n)]


# The plan and the allocation --------------------------------------------------------


def test_the_plan_is_clear_of_study_5_and_uses_only_driver_schedules_that_exist():
    plan = s6.runs()
    assert len(plan) == sum(n for n, _ in s6.COUNTS.values())
    assert len({r["run"] for r in plan}) == len(plan)
    seeds = {r["seed"] for r in plan}
    assert len(seeds) == len(plan)
    taken = {r["seed"] for r in s5.runs()} | {s5.SAMPLE["seed"]}
    assert not seeds & taken
    assert not {r["run"] for r in plan} & {r["run"] for r in s5.runs()}
    for driver in s6.DRIVER.values():
        assert driver is None or driver in CONDITIONS
    # r1 is study 5's s1 again, and r2 and r3 are nobody's schedule yet.
    assert s6.DRIVER["r1"] == "s1" and s6.DRIVER["r2"] is None and s6.DRIVER["r3"] is None


def test_conditions_are_spread_over_the_sequence():
    plan = s6.runs()
    half = plan[: len(plan) // 2]
    for condition, (n, _) in s6.COUNTS.items():
        assert abs(sum(r["condition"] == condition for r in half) - n / 2) <= 1


def test_no_session_is_in_two_runs():
    plan = s6.runs()
    need = s6.needs(plan, 24)
    assert sum(need.values()) == 24 * len(plan)
    pools = {p: names(n + 7, p) for p, n in need.items()}
    alloc = s6.allocate(plan, pools, 24)
    assert s6.allocation_problems(plan, alloc, 24) == []
    seen = [(r["pool"], s) for r in plan for s in alloc[r["run"]]]
    assert len(seen) == len(set(seen)) == 24 * len(plan)
    assert all(set(alloc[r["run"]]) <= set(pools[r["pool"]]) for r in plan)
    assert alloc == s6.allocate(plan, pools, 24)  # a function of its arguments
    assert alloc != s6.allocate(plan, pools, 24, seed=s6.ALLOC_SEED + 1)


def test_a_pool_too_small_is_refused_not_shared():
    plan = s6.runs()
    pools = {p: names(n, p) for p, n in s6.needs(plan, 24).items()}
    pools["glm"] = pools["glm"][:-1]
    with pytest.raises(ValueError, match="pool glm has"):
        s6.allocate(plan, pools, 24)
    # Study 5's pools, 72 sessions each, cannot give this plan disjoint runs.
    real = s6.load_pools(s5.POOLS_DIR)
    assert "pools" in s6.check(plan, real, 24)


def test_the_checker_finds_a_shared_session_a_short_run_and_a_stray_run():
    plan = s6.runs(s6.parse_counts("r0=3,r1=3,r2=0,r3=0"))
    pools = {p: names(n, p) for p, n in s6.needs(plan, 4).items()}
    good = s6.allocate(plan, pools, 4)
    a, b = (r["run"] for r in plan if r["pool"] == "ds")
    shared = {**good, b: [good[a][0], *good[b][1:]]}
    assert any("is in" in w for w in s6.allocation_problems(plan, shared, 4))
    short = {**good, a: good[a][:3]}
    assert any("not 4" in w for w in s6.allocation_problems(plan, short, 4))
    assert any("no sessions" in w for w in s6.allocation_problems(plan, {}, 4))
    assert any("not in the plan" in w for w in s6.allocation_problems(plan, {**good, "x": []}, 4))


def test_rehearsal_pools_pass_the_check_and_r2_r3_are_not_runnable():
    plan = s6.runs(s6.parse_counts("r0=2,r1=2,r2=1,r3=1"), "reh")
    pools = s6.rehearsal_pools(plan, 4, 6, 1.0)
    bad = s6.check(plan, pools, 4)
    assert set(bad) == {"reh-r2-000", "reh-r3-000"}
    assert all("no schedule in the driver" in why[0] for why in bad.values())


def test_parse_counts():
    assert s6.parse_counts(None) == s6.COUNTS
    assert set(s6.parse_counts("r0=0,r2=0,r3=0")) == {"r1"}
    with pytest.raises(SystemExit):
        s6.parse_counts("r9=3")


# The machine ------------------------------------------------------------------------


def test_the_machines_rule():
    assert s6.host_problems(AC, later(AC, 130.0)) == []
    assert any("sleep" in w for w in s6.host_problems(AC, later(AC, 130.0, asleep=40.0)))
    assert any("battery" in w for w in s6.host_problems(AC, later(AC, 130.0, power="battery")))
    # A machine with no boot-time clock still shows a sleep on the wall clock.
    before = {k: v for k, v in AC.items() if k != "boottime"}
    after = {k: v for k, v in later(AC, 130.0, asleep=40.0).items() if k != "boottime"}
    assert any("sleep" in w for w in s6.host_problems(before, after))
    assert s6.start_problems(AC) == []
    assert s6.start_problems({**AC, "power": "battery"})
    assert s6.start_problems({**AC, "power": "unknown"})
    assert s6.start_problems({**AC, "power": "unknown"}, unknown_power_ok=True) == []
    assert s6.start_problems({**AC, "power": "battery"}, unknown_power_ok=True)
    state = s6.host_state()
    assert state["power"] in ("ac", "battery", "unknown") and state["wall"] > 0


# The sequence -----------------------------------------------------------------------


class Rig:
    """Stands for the driver: makes a folder, or does what a test tells it to."""

    def __init__(self, out: Path):
        self.out, self.made, self.clock = out, [], dict(AC)
        self.crash_on: str | None = None
        self.refuse: set[str] = set()
        self.sleep_in: set[str] = set()
        self.wrong: set[str] = set()

    def host(self) -> dict:
        return dict(self.clock)

    def make(self, run: dict) -> int:
        if run["run"] in self.refuse:
            return 1
        self.made.append(run["run"])
        (self.out / run["run"]).mkdir(parents=True)
        if run["run"] == self.crash_on:
            raise KeyboardInterrupt
        self.clock = later(self.clock, 130.0, 60.0 if run["run"] in self.sleep_in else 0.0)
        return 0

    def accept(self, run: dict, folder: Path) -> list[str]:
        return ["not the plan's"] if run["run"] in self.wrong else []

    def go(self, plan: list[dict], **kw) -> int:
        return s6.go(plan, self.out, self.make, self.accept, host=self.host, say=self.say, **kw)

    def say(self, line: str) -> None:
        pass


@pytest.fixture
def plan() -> list[dict]:
    return s6.runs(s6.parse_counts("r0=2,r1=4,r2=0,r3=0"))


def test_a_stopped_sequence_resumes_and_no_run_is_made_twice(tmp_path, plan):
    rig = Rig(tmp_path)
    rig.crash_on = plan[2]["run"]
    with pytest.raises(KeyboardInterrupt):
        rig.go(plan)
    assert rig.made == [r["run"] for r in plan[:3]]
    rig.crash_on = None
    assert rig.go(plan) == 0
    assert rig.go(plan) == 0  # nothing left: a third start makes nothing
    assert rig.made == [r["run"] for r in plan]
    assert len(rig.made) == len(set(rig.made))
    state = s6.states(s6.read_ledger(tmp_path / s6.LEDGER))
    assert state[plan[2]["run"]] == "interrupted"
    assert all(state[r["run"]] == "finished" for r in plan if r is not plan[2])
    assert s6.status(plan, tmp_path) == {"planned": 6, "finished": 5, "interrupted": 1}


def test_a_crash_that_left_no_end_line_is_closed_and_not_made_again(tmp_path, plan):
    rig = Rig(tmp_path)
    assert rig.go(plan, limit=2) == 0
    # The process dies after the start line is on the disk: no end line, half a folder,
    # and a last line cut short.
    name = plan[2]["run"]
    s6.append(tmp_path / s6.LEDGER, {"event": "started", "run": name, "host": AC})
    (tmp_path / name).mkdir()
    with (tmp_path / s6.LEDGER).open("a") as f:
        f.write('{"event": "finis')
    assert rig.go(plan) == 0
    assert name not in rig.made
    entries = s6.read_ledger(tmp_path / s6.LEDGER)
    closed = [e for e in entries if e["event"] == "interrupted"]
    assert [e["run"] for e in closed] == [name] and closed[0]["folder_exists"] is True
    assert s6.states(entries)[name] == "interrupted"
    assert [e["text"] for e in entries if e["event"] == "torn_line"] == ['{"event": "finis']
    assert sorted(rig.made) == sorted(r["run"] for r in plan if r["run"] != name)


def test_a_broken_line_that_is_not_the_last_is_an_error(tmp_path):
    ledger = tmp_path / s6.LEDGER
    ledger.write_text('{"event": "sta\n{"event": "started", "run": "a"}\n')
    with pytest.raises(ValueError, match="line 1"):
        s6.read_ledger(ledger)
    with pytest.raises(ValueError, match="twice"):
        s6.states([{"event": "started", "run": "a"}] * 2)
    with pytest.raises(ValueError, match="without one open start"):
        s6.states([{"event": "finished", "run": "a"}])


def test_a_folder_the_ledger_does_not_have_stops_the_sequence(tmp_path, plan):
    rig = Rig(tmp_path)
    (tmp_path / plan[0]["run"]).mkdir()
    assert rig.go(plan) == 1
    assert rig.made == [] and not (tmp_path / s6.LEDGER).exists()


def test_a_run_across_a_sleep_is_kept_and_set_aside_with_its_reason(tmp_path, plan):
    rig = Rig(tmp_path)
    rig.sleep_in = {plan[1]["run"]}
    assert rig.go(plan) == 0
    entries = s6.read_ledger(tmp_path / s6.LEDGER)
    aside = {e["run"]: e["set_aside"] for e in entries if e["event"] == "finished"}
    assert any("sleep" in w for w in aside[plan[1]["run"]])
    assert all(not v for k, v in aside.items() if k != plan[1]["run"])
    assert s6.status(plan, tmp_path) == {"planned": 6, "finished": 5, "set_aside": 1}
    assert rig.go(plan) == 0 and len(rig.made) == 6  # set aside is not made again either


def test_battery_or_unreadable_power_starts_nothing(tmp_path, plan):
    for power in ("battery", "unknown"):
        rig = Rig(tmp_path / power)
        rig.clock["power"] = power
        assert rig.go(plan) == 1
        assert rig.made == [] and not (tmp_path / power / s6.LEDGER).exists()
    rig = Rig(tmp_path / "rehearsal")
    rig.clock["power"] = "unknown"
    assert rig.go(plan, unknown_power_ok=True, extra={"rehearsal": True}) == 0
    starts = [e for e in s6.read_ledger(rig.out / s6.LEDGER) if e["event"] == "started"]
    assert len(starts) == 6 and all(e["rehearsal"] is True for e in starts)


def test_a_refused_run_stops_the_sequence_and_is_still_to_make(tmp_path, plan):
    rig = Rig(tmp_path)
    rig.refuse = {plan[1]["run"]}
    assert rig.go(plan) == 1
    assert rig.made == [plan[0]["run"]]
    assert plan[1]["run"] not in s6.states(s6.read_ledger(tmp_path / s6.LEDGER))
    rig.refuse = set()
    assert rig.go(plan) == 0
    assert rig.made == [r["run"] for r in plan]


def test_a_run_that_is_not_the_plans_stops_the_sequence_and_is_not_remade(tmp_path, plan):
    rig = Rig(tmp_path)
    rig.wrong = {plan[1]["run"]}
    assert rig.go(plan) == 1
    assert rig.made == [r["run"] for r in plan[:2]]
    last = s6.read_ledger(tmp_path / s6.LEDGER)[-1]
    assert last["run"] == plan[1]["run"] and last["not_the_planned_run"] == ["not the plan's"]


def test_limit(tmp_path, plan):
    rig = Rig(tmp_path)
    assert rig.go(plan, limit=2) == 0 and len(rig.made) == 2
    assert rig.go(plan, limit=3) == 0 and len(rig.made) == 5


def test_go_refuses_while_nothing_is_registered(tmp_path):
    assert not s6.REGISTERED.exists(), "study 6 has a registration: this file's premise is gone"
    done = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "study6_runs.py"), "--go", "--out", str(tmp_path)],
        capture_output=True,
        text=True,
        env={"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin"},
    )
    assert done.returncode != 0 and "nothing is registered" in done.stderr
    assert list(tmp_path.iterdir()) == []


def test_what_a_registration_would_hold_a_run_to(tmp_path):
    reg = {
        "source_sha256": "a", "driver_sha256": "b", "lock_sha256": "c",
        "configs": {"x": "1"}, "images": {"y": "2"}, "params": {"sessions": 24},
        "runs": {"s6-r1-000": {"sessions_sha256": "h"}},
    }  # fmt: skip
    good = {
        **{k: v for k, v in reg.items() if k not in ("params", "runs")},
        "dirty": False, "params": {"sessions": 24}, "run": "s6-r1-000", "sessions_sha256": "h",
    }  # fmt: skip
    assert s6.registered_problems(good, reg) == []
    for change in (
        {"dirty": True}, {"driver_sha256": "z"}, {"images": {}}, {"params": {"sessions": 8}},
        {"run": "s6-r1-001"}, {"sessions_sha256": "other"},
    ):  # fmt: skip
        assert s6.registered_problems({**good, **change}, reg), change
    folder = tmp_path / "run"
    assert s6.made_as_planned(folder, "h", "s1") == ["the driver left no readable manifest"]
    folder.mkdir()
    (folder / "manifest.json").write_text(
        json.dumps({"sessions_sha256": "h", "params": {"condition": "s1"}})
    )
    assert s6.made_as_planned(folder, "h", "s1") == []
    assert s6.made_as_planned(folder, "g", "s1") and s6.made_as_planned(folder, "h", "s0")


# The design arithmetic --------------------------------------------------------------


def test_the_committed_design_is_what_the_committed_inputs_give():
    assert sd.OUT.read_text() == sd.build(None)


def test_a_stopped_job_resumes_to_the_same_bytes(tmp_path, monkeypatch):
    whole = sd.build(None)
    journal = tmp_path / "journal"
    calls: list[str] = []
    real = dict(sd.PARTS)

    def boom() -> dict:
        raise KeyboardInterrupt

    def counted(name: str):
        def fn() -> dict:
            calls.append(name)
            return real[name][0]()

        return fn

    third = list(real)[2]
    for name, (_, inputs) in real.items():
        monkeypatch.setitem(sd.PARTS, name, (boom if name == third else counted(name), inputs))
    with pytest.raises(KeyboardInterrupt):
        sd.build(journal, say=lambda _: None)
    assert calls == list(real)[:2] and not list(journal.glob("*.tmp"))
    for name, (_, inputs) in real.items():
        monkeypatch.setitem(sd.PARTS, name, (counted(name), inputs))
    assert sd.build(journal, say=lambda _: None) == whole
    assert calls == [*list(real)[:2], *list(real)[2:]]  # the first two were not redone
    assert sd.build(journal, say=lambda _: None) == whole
    assert len(calls) == len(real)


def test_a_part_whose_input_changed_is_computed_again(tmp_path, monkeypatch):
    f = tmp_path / "input.json"
    f.write_text("1")
    monkeypatch.setattr(sd, "ROOT", tmp_path)
    monkeypatch.setattr(sd, "CODE", ())
    before = sd.key("p", (f,))
    f.write_text("2")
    assert sd.key("p", (f,)) != before and sd.key("q", (f,)) != sd.key("p", (f,))


def test_the_sharing_recomputed_from_the_plan_is_posthoc3s():
    doc = json.loads(sd.OUT.read_text())["study5_sharing"]
    ph3 = json.loads(sd.POSTHOC3.read_text())["dependence_between_runs"]
    assert doc["agrees_with_posthoc3"] is True
    for k in ("runs", "pairs_of_one_pool", "shared_sessions"):
        assert doc["analysed_s1"][k] == ph3[k]
    assert doc["analysed_s1"]["pairs_sharing_none"] == 0


def test_the_bar_is_the_registered_wilson_bound():
    doc = json.loads(sd.OUT.read_text())["bar"]
    assert doc["bar"] == lib.COVERAGE_FLOOR
    for row in doc["by_runs"]:
        n, k = row["runs"], row["min_covered"]
        assert lib.wilson(k, n)[0] >= lib.COVERAGE_FLOOR > lib.wilson(k - 1, n)[0]
        chances = list(row["chance_of_pass_if_independent"].values())
        assert chances == sorted(chances) and chances[0] < 0.025
        needed = [v for v in row["min_covered_at_design_effect"].values()]
        assert needed[0] == k
        assert all(
            a is None or (b is None or b >= a) for a, b in zip(needed, needed[1:], strict=False)
        )
    # Study 5: 269 of 277 covered is exactly what a design effect of 4.05 still passes.
    ph3 = json.loads(sd.POSTHOC3.read_text())["dependence_between_runs"]
    row = next(r for r in doc["by_runs"] if r["runs"] == ph3["runs"])
    assert row["min_covered_at_design_effect"]["study 5, the bound bears"] == ph3["covered"]


def test_exact_tail_against_a_closed_form():
    assert sd.tail(0, 10, 0.3) == pytest.approx(1.0)
    assert sd.tail(10, 10, 0.3) == pytest.approx(0.3**10)
    assert sd.tail(1, 4, 0.5) == pytest.approx(15 / 16)
    assert sd.min_covered(5, 0.9) is None


def test_sessions_and_cost_are_the_pools_own_figures():
    doc = json.loads(sd.OUT.read_text())["sessions_and_cost"]
    metas = [json.loads((s5.POOLS_DIR / p / "pool.json").read_text()) for p in s5.POOLS]
    assert doc["study5_pools"]["spent_usd"] == round(sum(m["spent_usd"] for m in metas), 3)
    assert doc["study5_pools"]["sessions_recorded"] == sum(m["sessions_recorded"] for m in metas)
    for row in doc["rows"]:
        assert (
            row["sessions"] == row["runs"] * row["sessions_a_run"] == sum(row["by_pool"].values())
        )


def test_the_design_says_what_it_is_and_reads_no_run():
    doc = json.loads(sd.OUT.read_text())
    assert "not registered" in doc["note"] and "no run" in doc["note"]
    assert not any(k.startswith("artifacts/rig/") for k in doc["inputs_sha256"])
    overlap = doc["independent_outages"]["by_schedule"]
    assert overlap["s1"]["draws_with_no_overlap"] == 0
    assert overlap["s1"]["overlap_s"]["p05"] >= 15.0
    assert overlap["relays"]["draws_with_no_overlap"] > 0
