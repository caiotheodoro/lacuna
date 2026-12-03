#!/usr/bin/env python3
"""What an upload of the dataset would do, what could be put in it, and how it is undone.

  uv run --group dataset python scripts/dataset_upload_readiness.py                # write
  uv run --group dataset python scripts/dataset_upload_readiness.py --check        # compare
  uv run --group dataset python scripts/dataset_upload_readiness.py --repeat FILE  # one more build
  uv run python scripts/dataset_upload_readiness.py --refresh-hub                  # no network
  uv run python scripts/dataset_upload_readiness.py --live                         # public read

Writes tests/fixtures/dataset_upload/readiness.json and docs/DATASET-UPLOAD.md from it
(D244). Nothing is uploaded and no key is read: this file imports no client of the Hub.

1. The build. artifacts/dataset_card/dry-run.json (D236) holds a build file by file. Here
   it is held to builds made elsewhere: `--repeat FILE` builds the tree twice where it is
   run, with whatever Python runs it, and writes what it got; the record lists each such
   file and whether it is the recorded build.
2. The Hub. What the repository held when it was last read is kept in the record as a
   dated snapshot. It is copied from artifacts/release/rehearsal.json only by
   `--refresh-hub`, and is never compared with that file by `--check`: a release holder
   writes the rehearsal again and may change nothing else, so a record that followed the
   rehearsal would be stale at every holder (the wave-11 verifier's finding on D227).
   `--live` reads the public listings again, with no key, and notes beside the snapshot
   whether they are the same.
3. The upload, file by file: the recorded build against the snapshot.
4. What could ship. The records behind docs/DATASET-CAVEATS.md are placed as not shipped.
   Each option for them is built here in memory (the builder's and the validator's lists
   changed for the length of one build, nothing edited) and the validator and the privacy
   scan are run on the result, so the owner chooses knowing what the gates say.
5. The commands, with the snapshot's commit in them, and the way back
   (scripts/dataset_rollback.py).

`--check` builds again (seconds, the `datasets` load included) and exits 1 unless the
record and the page are what it gets. tests/test_dataset_upload_readiness.py holds the
record to itself, to the dry-run record and to the page without building.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import platform
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import dataset_card_caveats as caveats  # noqa: E402
import dataset_card_dry_run as dry  # noqa: E402
import dataset_rollback  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "tests" / "fixtures" / "dataset_upload"
RECORD = FOLDER / "readiness.json"
REPEATS = FOLDER / "repeats"
PAGE = ROOT / "docs" / "DATASET-UPLOAD.md"
REHEARSAL = ROOT / "artifacts" / "release" / "rehearsal.json"
DECISION = "D244"
CAVEATS_DOC = "DATASET-CAVEATS.md"
SIX = tuple(f"robustness/{name}" for name, _ in caveats.SOURCES.values())
AUDITS = tuple(f"robustness/{name}" for name, _ in caveats.AUDITS.values())
# Each option, the artifacts it would ship besides today's, and the shipped docs it drops.
OPTIONS = {
    "A": ("the page alone, as the tree builds today (D236)", (), ()),
    "B": ("the page and the six records it is made from", SIX, ()),
    "C": ("the page, the six records and the two audits of them", SIX + AUDITS, ()),
    "D": ("neither the page nor the records (D236 taken back)", (), (CAVEATS_DOC,)),
}
NOT_SHOWN = (
    "The dataset tests (tests/test_dataset.py, tests/test_dataset_mutations.py) were not "
    "run on any option: they pin the lists of what ships and would be edited with them. "
    "No option was uploaded. An option's build is made by changing the builder's and the "
    "validator's lists in memory; the edit to the two scripts, their tests, the card's "
    "words and the release records is not made."
)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json(path: Path) -> dict:
    return json.loads(path.read_text())


# The build, and builds made elsewhere ----------------------------------------------------


def repeat(scratch: Path) -> dict:
    """Two builds of this tree where this runs, held to each other and to the record."""
    import build_dataset
    import validate_dataset

    rec = _json(dry.RECORD)
    first, second = dry.build_once(scratch, "first"), dry.build_once(scratch, "second")
    apart = dry.differences(dry.listing(first, False), dry.listing(second, False))
    fixed = dry.listing(first, fixed=True)
    checks = validate_dataset.validate(first, heavy=True)
    versions = {}
    for module in ("datasets", "pyarrow", "numpy"):
        try:
            versions[module] = __import__(module).__version__
        except Exception:  # noqa: BLE001 - a package that is absent is said, not hidden
            versions[module] = None
    return {
        "about": (
            "Written by scripts/dataset_upload_readiness.py --repeat: the dataset built "
            "twice where this ran and held, with the card's stamp fixed, to "
            "artifacts/dataset_card/dry-run.json. Nothing was uploaded."
        ),
        "tree": build_dataset.git_commit(),
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "system": f"{platform.system()} {platform.machine()}",
        "packages": versions,
        "two_builds_agree_byte_for_byte": not apart,
        "files": len(fixed),
        "digest_with_the_stamp_fixed": dry.digest(fixed),
        "record_digest_with_the_stamp_fixed": rec["digest_with_the_stamp_fixed"],
        "differs_from_the_record": dry.differences(rec["files_with_the_stamp_fixed"], fixed),
        "validator_checks": len(checks),
        "validator_checks_failed": [n for n, ok, _ in checks if not ok],
        "not_run": dry.NOT_RUN,
    }


def repeats(digest: str) -> list[dict]:
    out = []
    for path in sorted(REPEATS.glob("*.json")) if REPEATS.is_dir() else []:
        r = _json(path)
        out.append(
            {
                "file": path.relative_to(ROOT).as_posix(),
                "python": r["python"],
                "system": r["system"],
                "datasets": r["packages"].get("datasets"),
                "two_builds_agree_byte_for_byte": r["two_builds_agree_byte_for_byte"],
                "validator_checks_failed": r["validator_checks_failed"],
                "is_the_recorded_build": r["digest_with_the_stamp_fixed"] == digest
                and not r["differs_from_the_record"],
            }
        )
    return out


# The Hub, as last read ---------------------------------------------------------------------


def snapshot_from_rehearsal(rehearsal: dict) -> dict:
    hub = rehearsal["hub"]
    if "error" in hub or not hub.get("main_holds_the_revisions_files"):
        raise SystemExit("the rehearsal's read of the Hub failed or main is not its revision")
    return {
        "source": "artifacts/release/rehearsal.json, hub, as it was when this was copied",
        "read_utc": hub["checked_utc"],
        "repo": hub["repo"],
        "public": hub["public"],
        "head": hub["head"],
        "tags": hub["tags"],
        "files_are_those_of": hub["revision"],
        "listing": {
            p: {k: f[k] for k in ("bytes", "sha256", "git_blob")}
            for p, f in sorted(hub["downloaded"]["listing"].items())
        },
    }


def live(snapshot: dict, listing=dataset_rollback.hub_listing, get=dataset_rollback._get) -> dict:
    """The public listings now against the snapshot. No key, no file downloaded."""
    repo = snapshot["repo"]
    info = get(f"{dataset_rollback.HUB}/api/datasets/{repo}")
    refs = get(f"{dataset_rollback.HUB}/api/datasets/{repo}/refs")
    now = listing(repo, "main")
    was = {
        p: {"git_blob": f["git_blob"], "lfs_sha256": None, "bytes": f["bytes"]}
        for p, f in snapshot["listing"].items()
    }
    for p, f in now.items():
        if f["lfs_sha256"] and p in was:
            was[p]["lfs_sha256"] = snapshot["listing"][p]["sha256"]
    steps = dataset_rollback.plan(now, was)
    return {
        "read_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "head_is_the_snapshots": info.get("sha") == snapshot["head"],
        "public_is_the_snapshots": (info.get("private") is False) == snapshot["public"],
        "tags_are_the_snapshots": {t["name"]: t["targetCommit"] for t in refs.get("tags", [])}
        == snapshot["tags"],
        "files_on_main_are_the_snapshots": not steps["restore"] and not steps["delete"],
    }


# The upload ----------------------------------------------------------------------------------


def upload_plan(build: dict[str, dict], hub: dict[str, dict]) -> dict:
    both = set(build) & set(hub)
    return {
        "add": sorted(set(build) - set(hub)),
        "replace": sorted(p for p in both if build[p]["sha256"] != hub[p]["sha256"]),
        "same": sum(1 for p in both if build[p]["sha256"] == hub[p]["sha256"]),
        "on_the_hub_and_not_in_the_build": sorted(set(hub) - set(build)),
    }


# What could ship -----------------------------------------------------------------------------


@contextlib.contextmanager
def _lists(ship: tuple[str, ...], drop_docs: tuple[str, ...]):
    """The builder's and the validator's lists with `ship` shipped and `drop_docs` not,
    for the length of the block. Nothing on disk is edited."""
    import build_dataset as b
    import validate_dataset as g

    kept = (
        b.SHIPPED_RESULTS,
        dict(b.NOT_SHIPPED),
        b.SHIPPED_DOCS,
        set(g.SHIPPED_RESULTS),
        set(g.NOT_SHIPPED),
        g.SHIPPED_DOCS,
    )
    try:
        b.SHIPPED_RESULTS = tuple(b.SHIPPED_RESULTS) + tuple(ship)
        for name in ship:
            b.NOT_SHIPPED.pop(name)
        b.SHIPPED_DOCS = tuple(d for d in b.SHIPPED_DOCS if d not in drop_docs)
        g.SHIPPED_RESULTS = set(g.SHIPPED_RESULTS) | set(ship)
        g.NOT_SHIPPED = set(g.NOT_SHIPPED) - set(ship)
        g.SHIPPED_DOCS = type(g.SHIPPED_DOCS)(d for d in g.SHIPPED_DOCS if d not in drop_docs)
        yield
    finally:
        b.SHIPPED_RESULTS, not_shipped, b.SHIPPED_DOCS = kept[:3]
        b.NOT_SHIPPED.clear()
        b.NOT_SHIPPED.update(not_shipped)
        g.SHIPPED_RESULTS, g.NOT_SHIPPED, g.SHIPPED_DOCS = kept[3:]


def option(scratch: Path, key: str, base: dict[str, dict] | None) -> tuple[dict, dict]:
    """One option built and asked of the gates. Returns its row and its listing."""
    import publish_dataset
    import validate_dataset

    what, ship, drop_docs = OPTIONS[key]
    with _lists(ship, drop_docs):
        try:
            out = dry.build_once(scratch, f"option-{key}")
        except Exception as exc:  # noqa: BLE001 - a build that refuses is the answer
            return (
                {
                    "option": key,
                    "what": what,
                    "builds": False,
                    "the_builder_said": f"{type(exc).__name__}: {' '.join(str(exc).split())[:300]}",
                },
                {},
            )
        files = dry.listing(out, fixed=True)
        checks = validate_dataset.validate(out, heavy=True)
        _, rescan, _ = validate_dataset.check_privacy(out)
        blockers = publish_dataset.release_blockers(out)
        body = (out / "README.md").read_text().split("---", 2)[2]
    base = files if base is None else base
    return (
        {
            "option": key,
            "what": what,
            "builds": True,
            "files": len(files),
            "bytes": sum(f["bytes"] for f in files.values()),
            "digest_with_the_stamp_fixed": dry.digest(files),
            "files_added_to_todays_build": sorted(set(files) - set(base)),
            "files_removed_from_todays_build": sorted(set(base) - set(files)),
            "files_changed_from_todays_build": sorted(
                p for p in set(files) & set(base) if files[p] != base[p]
            ),
            "validator_checks": len(checks),
            "validator_checks_failed": [n for n, ok, _ in checks if not ok],
            "privacy_rescan_passed": bool(rescan),
            "release_blockers": len(blockers),
            "card_words": len(body.split()),
            "card_word_budget": validate_dataset.CARD_WORD_BUDGET,
        },
        files,
    )


def candidates() -> list[dict]:
    """Each record an option would ship: its size, its reason for not shipping today,
    and what the privacy gate says of its bytes."""
    import build_dataset
    import validate_dataset

    entry = {f"robustness/{n}": d for d, (n, _) in (caveats.SOURCES | caveats.AUDITS).items()}
    out = []
    for name in SIX + AUDITS:
        data = (build_dataset.ARTIFACTS / name).read_bytes()
        findings, tolerated = validate_dataset.privacy_findings(data.decode(), f"results/{name}")
        out.append(
            {
                "artifact": name,
                "entry": entry[name],
                "bytes": len(data),
                "sha256": _sha(data),
                "privacy_findings": len(findings),
                "tolerated": tolerated,
                "says_it_reads_unshipped_analysis": "which is not shipped"
                in build_dataset.NOT_SHIPPED[name],
            }
        )
    return out


# The commands ----------------------------------------------------------------------------------


def commands(snapshot: dict) -> dict:
    repo, head = snapshot["repo"], snapshot["head"]
    vis = "--public" if snapshot["public"] else "--private"
    run = "uv run --group dataset python"
    return {
        "before": [
            "git status --porcelain   # must print nothing",
            "make dataset-card-dry-run-status   # must print CURRENT",
            "make dataset-upload-readiness-check",
            f"{run} scripts/dataset_upload_readiness.py --live   # every line must say true",
            "make dataset   # the publisher's dry run, with the dataset tests; long",
        ],
        "upload": [
            "uv run --group dataset hf auth login",
            f"{run} scripts/build_dataset.py",
            f"{run} scripts/publish_dataset.py --yes-upload {vis} --expect-hub-head {head}",
        ],
        "after": [
            f"{run} scripts/dataset_rollback.py --to {head}   # dry run: what changed",
        ],
        "rollback": [
            f"{run} scripts/dataset_rollback.py --to {head}"
            f" --expect-hub-head <the commit main is at after the upload> {vis} --yes-rollback",
            f"{run} scripts/dataset_rollback.py --to {head}   # must print: nothing differs",
        ],
        "repo": repo,
    }


# The record --------------------------------------------------------------------------------------


def make(scratch: Path, kept: dict | None) -> dict:
    if kept is None or "hub" not in kept:
        raise SystemExit(f"no snapshot of the Hub in {RECORD.relative_to(ROOT)}: --refresh-hub")
    rec = _json(dry.RECORD)
    if dry.record_problems(rec):
        raise SystemExit(f"{dry.RECORD.relative_to(ROOT)} contradicts itself")
    build = rec["files_with_the_stamp_fixed"]
    rows, base = [], None
    for key in OPTIONS:
        row, files = option(scratch, key, base)
        base = files if base is None else base
        rows.append(row)
    snapshot = kept["hub"]
    return {
        "about": (
            f"Written by scripts/dataset_upload_readiness.py ({DECISION}). Post hoc; no "
            "verdict, table or row changes. Nothing was uploaded and no key was read. The "
            "choices are the owner's and none is taken here."
        ),
        "build": {
            "record": dry.RECORD.relative_to(ROOT).as_posix(),
            "digest_with_the_stamp_fixed": rec["digest_with_the_stamp_fixed"],
            "files": rec["files"],
            "bytes": rec["total_bytes_with_the_stamp_fixed"],
            "validator_checks_passed": len(rec["dry_run"]["validator_checks"]),
            "not_run": rec["not_run"],
            "this_tree_builds_it": rows[0].get("digest_with_the_stamp_fixed")
            == rec["digest_with_the_stamp_fixed"],
            "repeats": repeats(rec["digest_with_the_stamp_fixed"]),
        },
        "hub": snapshot,
        "hub_seen_again": kept.get("hub_seen_again"),
        "upload": upload_plan(build, snapshot["listing"]),
        "candidates": candidates(),
        "options": rows,
        "options_do_not_show": NOT_SHOWN,
        "commands": commands(snapshot),
    }


def problems(record: dict, dry_record: dict) -> list[str]:
    """What the record says against itself or against the dry-run record. Builds nothing."""
    said = []
    b = record["build"]
    if b["digest_with_the_stamp_fixed"] != dry_record["digest_with_the_stamp_fixed"]:
        said.append("the build is not the one artifacts/dataset_card/dry-run.json records")
    if b["this_tree_builds_it"] is not True:
        said.append("the tree did not build the recorded dataset when the record was made")
    plan = upload_plan(dry_record["files_with_the_stamp_fixed"], record["hub"]["listing"])
    if record["upload"] != plan:
        said.append("the upload is not what the build and the snapshot give")
    if record["commands"] != commands(record["hub"]):
        said.append("the commands are not those of the snapshot")
    by = {o["option"]: o for o in record["options"]}
    if list(by) != list(OPTIONS):
        said.append("the options are not this script's")
    elif by["A"].get("digest_with_the_stamp_fixed") != b["digest_with_the_stamp_fixed"]:
        said.append("option A is not today's build")
    if record["options_do_not_show"] != NOT_SHOWN:
        said.append("what the options do not show is not this script's")
    for r in b["repeats"]:
        if not (ROOT / r["file"]).is_file():
            said.append(f"{r['file']} is listed and is not there")
    return said


# The page ----------------------------------------------------------------------------------------


def _list(paths: list[str]) -> str:
    return ", ".join(f"`{p}`" for p in paths) if paths else "none"


def page(r: dict) -> str:
    b, hub, up, cmd = r["build"], r["hub"], r["upload"], r["commands"]
    seen = r.get("hub_seen_again")
    rep_rows = "\n".join(
        f"| `{x['file']}` | {x['python']} | {x['system']} | {x['datasets']} | "
        f"{'yes' if x['two_builds_agree_byte_for_byte'] else 'NO'} | "
        f"{'none' if not x['validator_checks_failed'] else _list(x['validator_checks_failed'])} | "
        f"{'yes' if x['is_the_recorded_build'] else 'NO'} |"
        for x in b["repeats"]
    )
    cand_rows = "\n".join(
        f"| {c['entry']} | `artifacts/{c['artifact']}` | {c['bytes']} | {c['privacy_findings']} | "
        f"{'yes' if c['says_it_reads_unshipped_analysis'] else 'no'} |"
        for c in r["candidates"]
    )
    opt_rows = []
    for o in r["options"]:
        if not o["builds"]:
            opt_rows.append(
                f"| {o['option']} | {o['what']} | does not build: {o['the_builder_said']} "
                "| | | | | |"
            )
            continue
        failed = o["validator_checks_failed"]
        opt_rows.append(
            f"| {o['option']} | {o['what']} | {o['files']} | {o['bytes']} | "
            f"{len(o['files_added_to_todays_build'])} / {len(o['files_removed_from_todays_build'])}"
            f" / {len(o['files_changed_from_todays_build'])} | "
            f"{o['validator_checks'] - len(failed)} of {o['validator_checks']}"
            f"{'' if not failed else ' (failed: ' + ', '.join(failed) + ')'} | "
            f"{'pass' if o['privacy_rescan_passed'] else 'FAIL'} | "
            f"{o['card_words']} of {o['card_word_budget']} |"
        )
    by = {o["option"]: o for o in r["options"]}
    changed = {k: _list(o.get("files_changed_from_todays_build", [])) for k, o in by.items()}
    notes = []
    for k in ("B", "C"):
        if by[k]["builds"] and "README.md" not in by[k]["files_changed_from_todays_build"]:
            notes.append(
                f"In {k} the card is byte for byte today's: it would not name the records."
            )
    if by["D"]["builds"] and not by["D"]["validator_checks_failed"]:
        notes.append(
            "In D the card still sends a reader to the page and every validator check "
            "passes: no check holds that sentence of the card to a file that ships."
        )
    elif by["D"]["builds"]:
        notes.append(
            "In D the card still sends a reader to the page, which that build does not ship, "
            f"and the validator fails on it ({_list(by['D']['validator_checks_failed'])}): "
            "the option needs the card's sentence edited with the lists."
        )
    notes = " ".join(notes)
    if seen:
        again = (
            f"The public listings were read again at {seen['read_utc']} with no key: head the "
            f"snapshot's, {str(seen['head_is_the_snapshots']).lower()}; visibility, "
            f"{str(seen['public_is_the_snapshots']).lower()}; tags, "
            f"{str(seen['tags_are_the_snapshots']).lower()}; the files on `main`, "
            f"{str(seen['files_on_main_are_the_snapshots']).lower()}. That is of its time."
        )
    else:
        again = "The public listings were not read again when this was written."

    tags = ", ".join(f"`{t}` at `{c[:12]}`" for t, c in hub["tags"].items())
    rep_head = (
        "| record | Python | system | `datasets` | its two builds agree "
        "| validator checks failed | is the recorded build |\n|---|---|---|---|---|---|---|"
    )
    opt_head = (
        "| option | what ships | files | bytes | files added / removed / changed against A "
        "| validator checks passed | privacy scan | card words |\n|---|---|---|---|---|---|---|---|"
    )

    def block(lines: list[str]) -> str:
        return "```sh\n" + "\n".join(lines) + "\n```"

    return f"""\
# The dataset's next upload: what it would do, what could be in it, and the way back

Generated by `scripts/dataset_upload_readiness.py` from
`tests/fixtures/dataset_upload/readiness.json`; do not edit. `make dataset-upload-readiness`
writes both and `make dataset-upload-readiness-check` makes them again and compares
({DECISION}). Post hoc. Nothing was uploaded, no key was read, and no command of the two
stages that send was run against the Hub. Every choice below is the owner's and none is
taken. `docs/RELEASE.md` is the rule for a release (a holder, its two records, its
runbook); this page adds to it what an upload changes file by file, what could ship that
does not, and how an upload is undone. An upload made from a commit that is not a release
commit of a holder is not a release under that rule.

## The build that would go up

`{b["record"]}` holds it: {b["files"]} files, {b["bytes"]} bytes, digest
`{b["digest_with_the_stamp_fixed"]}` with the card's commit stamp fixed;
{b["validator_checks_passed"]} validator checks passed on it. The tree this page was written
at builds it: {str(b["this_tree_builds_it"]).lower()}. Not run on it: the dataset tests
(`make dataset` runs them) and any upload.

Builds made again elsewhere (`--repeat`), each two builds of one tree:

{rep_head}
{rep_rows or "| none | | | | | | |"}

A repeat is one build environment more, on the same machine unless its record says
otherwise. It does not run the dataset tests.

## The Hub, as last read

`{hub["repo"]}`, {"public" if hub["public"] else "private"}, `main` at `{hub["head"]}`,
holding the files of `{hub["files_are_those_of"]}`: {len(hub["listing"])} files, read at
{hub["read_utc"]} ({hub["source"]}). Tags: {tags}.
The snapshot is kept in the record and is not held to the rehearsal, which a holder
writes again. {again}

## What the upload changes

- added: {_list(up["add"])}
- replaced: {_list(up["replace"])}
- the same bytes: {up["same"]} files
- on the Hub and not in the build: {_list(up["on_the_hub_and_not_in_the_build"])}. The
  publisher removes no file; a file listed here stays until it is deleted by hand (D106).

## What could ship: the records behind `docs/DATASET-CAVEATS.md`

Today the page ships and the records it is made from do not: each is placed as not shipped
with the reason that it reads study 5's analysis, which is not shipped. What the privacy
gate says of each record's own bytes:

| entry | record | bytes | privacy findings | placed as reading unshipped analysis |
|---|---|---|---|---|
{cand_rows}

Each option was built with the builder's and the validator's lists changed in memory and
then asked of the validator (the `datasets` load included) and the privacy scan:

{opt_head}
{chr(10).join(opt_rows)}

Files of today's build an option changes: B {changed["B"]}; C {changed["C"]}; D {changed["D"]}.
{notes}

{r["options_do_not_show"]} A record that ships can be read by a user of the dataset and
cannot be made again from the dataset alone, since its inputs stay in the code repository:
that is the reason on file for not shipping, and the gates do not speak to it.

## For the owner

1. **Which option.** A is what is built now. B and C are the edit the table describes: the
   names moved from `NOT_SHIPPED` to `SHIPPED_RESULTS` in `scripts/build_dataset.py` and
   `scripts/validate_dataset.py`, the pins in the dataset tests after them, and a decision
   entry. D is D236's reversal.
2. **Whether the listing is corrected first.** D234 leaves open whether the records four
   of the six rest on are written again; a record shipped before that choice ships the
   figures the audit lists as slightly above the library's.
3. **When.** Whether the next revision of the dataset goes up before the next release
   holder is made, or only by the release's own runbook.
4. **What undoes it.** Whether a rollback that leaves the upload's commit in the
   repository's history is enough for the cases the owner has in mind (below).

## The commands

None was run against the Hub. `{cmd["repo"]}`; the commit in them is the snapshot's head.

Before, with no key and nothing sent:

{block(cmd["before"])}

The upload. The publisher refuses unless `main` is at the commit named, and gives it to the
Hub as the parent of the commit it sends:

{block(cmd["upload"])}

After, with no key: the dry run of the way back lists what `main` now has that the old
head did not. It must name exactly the files under "What the upload changes" (to restore:
the replaced; to delete: the added). `make release-drift` is the fuller reading at a
holder.

{block(cmd["after"])}

The way back, if the owner decides it. One new commit on top of the upload:

{block(cmd["rollback"])}

## What the way back does not undo

- The upload's commit stays in the repository's history, and its files can be fetched by
  its id by anyone who has it. Removing it is another operation: the Hub's client has one
  that squashes a branch's history into one commit, which its own documentation calls not
  revertible, and it would take the earlier revisions of `main` with it. Not run, not
  rehearsed, and not scripted here.
- A copy someone made between the upload and the rollback.
- If what went up must not be public at all, the first act is the repository's visibility,
  in its settings on the Hub, before any commit; the publisher's gates (the release check,
  the privacy scan twice, the dataset tests) are what stands before that case.
- The rollback was run against a stand-in for the Hub's client and, as a dry run, against
  the public listings. It has not sent a commit to the Hub.
"""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="write nothing; exit 1 on a difference")
    mode.add_argument("--repeat", type=Path, metavar="FILE", help="build twice here; write FILE")
    mode.add_argument("--refresh-hub", action="store_true", help="copy the rehearsal's snapshot")
    mode.add_argument("--live", action="store_true", help="read the public listings again")
    args = ap.parse_args(argv)
    kept = _json(RECORD) if RECORD.is_file() else None
    if args.refresh_hub or args.live:
        kept = kept or {}
        if args.refresh_hub:
            kept["hub"] = snapshot_from_rehearsal(_json(REHEARSAL))
            kept.pop("hub_seen_again", None)
        else:
            if "hub" not in kept:
                raise SystemExit("no snapshot to read against: --refresh-hub first")
            kept["hub_seen_again"] = live(kept["hub"])
            for k, v in kept["hub_seen_again"].items():
                print(f"  {k}: {v}")
        FOLDER.mkdir(parents=True, exist_ok=True)
        RECORD.write_text(json.dumps(kept, indent=1) + "\n")
        print(f"wrote the snapshot into {RECORD.relative_to(ROOT)}; now write the record")
        return 0
    scratch = Path(tempfile.mkdtemp(prefix=".dataset-build-upload-", dir=ROOT))
    try:
        if args.repeat:
            rec = repeat(scratch)
            args.repeat.parent.mkdir(parents=True, exist_ok=True)
            args.repeat.write_text(json.dumps(rec, indent=1) + "\n")
            same = not rec["differs_from_the_record"]
            print(f"wrote {args.repeat}: Python {rec['python']}, the recorded build: {same}")
            return 0 if same and rec["two_builds_agree_byte_for_byte"] else 1
        record = make(scratch, kept)
        text = json.dumps(record, indent=1) + "\n"
        said = problems(record, _json(dry.RECORD))
        if args.check:
            if RECORD.read_text() != text or not PAGE.is_file() or PAGE.read_text() != page(record):
                said.append("the record or the page is not what this tree gives; write them again")
            print(
                "FAIL: " + "; ".join(said) if said else "PASS: the record and the page are current"
            )
            return 1 if said else 0
        if said:
            print("FAIL, nothing written: " + "; ".join(said))
            return 1
        RECORD.write_text(text)
        PAGE.write_text(page(record))
        print(f"wrote {RECORD.relative_to(ROOT)} and {PAGE.relative_to(ROOT)}")
        return 0
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
