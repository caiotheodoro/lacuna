#!/usr/bin/env python3
"""Record what one commit releases: the bundle's archives and the dataset's files, by hash.

  uv run python scripts/release_manifest.py                # HEAD, into artifacts/release/
  uv run python scripts/release_manifest.py --hub          # also compare with the published dataset
  uv run python scripts/release_manifest.py --check        # exit 1 if the recorded commit does not
                                                           # build what the manifest says, or
                                                           # HEAD is not that commit's content
  uv run python scripts/release_manifest.py --tip          # the second half alone: no rebuild
  uv run python scripts/release_manifest.py --bundle release   # exit 1 if a built release/ is
                                                           # not the one the manifest lists

Uploads nothing and has no code that could. It reads the Hub's public file listing when
`--hub` is given, with no key, and writes what came back with the time of the lookup; a
lookup that fails is written as an error and not as an answer.

The manifest is a function of the commit. The release bundle is planned from the commit's
tree (scripts/release_bundle.py). The dataset is built by the commit's own
scripts/build_dataset.py in a clean `git worktree` of that commit, never in the working
copy, so an uncommitted edit cannot reach it and the card names the commit and not
`-dirty`. Each is built twice, and the manifest is written only if the two builds agree
byte for byte; that is the determinism it claims, on one machine and one zlib.

Which commit the manifest names. A commit cannot hold its own manifest: the file would
have to carry the id of a commit that contains the file. So the manifest names the
release commit C and is committed in the next commit, the holder. The rule that makes
"the manifest at the tip is the tip's" true is that the holder is C plus the records
about C: its tree differs from C's in artifacts/release/manifest.json, in
artifacts/release/rehearsal.json (scripts/release_rehearsal.py, which must name the
manifest's commit and carry the manifest's hash), in artifacts/release/walk.json
(scripts/release_walk.py: the commands of the rehearsal run at a holder, which a commit
after the holder adds, D162) and in no other file.
`content_sha256` is the hash of C's file listing (mode, blob id, path) without those three
paths (RECORD_PATHS). The same hash of HEAD must equal it, which `tip_problems` checks
from HEAD alone,
so a shallow clone can check it. A commit made on top of the holder that changes any
other file fails it, and so does a manifest committed together with another change: the
manifest is then of a commit that is not the tip, and is regenerated. Archives are named
for C, a release is tagged at C, and no archive carries a manifest (scripts/
release_bundle.py, NOT_PACKED): the one in C's own tree describes an earlier commit.

What the content hash does not say, and three checks that do (D152). Each reads only what
the clone has, and says so when it has too little.
- The history. A branch that is rebased or squashed keeps every file and loses C: the
  manifest then names a commit no reader of the branch can fetch, the archives are named
  for it, and the content hash still agrees. `history_problems` fails unless C is an
  ancestor of HEAD. In a shallow clone that does not reach C it cannot tell and passes;
  `--tip` prints that it was not checked.
- The working copy. The checks read the manifest on disk and compare it with HEAD's
  tree, so a regenerated manifest that was never committed would pass in the directory
  it was made in while HEAD still holds the old one. `worktree_problems` fails unless
  the file on disk is the one HEAD holds.
- The tag. A release is tagged at C, and a holder has C's content under another id: a tag
  there gives a source archive that carries the records and a commit id no archive is
  named for. `tag_problems` fails on a tag of this clone that is at a commit with C's
  content and is not C. It reads the clone's tags, not the remote's.

`--check` rebuilds C, which must be in the clone's history, and then checks the tip.
`--bundle DIR` holds a built release folder to the manifest's list of the bundle's files,
by name and hash: a folder built at the holder is named for the holder and is refused.

Whether a credential for the Hub was present is recorded as a yes or no from the
environment's variable names and the token file's existence. No value is read.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import release_bundle as rb  # noqa: E402

OUT = ROOT / "artifacts" / "release" / "manifest.json"
MANIFEST_PATH = "artifacts/release/manifest.json"
# What a holder commit may add to the commit it describes: the manifest and the rehearsal
# read against it, and after them the walk of the rehearsal's commands at the holder. The
# same three paths are the ones no archive carries.
RECORD_PATHS = rb.NOT_PACKED
WALK_PATH = "artifacts/release/walk.json"
# /2 hashed the listing without the manifest alone; /3 leaves out both records (D150); /4
# leaves out the walk as well (D162).
SCHEMA = "lacuna-release-manifest/4"
REPO = "caiotheodoro/lacuna-capture-histories"
HUB = "https://huggingface.co"
HUB_REVISION = "v1.0.0"
CARD = "README.md"
TOKEN_VARS = ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN", "HUGGINGFACEHUB_API_TOKEN")


class ManifestError(Exception):
    pass


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git_blob(data: bytes) -> str:
    """The id git gives these bytes as a blob: what the Hub lists for a file not in LFS."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def folder_files(folder: Path) -> dict[str, dict]:
    """Every file of a folder by POSIX path: SHA-256, size and git blob id."""
    out = {}
    for p in sorted(folder.rglob("*"), key=lambda p: p.relative_to(folder).as_posix().encode()):
        if p.is_file():
            data = p.read_bytes()
            out[p.relative_to(folder).as_posix()] = {
                "sha256": _sha256(data),
                "bytes": len(data),
                "git_blob": git_blob(data),
            }
    return out


def digest(files: dict[str, dict]) -> str:
    """One hash for a file set: of the `sha256  path` lines in byte order of path."""
    return _sha256("".join(f"{f['sha256']}  {p}\n" for p, f in files.items()).encode())


def content_digest(repo: Path | None = None, ref: str = "HEAD") -> str:
    """One hash for every file of a commit but the records about it: mode, blob id, path."""
    listing = rb._git(repo or ROOT, "ls-tree", "-r", "-z", "--full-tree", f"{ref}^{{commit}}")
    skip = {p.encode() for p in RECORD_PATHS}
    keep = [r for r in listing.split(b"\0") if r and r.split(b"\t", 1)[1] not in skip]
    return _sha256(b"".join(r + b"\0" for r in keep))


def bundle_record(index: dict, archives: dict[str, bytes]) -> dict:
    made = rb.outputs(index, archives)
    return {
        "files": {n: {"sha256": _sha256(b), "bytes": len(b)} for n, b in sorted(made.items())},
        "components": {
            name: {k: c[k] for k in ("archive", "sha256", "tar_sha256", "files", "targets")}
            for name, c in index["components"].items()
        },
        "frozen": {p: f["sha256"] for p, f in index["files"].items() if f["frozen"]},
    }


def build_dataset_at(repo: Path, commit: str) -> dict[str, dict]:
    """The files of the dataset the commit's own builder writes, in a clean worktree of it."""
    with tempfile.TemporaryDirectory(prefix="lacuna-manifest-") as tmp:
        tree = Path(tmp) / "tree"
        rb._git(repo, "worktree", "add", "--detach", "--force", str(tree), commit)
        try:
            r = subprocess.run(
                [sys.executable, str(tree / "scripts" / "build_dataset.py")],
                cwd=tree,
                env={**os.environ, "PYTHONPATH": str(tree / "src")},
                capture_output=True,
                text=True,
            )
            if r.returncode != 0:
                tail = (r.stderr.strip().splitlines() or ["no output"])[-1]
                raise ManifestError(f"the dataset does not build at {commit[:12]}: {tail}")
            return folder_files(tree / "dataset")
        finally:
            rb._git(repo, "worktree", "remove", "--force", str(tree))


def credentials_present(env: dict[str, str] | None = None, home: Path | None = None) -> bool:
    """Whether a Hub token is configured. Reads names and a file's existence, never a value."""
    env = os.environ if env is None else env
    home = Path.home() if home is None else home
    hf_home = Path(env.get("HF_HOME") or home / ".cache" / "huggingface")
    return any(env.get(v) for v in TOKEN_VARS) or (hf_home / "token").is_file()


def _get(url: str) -> object:
    req = urllib.request.Request(url, headers={"User-Agent": "lacuna-release-manifest"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def hub_listing(repo: str, revision: str, get=_get) -> dict:
    """The published revision's files, as the Hub lists them: path -> blob id, LFS hash, size."""
    files, url = {}, f"{HUB}/api/datasets/{repo}/tree/{revision}?recursive=1"
    rows = get(url)
    if not isinstance(rows, list) or len(rows) >= 1000:
        raise ManifestError("the Hub's listing is not a complete list of files")
    for row in rows:
        if row["type"] == "file":
            files[row["path"]] = {
                "git_blob": row["oid"],
                "bytes": (row.get("lfs") or row)["size"],
                "lfs_sha256": (row.get("lfs") or {}).get("oid"),
            }
    return files


def compare(local: dict[str, dict], hub: dict[str, dict], ignore: tuple[str, ...] = ()) -> dict:
    """Which files of a build are the published ones. `.gitattributes` is the Hub's own."""

    def same(p: str) -> bool:
        h, f = hub[p], local[p]
        return h["lfs_sha256"] == f["sha256"] if h["lfs_sha256"] else h["git_blob"] == f["git_blob"]

    both = sorted(set(local) & set(hub))
    return {
        "identical": sorted(p for p in both if same(p)),
        "changed": sorted(p for p in both if not same(p)),
        "only_in_build": sorted(set(local) - set(hub)),
        "only_on_hub": sorted(set(hub) - set(local) - set(ignore)),
    }


def hub_record(local: dict[str, dict], repo: str, revision: str, get=_get) -> dict:
    rec = {
        "repo": repo,
        "revision": revision,
        "checked_utc": time.strftime("%FT%TZ", time.gmtime()),
    }
    try:
        listing = hub_listing(repo, revision, get)
    except (OSError, ValueError, KeyError, ManifestError, urllib.error.URLError) as e:
        return {**rec, "error": f"{type(e).__name__}: {e}"}
    diff = compare(local, listing, ignore=(".gitattributes",))
    return {
        **rec,
        "files_on_hub": len(listing),
        "counts": {k: len(v) for k, v in diff.items()},
        **diff,
    }


def plan(repo: Path = ROOT, ref: str = "HEAD") -> dict:
    """The manifest of `ref`, without the Hub comparison. Builds everything twice."""
    index, archives = rb.plan(repo, ref)
    bundle = bundle_record(index, archives)
    again = bundle_record(*rb.plan(repo, ref))
    if bundle != again:
        raise ManifestError("two builds of the release bundle differ")
    dataset = build_dataset_at(repo, index["commit"])
    if dataset != build_dataset_at(repo, index["commit"]):
        raise ManifestError("two builds of the dataset differ")
    return {
        "schema": SCHEMA,
        "about": "Written by scripts/release_manifest.py from the commit below. Hashes are "
        "SHA-256 unless named git_blob. Each part was built twice and the two builds were "
        "equal byte for byte, on one machine. Nothing was uploaded by the script. The "
        "commit that holds this file is a later one: it is the commit below plus the "
        f"records about it ({', '.join(RECORD_PATHS)}) and no other change, and "
        "content_sha256 is what holds it to that.",
        "commit": index["commit"],
        "content_sha256": content_digest(repo, index["commit"]),
        "tree": index["tree"],
        "source_date_epoch": index["source_date_epoch"],
        "builds_compared": 2,
        "uploaded": False,
        "bundle": bundle,
        "dataset": {
            "repo": REPO,
            "files": len(dataset),
            "bytes": sum(f["bytes"] for f in dataset.values()),
            "digest": digest(dataset),
            # The card names the commit that built it, so it differs at every commit. This
            # is the hash to hold a later build to when no source of the dataset changed.
            "digest_without_card": digest({p: f for p, f in dataset.items() if p != CARD}),
            "listing": dataset,
        },
    }


def manifest_bytes(m: dict) -> bytes:
    return (json.dumps(m, indent=1, sort_keys=True) + "\n").encode()


def problems(path: Path = OUT, repo: Path = ROOT) -> list[str]:
    """What differs between a manifest and a rebuild of the commit it names."""
    try:
        recorded = json.loads(path.read_text())
        if recorded.get("schema") != SCHEMA:
            return [f"schema is {recorded.get('schema')!r}, not {SCHEMA!r}"]
        fresh = plan(repo, recorded["commit"])
    except (OSError, ValueError, KeyError, ManifestError, rb.BundleError) as e:
        return [f"{path.name}: {e}"]
    why = []
    for part in ("commit", "tree", "content_sha256", "source_date_epoch", "bundle", "dataset"):
        if recorded.get(part) != fresh[part]:
            why.append(f"{part} is not what commit {fresh['commit'][:12]} builds")
    if recorded.get("uploaded") is not False:
        why.append("`uploaded` is not false: this script uploads nothing")
    return why


def _changed(repo: Path, commit: str, head: str) -> list[str] | None:
    """The files other than the records that differ between two commits, if both are here."""
    r = subprocess.run(
        ["git", "-C", str(repo), "diff", "--name-only", "-z", commit, head, "--"],
        capture_output=True,
    )
    if r.returncode != 0:
        return None
    return sorted(p for p in r.stdout.decode().split("\0") if p and p not in RECORD_PATHS)


def tip_problems(path: Path = OUT, repo: Path | None = None) -> list[str]:
    """Why HEAD is not the commit the manifest names plus its records. Rebuilds nothing.

    Reads HEAD's tree and nothing older, so it answers in a shallow clone. The files that
    differ are listed only when the named commit is in the clone.
    """
    repo = repo or ROOT
    try:
        recorded = json.loads(path.read_text())
        if recorded.get("schema") != SCHEMA:
            return [f"schema is {recorded.get('schema')!r}, not {SCHEMA!r}"]
        commit, want = recorded.get("commit"), recorded.get("content_sha256")
        if not isinstance(commit, str) or not isinstance(want, str):
            return [f"{path.name}: no commit or no content_sha256"]
        head = rb._git(repo, "rev-parse", "--verify", "HEAD^{commit}").decode().strip()
        got = content_digest(repo, head)
    except (OSError, ValueError, rb.BundleError) as e:
        return [f"{path.name}: {e}"]
    if got == want:
        return []
    changed = _changed(repo, commit, head)
    if changed is None:
        what = "that commit is not in this clone, so the files that differ are not listed"
    elif not changed:
        what = "no other file differs, so content_sha256 is not that commit's"
    else:
        more = f" and {len(changed) - 5} more" if len(changed) > 5 else ""
        what = f"{len(changed)} other file(s) differ: {', '.join(changed[:5])}{more}"
    return [
        f"{path.name} names commit {commit[:12]}, and HEAD ({head[:12]}) is not that commit "
        f"plus the manifest: {what}. Run `make release-manifest` at the commit to release "
        "and commit the manifest alone, or with the rehearsal read against it; the walk "
        "of the holder goes in a commit after it."
    ]


def _has_commit(repo: Path, commit: str) -> bool:
    r = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "-e", f"{commit}^{{commit}}"], capture_output=True
    )
    return r.returncode == 0


def _named(path: Path, repo: Path) -> tuple[dict, str]:
    """The manifest and HEAD's id, for the checks that follow `tip_problems`."""
    recorded = json.loads(path.read_text())
    if not isinstance(recorded.get("commit"), str):
        raise ValueError("no commit")
    head = rb._git(repo, "rev-parse", "--verify", "HEAD^{commit}").decode().strip()
    return recorded, head


def history_state(path: Path = OUT, repo: Path | None = None) -> str:
    """Where the commit the manifest names is: `ancestor`, `not-ancestor`, `absent`, `shallow`.

    `shallow` is a clone cut off before the commit: its absence there says nothing.
    """
    repo = repo or ROOT
    recorded, head = _named(path, repo)
    commit = recorded["commit"]
    if not _has_commit(repo, commit):
        shallow = rb._git(repo, "rev-parse", "--is-shallow-repository").decode().strip()
        return "shallow" if shallow == "true" else "absent"
    r = subprocess.run(
        ["git", "-C", str(repo), "merge-base", "--is-ancestor", commit, head], capture_output=True
    )
    return "ancestor" if r.returncode == 0 else "not-ancestor"


def history_problems(path: Path = OUT, repo: Path | None = None) -> list[str]:
    """Why the commit the manifest names is not one a reader of HEAD's history can fetch."""
    try:
        state = history_state(path, repo)
        commit = json.loads(path.read_text())["commit"]
    except (OSError, ValueError, rb.BundleError) as e:
        return [f"{path.name}: {e}"]
    if state in ("ancestor", "shallow"):
        return []
    what = (
        "is in this clone and is not an ancestor of HEAD"
        if state == "not-ancestor"
        else "is not in this clone, which is not a shallow one"
    )
    return [
        f"{path.name} names commit {commit[:12]}, which {what}: the history was rewritten "
        "after the manifest was made (a rebase, a squash, a cherry-pick), or the manifest "
        "came from another branch. The files may be the same; the commit the archives are "
        "named for is not in this history. Run `make release-manifest` again and commit it "
        "alone."
    ]


def worktree_problems(path: Path = OUT, repo: Path | None = None) -> list[str]:
    """Why the manifest on disk is not the one HEAD holds, for a path inside the repository."""
    repo = repo or ROOT
    try:
        rel = path.resolve().relative_to(repo.resolve()).as_posix()
    except ValueError:
        return [f"{path} is not in {repo}"]
    r = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "blob", f"HEAD:{rel}"], capture_output=True
    )
    if r.returncode != 0:
        return [f"HEAD holds no {rel}: the manifest on disk was not committed"]
    try:
        on_disk = path.read_bytes()
    except OSError as e:
        return [f"{path.name}: {e}"]
    if on_disk != r.stdout:
        return [
            f"{rel} on disk is not the file HEAD holds: it was written and not committed, "
            "and what is checked here is not what a clone of HEAD would check"
        ]
    return []


def tag_problems(path: Path = OUT, repo: Path | None = None) -> list[str]:
    """The tags of this clone that sit on a holder: the release commit's content, another id."""
    repo = repo or ROOT
    try:
        recorded, _ = _named(path, repo)
        commit, want = recorded["commit"], recorded.get("content_sha256")
        refs = rb._git(
            repo, "for-each-ref", "--format=%(refname:short) %(objectname)", "refs/tags"
        ).decode()
        why = []
        for line in refs.splitlines():
            name, _, obj = line.rpartition(" ")
            r = subprocess.run(
                ["git", "-C", str(repo), "rev-parse", "--verify", "--quiet", f"{obj}^{{commit}}"],
                capture_output=True,
                text=True,
            )
            at = r.stdout.strip()
            if r.returncode != 0 or at == commit:
                continue  # a tag of a tree or a blob, or the tag of the release commit
            if content_digest(repo, at) == want:
                why.append(
                    f"tag {name} is at {at[:12]}, which holds the manifest of {commit[:12]} "
                    f"and is not that commit: a release is tagged at {commit[:12]}, the "
                    "commit the archives are named for"
                )
        return why
    except (OSError, ValueError, rb.BundleError) as e:
        return [f"{path.name}: {e}"]


def bundle_problems(folder: Path, path: Path = OUT) -> list[str]:
    """What differs between a built release folder and the manifest's list of the bundle's files.

    Reads no commit: the folder is held to the hashes the manifest carries, so archives
    built at the holder, which are named for the holder, are refused by name.
    """
    try:
        recorded = json.loads(path.read_text())
        want = recorded["bundle"]["files"]
        commit = recorded["commit"]
        have = {p.name: p for p in folder.iterdir()}
    except (OSError, ValueError, KeyError, TypeError) as e:
        return [f"{path.name} or {folder}: {type(e).__name__}: {e}"]
    why = []
    for name in sorted(set(want) | set(have)):
        if name not in want:
            why.append(f"{name} is not a file of the bundle of commit {commit[:12]}")
        elif name not in have or not have[name].is_file():
            why.append(f"{name} is missing")
        elif _sha256(have[name].read_bytes()) != want[name]["sha256"]:
            why.append(f"{name} is not the file the manifest lists for commit {commit[:12]}")
    return why


def all_tip_problems(path: Path = OUT, repo: Path | None = None) -> list[str]:
    """Every check of the tip that needs no rebuild: content, history, working copy, tags."""
    repo = repo or ROOT
    why = tip_problems(path, repo)
    if why:
        return why  # the others read a manifest this one has refused
    inside = path.resolve().is_relative_to(repo.resolve())
    return [
        *history_problems(path, repo),
        *(worktree_problems(path, repo) if inside else []),
        *tag_problems(path, repo),
    ]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--ref", default="HEAD", help="the commit to describe (default HEAD)")
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--hub", action="store_true", help="compare with the published dataset")
    p.add_argument("--hub-revision", default=HUB_REVISION)
    p.add_argument("--check", action="store_true", help="verify --out; write nothing")
    p.add_argument(
        "--tip", action="store_true", help="verify that --out is HEAD's; no rebuild, no write"
    )
    p.add_argument(
        "--bundle", type=Path, metavar="DIR", help="verify a built release folder against --out"
    )
    a = p.parse_args(argv)
    try:
        if a.bundle:
            why = bundle_problems(a.bundle, a.out)
            print("\n".join(why) if why else f"{a.bundle} is the bundle {a.out.name} lists")
            return 1 if why else 0
        if a.tip:
            why = all_tip_problems(a.out)
            if why:
                print("\n".join(why))
                return 1
            named = json.loads(a.out.read_text())["commit"]
            print(f"{a.out.name} names the content of HEAD")
            print(f"release commit (tag it, archives are named for it): {named}")
            if history_state(a.out) == "shallow":
                print(
                    "this clone is shallow and does not reach that commit: its place in "
                    "the history was not checked"
                )
            else:
                print("it is an ancestor of HEAD; HEAD adds only the records about it")
            return 0
        if a.check:
            why = problems(a.out) + all_tip_problems(a.out)
            print("\n".join(why) if why else f"{a.out.name} is what its commit builds, at HEAD")
            return 1 if why else 0
        if a.out.resolve() == OUT.resolve() and content_digest(ref=a.ref) != content_digest():
            # The committed manifest is the tip's. One of another commit goes elsewhere.
            raise ManifestError(
                f"{a.ref} is not HEAD's content, and {MANIFEST_PATH} is the manifest of the "
                "tip: give --out for the manifest of another commit"
            )
        m = plan(ref=a.ref)
    except (ManifestError, rb.BundleError) as e:
        print(f"release-manifest: {e}", file=sys.stderr)
        return 1
    m["hub_credentials_present"] = credentials_present()
    if a.hub:
        m["hub"] = hub_record(m["dataset"]["listing"], REPO, a.hub_revision)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_bytes(manifest_bytes(m))
    stale_walk = ROOT / WALK_PATH
    if a.out.resolve() == OUT.resolve() and stale_walk.is_file():
        # It names the holder of another manifest, and a holder may remove it (RECORD_PATHS).
        stale_walk.unlink()
        print(
            f"removed {WALK_PATH}: it is the walk of an earlier holder (commit the removal "
            "with the manifest; `make release-walk` at the new holder writes the next)"
        )
    print(f"commit {m['commit']}")
    for c in m["bundle"]["components"].values():
        print(f"{c['sha256']}  {c['archive']}")
    d = m["dataset"]
    print(f"{d['digest']}  dataset/ ({d['files']} files, {d['bytes']} bytes)")
    if "hub" in m:
        h = m["hub"]
        print(f"hub {h['revision']}: {h.get('error') or h['counts']}")
    print(f"wrote {a.out}; nothing was uploaded")
    if a.out.resolve() == OUT.resolve():
        print(f"commit it alone: the commit that holds it is {m['commit'][:12]} plus this file")
    return 0


if __name__ == "__main__":
    sys.exit(main())
