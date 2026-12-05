"""A run at a release holder is recorded on top of it, and the tip stays a holder (D201).

`scripts/post_holder_record.py` writes one file under
artifacts/release/observations/<release commit>/ and commits it alone; that folder is the
one `release_manifest.content_digest(observed=...)` leaves out for that release commit.
These tests hold the rule on toy repositories with the builders of
tests/test_release_holder.py: the tip is a holder before and after, the records are a
chain, and each way of filing something else there is refused, by `record` before it
writes and by the checks of the tip when the file is committed by hand. The run records
are a committed fixture given the toy's commit ids. Nothing here builds, and nothing
reads the network.
"""

from __future__ import annotations

import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import ci_runs as ci  # noqa: E402
import host_read as hr  # noqa: E402
import post_holder_record as ph  # noqa: E402
import release_holder as rh  # noqa: E402
import release_manifest as rm  # noqa: E402
import test_release_holder as th  # noqa: E402

_commit, _git, _make, _verify = th._commit, th._git, th._make, th._verify
# The toy repository of tests/test_release_holder.py, as a fixture of this file too.
toy = th.toy

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")

GREEN_RUN = ROOT / "tests" / "fixtures" / "ci" / "runs" / "46649753505.json"
RED_RUN = ROOT / "tests" / "fixtures" / "ci" / "runs" / "46824139436.json"


def _seen(commit: str, run: int = 50000000001, source: Path = GREEN_RUN) -> dict:
    """A record of a run as scripts/ci_runs.py writes it, of a commit of a toy."""
    rec = copy.deepcopy(json.loads(source.read_text()))
    rec["run"]["id"], rec["run"]["commit"] = run, commit
    assert ci.record_problems(run, rec) == []
    return rec


def _record(repo: Path, seen: dict, **kw) -> tuple[int, str]:
    said: list[str] = []
    code = ph.record(repo, seen["run"]["id"], seen, say=said.append, **kw)
    return code, "\n".join(said)


def _held(repo: Path) -> tuple[str, str]:
    """A commit of work and its holder, made by release_holder's own steps."""
    work = _commit(repo, {"a.txt": f"{_git(repo, 'rev-list', '--count', 'HEAD')}\n"})
    assert _make(repo)[0] == 0
    return work, _git(repo, "rev-parse", "HEAD")


def _tip(repo: Path) -> list[str]:
    return rm.all_tip_problems(repo / rm.MANIFEST_PATH, repo)


def _by_hand(repo: Path, commit: str, run: int, rec: dict | bytes | str) -> str:
    """Commit a file into a release commit's folder without the script."""
    path = repo / f"{rm.observation_prefix(commit)}{run}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(rec, dict):
        rec = ph.dump(rec)
    path.write_bytes(rec if isinstance(rec, bytes) else rec.encode())
    return _commit(repo, {}, "by hand")


def _forged(repo: Path, commit: str, holder: str, run: int = 50000000009) -> dict:
    return ph.new_record(repo, _seen(holder, run), commit)[1] | {"holder": holder}


# The content hash ------------------------------------------------------------------------


def test_the_hash_of_a_release_commit_is_what_it_was_and_one_folder_is_left_out(toy: Path):
    work = _commit(toy, {"a.txt": "A\n"})
    plain = rm.content_digest(toy, work)
    assert rm.content_digest(toy, work, observed=work) == plain
    assert rm.content_digest(toy, work, observed="not an id") == plain
    other = "1" * 40
    _commit(toy, {f"{rm.observation_prefix(work)}1.json": "{}\n"})
    assert rm.content_digest(toy) != plain
    assert rm.content_digest(toy, observed=work) == plain
    assert rm.content_digest(toy, observed=other) != plain
    # Nothing beside the folder of that one commit: not a sibling, not a longer name.
    for path in (
        f"{rm.observation_prefix(other)}1.json",
        f"{rm.OBSERVATIONS_DIR}/{work}x/1.json",
        f"{rm.OBSERVATIONS_DIR}/1.json",
        "artifacts/release/other.json",
    ):
        at = _commit(toy, {path: "{}\n"})
        assert rm.content_digest(toy, observed=work) != plain, path
        _git(toy, "reset", "-q", "--hard", f"{at}^")
    with pytest.raises(rm.ManifestError):
        rm.observation_prefix(work[:12])


# Recording on top of a holder --------------------------------------------------------------


def test_a_run_at_the_holder_is_recorded_alone_and_the_tip_is_a_holder_still(toy: Path):
    work, holder = _held(toy)
    assert _tip(toy) == [] and rh.holders_of(toy) == [holder]
    code, said = _record(toy, _seen(holder))
    assert code == 0, said
    head = _git(toy, "rev-parse", "HEAD")
    path = f"{rm.observation_prefix(work)}50000000001.json"
    assert _git(toy, "diff", "--name-only", holder, head).splitlines() == [path]
    assert _git(toy, "status", "--porcelain") == ""
    # Every check of the tip passes at the new commit, and it releases what it did.
    assert _tip(toy) == [] and ph.problems(toy) == []
    assert rh.release_commit(toy) == work and rh.holders_of(toy) == [head, holder]
    assert rh.holder_problems(toy, work) == []
    assert rh.status(toy, say=lambda s: None) == 0
    assert _verify(toy)[0] == 0
    # The manifest was not touched and its hash is the release commit's own.
    m = json.loads((toy / rm.MANIFEST_PATH).read_text())
    assert m["commit"] == work and m["content_sha256"] == rm.content_digest(toy, work)
    assert m["content_sha256"] == rm.content_digest(toy, head, observed=work)
    assert m["content_sha256"] != rm.content_digest(toy, head)
    rec = json.loads((toy / path).read_text())
    assert tuple(rec) == ph.KEYS and rec["release_commit"] == work and rec["holder"] == holder
    assert rec["sequence"] == 1 and rec["previous"] is None
    assert rec["observed"] == _seen(holder)
    said_status: list[str] = []
    assert ph.status(toy, say=said_status.append) == 0
    text = "\n".join(said_status)
    assert "1. run 50000000001" in text and "success" in text
    assert f"no run at HEAD ({head[:12]}) is recorded" in text
    assert "POST-HOLDER RECORDS: PASS (1 records, 0 found)" in text


def test_a_red_run_is_recorded_as_it_was(toy: Path):
    _, holder = _held(toy)
    code, said = _record(toy, _seen(holder, source=RED_RUN))
    assert code == 0 and "failure" in said
    assert _tip(toy) == []


def test_the_records_of_a_release_are_a_chain_and_a_successor_run_joins_it(toy: Path):
    work, holder = _held(toy)
    assert _record(toy, _seen(holder, 50000000001))[0] == 0
    first = _git(toy, "rev-parse", "HEAD")
    # The run at the commit that holds the first record: the successor.
    assert _record(toy, _seen(first, 50000000002))[0] == 0
    # A second run at the holder itself, recorded last.
    assert _record(toy, _seen(holder, 50000000003, RED_RUN))[0] == 0
    folder = ph.read_folder(toy, "HEAD", work)
    assert ph.in_order(folder) == [50000000001, 50000000002, 50000000003]
    two, three = folder[50000000002][0], folder[50000000003][0]
    assert two["holder"] == first and two["sequence"] == 2
    assert two["previous"] == {"run": 50000000001, "sha256": ph._sha256(folder[50000000001][1])}
    assert three["previous"] == {"run": 50000000002, "sha256": ph._sha256(folder[50000000002][1])}
    assert _tip(toy) == [] and rh.release_commit(toy) == work and len(rh.holders_of(toy)) == 4
    # The records made again on top of the observations name the same commit.
    assert _make(toy, again=True)[0] == 0
    assert rh.release_commit(toy) == work and _tip(toy) == [] and ph.problems(toy) == []


def test_record_writes_nothing_when_it_refuses(toy: Path, tmp_path: Path):
    work, holder = _held(toy)
    before = _git(toy, "rev-parse", "HEAD")

    def refused(seen: dict, word: str, **kw) -> None:
        code, said = _record(toy, seen, **kw)
        assert code == 1 and word in said, said
        assert "nothing written" in said
        assert _git(toy, "rev-parse", "HEAD") == before
        assert not (toy / rm.OBSERVATIONS_DIR).exists()

    # The release commit itself, and a commit that is in no history of HEAD.
    refused(_seen(work), "not a holder")
    refused(_seen("2" * 40), "not in HEAD's history")
    _git(toy, "checkout", "-q", "-b", "side", work)
    elsewhere = _commit(toy, {"s.txt": "s\n"})
    _git(toy, "checkout", "-q", "main")
    refused(_seen(elsewhere), "not in HEAD's history")
    # Another repository's run of the same commit, another workflow, a record that
    # does not agree with itself, a run named for another id.
    refused(_seen(holder) | {"repository": "someone/fork"}, "someone/fork")
    refused(_seen(holder) | {"workflow": ".github/workflows/other.yml"}, "other.yml")
    wrong = _seen(holder)
    wrong["run"]["conclusion"] = "failure"
    refused(wrong, "with every job a success")
    code, said = ph.record(toy, 7, _seen(holder), say=lambda s: None), ""
    assert code == 1 and not (toy / rm.OBSERVATIONS_DIR).exists()
    refused({"schema": "other"} | {"run": {"id": 1}}, "not a record of schema")
    # A working copy that is not the commit; a HEAD on no branch.
    (toy / "left.txt").write_text("x\n")
    refused(_seen(holder), "working copy is not HEAD")
    (toy / "left.txt").unlink()
    _git(toy, "checkout", "-q", "--detach")
    refused(_seen(holder), "detached")
    _git(toy, "checkout", "-q", "main")
    # --carried is for an earlier release commit's holder, not this one's.
    refused(_seen(holder), "without --carried", carried=True)
    # A holder whose records do not check is no place for a record.
    (toy / rm.MANIFEST_PATH).write_text("{}\n")
    refused(_seen(holder), "working copy is not HEAD")
    _git(toy, "checkout", "-q", "--", rm.MANIFEST_PATH)
    # And a run is recorded once.
    assert _record(toy, _seen(holder))[0] == 0
    code, said = _record(toy, _seen(holder))
    assert code == 1 and "already recorded" in said
    code, said = _record(toy, _seen(holder, 50000000002), commit=False)
    assert code == 0 and "not committed" in said
    assert _git(toy, "status", "--porcelain") != ""


# The stale holder --------------------------------------------------------------------------


def test_a_run_at_the_holder_of_an_earlier_release_is_not_this_releases(toy: Path):
    old_work, old_holder = _held(toy)
    work, holder = _held(toy)
    assert rh.release_commit(toy) == work
    # The script refuses it under either folder while HEAD is a holder.
    code, said = _record(toy, _seen(old_holder))
    assert code == 1 and "stale holder" in said and "--carried" in said
    code, said = _record(toy, _seen(old_holder), carried=True)
    assert code == 1 and "would unmake it" in said
    assert _git(toy, "rev-parse", "HEAD") == holder
    # By hand, under this release's folder: the tree is a record's, the history is not.
    _by_hand(toy, work, 50000000009, _forged(toy, work, old_holder))
    assert ph.tree_problems(toy) == []
    why = _tip(toy)
    assert len(why) == 1 and f"is a holder of {old_work[:12]}, not of {work[:12]}" in why[0]
    assert rh.status(toy, say=lambda s: None) == 1 and _verify(toy)[0] == 1
    _git(toy, "reset", "-q", "--hard", holder)
    # By hand, under its own folder: that folder is content here, and the tip is no holder.
    _by_hand(toy, old_work, 50000000009, _forged(toy, old_work, old_holder))
    assert any("is not that commit plus the manifest" in w for w in _tip(toy))
    assert rh.release_commit(toy) == _git(toy, "rev-parse", "HEAD")
    _git(toy, "reset", "-q", "--hard", holder)
    # A green run of a commit of ordinary work, of the release commit, of no commit here.
    for at, word in ((old_work, "ordinary work or a merge"), (work, "is the release commit")):
        _by_hand(toy, work, 50000000009, _forged(toy, work, at))
        assert any(word in w for w in _tip(toy)), (at, _tip(toy))
        _git(toy, "reset", "-q", "--hard", holder)
    _by_hand(toy, work, 50000000009, _forged(toy, work, "3" * 40))
    assert any("is not in this clone" in w for w in _tip(toy))


def test_a_record_that_names_one_commit_and_holds_a_run_of_another_is_refused(toy: Path):
    work, holder = _held(toy)
    old = _git(toy, "rev-parse", f"{work}^")
    rec = ph.new_record(toy, _seen(old), work)[1] | {"holder": holder}
    _by_hand(toy, work, 50000000001, rec)
    why = _tip(toy)
    assert any(
        f"the run was of {old[:12]} and the record names holder {holder[:12]}" in w for w in why
    )
    _git(toy, "reset", "-q", "--hard", holder)
    same = ph.new_record(toy, _seen(holder), work)[1] | {"holder": work}
    _by_hand(toy, work, 50000000001, same)
    assert any("is the release commit" in w for w in _tip(toy))


# Nothing else rides in the folder ------------------------------------------------------------


def test_the_folder_left_out_of_the_hash_holds_records_and_nothing_else(toy: Path):
    work, holder = _held(toy)
    good = ph.new_record(toy, _seen(holder), work)[1]
    prefix = rm.observation_prefix(work)

    def refused(files: dict[str, str | bytes], word: str, executable: str | None = None) -> None:
        for rel, body in files.items():
            (toy / rel).parent.mkdir(parents=True, exist_ok=True)
            (toy / rel).write_bytes(body if isinstance(body, bytes) else body.encode())
        _git(toy, "add", "-A")
        if executable:
            _git(toy, "update-index", "--chmod=+x", executable)
        _git(toy, "commit", "-q", "-m", "smuggled")
        why = _tip(toy)
        assert why and any(word in w for w in why), why
        assert rh.status(toy, say=lambda s: None) == 1
        _git(toy, "reset", "-q", "--hard", holder)

    text = ph.dump(good)
    refused({f"{prefix}run.py": "import os\n"}, "records and nothing else")
    refused({f"{prefix}sub/50000000001.json": text}, "records and nothing else")
    refused({f"{prefix}50000000001.json": "not json\n"}, "50000000001.json")
    refused({f"{prefix}50000000001.json": "[]\n"}, "not a JSON object")
    refused({f"{prefix}50000000001.json": json.dumps(good) + "\n"}, "not the bytes")
    refused({f"{prefix}50000000001.json": ph.dump(good | {"extra": "x"})}, "its keys are")
    refused({f"{prefix}50000000001.json": ph.dump(good | {"what": "mine"})}, "`what`")
    refused({f"{prefix}50000000001.json": ph.dump(good | {"schema": "x/1"})}, "schema")
    refused({f"{prefix}50000000002.json": text}, "the file is named for 50000000002")
    refused({f"{prefix}50000000001.json": text}, "mode 100755", f"{prefix}50000000001.json")
    refused({f"{prefix}50000000001.json": ph.dump(good | {"sequence": 2})}, "sequence 2")
    refused(
        {f"{prefix}50000000001.json": ph.dump(good | {"previous": {"run": 1, "sha256": "0" * 64}})},
        "`previous` is not null",
    )
    lying = copy.deepcopy(good)
    lying["observed"]["jobs"][0]["conclusion"] = "failure"
    refused({f"{prefix}50000000001.json": ph.dump(lying)}, "called a success")
    # A record beside a file of ordinary work is ordinary work: the hash says so first.
    refused({f"{prefix}50000000001.json": text, "a.txt": "more\n"}, "1 other file(s) differ")
    # And the record alone, by hand, is what the script would have committed.
    _by_hand(toy, work, 50000000001, good)
    assert _tip(toy) == []


def test_an_observation_is_added_once_after_its_holder_and_never_changed(toy: Path):
    work, holder = _held(toy)
    assert _record(toy, _seen(holder, 50000000001))[0] == 0
    first = _git(toy, "rev-parse", "HEAD")
    assert _record(toy, _seen(first, 50000000002))[0] == 0
    tip = _git(toy, "rev-parse", "HEAD")
    one = toy / f"{rm.observation_prefix(work)}50000000001.json"
    two = toy / f"{rm.observation_prefix(work)}50000000002.json"
    # The first of two rewritten as a red run of the same holder: the chain names it.
    _by_hand(
        toy,
        work,
        50000000001,
        json.loads(one.read_text()) | {"observed": _seen(holder, 50000000001, RED_RUN)},
    )
    assert any("`previous` is not run 50000000001 and its file's hash" in w for w in _tip(toy))
    _git(toy, "reset", "-q", "--hard", tip)
    # The last rewritten the same way: the tree is a chain still, and the history names it.
    rec = json.loads(two.read_text()) | {"observed": _seen(first, 50000000002, RED_RUN)}
    _by_hand(toy, work, 50000000002, rec)
    assert ph.tree_problems(toy) == []
    assert any("did `M` to it" in w for w in _tip(toy))
    _git(toy, "reset", "-q", "--hard", tip)
    # The last removed: a tree of one good record, and a history that says what was done.
    two.unlink()
    _commit(toy, {}, "removed")
    assert ph.tree_problems(toy) == []
    assert any("did `D` to it" in w for w in _tip(toy))
    # Put back as it was, it is still a record that was removed and added twice.
    _git(toy, "checkout", "-q", tip, "--", str(two.relative_to(toy)))
    _commit(toy, {}, "put back")
    why = _tip(toy)
    assert any("did `D` to it" in w for w in why) and any("added by 2 commits" in w for w in why)


def test_the_only_record_of_a_release_taken_out_again_is_named_by_the_history(toy: Path):
    """The tree of a holder with its one observation removed is the holder's tree: no
    file, no chain. The folders are read from the history as well."""
    work, holder = _held(toy)
    assert _record(toy, _seen(holder))[0] == 0
    path = toy / f"{rm.observation_prefix(work)}50000000001.json"
    path.unlink()
    _commit(toy, {}, "the one record removed")
    assert rm.content_digest(toy) == rm.content_digest(toy, holder)
    assert ph.folders(toy) == [] and ph.touched(toy) == [work]
    assert ph.tree_problems(toy) == [] and rm.tip_problems(toy / rm.MANIFEST_PATH, toy) == []
    assert any("did `D` to it" in w for w in ph.problems(toy))
    assert any("did `D` to it" in w for w in _tip(toy))
    assert rh.status(toy, say=lambda s: None) == 1 and _verify(toy)[0] == 1
    code, said = _record(toy, _seen(holder, 50000000002))
    assert code == 1 and "nothing written" in said


def test_a_record_added_beside_its_holder_and_not_after_it_is_refused(toy: Path):
    work, holder = _held(toy)
    _git(toy, "checkout", "-q", "-b", "side", work)
    added = _by_hand(toy, work, 50000000001, ph.new_record(toy, _seen(holder), work)[1])
    _git(toy, "checkout", "-q", "main")
    _git(toy, "merge", "-q", "--no-ff", "-m", "merge", "side")
    why = ph.history_problems(toy)
    assert why == [
        f"{rm.observation_prefix(work)}50000000001.json: added by {added[:12]}, which is not "
        f"after the holder {holder[:12]} it observes"
    ]
    # A merge is a commit of its own and no holder, whatever it adds.
    assert rh.release_commit(toy) == _git(toy, "rev-parse", "HEAD")


def test_a_tag_at_a_commit_of_observations_is_refused_as_one_at_a_holder_is(toy: Path):
    work, holder = _held(toy)
    assert _record(toy, _seen(holder))[0] == 0
    _git(toy, "tag", "v-wrong")
    why = rm.tag_problems(toy / rm.MANIFEST_PATH, toy)
    assert len(why) == 1 and "tag v-wrong" in why[0]
    assert any("tag v-wrong" in w for w in rh.preflight_problems(toy))
    _git(toy, "tag", "-d", "v-wrong")
    _git(toy, "tag", "v-right", work)
    assert rm.tag_problems(toy / rm.MANIFEST_PATH, toy) == []


def test_a_shallow_clone_checks_the_files_and_says_the_history_was_not_read(
    toy: Path, tmp_path: Path
):
    work, holder = _held(toy)
    assert _record(toy, _seen(holder))[0] == 0
    shallow = tmp_path / "shallow"
    _git(tmp_path, "clone", "-q", "--depth", "1", f"file://{toy}", str(shallow))
    assert rm.tip_problems(shallow / rm.MANIFEST_PATH, shallow) == []
    assert ph.tree_problems(shallow) == [] and ph.history_problems(shallow) == []
    assert ph.history_state(shallow, "HEAD", work) == "shallow"
    said: list[str] = []
    assert ph.status(shallow, say=said.append) == 1  # the commit it releases cannot be told
    # A file that is no record is refused there too: that check needs the tree alone.
    _commit(shallow, {f"{rm.observation_prefix(work)}x.txt": "x\n"})
    assert any(
        "records and nothing else" in w
        for w in rm.tip_problems(shallow / rm.MANIFEST_PATH, shallow)
    )


# After the release: carried, and content -------------------------------------------------------


def test_a_run_at_an_earlier_holder_is_carried_as_ordinary_work_and_the_next_release_holds_it(
    toy: Path,
):
    old_work, old_holder = _held(toy)
    later = _commit(toy, {"b.txt": "work of the next wave\n"})
    # Without --carried there is no holder to put it on.
    code, said = _record(toy, _seen(old_holder))
    assert code == 1 and "--carried" in said
    code, said = _record(toy, _seen(old_holder), carried=True)
    assert code == 0 and "ordinary work" in said, said
    carried = _git(toy, "rev-parse", "HEAD")
    path = f"{rm.observation_prefix(old_work)}50000000001.json"
    assert _git(toy, "diff", "--name-only", later, carried).splitlines() == [path]
    assert ph.problems(toy) == []
    # It is a commit of ordinary work: it releases itself, and the old records are not its.
    assert rh.release_commit(toy) == carried and rh.holders_of(toy) == []
    assert _tip(toy) != []
    # The next holder holds the file as content: its hash covers it.
    assert _make(toy)[0] == 0
    holder = _git(toy, "rev-parse", "HEAD")
    assert _tip(toy) == [] and ph.problems(toy) == []
    assert rm.content_digest(toy, carried) == rm.content_digest(toy, holder, observed=carried)
    (toy / path).write_bytes((toy / path).read_bytes() + b"\n")
    _commit(toy, {}, "an old observation changed at the new holder")
    assert any("is not that commit plus the manifest" in w for w in _tip(toy))
    _git(toy, "reset", "-q", "--hard", holder)
    # The new release's own run goes on top of it, beside the old folder.
    assert _record(toy, _seen(holder, 50000000002))[0] == 0
    assert ph.folders(toy) == sorted([old_work, carried])
    assert _tip(toy) == [] and rh.release_commit(toy) == carried
    said_status: list[str] = []
    assert ph.status(toy, say=said_status.append) == 0
    text = "\n".join(said_status)
    assert "left out of this release's content hash" in text and "content of this tree" in text


def test_a_carried_record_made_on_a_branch_is_merged_and_later_merges_leave_it(toy: Path):
    """How a wave is integrated: the record is made on a worker's branch and merged, and
    branches that were cut before it are merged after. The history names one commit that
    added the file; a merge that brings it in is not a second one."""
    old_work, old_holder = _held(toy)
    _git(toy, "checkout", "-q", "-b", "worker")
    _commit(toy, {"w.txt": "a worker's change\n"})
    assert _record(toy, _seen(old_holder), carried=True)[0] == 0
    _git(toy, "checkout", "-q", "-b", "other", old_holder)
    _commit(toy, {"o.txt": "another worker's change\n"})
    _git(toy, "checkout", "-q", "main")
    _commit(toy, {"i.txt": "the integration's own\n"})
    _git(toy, "merge", "-q", "--no-ff", "-m", "merge worker", "worker")
    assert ph.problems(toy) == []
    _git(toy, "merge", "-q", "--no-ff", "-m", "merge other", "other")
    assert ph.problems(toy) == []
    # The next holder holds it as content, and its own run goes on top.
    _commit(toy, {"e.txt": "the entry of the wave\n"})
    assert _make(toy)[0] == 0
    holder = _git(toy, "rev-parse", "HEAD")
    assert _tip(toy) == []
    assert _record(toy, _seen(holder, 50000000002))[0] == 0
    assert _tip(toy) == [] and len(ph.folders(toy)) == 2
    # A merge that takes the record out, or one that changes it, is named.
    _git(toy, "checkout", "-q", "-b", "undo", old_holder)
    _commit(toy, {"u.txt": "u\n"})
    _git(toy, "checkout", "-q", "main")
    _git(toy, "merge", "-q", "--no-ff", "--no-commit", "undo")
    _git(toy, "rm", "-q", "-r", "--", rm.observation_prefix(old_work))
    _git(toy, "commit", "-q", "-m", "a merge that drops the old record")
    assert ph.tree_problems(toy) == []
    assert any("did `merge D` to it" in w for w in ph.history_problems(toy))


def test_a_commit_that_touches_another_releases_folder_is_ordinary_work(toy: Path):
    old_work, old_holder = _held(toy)
    work, holder = _held(toy)
    assert _record(toy, _seen(holder))[0] == 0
    seen = _git(toy, "rev-parse", "HEAD")
    assert rh.release_commit(toy) == work
    mixed = _by_hand(toy, old_work, 50000000007, _forged(toy, old_work, old_holder))
    assert rh.release_commit(toy) == mixed and rh.holders_of(toy) == []
    assert rh.release_commit(toy, seen) == work


# The other scripts ---------------------------------------------------------------------------


def test_a_document_may_cite_an_observed_run_and_only_what_its_record_holds(toy: Path):
    work, holder = _held(toy)
    assert _record(toy, _seen(holder, 50000000001))[0] == 0
    known = ci.load_observations(toy / rm.OBSERVATIONS_DIR)
    assert known == {50000000001: _seen(holder, 50000000001)}
    wall = known[50000000001]["totals"]["wall_s_first_job_start_to_last_job_end"]
    assert (
        ci.line_problems(f"Run 50000000001 took {wall} s from first start to last end.", known)
        == []
    )
    assert ci.line_problems(f"Run 50000000001 took {wall + 7} s.", known) != []
    assert ci.line_problems("Run 50000000002 was green.", known) != []
    (toy / "README.md").write_text(f"Run 50000000001 took {wall} s.\n")
    assert ci.prose_problems(toy) == []


def test_the_steps_after_a_holder_name_the_command_and_the_makefile_has_it():
    steps = "\n".join(rh.after_steps("a" * 40, "b" * 40, "main"))
    assert 'make post-holder-record RUN="<id of the run>"' in steps and "D201" in steps
    assert "unmakes it" in steps
    make = (ROOT / "Makefile").read_text()
    for target in (
        "post-holder-record",
        "post-holder-check",
        "post-holder-status",
        "post-holder-live",
    ):
        assert f"\n{target}: ## " in make, target
    assert "scripts/post_holder_record.py record $(RUN) $(if $(CARRIED),--carried)" in make
    release = (ROOT / "docs" / "RELEASE.md").read_text()
    assert "make post-holder-record" in release and rm.OBSERVATIONS_DIR in release


def test_the_observations_this_tree_holds_check():
    """Whatever is committed under the folder is held here, inside `make test`."""
    r = subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "--verify", "HEAD^{commit}"], capture_output=True
    )
    if r.returncode != 0:
        pytest.skip("this copy is not a git checkout")
    assert ph.problems(ROOT) == []
    for commit in ph.folders(ROOT):
        folder = ph.read_folder(ROOT, "HEAD", commit)
        on_disk = sorted(p.name for p in (ROOT / rm.observation_prefix(commit)).glob("*"))
        assert on_disk == sorted(f"{run}.json" for run in folder)


# Live evidence and host-read provenance -------------------------------------------------------


def _live_scan(monkeypatch, fetch, tmp_path: Path | None = None):
    """One stored observation and a stand-in host read, without git or the network."""
    commit, holder = "c" * 40, "d" * 40
    seen = _seen(holder, 50000000001)
    outer = {"holder": holder, "observed": seen}
    monkeypatch.setattr(ph, "folders", lambda repo: [commit])
    monkeypatch.setattr(
        ph, "read_folder", lambda repo, ref, c: {50000000001: (outer, ph.dump(outer))}
    )
    monkeypatch.setattr(ph.rh, "head_of", lambda repo: "e" * 40)
    scan = ph.live_scan(Path("not a clone"), "token-not-written", fetch)
    if tmp_path is not None:
        out = tmp_path / "live.json"
        out.write_bytes(rm.manifest_bytes(scan))
        return scan, out
    return scan


def _ok_fetch(seen):
    def fetch(run, token, repository, read_at=None, provenance=None):
        assert token == "token-not-written" and read_at == seen["read_at"]
        provenance.append(
            hr.row("https://api.github.com/repos/o/r/actions/runs/1", status=200, body=b"{}")
        )
        return copy.deepcopy(seen)

    return fetch


def test_live_evidence_records_a_match_and_every_host_read(monkeypatch, tmp_path):
    commit, holder = "c" * 40, "d" * 40
    seen = _seen(holder, 50000000001)
    scan, out = _live_scan(monkeypatch, _ok_fetch(seen), tmp_path)
    row = scan["runs"][0]
    assert scan["verdict"] == "match" and scan["compared"] == 1 and scan["unread"] == 0
    assert row["release_commit"] == commit and row["record_sha256"]
    assert row["reads"][0]["status"] == 200 and row["reads"][0]["body_sha256"]
    assert scan["token_present"] is True and scan["token_written"] is False
    assert ph.live_record_problems(out, Path("not a clone")) == []


def test_live_evidence_distinguishes_a_mismatch(monkeypatch):
    holder = "d" * 40
    seen = _seen(holder, 50000000001)

    def moved(run, token, repository, read_at=None, provenance=None):
        provenance.append(hr.row("https://api.github.com/x", status=200, body=b"{}"))
        now = copy.deepcopy(seen)
        now["run"]["conclusion"] = "failure"
        return now

    scan = _live_scan(monkeypatch, moved)
    assert scan["verdict"] == "mismatch" and scan["mismatches"] == 1
    assert scan["runs"][0]["mismatched_keys"] == ["run"]
    assert "another run" in ph.live_lines(scan)[0]


def test_a_rate_limited_or_refused_live_read_is_unknown_not_a_mismatch(monkeypatch, tmp_path):
    holder = "d" * 40
    seen = _seen(holder, 50000000001)

    def limited(run, token, repository, read_at=None, provenance=None):
        provenance.append(
            hr.row(
                "https://api.github.com/x",
                status=403,
                outcome="http-error",
                error="HTTP 403",
                headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1730000000"},
                body=b"rate limit",
            )
        )
        return copy.deepcopy(seen)

    scan, out = _live_scan(monkeypatch, limited, tmp_path)
    row = scan["runs"][0]
    assert scan["verdict"] == "unknown" and scan["compared"] == 0 and scan["unread"] == 1
    assert row["rate_limited"] is True and "rate-limited" in row["detail"]
    assert "not compared" in ph.live_lines(scan)[0]
    assert ph.live_record_problems(out, Path("not a clone")) == []

    # A signed query or an edited count is not evidence the check accepts.
    edited = copy.deepcopy(scan)
    edited["runs"][0]["reads"][0]["url"] += "?sig=secret"
    bad = tmp_path / "bad.json"
    bad.write_bytes(rm.manifest_bytes(edited))
    assert any("signed or unapproved query" in w for w in ph.live_record_problems(bad))
    edited = copy.deepcopy(scan)
    edited["unread"] = 0
    bad.write_bytes(rm.manifest_bytes(edited))
    assert any("counts" in w for w in ph.live_record_problems(bad))
