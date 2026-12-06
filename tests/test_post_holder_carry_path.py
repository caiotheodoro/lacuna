"""Carry-path tests (D301/D303): rehearsal, open links, committed-tree cumulative bytes
and the cap refusal. On toy repositories the arithmetic is exact, untracked work cannot
move the baseline, the asking clone is untouched, and missing hash pins are refused. The
committed wave-17 artifact is pinned to its clean-holder baseline, cumulative rows and
export hashes. Nothing reads the network.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import hygiene  # noqa: E402
import post_holder_carry_path as cp  # noqa: E402
import post_holder_carry_rehearsal as cr  # noqa: E402
import post_holder_chain as pc  # noqa: E402
import post_holder_record as ph  # noqa: E402
import test_post_holder_carry_sequence as ts  # noqa: E402
import test_post_holder_notes as tn  # noqa: E402
import test_release_holder as th  # noqa: E402

toy = th.toy

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")

ARTIFACT = ROOT / "artifacts" / "post-holder-carry-path.json"
HEX = set("0123456789abcdef")


def test_on_toys_the_accounting_is_exact_and_the_clone_is_untouched(toy: Path):
    asked, tip1, tip2 = ts._two(toy)
    clone = tn._clone(toy, "next-wave")
    rows = th._git(clone, "ls-tree", "-r", "--long", tip2).splitlines()
    committed = sum(int(row.split("\t", 1)[0].split()[3]) for row in rows)
    (clone / "UNTRACKED-PROSPECTIVE-WORK.json").write_text('{"not_head": true}\n')
    before = cr._state(clone)
    path = cp.build(clone, asked)
    assert cr._state(clone) == before and pc._note_blobs(clone) == {}
    assert path["schema"] == cp.SCHEMA and path["decision"] == cp.DECISION
    assert path["rehearsal_ok"] is True and path["rehearsal_steps_failed"] == []
    assert path["orders_walked"] == 2 and path["orders_same_tree"] is True
    acc = path["byte_accounting"]
    assert acc["limit_bytes"] == hygiene.MAX_TREE_BYTES
    assert acc["visible_tree_bytes"] == committed  # untracked work is never the baseline
    assert acc["record_bytes_total"] == sum(r["record"]["bytes"] for r in path["carries"])
    # The cumulative price is the committed tree plus every record before it, in order.
    running = acc["visible_tree_bytes"]
    for r in path["carries"]:
        running += r["record"]["bytes"]
        assert r["cumulative_tree_bytes"] == running
        assert r["headroom_after_bytes"] == acc["limit_bytes"] - running
        assert r["fits_cap_cumulatively"] is (running <= acc["limit_bytes"])
        assert r["hashes_given"] == {"file": True, "note": True}
        assert set(r["file_sha256"]) <= HEX and len(r["file_sha256"]) == 64
        assert set(r["note_sha256"]) <= HEX and len(r["note_sha256"]) == 64
    assert acc["headroom_after_all_bytes"] == acc["limit_bytes"] - running
    if running <= acc["limit_bytes"]:
        assert path["verdict"] == "within_cap"
        assert acc["first_carry_that_does_not_fit"] is None
    else:
        assert path["verdict"] == "refused_cap_unchanged"
        assert acc["first_carry_that_does_not_fit"] is not None
    # Every open link of the toy is covered by a carry or named outside the path.
    assert path["open_links"] != []
    for o in path["open_links"]:
        if o["covered_by_this_path"]:
            assert "execution_time_step" not in o
        else:
            assert "post-holder-last-link" in o.get("execution_time_step", o["how"])
    assert cp.OWNER_GATE in path["owner_gate"]
    # The distilled artifact is the path without the rehearsal's steps.
    out = cp.distill(path)
    assert "sequence" not in out and "steps" not in out
    assert json.loads(ph.dump(out)) == out  # one JSON object, as --out writes it


def test_a_carry_without_both_hashes_is_refused(toy: Path, tmp_path: Path):
    asked, tip1, tip2 = ts._two(toy)
    unpinned = [dict(a, file_sha256=None) for a in asked]
    assert unpinned[0]["file_sha256"] is None
    code = cp.main(
        [
            "--carry",
            f"{unpinned[0]['run']}:{unpinned[0]['file']}",
            "--carry",
            f"{unpinned[1]['run']}:{unpinned[1]['file']}",
        ]
    )
    assert code == 1  # the path holds every carry to both hashes the report names


def test_one_carry_alone_is_the_d249_rehearsal_not_this_path(toy: Path):
    asked, tip1, tip2 = ts._two(toy)
    a = asked[0]
    code = cp.main(
        [
            "--carry",
            f"{a['run']}:{a['file']}:{a['file_sha256']}:{a['note_sha256']}",
        ]
    )
    assert code == 1


def test_the_script_has_no_call_that_sends():
    body = (ROOT / "scripts" / "post_holder_carry_path.py").read_text()
    assert "push" not in body and "ls-remote" not in body and "fetch" not in body


def test_the_committed_artifact_is_consistent_with_itself():
    """The artifact of the real path at the wave-17 holder: arithmetic, verdict, pins."""
    if not ARTIFACT.is_file():
        pytest.skip("the artifact is not committed in this checkout")
    out = json.loads(ARTIFACT.read_text())
    assert out["schema"] == cp.SCHEMA and out["decision"] == cp.DECISION
    acc = out["byte_accounting"]
    running = acc["visible_tree_bytes"]
    assert acc["headroom_before_bytes"] == acc["limit_bytes"] - running
    for r in out["carries"]:
        running += r["record"]["bytes"]
        assert r["cumulative_tree_bytes"] == running
        assert r["headroom_after_bytes"] == acc["limit_bytes"] - running
        assert r["fits_cap_cumulatively"] is (running <= acc["limit_bytes"])
        assert r["hashes_given"] == {"file": True, "note": True}
        for key in ("file_sha256", "note_sha256"):
            assert len(r[key]) == 64 and set(r[key]) <= HEX
        assert len(r["record"]["sha256"]) == 64 and set(r["record"]["sha256"]) <= HEX
    assert acc["headroom_after_all_bytes"] == acc["limit_bytes"] - running
    assert acc["record_bytes_total"] == sum(r["record"]["bytes"] for r in out["carries"])
    assert "sequence" not in out
    if acc["headroom_after_all_bytes"] < 0:
        assert out["verdict"] == "refused_cap_unchanged"
        assert acc["first_carry_that_does_not_fit"] is not None
    elif out["rehearsal_ok"]:
        assert out["verdict"] == "within_cap"
    # Both pinned runs of the wave-16 and wave-17 holders are the carries, oldest first.
    runs = [r["run"] for r in out["carries"]]
    if runs == [47578773086, 47605493069]:
        holders = [r["note_commit"] for r in out["carries"]]
        assert holders[0] != holders[1]
        assert acc["visible_tree_bytes"] == 63991687
        assert acc["visible_tree_bytes"] == cp.committed_tree_bytes(ROOT, out["head"])
        assert acc["headroom_before_bytes"] == 8313
        assert [r["cumulative_tree_bytes"] for r in out["carries"]] == [
            64006387,
            64021090,
        ]
        assert [r["headroom_after_bytes"] for r in out["carries"]] == [-6387, -21090]
        assert acc["headroom_after_all_bytes"] == -21090
        assert [(r["run"], r["file_sha256"], r["note_sha256"]) for r in out["carries"]] == [
            (
                47578773086,
                "6a8bea8ac53e4a737f2c7356de910a487620711baeb938884185e0608bc9e93f",
                "b85f3156305e143a2d948c44476bf3bc8a85d86bf8f97032e18c2056e31788e8",
            ),
            (
                47605493069,
                "47e299aa4cc256548c3ecd198d11e22a677ba6bdd93759468d6f562343fab61d",
                "620229fb20fa1c47cae2b130460a53cc53023fb7d828950a0b5fe9e0add5a90d",
            ),
        ]
        # The older zero-run holder link is named outside the path, with its branch.
        zero_run = [
            o for o in out["open_links_not_covered"] if o["holder"].startswith("49154a910fd1")
        ]
        assert zero_run and zero_run[0]["state"] == "open-carriable"
        assert "post-holder-last-link" in zero_run[0]["execution_time_step"]
