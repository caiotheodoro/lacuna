#!/usr/bin/env python3
"""Put the dataset repository's files back to those of an earlier revision. Dry run by default.

  uv run --group dataset python scripts/dataset_rollback.py --to COMMIT          # dry run
  uv run --group dataset python scripts/dataset_rollback.py --to COMMIT \\
      --expect-hub-head HEAD --public --yes-rollback                             # the owner's

The publisher (scripts/publish_dataset.py) sends a build as one commit and has no way
back. This is the way back, written before an upload so that it exists when one is made
(D244). It was never run against the Hub: tests/test_dataset_upload_readiness.py runs it
against a stand-in for the Hub's client.

The dry run reads two public listings of the repository, at `main` and at `--to`, with no
key, downloads nothing, and prints which files a rollback would restore (their bytes at
`--to` differ from `main`'s, or `main` lacks them) and which it would delete (`main` has
them and `--to` does not). Nothing to restore and nothing to delete means `main` holds
the files of `--to`: after a rollback, and before any upload, that is what it prints.

A real rollback needs --yes-rollback, typed by the person who decided, the visibility the
repository has (--public or --private, as the publisher asks), and --expect-hub-head, the
commit `main` is at now. It is refused unless `main` is there, here before anything is
sent and by the Hub when it takes the commit, as the publisher's upload is (D180). The
files to restore are downloaded at `--to`, each held to the listing's hash of it, and
sent with the deletions as ONE new commit on top of `main`. Then the listings are read
again and the command fails unless nothing differs.

What it does not do. It does not remove the commit it undoes: that commit stays in the
repository's history and its files can be fetched by its id. It moves no tag and deletes
none. It does not change visibility. If what was uploaded must not stay public, a
rollback is not the remedy; docs/DATASET-UPLOAD.md says what is.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
import urllib.request
from pathlib import Path

REPO = "caiotheodoro/lacuna-capture-histories"
HUB = "https://huggingface.co"
_COMMIT = re.compile(r"[0-9a-f]{40}")


class RollbackError(RuntimeError):
    """A rollback that must not go on, or did not end where it should."""


def _get(url: str) -> object:
    with urllib.request.urlopen(url, timeout=60) as r:  # noqa: S310 - a fixed https host
        return json.loads(r.read())


def hub_listing(repo: str, revision: str, get=_get) -> dict[str, dict]:
    """A revision's files as the Hub lists them: path -> blob id, LFS hash, size."""
    rows = get(f"{HUB}/api/datasets/{repo}/tree/{revision}?recursive=1")
    if not isinstance(rows, list) or len(rows) >= 1000:
        raise RollbackError("the Hub's listing is not a complete list of files")
    return {
        row["path"]: {
            "git_blob": row["oid"],
            "bytes": (row.get("lfs") or row)["size"],
            "lfs_sha256": (row.get("lfs") or {}).get("oid"),
        }
        for row in rows
        if row["type"] == "file"
    }


def _same(a: dict, b: dict) -> bool:
    if a.get("lfs_sha256") or b.get("lfs_sha256"):
        return a.get("lfs_sha256") == b.get("lfs_sha256")
    return a["git_blob"] == b["git_blob"]


def plan(now: dict[str, dict], target: dict[str, dict]) -> dict:
    """What makes `now`'s files those of `target`: paths to restore and paths to delete."""
    return {
        "restore": sorted(p for p in target if p not in now or not _same(now[p], target[p])),
        "delete": sorted(set(now) - set(target)),
        "same": sum(1 for p in target if p in now and _same(now[p], target[p])),
    }


def git_blob(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


def held(data: bytes, listed: dict) -> bool:
    """Whether bytes are the file a listing names."""
    if listed.get("lfs_sha256"):
        return hashlib.sha256(data).hexdigest() == listed["lfs_sha256"]
    return git_blob(data) == listed["git_blob"]


def refusal(args: argparse.Namespace) -> str | None:
    """Why a real rollback is not started, from the command line alone."""
    if not args.expect_hub_head:
        return "--yes-rollback needs --expect-hub-head, the commit main is at now"
    if not (args.public or args.private):
        return "--yes-rollback needs --public or --private, whichever the repository is"
    if args.to == args.expect_hub_head:
        return "--to is the commit main is said to be at: there is nothing to go back to"
    return None


def rollback(
    repo: str, to: str, expect_head: str, private: bool, steps: dict, listing=hub_listing
) -> str:
    """Send the one commit that puts `to`'s files on `main`. Returns what was done."""
    from huggingface_hub import CommitOperationAdd, CommitOperationDelete, HfApi

    api = HfApi()
    info = api.dataset_info(repo)
    if info.private != private:
        raise RollbackError(f"{repo} is {'private' if info.private else 'public'}; refusing")
    if info.sha != expect_head:
        raise RollbackError(
            f"{repo} is at {info.sha} and --expect-hub-head is {expect_head}: the Hub has "
            "moved since it was read; nothing sent"
        )
    target = listing(repo, to)
    if not steps["restore"] and not steps["delete"]:
        return "main already holds the files of that revision; nothing sent"
    with tempfile.TemporaryDirectory(prefix="lacuna-rollback-") as tmp:
        operations = []
        if steps["restore"]:
            api.snapshot_download(
                repo,
                repo_type="dataset",
                revision=to,
                local_dir=tmp,
                allow_patterns=steps["restore"],
            )
        for path in steps["restore"]:
            data = (Path(tmp) / path).read_bytes()
            if not held(data, target[path]):
                raise RollbackError(f"{path} as downloaded at {to} is not the file listed there")
            operations.append(CommitOperationAdd(path_in_repo=path, path_or_fileobj=data))
        operations += [CommitOperationDelete(path_in_repo=p) for p in steps["delete"]]
        api.create_commit(
            repo,
            operations,
            commit_message=f"roll back to the files of {to}",
            repo_type="dataset",
            parent_commit=expect_head,
        )
    left = plan(listing(repo, "main"), target)
    if left["restore"] or left["delete"]:
        raise RollbackError(f"after the commit main still differs from {to}: {left}")
    return (
        f"sent one commit: {len(steps['restore'])} restored, {len(steps['delete'])} deleted; "
        f"main holds the files of {to}"
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--to", required=True, metavar="COMMIT", help="the Hub commit to go back to")
    ap.add_argument("--repo", default=REPO)
    ap.add_argument("--expect-hub-head", metavar="COMMIT", help="the commit main is at now")
    ap.add_argument("--yes-rollback", action="store_true", help="send the commit")
    vis = ap.add_mutually_exclusive_group()
    vis.add_argument("--public", action="store_true")
    vis.add_argument("--private", action="store_true")
    ap.add_argument("--json", action="store_true", help="print the plan as JSON")
    args = ap.parse_args(argv)
    for name in ("to", "expect_hub_head"):
        value = getattr(args, name)
        if value is not None and not _COMMIT.fullmatch(value):
            ap.error(f"--{name.replace('_', '-')} takes a whole commit id of the Hub, 40 hex")
    if args.yes_rollback and (why := refusal(args)):
        ap.error(why)
    return args


def main(argv: list[str] | None = None, listing=hub_listing) -> int:
    args = parse_args(argv)
    try:
        steps = plan(listing(args.repo, "main"), listing(args.repo, args.to))
    except (OSError, ValueError, KeyError, TypeError, RollbackError) as exc:
        print(f"the Hub's listings could not be read ({type(exc).__name__}: {exc}); nothing done")
        return 2
    if args.json:
        print(json.dumps(steps, indent=1))
    else:
        print(f"{args.repo}: main against {args.to}")
        print(f"  {steps['same']} files the same")
        for word in ("restore", "delete"):
            for p in steps[word]:
                print(f"  {word:>7}  {p}")
        if not steps["restore"] and not steps["delete"]:
            print("  nothing differs: main holds the files of that revision")
    if not args.yes_rollback:
        print("Dry run. Nothing sent.")
        return 0
    try:
        print(rollback(args.repo, args.to, args.expect_hub_head, args.private, steps, listing))
    except RollbackError as exc:
        print(f"ROLLBACK FAILED: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
