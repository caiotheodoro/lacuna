"""The folder of observations, attacked (D215).

D201 leaves one folder out of the comparison of a tip with the commit it releases:
artifacts/release/observations/<release commit>/. tests/test_post_holder_record.py holds
the rule as it was written. Each test here is a way round it that was tried on a toy
repository at the tree before D215 and passed there as a holder that checks; the reason
each is refused now is asserted, and so is that the committed records and the script's
own writes still pass. What no check of a clone can refuse is at the end, asserted as
passing, so that the limit is in the suite and not only in prose.

Nothing here builds, and nothing reads the network.
"""

from __future__ import annotations

import copy
import json
import os
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import ci_runs as ci  # noqa: E402
import post_holder_record as ph  # noqa: E402
import release_bundle as rb  # noqa: E402
import release_holder as rh  # noqa: E402
import release_manifest as rm  # noqa: E402
import test_post_holder_record as tp  # noqa: E402
import test_release_holder as th  # noqa: E402

_commit, _git, _make, _verify = th._commit, th._git, th._make, th._verify
_seen, _record, _held, _tip, _by_hand, _forged = (
    tp._seen,
    tp._record,
    tp._held,
    tp._tip,
    tp._by_hand,
    tp._forged,
)
toy = th.toy

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")

RUN = 50000000001


def _refused(repo: Path, word: str) -> list[str]:
    """Every reader of the tip refuses it, and one of the reasons holds `word`."""
    why = _tip(repo)
    assert why and any(word in w for w in why), why
    assert rh.status(repo, say=lambda s: None) == 1
    assert _verify(repo)[0] == 1
    assert ph.status(repo, say=lambda s: None) == 1
    return why


# A record carries what the script writes and nothing else ------------------------------------


def _with(seen: dict, where: str, key: str, value: object) -> dict:
    """A copy of a run's record with one key set at a dotted place."""
    out = copy.deepcopy(seen)
    at: object = out
    for part in filter(None, where.split(".")):
        at = at[int(part)] if part.isdigit() else at[part]
    at[key] = value
    return out


def test_every_record_this_repository_holds_is_of_the_shape(toy: Path):
    """The shape is not narrower than what scripts/ci_runs.py wrote: every record under
    tests/fixtures/ci/runs/ and every committed observation passes it."""
    runs = sorted((ROOT / "tests" / "fixtures" / "ci" / "runs").glob("*.json"))
    seen = sorted((ROOT / rm.OBSERVATIONS_DIR).glob("*/*.json"))
    assert runs and seen
    for path in runs:
        rec = ci.load_record_text(path.read_text(), str(path))
        assert ph.shape_problems(rec) == [], path.name
    for path in seen:
        data = path.read_bytes()
        rec = json.loads(data)
        assert ph.shape_problems(rec["observed"]) == [], path.name
        assert len(data) <= ph.MAX_BYTES
        assert ph.record_problems(int(path.stem), path.parent.name, rec, data) == []
    # And every key the reader of a log or of a share's report can write has a place.
    job, share = ph._SHAPES["job"], ph._SHAPES["share"]
    log = ci.read_log(
        "x ##[group]Runner Image\nImage: i\nVersion: v\nUsing CPython 3.11.1\nTEST SHARES: all\n"
    )
    assert log and set(log) <= set(job[0]) | set(job[1])
    assert set(log["lines"]) <= set(ph._SHAPES["lines"][1])
    report = json.dumps(
        {
            "shard": {"index": 0, "count": 1},
            "results": {
                "t::test_every_dataset_mutation_test_runs_once_and_passes_in_shares": {
                    "outcome": "passed"
                }
            },
        }
    )
    reduced = ci.reduce_report(report.encode())
    assert set(reduced) <= set(share[0]) | set(share[1])
    assert set(reduced["mutation_gate"]) == set(ph._SHAPES["gate"][0])


@pytest.mark.parametrize(
    ("where", "key", "value", "word"),
    [
        # A key the script never writes, at every level of the record. Before D215 each
        # of these agreed with itself and rode in the folder, whatever it held.
        ("", "payload", "import os\n" * 1000, "has the key 'payload'"),
        ("run", "note", "x", "`observed.run` has the key 'note'"),
        ("jobs.0", "source", {"a.py": "b = 2\n"}, "`observed.jobs[0]` has the key 'source'"),
        ("jobs.0.steps.0", "log", "x", "`observed.jobs[0].steps[0]` has the key 'log'"),
        ("jobs.0.lines", "other", "x", "`observed.jobs[0].lines` has the key 'other'"),
        ("shares.0", "results", {}, "`observed.shares[0]` has the key 'results'"),
        ("shares.0.artifact", "url", "x", "`observed.shares[0].artifact` has the key 'url'"),
        ("totals", "more", 1, "`observed.totals` has the key 'more'"),
        # A key it does write, holding what it never does.
        ("jobs.0.steps.0", "name", "a file\nof many\nlines", "not string"),
        ("jobs.0", "name", "x" * (ph.MAX_STRING + 1), "not string"),
        ("jobs.0", "image", "\x1b[2Jclear", "not string"),
        ("run", "branch", ["a", "list"], "not string or null"),
        ("shares.0", "skipped", ["ok", {"a": 1}], "`observed.shares[0].skipped[1]`"),
        ("shares.0", "report_bytes", float("nan"), "is nan, not int"),
        ("jobs.0", "pytest_wall_s", float("inf"), "is inf, not number"),
        ("shares.0", "collected", True, "is True, not int"),
        ("shares.0", "tests", -1, "is -1, not int"),
        ("run", "started", "yesterday", "not time"),
        ("", "jobs", {"0": {}}, "`observed.jobs` is not a list"),
    ],
)
def test_a_record_holds_the_keys_the_script_writes_and_one_line_in_each(
    toy: Path, where: str, key: str, value: object, word: str
):
    work, holder = _held(toy)
    seen = _with(_seen(holder), where, key, value)
    # The script refuses to write it.
    code, said = _record(toy, seen)
    assert code == 1 and "nothing written" in said and word in said, said
    assert not (toy / rm.OBSERVATIONS_DIR).exists()
    assert _git(toy, "rev-parse", "HEAD") == holder
    # Committed by hand, in the script's own bytes and with a chain that is right, it is
    # refused by every reader of the tip.
    rec = ph.new_record(toy, _seen(holder), work)[1] | {"observed": seen}
    _by_hand(toy, work, RUN, rec)
    assert rm.content_digest(toy, observed=work) == rm.content_digest(toy, work)
    _refused(toy, word)


def test_a_record_has_its_keys_in_the_scripts_order_and_a_bound_on_its_bytes(toy: Path):
    work, holder = _held(toy)
    good = ph.new_record(toy, _seen(holder), work)[1]
    turned = good | {"observed": dict(reversed(list(good["observed"].items())))}
    assert ph.dump(turned) != ph.dump(good) and turned == good
    _by_hand(toy, work, RUN, turned)
    _refused(toy, "not in the order the script writes them")
    _git(toy, "reset", "-q", "--hard", holder)
    # Every string inside its bound and the file outside it: many names of tests.
    big = copy.deepcopy(good)
    name = "tests/test_x.py::test_" + "y" * 900
    big["observed"]["shares"][0]["not_run"] = [f"{name}{i}" for i in range(1200)]
    assert ph.shape_problems(big["observed"]) == []
    assert len(ph.dump(big)) > ph.MAX_BYTES
    _by_hand(toy, work, RUN, big)
    _refused(toy, f"a record is {ph.MAX_BYTES} at most")


def test_an_entry_that_is_no_file_is_named_and_nothing_raises(toy: Path):
    """A commit of another repository filed under a record's name (mode 160000) has no
    bytes to read. Before D215 `status` and `check` ended in an exception there."""
    work, holder = _held(toy)
    path = f"{rm.observation_prefix(work)}{RUN}.json"
    _git(toy, "update-index", "--add", "--cacheinfo", f"160000,{work},{path}")
    _git(toy, "commit", "-q", "-m", "a commit filed as a record")
    assert ph.read_folder(toy, "HEAD", work) == {}
    assert ph.tree_problems(toy) == [f"{path}: mode 160000, not a plain file"]
    assert ph.problems(toy) == ph.tree_problems(toy)
    said: list[str] = []
    assert ph.status(toy, say=said.append) == 1 and "mode 160000" in "\n".join(said)
    assert any("mode 160000" in w for w in _tip(toy))
    assert rh.status(toy, say=lambda s: None) == 1
    _git(toy, "reset", "-q", "--hard", holder)
    # A link to a file of the tree is refused by its mode too.
    link = toy / path
    link.parent.mkdir(parents=True)
    os.symlink("../../../../a.txt", link)
    _commit(toy, {}, "a link")
    assert any("mode 120000" in w for w in _tip(toy))


# The chain is the order the records were committed in ----------------------------------------


def _pair(repo: Path, work: str, holder: str) -> tuple[dict, dict]:
    """Two records of one folder that chain, neither committed."""
    one = ph.new_record(repo, _seen(holder, RUN), work)[1]
    two = ph.new_record(repo, _seen(holder, RUN + 1), work)[1] | {
        "sequence": 2,
        "previous": {"run": RUN, "sha256": ph._sha256(ph.dump(one))},
    }
    return one, two


def test_two_records_in_one_commit_are_not_a_chain(toy: Path):
    """The tree is a chain and the history says each file was added once, after its
    holder. What it also says is that the second was never written on top of the first."""
    work, holder = _held(toy)
    one, two = _pair(toy, work, holder)
    path = toy / f"{rm.observation_prefix(work)}{RUN}.json"
    path.parent.mkdir(parents=True)
    path.write_bytes(ph.dump(one))
    both = _by_hand(toy, work, RUN + 1, two)
    assert ph.tree_problems(toy) == []
    why = _refused(toy, "each record is committed alone")
    assert why == [
        f"{rm.observation_prefix(work)}{RUN + 1}.json: added by {both[:12]}, which is not "
        f"after {both[:12]}, the commit that added run {RUN}, the record before it: each "
        "record is committed alone, on top of the one it names"
    ]


def test_a_record_committed_ahead_of_the_one_it_names_is_refused(toy: Path):
    work, holder = _held(toy)
    one, two = _pair(toy, work, holder)
    ahead = _by_hand(toy, work, RUN + 1, two)
    # In between, the tree holds a second record and no first: the tip is refused there.
    assert any("it is record 1 of its folder" in w for w in _tip(toy))
    first = _by_hand(toy, work, RUN, one)
    assert ph.tree_problems(toy) == []
    why = _refused(toy, "each record is committed alone")
    assert f"added by {ahead[:12]}, which is not after {first[:12]}" in why[0]
    # And the script's own order passes: one, then the other on top of it.
    _git(toy, "reset", "-q", "--hard", holder)
    assert _record(toy, _seen(holder, RUN))[0] == 0
    assert _record(toy, _seen(holder, RUN + 1))[0] == 0
    assert _tip(toy) == [] and ph.problems(toy) == []


def test_records_made_on_two_branches_do_not_chain_after_a_merge(toy: Path):
    """Carried records are ordinary work and can be made on a branch. Two branches that
    each add the next record of one folder cannot both be right."""
    old_work, old_holder = _held(toy)
    base = _commit(toy, {"a.txt": "work\n"})
    assert _record(toy, _seen(old_holder, RUN), carried=True)[0] == 0
    first = _git(toy, "rev-parse", "HEAD")
    _git(toy, "checkout", "-q", "-b", "side", base)
    one, two = _pair(toy, old_work, old_holder)
    _commit(toy, {"s.txt": "s\n"})
    _git(toy, "checkout", "-q", "main")
    _git(toy, "checkout", "-q", "-b", "second", base)
    # The second record, written against the first's bytes, on a branch that has no first.
    second = _by_hand(toy, old_work, RUN + 1, two)
    _git(toy, "checkout", "-q", "main")
    _git(toy, "merge", "-q", "--no-ff", "-m", "merge", "second")
    assert ph.tree_problems(toy) == []
    why = ph.history_problems(toy)
    assert len(why) == 1 and f"added by {second[:12]}, which is not after {first[:12]}" in why[0]


# The history that is read is the history that is stored -------------------------------------


def test_a_replacement_that_hides_a_removed_record_is_named(toy: Path):
    """`git replace` makes git read one commit as another. With the commit that removed a
    record read as the holder, no command of git reaches the removal: before D215 every
    check passed in that clone."""
    work, holder = _held(toy)
    assert _record(toy, _seen(holder))[0] == 0
    (toy / f"{rm.observation_prefix(work)}{RUN}.json").unlink()
    removal = _commit(toy, {}, "the record removed")
    _refused(toy, "did `D` to it")
    _git(toy, "replace", removal, holder)
    # What git now says of this clone: no record was ever there.
    assert ph.touched(toy) == [] and ph._touches(toy, "HEAD", work) == []
    why = _refused(toy, "replacement(s)")
    assert len(why) == 1 and f"refs/replace/{removal}" in why[0]
    assert ph.problems(toy) == why
    # No record is written in a clone like that, and no holder is started in one.
    code, said = _record(toy, _seen(holder, RUN + 1))
    assert code == 1 and "nothing written" in said
    assert any("replacement(s)" in w for w in rh.preflight_problems(toy))
    _git(toy, "replace", "-d", removal)
    _refused(toy, "did `D` to it")


def test_a_graft_that_cuts_the_history_under_a_removal_is_named(toy: Path):
    work, holder = _held(toy)
    assert _record(toy, _seen(holder))[0] == 0
    (toy / f"{rm.observation_prefix(work)}{RUN}.json").unlink()
    removal = _commit(toy, {}, "the record removed")
    # The older form: a file that gives a commit other parents.
    grafts = toy / ".git" / "info" / "grafts"
    grafts.parent.mkdir(exist_ok=True)
    grafts.write_text(f"{removal} {holder}\n")
    why = _refused(toy, "a file of grafts")
    assert len(why) == 1
    grafts.unlink()
    _refused(toy, "did `D` to it")
    # A clean holder with a replacement of any commit is not called checked either.
    _git(toy, "reset", "-q", "--hard", holder)
    assert _tip(toy) == []
    _git(toy, "replace", work, f"{work}^")
    assert any("replacement(s)" in w for w in _tip(toy))
    _git(toy, "replace", "-d", work)
    assert _tip(toy) == [] and ph.clone_problems(toy) == []


def test_this_clone_reads_its_own_history():
    if not (ROOT / ".git").exists():
        pytest.skip("this copy is not a git checkout")
    assert ph.clone_problems(ROOT) == []


# The records of an earlier release are held by the next one ----------------------------------


def test_a_holder_is_not_made_over_an_earlier_releases_record_removed_as_work(toy: Path):
    """The folder of an earlier release commit is content of the next. Removed in a
    commit of ordinary work, it changed no hash that the next holder compared, and the
    holder read the history of its own folder only: before D215 it was made and verified."""
    old_work, old_holder = _held(toy)
    assert _record(toy, _seen(old_holder))[0] == 0
    path = toy / f"{rm.observation_prefix(old_work)}{RUN}.json"
    path.unlink()
    work = _commit(toy, {"a.txt": "next\n"}, "work, and the record of the last release gone")
    # Before any build: the preflight names it.
    assert any("did `D` to it" in w for w in rh.preflight_problems(toy))
    # The holder's own steps stop there and build nothing.
    code, said = _make(toy)
    assert code == 1 and "did `D` to it" in said and "nothing was built or written" in said
    assert _git(toy, "rev-parse", "HEAD") == work and _git(toy, "status", "--porcelain") == ""
    # Made by hand, it is a commit with the release commit's content and no holder.
    th._hold(toy, work)
    assert rm.tip_problems(toy / rm.MANIFEST_PATH, toy) == []
    _refused(toy, "did `D` to it")


def test_a_holder_is_not_made_over_an_earlier_releases_record_rewritten_as_work(toy: Path):
    old_work, old_holder = _held(toy)
    assert _record(toy, _seen(old_holder))[0] == 0
    path = toy / f"{rm.observation_prefix(old_work)}{RUN}.json"
    rec = json.loads(path.read_text()) | {"observed": _seen(old_holder, RUN, tp.RED_RUN)}
    path.write_bytes(ph.dump(rec))
    work = _commit(toy, {"a.txt": "next\n"}, "work, and a green run made red")
    th._hold(toy, work)
    assert ph.tree_problems(toy) == []
    _refused(toy, "did `M` to it")
    # A file that is no record, in the folder of the earlier release: content, hashed by
    # the manifest, and refused all the same.
    _git(toy, "reset", "-q", "--hard", old_holder)
    assert _record(toy, _seen(old_holder))[0] == 0
    work = _commit(toy, {f"{rm.observation_prefix(old_work)}notes.txt": "mine\n"})
    th._hold(toy, work)
    assert rm.tip_problems(toy / rm.MANIFEST_PATH, toy) == []
    _refused(toy, "records and nothing else")


def test_an_earlier_releases_records_kept_as_they_were_leave_the_next_holder_one(toy: Path):
    """The other side of the two tests above: nothing is refused that was passed and
    should be."""
    old_work, old_holder = _held(toy)
    assert _record(toy, _seen(old_holder))[0] == 0
    seen_at = _git(toy, "rev-parse", "HEAD")
    _commit(toy, {"a.txt": "work\n"})
    assert _record(toy, _seen(seen_at, RUN + 1), carried=True)[0] == 0
    work, holder = _held(toy)
    assert rh.preflight_problems(toy) == [] or all(
        "observations" not in w for w in rh.preflight_problems(toy)
    )
    assert _tip(toy) == [] and _verify(toy)[0] == 0
    assert _record(toy, _seen(holder, RUN + 2))[0] == 0
    assert _tip(toy) == [] and ph.problems(toy) == [] and rh.release_commit(toy) == work
    assert sorted(ph.folders(toy)) == sorted([old_work, work])


# The stale holder, by other roads ------------------------------------------------------------


def test_a_holder_of_this_release_on_another_branch_is_not_this_historys(toy: Path):
    """Two clones can each make a holder of one release commit. A green run at the one
    that was not sent is a run of a commit this history does not have."""
    work, holder = _held(toy)
    _git(toy, "checkout", "-q", "-b", "side", work)
    assert _make(toy)[0] == 0
    _git(toy, "commit", "-q", "--amend", "-m", "the records, made in another clone")
    other = _git(toy, "rev-parse", "HEAD")
    assert other != holder and rh.release_commit(toy, other) == work
    _git(toy, "checkout", "-q", "main")
    code, said = _record(toy, _seen(other))
    assert code == 1 and "not in HEAD's history" in said
    _by_hand(toy, work, RUN, _forged(toy, work, other, RUN))
    assert ph.tree_problems(toy) == []
    _refused(toy, f"holder {other[:12]} is not an ancestor of the ref")


def test_a_commit_of_observations_on_a_release_commit_with_no_records_is_no_holder(toy: Path):
    """A commit that adds a record under <C>/ straight on top of C has C's content by the
    walk, and holds no manifest of C: a run at it saw no record of the release."""
    old_work, _ = _held(toy)
    work = _commit(toy, {"a.txt": "work\n"})
    fake = _by_hand(toy, work, RUN, _forged(toy, work, work, RUN))
    assert rh.release_commit(toy, fake) == work
    # The manifest it holds is the earlier release's: the tip is not that commit's.
    assert any("is not that commit plus the manifest" in w for w in _tip(toy))
    assert rh.holder_problems(toy, work) != []
    assert (
        ph.holder_state(toy, fake, work)
        == f"the manifest {fake[:12]} holds names {old_work[:12]}, not {work[:12]}: it has the "
        "release commit's files and not its records"
    )
    code, said = _record(toy, _seen(fake, RUN + 1))
    assert code == 1 and "nothing written" in said


def test_a_run_of_a_later_commit_filed_as_an_earlier_holders_is_refused(toy: Path):
    """The record names the holder and the run inside it is of the commit on top: the
    two are compared, whichever of them is the true one."""
    work, holder = _held(toy)
    assert _record(toy, _seen(holder, RUN))[0] == 0
    top = _git(toy, "rev-parse", "HEAD")
    rec = ph.new_record(toy, _seen(top, RUN + 1), work)[1] | {"holder": holder}
    _by_hand(toy, work, RUN + 1, rec)
    _refused(toy, f"the run was of {top[:12]} and the record names holder {holder[:12]}")


# Removal -------------------------------------------------------------------------------------


def test_a_removed_record_is_never_made_good_by_a_later_commit(toy: Path):
    """There is no commit that removes a record and leaves a history that checks, and no
    commit after it that mends one: a revert of the removal, the same bytes added again,
    a new record in its place and a new release on top are each refused. The one way
    back is not to have the commit."""
    work, holder = _held(toy)
    assert _record(toy, _seen(holder))[0] == 0
    kept = _git(toy, "rev-parse", "HEAD")
    path = toy / f"{rm.observation_prefix(work)}{RUN}.json"
    path.unlink()
    removal = _commit(toy, {}, "removed")
    _refused(toy, "did `D` to it")
    _git(toy, "revert", "--no-edit", removal)
    assert path.read_bytes() == rb._git(toy, "show", f"{kept}:{path.relative_to(toy)}")
    why = _refused(toy, "did `D` to it")
    assert any("added by 2 commits" in w for w in why)
    _git(toy, "reset", "-q", "--hard", removal)
    _by_hand(toy, work, RUN + 1, ph.new_record(toy, _seen(holder, RUN + 1), work)[1])
    assert ph.tree_problems(toy) == []
    _refused(toy, "did `D` to it")
    _git(toy, "reset", "-q", "--hard", removal)
    _commit(toy, {"a.txt": "the next release\n"})
    assert any("did `D` to it" in w for w in rh.preflight_problems(toy))
    # The way back: the branch without the commit, before it is sent.
    _git(toy, "reset", "-q", "--hard", kept)
    assert _tip(toy) == [] and ph.problems(toy) == [] and _verify(toy)[0] == 0


def test_what_no_check_of_a_clone_refuses():
    """Asserted as passing, so that the limit is in the suite (D215).

    The last record of a folder is named by no later record, and a commit that was
    amended or dropped before it was sent is in no history: a last record rewritten that
    way, with the commit that held it, passes every check here. So does a record forged
    whole in the script's bytes of a run that never was: only the host says otherwise
    (`live`, while it keeps the run). These are stated in the script's docstring and in
    docs/RELEASE.md; this test holds the two to say so.
    """
    doc = " ".join((ph.__doc__ or "").split())
    for said in (
        "amended or dropped before it was sent",
        "forged whole",
        "is never made good",
    ):
        assert said in doc, said
    release = " ".join((ROOT / "docs" / "RELEASE.md").read_text().split())
    for said in ("amended or dropped before it was sent", "forged whole", ph.HARDENING):
        assert said in release, said


def test_a_last_record_rewritten_before_it_is_sent_passes(toy: Path):
    work, holder = _held(toy)
    assert _record(toy, _seen(holder, RUN, tp.RED_RUN))[0] == 0
    red = _git(toy, "rev-parse", "HEAD")
    # The red run's commit dropped and a green record of the same run put in its place.
    _git(toy, "reset", "-q", "--hard", holder)
    assert _record(toy, _seen(holder, RUN))[0] == 0
    assert _git(toy, "rev-parse", "HEAD") != red
    assert _tip(toy) == [] and ph.problems(toy) == [] and _verify(toy)[0] == 0
    # Once a later record names it, the same rewrite of the first is the chain's to refuse.
    first = _git(toy, "rev-parse", "HEAD")
    assert _record(toy, _seen(first, RUN + 1))[0] == 0
    path = toy / f"{rm.observation_prefix(work)}{RUN}.json"
    rec = json.loads(path.read_text()) | {"observed": _seen(holder, RUN, tp.RED_RUN)}
    _by_hand(toy, work, RUN, rec)
    _refused(toy, "`previous` is not run")
