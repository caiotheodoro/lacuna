#!/usr/bin/env python3
"""Record what one commit releases: the bundle's archives and the dataset's files, by hash.

  uv run python scripts/release_manifest.py                # HEAD, into artifacts/release/
  uv run python scripts/release_manifest.py --hub          # also compare with the published dataset
  uv run python scripts/release_manifest.py --check        # exit 1 if the recorded commit does not
                                                           # build what the manifest says

Uploads nothing and has no code that could. It reads the Hub's public file listing when
`--hub` is given, with no key, and writes what came back with the time of the lookup; a
lookup that fails is written as an error and not as an answer.

The manifest is a function of the commit. The release bundle is planned from the commit's
tree (scripts/release_bundle.py). The dataset is built by the commit's own
scripts/build_dataset.py in a clean `git worktree` of that commit, never in the working
copy, so an uncommitted edit cannot reach it and the card names the commit and not
`-dirty`. Each is built twice, and the manifest is written only if the two builds agree
byte for byte; that is the determinism it claims, on one machine and one zlib.

The manifest of commit C is committed after C, so the commit that holds it is a later
one. `--check` rebuilds C, which must be in the clone's history.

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
SCHEMA = "lacuna-release-manifest/1"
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
        "equal byte for byte, on one machine. Nothing was uploaded by the script.",
        "commit": index["commit"],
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
    for part in ("commit", "tree", "source_date_epoch", "bundle", "dataset"):
        if recorded.get(part) != fresh[part]:
            why.append(f"{part} is not what commit {fresh['commit'][:12]} builds")
    if recorded.get("uploaded") is not False:
        why.append("`uploaded` is not false: this script uploads nothing")
    return why


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--ref", default="HEAD", help="the commit to describe (default HEAD)")
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--hub", action="store_true", help="compare with the published dataset")
    p.add_argument("--hub-revision", default=HUB_REVISION)
    p.add_argument("--check", action="store_true", help="verify --out; write nothing")
    a = p.parse_args(argv)
    try:
        if a.check:
            why = problems(a.out)
            print("\n".join(why) if why else f"{a.out.name} is what its commit builds")
            return 1 if why else 0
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
    return 0


if __name__ == "__main__":
    sys.exit(main())
