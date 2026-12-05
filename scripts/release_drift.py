#!/usr/bin/env python3
"""What has moved in public since the rehearsal of a release was read, and the runbook.

  uv run python scripts/release_drift.py                 # read the public state now, compare
  uv run python scripts/release_drift.py --record FILE   # the same, and write what was read
  uv run python scripts/release_drift.py --check FILE    # a written record, no network
  uv run python scripts/release_drift.py --runbook --tag v9.9.9   # write the runbook

Uploads nothing and has no code that could. It reads, with no credential for the Hub,
what artifacts/release/rehearsal.json read when it was written (scripts/release_rehearsal.py):
the dataset repository's head, tags, visibility and file listings, and the code
repository's branches, tags and releases. The rehearsal says what a publish would replace
at the time it records; this says whether that is still what is there (D180).

A difference either `blocks` or is a `note`. It blocks when a command of the rehearsal
would now act on another state than the one it was written against: the Hub's `main` has
another commit, the published tag moved, a file to delete by hand appeared, the
visibility changed, a tag sits on the release commit or on a commit that holds its
records, an archive's name is already attached to a release, a tag or a release asset the
rehearsal saw was replaced. A branch that moved and a new tag elsewhere are notes. A
lookup that fails is neither: it is an `error`, and the exit status is 2.

The dataset is compared by the hashes the Hub lists, not by downloading it again: the
rehearsal downloaded the published revision once, and this holds the listing of now to
those bytes' hashes.

Exit 0: nothing blocks. Exit 1: something blocks, or the records are not of the commit
HEAD releases. Exit 2: a lookup did not answer.

`--runbook` writes one shell script from the two records, with every hash and name in
it, in three stages: `check` (no upload), `dataset` and `github`. The upload stages run
only when LACUNA_PUBLISH is set to the release commit's first twelve digits, by the
person who decided to publish; the dataset upload carries the Hub's head the rehearsal
read (`scripts/publish_dataset.py --expect-hub-head`), so the Hub refuses it if the
repository has moved. This script never runs the runbook.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import urllib.error
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import host_read as hr  # noqa: E402
import release_bundle as rb  # noqa: E402
import release_holder as rh  # noqa: E402
import release_manifest as rm  # noqa: E402
import release_rehearsal as rr  # noqa: E402

SCHEMA = "lacuna-release-drift/2"
SCHEMAS = ("lacuna-release-drift/1", SCHEMA)
REHEARSAL_PATH = "artifacts/release/rehearsal.json"
RUNBOOK = ROOT / ".release-build-runbook" / "PUBLISH.sh"
IGNORE = (".gitattributes",)
_TAG = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_HEX40 = re.compile(r"[0-9a-f]{40}")


class DriftError(Exception):
    pass


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _f(where: str, blocks: bool, what: str) -> dict:
    return {"where": where, "blocks": blocks, "what": what}


# The public state now ------------------------------------------------------------------


def hub_now(
    repo: str,
    revision: str,
    get_json=rr._get_json,
    provenance: list[dict] | None = None,
) -> dict:
    """The dataset repository as anyone sees it now. Listings only; no file is downloaded."""
    rec = {"repo": repo, "revision": revision, "checked_utc": rr._now()}
    if provenance is not None and get_json is rr._get_json:
        get = lambda u, h=None: get_json(u, h, provenance)  # noqa: E731
    else:
        get = get_json
    try:
        info = get(f"{rm.HUB}/api/datasets/{repo}")
        refs = get(f"{rm.HUB}/api/datasets/{repo}/refs")
        at_rev = rm.hub_listing(repo, revision, get)
        at_main = rm.hub_listing(repo, "main", get)
    except (OSError, ValueError, KeyError, TypeError, rm.ManifestError, urllib.error.URLError) as e:
        return {**rec, "error": f"{type(e).__name__}: {e}"}
    return {
        **rec,
        "public": info.get("private") is False
        and not info.get("gated")
        and not info.get("disabled"),
        "head": info.get("sha"),
        "last_modified": info.get("lastModified"),
        "tags": {t["name"]: t["targetCommit"] for t in refs.get("tags", [])},
        "branches": {b["name"]: b["targetCommit"] for b in refs.get("branches", [])},
        "listing_at_revision": at_rev,
        "listing_at_main": at_main,
    }


# The comparison ------------------------------------------------------------------------


def _moved(where: str, kind: str, was: dict, now: dict, blocks_new: bool = False) -> list[dict]:
    out = []
    for name in sorted(set(was) | set(now)):
        if name not in now:
            out.append(_f(where, True, f"{kind} {name} was at {was[name][:12]} and is gone"))
        elif name not in was:
            out.append(_f(where, blocks_new, f"{kind} {name} is new, at {now[name][:12]}"))
        elif was[name] != now[name]:
            out.append(
                _f(where, True, f"{kind} {name} moved from {was[name][:12]} to {now[name][:12]}")
            )
    return out


def hub_drift(recorded: dict, now: dict, build: dict[str, dict]) -> list[dict]:
    """What the Hub shows now against the rehearsal's `hub`; `build` is the manifest's listing."""
    if "error" in recorded:
        return [_f("hub", True, "the rehearsal's own lookup of the Hub failed: nothing to hold to")]
    out = []
    if now["public"] != recorded["public"]:
        was, is_ = (("public" if x else "not public") for x in (recorded["public"], now["public"]))
        out.append(_f("hub", True, f"the dataset repository was {was} and is {is_}"))
    if now["head"] != recorded["head"]:
        out.append(
            _f(
                "hub",
                True,
                f"main was at {str(recorded['head'])[:12]} and is at {str(now['head'])[:12]}: "
                "the rehearsal's comparison and its commands were written against the other",
            )
        )
    out += _moved("hub", "tag", recorded["tags"], now["tags"])
    out += [
        f
        for f in _moved("hub", "branch", recorded["branches"], now["branches"])
        if not f["what"].startswith("branch main moved")  # said above, as the head
    ]
    served = recorded["downloaded"]["listing"]
    at_rev = now["listing_at_revision"]
    bad = sorted(set(rr.served_against_listing(served, at_rev)) | (set(served) - set(at_rev)))
    if bad:
        out.append(
            _f(
                "hub",
                True,
                f"revision {now['revision']} no longer lists the files the rehearsal "
                f"downloaded: {len(bad)} differ, the first {bad[0]}",
            )
        )
    holds = now["listing_at_main"] == at_rev
    if holds != recorded["main_holds_the_revisions_files"]:
        out.append(
            _f(
                "hub",
                True,
                f"main {'holds' if holds else 'no longer holds'} the files of "
                f"{now['revision']}: whether the current state has a tag has changed",
            )
        )
    diff = rm.compare(build, now["listing_at_main"], ignore=IGNORE)
    was = {k: recorded["against_build"][k] for k in diff}
    if diff != was:
        parts = [
            f"{k}: {len(was[k])} then, {len(diff[k])} now"
            for k in sorted(diff)
            if diff[k] != was[k]
        ]
        out.append(
            _f(
                "hub",
                True,
                "what an upload of the build would change on main is not what the "
                f"rehearsal found ({'; '.join(parts)})",
            )
        )
    return out


def github_drift(
    recorded: dict,
    now: dict,
    commit: str,
    archives: dict[str, str],
    content_of: Callable[[str], str | None],
    content: str,
) -> list[dict]:
    """What GitHub shows now against the rehearsal's `github`.

    `archives` is each archive's name and SHA-256 from the manifest. `content_of(sha)` is
    the content hash of a commit of this clone (release_manifest.content_digest), or None
    when the clone does not hold it; `content` is the release commit's.
    """
    if "error" in recorded or "releases_error" in recorded:
        return [_f("github", True, "the rehearsal's own lookup of GitHub failed")]
    out = []
    if now["public"] != recorded["public"]:
        out.append(_f("github", True, "the code repository's visibility changed"))
    out += _moved("github", "tag", recorded["tags"], now["tags"])
    for name, sha in sorted(now["tags"].items()):
        if sha == commit:
            if name not in recorded.get("tags_at_commit", []):
                out.append(
                    _f(
                        "github",
                        True,
                        f"tag {name} is at the release commit and was not when the "
                        "rehearsal was read: it may already be released under that name",
                    )
                )
            continue
        if recorded["tags"].get(name) == sha:
            continue  # seen by the rehearsal, at the same commit, which is not the release's
        held = content_of(sha)
        if held is None:
            out.append(
                _f(
                    "github",
                    True,
                    f"tag {name} is at {sha[:12]}, which this clone does not hold, so it "
                    "cannot be told from a holder of the release commit: fetch the tags",
                )
            )
        elif held == content:
            out.append(
                _f(
                    "github",
                    True,
                    f"tag {name} is at {sha[:12]}, which holds the records of {commit[:12]} "
                    "and is not that commit: a release is tagged at the commit the "
                    "archives are named for",
                )
            )
    for name, sha in sorted(recorded["branches"].items()):
        at = now["branches"].get(name)
        if at != sha:
            out.append(
                _f(
                    "github",
                    False,
                    f"branch {name} was at {sha[:12]} and is "
                    + (f"at {at[:12]}" if at else "gone"),
                )
            )
    new = sorted(set(now["branches"]) - set(recorded["branches"]))
    if new:
        out.append(_f("github", False, f"{len(new)} new branches, the first {new[0]}"))
    was = {r["tag"]: {a["name"]: a for a in r["assets"]} for r in recorded["releases"]}
    for r in now["releases"]:
        assets = {a["name"]: a for a in r["assets"]}
        for name, a in sorted(assets.items()):
            if name in archives:
                same = a.get("digest") == f"sha256:{archives[name]}"
                out.append(
                    _f(
                        "github",
                        True,
                        f"release {r['tag']} already has {name}"
                        + (
                            ", with the manifest's bytes: this commit is released"
                            if same
                            else f", with other bytes than the manifest's ({a.get('digest')}): "
                            "a file of this name that is not this build"
                        ),
                    )
                )
        if r["tag"] not in was:
            out.append(_f("github", False, f"release {r['tag']} is new"))
            continue
        before = was[r["tag"]]
        for name in sorted(set(before) | set(assets)):
            if name not in assets:
                out.append(_f("github", True, f"release {r['tag']} no longer has {name}"))
            elif name not in before:
                if name not in archives:
                    out.append(_f("github", False, f"release {r['tag']} gained {name}"))
            elif (before[name]["digest"], before[name]["bytes"]) != (
                assets[name].get("digest"),
                assets[name]["bytes"],
            ):
                out.append(
                    _f("github", True, f"release {r['tag']}: {name} was replaced by other bytes")
                )
    for tag in sorted(set(was) - {r["tag"] for r in now["releases"]}):
        out.append(_f("github", True, f"release {tag} is gone"))
    return out


def record_drift(manifest: dict, releases: str, holders: list[str], head: str) -> list[dict]:
    """Whether the records are of the commit HEAD releases (scripts/release_holder.py)."""
    if manifest["commit"] != releases:
        return [
            _f(
                "records",
                True,
                f"the records are of {manifest['commit'][:12]} and HEAD ({head[:12]}) "
                f"releases {releases[:12]}: they describe an earlier commit "
                "(`make release-holder` makes them again)",
            )
        ]
    if not holders:
        return [_f("records", True, "HEAD is the release commit and holds no record of itself")]
    return []


def verdict(findings: list[dict], states: list[dict]) -> str:
    if any("error" in s or "releases_error" in s for s in states):
        return "unknown"
    return "moved" if any(f["blocks"] for f in findings) else "unmoved"


def compare(
    manifest: dict,
    rehearsal: dict,
    hub: dict,
    github: dict,
    content_of: Callable[[str], str | None],
) -> list[dict]:
    """Every finding of the two public states against one rehearsal and its manifest."""
    out = []
    if "error" in hub:
        out.append(_f("hub", True, f"the Hub did not answer: {hub['error']}"))
    else:
        out += hub_drift(rehearsal["hub"], hub, manifest["dataset"]["listing"])
    err = github.get("error") or github.get("releases_error")
    if err:
        out.append(_f("github", True, f"GitHub did not answer: {err}"))
    else:
        archives = {
            c["archive"]: manifest["bundle"]["files"][c["archive"]]["sha256"]
            for c in manifest["bundle"]["components"].values()
        }
        out += github_drift(
            rehearsal["github"],
            github,
            manifest["commit"],
            archives,
            content_of,
            manifest["content_sha256"],
        )
    return out


# The record ----------------------------------------------------------------------------


def _content_of(repo: Path, observed: str | None = None) -> Callable[[str], str | None]:
    """`observed` is the release commit: a commit of observations on top of its holder
    has its content too (D201), and a tag there is no more a release's than one at the
    holder."""

    def f(sha: str) -> str | None:
        if not rm._has_commit(repo, sha):
            return None
        return rm.content_digest(repo, sha, observed=observed)

    return f


def _show(repo: Path, commit: str, path: str) -> bytes:
    return rb._git(repo, "show", f"{commit}:{path}")


def read(repo: Path = ROOT, hub=None, github=None) -> dict:
    """Read the public state and write down what differs from the records at HEAD."""
    mpath, rpath = repo / rm.MANIFEST_PATH, repo / REHEARSAL_PATH
    manifest, rehearsal = json.loads(mpath.read_text()), json.loads(rpath.read_text())
    why = rr.problems(rpath, mpath)
    if why:
        raise DriftError("the rehearsal does not agree with the manifest: " + "; ".join(why))
    head = rh.head_of(repo)
    releases, holders = rh.release_commit(repo), rh.holders_of(repo)
    archives = [c["archive"] for c in manifest["bundle"]["components"].values()]
    reads: list[dict] = []
    hub = hub_now(rm.REPO, rm.HUB_REVISION, provenance=reads) if hub is None else hub
    github = (
        rr.github_state(manifest["commit"], archives, provenance=reads)
        if github is None
        else github
    )
    findings = record_drift(manifest, releases, holders, head)
    findings += compare(manifest, rehearsal, hub, github, _content_of(repo, manifest.get("commit")))
    return {
        "schema": SCHEMA,
        "about": "Written by scripts/release_drift.py: the public state read at the times "
        "below, against the rehearsal and the manifest named by hash. Nothing was uploaded, "
        "no tag or release was made and no command of the rehearsal was run. What is "
        "public can change after the lookups.",
        "head": head,
        "head_releases": releases,
        "commit": manifest["commit"],
        "manifest_sha256": _sha256(mpath.read_bytes()),
        "rehearsal_sha256": _sha256(rpath.read_bytes()),
        "rehearsal_checked_utc": {
            k: rehearsal[k].get("checked_utc") for k in ("hub", "github") if k in rehearsal
        },
        "uploaded": False,
        "credentials_present": {
            "hub": rm.credentials_present(),
            "github": rr.github_credentials_present(),
        },
        "dataset_compared_by": "the hashes the Hub lists; no file was downloaded",
        "host_reads": reads,
        "host_read_summary": hr.summary(reads),
        "hub": hub,
        "github": github,
        "findings": findings,
        "blocking": sum(f["blocks"] for f in findings),
        "verdict": verdict(findings, [hub, github]),
    }


def record_problems(path: Path, repo: Path = ROOT) -> list[str]:
    """What is wrong with a written record. No network.

    The findings are made again from the states the record holds and the two records it
    names by hash, taken from the commit it was read at (`head`). A clone that does not
    hold that commit checks the form alone and says so.
    """
    try:
        d = json.loads(path.read_text())
    except (OSError, ValueError) as e:
        return [f"{path.name}: {e}"]
    if d.get("schema") not in SCHEMAS:
        return [f"schema is {d.get('schema')!r}, not one of {SCHEMAS!r}"]
    why = []
    if d.get("schema") == SCHEMA:
        why += hr.reads_problems(d.get("host_reads"))
        if isinstance(d.get("host_reads"), list) and d.get("host_read_summary") != hr.summary(
            d["host_reads"]
        ):
            why.append("`host_read_summary` is not what the host reads give")
    if path.read_bytes() != rm.manifest_bytes(d):
        why.append("the file is not in the form artifacts are written in")
    if d.get("uploaded") is not False:
        why.append("`uploaded` is not false: this script uploads nothing")
    if d.get("blocking") != sum(f["blocks"] for f in d["findings"]):
        why.append("`blocking` is not the count of the findings that block")
    if d.get("verdict") != verdict(d["findings"], [d["hub"], d["github"]]):
        why.append("the verdict is not what the findings and the lookups give")
    if not rm._has_commit(repo, d["head"]):
        return why
    try:
        mb = _show(repo, d["head"], rm.MANIFEST_PATH)
        rbytes = _show(repo, d["head"], REHEARSAL_PATH)
    except rb.BundleError as e:
        return [*why, f"the records at {d['head'][:12]} cannot be read: {e}"]
    if (_sha256(mb), _sha256(rbytes)) != (d["manifest_sha256"], d["rehearsal_sha256"]):
        return [*why, f"the records at {d['head'][:12]} are not the ones the file names by hash"]
    manifest = json.loads(mb)
    releases = rh.release_commit(repo, d["head"])
    if (manifest["commit"], releases) != (d["commit"], d["head_releases"]):
        why.append("the commits the file names are not the ones the history gives")
    again = record_drift(manifest, releases, rh.holders_of(repo, d["head"]), d["head"])
    again += compare(
        manifest,
        json.loads(rbytes),
        d["hub"],
        d["github"],
        _content_of(repo, manifest.get("commit")),
    )
    if again != d["findings"]:
        why.append("the findings are not what the stored states and the records give")
    return why


# The runbook ---------------------------------------------------------------------------


def runbook_problems(
    manifest: dict, rehearsal: dict, manifest_sha256: str, tag: str, hub_tag: str | None
) -> list[str]:
    """Why no runbook is written from these records for this tag."""
    why = []
    if rehearsal.get("commit") != manifest.get("commit"):
        why.append("the rehearsal and the manifest name different commits")
    if rehearsal.get("manifest_sha256") != manifest_sha256:
        why.append("the manifest is not the one the rehearsal was read against")
    if not (rehearsal.get("dry_run") or {}).get("would_upload"):
        why.append("the rehearsal has no dry run that would upload")
    hub, github = rehearsal.get("hub") or {}, rehearsal.get("github") or {}
    if not hub or "error" in hub:
        why.append("the rehearsal has no answer from the Hub")
    elif not _HEX40.fullmatch(str(hub.get("head"))):
        why.append("the rehearsal's head of the Hub is not a commit id")
    if not github or "error" in github or "releases_error" in github:
        why.append("the rehearsal has no answer from GitHub")
    if github.get("archives_already_released"):
        why.append("an archive of this commit is already attached to a release")
    if github.get("tags_at_commit"):
        why.append(f"the release commit already has a tag: {github['tags_at_commit']}")
    if not _TAG.fullmatch(tag) or ".." in tag or tag.endswith((".", ".lock")):
        why.append(f"{tag!r} is not a tag name this script writes into a shell script")
    elif tag in github.get("tags", {}):
        why.append(f"tag {tag} exists on GitHub, at {github['tags'][tag][:12]}")
    cmds = rehearsal.get("commands") or {}
    if hub and "error" not in hub and not cmds.get("dataset_current_state_is_the_tagged_revision"):
        if hub_tag is None:
            why.append("main on the Hub has no tag of its state: give --hub-tag for it")
        elif not _TAG.fullmatch(hub_tag) or hub_tag in hub.get("tags", {}):
            why.append(f"{hub_tag!r} is not a new tag name for the Hub")
    return why


def runbook(manifest: dict, rehearsal: dict, holder: str, tag: str, hub_tag: str | None) -> str:
    """The shell script of one release. Every line of it is the rehearsal's, filled in."""
    c = rehearsal["commands"]
    c12, hub = c["commit12"], rehearsal["hub"]

    def fill(line: str) -> str:
        line = line.replace("<holder>", holder).replace("<tag-of-current-state>", hub_tag or "")
        return line.replace("<tag>", tag)

    def block(lines: list[str]) -> str:
        return "\n".join(f"  {fill(ln)}" for ln in lines)

    dataset = list(c["dataset"])
    if c["dataset_current_state_is_the_tagged_revision"]:
        dataset = dataset[1:]  # main holds the tagged revision's files: no new tag needed
    dataset[-1] += f" --expect-hub-head {hub['head']}"
    delete = c["dataset_files_to_delete_by_hand"] or []
    by_hand = [
        "# The publisher removes no file. After `dataset`, delete these on the Hub by",
        "# hand, in a commit of their own (D106):",
        *[f"#   {p}" for p in delete],
    ]
    lines = [
        "#!/bin/sh",
        "# Written by scripts/release_drift.py --runbook. Not run by the script that wrote it.",
        f"# Release commit {manifest['commit']}",
        f"# Holder         {holder}",
        f"# Manifest       sha256 {rehearsal['manifest_sha256']}",
        f"# Dataset        digest {c['dataset_digest']}",
        f"# Hub main       {hub['head']} (read {hub['checked_utc']})",
        f"# GitHub         read {rehearsal['github']['checked_utc']}",
        "#",
        "#   sh PUBLISH.sh check                           checks only; uploads nothing",
        f"#   LACUNA_PUBLISH={c12} sh PUBLISH.sh dataset   uploads the dataset to the Hub",
        f"#   LACUNA_PUBLISH={c12} sh PUBLISH.sh github    tags the commit, makes the release",
        "#",
        "# Run `check` first, in a clean clone with the history and the tags. `dataset` and",
        "# `github` need a login each: " + "; ".join(c["login"]) + ".",
        *(by_hand if delete else []),
        "set -eu",
        "",
        "publish_guard() {",
        f'  if [ "${{LACUNA_PUBLISH:-}}" != "{c12}" ]; then',
        f'    echo "refused: set LACUNA_PUBLISH={c12} to publish; nothing was run" >&2',
        "    exit 2",
        "  fi",
        "}",
        "",
        "at_release_commit() {",
        f'  if [ "$(git rev-parse HEAD)" != "{manifest["commit"]}" ]; then',
        '    echo "refused: HEAD is not the release commit; run the check stage" >&2',
        "    exit 1",
        "  fi",
        f"  uv run python scripts/release_rehearsal.py --built {rr.MANIFEST_COPY}",
        "}",
        "",
        'case "${1:-}" in',
        "check)",
        "  set -x",
        block(c["check_at_the_holder"]),
        "  # What is public now, against what the rehearsal read (D180).",
        "  make release-drift",
        block(c["check_at_the_release_commit"]),
        "  ;;",
        "dataset)",
        "  publish_guard",
        "  at_release_commit",
        "  set -x",
        block(dataset),
        "  ;;",
        "github)",
        "  publish_guard",
        "  at_release_commit",
        "  set -x",
        block(c["github_release"]),
        "  ;;",
        "*)",
        '  echo "usage: sh PUBLISH.sh check|dataset|github" >&2',
        "  exit 2",
        "  ;;",
        "esac",
    ]
    return "\n".join(lines) + "\n"


def write_runbook(repo: Path, out: Path, tag: str, hub_tag: str | None, holder: str | None) -> int:
    """Refuse unless `holder` holds the two records of the commit it releases; then write."""
    try:
        holder = rh.head_of(repo, holder or "HEAD")
        mb, rbytes = _show(repo, holder, rm.MANIFEST_PATH), _show(repo, holder, REHEARSAL_PATH)
        manifest, rehearsal = json.loads(mb), json.loads(rbytes)
        why = runbook_problems(manifest, rehearsal, _sha256(mb), tag, hub_tag)
        releases = rh.release_commit(repo, holder)
        if releases != manifest.get("commit") or holder == releases:
            why.append(
                f"{holder[:12]} is not a holder of the commit its manifest names "
                f"({str(manifest.get('commit'))[:12]}): it releases {releases[:12]}"
            )
        elif rm.content_digest(repo, releases) != manifest.get("content_sha256"):
            why.append("the manifest's content hash is not its commit's")
        if rehearsal.get("commands") != rr.commands(
            manifest, rehearsal.get("hub") or None, _sha256(mb)
        ):
            why.append("the rehearsal's commands are not the ones its manifest gives")
    except (OSError, ValueError, KeyError, TypeError, rb.BundleError, rh.HolderError) as e:
        why = [f"{type(e).__name__}: {e}"]
    if why:
        print("release-drift: no runbook written:\n  " + "\n  ".join(why), file=sys.stderr)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(runbook(manifest, rehearsal, holder, tag, hub_tag))
    print(f"wrote {out} for {manifest['commit'][:12]} (holder {holder[:12]}, tag {tag})")
    print("nothing was run and nothing was uploaded")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--record", type=Path, help="write what was read and found to this file")
    p.add_argument("--check", type=Path, metavar="FILE", help="verify a record; no network")
    p.add_argument("--runbook", action="store_true", help="write the runbook; no network")
    p.add_argument("--tag", help="with --runbook: the name of the release on GitHub")
    p.add_argument("--hub-tag", help="with --runbook: a tag for the Hub's state before the upload")
    p.add_argument("--holder", help="with --runbook: the commit that holds the records (HEAD)")
    p.add_argument("--out", type=Path, default=RUNBOOK, help="with --runbook: the file to write")
    a = p.parse_args(argv)
    if a.check:
        why = record_problems(a.check)
        print("\n".join(why) if why else f"{a.check.name}: the findings are the record's own")
        return 1 if why else 0
    if a.runbook:
        if not a.tag:
            p.error("--runbook needs --tag")
        return write_runbook(ROOT, a.out, a.tag, a.hub_tag, a.holder)
    try:
        rec = read(ROOT)
    except (DriftError, rh.HolderError, rb.BundleError, OSError, ValueError, KeyError) as e:
        print(f"release-drift: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    for f in rec["findings"]:
        print(f"{'BLOCKS' if f['blocks'] else 'note  '}  {f['where']}: {f['what']}")
    when = time.strftime("%FT%TZ", time.gmtime())
    host = rec.get("host_read_summary") or {}
    print(
        f"release-drift: {rec['verdict']} ({rec['blocking']} blocking, "
        f"{len(rec['findings']) - rec['blocking']} notes) against the rehearsal of "
        f"{rec['commit'][:12]}, at {when}; nothing was uploaded"
    )
    if host:
        print(
            "release-drift: host reads "
            f"{host.get('requests')}, failed {host.get('failed')} "
            f"(rate-limited {host.get('rate_limited')}); the record holds each URL, "
            "status, body hash and rate-limit headers"
        )
    if a.record:
        a.record.parent.mkdir(parents=True, exist_ok=True)
        a.record.write_bytes(rm.manifest_bytes(rec))
        print(f"wrote {a.record}")
    return {"unmoved": 0, "moved": 1, "unknown": 2}[rec["verdict"]]


if __name__ == "__main__":
    sys.exit(main())
