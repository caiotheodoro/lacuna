#!/usr/bin/env python3
"""Pack one commit of this repository into release archives, with checksums and an index.

  uv run python scripts/release_bundle.py                 # HEAD into release/ (gitignored)
  uv run python scripts/release_bundle.py --ref paper-v2.2 --out /tmp/rel
  uv run python scripts/release_bundle.py --check release # exit 1 if the folder is not that build

Uploads nothing and has no code that could: the output is a folder a person attaches to a
GitHub release or pushes to a Hugging Face repository by hand.

The bundle is a function of the commit and of nothing else. Files are read from the
commit's tree as git stores them (`git cat-file`), never from the working copy, so an
uncommitted edit, an ignored file or a checkout filter cannot reach an archive. Every
member has the commit's time as its mtime, owner and group 0 with no name, and mode 0644
or 0755 as git records it; members are in byte order of their path; the gzip header
holds no time and no name. Two builds of one commit give the same tar bytes on any
machine. The gzip bytes are also the same wherever the same zlib is used; another zlib
may compress differently, so the index records the SHA-256 of the tar before compression
beside that of the .tar.gz, and `--check` says which of the two differs.

What is written, into --out:

  lacuna-<commit12>-<component>.tar.gz   one per component in COMPONENTS
  RELEASE-INDEX.json                     the commit, each archive and each file with its
                                         SHA-256, size and git blob id
  RELEASE-INDEX.md                       the same archives as a table to paste in a release
  SHA256SUMS                             of every other file; `sha256sum -c SHA256SUMS`

Before anything is written, every file of the commit is scanned with the pattern of
`make privacy-gate`, read from the Makefile so the two cannot drift; a hit stops the build.

What may go to Hugging Face. Two rules the dataset already lives under apply to any
component marked for it, and the build stops if such a component holds a file that breaks
one. NOTICE excepts model-generated text from Apache-2.0 (the `transcript` fields of the
episode files, and study 5's recorded sessions): such a file is marked
`license_exception`. And the dataset's own privacy gate (scripts/validate_dataset.py:
hosts, addresses, home paths, reasoning text) is stricter than `make privacy-gate`: a file
it refuses as it stands is marked `dataset_gate_refuses`. `artifacts-open` is `artifacts`
without either kind; nothing is redacted to fit, a file ships byte for byte or not at all.
Those files are public in the code repository and stay in the archives marked for GitHub
only. The Hugging Face dataset itself is built by scripts/build_dataset.py; this script
does not replace it.
"""

from __future__ import annotations

import argparse
import fnmatch
import gzip
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import validate_dataset as gate  # noqa: E402  (standard library only)

OUT = ROOT / "release"
SCHEMA = "lacuna-release-index/1"
INDEX = "RELEASE-INDEX.json"
INDEX_MD = "RELEASE-INDEX.md"
SUMS = "SHA256SUMS"

# In every archive but an open one, so each stands alone with its licence and its
# citation. The dataset's gate refuses these four as they stand (the licence's own URL,
# the owner's name), so an open archive has none: its licence is the index's `license`.
COMMON = ("LICENSE", "NOTICE", "CITATION.cff", "README.md")

# NOTICE's two exceptions to Apache-2.0, as path patterns (fnmatch: `*` crosses `/`).
LICENSE_EXCEPTIONS = (
    "artifacts/episodes/*/episodes.jsonl",
    "artifacts/study5/pools/*/transcripts.jsonl",
    "artifacts/study5/pools/*/sessions.json",
)

# The files AGENTS.md rule 1 and the study-5 seal hold fixed. Listed in the index so a
# release says which hashes are the registered ones; the script only reads them.
FROZEN = (
    "docs/PRE-REGISTRATION.md",
    "docs/PREREG-*.md",
    "rig/*",
    "scripts/study5_lib.py",
    "scripts/study5_posthoc3.py",
)

# The records scripts/release_manifest.py and scripts/release_rehearsal.py write about a
# commit. They are committed after the commit they describe, so the copies in a commit's
# tree describe an earlier commit and never this one. No archive carries them: unpacked
# beside archives named for this commit they would read as its manifest and its rehearsal
# (D148, D149, D150). The index lists them under `files` with no component. The third is
# the walk of the commands at a holder (scripts/release_walk.py, D162): it names the
# holder, which exists only after the first two are committed.
NOT_PACKED = (
    "artifacts/release/manifest.json",
    "artifacts/release/rehearsal.json",
    "artifacts/release/walk.json",
)

# name -> (what it is, patterns, where it may go). `source` is the whole commit but for
# NOT_PACKED; the others are parts of it for a reader who wants one thing.
COMPONENTS: dict[str, dict] = {
    "source": {
        "about": "Every file of the commit: code, tests, scripts, rig, docs, paper, artifacts. "
        "Not artifacts/release/manifest.json: the copy a commit holds describes an earlier "
        "commit, and this commit's is published beside the archives.",
        "include": ("*",),
        "targets": ("github-release",),
    },
    "artifacts": {
        "about": "artifacts/ and MEASUREMENT_CARD.json: every result file a number is read from.",
        "include": ("artifacts/*", "MEASUREMENT_CARD.json"),
        "targets": ("github-release",),
    },
    "artifacts-open": {
        "about": "`artifacts` without the files NOTICE excepts from Apache-2.0 (model output) "
        "and without those the dataset's privacy gate refuses as they stand, which "
        "include LICENSE, NOTICE, CITATION.cff and README.md: the licence is Apache-2.0.",
        "include": ("artifacts/*", "MEASUREMENT_CARD.json"),
        "open_only": True,
        "targets": ("github-release", "huggingface"),
    },
    "paper-source": {
        "about": "paper/: the LaTeX source, tables, figures and build manifest. The PDF is "
        "not committed and is not here; `make paper` builds it.",
        "include": ("paper/*",),
        "targets": ("github-release",),
    },
    "registrations": {
        "about": "The pre-registrations and the decision log, as committed.",
        "include": ("docs/PRE-REGISTRATION.md", "docs/PREREG-*.md", "docs/DECISIONS.md"),
        "targets": ("github-release",),
    },
}


class BundleError(Exception):
    pass


def _git(repo: Path, *args: str, stdin: bytes | None = None) -> bytes:
    r = subprocess.run(["git", "-C", str(repo), *args], input=stdin, capture_output=True)
    if r.returncode != 0:
        raise BundleError(f"git {' '.join(args)}: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout


def _matches(path: str, patterns: tuple[str, ...]) -> bool:
    return any(fnmatch.fnmatchcase(path, p) for p in patterns)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def privacy_pattern(makefile: Path = ROOT / "Makefile") -> re.Pattern[bytes]:
    """The key-shaped pattern `make privacy-gate` greps for, read from the Makefile."""
    m = re.search(r"(?m)^KEY_SHAPES := (.+)$", makefile.read_text())
    if not m:
        raise BundleError("the privacy-gate pattern was not found in the Makefile")
    return re.compile(m.group(1).encode())


def read_commit(repo: Path, ref: str) -> dict:
    """The commit's id, tree, time and files (path -> mode, blob id, bytes), from git."""
    commit = _git(repo, "rev-parse", "--verify", f"{ref}^{{commit}}").decode().strip()
    tree, epoch = _git(repo, "show", "-s", "--format=%T %ct", commit).decode().split()
    entries = []
    for rec in _git(repo, "ls-tree", "-r", "-z", "--full-tree", commit).split(b"\0"):
        if not rec:
            continue
        meta, raw = rec.split(b"\t", 1)
        mode, kind, blob = meta.decode().split()
        path = raw.decode()
        if kind != "blob" or mode not in ("100644", "100755"):
            # A symlink or a submodule would make the archive depend on what unpacks it.
            raise BundleError(f"{path}: mode {mode} ({kind}) is not a regular file")
        entries.append((path, mode, blob))
    out = _git(repo, "cat-file", "--batch", stdin="".join(f"{b}\n" for *_, b in entries).encode())
    files, at = {}, 0
    for path, mode, blob in entries:
        nl = out.index(b"\n", at)
        got, kind, size = out[at:nl].decode().split()
        if got != blob or kind != "blob":
            raise BundleError(f"{path}: git returned {got} {kind}, not blob {blob}")
        data = out[nl + 1 : nl + 1 + int(size)]
        at = nl + 1 + int(size) + 1
        files[path] = {"mode": mode, "blob": blob, "data": data}
    return {"commit": commit, "tree": tree, "epoch": int(epoch), "files": files}


def dataset_gate_refuses(data: bytes) -> bool:
    """Whether the dataset's privacy gate or its reasoning-text check refuses this file."""
    text = data.decode(errors="replace")
    found, _ = gate.privacy_findings(text, "")
    return bool(found or gate.reasoning_findings(text))


_GATE: dict[str, bool] = {}


def _refused(blob: str, data: bytes) -> bool:
    """dataset_gate_refuses, once per blob id: the answer is a function of the bytes."""
    if blob not in _GATE:
        _GATE[blob] = dataset_gate_refuses(data)
    return _GATE[blob]


def members(files: dict, spec: dict, closed: set[str] = frozenset()) -> list[str]:
    """The paths of one component, in byte order. `closed` is what an open one leaves out."""
    keep = {p for p in files if _matches(p, spec["include"])}
    if spec.get("open_only"):
        keep -= closed
    else:
        keep |= {p for p in COMMON if p in files}
    keep -= set(NOT_PACKED)
    return sorted(keep, key=lambda p: p.encode())


def make_tar(prefix: str, paths: list[str], files: dict, epoch: int) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for path in paths:
            f = files[path]
            info = tarfile.TarInfo(f"{prefix}/{path}")
            info.size = len(f["data"])
            info.mtime = epoch
            info.mode = 0o755 if f["mode"] == "100755" else 0o644
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            tar.addfile(info, io.BytesIO(f["data"]))
    return buf.getvalue()


def make_gz(tar: bytes) -> bytes:
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", fileobj=buf, mode="wb", compresslevel=9, mtime=0) as gz:
        gz.write(tar)
    return buf.getvalue()


def plan(repo: Path = ROOT, ref: str = "HEAD") -> tuple[dict, dict[str, bytes]]:
    """The index of the bundle of `ref` and the bytes of each archive. Writes nothing."""
    c = read_commit(repo, ref)
    files = c["files"]
    pattern = privacy_pattern()
    hits = sorted(p for p, f in files.items() if pattern.search(f["data"]))
    if hits:
        raise BundleError("privacy gate: key-shaped string in " + ", ".join(hits))
    prefix = f"lacuna-{c['commit'][:12]}"
    listing = {
        p: {
            "sha256": _sha256(f["data"]),
            "bytes": len(f["data"]),
            "git_blob": f["blob"],
            "executable": f["mode"] == "100755",
            "license_exception": _matches(p, LICENSE_EXCEPTIONS),
            "dataset_gate_refuses": _refused(f["blob"], f["data"]),
            "frozen": _matches(p, FROZEN),
            "components": [],
        }
        for p, f in sorted(files.items(), key=lambda kv: kv[0].encode())
    }
    closed = {p for p, f in listing.items() if f["license_exception"] or f["dataset_gate_refuses"]}
    archives, components = {}, {}
    for name, spec in COMPONENTS.items():
        paths = members(files, spec, closed)
        excepted = [p for p in paths if listing[p]["license_exception"]]
        refused = [p for p in paths if listing[p]["dataset_gate_refuses"]]
        if "huggingface" in spec["targets"] and (excepted or refused):
            raise BundleError(
                f"{name} is marked for Hugging Face and holds {(excepted + refused)[0]}"
            )
        tar = make_tar(f"{prefix}-{name}", paths, files, c["epoch"])
        gz = make_gz(tar)
        archive = f"{prefix}-{name}.tar.gz"
        archives[archive] = gz
        for p in paths:
            listing[p]["components"].append(name)
        components[name] = {
            "about": spec["about"],
            "archive": archive,
            "sha256": _sha256(gz),
            "bytes": len(gz),
            "tar_sha256": _sha256(tar),
            "tar_bytes": len(tar),
            "files": len(paths),
            "license_exception_files": len(excepted),
            "dataset_gate_refused_files": len(refused),
            "targets": list(spec["targets"]),
        }
    index = {
        "schema": SCHEMA,
        "about": "Written by scripts/release_bundle.py from the commit below and nothing else. "
        "Hashes are SHA-256. Nothing was uploaded by the script.",
        "commit": c["commit"],
        "tree": c["tree"],
        "source_date_epoch": c["epoch"],
        "license": "Apache-2.0 with the exceptions in NOTICE; files under an exception are "
        "marked license_exception and are in no archive marked for huggingface. "
        "CITATION.cff gives the paper's licence.",
        "components": components,
        "files": listing,
    }
    return index, archives


def index_bytes(index: dict) -> bytes:
    return (json.dumps(index, indent=1, sort_keys=True) + "\n").encode()


def index_md(index: dict) -> bytes:
    rows = [
        f"# lacuna release bundle of commit `{index['commit']}`",
        "",
        "Built by `scripts/release_bundle.py`; rebuild and compare with `--check`. "
        "Verify a download with `sha256sum -c SHA256SUMS`.",
        "",
        "| archive | files | bytes | SHA-256 | for |",
        "|---|---:|---:|---|---|",
    ]
    for c in index["components"].values():
        rows.append(
            f"| `{c['archive']}` | {c['files']} | {c['bytes']} | `{c['sha256']}` "
            f"| {', '.join(c['targets'])} |"
        )
    rows += ["", index["license"], ""]
    return "\n".join(rows).encode()


def outputs(index: dict, archives: dict[str, bytes]) -> dict[str, bytes]:
    """Every file of the bundle folder, by name."""
    out = dict(archives)
    out[INDEX] = index_bytes(index)
    out[INDEX_MD] = index_md(index)
    out[SUMS] = "".join(f"{_sha256(out[n])}  {n}\n" for n in sorted(out)).encode()
    return out


def build(repo: Path = ROOT, ref: str = "HEAD", out: Path = OUT) -> dict:
    """Write the bundle of `ref` into `out`, replacing it whole. Returns the index."""
    index, archives = plan(repo, ref)
    made = outputs(index, archives)
    if out.exists() and any(out.iterdir()) and not (out / INDEX).exists():
        raise BundleError(f"{out} is not empty and is not a bundle; it is left as it is")
    out.parent.mkdir(parents=True, exist_ok=True)
    # Built beside the target and moved in, so a failed build leaves the last one.
    tmp = Path(tempfile.mkdtemp(prefix=".release-build-", dir=out.parent))
    try:
        for name, data in made.items():
            (tmp / name).write_bytes(data)
        if out.exists():
            shutil.rmtree(out)
        tmp.rename(out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return index


def problems(folder: Path, repo: Path = ROOT) -> list[str]:
    """What differs between a bundle folder and the build of the commit its index names."""
    if not (folder / INDEX).exists():
        return [f"{folder / INDEX} does not exist"]
    try:
        recorded = json.loads((folder / INDEX).read_text())
        if recorded.get("schema") != SCHEMA:
            return [f"{INDEX}: schema is {recorded.get('schema')!r}, not {SCHEMA!r}"]
        index, archives = plan(repo, recorded["commit"])
    except (BundleError, ValueError, KeyError) as e:
        return [f"{INDEX}: {e}"]
    want = outputs(index, archives)
    why = []
    for name in sorted(set(want) | {p.name for p in folder.iterdir()}):
        path = folder / name
        if name not in want:
            why.append(f"{name} is not part of the bundle")
        elif not path.is_file():
            why.append(f"{name} is missing")
        elif path.read_bytes() != want[name]:
            if name.endswith(".tar.gz"):
                try:
                    same_tar = gzip.decompress(path.read_bytes()) == gzip.decompress(want[name])
                except (OSError, EOFError):
                    same_tar = False
                why.append(
                    f"{name}: the tar inside is the build's, the gzip bytes are not (another zlib)"
                    if same_tar
                    else f"{name} is not the archive this commit builds"
                )
            else:
                why.append(f"{name} is not the file this commit builds")
    return why


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--ref", default="HEAD", help="the commit to pack (default HEAD)")
    p.add_argument("--out", type=Path, default=OUT, help="the folder to write (default release/)")
    p.add_argument(
        "--check", type=Path, metavar="DIR", help="verify a bundle folder; write nothing"
    )
    a = p.parse_args(argv)
    try:
        if a.check:
            why = problems(a.check)
            print("\n".join(why) if why else f"{a.check} is the bundle its index names")
            return 1 if why else 0
        index = build(ref=a.ref, out=a.out)
    except BundleError as e:
        print(f"release-bundle: {e}", file=sys.stderr)
        return 1
    for c in index["components"].values():
        print(f"{c['sha256']}  {c['archive']}  ({c['files']} files, {c['bytes']} bytes)")
    print(f"wrote {a.out} for commit {index['commit']}; nothing was uploaded")
    return 0


if __name__ == "__main__":
    sys.exit(main())
