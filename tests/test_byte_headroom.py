"""The byte-headroom measure, ladder and endgame reserve (D373), on toy repositories.

No file of this repository is written. The last tests read this checkout's git objects.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import byte_headroom as bh  # noqa: E402
import hygiene  # noqa: E402
import integration_endgame as ie  # noqa: E402

PROFILE = "artifacts/dataset_tests/profile.json"
PROCESS = "tests/fixtures/ci/runs/1.json"


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def commit(repo: Path, files: dict[str, bytes]) -> str:
    for name, data in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_bytes(data)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "c")
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture
def toy(tmp_path):
    """900 bytes of headroom, of which a 300-byte profile record is the reserve."""
    repo = tmp_path / "toy"
    repo.mkdir()
    git(repo, "init", "-q")
    cap = b"MAX_TREE_BYTES = 2_000\n"
    commit(repo, {"scripts/hygiene.py": cap, "a.txt": b"a" * 700})
    commit(repo, {PROFILE: b"p" * 300, "a.txt": b"a" * (800 - len(cap))})
    return repo


def test_the_commit_is_measured_from_its_objects_and_the_ledger_sums_exactly(toy):
    r = bh.report(toy, base="HEAD~1")
    m, g = r["measure"], r["ledger"]
    assert (m["bytes"], m["files"], m["headroom_bytes"]) == (1100, 3, 900)
    assert r["working_copy"]["visible_bytes"] == hygiene.visible_tree_bytes(toy) == 1100
    assert r["endgame_reserve"]["bytes"] == 300 and r["spendable_above_reserve_bytes"] == 600
    assert g["delta_bytes"] == sum(p["delta_bytes"] for p in g["paths"]) == 377
    assert g["delta_bytes"] == g["grown_bytes"] - g["shrunk_bytes"]
    assert g["cap_moved_bytes"] == 0 and r["verdict"] == "admitted" and r["chosen"] is None


def test_a_file_that_differs_from_its_object_is_named_not_averaged(toy):
    (toy / "a.txt").write_bytes(b"a" * 10)
    w = bh.report(toy)["working_copy"]
    assert [d["path"] for d in w["differs_from_commit"]] == ["a.txt"]
    assert w["tracked_minus_commit_bytes"] == 10 - (800 - 23)


def test_a_link_in_the_commit_is_a_finding(toy):
    (toy / "l").symlink_to("a.txt")
    git(toy, "add", "l")
    git(toy, "commit", "-qm", "l")
    r = bh.report(toy)
    assert r["measure"]["not_regular_files"] == ["l"] and r["verdict"] == "measurement"
    assert r["measure"]["bytes"] == 1100, "a link's target text is not counted as content"


def test_other_growth_may_not_spend_the_reserve_and_an_endgame_record_may(toy):
    (toy / "notes.txt").write_bytes(b"n" * 601)
    a = bh.report(toy)["admission"]
    assert a["verdict"] == "reserve_spent" and a["headroom_after_growth_bytes"] == 299
    assert [r["verdict"] for r in a["rows"]] == ["owner_path"]
    (toy / "notes.txt").write_bytes(b"n" * 600)
    assert bh.report(toy)["admission"]["verdict"] == "admitted"
    (toy / "tests/fixtures/repro").mkdir(parents=True)
    (toy / "tests/fixtures/repro/rig_smoke_abc.json").write_bytes(b"{" + b" " * 298 + b"}")
    a = bh.report(toy)["admission"]
    assert a["verdict"] == "admitted" and a["headroom_after_growth_bytes"] == 0
    assert a["endgame_evidence_bytes"] == 300 and a["other_growth_bytes"] == 600


def test_a_registering_file_alone_is_other_growth(toy):
    (toy / "docs").mkdir()
    (toy / "docs/DECISIONS.md").write_bytes(b"d" * 601)
    assert bh.report(toy)["admission"]["verdict"] == "reserve_spent"
    (toy / "artifacts/dataset_tests/profile.json").write_bytes(b"p" * 301)
    a = bh.report(toy)["admission"]
    assert a["verdict"] == "admitted" and a["endgame_evidence_bytes"] == 602


def test_the_cap_is_never_crossed_even_by_endgame_records(toy):
    (toy / "tests/fixtures/repro").mkdir(parents=True)
    (toy / "tests/fixtures/repro/rig_smoke_abc.json").write_bytes(b"{" + b" " * 900 + b"}")
    a = bh.report(toy)["admission"]
    assert a["verdict"] == "over_cap" and a["overflow_bytes"] == 2
    assert bh.EXIT["over_cap"] == 3


def test_a_file_the_slim_rules_refuse_is_rejected_before_any_pricing(toy):
    (toy / "x.zip").write_bytes(b"z")
    a = bh.report(toy)["admission"]
    assert a["verdict"] == "rejected" and a["rows"][0]["verdict"] == "reject"


def test_a_process_record_past_the_reserve_is_priced_compressed_and_not_rewritten(toy):
    data = json.dumps({"log": ["the same line of a hosted run"] * 60}, indent=1).encode()
    assert len(data) > 600
    (toy / PROCESS).parent.mkdir(parents=True)
    (toy / PROCESS).write_bytes(data)
    (toy / "artifacts/x.json").write_bytes(data)
    a = bh.report(toy)["admission"]
    rows = {r["path"]: r for r in a["rows"]}
    # A hosted-run record is itself an endgame record path; price a process path that is not.
    assert rows[PROCESS]["verdict"] == "admit_from_reserve"
    assert rows["artifacts/x.json"]["verdict"] == "owner_path"
    assert rows["artifacts/x.json"]["exact_compression"]["class"].startswith("owner_gated")
    assert (toy / "artifacts/x.json").read_bytes() == data
    (toy / PROCESS).unlink()
    (toy / "artifacts/x.json").unlink()
    other = "tests/fixtures/ci/shares_runs.json"
    (toy / other).write_bytes(data)
    a = bh.report(toy)["admission"]
    row = a["rows"][0]
    assert row["verdict"] == "compress_first" and a["verdict"] in ("reserve_spent", "over_cap")
    saved = row["exact_compression"]["net_bytes_freed_before_registration"]
    assert a["other_growth_if_process_rows_compressed_bytes"] == len(data) - saved
    assert (toy / other).read_bytes() == data


def test_growth_outside_the_checkout_is_priced_as_other_growth(toy, tmp_path):
    (tmp_path / "out.json").write_bytes(b"o" * 601)
    a = bh.report(toy, pending=[str(tmp_path / "out.json")])["admission"]
    assert a["verdict"] == "reserve_spent" and a["other_growth_bytes"] == 601
    with pytest.raises(bh.Refused):
        bh.report(toy, ref="HEAD~1", pending=[str(tmp_path / "out.json")])


def test_a_moved_cap_line_is_a_finding_and_never_headroom(toy):
    commit(toy, {"scripts/hygiene.py": b"MAX_TREE_BYTES = 9_000\n"})
    r = bh.report(toy, base="HEAD~1")
    assert r["ledger"]["cap_moved_bytes"] == 7000 and r["verdict"] == "measurement"
    commit(toy, {"scripts/hygiene.py": b"MAX_TREE_BYTES = 1\nMAX_TREE_BYTES = 2\n"})
    with pytest.raises(bh.Refused):
        bh.report(toy)


def test_the_reserve_holds_one_record_for_each_endgame_command_that_writes_one():
    sh = ie.commands_sh(ie.package(ROOT, "0" * 40, "hillclimb/x"))
    for kind in ("repro-fresh", "dataset-profile", "rig-smoke"):
        assert sh.count(f"make release-evidence-run KIND={kind}\n") == 1
    assert sh.count("make post-holder-record ") == 1
    assert sh.count("make release-evidence-run KIND=") == 3
    assert len(bh.ENDGAME_RECORDS) == 4


def test_this_commit_measures_as_the_working_copy_gate_reads_it():
    if not (ROOT / ".git").exists():
        pytest.skip("not a checkout")
    head = bh.measure(ROOT, "HEAD")
    assert head["limit_bytes"] == hygiene.MAX_TREE_BYTES == 64_000_000
    assert not head["not_regular_files"]
    held = bh.reserve(head["rows"])
    assert not held["unpriced_kinds"] and 0 < held["bytes"] <= head["headroom_bytes"]
