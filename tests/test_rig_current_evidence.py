"""How old the rig's record is at a release, and a run that is held (D266).

`scripts/rig_current_evidence.py` reads git and the records on file; its one command
that starts anything is given here a docker that is a function and a run that is a
function, on the toy repository of tests/test_rig_run_envelope.py. Then this
repository's own records are read. Nothing here starts docker, builds an image or runs
the rig, and no test says the rig was run.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import release_evidence as ev  # noqa: E402
import rig_current_evidence as cur  # noqa: E402
import rig_inputs_equal as rie  # noqa: E402
import rig_run_envelope as env  # noqa: E402
import test_rig_run_envelope as toy  # noqa: E402
from test_rig_run_envelope import released  # noqa: E402, F401

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")

QUIET = {"loadavg": [0.0, 0.0, 0.0], "cpus": 8, "quiet": True}
BUSY = {"loadavg": [9.0, 9.0, 9.0], "cpus": 8, "quiet": False}


def _full(repo: Path, commit: str, **over) -> dict:
    """A record as a passing run leaves it: the toy's, and what GNU time and the summary
    add."""
    body = json.loads(toy._record(repo, commit))
    body["headline"] = {"actions_in_ledger": 52}
    body["timing"] = {
        "command": "make rig-smoke",
        "exit_status": 0,
        "gnu_time": {"elapsed_wall_clock": "1:07.60"},
    }
    return {**body, **over}


def _next_release(repo: Path, files: dict[str, str] | None = None) -> str:
    """Work no run reads, and its holder H1: a release with no record of the rig."""
    return toy._holder(repo, toy._commit(repo, files or {"README.md": "words no run reads\n"}))


@pytest.fixture
def at_h1(released, tmp_path):  # noqa: F811
    repo = released["repo"]
    h1 = _next_release(repo)
    timer = tmp_path / "time"
    timer.write_text("#!/bin/sh\n")
    timer.chmod(0o755)
    return {"repo": repo, "H1": h1, "time": timer, "before": released}


def _runner(repo: Path, body: dict | None, code: int = 0, calls: list | None = None):
    """A run that is a function: writes `body` where the target would write its record."""

    def runner(cmd: list[str], cwd: Path) -> int:
        if calls is not None:
            calls.append(cmd)
        assert cmd[:2] == ["make", "rig-smoke-record"]
        out = next(w.split("=", 1)[1] for w in cmd if w.startswith("RIG_RECORD_OUT="))
        if body is not None:
            Path(out).write_text(json.dumps(body, indent=1) + "\n")
        return code

    return runner


def _run(at, body, said: list, **kw) -> int:
    kw.setdefault("docker", toy._docker([]))
    kw.setdefault("load", lambda: QUIET)
    code = kw.pop("code", 0)
    calls = kw.pop("calls", None)
    return cur.run(
        at["repo"],
        gnu_time=at["time"],
        runner=_runner(at["repo"], body, code, calls),
        say=said.append,
        **kw,
    )


# The lists --------------------------------------------------------------------------------


def test_every_check_but_the_copy_has_a_control_and_each_control_names_a_check():
    checks = [c for c, _ in cur.CHECKS]
    hows = [h for h, _, _ in cur.CONTROLS]
    assert len(set(checks)) == len(checks) and len(set(hows)) == len(hows)
    assert {e for _, e, _ in cur.CONTROLS} == set(checks) - {"copy"}


# The acceptance check, on the toy repository ------------------------------------------------


def test_the_controls_hold_on_a_toy_release_and_write_nothing(released):  # noqa: F811
    repo = released["repo"]
    # The first release of a repository has no commit of another release under it, and
    # the control that needs one is not made there: that is said, not passed over.
    with pytest.raises(cur.CurrentError, match="of-another-commit"):
        cur.controls(repo)
    _next_release(repo)
    report = cur.controls(repo)
    assert report["ok"] and report["stand_in_taken"] and report["ran_the_rig"] is False
    assert [r["control"] for r in report["controls"]] == [h for h, _, _ in cur.CONTROLS]
    assert all(r["refused_by"] == [r["expect"]] for r in report["controls"])
    assert report["checks_with_no_control"] == ["copy"]
    assert ev.dirty(repo) == []
    assert "the check may be read" in cur.controls_lines(report)[-1]


@pytest.mark.parametrize("answer", [True, False], ids=["takes-all", "refuses-all"])
def test_a_check_that_takes_everything_or_nothing_fails_its_controls(
    released,  # noqa: F811
    monkeypatch,
    answer,
):
    """The controls are there to catch a check that does not check. Here is one."""
    repo = released["repo"]
    _next_release(repo)

    def lazy(repo, body, ref="HEAD", **kw):
        return {
            "accepted": answer,
            "refusals": [] if answer else ["shape: no"],
            "ref": released["H2"],
        }

    monkeypatch.setattr(cur, "accept", lazy)
    report = cur.controls(repo)
    assert not report["ok"]
    assert "NOT to be read" in cur.controls_lines(report)[-1]
    if answer:
        assert not any(r["held"] for r in report["controls"])
    else:
        assert not report["stand_in_taken"]


def test_a_check_dropped_from_accept_is_seen_by_its_controls(released, monkeypatch):  # noqa: F811
    """One check made blind, the others as they are: its controls alone stop holding."""
    repo = released["repo"]
    _next_release(repo)
    real = cur.accept

    def blind(repo, body, ref="HEAD", **kw):
        out = real(repo, body, ref, **kw)
        out["refusals"] = [r for r in out["refusals"] if not r.startswith("hashes:")]
        out["accepted"] = not out["refusals"]
        return out

    monkeypatch.setattr(cur, "accept", blind)
    report = cur.controls(repo)
    lost = [r["control"] for r in report["controls"] if not r["held"]]
    assert lost == ["source-hash", "lock-hash", "config-hash"] and not report["ok"]


def test_the_stand_in_is_refused_as_a_record_and_never_written(released, tmp_path, capsys):  # noqa: F811
    repo = released["repo"]
    body = cur.stand_in(repo)
    assert "NOT a record of a run" in body[cur.STAND_IN]
    assert cur.accept(repo, body, control=True)["accepted"]
    (why,) = cur.accept(repo, body)["refusals"]
    assert why.startswith("shape:") and "no run wrote it" in why
    assert ev.dirty(repo) == []
    # Written to a file by hand and given to the command, it is still refused.
    f = tmp_path / "rig_smoke_0000000.json"
    f.write_text(json.dumps(cur.stand_in(ROOT)))
    assert cur.main(["accept", str(f)]) == 1
    assert "REFUSED: shape:" in capsys.readouterr().out


def test_a_record_of_this_release_is_taken_and_one_of_the_last_is_not(released):  # noqa: F811
    repo, h1 = released["repo"], released["H1"]
    record = _full(repo, h1)
    taken = cur.accept(repo, record)
    assert taken["accepted"] and taken["word"] == "evidence-only"
    # The toy's own record on file has no timing and no headline: `release_evidence.py`
    # counts it, and here it is refused for exactly those.
    on_file = json.loads(toy._record(repo, h1))
    assert ev._rig(on_file)["passed"]
    got = cur.accept(repo, on_file, name=toy.RIG.format(h1[:7]))
    assert sorted(r.split(":")[0] for r in got["refusals"]) == ["sessions", "timing"]
    _next_release(repo)
    later = cur.accept(repo, record)
    assert later["word"] == "inputs-equal" and not later["accepted"]
    (why,) = later["refusals"]
    assert why.startswith("release:") and "a record of another tree" in why


def _has_copy(refusals: list[str], name: str) -> bool:
    return any(r.startswith("copy:") and name in r for r in refusals)


def test_a_record_on_file_under_another_commit_is_a_copy(released):  # noqa: F811
    """An old record renamed for the new release: every hash is right when no input
    moved, and every other check takes it."""
    repo = released["repo"]
    h1 = _next_release(repo)
    old = _full(repo, released["H1"])
    name = toy.RIG.format(released["H1"][:7])
    toy._commit(repo, {name: json.dumps(old) + "\n", "docs/REPRODUCE.md": "runs\nrig\nmore\n"})
    renamed = {**old, "commit": h1, "note": "run at this release"}
    (why,) = cur.accept(repo, renamed)["refusals"]
    assert why.startswith("copy:") and name in why
    # A record that is on file is not a copy of itself; the same bytes under a new name,
    # even with the commit unchanged, are a copy. One second longer is what the check can
    # read as a run; whether it was one is the note's, as NOT_SAID says.
    assert not [r for r in cur.accept(repo, old, name=name)["refusals"] if r.startswith("copy:")]
    assert _has_copy(cur.accept(repo, old)["refusals"], name)
    again = {**renamed, "timing": {**old["timing"], "gnu_time": {"elapsed_wall_clock": "1:08.60"}}}
    assert cur.accept(repo, again)["accepted"]


def test_a_record_made_with_a_file_gitignore_hides_is_counted_by_d202_and_refused_here(released):  # noqa: F811
    repo = released["repo"]
    h1 = _next_release(repo)
    hidden = repo / "src" / "lacuna.egg-info" / "PKG-INFO"
    hidden.parent.mkdir()
    hidden.write_text("built\n")
    record = _full(repo, h1)
    shutil.rmtree(hidden.parent)
    assert ev._rig(record)["passed"]
    (why,) = cur.accept(repo, record)["refusals"]
    assert why.startswith("hashes: source_sha256") and "other bytes than the commit's" in why


# The age ----------------------------------------------------------------------------------


def test_the_age_counts_commits_and_release_manifests_from_git(released):  # noqa: F811
    repo = released["repo"]
    now = cur.age(repo)
    (row,) = now["records"]
    assert now["claims"]["run-at-this-holder"] and now["ran_the_rig"] is False
    assert (row["commits_since"], row["release_manifests_written_since"]) == (2, 1)
    assert now["claims"]["within-holders"] is None and now["claims"]["within-days"] is None
    assert "no limit given" in "\n".join(cur.age_lines(now))
    _next_release(repo)
    later = cur.age(repo, max_holders=1, max_days=1.0)
    (row,) = later["records"]
    assert (row["commits_since"], row["release_manifests_written_since"]) == (4, 2)
    assert row["word"] == "inputs-equal" and row["counts"]
    assert later["claims"]["record-holds"] and not later["claims"]["run-at-this-holder"]
    assert later["claims"]["within-holders"] is False and later["claims"]["within-days"] is True
    assert cur.age(repo, max_holders=2)["claims"]["within-holders"] is True
    text = "\n".join(cur.age_lines(later))
    assert "NOT of this release" in text and "release: it is of" in text
    assert ev.dirty(repo) == []


def test_a_limit_is_asked_for_only_when_it_is_given(capsys):
    assert cur.main(["age", "--require", "within-holders"]) == 2
    assert "needs its limit" in capsys.readouterr().err
    assert cur.main(["age", "--require", "ran"]) == 2


# The order --------------------------------------------------------------------------------


def _marked(repo: Path) -> tuple[dict, str]:
    body = cur.plan(repo)
    (line,) = [ln for ln in cur.plan_lines(body) if ln.startswith("plan: ->")]
    return body, line


def test_the_plan_marks_where_head_is_and_says_the_rig_is_not_asked_for_at_h1(released):  # noqa: F811
    """The toy has no record of a clone or of the dataset tests, so D202's plan stands at
    `runs` at every holder of it: the place this script calls H1."""
    repo = released["repo"]
    body, line = _marked(repo)
    assert body["stage"] == "runs" and body["run_at_this_holder"]
    assert "nothing is owed" in cur.plan_lines(body)[1]
    toy._commit(repo, {"README.md": "words no run reads\n"})
    body, line = _marked(repo)
    assert body["stage"] == "content" and "not the place" in line
    toy._holder(repo, ev.rh.head_of(repo))
    body, line = _marked(repo)
    assert body["stage"] == "runs" and not body["run_at_this_holder"]
    assert "the place. `make rig-current-evidence-run` here" in line
    # D229: the old record holds, so D202's plan asks for the other two and not the rig.
    (asked,) = [ln for ln in ev.plan_lines(repo) if "to run here:" in ln]
    assert "repro-fresh" in asked and "rig-smoke" not in asked
    lines = cur.plan_lines(body)
    assert "no record of this release" in lines[1] and "`inputs-equal`" in lines[1]
    assert any("does not ask for the rig" in ln for ln in lines)
    assert "E2 and a third holder H3" in cur.PLACES["final"][0]
    assert ev.dirty(repo) == []


def test_a_run_at_the_tip_is_held_by_a_second_commit_of_records_and_a_third_holder(released):  # noqa: F811
    """What the plan says a run at H2 costs, walked on the toy: E2, then H3."""
    repo = released["repo"]
    h2 = _next_release(repo)
    assert not cur.age(repo)["claims"]["run-at-this-holder"]
    e2 = toy._commit(
        repo,
        {
            toy.RIG.format(h2[:7]): json.dumps(_full(repo, h2)) + "\n",
            "docs/REPRODUCE.md": "runs\nrig\nrig again\n",
        },
    )
    assert not ev.status(repo)["is_holder"]
    toy._holder(repo, e2)
    report = cur.age(repo)
    assert ev.status(repo)["is_holder"]
    assert report["claims"]["run-at-this-holder"] and report["claims"]["read-is-accepted"]
    assert report["read"] == toy.RIG.format(h2[:7])


# The run, with a docker and a run that are functions ----------------------------------------


def test_a_run_that_passes_is_taken_and_leaves_the_working_copy_as_it_was(at_h1):
    repo, said, calls, asked = at_h1["repo"], [], [], []
    code = _run(at_h1, _full(repo, at_h1["H1"]), said, calls=calls, docker=toy._docker(asked))
    text = "\n".join(said)
    assert code == 0, text
    assert len(calls) == 1 and ev.dirty(repo) == []
    assert asked and all(any(c[: len(ok)] == ok for ok in rie.READ_ONLY) for c in asked)
    # In order: the gate, the controls, the run, the acceptance check.
    order = [
        text.index(w)
        for w in ("gate: go", "controls: 20 of 20", "attempt 1 ended", "accept: taken")
    ]
    assert order == sorted(order)
    assert "--require-run=rig-smoke" in said[-1]
    (log,) = sorted((ev.git_dir(repo) / cur.LOG_NAME).glob("*.json"))
    kept = json.loads(log.read_text())
    assert kept["exit"] == 0 and kept["gate"]["go"] and kept["controls"]["ok"]
    assert kept["accept"] == {"accepted": True, "refusals": []} and kept["attempt"]["passed"]
    # It ended: a second call starts nothing.
    assert _run(at_h1, _full(repo, at_h1["H1"]), [], calls=calls) == 0 and len(calls) == 1


def test_a_run_d202_would_count_is_refused_when_its_hashes_are_not_the_commits(at_h1):
    repo, said = at_h1["repo"], []
    record = _full(repo, at_h1["H1"], lock_sha256="0" * 64)
    assert _run(at_h1, record, said) == 1
    note = ev._note_of_this_tree(repo)["kinds"]["rig-smoke"]["attempts"][-1]
    assert note["passed"] is True  # the note's own rule took it
    text = "\n".join(said)
    assert "REFUSED: hashes: lock_sha256" in text and "not one of a pass of this tree" in text


@pytest.mark.parametrize(
    "body, code, word",
    [
        (None, 1, "wrote no record"),
        ({"integrity": {"ok": False, "problems": ["stopped"]}}, 0, "REFUSED: verdict"),
        ({"timing": {"command": "make rig-smoke", "exit_status": 1}}, 0, "REFUSED: timing"),
    ],
    ids=["no-record", "integrity", "exit-status"],
)
def test_a_run_that_did_not_pass_exits_1_and_stays_in_the_note(at_h1, body, code, word):
    repo, said = at_h1["repo"], []
    record = None if body is None else _full(repo, at_h1["H1"], **body)
    assert _run(at_h1, record, said, code=code) == 1
    assert word in "\n".join(said)
    assert ev._note_of_this_tree(repo)["kinds"]["rig-smoke"]["attempts"][-1]["state"] == "ended"
    assert ev.dirty(repo) == []


def test_nothing_is_started_when_the_gate_the_controls_or_the_machine_say_no(at_h1, monkeypatch):
    repo, calls = at_h1["repo"], []
    good = _full(repo, at_h1["H1"])

    def stopped(**kw) -> str:
        said: list = []
        want = kw.pop("want", 2)
        assert _run(at_h1, good, said, calls=calls, **kw) == want
        assert calls == []
        return "\n".join(said)

    assert "docker does not answer" in stopped(docker=lambda *a: (127, ""))
    assert "not quiet by the clone's rule" in stopped(load=lambda: BUSY, require_quiet=True, want=4)
    (repo / "README.md").write_text("an edit\n")
    assert "the working copy has 1 changes" in stopped()
    toy._git(repo, "checkout", "--", "README.md")
    # Another run of the evidence at this tree, alive: this process stands in for it.
    note = ev.Ledger.open(repo)
    note.attempts("dataset-profile").append({"n": 1, "state": "running", "pid": os.getpid()})
    note.save()
    assert "attempt 1 of dataset-profile is being run" in stopped()
    note.attempts("dataset-profile")[-1]["state"] = "ended"
    note.save()
    real = cur.controls
    monkeypatch.setattr(cur, "controls", lambda repo: {**real(repo), "ok": False})
    assert "did not hold its controls" in stopped()
    assert "rig-smoke" not in ev._note_of_this_tree(repo)["kinds"]
    monkeypatch.setattr(cur, "controls", real)
    assert _run(at_h1, good, [], calls=calls) == 0 and len(calls) == 1


def test_a_run_beside_another_is_made_only_when_asked(at_h1):
    repo, calls = at_h1["repo"], []
    note = ev.Ledger.open(repo)
    note.attempts("repro-fresh").append({"n": 1, "state": "running", "pid": os.getpid()})
    note.save()
    assert _run(at_h1, _full(repo, at_h1["H1"]), [], calls=calls) == 2 and calls == []
    assert _run(at_h1, _full(repo, at_h1["H1"]), [], calls=calls, beside=True) == 0
    assert len(calls) == 1


def test_a_dry_run_starts_nothing_and_writes_nothing(at_h1):
    repo, said, calls = at_h1["repo"], [], []
    assert _run(at_h1, _full(repo, at_h1["H1"]), said, calls=calls, dry_run=True) == 0
    text = "\n".join(said)
    assert calls == [] and "make rig-smoke-record RIG_RECORD_OUT=" in text
    assert "controls: 20 of 20 held" in text and "nothing was started" in said[-1]
    assert not ev.ledger_path(repo).exists()
    assert not (ev.git_dir(repo) / cur.LOG_NAME).exists() and ev.dirty(repo) == []
    said = []
    assert _run(at_h1, None, said, calls=calls, dry_run=True, docker=lambda *a: (127, "")) == 2
    assert calls == [] and "a run would be refused here" in "\n".join(said)


# This repository's tree -------------------------------------------------------------------

RECORDS = rie.working_records(ROOT)
FAILED = sorted((ROOT / rie.FIXTURES).glob("rig_failed_*.json"))


@pytest.mark.parametrize("name", sorted(RECORDS))
def test_each_rig_record_on_file_is_taken_as_a_run_of_the_commit_it_names(name):
    """The check is not one that refuses real records: each is read at its own commit."""
    body = RECORDS[name]
    if ev.resolve(ROOT, body["commit"]) is None:
        pytest.skip(f"{body['commit'][:7]} is not in this clone")
    report = cur.accept(ROOT, body, body["commit"], name=f"{rie.FIXTURES}/{name}")
    assert report["word"] == "exact"
    if "timing" in body:
        assert report["refusals"] == []
    else:
        # The first record on file was made before the target was timed (rig_smoke.json).
        assert [r.split(":")[0] for r in report["refusals"]] == ["timing"]


@pytest.mark.parametrize("path", FAILED, ids=[p.name for p in FAILED])
def test_the_record_of_a_run_that_did_not_pass_is_refused_at_its_own_commit(path):
    body = json.loads(path.read_text())
    if ev.resolve(ROOT, body["commit"]) is None:
        pytest.skip(f"{body['commit'][:7]} is not in this clone")
    by = {r.split(":")[0] for r in cur.accept(ROOT, body, body["commit"])["refusals"]}
    assert {"verdict", "timing", "sessions"} <= by and "hashes" not in by


def test_the_controls_hold_at_this_tree_and_no_claim_of_a_run_is_made_without_one():
    try:
        report = cur.controls(ROOT)
        now = cur.age(ROOT)
    except (cur.CurrentError, ev.EvidenceError, ev.rh.HolderError) as e:
        pytest.skip(f"the history here does not reach far enough: {e}")
    assert report["ok"], cur.controls_lines(report)
    assert now["ran_the_rig"] is False
    assert now["claims"]["run-at-this-holder"] == rie.status(ROOT)["claims"]["run-at-this-holder"]
    if now["claims"]["run-at-this-holder"]:
        assert now["claims"]["read-is-accepted"], now["read_refusals"]


def test_the_page_is_what_the_script_writes_and_no_record_or_commit_is_in_it():
    """D241 met a page that a new record changed and a commit of records could not
    carry. This one is made from the script's lists alone, so a new record leaves it."""
    import re

    text = cur.DOC.read_text()
    assert text == cur.doc_text()
    assert "No run of the rig was made to write it" in text
    assert "rig_smoke_" not in text and not re.search(r"\b[0-9a-f]{7,40}\b", text)
    assert "/home/" not in text
    for name, _ in cur.CHECKS:
        assert f"| `{name}` |" in text
    for how, expect, _ in cur.CONTROLS:
        assert f"| `{how}` |" in text and f"| `{expect}` |" in text
    assert ev.path_class(cur.DOC.relative_to(ROOT).as_posix()) is None


def test_the_makefile_has_the_targets_and_validate_runs_none_of_them():
    make = (ROOT / "Makefile").read_text()
    phony = next(ln for ln in make.splitlines() if ln.startswith(".PHONY:")).split()
    script = "uv run python scripts/rig_current_evidence.py"
    for target, command in (
        ("rig-current-evidence", "age $(RIG_CURRENT_EVIDENCE_ARGS)"),
        ("rig-current-evidence-plan", "plan"),
        ("rig-current-evidence-controls", "controls $(RIG_CURRENT_EVIDENCE_ARGS)"),
        ("rig-current-evidence-run", "run $(RIG_CURRENT_EVIDENCE_ARGS)"),
        ("rig-current-evidence-doc", "doc $(DOC_ARGS)"),
    ):
        assert target in phony
        assert rie.recipe(make, target) == f"{script} {command}"
    assert "rig-current-evidence-accept" in phony
    assert f"{script} accept $(FILE)" in rie.recipe(make, "rig-current-evidence-accept")
    validate = next(ln for ln in make.splitlines() if ln.startswith("validate:"))
    assert "rig-" not in validate
    # The new targets moved neither recipe of a run nor a line every recipe runs under.
    assert env.make_globals(make) == [
        "export PYTHONPATH := $(CURDIR)/src",
        "export COPYFILE_DISABLE := 1",
    ]
    assert rie.smoke_params(make) == {"sessions": 4.0, "pace": 0.5, "stagger": 1.0}


def test_the_script_starts_no_process_of_its_own():
    text = (ROOT / "scripts" / "rig_current_evidence.py").read_text()
    # git is asked through release_evidence.py, docker through D229's reading list, the
    # run through release_evidence.run: nothing is started from this file.
    for word in ("subprocess", "Popen", "os.system", "import os"):
        assert word not in text, word
