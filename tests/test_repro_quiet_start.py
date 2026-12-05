"""When a clone was started, and what a comparison of attempts says of the load (D267).

Every run here is of a toy repository made in the test, with toy steps, a load that the
test supplies and a clock that the test supplies: nothing of this repository is cloned,
no report of it is compared, and no figure here is a measurement of a machine.
What is held: a wait or a refusal is kept and never turns a reading into a quiet one;
a comparison reads the load out whatever its verdict; a difference is never put down to
the load; and what a reader asks of the load changes an exit status and nothing else."""

from __future__ import annotations

import copy
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import repro_repeat as rr  # noqa: E402

spec = importlib.util.spec_from_file_location(
    "fresh_clone_repro", ROOT / "scripts/fresh_clone_repro.py"
)
fc = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = fc  # dataclasses looks the module up while the class is built
spec.loader.exec_module(fc)

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")
QUIET, BUSY = [0.5, 0.5, 0.5], [9.5, 9.0, 8.0]
SHA = "c" * 40


def _git(cwd: Path, *args: str) -> str:
    ident = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    r = subprocess.run(["git", *ident, *args], cwd=cwd, check=True, capture_output=True, text=True)
    return r.stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    src = tmp_path / "src"
    src.mkdir()
    _git(src, "init", "-q")
    (src / "table.tex").write_text("1 & 2\n")
    _git(src, "add", ".")
    _git(src, "commit", "-q", "-m", "one")
    return src


def _toy(name: str, code: str = "pass"):
    return fc.Step(name, (sys.executable, "-c", code))


class Clock:
    """Times a test hands out, a minute apart, in the form the reports write."""

    def __init__(self, hour: int = 10):
        self.hour, self.minute = hour, 0

    def __call__(self) -> str:
        self.minute += 1
        return f"2000-01-01T{self.hour:02d}:{self.minute:02d}:00Z"


@pytest.fixture
def eight(monkeypatch):
    monkeypatch.setattr(fc, "cpus", lambda: 8)


def _waits(readings, asked_s: float, step_s: float = 20.0) -> tuple[dict, list[float]]:
    """A wait over the readings given, on a clock that moves only when the wait sleeps."""
    now, slept, left = [0.0], [], list(readings)
    load = lambda: left.pop(0) if len(left) > 1 else left[0]  # noqa: E731

    def sleep(s: float) -> None:
        slept.append(s)
        now[0] += s

    return fc.wait_for_quiet(asked_s, sleep=sleep, load=load, clock=lambda: now[0]), slept


# The wait ----------------------------------------------------------------------------------


def test_a_wait_that_finds_quiet_keeps_the_load_it_waited_out(eight):
    waited, slept = _waits([BUSY, [5.0, 9, 9], [3.0, 9, 9], [1.9, 9, 9]], asked_s=600)
    assert waited["found"] is True and slept == [fc.QUIET_POLL_S] * 3
    assert waited["waited_s"] == 60.0 and waited["asked_s"] == 600 and waited["readings"] == 4
    # The first reading is the load that was there before the waiting: it is not lost.
    assert waited["load_1m_first"] == 9.5 and waited["load_1m_last"] == 1.9
    assert waited["load_1m_least"] == 1.9


def test_a_wait_that_finds_none_says_so_and_does_not_wait_longer_than_asked(eight):
    waited, slept = _waits([BUSY, [2.5, 9, 9], BUSY], asked_s=50)
    assert waited["found"] is False and sum(slept) == 50 and slept[-1] == 10
    # A dip that was not quiet by the rule is the least reading, and is not a quiet start.
    assert waited["load_1m_least"] == 2.5 and waited["load_1m_last"] == 9.5
    at_once, slept = _waits([QUIET], asked_s=600)
    assert at_once["found"] is True and slept == [] and at_once["waited_s"] == 0.0


def test_a_wait_on_a_system_that_keeps_no_load_never_finds_quiet(eight):
    waited, _ = _waits([None], asked_s=40)
    assert waited["found"] is None and waited["readings"] == 0
    assert waited["load_1m_first"] is None and waited["load_1m_least"] is None


def test_the_wait_polls_as_the_profiler_does():
    text = (ROOT / "scripts/dataset_tests_profile.py").read_text()
    theirs = re.search(r"^QUIET_POLL_S = ([0-9.]+)$", text, re.M)
    assert theirs and float(theirs[1]) == fc.QUIET_POLL_S


# The command: what starts, what is refused, what is written --------------------------------


def _stub(seen: list):
    def reproduce(*args, **kwargs):
        seen.append(args)
        return {
            "verdict": "reproduced",
            "exit_status": 0,
            "commit": SHA,
            "steps": [],
            "not_requested": [],
            "load": {"before": BUSY, "cpus": 8, "quiet_at_start": False},
        }

    return reproduce


def test_a_wait_that_found_no_quiet_starts_the_run_under_load_and_says_so(
    eight, monkeypatch, capsys
):
    seen: list = []
    monkeypatch.setattr(fc, "load_reading", lambda: list(BUSY))
    monkeypatch.setattr(fc.time, "sleep", lambda s: None)
    monkeypatch.setattr(fc, "reproduce", _stub(seen))
    assert fc.main(["--wait-quiet", "0"]) == 0
    waited, refusals = seen[0][-2], seen[0][-1]
    assert waited["found"] is False and waited["load_1m_first"] == 9.5 and refusals is None
    said = capsys.readouterr().out
    assert "quiet was not found" in said
    assert "started under the load" in said
    assert "not kept (no --refusals): not known, which is not none" in said
    with pytest.raises(SystemExit):
        fc.main(["--wait-quiet", "-1"])


def test_a_refusal_is_kept_as_a_line_and_is_not_an_attempt(eight, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fc, "load_reading", lambda: list(BUSY))
    monkeypatch.setattr(fc, "git", lambda args, cwd: SHA + "\n")
    monkeypatch.setattr(fc, "utc", Clock())
    monkeypatch.setattr(fc, "reproduce", lambda *a, **k: pytest.fail("a run was started"))
    out, kept = tmp_path / "r.json", tmp_path / "refusals.jsonl"
    asked = ["--require-quiet", "--report", str(out), "--refusals", str(kept)]
    assert fc.main(asked) == fc.NOT_QUIET
    assert fc.main([*asked, "--wait-quiet", "0"]) == fc.NOT_QUIET
    # Two refusals, two lines; no report, no state of a run, nothing else.
    assert sorted(p.name for p in tmp_path.iterdir()) == ["refusals.jsonl"]
    lines = [json.loads(x) for x in kept.read_text().splitlines()]
    assert [x["utc"] for x in lines] == ["2000-01-01T10:01:00Z", "2000-01-01T10:02:00Z"]
    assert all(x["commit"] == SHA and x["load"] == BUSY and x["cpus"] == 8 for x in lines)
    assert lines[0]["waited"] is None and lines[1]["waited"]["found"] is False
    assert lines[0]["rule"] == {"quiet_start_load_1m_per_cpu_at_most": 0.25}
    said = capsys.readouterr().out
    assert "Nothing was cloned or run; the refusal is a line of refusals.jsonl" in said
    told = fc.refused_before(kept, SHA)
    assert told["times"] == 2 and told["kept"] is True and told["of_other_commits"] == 0
    assert fc.refused_before(kept, "d" * 40)["times"] == 0
    assert fc.refused_before(kept, "d" * 40)["of_other_commits"] == 2


def test_a_refusal_keeps_the_reading_that_refused_not_a_later_one(eight, tmp_path, monkeypatch):
    readings = iter([BUSY, QUIET])
    monkeypatch.setattr(fc, "load_reading", lambda: next(readings))
    monkeypatch.setattr(fc, "git", lambda args, cwd: SHA + "\n")
    monkeypatch.setattr(fc, "reproduce", lambda *a, **k: pytest.fail("a run was started"))
    kept = tmp_path / "refusals.jsonl"
    assert fc.main(["--require-quiet", "--refusals", str(kept)]) == fc.NOT_QUIET
    (line,) = [json.loads(x) for x in kept.read_text().splitlines()]
    assert line["load"] == BUSY and line["kind"] == "repro-fresh"


def test_a_file_of_refusals_that_is_not_ours_stops_the_run_and_is_not_repaired(
    eight, tmp_path, monkeypatch
):
    monkeypatch.setattr(fc, "load_reading", lambda: list(QUIET))
    monkeypatch.setattr(fc, "git", lambda args, cwd: SHA + "\n")
    monkeypatch.setattr(fc, "reproduce", lambda *a, **k: pytest.fail("a run was started"))
    kept = tmp_path / "refusals.jsonl"
    good = json.dumps(fc.refusal(SHA, BUSY, None))
    for bad in ("not json", "[]", json.dumps({"schema": "other"}), good.replace(SHA, "c" * 7)):
        kept.write_text(good + "\n" + bad + "\n")
        before = kept.read_bytes()
        with pytest.raises(SystemExit, match="line 2 of refusals.jsonl"):
            fc.main(["--refusals", str(kept)])
        assert kept.read_bytes() == before
    assert fc.refused_before(None, SHA) == {"kept": False}
    assert fc.refused_before(tmp_path / "none.jsonl", SHA)["times"] == 0


def test_disclose_none_is_an_explicit_statement_not_an_empty_list(eight, monkeypatch):
    seen: list = []
    monkeypatch.setattr(fc, "load_reading", lambda: list(QUIET))
    monkeypatch.setattr(fc, "reproduce", _stub(seen))
    assert fc.main(["--disclose-none"]) == 0
    assert seen[0][9] == [fc.NOTHING_ELSE]
    with pytest.raises(SystemExit):
        fc.main(["--disclose-none", "--disclose", "something"])


# Toy runs: what the report keeps -----------------------------------------------------------


@needs_git
def test_a_quiet_start_after_refusals_and_a_wait_keeps_both_and_is_still_what_the_rule_says(
    eight, repo, tmp_path, monkeypatch
):
    sha = _git(repo, "rev-parse", "HEAD")
    kept = tmp_path / "refusals.jsonl"
    monkeypatch.setattr(fc, "utc", Clock())
    for line in (
        fc.refusal(sha, BUSY, None),
        fc.refusal(sha, BUSY, None),
        fc.refusal(SHA, BUSY, None),
    ):
        fc.note_refusal(kept, line)
    monkeypatch.setattr(fc, "load_reading", lambda: list(QUIET))
    waited = {"asked_s": 600, "waited_s": 40.0, "readings": 3, "load_1m_first": 9.5, "found": True}
    report = fc.reproduce(repo, "HEAD", [_toy("lint")], waited=waited, refusals=kept)
    load = report["load"]
    assert report["verdict"] == "reproduced" and load["quiet_at_start"] is True
    assert load["waits"] == [waited] and load["before"] == QUIET
    told = load["refused_before"]
    assert told["kept"] is True and told["times"] == 2 and told["of_other_commits"] == 1
    assert [x["load"] for x in told["each"]] == [BUSY, BUSY]
    assert told["file_sha256"] == fc.hashlib.sha256(kept.read_bytes()).hexdigest()
    assert report["clock"]["each_start_utc"] == ["2000-01-01T10:04:00Z"]
    assert report["clock"]["ended_utc"] > report["clock"]["each_start_utc"][0]


@needs_git
def test_a_wait_does_not_make_a_busy_start_quiet_and_no_file_is_not_no_refusal(
    eight, repo, monkeypatch
):
    monkeypatch.setattr(fc, "load_reading", lambda: list(BUSY))
    waited = {"asked_s": 60, "waited_s": 60.0, "readings": 4, "load_1m_first": 9.5, "found": False}
    report = fc.reproduce(repo, "HEAD", [_toy("lint")], waited=waited)
    assert report["verdict"] == "reproduced"  # the load takes nothing from a step that passed
    assert report["load"]["quiet_at_start"] is False and report["load"]["waits"] == [waited]
    assert report["load"]["refused_before"] == {"kept": False}
    plain = fc.reproduce(repo, "HEAD", [_toy("lint")])
    assert plain["load"]["waits"] == [None]


@needs_git
def test_a_run_taken_up_keeps_the_wait_and_the_time_of_each_start(
    eight, repo, tmp_path, monkeypatch
):
    monkeypatch.setattr(fc, "load_reading", lambda: list(QUIET))
    monkeypatch.setattr(fc, "utc", Clock())
    keep, partial = tmp_path / "keep", tmp_path / "r.json.partial"
    flag = tmp_path / "second"
    stop = (
        f"import os, signal; os.path.exists({str(flag)!r}) or os.kill(os.getpid(), signal.SIGTERM)"
    )
    steps = [_toy("lint"), _toy("test", stop)]
    one = {"asked_s": 60, "waited_s": 20.0, "readings": 2, "load_1m_first": 4.0, "found": True}
    first = fc.reproduce(repo, "HEAD", steps, keep=keep, partial=partial, waited=one)
    assert first["verdict"] == "unfinished" and first["clock"]["ended_utc"] is None
    # A state written before D267 holds no wait and no time for its start.
    old = copy.deepcopy(first)
    del old["clock"], old["load"]["waits"], old["load"]["refused_before"]
    flag.write_text("")
    for state, waits, times in (
        (first, [one, None], ["2000-01-01T10:01:00Z", "2000-01-01T10:02:00Z"]),
        (old, [None, None], [None, "2000-01-01T10:04:00Z"]),
    ):
        partial.write_text(json.dumps(state))
        again = fc.reproduce(repo, "HEAD", steps, keep=keep, partial=partial, resume=True)
        assert again["verdict"] == "reproduced" and again["load"]["waits"] == waits
        assert again["clock"]["each_start_utc"] == times
    assert rr.span(again) is None  # a first start with no time is not given one


# Toy runs set beside one another -----------------------------------------------------------


def _attempt(repo: Path, monkeypatch, load: list[float], hour: int, seconds: float, **kw) -> dict:
    monkeypatch.setattr(fc, "load_reading", lambda: list(load))
    monkeypatch.setattr(fc, "utc", Clock(hour))
    report = fc.reproduce(repo, "HEAD", [_toy("lint"), _toy("test")], **kw)
    for i, step in enumerate(report["steps"]):
        step["seconds"] = seconds + i  # the toy's own seconds are of no interest
    return report


@needs_git
def test_two_toy_attempts_that_agree_under_load_read_as_agreeing_under_load(
    eight, repo, monkeypatch
):
    a = _attempt(repo, monkeypatch, BUSY, 10, 5.0)
    b = _attempt(repo, monkeypatch, BUSY, 12, 9.0)
    r = rr.compare([("a.json", a), ("b.json", b)])
    assert r["verdict"] == "agree" and rr.exit_status(r) == 0  # nothing was asked
    assert r["load"]["quiet_at_start"] == {"yes": [], "no": ["a.json", "b.json"], "not_told": []}
    assert r["load"]["word"] == "no attempt of the 2 was quiet at the start by its rule"
    assert r["load"]["one_after_the_other"] == [["a.json", "b.json"]] and not r["load"]["at_once"]
    text = rr.lines(r)
    assert text[-1].startswith("repeat: AGREE: ") and text[-1].endswith(r["load"]["word"])
    assert sum("NOT QUIET at the start" in x for x in text) == 2
    assert "refusals not kept: not known, which is not none" in "\n".join(text)
    view = r["load"]["attempts"]["a.json"]
    assert view["before_1m_per_cpu"] == round(9.5 / 8, 2) and view["refused_before"] == rr.NOT_KEPT


@needs_git
@pytest.mark.parametrize(
    "loads, want, met",
    [((BUSY, BUSY), 1, False), ((BUSY, QUIET), 1, True), ((BUSY, QUIET), 2, False)],
)
def test_what_is_asked_of_the_load_changes_the_exit_and_not_the_verdict(
    eight, repo, monkeypatch, loads, want, met
):
    found = [
        (f"{i}.json", _attempt(repo, monkeypatch, load, 10 + 2 * i, 5.0 + i))
        for i, load in enumerate(loads)
    ]
    plain = rr.compare(found)
    r = rr.compare(found, {"quiet_attempts": want})
    assert r["verdict"] == plain["verdict"] == "agree"
    # Asking adds an answer under `criteria` and changes nothing else of the comparison.
    assert r | {"criteria": []} == plain
    assert [c["met"] for c in r["criteria"]] == [met]
    assert rr.exit_status(r) == (0 if met else rr.NOT_AS_ASKED)
    last = rr.lines(r)[-1]
    assert ("NOT AS ASKED" in last) is (not met) and "load: " in last
    assert rr.NOT_AS_ASKED not in rr.EXIT.values()


@needs_git
def test_a_result_that_differs_under_load_differs_and_the_load_is_not_its_reason(
    eight, repo, monkeypatch
):
    a = _attempt(repo, monkeypatch, QUIET, 10, 5.0)
    b = _attempt(repo, monkeypatch, BUSY, 12, 9.0)
    b["steps"][1].update(status="failed", exit_status=1)
    b["verdict"] = "failed"
    for asked in (None, {"quiet_attempts": 1}, {"quiet_attempts": 2, "successive": True}):
        r = rr.compare([("a.json", a), ("b.json", b)], asked)
        assert r["verdict"] == "differ" and rr.exit_status(r) == 1
        text = rr.lines(r)
        assert (
            "repeat: load: a result that differs differs: the load is not read as its reason"
            in text
        )
        assert text[-1].startswith("repeat: DIFFER: ") and "1 of the 2 attempts quiet" in text[-1]
    assert not any("load" in d["result"] or "quiet" in d["result"] for d in r["results_differ"])


@needs_git
def test_two_attempts_that_ran_at_once_are_said_to_have_and_are_not_successive(
    eight, repo, monkeypatch
):
    a = _attempt(repo, monkeypatch, QUIET, 10, 5.0)
    b = _attempt(repo, monkeypatch, QUIET, 10, 9.0)  # the same hour: the same minutes
    c = _attempt(repo, monkeypatch, QUIET, 12, 7.0)
    r = rr.compare([("a.json", a), ("b.json", b), ("c.json", c)], {"successive": True})
    assert r["verdict"] == "agree" and r["load"]["at_once"] == [["a.json", "b.json"]]
    assert r["load"]["one_after_the_other"] == [["a.json", "c.json"], ["b.json", "c.json"]]
    assert rr.exit_status(r) == rr.NOT_AS_ASKED
    text = rr.lines(r)
    assert any(x.startswith("repeat: load: AT ONCE: a.json and b.json") for x in text)
    assert "1 pair(s) ran at once" in text[-1] and "every one of the 3 attempts" in text[-1]
    apart = rr.compare([("a.json", a), ("c.json", c)], {"successive": True})
    assert rr.exit_status(apart) == 0 and apart["criteria"][0]["why"] == "no two overlap"
    # A report that holds no times is not taken as having run apart.
    del c["clock"]
    untold = rr.compare([("a.json", a), ("c.json", c)], {"successive": True})
    assert untold["load"]["times_not_told"] == ["c.json"] and not untold["load"]["at_once"]
    assert rr.exit_status(untold) == rr.NOT_AS_ASKED
    assert "holds no times: c.json" in rr.lines(untold)[-1]


@needs_git
def test_a_quiet_start_that_was_waited_for_or_refused_first_is_said_to_be_chosen(
    eight, repo, tmp_path, monkeypatch
):
    sha = _git(repo, "rev-parse", "HEAD")
    kept, empty = tmp_path / "refusals.jsonl", tmp_path / "none.jsonl"
    monkeypatch.setattr(fc, "utc", Clock(8))
    fc.note_refusal(kept, fc.refusal(sha, BUSY, None))
    waited = {"asked_s": 600, "waited_s": 40.0, "readings": 3, "load_1m_first": 9.5, "found": True}
    a = _attempt(repo, monkeypatch, QUIET, 10, 5.0, refusals=kept)
    b = _attempt(repo, monkeypatch, QUIET, 12, 9.0, refusals=empty, waited=waited)
    c = _attempt(repo, monkeypatch, QUIET, 14, 7.0, refusals=empty)
    d = _attempt(repo, monkeypatch, QUIET, 16, 8.0)
    found = [("a.json", a), ("b.json", b), ("c.json", c), ("d.json", d)]
    r = rr.compare(found, {"refusals_told": True, "quiet_attempts": 4})
    assert r["verdict"] == "agree"
    assert r["load"]["quiet_start_chosen"] == ["a.json", "b.json"]
    assert r["load"]["quiet_start_refusals_not_known"] == ["d.json"]
    views = r["load"]["attempts"]
    assert [views[n]["refused_before"] for n, _ in found] == [1, 0, 0, rr.NOT_KEPT]
    assert [c["met"] for c in r["criteria"]] == [True, False]
    assert rr.exit_status(r) == rr.NOT_AS_ASKED
    text = "\n".join(rr.lines(r))
    assert "a.json: its quiet start came after a wait or a refusal" in text
    assert "waited 40.0 s of 600 from a load of 9.5, quiet found" in text
    assert "refused 1 time(s) before it began" in text
    assert "not met: every report kept a file of refusals (not kept in: d.json)" in text
    kept_by_all = rr.compare(found[:3], {"refusals_told": True})
    assert rr.exit_status(kept_by_all) == 0


@needs_git
def test_a_report_that_says_nothing_of_the_load_is_never_counted_as_quiet(eight, repo, monkeypatch):
    a = _attempt(repo, monkeypatch, QUIET, 10, 5.0)
    b = _attempt(repo, monkeypatch, QUIET, 12, 9.0)
    del b["load"], b["disclosed"], b["clock"]  # as a report made before D253 is
    c = _attempt(repo, monkeypatch, QUIET, 14, 7.0)
    c["load"]["quiet_at_start"] = None  # a system that keeps no load average
    r = rr.compare(
        [("a.json", a), ("b.json", b), ("c.json", c)], {"quiet_attempts": 2, "load_told": True}
    )
    assert r["verdict"] == "agree"
    assert r["load"]["quiet_at_start"] == {
        "yes": ["a.json"],
        "no": [],
        "not_told": ["b.json", "c.json"],
    }
    assert r["load"]["word"].startswith("2 of 3 report(s) do not say whether the start was quiet")
    assert [c["met"] for c in r["criteria"]] == [False, False]
    assert rr.exit_status(r) == rr.NOT_AS_ASKED
    text = "\n".join(rr.lines(r))
    assert "b.json: holds no reading of the load (made before D253)" in text
    assert "not told in: b.json, c.json" in text


@needs_git
def test_the_command_asks_with_flags_and_nothing_compared_answers_nothing(
    eight, repo, tmp_path, monkeypatch, capsys
):
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    a.write_text(json.dumps(_attempt(repo, monkeypatch, BUSY, 10, 5.0)))
    b.write_text(json.dumps(_attempt(repo, monkeypatch, QUIET, 12, 9.0)))
    files = [str(a), str(b)]
    assert rr.main(files) == 0
    assert rr.main([*files, "--quiet-attempts", "1", "--successive", "--load-told"]) == 0
    assert rr.main([*files, "--quiet-attempts", "2"]) == rr.NOT_AS_ASKED
    assert rr.main([*files, "--refusals-told"]) == rr.NOT_AS_ASKED
    assert rr.main([*files, "--repeat-counts"]) == rr.NOT_AS_ASKED
    capsys.readouterr()
    assert rr.main([*files, "--quiet-attempts", "2", "--json"]) == rr.NOT_AS_ASKED
    body = json.loads(capsys.readouterr().out)
    assert body["verdict"] == "agree" and body["load"]["decision"] == rr.LOAD_DECISION
    assert body["criteria"] == [
        {
            "criterion": "at least 2 attempt(s) quiet at the start",
            "met": False,
            "why": "1 of 2 quiet at the start",
        }
    ]
    # A copy is one attempt: nothing is compared, and a criterion does not make it more.
    assert rr.main([str(a), str(a), "--quiet-attempts", "1"]) == 2
    assert "nothing asked of the load is answered" in capsys.readouterr().err


def test_the_makefile_and_the_page_name_what_was_added():
    make = (ROOT / "Makefile").read_text()
    fresh = next(ln for ln in make.splitlines() if ln.startswith("repro-fresh:"))
    repeat = next(ln for ln in make.splitlines() if ln.startswith("repro-repeat:"))
    assert "--wait-quiet" in fresh and "--refusals" in fresh and "D267" in fresh
    for flag in ("--quiet-attempts", "--successive", "--load-told", "--refusals-told"):
        assert flag in repeat, flag
    assert "exit 3" in repeat.lower()
    page = (ROOT / "docs/REPRODUCE.md").read_text()
    for word in ("--wait-quiet", "--refusals", "--quiet-attempts", "--successive", "D267"):
        assert word in page, word
