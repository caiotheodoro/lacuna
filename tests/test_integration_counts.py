"""Integration-count blocks, placement, red-holder wording and fixed-range records (D263).

Toy-repository tests hold `scripts/integration_counts.py` to git, including the wave-13
undercount failure shape; history-dependent tests skip where that history is absent.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "integration_counts.py"
RECORD = ROOT / "tests" / "fixtures" / "repro" / "integration_counts.json"

_spec = importlib.util.spec_from_file_location("integration_counts", SCRIPT)
ic = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ic)

WHO = "A Person <person@example.invalid>"
_ENV = {
    **{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
    "GIT_AUTHOR_NAME": "A Person",
    "GIT_AUTHOR_EMAIL": "person@example.invalid",
    "GIT_COMMITTER_NAME": "A Person",
    "GIT_COMMITTER_EMAIL": "person@example.invalid",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
}


def git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=_ENV)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def commit(repo: Path, name: str, text: str, message: str | None = None) -> str:
    (repo / name).write_text(text)
    git(repo, "add", name)
    git(repo, "commit", "-q", "-m", message or f"add {name}")
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture
def toy(tmp_path: Path) -> tuple[Path, str]:
    """A base, then a branch with two merged lanes of two commits each and one commit of
    its own: seven commits over the base, five with one parent, two merges."""
    repo = tmp_path / "toy"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    base = commit(repo, "base.txt", "base\n")
    git(repo, "checkout", "-q", "-b", "integrated")
    for lane in ("a", "b"):
        git(repo, "checkout", "-q", "-b", f"lane-{lane}", base)
        commit(repo, f"{lane}1.txt", "one\ntwo\n")
        commit(repo, f"{lane}2.txt", "one\n")
        git(repo, "checkout", "-q", "integrated")
        git(repo, "merge", "-q", "--no-ff", "-m", f"merge lane {lane}", f"lane-{lane}")
    commit(repo, "base.txt", "base, changed\n", "change the base file")
    return repo, base


def run(*args: str, repo: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--repo", str(repo), *args],
        capture_output=True,
        text=True,
        env=_ENV,
    )


def test_the_counts_are_gits(toy):
    repo, base = toy
    c = ic.counts(repo, base, "HEAD")
    assert (c["commits"], c["non_merge"], c["merges"], c["first_parent"]) == (7, 5, 2, 3)
    assert (c["files"], c["lines_added"], c["lines_removed"]) == (5, 7, 1)
    assert c["authors"] == {WHO: 7} and c["committers"] == {WHO: 7}
    assert c["attribution_commits"] == []
    assert c["base"] == base and c["tip"] == git(repo, "rev-parse", "HEAD")
    # The base may be named by any ref; the block names both commits in full.
    assert ic.counts(repo, "main", "integrated") == c
    text = ic.block(c)
    assert f"- base `{base}`" in text and f"- tip `{c['tip']}`" in text
    assert "- 7 commits over the base (5 non-merge, 2 merges; 3 on the first-parent line)" in text
    assert "- 5 files differ, +7/-1\n" in text


def _ledger(holder: str, release: str) -> dict:
    out = json.loads(json.dumps(ic.RED_HOLDER_LEDGER))
    out["records"] = [
        {
            "holder": holder,
            "release_commit": release,
            "outcome": "validate_failed",
            "scope": "holder_only",
            "surface": "local_validate",
            "evidence": "a test",
        }
    ]
    return out


def _red_holder(repo: Path) -> tuple[str, str]:
    """HEAD as a release commit, then a holder-shaped commit of its manifest."""
    release = git(repo, "rev-parse", "HEAD")
    (repo / "artifacts/release").mkdir(parents=True, exist_ok=True)
    holder = commit(
        repo,
        "artifacts/release/manifest.json",
        json.dumps({"commit": release}) + "\n",
        "the two records, in shape",
    )
    commit(repo, "after-red-holder.txt", "corrected\n", "correction after the red holder")
    return holder, release


def test_the_red_holder_ledger_is_typed_and_has_no_validity_bool():
    row = ic.RED_HOLDER_LEDGER["records"][0]
    assert set(row) == {"holder", "release_commit", "outcome", "scope", "surface", "evidence"}
    assert row["outcome"] == "validate_failed" and row["scope"] == "holder_only"
    assert "valid" not in row and "passed" not in row
    meaning = ic.RED_HOLDER_LEDGER["outcome_semantics"]["validate_failed"]
    assert meaning["scope"] == "holder_only"
    assert meaning["final_holder_validity"] == "unaffected_either_way"
    assert ic._ID.fullmatch(row["holder"]) and ic._ID.fullmatch(row["release_commit"])


def test_a_red_holder_is_machine_visible_in_ancestry_and_scoped_to_itself(toy):
    repo, base = toy
    holder, release = _red_holder(repo)
    ledger = _ledger(holder, release)
    c = ic.counts(repo, base, "HEAD", ledger)
    assert [r["holder"] for r in c["red_holder_ancestry"]] == [holder]
    row = c["red_holder_ancestry"][0]
    assert row["outcome"] == "validate_failed" and row["scope"] == "holder_only"
    assert row["in_counted_range"] is True
    text = ic.block(c)
    assert f"{holder[:12]} outcome=validate_failed scope=holder_only in-counted-range=yes" in text
    assert "not final-holder validity" in text
    # The same red holder stays visible when it is behind the base of a later wave,
    # now honestly marked outside the counted range.
    later = ic.counts(repo, "HEAD", "HEAD", ledger)
    assert later["red_holder_ancestry"][0]["in_counted_range"] is False
    assert "in-counted-range=no" in ic.block(later)


def test_a_contradicted_or_unscoped_red_record_refuses_the_count(toy):
    repo, base = toy
    holder, release = _red_holder(repo)
    ledger = _ledger(holder, release)
    wrong = json.loads(json.dumps(ledger))
    wrong["records"][0]["release_commit"] = "0" * 40
    with pytest.raises(ic.Refused, match="not a holder"):
        ic.counts(repo, base, "HEAD", wrong)
    unscoped = json.loads(json.dumps(ledger))
    unscoped["records"][0]["scope"] = "tip"
    with pytest.raises(ic.Refused, match="outcome semantics"):
        ic.counts(repo, base, "HEAD", unscoped)
    boolean = json.loads(json.dumps(ledger))
    boolean["records"][0]["valid"] = False
    with pytest.raises(ic.Refused, match="exactly the ledger keys"):
        ic.counts(repo, base, "HEAD", boolean)


def test_final_report_wording_is_held_to_the_red_holder_semantics(toy):
    repo, base = toy
    holder, release = _red_holder(repo)
    c = ic.counts(repo, base, "HEAD", _ledger(holder, release))
    block = ic.block(c)
    good = (
        block
        + "\nNot all holders in ancestry passed validation: the first holder failed validate. "
        "Its red outcome is of that holder alone; final-holder validity is a separate "
        "question with its own evidence.\n"
    )
    assert ic.check_report(good, c)[0] == []
    bad = {
        "green ancestry": "All holders in ancestry passed validation.",
        "first green": "The first holder passed validation.",
        "moved outcome": "The final holder failed validate.",
        "unclear first": "The first holder remains in ancestry.",
        "unclear id": f"{holder} remains in ancestry.",
    }
    for name, sentence in bad.items():
        problems = ic.check_report(block + "\n" + sentence + "\n", c)[0]
        assert problems, name
        joined = "\n".join(problems)
        assert "holder" in joined or "red outcome" in joined


def test_a_report_with_the_block_of_the_tip_holds(toy, tmp_path):
    repo, base = toy
    report = tmp_path / "report.md"
    made = run("--base", base, repo=repo)
    assert made.returncode == 0
    report.write_text(f"# report\n\n{made.stdout}\n7 commits over the base, as the block says.\n")
    r = run("--base", base, "--check", str(report), repo=repo)
    assert r.returncode == 0, r.stderr
    assert "7 commits over the base" in r.stdout


def test_a_block_made_before_the_last_commit_fails_once_that_commit_exists(toy, tmp_path):
    """How the thirteenth wave's figure came about: counted, then one more commit made."""
    repo, base = toy
    report = tmp_path / "report.md"
    report.write_text(run("--base", base, repo=repo).stdout)
    commit(repo, "record.json", "{}\n", "the record of the hosted run, on top")
    r = run("--base", base, "--check", str(report), repo=repo)
    assert r.returncode == 1
    assert "the block is not of the tip" in r.stderr
    assert "report `- 7 commits over the base" in r.stderr
    assert "git `- 8 commits over the base" in r.stderr


def test_a_typed_count_that_is_not_gits_fails_with_or_without_a_block(toy, tmp_path):
    repo, base = toy
    good = run("--base", base, repo=repo).stdout
    report = tmp_path / "report.md"
    for typed, word in (
        ("6 commits over the base, all by one author.", "commits"),
        ("Base `x`. 7 commits (4 non-merge), and more.", "non-merge"),
        ("7 commits, 6 files, +7/-1.", "files"),
    ):
        report.write_text(good + "\n" + typed + "\n")
        r = run("--base", base, "--check", str(report), repo=repo)
        assert r.returncode == 1, typed
        assert "typed outside the block" in r.stderr and f"for {word}" in r.stderr
    # No block at all is a failure of its own, whatever is typed.
    report.write_text("7 commits over the base.\n")
    r = run("--base", base, "--check", str(report), repo=repo)
    assert r.returncode == 1 and "holds 0 generated blocks" in r.stderr
    report.write_text(good + good)
    assert run("--base", base, "--check", str(report), repo=repo).returncode == 1


def test_an_edited_block_fails_line_by_line(toy, tmp_path):
    repo, base = toy
    good = run("--base", base, repo=repo).stdout
    report = tmp_path / "report.md"
    report.write_text(good.replace("7 commits over", "6 commits over"))
    r = run("--base", base, "--check", str(report), repo=repo)
    assert r.returncode == 1 and "block line 4" in r.stderr
    assert "the block is not of the tip" not in r.stderr


def test_other_mentions_of_commits_are_printed_and_not_judged(toy, tmp_path):
    repo, base = toy
    report = tmp_path / "report.md"
    report.write_text(run("--base", base, repo=repo).stdout + "\nHEAD is a holder, 2 commits.\n")
    r = run("--base", base, "--check", str(report), repo=repo)
    assert r.returncode == 0
    assert "not judged: `2 commits`" in r.stdout


def test_place_inserts_after_the_heading_and_the_file_then_holds(toy, tmp_path):
    repo, base = toy
    report = tmp_path / "report.md"
    report.write_text("# report\n\nA report of the integration.\n")
    r = run("--base", base, "--place", str(report), repo=repo)
    assert r.returncode == 0, r.stderr
    text = report.read_text()
    assert text.startswith("# report\n\n" + ic.BEGIN + "\n")
    assert "A report of the integration.\n" in text
    assert run("--base", base, "--check", str(report), repo=repo).returncode == 0
    before = report.read_bytes()
    again = run("--base", base, "--place", str(report), repo=repo)
    assert again.returncode == 0 and report.read_bytes() == before


def test_place_replaces_a_block_made_before_the_last_commit(toy, tmp_path):
    repo, base = toy
    report = tmp_path / "report.md"
    old_tip = git(repo, "rev-parse", "HEAD")
    report.write_text("# report\n\n" + run("--base", base, repo=repo).stdout)
    commit(repo, "record.json", "{}\n", "the record of the hosted run, on top")
    r = run("--base", base, "--place", str(report), repo=repo)
    assert r.returncode == 0, r.stderr
    text = report.read_text()
    assert old_tip not in text and git(repo, "rev-parse", "HEAD") in text
    assert run("--base", base, "--check", str(report), repo=repo).returncode == 0


def test_place_is_atomic_and_refuses_a_report_it_cannot_truthfully_repair(toy, tmp_path):
    repo, base = toy
    report = tmp_path / "report.md"
    original = "# report\n\n6 commits over the base, all by one author.\n"
    report.write_text(original)
    r = run("--base", base, "--place", str(report), repo=repo)
    assert r.returncode == 1 and "typed outside the block" in r.stderr
    assert report.read_text() == original and ic.BEGIN not in original
    for bad in ("no heading\n", "# report\n\n" + ic.END + "\n"):
        report.write_text(bad)
        r = run("--base", base, "--place", str(report), repo=repo)
        assert r.returncode == 2 and report.read_text() == bad


def _write_ci_record(
    repo: Path,
    run_id: int,
    sha: str,
    conclusion: str = "failure",
    branch: str = "lane-test",
) -> None:
    """One minimal internally consistent validate-run record, in the records' shape."""
    ci = ic._ci_runs_module()
    job = {
        "name": "validate",
        "conclusion": conclusion,
        "started": "2026-01-01T00:00:00Z",
        "completed": "2026-01-01T00:00:10Z",
        "wall_s": 10,
        "steps": [],
    }
    record = {
        "schema": ci.SCHEMA,
        "what": ci.WHAT,
        "read_at": "2026-01-01T00:00:11Z",
        "repository": ci.REPOSITORY,
        "workflow": ".github/workflows/validate.yml",
        "run": {
            "id": run_id,
            "attempt": 1,
            "event": "push",
            "branch": branch,
            "commit": sha,
            "started": job["started"],
            "conclusion": conclusion,
        },
        "jobs": [job],
        "shares": [],
    }
    record["totals"] = ci.totals(record)
    folder = repo / "tests" / "fixtures" / "ci" / "runs"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{run_id}.json").write_text(json.dumps(record, indent=1) + "\n")


def _commit_ci_records(repo: Path) -> None:
    git(repo, "add", "tests/fixtures/ci/runs")
    git(repo, "commit", "-q", "-m", "record hosted validate runs")


def test_in_range_hosted_red_run_records_are_written_into_the_block(toy):
    repo, base = toy
    lane_tip = git(repo, "rev-parse", "lane-a")
    head = git(repo, "rev-parse", "HEAD")
    _write_ci_record(repo, 101, lane_tip, branch="lane-a")
    _write_ci_record(repo, 102, head, conclusion="success", branch="integrated")
    _write_ci_record(repo, 103, base, branch="before-the-base")
    _write_ci_record(repo, 104, "f" * 40, branch="never-in-this-history")
    assert ic.counts(repo, base, "HEAD")["hosted_red_runs"] == []
    _commit_ci_records(repo)
    rows = ic.counts(repo, base, "HEAD")["hosted_red_runs"]
    assert rows == [{"run": 101, "commit": lane_tip, "branch": "lane-a", "conclusion": "failure"}]
    text = ic.block(ic.counts(repo, base, "HEAD"))
    assert "hosted red validate runs in counted range: 1 recorded" in text
    assert f"101 commit={lane_tip[:12]} branch=`lane-a` conclusion=failure" in text
    assert "102 commit=" not in text and "103 commit=" not in text and "104 commit=" not in text


def test_report_wording_cannot_deny_a_recorded_hosted_red_run(toy):
    repo, base = toy
    lane_tip = git(repo, "rev-parse", "lane-a")
    _write_ci_record(repo, 101, lane_tip, branch="lane-a")
    _commit_ci_records(repo)
    c = ic.counts(repo, base, "HEAD")
    good = ic.block(c) + "\nHosted run 101 failed at its lane commit; the final tree is repaired.\n"
    assert ic.check_report(good, c)[0] == []
    for sentence in (
        "All lane hosted validate runs passed.",
        "No integration hosted validate runs failed.",
    ):
        problems = ic.check_report(ic.block(c) + "\n" + sentence + "\n", c)[0]
        assert any("hosted-run wording" in p for p in problems)


def test_a_bad_ci_record_refuses_the_count_instead_of_disappearing(toy):
    repo, base = toy
    lane_tip = git(repo, "rev-parse", "lane-a")
    _write_ci_record(repo, 101, lane_tip)
    _commit_ci_records(repo)
    path = repo / "tests" / "fixtures" / "ci" / "runs" / "101.json"
    record = json.loads(path.read_text())
    record["run"]["id"] = 102
    path.write_text(json.dumps(record) + "\n")
    # An uncommitted corruption is not evidence either way: the committed record is read.
    assert ic.counts(repo, base, "HEAD")["hosted_red_runs"][0]["run"] == 101
    git(repo, "add", "tests/fixtures/ci/runs/101.json")
    git(repo, "commit", "-q", "-m", "corrupt the record")
    with pytest.raises(ic.Refused, match="does not agree with itself"):
        ic.counts(repo, base, "HEAD")


def test_an_attribution_line_and_a_second_author_are_counted(toy):
    repo, base = toy
    env = {**_ENV, "GIT_AUTHOR_NAME": "Other", "GIT_AUTHOR_EMAIL": "other@example.invalid"}
    (repo / "x.txt").write_text("x\n")
    git(repo, "add", "x.txt")
    message = "add x\n\nCo-authored-by: Some Tool <tool@example.invalid>\n"
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", message], check=True, env=env)
    c = ic.counts(repo, base, "HEAD")
    assert c["attribution_commits"] == [git(repo, "rev-parse", "HEAD")]
    assert c["authors"] == {WHO: 7, "Other <other@example.invalid>": 1}
    assert c["committers"] == {WHO: 8}
    assert "messages with an attribution line: 1 (" in ic.block(c)


def test_a_count_that_would_be_wrong_is_refused(toy, tmp_path):
    repo, base = toy
    # A history cut off: rev-list would stop at the cut and give a smaller count.
    shallow = tmp_path / "shallow"
    subprocess.run(
        ["git", "clone", "-q", "--depth", "2", "--branch", "integrated", f"file://{repo}", shallow],
        check=True,
        env=_ENV,
    )
    r = run("--base", "HEAD~1", repo=shallow)
    assert r.returncode == 2 and "shallow" in r.stderr
    # A base that is not behind the tip.
    r = run("--base", "integrated", "--tip", "lane-a", repo=repo)
    assert r.returncode == 2 and "not an ancestor" in r.stderr
    r = run("--base", "no-such-ref", repo=repo)
    assert r.returncode == 2 and "does not know" in r.stderr
    r = run("--base", base, "--check", str(tmp_path / "absent.md"), repo=repo)
    assert r.returncode == 2


def test_a_record_of_past_ranges_is_made_and_compared(toy, tmp_path):
    repo, base = toy
    record = tmp_path / "record.json"
    tip = git(repo, "rev-parse", "HEAD")
    r = run("--record", str(record), "--range", f"all={base}..HEAD", repo=repo)
    assert r.returncode == 0, r.stderr
    held = json.loads(record.read_text())["ranges"]
    assert [(x["name"], x["base"], x["tip"], x["commits"]) for x in held] == [("all", base, tip, 7)]
    # A later commit does not move a range between two commits.
    commit(repo, "later.txt", "later\n")
    assert run("--record", str(record), "--check", repo=repo).returncode == 0
    record.write_text(record.read_text().replace('"commits": 7', '"commits": 6'))
    r = run("--record", str(record), "--check", repo=repo)
    assert r.returncode == 1 and "not what git gives" in r.stderr


def _history_of_the_record() -> list[dict]:
    if not (ROOT / ".git").exists():
        pytest.skip("this copy of the tree is not a repository")
    ranges = json.loads(RECORD.read_text())["ranges"]
    try:
        for x in ranges:
            ic.counts(ROOT, x["base"], x["tip"])
    except ic.Refused as e:
        pytest.skip(f"this repository cannot count the record's ranges: {e}")
    return ranges


def test_the_record_in_the_tree_is_what_git_gives():
    ranges = _history_of_the_record()
    asked = [{k: x[k] for k in ("name", "base", "tip")} for x in ranges]
    assert RECORD.read_text() == ic.dump(ic.make_record(ROOT, asked))


def test_the_wave_eighteen_range_is_on_record_with_the_verifiers_counts():
    by_name = {x["name"]: x for x in _history_of_the_record()}
    row = by_name["w18-integrated"]
    assert row["base"] == "16700cc6db6419db35d25eb4bd89b4a85f353882"
    assert row["tip"] == "b7008e964d5265bfee5d5ed468843b7c0ada1919"
    assert (row["commits"], row["non_merge"], row["merges"], row["first_parent"]) == (
        13,
        12,
        1,
        2,
    )
    assert (row["files"], row["lines_added"], row["lines_removed"]) == (52, 2619, 1797)


def test_the_wave_twenty_seven_range_is_on_record_with_the_verifiers_counts():
    row = {x["name"]: x for x in _history_of_the_record()}["w27-integrated"]
    assert row["base"] == "60595eb804421df30e65e070de9f3e912b98670b"
    assert row["tip"] == "4471c537f36437fa9a1c8659d79f95faeebaa47c"
    assert (row["commits"], row["non_merge"], row["merges"], row["first_parent"]) == (22, 13, 9, 12)
    assert (row["files"], row["lines_added"], row["lines_removed"]) == (58, 1596, 13750)


def test_the_thirteenth_waves_typed_count_is_the_second_holders_and_fails_at_the_tip():
    """The figure the report typed is one less than the tip's count. Git gives that
    figure one commit earlier on the first-parent line, at the second holder; a block of
    that commit, or the sentence typed from it, fails against the tip."""
    by_name = {x["name"]: x for x in _history_of_the_record()}
    tip, holder = (
        ic.counts(ROOT, by_name[n]["base"], by_name[n]["tip"])
        for n in ("w13-tip", "w13-second-holder")
    )
    assert tip["commits"] == by_name["w13-tip"]["commits"]
    assert tip["base"] == holder["base"]
    assert tip["commits"] == holder["commits"] + 1
    assert tip["first_parent"] == holder["first_parent"] + 1
    assert (
        subprocess.run(
            ["git", "-C", str(ROOT), "rev-parse", f"{tip['tip']}^1"], capture_output=True, text=True
        ).stdout.strip()
        == holder["tip"]
    )
    typed = f"- {holder['commits']} commits over the base, all authored by one person.\n"
    problems, _ = ic.check_report(ic.block(tip) + typed, tip)
    assert len(problems) == 1 and f"git gives {tip['commits']} for commits" in problems[0]
    problems, _ = ic.check_report(ic.block(holder), tip)
    assert any("the block is not of the tip" in p for p in problems)
    assert ic.check_report(ic.block(tip), tip) == ([], [])


def test_the_wave15_first_failed_holder_is_red_ancestry_not_final_holder_validity():
    """The real ledger row is checked against the real holder, in and after its wave."""
    if not (ROOT / ".git").exists():
        pytest.skip("this copy of the tree is not a repository")
    w14 = "3f48e77876cf5edd07a3a3227fb3237ea7700056"
    w15 = "c5966923df02c302158c40b349c25796dad75202"
    red = "78056b19709577c06d63827abe8892819eada5da"
    try:
        in_wave = ic.counts(ROOT, w14, w15)
        later_wave = ic.counts(ROOT, w15, w15)
    except ic.Refused as e:
        pytest.skip(f"this repository cannot read the wave-15 holder ancestry: {e}")
    rows = in_wave["red_holder_ancestry"]
    assert [r["holder"] for r in rows] == [red]
    assert rows[0]["outcome"] == "validate_failed" and rows[0]["scope"] == "holder_only"
    assert rows[0]["in_counted_range"] is True
    assert rows[0]["holder"] != in_wave["tip"]
    later = later_wave["red_holder_ancestry"][0]
    assert later["holder"] == red and later["in_counted_range"] is False
    assert "not final-holder validity" in ic.block(later_wave)


def test_the_record_holds_no_count_of_a_moving_ref():
    """A count to a branch name would be stale at the next commit; the record names
    commits by their full ids only."""
    for x in json.loads(RECORD.read_text())["ranges"]:
        assert ic._ID.fullmatch(x["base"]) and ic._ID.fullmatch(x["tip"])


def test_the_wave27_lane_and_integration_reds_are_the_machine_hosted_account():
    """The verifier's two unrecorded accepted-lane reds are in the same account as the
    three reds D358 already named: five, neither hidden nor broadened into a tip verdict."""
    if not (ROOT / ".git").exists():
        pytest.skip("this copy of the tree is not a repository")
    base = "60595eb804421df30e65e070de9f3e912b98670b"
    tip = "4471c537f36437fa9a1c8659d79f95faeebaa47c"
    try:
        rows = ic.counts(ROOT, base, tip)["hosted_red_runs"]
    except ic.Refused as e:
        pytest.skip(f"this repository cannot read the wave-27 integration ancestry: {e}")
    assert {row["run"]: row["commit"] for row in rows} == {
        48136871932: "3f09061dbd21ec85af3be9476818ab42550cd7b2",
        48137265479: "25115b7cad0171fe2eb89eaaf2e749fd9be9f59d",
        48145663629: "fc2777c8bad6b184a8ca1a4b8752853116bec1ec",
        48165257658: "4a1ffb3d3ca1b158bd1463ec60780e858b773e6e",
        48178743788: "da882eed6db244ed0f15e60d36c5203bf1122aee",
    }
    text = ic.block(ic.counts(ROOT, base, tip))
    assert "hosted red validate runs in counted range: 5 recorded" in text
    assert "not a verdict on the tip" in text


def test_red_holder_provenance_uses_the_renumbered_decision():
    text = (ROOT / "Makefile").read_text()
    assert "red-holder ancestry semantics are D283's" in SCRIPT.read_text()
    assert "counted range (D283)" in text and "final holder (D283)" in text
