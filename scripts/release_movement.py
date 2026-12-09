#!/usr/bin/env python3
"""Say which hashes of a release move from one holder to the next, and refuse a stale holder.

  uv run python scripts/release_movement.py                 # HEAD: a holder is checked, any
                                                            # other commit is told what moves
  uv run python scripts/release_movement.py --ref REF       # the same for another commit
  uv run python scripts/release_movement.py --json          # the report as JSON
  uv run python scripts/release_movement.py chain --through REF --out FILE
  uv run python scripts/release_movement.py chain --check FILE

Uploads nothing, pushes nothing, builds no dataset, reads no network and writes nothing
but the file `chain --out` names. It reads commits of this clone and the two records
(artifacts/release/manifest.json, artifacts/release/rehearsal.json) as commits hold them.

Why. Every archive of the bundle is named for the release commit, and every member has
the commit's id in its path and the commit's time as its mtime (scripts/release_bundle.py).
So when the holder is made again after any commit, every hash of the bundle moves, and the
dataset's too, because its card names the commit. A reader of two manifests sees that
everything changed and cannot see what changed. Two things follow. A real change of one
file cannot be told from the change of label. And records that were copied from the last
holder with the commit's id written over, or made before the last commit, are not caught
by anything short of the rebuild (`make release-manifest-check`, which builds the dataset
twice and is not part of `make validate`): `content_sha256` is checked from HEAD's tree,
and the hashes of the bundle beside it were not.

What moves is read from git, not from the manifests. For the release commit C and the
commit P that the manifest in C's own tree names (the last release before it), each
component of the bundle has moved in content if a member was added, removed or changed
between P and C, and in label alone if not.

The checks, at a holder of C (`holder_report`), each without gzip and without the dataset:
- the bundle (`bundle_problems`): the tar of every component is made again from C's tree
  and its hash is the manifest's `tar_sha256`, with the number of members; every archive
  is named for C. A bundle block of another commit fails here.
- the label (`relabel_problems`): a component that did not move in content, packed from
  C's files under P's name and P's time, has the `tar_sha256` P's manifest recorded. So
  the last manifest and this commit agree on every byte they share.
- staleness between the two manifests (`stale_problems`): with two commits, no archive
  name or hash of the old manifest is in the new, the dataset's digest and card differ,
  and no frozen file's hash moved or left. With one commit (records made again), the
  bundle and the dataset are the same.
- the dataset (`dataset_movement`): the files that moved, and for each whether a file of
  P with the same bytes moved in C. A file that was a copy of a file of P, whose source
  did not move while the builder and src/ did not either, must not have moved; and if
  nothing moved between P and C outside tests/, paper/ and .github/, the card alone moves.
- the times (`time_problems`): every lookup of a public state in the two records was
  made after C was committed and before the holder was; SLACK_S is for two clocks.
- the rehearsal (`rehearsal_problems`): what scripts/release_rehearsal.py --check holds,
  and four things it does not: the card line of the dry run names C, the branches and
  tags "at the commit" are the ones the recorded refs give, the archives "already
  released" are the ones the recorded releases give, and where the rehearsal says its
  comparison by bytes agrees with the one by listing, the manifest's lists are its lists.
- records made again (`remade_problems`): an earlier holder of the same commit recorded
  the same bundle and the same dataset.

At a commit that is not a holder (`expect_report`) the manifest in the tree is P's. The
report says what will move when the holder is made, and runs the label check and the
bundle check of P against it. It exits 0 when those hold: that HEAD has no holder is
`make release-holder-status`'s to say.

What these do not show. The gzip bytes are not made again (they take most of a minute
and depend on the zlib), nor the dataset: `make release-manifest-check` does both. The
lookups of public state cannot be made again. A record forged in every field, times
included, by someone who also rebuilt the tars passes here; what is caught is a record
that is stale, was edited in part, or was made at another commit.

`chain` writes the report of every holder in the first-parent history of a ref whose
two records have the present schemas, as a record that `chain --check` makes again from the
history. The record names the ref it ends at, so a holder made later does not change it.
"""

from __future__ import annotations

import argparse
import calendar
import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import evidence_growth_policy as egp  # noqa: E402
import release_bundle as rb  # noqa: E402
import release_holder as rh  # noqa: E402
import release_manifest as rm  # noqa: E402
import release_rehearsal as rr  # noqa: E402

SCHEMA = "lacuna-release-movement-chain/1"
MANIFEST_PATH, REHEARSAL_PATH = rm.RECORD_PATHS
# Seconds by which two machines' clocks may disagree: the commit may have been made on
# one and the lookups on another. A stale record is hours or days old.
SLACK_S = 300
# What scripts/build_dataset.py does not read: a change there alone moves the card only.
DATASET_BLIND = ("tests/", "paper/", ".github/")
# The dataset's builder and what it imports. If these did not move, a copy stays a copy.
BUILDER = ("scripts/build_dataset.py", "src/")
SHOWN = 8
_CARD = re.compile(r"^card built from lacuna commit ([0-9a-f]{7,40}); HEAD is ([0-9a-f]{7,40})$")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _commit_time(repo: Path, commit: str) -> int:
    return int(rb._git(repo, "show", "-s", "--format=%ct", commit).decode().strip())


def record_at(repo: Path, ref: str, rel: str) -> tuple[dict, bytes] | None:
    """A record as the commit holds it: the parsed file and its bytes, or None."""
    r = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "blob", f"{ref}:{rel}"], capture_output=True
    )
    if r.returncode != 0:
        return None
    try:
        rec = json.loads(r.stdout)
    except ValueError:
        return None
    return (rec, r.stdout) if isinstance(rec, dict) else None


def tree_of(repo: Path, commit: str) -> dict[str, tuple[str, str]]:
    """path -> (mode, blob id) of every file of a commit but the two records."""
    out = {}
    for rec in rb._git(repo, "ls-tree", "-r", "-z", "--full-tree", commit).split(b"\0"):
        if rec:
            meta, raw = rec.split(b"\t", 1)
            mode, _, blob = meta.decode().split()
            if raw.decode() not in rm.RECORD_PATHS:
                out[raw.decode()] = (mode, blob)
    return out


def ancestry(repo: Path, old: str, new: str) -> str:
    """Where `old` is for `new`: `same`, `ancestor`, `not-ancestor`, `absent` or `shallow`."""
    if old == new:
        return "same"
    if not rm._has_commit(repo, old):
        shallow = rb._git(repo, "rev-parse", "--is-shallow-repository").decode().strip()
        return "shallow" if shallow == "true" else "absent"
    r = subprocess.run(
        ["git", "-C", str(repo), "merge-base", "--is-ancestor", old, new], capture_output=True
    )
    return "ancestor" if r.returncode == 0 else "not-ancestor"


# The bundle, at the level of the tar -----------------------------------------------------


def component_members(c: dict) -> dict[str, list[str]]:
    """The members of each component of a commit read by release_bundle.read_commit."""
    files = c["files"]
    closed = {
        p
        for p, f in files.items()
        if rb._matches(p, rb.LICENSE_EXCEPTIONS) or rb._refused(f["blob"], f["data"])
    }
    return {name: rb.members(files, spec, closed) for name, spec in rb.COMPONENTS.items()}


def tar_sha256(c: dict, name: str, paths: list[str], commit: str, epoch: int) -> str:
    """The hash of a component's tar, packed under the name and the time of `commit`."""
    return _sha256(rb.make_tar(f"lacuna-{commit[:12]}-{name}", paths, c["files"], epoch))


def bundle_problems(repo: Path, manifest: dict, c: dict | None = None) -> list[str]:
    """Why the manifest's bundle is not the one its commit packs. No gzip, no dataset."""
    commit = manifest.get("commit")
    try:
        c = c or rb.read_commit(repo, commit)
        members = component_members(c)
        recorded = manifest["bundle"]["components"]
        files = manifest["bundle"]["files"]
    except (rb.BundleError, KeyError, TypeError) as e:
        return [f"the bundle of {str(commit)[:12]} cannot be read: {e}"]
    why = []
    if manifest.get("tree") != c["tree"] or manifest.get("source_date_epoch") != c["epoch"]:
        why.append(f"`tree` or `source_date_epoch` is not that of commit {commit[:12]}")
    if set(recorded) != set(members):
        why.append(f"the components are {sorted(recorded)}, and the bundle's are {sorted(members)}")
    for name in sorted(set(recorded) & set(members)):
        r = recorded[name]
        archive = f"lacuna-{commit[:12]}-{name}.tar.gz"
        if r.get("archive") != archive:
            why.append(f"{name}: the archive is {r.get('archive')}, not {archive}")
        if (files.get(r.get("archive")) or {}).get("sha256") != r.get("sha256"):
            why.append(f"{name}: the archive's hash is not the one the bundle's files list")
        if r.get("files") != len(members[name]):
            why.append(f"{name}: {r.get('files')} files recorded, {len(members[name])} packed")
        elif r.get("tar_sha256") != tar_sha256(c, name, members[name], commit, c["epoch"]):
            why.append(
                f"{name}: `tar_sha256` is not the tar commit {commit[:12]} packs: the bundle "
                "recorded is of another commit or was edited"
            )
    return why


def movement(old: dict, new: dict) -> dict[str, dict]:
    """For each component, the members added, removed and changed between two commits read."""
    was, now = component_members(old), component_members(new)
    out = {}
    for name in rb.COMPONENTS:
        a, b = set(was[name]), set(now[name])

        def key(c: dict, p: str) -> tuple[str, str]:
            return c["files"][p]["mode"], c["files"][p]["blob"]

        changed = sorted(p for p in a & b if key(old, p) != key(new, p))
        added, removed = sorted(b - a), sorted(a - b)
        out[name] = {
            "moved": "content" if (added or removed or changed) else "label",
            "added": added,
            "removed": removed,
            "changed": changed,
        }
    return out


def relabel_problems(old_manifest: dict, new: dict, moved: dict[str, dict]) -> list[str]:
    """Why a component that moved in label alone is not, under the old label, the old tar."""
    why = []
    commit, epoch = old_manifest.get("commit"), old_manifest.get("source_date_epoch")
    recorded = (old_manifest.get("bundle") or {}).get("components") or {}
    if not isinstance(commit, str) or not isinstance(epoch, int):
        return ["the earlier manifest has no commit or no source_date_epoch"]
    members = component_members(new)
    for name, m in moved.items():
        if m["moved"] != "label" or name not in recorded:
            continue
        if recorded[name].get("tar_sha256") != tar_sha256(new, name, members[name], commit, epoch):
            why.append(
                f"{name}: no member moved since {commit[:12]}, and packed under that commit's "
                f"name and time the tar is not the one its manifest recorded"
            )
    return why


# Two manifests ---------------------------------------------------------------------------


def stale_problems(old: dict, new: dict) -> list[str]:
    """Why `new` reads as a copy of `old`, or as records of one commit that disagree. No git."""
    why = []
    ob, nb = old.get("bundle") or {}, new.get("bundle") or {}
    od, nd = old.get("dataset") or {}, new.get("dataset") or {}
    if old.get("commit") == new.get("commit"):
        for part in ("tree", "content_sha256", "source_date_epoch", "bundle", "dataset"):
            if old.get(part) != new.get(part):
                why.append(
                    f"two manifests of {str(new.get('commit'))[:12]} differ in `{part}`: the "
                    "records were made again and the build is not the same"
                )
        return why
    names = sorted(set(ob.get("files") or {}) & set(nb.get("files") or {}))
    names = [n for n in names if n.endswith(".tar.gz")]
    if names:
        why.append(f"archives of the earlier commit are listed: {', '.join(names[:3])}")
    for name, c in sorted((nb.get("components") or {}).items()):
        o = (ob.get("components") or {}).get(name) or {}
        for k in ("sha256", "tar_sha256"):
            if c.get(k) is not None and c.get(k) == o.get(k):
                why.append(
                    f"{name}: `{k}` is the earlier commit's, and a member's path holds the "
                    "commit's id: the bundle recorded is stale"
                )
    for n in (rb.SUMS, rb.INDEX):
        a, b = (ob.get("files") or {}).get(n), (nb.get("files") or {}).get(n)
        if a is not None and a == b:
            why.append(f"{n} is the earlier commit's")
    if nd.get("digest") is not None and nd.get("digest") == od.get("digest"):
        why.append(
            "the dataset's digest is the earlier commit's, and its card names the commit "
            "that built it: the dataset recorded is stale"
        )
    oc = (od.get("listing") or {}).get(rm.CARD)
    if oc is not None and oc == (nd.get("listing") or {}).get(rm.CARD):
        why.append(f"the dataset's {rm.CARD} is the earlier commit's card")
    of, nf = ob.get("frozen") or {}, nb.get("frozen") or {}
    for path in sorted(of):
        if path not in nf:
            why.append(f"frozen file {path} is no longer in the commit")
        elif nf[path] != of[path]:
            why.append(f"frozen file {path} is not the file the earlier manifest recorded")
    return why


def dataset_movement(
    old: dict, new: dict, old_tree: dict | None, new_tree: dict | None
) -> tuple[dict, list[str]]:
    """The dataset files that moved between two manifests, what explains each, and what does not.

    The trees are `tree_of` the two commits, or None where a commit is not in the clone:
    then the files are listed and nothing is said of their sources.
    """
    a, b = old["dataset"]["listing"], new["dataset"]["listing"]
    moved = sorted(p for p in set(a) | set(b) if a.get(p) != b.get(p))
    rep: dict = {"moved": moved, "card_only": moved in ([], [rm.CARD])}
    why: list[str] = []
    if old_tree is None or new_tree is None:
        rep["sources"] = None
        return rep, why
    diff = sorted(p for p in set(old_tree) | set(new_tree) if old_tree.get(p) != new_tree.get(p))
    rest = [p for p in moved if p != rm.CARD]
    if rest and all(p.startswith(DATASET_BLIND) for p in diff):
        why.append(
            f"{len(rest)} dataset file(s) besides the card moved ({', '.join(rest[:3])}), and "
            f"nothing moved between the two commits outside {', '.join(DATASET_BLIND)}"
        )
    builder_moved = any(p.startswith(BUILDER) for p in diff)
    by_blob: dict[str, list[str]] = {}
    for path, (_, blob) in old_tree.items():
        by_blob.setdefault(blob, []).append(path)
    sources = {}
    for p in rest:
        was = by_blob.get((a.get(p) or {}).get("git_blob"), [])
        src_moved = [s for s in was if old_tree.get(s) != new_tree.get(s)]
        sources[p] = {"copy_of": sorted(was), "source_moved": bool(src_moved)}
        if was and not src_moved and not builder_moved:
            why.append(
                f"dataset file {p} was a copy of {sorted(was)[0]}, which did not move, and "
                "neither the builder nor src/ moved: the file should not have moved"
            )
    rep["sources"] = sources
    rep["builder_moved"] = builder_moved
    return rep, why


# The records of one holder ---------------------------------------------------------------


def _utc(text: object) -> int | None:
    try:
        return calendar.timegm(time.strptime(str(text), "%Y-%m-%dT%H:%M:%SZ"))
    except ValueError:
        return None


def lookups(manifest: dict, rehearsal: dict | None) -> dict[str, object]:
    """Every time a public state was read, by where the record holds it."""
    out = {}
    if isinstance(manifest.get("hub"), dict):
        out["manifest hub"] = manifest["hub"].get("checked_utc")
    for part in ("hub", "github"):
        if isinstance((rehearsal or {}).get(part), dict):
            out[f"rehearsal {part}"] = rehearsal[part].get("checked_utc")
    return out


def time_problems(
    manifest: dict, rehearsal: dict | None, committed: int, held: int | None
) -> list[str]:
    """Why a lookup was not made between the commit (`committed`) and its holder (`held`)."""
    why = []
    for where, text in lookups(manifest, rehearsal).items():
        at = _utc(text)
        if at is None:
            why.append(f"{where}: `checked_utc` is {text!r}, not a time")
        elif at < committed - SLACK_S:
            why.append(
                f"{where}: read at {text}, {committed - at} s before the release commit was "
                "made: the public state recorded is of an earlier time than the commit"
            )
        elif held is not None and at > held + SLACK_S:
            why.append(
                f"{where}: read at {text}, {at - held} s after the commit that holds it was made"
            )
    return why


def rehearsal_problems(manifest: dict, manifest_bytes: bytes, rehearsal: dict) -> list[str]:
    """What is wrong with a rehearsal read against a manifest, beyond the script's own check."""
    why = []
    commit = manifest["commit"]
    if rehearsal.get("schema") != rr.SCHEMA:
        return [f"the rehearsal's schema is {rehearsal.get('schema')!r}, not {rr.SCHEMA!r}"]
    if rehearsal.get("commit") != commit:
        why.append("the rehearsal and the manifest name different commits")
    if rehearsal.get("manifest_sha256") != _sha256(manifest_bytes):
        why.append("the manifest is not the one the rehearsal was read against")
    if rehearsal.get("uploaded") is not False:
        why.append("the rehearsal's `uploaded` is not false")
    d = rehearsal.get("dry_run")
    if isinstance(d, dict):
        if d.get("would_upload") != (not rr.dry_run_verdict(d, manifest["dataset"])):
            why.append("`would_upload` is not what the dry run's own lines give")
        m = _CARD.match(d.get("card") or "")
        if not m or not all(commit.startswith(g) for g in m.groups()):
            why.append(
                f"the dry run's card line is {d.get('card')!r}: it does not name "
                f"{commit[:7]} as the commit built and as HEAD"
            )
    hub, gh = rehearsal.get("hub"), rehearsal.get("github")
    hub = hub if isinstance(hub, dict) else {}
    gh = gh if isinstance(gh, dict) else {}
    try:
        want = rr.commands(manifest, hub or None, _sha256(manifest_bytes))
    except (KeyError, TypeError) as e:
        want = None
        why.append(f"the commands cannot be written from the manifest: {type(e).__name__}: {e}")
    if want is not None and rehearsal.get("commands") != want:
        why.append("the commands are not the ones the manifest and the Hub's state give")
    if "against_build" in hub and hub.get("agrees_with_comparison_by_listing") is True:
        mh = manifest.get("hub") if isinstance(manifest.get("hub"), dict) else {}
        for k in ("identical", "changed", "only_in_build", "only_on_hub"):
            if k in mh and mh[k] != hub["against_build"].get(k):
                why.append(
                    f"the rehearsal says its comparison with the Hub agrees with the one by "
                    f"listing, and `{k}` is not the manifest's"
                )
    if "branches" in gh and "tags" in gh:
        at = {
            "branches_at_commit": sorted(b for b, s in gh["branches"].items() if s == commit),
            "tags_at_commit": sorted(t for t, s in gh["tags"].items() if s == commit),
        }
        for k, v in at.items():
            if gh.get(k) != v:
                why.append(f"`{k}` is {gh.get(k)}, and the refs recorded give {v}")
    if "releases" in gh:
        try:
            held = {a["name"] for r in gh["releases"] for a in r["assets"]}
            archives = {c["archive"] for c in manifest["bundle"]["components"].values()}
        except (KeyError, TypeError) as e:
            why.append(f"the releases recorded cannot be read: {type(e).__name__}: {e}")
        else:
            if gh.get("archives_already_released") != sorted(archives & held):
                why.append(
                    "`archives_already_released` is not what the releases recorded and the "
                    "manifest's archives give"
                )
    return why


def remade_problems(repo: Path, holders: list[str], manifest: dict) -> list[str]:
    """Why an earlier holder of the same commit did not record the same build."""
    why = []
    for h in holders[1:]:
        got = record_at(repo, h, MANIFEST_PATH)
        if got is None or got[0].get("commit") != manifest.get("commit"):
            continue  # that holder's own records are that holder's to answer for
        why += [f"{h[:12]}: {w}" for w in stale_problems(got[0], manifest)]
    return why


def _short(m: dict[str, dict]) -> dict[str, dict]:
    """A movement with counts, and the first paths of each kind."""
    return {
        name: {
            "moved": c["moved"],
            **{k: len(c[k]) for k in ("added", "removed", "changed")},
            "paths": (c["added"] + c["removed"] + c["changed"])[:SHOWN],
        }
        for name, c in m.items()
    }


def _between(repo: Path, old_manifest: dict | None, commit: str, new: dict) -> tuple[dict, list]:
    """What moved from the commit the earlier manifest names to `commit`, and the label check."""
    rep: dict = {"previous": None, "previous_is": None, "components": None, "not_checked": []}
    if old_manifest is None or not isinstance(old_manifest.get("commit"), str):
        rep["not_checked"].append(
            "the release commit holds no earlier manifest: nothing to compare"
        )
        return rep, []
    prev = old_manifest["commit"]
    rep["previous"], rep["previous_is"] = prev, ancestry(repo, prev, commit)
    if old_manifest.get("schema") != rm.SCHEMA:
        rep["not_checked"].append(
            f"the earlier manifest's schema is {old_manifest.get('schema')!r}: not compared"
        )
        return rep, []
    if rep["previous_is"] in ("absent", "shallow"):
        rep["not_checked"].append(
            f"the earlier release commit {prev[:12]} is not in this clone "
            f"({rep['previous_is']}): what moved since cannot be told"
        )
        return rep, []
    why = []
    if rep["previous_is"] == "not-ancestor":
        why.append(
            f"the manifest in the release commit's tree names {prev[:12]}, which is not an "
            "ancestor of it: the records came from another history"
        )
    old = rb.read_commit(repo, prev)
    moved = movement(old, new)
    rep["components"] = _short(moved)
    why += [f"earlier manifest: {w}" for w in bundle_problems(repo, old_manifest, old)]
    why += relabel_problems(old_manifest, new, moved)
    return rep, why


def holder_report(repo: Path = ROOT, ref: str = "HEAD") -> dict:
    """Every check above for a holder, read from the commits: `problems` is empty if all hold."""
    head = rh.head_of(repo, ref)
    commit = rh.release_commit(repo, head)
    holders = rh.holders_of(repo, head)
    rep: dict = {"ref": head, "commit": commit, "holder": bool(holders), "problems": []}
    if not holders:
        return expect_report(repo, head)
    why = rep["problems"]
    got = record_at(repo, head, MANIFEST_PATH)
    if got is None or got[0].get("schema") != rm.SCHEMA:
        why.append(f"{head[:12]} holds no {MANIFEST_PATH} of schema {rm.SCHEMA}")
        return rep
    manifest, manifest_bytes = got
    if manifest.get("commit") != commit:
        why.append(
            f"the manifest names {str(manifest.get('commit'))[:12]} and {head[:12]} releases "
            f"{commit[:12]}"
        )
        return rep
    if manifest.get("content_sha256") != rm.content_digest(repo, commit):
        why.append("`content_sha256` is not the release commit's")
    new = rb.read_commit(repo, commit)
    why += bundle_problems(repo, manifest, new)
    earlier = record_at(repo, commit, MANIFEST_PATH)
    old_manifest = earlier[0] if earlier else None
    between, more = _between(repo, old_manifest, commit, new)
    rep.update(between)
    why += more
    if old_manifest is not None and old_manifest.get("schema") == rm.SCHEMA:
        why += stale_problems(old_manifest, manifest)
        there = rep["previous_is"] in ("ancestor", "not-ancestor", "same")
        try:
            rep["dataset"], more = dataset_movement(
                old_manifest,
                manifest,
                tree_of(repo, rep["previous"]) if there else None,
                tree_of(repo, commit),
            )
            why += more
        except (KeyError, TypeError, AttributeError) as e:
            why.append(f"the dataset listings cannot be compared: {type(e).__name__}: {e}")
    got = record_at(repo, head, REHEARSAL_PATH)
    rehearsal = got[0] if got else None
    if rehearsal is None:
        why.append(f"{head[:12]} holds no {REHEARSAL_PATH}")
    else:
        try:
            why += rehearsal_problems(manifest, manifest_bytes, rehearsal)
        except (KeyError, TypeError, AttributeError) as e:
            why.append(
                f"the rehearsal cannot be read against the manifest: {type(e).__name__}: {e}"
            )
    # The lookups are of the holder that made them: the oldest of this commit's holders
    # whose records are byte for byte these.
    made = head
    for h in holders[1:]:
        if all(
            (record_at(repo, h, p) or (None, None))[1] == (record_at(repo, head, p) or (None, 0))[1]
            for p in rm.RECORD_PATHS
        ):
            made = h
    why += time_problems(manifest, rehearsal, new["epoch"], _commit_time(repo, made))
    why += remade_problems(repo, holders, manifest)
    rep["problems"] = list(dict.fromkeys(why))
    return rep


def expect_report(repo: Path = ROOT, ref: str = "HEAD") -> dict:
    """At a commit with no holder: what will move when the holder is made, and what holds now."""
    head = rh.head_of(repo, ref)
    commit = rh.release_commit(repo, head)
    rep: dict = {"ref": head, "commit": commit, "holder": False, "problems": []}
    got = record_at(repo, commit, MANIFEST_PATH)
    new = rb.read_commit(repo, commit)
    between, why = _between(repo, got[0] if got else None, commit, new)
    rep.update(between)
    if got and got[0].get("schema") == rm.SCHEMA and rep["components"] is not None:
        frozen = (got[0].get("bundle") or {}).get("frozen") or {}
        for path, sha in sorted(frozen.items()):
            f = new["files"].get(path)
            if f is None:
                why.append(f"frozen file {path} is no longer in the commit")
            elif _sha256(f["data"]) != sha:
                why.append(f"frozen file {path} is not the file the earlier manifest recorded")
        old_tree, new_tree = tree_of(repo, rep["previous"]), tree_of(repo, commit)
        diff = sorted(
            p for p in set(old_tree) | set(new_tree) if old_tree.get(p) != new_tree.get(p)
        )
        rep["files_moved"] = len(diff)
        rep["dataset_expected"] = (
            "the card alone"
            if all(p.startswith(DATASET_BLIND) for p in diff)
            else "the card, and whatever the files that moved feed"
        )
    rep["problems"] = list(dict.fromkeys(why))
    return rep


def say_report(rep: dict, say=print) -> None:
    say(f"commit read: {rep['ref']}")
    say(f"release commit: {rep['commit']}")
    if rep.get("previous"):
        say(
            f"the release before it, by the manifest in its tree: {rep['previous']} "
            f"({rep['previous_is']})"
        )
    for name, c in (rep.get("components") or {}).items():
        if c["moved"] == "label":
            say(f"  {name}: no member moved; the hash moves with the commit's name and time alone")
        else:
            more = c["added"] + c["removed"] + c["changed"] - len(c["paths"])
            say(
                f"  {name}: content moved: {c['added']} added, {c['removed']} removed, "
                f"{c['changed']} changed: {', '.join(c['paths'])}"
                + (f" and {more} more" if more else "")
            )
    if "dataset" in rep:
        d = rep["dataset"]
        say(
            "  dataset: the card alone moved"
            if d["card_only"]
            else f"  dataset: {len(d['moved'])} file(s) moved: {', '.join(d['moved'][:SHOWN])}"
        )
    if "dataset_expected" in rep:
        say(
            f"  {rep['files_moved']} file(s) moved since; in the dataset, expect: "
            f"{rep['dataset_expected']}"
        )
    for w in rep.get("not_checked") or []:
        say(f"not checked: {w}")
    if not rep["holder"]:
        say(
            "this commit has no holder: every hash of the bundle and of the dataset will move "
            "when `make release-holder` makes one, for the reasons above"
        )
    if rep["problems"]:
        say("does not hold:")
        for w in rep["problems"]:
            say(f"  - {w}")
    else:
        say(
            "the holder's records are of this commit, by every check that needs no gzip and "
            "no dataset"
            if rep["holder"]
            else "the manifest in the tree and this commit agree on every component that did not "
            "move"
        )


# The chain of holders --------------------------------------------------------------------


def chain_holders(repo: Path, through: str) -> tuple[list[str], list[dict]]:
    """The holders in the first-parent history of a ref, oldest first, and those left out.

    A holder is left out when one of its records has an earlier schema: it was written
    under an earlier rule and is not held to this one.
    """
    log = rb._git(
        repo, "log", "--first-parent", "--format=%H", through, "--", *rm.RECORD_PATHS
    ).decode()
    out, left = [], []
    for h in log.split():
        if rh.release_commit(repo, h) == h:
            continue  # a merge or a commit of other work that also changed a record
        got = [record_at(repo, h, p) for p in rm.RECORD_PATHS]
        schemas = [g[0].get("schema") if g else None for g in got]
        if schemas == [rm.SCHEMA, rr.SCHEMA]:
            out.append(h)
        else:
            left.append({"holder": h, "schemas": schemas})
    return out[::-1], left[::-1]


def chain(repo: Path = ROOT, through: str = "HEAD") -> dict:
    end = rh.head_of(repo, through)
    rows = []
    holders, left_out = chain_holders(repo, end)
    for h in holders:
        rep = holder_report(repo, h)
        d = rep.get("dataset") or {}
        rows.append(
            {
                "holder": h,
                "commit": rep["commit"],
                "previous": rep.get("previous"),
                "previous_is": rep.get("previous_is"),
                "components": rep.get("components"),
                "dataset_moved": d.get("moved"),
                "not_checked": rep.get("not_checked") or [],
                "problems": rep["problems"],
            }
        )
    return {
        "schema": SCHEMA,
        "about": "Written by scripts/release_movement.py chain from the history of the commit "
        "below and from nothing else: for every holder on its first-parent line whose "
        f"records are {rm.SCHEMA} and {rr.SCHEMA}, the commit it releases, the release "
        "before it, which components of the bundle moved in content and which in label "
        "alone, the dataset files that moved, and every check of the holder that did not "
        "hold. No gzip was made and no dataset built. Nothing was uploaded. `left_out` are "
        "the holders whose records have an earlier schema: they are not held to these checks.",
        "through": end,
        "holders": rows,
        "left_out": left_out,
        "holders_with_problems": sum(1 for r in rows if r["problems"]),
    }


def chain_check(path: Path, repo: Path = ROOT) -> list[str]:
    try:
        payload, _ = egp.read_json_payload(path)
        rec = json.loads(payload)
        if rec.get("schema") != SCHEMA:
            return [f"schema is {rec.get('schema')!r}, not {SCHEMA!r}"]
        if ancestry(repo, rec["through"], rh.head_of(repo)) in ("absent", "shallow"):
            return []  # said by main: this clone does not hold the history
        fresh = chain(repo, rec["through"])
    except (OSError, ValueError, KeyError, rb.BundleError, rh.HolderError, egp.PolicyError) as e:
        return [f"{path.name}: {type(e).__name__}: {e}"]
    why = [f"`{k}` is not what the history gives" for k in fresh if rec.get(k) != fresh[k]]
    if payload != rm.manifest_bytes(rec):
        why.append("the payload is not in the form artifacts are written in")
    return why


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("command", nargs="?", choices=("report", "chain"), default="report")
    p.add_argument("--ref", default="HEAD", help="the commit to read (default HEAD)")
    p.add_argument("--json", action="store_true", help="print the report as JSON")
    p.add_argument("--through", default="HEAD", help="chain: the commit the chain ends at")
    p.add_argument("--out", type=Path, help="chain: write the record here")
    p.add_argument("--check", type=Path, metavar="FILE", help="chain: make FILE again and compare")
    a = p.parse_args(argv)
    try:
        if a.command == "chain":
            if a.check:
                why = chain_check(a.check)
                through = egp.read_json_representation(a.check).get("through", "")
                if not why and ancestry(ROOT, through, rh.head_of(ROOT)) in ("absent", "shallow"):
                    print(f"{a.check.name}: {through[:12]} is not in this clone: not checked")
                    return 0
                print("\n".join(why) if why else f"{a.check.name} is what the history gives")
                return 1 if why else 0
            rec = chain(ROOT, a.through)
            if a.out:
                a.out.parent.mkdir(parents=True, exist_ok=True)
                raw = rm.manifest_bytes(rec)
                packed = egp.dumps_compressed_exact(raw, egp.JSON_BYTES_SCHEMA, str(a.out))
                a.out.write_bytes(packed.encode())
            for r in rec["holders"]:
                moved = [n for n, c in (r["components"] or {}).items() if c["moved"] == "content"]
                print(
                    f"{r['holder'][:12]} holds {r['commit'][:12]}: content moved in "
                    f"{', '.join(moved) or 'nothing compared'}; {len(r['problems'])} problem(s)"
                )
            print(f"wrote {a.out}" if a.out else "nothing written (--out FILE)")
            return 0
        rep = holder_report(ROOT, a.ref)
    except (rb.BundleError, rh.HolderError, rm.ManifestError, OSError) as e:
        print(f"release-movement: {e}", file=sys.stderr)
        return 1
    if a.json:
        print(json.dumps(rep, indent=1, sort_keys=True))
    else:
        say_report(rep)
    return 1 if rep["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
