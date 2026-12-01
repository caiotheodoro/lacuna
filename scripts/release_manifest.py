#!/usr/bin/env python3
"""Record what one commit releases: the bundle's archives and the dataset's files, by hash.

  uv run python scripts/release_manifest.py                # HEAD, into artifacts/release/
  uv run python scripts/release_manifest.py --hub          # also compare with the published dataset
  uv run python scripts/release_manifest.py --check        # exit 1 if the recorded commit does not
                                                           # build what the manifest says, or
                                                           # HEAD is not that commit's content
  uv run python scripts/release_manifest.py --tip          # the second half alone: no rebuild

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
manifest's commit and carry the manifest's hash) and in no other file.
`content_sha256` is the hash of C's file listing (mode, blob id, path) without those two
paths (RECORD_PATHS). The same hash of HEAD must equal it, which `tip_problems` checks
from HEAD alone,
so a shallow clone can check it. A commit made on top of the holder that changes any
other file fails it, and so does a manifest committed together with another change: the
manifest is then of a commit that is not the tip, and is regenerated. Archives are named
for C, a release is tagged at C, and no archive carries a manifest (scripts/
release_bundle.py, NOT_PACKED): the one in C's own tree describes an earlier commit.

`--check` rebuilds C, which must be in the clone's history, and then checks the tip.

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
# read against it. The same two paths are the ones no archive carries.
RECORD_PATHS = rb.NOT_PACKED
# /2 hashed the listing without the manifest alone; /3 leaves out both records (D150).
SCHEMA = "lacuna-release-manifest/3"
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
    """One hash for every file of a commit but the two records about it: mode, blob id, path."""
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
        "commit that holds this file is a later one: it is the commit below plus "
        f"{' and '.join(RECORD_PATHS)} and no other change, and content_sha256 is what "
        "holds it to that.",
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
    """The files other than the two records that differ between two commits, if both are here."""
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
        "and commit the manifest alone, or with the rehearsal read against it."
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
    a = p.parse_args(argv)
    try:
        if a.tip:
            why = tip_problems(a.out)
            print("\n".join(why) if why else f"{a.out.name} names the content of HEAD")
            return 1 if why else 0
        if a.check:
            why = problems(a.out) + tip_problems(a.out)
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
