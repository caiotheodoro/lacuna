"""The chain on top of a release commit, its last link, and the note that carries it (D217).

`scripts/post_holder_chain.py` reads which commits release a release commit, which of
their hosted runs the tree records, and gives each link one word; it keeps the run at the
last link as a git note, which is in no tree, and later files it as ordinary work. These
tests hold that on the toy repositories of tests/test_release_holder.py: the last link of
a chain the tip is on is never `recorded`, whatever is added; a note leaves HEAD, the
working copy and every holder check as they were; each way of noting something else is
refused; and a carried note closes the chain one release late. The run records are a
committed fixture given the toy's commit ids, the host is a function, and nothing reads
the network.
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

import post_holder_chain as pc  # noqa: E402
import post_holder_record as ph  # noqa: E402
import release_bundle as rb  # noqa: E402
import release_holder as rh  # noqa: E402
import release_manifest as rm  # noqa: E402
import test_post_holder_record as tp  # noqa: E402
import test_release_holder as th  # noqa: E402

_commit, _git, _verify = th._commit, th._git, th._verify
_seen, _record, _held, _tip = tp._seen, tp._record, tp._held, tp._tip
toy = th.toy

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")

RUN_A, RUN_B, RUN_C = 50000000001, 50000000002, 50000000003


def _note(repo: Path, seen: dict) -> tuple[int, str]:
    said: list[str] = []
    run = (seen.get("run") or {}).get("id", RUN_A)
    return pc.note(repo, run, seen, say=said.append), "\n".join(said)


def _chain(repo: Path, commit: str) -> dict:
    return next(c for c in pc.chains(repo)["chains"] if c["release_commit"] == commit)


def _words(repo: Path, commit: str) -> list[str]:
    return [link["state"] for link in _chain(repo, commit)["links"]]


def _said(repo: Path) -> str:
    said: list[str] = []
    pc.say_chains(pc.chains(repo), say=said.append)
    return "\n".join(said)


# The last link is open at every tip that is a holder --------------------------------------


def test_a_commit_of_work_has_no_chain_and_its_holder_is_one_open_link(toy: Path):
    report = pc.chains(toy)
    assert report["chains"] == [] and report["ref_is_a_holder"] is False
    assert "no chain" in _said(toy)
    work, holder = _held(toy)
    report = pc.chains(toy)
    assert report["schema"] == pc.CHAIN_SCHEMA and report["ref"] == holder
    assert report["releases"] == work and report["ref_is_a_holder"] is True
    assert set(report["states"]) == set(pc.STATES)
    (c,) = report["chains"]
    assert c["release_commit"] == work and c["history"] == "ancestor"
    assert c["head_is_on_it"] is True and c["closed"] is False
    (link,) = c["links"]
    assert link == {
        "commit": holder,
        "added": "the manifest and the rehearsal",
        "last": True,
        "state": "open-inherent",
        "runs": [],
        "note": None,
    }
    assert pc.open_ends(report) == [(work, link)]
    assert f"the run at {holder[:12]} is in no file of this tree and cannot be" in _said(toy)


def test_recording_the_run_at_the_last_link_makes_a_new_last_link_every_time(toy: Path):
    work, holder = _held(toy)
    at, runs = holder, [RUN_A, RUN_B, RUN_C]
    for n, run in enumerate(runs, 1):
        assert _record(toy, _seen(at, run))[0] == 0
        new = _git(toy, "rev-parse", "HEAD")
        c = _chain(toy, work)
        # Every link but the newest is recorded; the newest is the last and is open.
        assert [link["state"] for link in c["links"]] == ["recorded"] * n + ["open-inherent"]
        assert [link["last"] for link in c["links"]] == [False] * n + [True]
        assert c["links"][-1]["commit"] == new and c["links"][-1]["runs"] == []
        assert c["links"][-1]["added"] == f"the record of run {run}"
        assert c["links"][-2]["runs"][0]["run"] == run
        assert c["links"][-2]["runs"][0]["path"] == f"{rm.observation_prefix(work)}{run}.json"
        assert c["closed"] is False and c["head_is_on_it"] is True
        assert _tip(toy) == [] and rh.release_commit(toy) == work
        at = new
    text = _said(toy)
    assert "HEAD is on it, so its last link is open and stays open in this tree" in text
    assert f"{at[:12]} added the record of run {RUN_C}: open-inherent; the last link" in text


def test_the_report_is_made_from_git_and_writes_nothing(toy: Path):
    work, holder = _held(toy)
    assert _record(toy, _seen(holder))[0] == 0
    before = th._everything(toy)
    first = pc.chains(toy)
    assert json.loads(json.dumps(first)) == first == pc.chains(toy)
    _said(toy)
    assert pc.problems(toy) == []
    assert th._everything(toy) == before
    assert _git(toy, "for-each-ref", "refs/notes") == ""


def test_a_link_sent_with_a_later_one_and_never_run_is_open_earlier(toy: Path):
    work, holder = _held(toy)
    assert _record(toy, _seen(holder))[0] == 0
    second = _git(toy, "rev-parse", "HEAD")
    # The run at the holder is recorded twice over (two runs); none at `second`; then a
    # run at the commit after it.
    assert _record(toy, _seen(holder, RUN_B))[0] == 0
    third = _git(toy, "rev-parse", "HEAD")
    assert _record(toy, _seen(third, RUN_C))[0] == 0
    assert _words(toy, work) == ["recorded", "open-earlier", "recorded", "open-inherent"]
    c = _chain(toy, work)
    assert [r["run"] for r in c["links"][0]["runs"]] == [RUN_A, RUN_B]
    assert c["links"][1]["commit"] == second and c["links"][1]["last"] is False


# After the release: carriable, and closed -----------------------------------------------------


def test_work_after_a_holder_leaves_its_last_link_carriable_and_carrying_closes_it(toy: Path):
    work, holder = _held(toy)
    assert _record(toy, _seen(holder))[0] == 0
    last = _git(toy, "rev-parse", "HEAD")
    later = _commit(toy, {"a.txt": "later\n"})
    c = _chain(toy, work)
    assert c["head_is_on_it"] is False and c["closed"] is False
    assert [link["state"] for link in c["links"]] == ["recorded", "open-carriable"]
    assert f"the run at {last[:12]}, the last holder of {work[:12]}, is not recorded" in _said(toy)
    assert pc.chains(toy)["ref_is_a_holder"] is False and pc.chains(toy)["releases"] == later
    assert _record(toy, _seen(last, RUN_B), carried=True)[0] == 0
    c = _chain(toy, work)
    assert [link["state"] for link in c["links"]] == ["recorded", "recorded"]
    assert c["closed"] is True and pc.open_ends(pc.chains(toy)) == []
    assert f"chain of {work[:12]}: 2 link(s); closed" in _said(toy)
    # The next holder starts a chain of its own, open at its tip; the old one stays closed.
    assert th._make(toy)[0] == 0
    next_work, next_holder = rh.release_commit(toy), _git(toy, "rev-parse", "HEAD")
    assert _chain(toy, work)["closed"] is True
    assert _words(toy, next_work) == ["open-inherent"]
    assert [link["commit"] for _, link in pc.open_ends(pc.chains(toy))] == [next_holder]


def test_a_clone_cut_off_above_the_release_commit_says_so_and_reads_no_links(
    toy: Path, tmp_path: Path
):
    work, holder = _held(toy)
    assert _record(toy, _seen(holder))[0] == 0
    _commit(toy, {"a.txt": "one\n"})
    _commit(toy, {"a.txt": "two\n"})
    shallow = tmp_path / "shallow"
    _git(tmp_path, "clone", "-q", "--depth", "1", f"file://{toy}", str(shallow))
    c = _chain(shallow, work)
    assert c["history"] == "shallow" and c["links"] == [] and c["closed"] is None
    assert f"chain of {work[:12]}: not read, the commit is shallow" in _said(shallow)
    report = pc.chains(shallow)
    assert report["releases"] is None and report["ref_is_a_holder"] is None
    assert "release commit: not told" in _said(shallow) and pc.open_ends(report) == []


# The note -------------------------------------------------------------------------------------


def test_a_note_keeps_the_run_at_the_tip_and_changes_no_commit_tree_or_check(toy: Path):
    work, holder = _held(toy)
    assert _record(toy, _seen(holder))[0] == 0
    tip = _git(toy, "rev-parse", "HEAD")
    files = {k: v for k, v in th._everything(toy).items() if not k.startswith(".git/")}
    code, said = _note(toy, _seen(tip, RUN_B))
    assert code == 0, said
    assert f"HEAD is {tip[:12]} still" in said and pc.NOTES_REF in said
    # Nothing a release reads moved: the commit, the branch, the files, the checks.
    assert _git(toy, "rev-parse", "HEAD") == tip == _git(toy, "rev-parse", "main")
    assert _git(toy, "status", "--porcelain") == ""
    assert {k: v for k, v in th._everything(toy).items() if not k.startswith(".git/")} == files
    assert _tip(toy) == [] and ph.problems(toy) == [] and pc.problems(toy) == []
    assert rh.release_commit(toy) == work and rh.holder_problems(toy, work) == []
    assert rh.status(toy, say=lambda s: None) == 0 and _verify(toy)[0] == 0
    assert rm.content_digest(toy, tip, observed=work) == rm.content_digest(toy, work)
    # The note is the script's bytes, on the commit the run was of, tied to the tree's chain.
    blob = pc._note_blobs(toy)[tip]
    data = _git(toy, "cat-file", "blob", blob).encode() + b"\n"
    rec = pc.notes(toy)[tip]
    assert data == ph.dump(rec) and tuple(rec) == pc.NOTE_KEYS
    assert rec["schema"] == pc.NOTE_SCHEMA and rec["what"] == pc.NOTE_WHAT
    assert rec["release_commit"] == work and rec["holder"] == tip
    assert rec["observed"] == _seen(tip, RUN_B)
    first = (toy / f"{rm.observation_prefix(work)}{RUN_A}.json").read_bytes()
    assert rec["tree_tip"] == {"run": RUN_A, "sha256": ph._sha256(first)}
    assert said.endswith("nothing was sent") and ph._sha256(data) in said
    # The chain says `noted`, and that is not `recorded`: the chain is not closed.
    c = _chain(toy, work)
    assert [link["state"] for link in c["links"]] == ["recorded", "noted"]
    assert c["links"][-1]["note"] == {"run": RUN_B, "conclusion": "success"}
    assert c["links"][-1]["runs"] == [] and c["closed"] is False
    assert f"the run at {tip[:12]} is held by a note of this clone, not by the tree" in _said(toy)
    # A clone does not get it without asking for the ref.
    clone = toy.parent / "clone"
    _git(toy.parent, "clone", "-q", f"file://{toy}", str(clone))
    assert pc.notes(clone) == {} and _words(clone, work) == ["recorded", "open-inherent"]
    _git(clone, "fetch", "-q", "origin", f"{pc.NOTES_REF}:{pc.NOTES_REF}")
    assert pc.notes(clone) == {tip: rec} and pc.problems(clone) == []


def test_a_red_run_is_noted_as_it_was(toy: Path):
    work, holder = _held(toy)
    code, said = _note(toy, _seen(holder, RUN_A, tp.RED_RUN))
    assert code == 0 and "(failure)" in said
    assert _chain(toy, work)["links"][0]["note"] == {"run": RUN_A, "conclusion": "failure"}
    assert pc.notes(toy)[holder]["tree_tip"] is None


def test_what_note_refuses(toy: Path):
    def refused(seen: dict, *words: str) -> None:
        before = th._everything(toy)
        code, said = _note(toy, seen)
        assert code == 1 and "nothing written" in said, said
        for w in words:
            assert w in said, (w, said)
        assert th._everything(toy) == before

    old_work, old_holder = _held(toy)
    refused(_seen(old_work), "ordinary work")
    refused(_seen("1" * 40), "not HEAD or in its history")
    refused(_seen(old_holder) | {"repository": "someone/else"}, "someone/else")
    refused(_seen(old_holder) | {"workflow": ".github/workflows/other.yml"}, "other.yml")
    refused({"schema": "other"}, "not a record of schema")
    # A record that does not agree with itself: its counts are not its shares'.
    broken = _seen(old_holder)
    broken["totals"]["passed"] += 1
    refused(broken)
    # A run already in the tree needs no note, and a commit holds one note.
    assert _record(toy, _seen(old_holder))[0] == 0
    tip = _git(toy, "rev-parse", "HEAD")
    refused(_seen(old_holder), "recorded in the tree already")
    assert _note(toy, _seen(tip, RUN_B))[0] == 0
    refused(_seen(tip, RUN_C), "has a note already")
    assert pc.notes(toy)[tip]["observed"]["run"]["id"] == RUN_B
    # A side branch's commit is not in HEAD's history.
    _git(toy, "checkout", "-q", "-b", "side", old_work)
    side = _commit(toy, {"a.txt": "side\n"})
    _git(toy, "checkout", "-q", "main")
    refused(_seen(side), "not HEAD or in its history")


def test_a_note_changed_removed_forged_or_moved_is_named(toy: Path):
    work, holder = _held(toy)
    assert _note(toy, _seen(holder))[0] == 0
    assert pc.problems(toy) == []
    good = _git(toy, "rev-parse", pc.NOTES_REF)

    def with_note(at: str, text: str) -> list[str]:
        _git(toy, "update-ref", pc.NOTES_REF, good)
        _git(toy, "notes", "--ref", pc.NOTES_REF, "add", "-f", "-m", text, at)
        return pc.problems(toy)

    rec = pc.notes(toy)[holder]
    # Replaced by the same record with one word changed: the bytes and the history say so.
    edited = json.loads(json.dumps(rec))
    edited["observed"]["run"]["conclusion"] = "failure"
    why = with_note(holder, ph.dump(edited).decode())
    assert any("did `M`" in w for w in why), why
    # Not JSON, another schema, another key.
    assert any(f"note on {holder[:12]}" in w for w in with_note(holder, "green, trust me"))
    assert any("schema" in w for w in with_note(holder, json.dumps({"schema": "x"})))
    extra = ph.dump({**rec, "verdict": "released"}).decode()
    assert any("its keys are" in w for w in with_note(holder, extra))
    # The same record on another commit: the release commit holds no records.
    why = with_note(work, ph.dump(rec).decode())
    assert any(f"note on {work[:12]}: names holder" in w for w in why), why
    forged = ph.dump({**rec, "holder": work, "observed": _seen(work)}).decode()
    assert any("not a holder" in w for w in with_note(work, forged))
    # A lie about the tree's chain.
    lied = ph.dump({**rec, "tree_tip": {"run": 1, "sha256": "0" * 64}}).decode()
    assert any("`tree_tip`" in w for w in with_note(holder, lied))
    # Removed: the tree of notes is empty and the history of the ref names the removal.
    _git(toy, "update-ref", pc.NOTES_REF, good)
    _git(toy, "notes", "--ref", pc.NOTES_REF, "remove", holder)
    assert pc.notes(toy) == {} and any("did `D`" in w for w in pc.problems(toy))
    # None of this was a problem of the holder: the holder checks do not read notes.
    assert _tip(toy) == [] and ph.problems(toy) == [] and _verify(toy)[0] == 0
    _git(toy, "update-ref", pc.NOTES_REF, good)
    assert pc.problems(toy) == []


def test_a_noted_run_is_carried_into_the_tree_after_work_and_the_chain_is_closed(toy: Path):
    work, holder = _held(toy)
    assert _record(toy, _seen(holder))[0] == 0
    tip = _git(toy, "rev-parse", "HEAD")
    assert _note(toy, _seen(tip, RUN_B))[0] == 0
    said: list[str] = []
    # At the holder the note cannot be carried: the file would be ordinary work.
    assert pc.carry(toy, RUN_B, say=said.append) == 1
    assert _git(toy, "rev-parse", "HEAD") == tip and _tip(toy) == []
    assert pc.carry(toy, RUN_C, say=said.append) == 1 and "0 notes" in said[-1]
    later = _commit(toy, {"a.txt": "later\n"})
    assert _words(toy, work) == ["recorded", "noted"]
    assert f"`carry {RUN_B}` files it" in _said(toy)
    assert pc.carry(toy, RUN_B, say=said.append) == 0, said
    carried = _git(toy, "rev-parse", "HEAD")
    path = f"{rm.observation_prefix(work)}{RUN_B}.json"
    assert _git(toy, "diff", "--name-only", later, carried).splitlines() == [path]
    filed = json.loads((toy / path).read_text())
    assert filed["observed"] == pc.notes(toy)[tip]["observed"] and filed["holder"] == tip
    assert filed["sequence"] == 2 and filed["previous"]["run"] == RUN_A
    c = _chain(toy, work)
    assert [link["state"] for link in c["links"]] == ["recorded", "recorded"]
    assert c["closed"] is True and ph.problems(toy) == [] and pc.problems(toy) == []
    # The tree's record is held to the note while the clone has both.
    other = json.loads(json.dumps(filed))
    other["observed"]["run"]["conclusion"] = "failure"
    (toy / path).write_bytes(ph.dump(other))
    _commit(toy, {}, "edited by hand")
    assert any("is not the note's" in w for w in pc.problems(toy))


# The host -------------------------------------------------------------------------------------


def test_last_link_asks_the_host_for_each_unrecorded_last_link_and_writes_nothing(toy: Path):
    work, holder = _held(toy)
    asked: list[str] = []

    def host(rows: list[dict]):
        def get(url: str, token: str) -> dict:
            asked.append(url)
            return {"workflow_runs": rows}

        return get

    def row(run: int, at: str, conclusion: str | None = "success", **kw) -> dict:
        return {
            "id": run,
            "run_attempt": 1,
            "event": "push",
            "status": "completed" if conclusion else "in_progress",
            "conclusion": conclusion,
            "run_started_at": "2026-01-01T00:00:00Z",
            "head_sha": at,
            "path": ph.WORKFLOW,
        } | kw

    def ask(rows: list[dict]) -> tuple[int, str]:
        said: list[str] = []
        before = th._everything(toy)
        code = pc.last_link(toy, "", say=said.append, get=host(rows))
        assert th._everything(toy) == before
        return code, "\n".join(said)

    code, said = ask([row(RUN_A, holder)])
    assert code == 0 and f"run {RUN_A}, attempt 1, push: completed, success" in said
    assert f"head_sha={holder}" in asked[-1] and "written nowhere" in said
    # No run, a red run, a run still going, two runs: each is said and none is a pass.
    assert ask([])[0] == 1
    assert ask([row(RUN_A, holder, "failure")])[0] == 1
    assert ask([row(RUN_A, holder, None)])[0] == 1
    assert ask([row(RUN_A, holder), row(RUN_B, holder)])[0] == 1
    # A run of another workflow or another commit is not counted.
    code, said = ask([row(RUN_A, holder, path=".github/workflows/x.yml"), row(RUN_B, work)])
    assert code == 1 and "0 run(s) on the host" in said
    # No run and runs of two branches are said in words, and neither is a pass (D257).
    assert "no run to record" in ask([])[1]
    assert "no run to record" not in ask([row(RUN_A, holder)])[1]
    one = ask([row(RUN_A, holder, head_branch="main")])[1]
    assert "of the branch main" in one and "branches" not in one
    code, said = ask(
        [row(RUN_A, holder, head_branch="main"), row(RUN_B, holder, None, head_branch="next")]
    )
    assert code == 1 and "the runs are of 2 branches (main, next)" in said
    code, said = ask(
        [row(RUN_A, holder, head_branch="main"), row(RUN_B, holder, head_branch="next")]
    )
    assert code == 1 and "does not say there was no other" in said
    # With the last link carried there is nothing to ask.
    _commit(toy, {"a.txt": "later\n"})
    assert _record(toy, _seen(holder), carried=True)[0] == 0
    n = len(asked)
    code, said = ask([])
    assert code == 0 and "every chain's last link is recorded" in said and len(asked) == n


# This repository --------------------------------------------------------------------------


# The two errors a history that cannot be read is said with: release_holder's, and
# release_bundle's for a call of git that failed. Named from the modules that define them.
UNREADABLE = (rh.HolderError, rb.BundleError)


def _chains_or_skip(repo: Path) -> dict:
    """The chains of a repository, or a skip where its history cannot be read."""
    try:
        return pc.chains(repo)
    except UNREADABLE as e:
        pytest.skip(f"the history is cut off: {e}")


@pytest.mark.parametrize("error", UNREADABLE, ids=lambda e: e.__name__)
def test_a_history_that_cannot_be_read_is_a_skip_and_no_other_error_is(
    error: type[Exception], monkeypatch
):
    def cannot(repo: Path, ref: str = "HEAD") -> dict:
        raise error("git cat-file: bad tree object")

    monkeypatch.setattr(pc, "chains", cannot)
    with pytest.raises(pytest.skip.Exception, match="the history is cut off: git cat-file"):
        _chains_or_skip(ROOT)

    # Anything else is a failure of the test, not a skip.
    def broken(repo: Path, ref: str = "HEAD") -> dict:
        raise KeyError("chains")

    monkeypatch.setattr(pc, "chains", broken)
    try:
        _chains_or_skip(ROOT)
    except KeyError:
        pass
    except pytest.skip.Exception:  # a skip here would itself be skipped, so it is failed
        pytest.fail("an error that is not of the history was made a skip")
    else:
        pytest.fail("the error was lost")


def test_a_clone_whose_objects_are_gone_is_a_skip_with_gits_own_words(toy: Path, tmp_path: Path):
    """What happened at D248: the store a clone borrowed its objects from lost them."""
    work, holder = _held(toy)
    lent = tmp_path / "lent"
    _git(tmp_path, "clone", "-q", "--shared", str(toy), str(lent))
    assert _chains_or_skip(lent) == _chains_or_skip(toy)
    assert _chains_or_skip(lent)["releases"] == work
    # A tree of the tip is gone: the commit is still named and read, its files are not.
    tree = _git(toy, "rev-parse", f"{holder}^{{tree}}")
    (toy / ".git" / "objects" / tree[:2] / tree[2:]).unlink()
    for repo in (toy, lent):
        with pytest.raises(rb.BundleError):
            pc.chains(repo)
        with pytest.raises(pytest.skip.Exception, match="the history is cut off: git "):
            _chains_or_skip(repo)
    # The store is gone whole: in the clone the tip is not even a commit.
    shutil.rmtree(toy / ".git" / "objects")
    with pytest.raises(UNREADABLE):
        pc.chains(lent)
    with pytest.raises(pytest.skip.Exception, match="the history is cut off"):
        _chains_or_skip(lent)


def test_every_error_an_except_of_this_file_names_is_there_to_be_caught():
    """An `except` names its errors only when one is raised: a name that is not there
    (`th.rb.BundleError`, when tests/test_release_holder.py has no `rb`) is an
    AttributeError in place of the skip, and no passing run reads it."""
    import ast

    here = sys.modules[__name__]
    seen = 0
    for node in ast.walk(ast.parse(Path(__file__).read_text())):
        if not isinstance(node, ast.ExceptHandler) or node.type is None:
            continue
        names = node.type.elts if isinstance(node.type, ast.Tuple) else [node.type]
        for name in names:
            got = eval(compile(ast.Expression(name), __file__, "eval"), vars(here))  # noqa: S307
            errors = got if isinstance(got, tuple) else (got,)
            assert errors and all(
                isinstance(e, type) and issubclass(e, BaseException) for e in errors
            ), ast.unparse(name)
            seen += 1
    assert seen >= 1
    # And the two this file means are the ones the scripts raise, not copies of them.
    assert UNREADABLE == (rh.HolderError, rb.BundleError)
    assert rb.BundleError is pc.rb.BundleError is rh.rb.BundleError


def test_this_repository_has_no_closed_chain_that_head_is_on():
    if not (ROOT / ".git").exists():
        pytest.skip("not a git checkout")
    report = _chains_or_skip(ROOT)
    for c in report["chains"]:
        for link in c["links"]:
            assert link["state"] in pc.STATES
        if c["head_is_on_it"] and c["history"] == "ancestor":
            assert c["closed"] is False
            assert c["links"] == [] or c["links"][-1]["state"] in ("open-inherent", "noted")
        if c["closed"]:
            assert not c["head_is_on_it"]


def test_the_rule_is_in_the_documents_and_the_makefile():
    make = (ROOT / "Makefile").read_text()
    phony = next(ln for ln in make.splitlines() if ln.startswith(".PHONY:"))
    for target, command in (
        ("post-holder-chain", "scripts/post_holder_chain.py chain"),
        ("post-holder-last-link", "scripts/post_holder_chain.py last-link"),
        ("post-holder-note", "scripts/post_holder_chain.py note $(RUN)"),
        ("post-holder-carry", "scripts/post_holder_chain.py carry $(RUN)"),
        ("post-holder-notes-check", "scripts/post_holder_chain.py check"),
    ):
        assert f"\n{target}:" in make and command in make and f" {target} " in f"{phony} "
    release = (ROOT / "docs" / "RELEASE.md").read_text()
    assert "### The last link (D217)" in release
    for word in pc.STATES:
        assert f"`{word}`" in release
    assert pc.NOTES_REF in release
    decisions = (ROOT / "docs" / "DECISIONS.md").read_text()
    assert f"**{pc.DECISION}. " in decisions and pc.DECISION in pc.NOTE_WHAT
    # No target of the notes is part of validate: a holder is not made by a ref outside it.
    validate = next(ln for ln in make.splitlines() if ln.startswith("validate:"))
    assert "post-holder" not in validate
