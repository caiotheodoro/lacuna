"""A record of a run placed in the tree, and the generated files that move with it (D270).

D202's order places the records of the runs at a holder in one commit that may change the
records and the files that register them, and nothing else (`release_evidence.path_class`).
A generated file that a test holds to the tree, and that moves when a record is placed,
has to be one of those paths, or the commit of records leaves a holder at which that test
fails and the whole order is walked again. The thirteenth wave found two such files by
walking into them (D260). These find a third without a walk: the scan for holders of
D258 reads every scanned file for the hash of every other, and a record of a run holds
the hashes of what the run read.

Nothing here runs the dataset tests, a clone or the rig. The record placed is made up:
the record on file with the hashes of its inputs as they are in this tree, which is what
a run at this tree would write in that key, whatever its timings.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import dataset_tests_profile as profiler  # noqa: E402
import evidence_growth_policy as egp  # noqa: E402
import release_evidence as ev  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "odp_placement", SCRIPTS / "owner_decision_packets.py"
)
odp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(odp)

PROFILE = ev.KINDS["dataset-profile"]["tree_path"]


class _Placed(type(Path())):
    """The working copy with other bytes at some paths, for a reader that asks a path
    for its bytes. Nothing is written."""

    placed: dict[str, bytes] = {}

    def read_bytes(self) -> bytes:
        try:
            rel = self.relative_to(ROOT).as_posix()
        except ValueError:
            return super().read_bytes()
        return self.placed[rel] if rel in self.placed else super().read_bytes()


def made_up_profile() -> bytes:
    """The timing on file, with the hash of each input as this tree has it."""
    body = egp.read_json_representation(ROOT / PROFILE)
    body["inputs"] = {
        rel: hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() for rel in body["inputs"]
    }
    return profiler.record_json(body).encode()


def packets_with(placed: dict[str, bytes]) -> dict:
    _Placed.placed = placed
    try:
        return odp.build(ROOT, tree=odp.Tree(_Placed(ROOT)))
    finally:
        _Placed.placed = {}


@pytest.fixture(scope="module")
def as_committed() -> dict:
    return packets_with({})


@pytest.fixture(scope="module")
def with_a_timing_of_this_tree() -> dict:
    return packets_with({PROFILE: made_up_profile()})


def _holders(record: dict) -> dict[tuple[str, str, str], list[str]]:
    return {
        (p["id"], o["name"], rel): held
        for p in record["packets"]
        for o in p["options"]
        for rel, held in (o.get("holders") or {}).items()
    }


def test_the_overlay_reads_this_tree_when_nothing_is_placed(as_committed):
    assert odp.dump(as_committed) == (ROOT / odp.RECORD).read_text(), "make owner-decision-packets"


def test_the_two_files_of_the_holder_scan_are_paths_a_commit_of_records_may_change():
    assert set(ev.HOLDER_SCAN) == {odp.RECORD, odp.PAGE}
    for rel in ev.HOLDER_SCAN:
        assert ev.path_class(rel) == "registration", rel
    # They register a record and are not one: a commit that changes them alone is work.
    assert not any(ev.path_class(rel) == "record" for rel in ev.HOLDER_SCAN)


def test_a_timing_of_this_tree_moves_no_generated_file_a_commit_of_records_cannot_carry(
    as_committed, with_a_timing_of_this_tree
):
    """Where the timing on file is of this tree's inputs nothing moves and this holds
    trivially; where it is stale (as at the thirteenth wave's tip) the scan gains a holder."""
    moved = [
        rel
        for rel, before, after in (
            (odp.RECORD, odp.dump(as_committed), odp.dump(with_a_timing_of_this_tree)),
            (odp.PAGE, odp.page(as_committed), odp.page(with_a_timing_of_this_tree)),
        )
        if before != after
    ]
    assert all(ev.path_class(rel) == "registration" for rel in moved), moved
    stale = sorted(
        rel
        for rel, then in egp.read_json_representation(ROOT / PROFILE)["inputs"].items()
        if hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() != then
    )
    edited = {rel for (_, _, rel) in _holders(as_committed)}
    # The two move exactly when an input the timing no longer holds is a file an option edits.
    assert bool(moved) == bool(set(stale) & edited), (moved, stale)


def test_what_the_timing_changes_in_the_packets_is_itself_as_a_holder_and_nothing_else(
    as_committed, with_a_timing_of_this_tree
):
    before, after = _holders(as_committed), _holders(with_a_timing_of_this_tree)
    assert before.keys() == after.keys()
    for key, held in after.items():
        assert set(held) - set(before[key]) <= {PROFILE}, key
        assert set(before[key]) <= set(held), key

    def without_holders(record: dict) -> str:
        r = json.loads(json.dumps(record))
        for p in r["packets"]:
            for o in p["options"]:
                for k in ("holders", "frozen_holders", "further_holders"):
                    o.pop(k, None)
        return json.dumps(r, sort_keys=True)

    assert without_holders(as_committed) == without_holders(with_a_timing_of_this_tree)


def test_a_file_of_the_holder_scan_changed_alone_is_not_a_commit_of_records(tmp_path):
    """The two paths widen what a commit of records may carry, not what makes one."""
    import subprocess

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(tmp_path), *args], check=True, capture_output=True, text=True
        ).stdout

    git("init", "-q")
    git("config", "user.email", "toy@example.invalid")
    git("config", "user.name", "toy")
    for rel in (*ev.HOLDER_SCAN, PROFILE):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("{}\n")
    git("add", "--all")
    git("commit", "-q", "-m", "work")
    (tmp_path / ev.HOLDER_SCAN[1]).write_text("a page made again\n")
    git("commit", "-q", "-am", "the page alone")
    assert not ev.evidence_only(tmp_path, git("rev-parse", "HEAD").strip())
    (tmp_path / ev.HOLDER_SCAN[1]).write_text("a page made again, with a record\n")
    (tmp_path / PROFILE).write_text('{"a": "record"}\n')
    git("commit", "-q", "-am", "a record and the page")
    assert ev.evidence_only(tmp_path, git("rev-parse", "HEAD").strip())
