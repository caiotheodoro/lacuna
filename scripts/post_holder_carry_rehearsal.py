#!/usr/bin/env python3
"""The carry of a noted run, walked in a clone made for it and thrown away, before the
real one is made.

  uv run python scripts/post_holder_carry_rehearsal.py RUN --file FILE
                                                               # FILE is what
                                                               # post_holder_notes.py export
                                                               # wrote, beside the report
  ... --file FILE --file-sha256 HEX --note-sha256 HEX          # the two hashes the report
                                                               # of the release names
  ... --json                                                   # one JSON object on standard
                                                               # output
  ... --keep DIR                                               # leave the clone at DIR

Reads no network, sends nothing, and writes nothing in this clone: no commit, no note,
no ref, no file of the working copy. Everything is done in a clone of HEAD in a
temporary folder, with the functions `make post-holder-notes-import` and `make
post-holder-carry` call (scripts/post_holder_notes.py, scripts/post_holder_chain.py,
scripts/post_holder_record.py), not with copies of them.

What it is for (docs/DECISIONS.md D249). The run at a tip that is a holder is kept as a
git note and exported to a file beside the report of the release (D217, D231). The next
wave's first step is `make post-holder-carry RUN=...`, which makes a commit on a branch:
one file, never changed or removed afterwards (D215). A carry made from a wrong file, in
a wrong place of the history or twice is in the history for good. This script answers,
before that commit exists, the questions the carry will be held to:

- the file is the bytes `export` writes, its SHA-256 and the SHA-256 of the note in it
  are the ones the report names (when given), and the note is of the run asked for;
- the note checks in this clone: its commit is here, is a holder of the release commit
  it names, and `tree_tip` is the last record of that release's folder in the holder's
  own tree;
- the last link: the note's commit is the last link of that release's chain in HEAD's
  history, no record of a run at it is in HEAD's tree, and the folder has not grown
  since the holder, so the record carried is the next of its sequence and names the
  holder's last record as the one before it;
- in the clone: without the note the carry is refused; the file is attached and the note
  is the file's note byte for byte; while HEAD is a holder the carry is refused and
  nothing is written; with a commit of work on top (HEAD itself if it is one, else a
  commit made in the clone and named as such) the carry makes one commit that adds one
  file; `post-holder-check` and `post-holder-notes-check` pass there; the chain is
  closed; the record's `observed` is the note's; a second carry is refused;
- this clone is, after all that, what it was: HEAD, the status and every ref.

It prints the path the record will have, the SHA-256 and byte cost of its bytes, the
ordering, and whether they fit `MAX_TREE_BYTES` in this checkout. The first two are a
function of the note and of the folder in HEAD's tree, so the real carry can be held to
them; the cap verdict is arithmetic at the rehearsal HEAD, prices no future work bytes,
and is rerun after that work and at integration HEAD. The id of the
real commit is not foretold: it depends on its parent and its time. Exit 3 is the cap
refusal: rehearsed or not, integration does not carry while the record does not fit.

What it does not show. That the note is what the host held: a note forged whole in the
script's bytes passes every check here (D201, D217); `make post-holder-live` after the
carry, while the host keeps the run, is the only reading that says otherwise. That the
real carry will be made at the commit rehearsed: a commit added after the rehearsal is a
new HEAD, and the rehearsal is of the HEAD it names. Changes of the working copy that
are not committed are not in the clone; the real carry refuses a working copy that is
not HEAD in any case. What `make validate` says of the tree with the record in it.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ci_runs as ci  # noqa: E402
import hygiene  # noqa: E402
import post_holder_chain as pc  # noqa: E402
import post_holder_notes as pn  # noqa: E402
import post_holder_record as ph  # noqa: E402
import release_bundle as rb  # noqa: E402
import release_holder as rh  # noqa: E402
import release_manifest as rm  # noqa: E402

DECISION = "D249"
SCHEMA = "lacuna-post-holder-carry-rehearsal/1"
BRANCH = "rehearsal-of-a-carry"
WORK_FILE = "REHEARSAL-ONLY-NOT-A-COMMIT-OF-THE-PROJECT.txt"
ORDER = [
    "owner tree-cap/removal path first when cap_blocked",
    "ordinary work after the holder; reprice the record in that tree before carrying",
    "import the export; never commit it",
    "carry once: one commit adds exactly the record path",
    "post-holder checks; older open links stay owed",
]
WHAT = (
    "A rehearsal of `make post-holder-carry` for one noted run, made by "
    "scripts/post_holder_carry_rehearsal.py (docs/DECISIONS.md D249) in a clone of `head` "
    "that was thrown away. `steps` are the checks in order, each with whether it held; "
    "`record` is the path the carried record will have and the SHA-256 of its bytes, which "
    "the note and the folder in the tree of `head` fix; `work_commit` says whether the "
    "commit of work under the carry was `head` itself or one made in the clone because "
    "`head` is a holder. `ordering` is the carry order and `tree_cap` the byte price at "
    "the rehearsal HEAD, with future work bytes explicitly unpriced. Written to standard "
    "output only. It says the carry can be made and "
    "what it will write; it does not say the note is what the host held."
)


class RehearsalError(Exception):
    pass


def _refs(repo: Path) -> str:
    return rh._git(repo, "for-each-ref", "--format=%(objectname) %(refname)")


def _state(repo: Path) -> tuple[str, str, str]:
    return (
        rh.head_of(repo),
        rh._git(repo, "status", "--porcelain=v1", "--untracked-files=all"),
        _refs(repo),
    )


def _quiet(fn: Callable[..., int], *args: object, **kw: object) -> tuple[int, list[str]]:
    said: list[str] = []
    return fn(*args, say=said.append, **kw), said


def _clone(repo: Path, head: str, into: Path) -> None:
    """A clone of `head` alone on a branch of its own: no note, no other ref's work."""
    r = subprocess.run(
        ["git", "clone", "-q", "--no-tags", "--no-checkout", str(repo), str(into)],
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        raise RehearsalError(f"git clone: {r.stderr.strip()}")
    if not rm._has_commit(into, head):
        # HEAD is detached, or on a branch `clone` did not bring: fetch the commit itself.
        rh._git(into, "fetch", "-q", "--no-tags", str(repo), head)
    rh._git(into, "checkout", "-q", "-b", BRANCH, head)
    for key, default in (("user.name", "rehearsal"), ("user.email", "rehearsal@example.invalid")):
        rh._git(into, "config", key, rh._try_git(repo, "config", key) or default)


def tree_cap(repo: Path, cost: int) -> dict:
    """The tree byte price of one foretold record in this checkout."""
    visible = hygiene.visible_tree_bytes(repo)
    after = hygiene.MAX_TREE_BYTES - visible - cost
    return {
        "visible_bytes": visible,
        "limit_bytes": hygiene.MAX_TREE_BYTES,
        "record_bytes": cost,
        "headroom_after_record_bytes": after,
        "verdict": "fits_at_rehearsal_head" if after >= 0 else "cap_blocked",
        "future_work_bytes_priced": False,
        "meaning": (
            "arithmetic at the rehearsal HEAD only; a nonnegative result is not a "
            "verdict after the ordinary work that a holder still requires"
        ),
    }


def rehearse(
    repo: Path,
    run_id: int,
    source: Path,
    *,
    file_sha256: str | None = None,
    note_sha256: str | None = None,
    keep: Path | None = None,
) -> dict:
    """Every step of the rehearsal, in order. `ok` only if each held."""
    steps: list[dict] = []

    def step(name: str, ok: bool, said: str) -> bool:
        steps.append({"step": name, "ok": bool(ok), "said": said})
        return bool(ok)

    head = rh.head_of(repo)
    before = _state(repo)
    out: dict = {
        "schema": SCHEMA,
        "what": WHAT,
        "run": run_id,
        "head": head,
        "head_is_a_holder": None,
        "file_sha256": None,
        "note_sha256": None,
        "note_commit": None,
        "release_commit": None,
        "work_commit": None,
        "record": None,
        "message": None,
        "tree_cap": None,
        "ordering": ORDER,
        "still_owed": [],
        "steps": steps,
        "ok": False,
    }

    def done() -> dict:
        step(
            "this clone is what it was: HEAD, the status and every ref",
            _state(repo) == before,
            f"HEAD {rh.head_of(repo)[:12]}",
        )
        out["ok"] = all(s["ok"] for s in steps)
        return out

    # The file ------------------------------------------------------------------------------
    if pn._inside(repo, source):
        step("the exported file is outside the working copy", False, str(source))
        return done()
    try:
        data = source.read_bytes()
    except OSError as e:
        step("the file is read", False, str(e))
        return done()
    out["file_sha256"] = ph._sha256(data)
    if file_sha256 is not None:
        step(
            "the file's SHA-256 is the one given",
            out["file_sha256"] == file_sha256.lower(),
            f"{out['file_sha256']}, given {file_sha256.lower()}",
        )
    rec, why = pn.export_problems(repo, data)
    if not step(
        "the file is an export in the script's bytes and its note checks in this clone",
        not why,
        "; ".join(why) or "it is",
    ):
        return done()
    assert rec is not None
    note, at = rec["note"], rec["commit"]
    body = ph.dump(note)
    of = note["release_commit"]
    out |= {"note_sha256": ph._sha256(body), "note_commit": at, "release_commit": of}
    if note_sha256 is not None:
        step(
            "the note's SHA-256 is the one given",
            out["note_sha256"] == note_sha256.lower(),
            f"{out['note_sha256']}, given {note_sha256.lower()}",
        )
    seen = note["observed"]
    if not step(
        "the note is of the run asked for",
        seen["run"]["id"] == run_id,
        f"the note is of run {seen['run']['id']} ({seen['run'].get('conclusion')})",
    ):
        return done()

    # The last link, in this clone, from git alone ------------------------------------------
    is_holder = rh.release_commit(repo) != head
    out["head_is_a_holder"] = is_holder
    if not step(
        "the note's commit is HEAD or in its history",
        at == head or ph._is_ancestor(repo, at, head),
        f"{at[:12]} against HEAD {head[:12]}",
    ):
        return done()
    bad = ph.problems(repo)
    if not step(
        "the observations in HEAD's tree check (post-holder-check)", not bad, "; ".join(bad) or "ok"
    ):
        return done()
    chain = pc.chain_of(repo, head, of, {})
    last = [link["commit"] for link in chain["links"] if link["last"]]
    step(
        "the note's commit is the last link of its release commit's chain",
        last == [at],
        f"last link(s) of the chain of {of[:12]}: {', '.join(c[:12] for c in last) or 'none'}",
    )
    folder = ph.read_folder(repo, head, of)
    step(
        "no record of the run is in HEAD's tree",
        run_id not in folder,
        "none" if run_id not in folder else "a record of it is there: it needs no carry",
    )
    at_link = [r for r in ph.in_order(folder) if folder[r][0].get("holder") == at]
    step(
        "no record of any run at the note's commit is in HEAD's tree",
        not at_link,
        "none" if not at_link else f"run(s) {at_link} are recorded at it",
    )
    tip = pc.tree_tip(repo, head, of)
    step(
        "the folder has not grown since the holder: the note's `tree_tip` is its last record",
        tip == note["tree_tip"],
        f"in HEAD's tree {tip}, in the note {note['tree_tip']}",
    )
    if not all(s["ok"] for s in steps):
        return done()

    # The clone -----------------------------------------------------------------------------
    tmp = Path(tempfile.mkdtemp(prefix="lacuna-carry-rehearsal-"))
    clone = tmp / "clone" if keep is None else keep
    try:
        _clone(repo, head, clone)
        step(
            "the clone is HEAD on a branch of its own, with no note",
            rh.head_of(clone) == head and not pc._note_blobs(clone),
            f"HEAD {rh.head_of(clone)[:12]}, {len(pc._note_blobs(clone))} note(s)",
        )
        code, said = _quiet(pc.carry, clone, run_id)
        step(
            "without the note the carry is refused",
            code != 0 and rh.head_of(clone) == head,
            " ".join(said),
        )
        code, said = _quiet(pn.import_, clone, source)
        blobs = pc._note_blobs(clone)
        attached = rb._git(clone, "cat-file", "blob", blobs[at]) if at in blobs else b""
        if not step(
            "the file is attached and the note is the file's note byte for byte",
            code == 0 and attached == body and rh.head_of(clone) == head,
            " ".join(said),
        ):
            return done()
        if is_holder:
            code, said = _quiet(pc.carry, clone, run_id)
            step(
                "while HEAD is a holder the carry is refused and nothing is written",
                code != 0
                and rh.head_of(clone) == head
                and not rh._git(clone, "status", "--porcelain=v1", "--untracked-files=all"),
                " ".join(said),
            )
            (clone / WORK_FILE).write_text(
                "Made by scripts/post_holder_carry_rehearsal.py in a clone it throws away.\n"
            )
            rh._git(clone, "add", "--", WORK_FILE)
            rh._git(clone, "commit", "-q", "-m", "rehearsal only: a commit of work, in no branch")
            out["work_commit"] = "made in the clone: HEAD is a holder"
        else:
            out["work_commit"] = "HEAD"
        work = rh.head_of(clone)
        step(
            "the commit under the carry is a commit of work, not a holder",
            rh.release_commit(clone) == work,
            out["work_commit"],
        )
        due = [
            o
            for o in pn.status(clone)["owed"]
            if o["holder"] == at and o["noted_run"] == run_id and o["due"]
        ]
        step("`status` lists the run as due there", len(due) == 1, f"{len(due)} such line(s)")
        path, want = ph.new_record(clone, seen, of)
        code, said = _quiet(pc.carry, clone, run_id)
        if not step("the carry is made", code == 0, " ".join(said)):
            return done()
        made = rh.head_of(clone)
        names = rh._git(clone, "diff", "--name-status", "--no-renames", work, made).splitlines()
        step(
            "it is one commit on top of the commit of work, and adds one file",
            rh.parents(clone, made) == [work] and names == [f"A\t{path}"],
            "; ".join(names),
        )
        written = rb._git(clone, "cat-file", "blob", f"{made}:{path}")
        filed = json.loads(written)
        step(
            "the record is the next of its folder's sequence and names the one before it",
            written == ph.dump(want)
            and filed["sequence"] == len(folder) + 1
            and filed["previous"] == note["tree_tip"]
            and filed["holder"] == at
            and filed["release_commit"] == of,
            f"sequence {filed['sequence']}, previous {filed['previous']}",
        )
        step(
            "the record's `observed` is the note's",
            filed["observed"] == seen,
            "equal" if filed["observed"] == seen else "not equal",
        )
        bad = ph.problems(clone)
        step("post-holder-check passes there", not bad, "; ".join(bad) or "ok")
        bad = pc.problems(clone)
        step("post-holder-notes-check passes there", not bad, "; ".join(bad) or "ok")
        after = pc.chain_of(clone, made, of)
        link = [n for n in after["links"] if n["commit"] == at]
        step(
            "the chain of the release commit is closed and the link is `recorded`",
            after["closed"] is True and [n["state"] for n in link] == ["recorded"],
            f"closed: {after['closed']}; the link: {[n['state'] for n in link]}",
        )
        owed = pn.status(clone)["owed"]
        step(
            "`status` no longer lists the run",
            not [o for o in owed if o["holder"] == at],
            f"{len(owed)} other line(s) owed",
        )
        out["still_owed"] = [
            {k: o[k] for k in ("release_commit", "holder", "state", "noted_run", "due")}
            for o in owed
        ]
        code, said = _quiet(pc.carry, clone, run_id)
        step(
            "a second carry is refused",
            code != 0 and rh.head_of(clone) == made,
            " ".join(said),
        )
        out["record"] = {"path": path, "sha256": ph._sha256(written), "bytes": len(written)}
        out["tree_cap"] = tree_cap(repo, len(written))
        out["message"] = rh._git(clone, "log", "-1", "--format=%s", made)
    except (
        RehearsalError,
        pn.NotesError,
        pc.ChainError,
        ph.ObservationError,
        rh.HolderError,
        rb.BundleError,
        rm.ManifestError,
        OSError,
        subprocess.SubprocessError,
    ) as e:
        step("the rehearsal ran to its end", False, str(e))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)  # the clone is under it unless it is kept
        if keep is not None:
            out["kept"] = str(keep)
    return done()


def say_report(report: dict, say: Callable[[str], None] = print) -> None:
    say(
        f"rehearsal of the carry of run {report['run']} at HEAD {report['head']}"
        + (" (a holder)" if report["head_is_a_holder"] else "")
    )
    if report["file_sha256"]:
        say(f"SHA-256 of the file {report['file_sha256']}")
    if report["note_sha256"]:
        say(
            f"SHA-256 of the note {report['note_sha256']}, on {report['note_commit'][:12]}, a "
            f"holder of {report['release_commit'][:12]}"
        )
    for n, s in enumerate(report["steps"], 1):
        say(f"  {n:2}. {'ok    ' if s['ok'] else 'FAILED'} {s['step']}: {s['said']}")
    if report["work_commit"] and report["work_commit"] != "HEAD":
        say(
            "HEAD is a holder, so the real carry is refused here: it is made after the next "
            "commit of work. The commit of work under the rehearsed carry was made in the clone"
        )
    if report["record"]:
        r = report["record"]
        say(f"the carry will write {r['path']}, {r['bytes']} bytes, SHA-256 {r['sha256']}")
        say(f"in a commit with the subject: {report['message']}")
    if report["tree_cap"]:
        c = report["tree_cap"]
        say(
            f"tree cap: {c['verdict']}; headroom after the record "
            f"{c['headroom_after_record_bytes']} bytes"
        )
    for o in report["still_owed"]:
        say(
            f"owed after the carry all the same: the run at {o['holder'][:12]}, the last holder "
            f"of {o['release_commit'][:12]} ({o['state']}); no carry of run {report['run']} "
            "pays it"
        )
    say(
        "POST-HOLDER CARRY REHEARSAL: "
        + ("PASS" if report["ok"] else "FAIL")
        + "; nothing was written in this clone and nothing was sent"
    )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    p.add_argument("run", type=int, help="the run's id on GitHub")
    p.add_argument("--file", type=Path, required=True, help="a file `export` wrote")
    p.add_argument("--file-sha256", help="the SHA-256 of the file the report names")
    p.add_argument("--note-sha256", help="the SHA-256 of the note the report names")
    p.add_argument("--keep", type=Path, help="leave the clone at this path, outside the tree")
    p.add_argument("--json", action="store_true", help="one JSON object on standard output")
    a = p.parse_args(argv)
    try:
        if a.keep is not None and (a.keep.exists() or pn._inside(ROOT, a.keep)):
            print(
                f"post-holder-carry-rehearsal: refused: {a.keep} exists or is inside the "
                "working copy",
                file=sys.stderr,
            )
            return 1
        report = rehearse(
            ROOT,
            a.run,
            a.file,
            file_sha256=a.file_sha256,
            note_sha256=a.note_sha256,
            keep=a.keep,
        )
    except (rh.HolderError, rb.BundleError, rm.ManifestError, OSError) as e:
        print(f"post-holder-carry-rehearsal: {e}", file=sys.stderr)
        return 1
    if a.json:
        print(ci.dump(report), end="")
    else:
        say_report(report)
    if not report["ok"]:
        return 1
    return 3 if (report.get("tree_cap") or {}).get("verdict") == "cap_blocked" else 0


if __name__ == "__main__":
    sys.exit(main())
