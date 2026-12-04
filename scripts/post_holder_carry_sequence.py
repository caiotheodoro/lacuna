#!/usr/bin/env python3
"""Several carries of noted runs, owed at once, walked together in clones made for it and
thrown away, before the real ones are made.

  uv run python scripts/post_holder_carry_sequence.py \\
      --carry RUN:FILE[:FILE_SHA256[:NOTE_SHA256]] \\
      --carry RUN:FILE[:FILE_SHA256[:NOTE_SHA256]] ...    # in the order they will be made
  ... --json                                             # one JSON object on standard output
  ... --keep DIR                                         # leave the clone of the order given

Reads no network, sends nothing, and writes nothing in this clone: no commit, no note,
no ref, no file of the working copy. `scripts/post_holder_carry_rehearsal.py` (D249)
rehearses one carry and is what this script calls first, once per run. It then does what
that rehearsal cannot: makes the carries one after another in one clone, with the
functions `make post-holder-notes-import` and `make post-holder-carry` call.

What it is for (docs/DECISIONS.md D264). A wave that makes two holders ends with two last
links whose runs are in no tree: the run at the commit of records on top of the first
holder, if that commit was sent alone, and the run at the tip. Both are kept as notes and
exported beside the report (D217, D231), and the next wave owes both carries. Each
rehearsed alone says what its own commit writes on top of HEAD. It does not say that the
second can be made on top of the first, that the record of each is the same bytes
whichever is made first, or what is still owed after both. This script answers those,
before either commit exists:

- each carry alone passes the rehearsal of D249, with the hashes the report names;
- no run and no noted commit is given twice, and the carries are given oldest holder
  first: the note's commit of each is in the history of the next one's. That order is this
  command's own, so that the commits of the carries read in the order of the runs; no rule
  of the record asks for it, and the other orders are walked too to show what they write;
- in one clone of HEAD, for the order given and for every other order (the reverse alone
  when there are more than three): every file is attached; while HEAD is a holder every
  carry is refused; on a commit of work (HEAD itself if it is one, else one made in the
  clone) each carry in turn is one commit on top of the commit before it and adds one
  file, whose bytes are the ones the rehearsal alone foretold; `post-holder-check` passes
  after each; after the last, `post-holder-notes-check` passes, every chain carried is
  closed, `status` lists none of the runs, and a second carry of each is refused;
- the tree after the last carry is the same tree in every order walked;
- this clone is, after all that, what it was: HEAD, the status and every ref.

It prints, for each run, the path and the SHA-256 of the record, and what is owed after
all the carries all the same.

What it does not show. Everything `scripts/post_holder_carry_rehearsal.py` says it does
not show: that a note is what the host held, that the real carries will be made at the
commit rehearsed, what `make validate` says of the tree with the records in it. The ids
of the real commits. That nothing else of the tree moves with the records: a generated
page or record that reads the folder of observations is made again by its own command,
and this script runs none of them.
"""

from __future__ import annotations

import argparse
import itertools
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ci_runs as ci  # noqa: E402
import post_holder_carry_rehearsal as cr  # noqa: E402
import post_holder_chain as pc  # noqa: E402
import post_holder_notes as pn  # noqa: E402
import post_holder_record as ph  # noqa: E402
import release_bundle as rb  # noqa: E402
import release_holder as rh  # noqa: E402
import release_manifest as rm  # noqa: E402

DECISION = "D264"
SCHEMA = "lacuna-post-holder-carry-sequence/1"
ALL_ORDERS_UP_TO = 3
WHAT = (
    "A rehearsal of several `make post-holder-carry` made one after another, by "
    "scripts/post_holder_carry_sequence.py (docs/DECISIONS.md D264) in clones of `head` that "
    "were thrown away. `carries` are the runs in the order given, each with the hashes of "
    "its file and note, the commit its note is on, whether its rehearsal alone (D249) "
    "passed, and the path and SHA-256 of the record its carry will write; `orders` are the "
    "orders walked in one clone each, with the tree after the last carry; `steps` are the "
    "checks in order, each with whether it held; `still_owed` is what `status` lists after "
    "every carry of the order given. Written to standard output only. It says the carries "
    "can be made one after another and what each will write; it does not say a note is what "
    "the host held."
)


class SequenceError(Exception):
    pass


def parse_carry(text: str) -> dict:
    """RUN:FILE[:FILE_SHA256[:NOTE_SHA256]] as one carry asked for."""
    parts = text.split(":")
    if not 2 <= len(parts) <= 4 or not parts[0].isdigit() or not parts[1]:
        raise SequenceError(f"`{text}` is not RUN:FILE[:FILE_SHA256[:NOTE_SHA256]]")
    for h in parts[2:]:
        if len(h) != 64 or any(c not in "0123456789abcdefABCDEF" for c in h):
            raise SequenceError(f"`{h}` in `{text}` is not the 64 characters of a SHA-256")
    return {
        "run": int(parts[0]),
        "file": Path(parts[1]),
        "file_sha256": parts[2].lower() if len(parts) > 2 else None,
        "note_sha256": parts[3].lower() if len(parts) > 3 else None,
    }


def _orders(n: int) -> list[tuple[int, ...]]:
    """The order given first, then every other one; the reverse alone past three."""
    given = tuple(range(n))
    if n <= ALL_ORDERS_UP_TO:
        return list(itertools.permutations(given))
    return [given, given[::-1]]


def _walk(
    repo: Path,
    head: str,
    is_holder: bool,
    carries: list[dict],
    order: tuple[int, ...],
    clone: Path,
    step: Callable[[str, bool, str], bool],
) -> dict | None:
    """The carries of `order` made one after another in `clone`. None if one could not be."""
    runs = [carries[i]["run"] for i in order]
    name = "the order " + ", ".join(str(r) for r in runs)
    cr._clone(repo, head, clone)
    if not step(
        f"{name}: the clone is HEAD on a branch of its own, with no note",
        rh.head_of(clone) == head and not pc._note_blobs(clone),
        f"HEAD {rh.head_of(clone)[:12]}, {len(pc._note_blobs(clone))} note(s)",
    ):
        return None
    said_all: list[str] = []
    codes = []
    for i in order:
        code, said = cr._quiet(pn.import_, clone, carries[i]["file"])
        codes.append(code)
        said_all += said[:1]
    blobs = pc._note_blobs(clone)
    if not step(
        f"{name}: every file is attached, one note a commit, and HEAD is unchanged",
        codes == [0] * len(order)
        and sorted(blobs) == sorted(c["note_commit"] for c in carries)
        and rh.head_of(clone) == head,
        "; ".join(said_all),
    ):
        return None
    bad = pc.problems(clone)
    step(f"{name}: post-holder-notes-check passes with every note", not bad, "; ".join(bad) or "ok")
    if is_holder:
        refused = [cr._quiet(pc.carry, clone, r)[0] != 0 for r in runs]
        step(
            f"{name}: while HEAD is a holder every carry is refused and nothing is written",
            all(refused)
            and rh.head_of(clone) == head
            and not rh._git(clone, "status", "--porcelain=v1", "--untracked-files=all"),
            f"{sum(refused)} of {len(runs)} refused",
        )
        (clone / cr.WORK_FILE).write_text(
            "Made by scripts/post_holder_carry_sequence.py in a clone it throws away.\n"
        )
        rh._git(clone, "add", "--", cr.WORK_FILE)
        rh._git(clone, "commit", "-q", "-m", "rehearsal only: a commit of work, in no branch")
    work = rh.head_of(clone)
    if not step(
        f"{name}: the commit under the carries is a commit of work, not a holder",
        rh.release_commit(clone) == work,
        "HEAD" if work == head else "made in the clone: HEAD is a holder",
    ):
        return None
    due = {
        o["noted_run"] for o in pn.status(clone)["owed"] if o["due"] and o["noted_run"] is not None
    }
    step(
        f"{name}: `status` lists every run as due there",
        set(runs) <= due,
        f"due: {sorted(due)}",
    )
    under = work
    made: list[dict] = []
    for i in order:
        c = carries[i]
        run, want = c["run"], c["record"]
        code, said = cr._quiet(pc.carry, clone, run)
        if not step(f"{name}: the carry of run {run} is made", code == 0, " ".join(said)):
            return None
        at = rh.head_of(clone)
        names = rh._git(clone, "diff", "--name-status", "--no-renames", under, at).splitlines()
        step(
            f"{name}: run {run} is one commit on top of the commit before it and adds one file",
            rh.parents(clone, at) == [under] and names == [f"A\t{want['path']}"],
            "; ".join(names),
        )
        written = rb._git(clone, "cat-file", "blob", f"{at}:{want['path']}")
        step(
            f"{name}: the record of run {run} is the bytes its rehearsal alone foretold",
            ph._sha256(written) == want["sha256"] and len(written) == want["bytes"],
            f"SHA-256 {ph._sha256(written)}, foretold {want['sha256']}",
        )
        subject = rh._git(clone, "log", "-1", "--format=%s", at)
        step(
            f"{name}: the commit of run {run} has the subject its rehearsal alone foretold",
            subject == c["message"],
            subject,
        )
        bad = ph.problems(clone)
        step(
            f"{name}: post-holder-check passes after the carry of run {run}",
            not bad,
            "; ".join(bad) or "ok",
        )
        made.append({"run": run, "position": len(made) + 1})
        under = at
    bad = pc.problems(clone)
    step(f"{name}: post-holder-notes-check passes after the last", not bad, "; ".join(bad) or "ok")
    closed = {}
    for c in carries:
        after = pc.chain_of(clone, under, c["release_commit"])
        link = [n["state"] for n in after["links"] if n["commit"] == c["note_commit"]]
        closed[c["run"]] = after["closed"] is True and link == ["recorded"]
    step(
        f"{name}: the chain of every release commit carried is closed and its link `recorded`",
        all(closed.values()),
        f"{sum(closed.values())} of {len(closed)}",
    )
    owed = pn.status(clone)["owed"]
    holders = {c["note_commit"] for c in carries}
    step(
        f"{name}: `status` no longer lists any of the runs",
        not [o for o in owed if o["holder"] in holders],
        f"{len(owed)} other line(s) owed",
    )
    again = [cr._quiet(pc.carry, clone, r)[0] != 0 for r in runs]
    step(
        f"{name}: a second carry of each is refused",
        all(again) and rh.head_of(clone) == under,
        f"{sum(again)} of {len(runs)} refused",
    )
    return {
        "runs": runs,
        "commits": len(made),
        "tree": rh._git(clone, "rev-parse", f"{under}^{{tree}}"),
        "still_owed": [
            {k: o[k] for k in ("release_commit", "holder", "state", "noted_run", "due")}
            for o in owed
        ],
    }


def rehearse(repo: Path, asked: list[dict], *, keep: Path | None = None) -> dict:
    """Every step of the rehearsal of the sequence, in order. `ok` only if each held."""
    steps: list[dict] = []

    def step(name: str, ok: bool, said: str) -> bool:
        steps.append({"step": name, "ok": bool(ok), "said": said})
        return bool(ok)

    head = rh.head_of(repo)
    before = cr._state(repo)
    is_holder = rh.release_commit(repo) != head
    out: dict = {
        "schema": SCHEMA,
        "what": WHAT,
        "head": head,
        "head_is_a_holder": is_holder,
        "carries": [],
        "orders": [],
        "still_owed": [],
        "steps": steps,
        "ok": False,
    }

    def done() -> dict:
        step(
            "this clone is what it was: HEAD, the status and every ref",
            cr._state(repo) == before,
            f"HEAD {rh.head_of(repo)[:12]}",
        )
        out["ok"] = all(s["ok"] for s in steps)
        return out

    if not step("more than one carry is asked for", len(asked) > 1, f"{len(asked)}"):
        return done()
    runs = [a["run"] for a in asked]
    step("no run is given twice", len(set(runs)) == len(runs), ", ".join(str(r) for r in runs))

    # Each alone (D249) ---------------------------------------------------------------------
    carries: list[dict] = []
    for a in asked:
        alone = cr.rehearse(
            repo, a["run"], a["file"],
            file_sha256=a["file_sha256"], note_sha256=a["note_sha256"],
        )  # fmt: skip
        failed = [s["step"] for s in alone["steps"] if not s["ok"]]
        step(
            f"the carry of run {a['run']} alone passes its rehearsal (D249)",
            alone["ok"] and alone["record"] is not None,
            f"{len(alone['steps'])} steps" if alone["ok"] else "failed: " + "; ".join(failed),
        )
        carries.append(
            {
                "run": a["run"],
                "file": a["file"],
                "file_sha256": alone["file_sha256"],
                "note_sha256": alone["note_sha256"],
                "hashes_given": {
                    "file": a["file_sha256"] is not None,
                    "note": a["note_sha256"] is not None,
                },
                "note_commit": alone["note_commit"],
                "release_commit": alone["release_commit"],
                "alone_ok": alone["ok"],
                "record": alone["record"],
                "message": alone["message"],
            }
        )

    def public(c: dict) -> dict:
        return {k: (str(v) if k == "file" else v) for k, v in c.items()}

    out["carries"] = [public(c) for c in carries]
    if not all(s["ok"] for s in steps):
        return done()
    at = [c["note_commit"] for c in carries]
    step("no noted commit is given twice", len(set(at)) == len(at), f"{len(set(at))} commits")
    step(
        "no two carries write the same path",
        len({c["record"]["path"] for c in carries}) == len(carries),
        "; ".join(c["record"]["path"] for c in carries),
    )
    in_order = all(ph._is_ancestor(repo, a, b) for a, b in itertools.pairwise(at))
    step(
        "the carries are given oldest holder first: each note's commit is in the history of "
        "the next one's",
        in_order,
        " then ".join(c[:12] for c in at),
    )
    if not all(s["ok"] for s in steps):
        return done()

    # Together ------------------------------------------------------------------------------
    tmp = Path(tempfile.mkdtemp(prefix="lacuna-carry-sequence-"))
    try:
        for n, order in enumerate(_orders(len(carries))):
            clone = keep if (n == 0 and keep is not None) else tmp / f"clone-{n}"
            walked = _walk(repo, head, is_holder, carries, order, clone, step)
            if walked is None:
                return done()
            out["orders"].append(walked)
        trees = {o["tree"] for o in out["orders"]}
        step(
            "the tree after the last carry is the same in every order walked",
            len(trees) == 1,
            f"{len(out['orders'])} order(s), {len(trees)} tree(s)",
        )
        out["still_owed"] = out["orders"][0]["still_owed"]
    except (
        cr.RehearsalError,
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
        shutil.rmtree(tmp, ignore_errors=True)
        if keep is not None:
            out["kept"] = str(keep)
    return done()


def say_report(report: dict, say: Callable[[str], None] = print) -> None:
    say(
        f"rehearsal of {len(report['carries'])} carries, one after another, at HEAD "
        f"{report['head']}" + (" (a holder)" if report["head_is_a_holder"] else "")
    )
    for n, s in enumerate(report["steps"], 1):
        say(f"  {n:2}. {'ok    ' if s['ok'] else 'FAILED'} {s['step']}: {s['said']}")
    if report["head_is_a_holder"]:
        say(
            "HEAD is a holder, so the real carries are refused here: they are made after the "
            "next commit of work. The commit of work under the rehearsed carries was made in "
            "each clone"
        )
    for n, c in enumerate(report["carries"], 1):
        if not c["record"]:
            continue
        r = c["record"]
        say(
            f"carry {n}, run {c['run']} at {c['note_commit'][:12]}, a holder of "
            f"{c['release_commit'][:12]}: file SHA-256 {c['file_sha256']}"
            + ("" if c["hashes_given"]["file"] else " (not held to a hash given)")
            + f", note SHA-256 {c['note_sha256']}"
            + ("" if c["hashes_given"]["note"] else " (not held to a hash given)")
        )
        say(f"  will write {r['path']}, {r['bytes']} bytes, SHA-256 {r['sha256']}")
        say(f"  in a commit with the subject: {c['message']}")
    for o in report["orders"]:
        say(
            f"walked in the order {', '.join(str(r) for r in o['runs'])}: {o['commits']} "
            f"commits, tree {o['tree']}"
        )
    for o in report["still_owed"]:
        say(
            f"owed after every carry all the same: the run at {o['holder'][:12]}, the last "
            f"holder of {o['release_commit'][:12]} ({o['state']}); none of these carries pays it"
        )
    say(
        "POST-HOLDER CARRY SEQUENCE: "
        + ("PASS" if report["ok"] else "FAIL")
        + "; nothing was written in this clone and nothing was sent"
    )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    p.add_argument(
        "--carry",
        action="append",
        required=True,
        metavar="RUN:FILE[:FILE_SHA256[:NOTE_SHA256]]",
        help="one carry; give the option once per run, in the order the carries will be made",
    )
    p.add_argument("--keep", type=Path, help="leave the clone of the order given at this path")
    p.add_argument("--json", action="store_true", help="one JSON object on standard output")
    a = p.parse_args(argv)
    try:
        asked = [parse_carry(c) for c in a.carry]
        if a.keep is not None and (a.keep.exists() or pn._inside(ROOT, a.keep)):
            raise SequenceError(f"refused: {a.keep} exists or is inside the working copy")
        report = rehearse(ROOT, asked, keep=a.keep)
    except (SequenceError, rh.HolderError, rb.BundleError, rm.ManifestError, OSError) as e:
        print(f"post-holder-carry-sequence: {e}", file=sys.stderr)
        return 1
    if a.json:
        print(ci.dump(report), end="")
    else:
        say_report(report)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
