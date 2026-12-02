"""A run of the workflow on GitHub's machines, written down so the tree can check it.

`scripts/hosted_run_record.py fetch` reads a run of `.github/workflows/validate.yml` from
the host and writes `tests/fixtures/ci/hosted_run_<id>.json`: the run, its jobs, the digest
of each archive of a share report, the reports without loss, and named lines of the logs
(D178). Held here, with no network:

- every committed record holds together (`record_problems`): each report is written again
  byte for byte, the check CI's last job runs gives on them what the record states, and
  the verdict is the one the record's own fields give;
- a record that is changed stops holding: an outcome, a time, a test dropped or added, a
  job's conclusion, the run's, the verdict, a digest, the last job's line;
- a failed share is never read as green, and a green record with a test that did not run
  is refused;
- the three runs D177 and the wave-6 review name are recorded, the two red ones as red;
- what D178 says of the green run is what its record holds.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
LOG = ROOT / "docs" / "DECISIONS.md"
GREEN = 46649753505
RED = (46640853134, 46647756538)


def _load(name: str):
    if name in sys.modules:
        return sys.modules[name]
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


hrr = _load("hosted_run_record")
PATHS = hrr.record_paths()


def _record(run_id: int) -> dict:
    return json.loads((hrr.RECORDS / f"{hrr.PREFIX}{run_id}.json").read_text())


@pytest.fixture(scope="module")
def green() -> dict:
    return _record(GREEN)


def _problems(record: dict) -> list[str]:
    # No clone is read: what a changed record breaks must not depend on the history.
    return hrr.record_problems(record, repo=None)[0]


def _first_test(record: dict, share: int = 0) -> str:
    return next(iter(record["shares"][share]["results"]))


def test_there_are_records_and_each_is_named_for_its_run():
    assert PATHS, "no record of a hosted run is committed"
    for path in PATHS:
        record = json.loads(path.read_text())
        assert path.name == f"{hrr.PREFIX}{record['run']['id']}.json"
        assert record["about"] == hrr.ABOUT
        assert record["repository"] == hrr.REPOSITORY


@pytest.mark.parametrize("path", PATHS, ids=[p.name for p in PATHS])
def test_every_committed_record_holds_together(path):
    record = json.loads(path.read_text())
    problems, _ = hrr.record_problems(record)
    assert problems == []
    # As the script writes it, so a hand edit of the layout shows.
    assert path.read_text() == json.dumps(record, indent=1) + "\n"


@pytest.mark.parametrize("path", PATHS, ids=[p.name for p in PATHS])
def test_no_record_holds_a_credential_or_a_download_address(path):
    text = path.read_text()
    for shape in ("Authorization", "X-Amz", "sig=", "archive_download_url", "token="):
        assert shape not in text


def test_the_reports_are_written_again_as_the_plugin_writes_them(green, tmp_path):
    shard = _load("pytest_shard")
    for i, report in enumerate(hrr.rebuilt(green)):
        plugin = shard.ShardPlugin(i, len(green["shares"]), tmp_path / f"s{i}.json", by="file")
        plugin.collected, plugin.selected = report["collected"], report["selected"]
        plugin.results = report["results"]
        plugin._write(finished=True, exitstatus=report["exitstatus"])
        written = (tmp_path / f"s{i}.json").read_bytes()
        assert written == hrr.report_bytes(report)
        assert hrr.sha256(written) == green["shares"][i]["report_sha256"]
        # And the split is the one the Makefile's share would run of this collection.
        assert report["selected"] == shard.share_by_file(report["collected"], i, 4)


def test_the_green_run_is_the_one_the_review_names(green):
    run = green["run"]
    assert run["head_sha"] == "7e63ea482df512e4ef76669184e34e2967ad5e83"
    assert (run["status"], run["conclusion"], run["event"]) == ("completed", "success", "push")
    assert green["verdict"] == "green"
    assert sorted(j["name"] for j in green["jobs"]) == hrr.job_names(4)
    assert {j["conclusion"] for j in green["jobs"]} == {"success"}
    check = green["check"]
    assert check["problems"] == [] and check["not_passed_or_skipped"] == []
    assert check["passed"] + len(check["skipped"]) == check["collected"] == len(green["collected"])
    last = next(j for j in green["jobs"] if j["name"] == hrr.LAST_JOB)
    assert check["line"] in last["lines"]
    assert "privacy-gate: clean" in last["lines"] and "All checks passed!" in last["lines"]
    gate = check["must_pass"][hrr.test_shares.MUST_PASS[0]]
    assert gate["outcome"] == "passed"


def test_the_red_runs_are_recorded_as_red():
    for run_id in RED:
        record = _record(run_id)
        assert record["run"]["conclusion"] == "failure"
        assert record["verdict"] == "not green"
        assert record["check"]["problems"] and record["check"]["line"] is None
        assert record["check"]["not_passed_or_skipped"]
        last = next(j for j in record["jobs"] if j["name"] == hrr.LAST_JOB)
        assert last["conclusion"] == "failure"
        assert not any(line.startswith("TEST SHARES: PASS") for line in last["lines"])


def _changed(record: dict, change) -> dict:
    other = copy.deepcopy(record)
    change(other)
    return other


def _fail_a_test(rec):
    rec["shares"][1]["results"][_first_test(rec, 1)]["outcome"] = "failed"


def _drop_a_test(rec):
    del rec["shares"][2]["results"][_first_test(rec, 2)]


def _uncollect_a_test(rec):
    rec["collected"].remove(_first_test(rec, 3))


def _move_a_time(rec):
    rec["shares"][0]["results"][_first_test(rec)]["wall_s"] += 1.0


def _skip_the_gate(rec):
    for share in rec["shares"]:
        if hrr.test_shares.MUST_PASS[0] in share["results"]:
            share["results"][hrr.test_shares.MUST_PASS[0]]["outcome"] = "skipped"


CHANGES = {
    "a test failed": _fail_a_test,
    "a test not run": _drop_a_test,
    "a test not collected": _uncollect_a_test,
    "a time moved": _move_a_time,
    "the mutation gate skipped": _skip_the_gate,
    "a share that exited 1": lambda r: r["shares"][0].update(exitstatus=1),
    "a share not finished": lambda r: r["shares"][3].update(finished=False),
    "a share that only collected": lambda r: r["shares"][2].update(collect_only=True),
    "a share split by position": lambda r: r["shares"][1].update(by="position"),
    "a job that failed": lambda r: r["jobs"][0].update(conclusion="failure"),
    "a job cancelled": lambda r: r["jobs"][-1].update(conclusion="cancelled"),
    "a job left out": lambda r: r["jobs"].pop(1),
    "the run a failure": lambda r: r["run"].update(conclusion="failure"),
    "the run still going": lambda r: r["run"].update(status="in_progress"),
    "a run of another workflow": lambda r: r["run"].update(path=".github/workflows/publish.yml"),
    "the verdict changed": lambda r: r.update(verdict="not green"),
    "a share left out": lambda r: (r["shares"].pop(), r["artifacts"].pop()),
    "an archive of another commit": lambda r: r["artifacts"][0].update(head_sha="0" * 40),
    "an archive's digest": lambda r: r["artifacts"][2].update(digest="sha256:" + "0" * 64),
    "a report's hash": lambda r: r["shares"][1].update(report_sha256="0" * 64),
    "a job's time": lambda r: r["jobs"][2].update(wall_s=r["jobs"][2]["wall_s"] - 100),
    "a count of the check": lambda r: r["check"].update(passed=r["check"]["passed"] + 1),
    "the check's line": lambda r: r["check"].update(line="TEST SHARES: PASS"),
    "the last job's line gone": lambda r: next(
        j for j in r["jobs"] if j["name"] == hrr.LAST_JOB
    ).update(lines=[]),
    "another version": lambda r: r.update(version=2),
}


@pytest.mark.parametrize("name", sorted(CHANGES))
def test_a_changed_record_does_not_hold(green, name):
    assert _problems(green) == []
    assert _problems(_changed(green, CHANGES[name])), name


def test_a_failure_is_never_green_however_the_record_is_dressed(green):
    """A record whose stated check and verdict are made to agree with a failed test is
    consistent with itself, and says not green."""
    rec = _changed(green, _fail_a_test)
    found = hrr.check_reports(hrr.rebuilt(rec), rec["collected"])
    assert found["problems"]
    for share, report in zip(rec["shares"], hrr.rebuilt(rec), strict=True):
        share["report_sha256"] = hrr.sha256(hrr.report_bytes(report))
    for art, share in zip(rec["artifacts"], rec["shares"], strict=True):
        art["report_sha256"] = share["report_sha256"]
    rec["check"] = {**rec["check"], **found, "line": None}
    assert hrr.verdict_of(rec, found) == "not green"
    rec["verdict"] = "green"
    assert any("verdict" in p for p in _problems(rec))
    rec["verdict"] = "not green"
    assert _problems(rec) == []


def test_the_token_is_sent_to_the_api_and_nowhere_else():
    with pytest.raises(hrr.RecordError):
        hrr._get("https://example.org/repos/x/y")
    source = (SCRIPTS / "hosted_run_record.py").read_text()
    assert source.count('headers["Authorization"]') == 1
    # The request that follows a redirect is built from the user agent alone.
    assert 'urllib.request.Request(where, headers={"User-Agent"' in source


def test_the_lines_kept_from_a_log_are_the_named_ones():
    log = (
        "\ufeff2026-12-01T12:54:32.2471048Z ##[group]Runner Image\n"
        "2026-12-01T12:54:32.2478762Z Image: ubuntu-26.04\n"
        "2026-12-01T12:54:43.1522212Z Using CPython 3.11.18\n"
        "2026-12-01T12:54:44.0000000Z some other line with a secret-looking word\n"
        "2026-12-01T12:54:55.3560887Z TEST SHARES: PASS (2 passed, 0 skipped, all 2 collected, "
        "each run once, in 4 shares)\n"
        "2026-12-01T12:54:55.4771567Z privacy-gate: clean\n"
        "2026-12-01T12:53:05.6312440Z 558 passed, 6 skipped, 1416 deselected, 1 warning in "
        "286.23s (0:04:46)\n"
    ).encode()
    assert hrr.log_lines(log) == [
        "Image: ubuntu-26.04",
        "Using CPython 3.11.18",
        "TEST SHARES: PASS (2 passed, 0 skipped, all 2 collected, each run once, in 4 shares)",
        "privacy-gate: clean",
        "558 passed, 6 skipped, 1416 deselected, 1 warning in 286.23s (0:04:46)",
    ]


def test_the_command_checks_the_committed_records():
    done = subprocess.run(
        [sys.executable, str(SCRIPTS / "hosted_run_record.py"), "check"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr
    assert f"run {GREEN} at 7e63ea4, green; holds" in done.stdout


def _entry(number: int) -> str:
    text = LOG.read_text()
    start = text.index(f"**D{number}. ")
    nxt = re.search(r"^\*\*D[1-9][0-9]*\. ", text[start + 4 :], re.M)
    return text[start : start + 4 + nxt.start()] if nxt else text[start:]


def test_the_decision_entry_quotes_the_record(green):
    if not LOG.is_file():
        pytest.skip("this copy of the tree has no decision log")
    entry = _entry(178)
    check = green["check"]
    shares = sorted(j["wall_s"] for j in green["jobs"] if j["name"] != hrr.LAST_JOB)
    gate_line = next(
        line
        for j in green["jobs"]
        for line in j["lines"]
        if line.startswith("dataset mutation tests")
    )
    for quoted in (
        str(GREEN),
        f"`{green['run']['head_sha'][:7]}`",
        f"`{check['line']}`",
        f"`{gate_line}`",
        f"between {shares[0]} s and {shares[-1]} s",
        f"{green['wall_s_first_job_start_to_last_job_end']} s",
        f"`tests/fixtures/ci/{hrr.PREFIX}{GREEN}.json`",
        *(str(r) for r in RED),
    ):
        assert quoted in entry, quoted
    for red in RED:
        record = _record(red)
        assert f"`{record['run']['head_sha'][:7]}`" in entry
        for nodeid in record["check"]["not_passed_or_skipped"]:
            assert nodeid.split("::")[-1] in entry, nodeid


def test_what_the_entry_says_is_now_in_the_tree_is_in_the_tree():
    """D178 corrects three sentences of D175, D176 and D177 by saying what the tree
    holds now; each is read from the tree here."""
    repro = ROOT / "tests" / "fixtures" / "repro"
    gate = json.loads((repro / "sim_gate_decision.json").read_text())
    assert gate["adopted"] is None
    assert (ROOT / "docs" / "SIM-GATE-DECISION.md").is_file()
    lanes = json.loads((repro / "fresh_clone_lanes_61f205b.json").read_text())
    assert lanes["verdict"] == "reproduced" and lanes["lanes"] is True
    assert lanes["commit"].startswith("61f205b") and len(lanes["steps"]) == 12
    entry = _entry(178)
    for name in ("sim_gate_decision.json", "fresh_clone_lanes_61f205b.json"):
        assert name in entry
