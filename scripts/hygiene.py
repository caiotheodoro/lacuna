#!/usr/bin/env python3
"""Tree hygiene with no dependency: keys, sidecars, artifact form, frozen files, slimness.

    uv run python scripts/hygiene.py [--root DIR|--write-frozen]

`make privacy-gate` is the grep gate of record; `tests/test_hygiene.py` holds both to a
planted corpus. This adds home-path key refusal, Finder/Explorer sidecar refusal, strict
UTF-8/LF/JSON/JSONL artifact form, frozen SHA-256 verification, and slim-tree limits for
raw runs, archives, file bytes, links, ignored files and `MAX_TREE_BYTES`. Nothing is
read off the machine and nothing is written except by `--write-frozen`.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidence_growth_policy as egp  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FROZEN_MANIFEST = ROOT / "tests" / "fixtures" / "frozen-sha256.json"

# ---------------------------------------------------------------------------
# keys
# ---------------------------------------------------------------------------

# The same shapes as the grep in the Makefile's privacy-gate. tests/test_hygiene.py holds
# the two to the same planted corpus, so one cannot gain a shape the other lacks.
KEY_SHAPES: dict[str, re.Pattern[str]] = {
    "sk- key": re.compile(r"sk-[A-Za-z0-9]{20,}"),
    "sk- key with a vendor infix": re.compile(
        r"sk-(ant|proj|or-v1|svcacct|admin)-[A-Za-z0-9_-]{20,}"
    ),
    "oc_sk_ key": re.compile(r"oc_sk_[A-Za-z0-9]{20,}"),
    "hf_ token": re.compile(r"hf_[A-Za-z0-9]{30,}"),
    "GitHub token": re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}"),
    "GitHub fine-grained token": re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    "GitLab token": re.compile(r"glpat-[A-Za-z0-9_-]{20,}"),
    "Bearer token": re.compile(r"Bearer [A-Za-z0-9._-]{20,}"),
    "AWS access key id": re.compile(r"A[KS]IA[0-9A-Z]{16}"),
    "mstrl_ key": re.compile(r"mstrl_[A-Za-z0-9_-]{20,}"),
    "Google API key": re.compile(r"AIza[0-9A-Za-z_-]{35}"),
    "Slack token": re.compile(r"xox[abposr]-[A-Za-z0-9-]{10,}"),
    "Groq key": re.compile(r"gsk_[A-Za-z0-9]{40,}"),
    "xAI key": re.compile(r"xai-[A-Za-z0-9]{40,}"),
    "npm token": re.compile(r"npm_[A-Za-z0-9]{36}"),
    "JSON web token": re.compile(
        r"eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"
    ),
    "private key block": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY"),
}

HOME_PATH = re.compile(r"/(?:Users|home)/[A-Za-z0-9._-]+/")
# Sealed, so it cannot be edited: two run records hold the folder the run was made in,
# with the owner's public handle in it (docs/DECISIONS.md, the deposit of the raw runs).
# The count is exact: a third path in that file is a finding.
HOME_PATHS_KNOWN = {"artifacts/study5/confirm.json": 2}


def key_findings(text: str, where: str) -> list[str]:
    """Every key-shaped string and unlisted home path in `text`. Values are not echoed."""
    found = [
        f"{where}: {label} x{len(hits)}"
        for label, rx in KEY_SHAPES.items()
        if (hits := rx.findall(text))
    ]
    homes = len(HOME_PATH.findall(text))
    if homes != HOME_PATHS_KNOWN.get(where, 0):
        found.append(
            f"{where}: {homes} paths under a home directory, {HOME_PATHS_KNOWN.get(where, 0)} known"
        )
    return found


# ---------------------------------------------------------------------------
# sidecars
# ---------------------------------------------------------------------------

APPLEDOUBLE = bytes.fromhex("00051607")
# A path is residue if any part of it matches: Finder's, Spotlight's, Explorer's.
JUNK_NAMES = (
    "._*",
    ".DS_Store",
    ".AppleDouble",
    ".LSOverride",
    "__MACOSX",
    ".Spotlight-V100",
    ".Trashes",
    ".fseventsd",
    ".TemporaryItems",
    ".apdisk",
    "Icon\r",
    "Thumbs.db",
    "desktop.ini",
)
# What each ignore file must name, so that a sidecar never reaches a commit or the rig image.
IGNORE_LINES = {".gitignore": ("._*", ".DS_Store"), ".dockerignore": ("**/._*", "**/.DS_Store")}


def junk_part(rel: str) -> str | None:
    """The part of `rel` that is macOS or Windows residue, or None."""
    for part in rel.split("/"):
        if any(fnmatch.fnmatchcase(part, pat) for pat in JUNK_NAMES):
            return part
    return None


def sidecar_findings(rel: str, head: bytes) -> list[str]:
    found = []
    part = junk_part(rel)
    if part is not None:
        found.append(f"{rel}: {part!r} is what a Finder or Explorer copy leaves")
    if head[:4] == APPLEDOUBLE:
        found.append(f"{rel}: begins with the AppleDouble magic number")
    return found


def ignore_findings(root: Path) -> list[str]:
    found = []
    for name, lines in IGNORE_LINES.items():
        path = root / name
        have = set(path.read_text().splitlines()) if path.is_file() else set()
        found += [f"{name}: does not ignore {line}" for line in lines if line not in have]
    makefile = root / "Makefile"
    if not re.search(
        r"(?m)^export COPYFILE_DISABLE\s*:?=\s*1$",
        makefile.read_text() if makefile.is_file() else "",
    ):
        found.append("Makefile: does not export COPYFILE_DISABLE=1 (macOS tar and cp write ._*)")
    return found


# ---------------------------------------------------------------------------
# artifacts
# ---------------------------------------------------------------------------

# Written with Python's default `allow_nan`, before this check. Not standard JSON, and not
# rewritten here: the files are results. A new file with one is a finding.
NONFINITE_KNOWN = {
    "artifacts/robustness/r-crosscheck.json",
    "artifacts/robustness/study4-adversary-s4-qwen-bypass.json",
}


def _loads(text: str) -> tuple[bool, bool]:
    """Parse one JSON value; (a key is repeated, a NaN or Infinity is present)."""
    seen = {"dup": False, "nonfinite": False}

    def pairs(items):
        keys = [k for k, _ in items]
        seen["dup"] |= len(keys) != len(set(keys))
        return dict(items)

    def constant(_):
        seen["nonfinite"] = True

    json.loads(text, object_pairs_hook=pairs, parse_constant=constant)
    return seen["dup"], seen["nonfinite"]


def artifact_findings(rel: str, data: bytes) -> list[str]:
    """Form faults of one committed .json or .jsonl file."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return [f"{rel}: not UTF-8"]
    found = []
    if data.startswith(b"\xef\xbb\xbf"):
        found.append(f"{rel}: starts with a byte-order mark")
    if "\r" in text:
        found.append(f"{rel}: has a carriage return (CRLF line ends differ by machine)")
    if not text.endswith("\n"):
        found.append(f"{rel}: does not end with a newline")
    envelopes = egp.compressed_envelopes_in_text(text)
    if envelopes:
        if (
            len(envelopes) == 1
            and envelopes[0]["document"] == 1
            and envelopes[0]["location"] == "$"
        ):
            found += egp.compressed_findings(text, rel)
        else:
            where = ", ".join(f"document {x['document']} at {x['location']}" for x in envelopes[:3])
            found.append(
                f"{rel}: compressed envelope is nested or repeated ({where}); "
                "only one top-level envelope is admissible"
            )
    docs = text.splitlines() if rel.endswith(".jsonl") else [text]
    dup = nonfinite = False
    for n, doc in enumerate(docs, 1):
        if rel.endswith(".jsonl") and not doc.strip():
            found.append(f"{rel}:{n}: empty line")
            continue
        try:
            d, nf = _loads(doc.removeprefix("\ufeff"))
        except ValueError as e:
            at = f"{rel}:{n}" if rel.endswith(".jsonl") else rel
            found.append(f"{at}: does not parse ({e})")
            continue
        dup, nonfinite = dup or d, nonfinite or nf
    if dup:
        found.append(f"{rel}: an object repeats a key (the reader keeps one, silently)")
    if nonfinite and rel not in NONFINITE_KNOWN:
        found.append(f"{rel}: NaN or Infinity, which is not JSON; write null and say why")
    if not nonfinite and rel in NONFINITE_KNOWN:
        found.append(f"{rel}: listed in NONFINITE_KNOWN but holds none; take it off the list")
    return found


# ---------------------------------------------------------------------------
# frozen files
# ---------------------------------------------------------------------------

# Closed: a file added to, or missing from, these is a finding as much as a changed one.
FROZEN_CLOSED = (
    "docs/PRE-REGISTRATION.md",
    "docs/PREREG-*.md",
    "rig/*",
    "scripts/study5_lib.py",
    "scripts/study5_posthoc3.py",
)
# Open: every file recorded must be there unchanged; a new post hoc file may be added.
FROZEN_OPEN = ("artifacts/study5/*",)


def _matches(rel: str, patterns: tuple[str, ...]) -> bool:
    return any(fnmatch.fnmatchcase(rel, pat) for pat in patterns)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def frozen_now(root: Path, files: list[str]) -> dict[str, str]:
    return {
        rel: sha256(root / rel)
        for rel in sorted(files)
        if _matches(rel, FROZEN_CLOSED + FROZEN_OPEN) and (root / rel).is_file()
    }


def frozen_findings(root: Path, files: list[str], manifest: dict) -> list[str]:
    recorded: dict[str, str] = manifest.get("sha256", {})
    if not recorded:
        return ["the frozen manifest records no file, which is never a pass"]
    now = frozen_now(root, files)
    found = []
    for rel, digest in recorded.items():
        if rel not in now:
            found.append(f"{rel}: frozen, and missing or no longer tracked")
        elif now[rel] != digest:
            found.append(f"{rel}: frozen, and its bytes changed")
    for rel in now:
        if rel not in recorded and _matches(rel, FROZEN_CLOSED):
            found.append(f"{rel}: added under a frozen path")
    return found


# ---------------------------------------------------------------------------
# slim release
# ---------------------------------------------------------------------------

# The largest committed file is a 2.4 MB sealed result; the raw runs are a release asset.
MAX_FILE_BYTES = 4_000_000
MAX_TREE_BYTES = 64_000_000
# Never committed: the raw runs, built output, archives, byte-code, databases, notebooks'
# checkpoints, model weights, environments.
NOT_IN_TREE = (
    "artifacts/rig/runs/*",
    "dataset/*",
    "dist/*",
    "build/*",
    ".venv/*",
    ".env",
    "*.pyc",
    "*/__pycache__/*",
    "*.zip",
    "*.tar",
    "*.tar.gz",
    "*.tgz",
    "*.gz",
    "*.bz2",
    "*.xz",
    "*.zst",
    "*.7z",
    "*.whl",
    "*.egg",
    "*.sqlite",
    "*.db",
    "*.pkl",
    "*.pickle",
    "*.npy",
    "*.npz",
    "*.parquet",
    "*.safetensors",
    "*.pt",
    "*.log",
    "*.aux",
    "*.ipynb",
)
# The only binary files in the tree: the paper's figures and the README's images.
BINARY_OK = ("paper/figures/*.pdf", "docs/media/*.png")


def slim_findings(root: Path, files: list[str]) -> list[str]:
    found, total = [], 0
    for rel in files:
        path = root / rel
        if _matches(rel, NOT_IN_TREE):
            found.append(f"{rel}: not a file the repository holds")
        if path.is_symlink():
            found.append(f"{rel}: a link, which an archive or a copy may not keep")
            continue
        if not path.is_file():
            continue  # deleted in the work tree and not yet committed
        size = path.stat().st_size
        total += size
        if size > MAX_FILE_BYTES:
            found.append(
                f"{rel}: {size} bytes, above {MAX_FILE_BYTES}; a release asset, not a file"
            )
        with path.open("rb") as f:
            binary = b"\0" in f.read(8192)
        if binary and not _matches(rel, BINARY_OK):
            found.append(f"{rel}: binary, and not a paper figure or a README image")
    if total > MAX_TREE_BYTES:
        found.append(f"the tracked tree is {total} bytes, above {MAX_TREE_BYTES}")
    return found


# ---------------------------------------------------------------------------
# the tree
# ---------------------------------------------------------------------------


def git_files(root: Path, *flags: str) -> list[str]:
    """`git ls-files` under `root`; raises where git cannot say, which is never a pass."""
    r = subprocess.run(
        ["git", "ls-files", "-z", *flags], cwd=root, capture_output=True, check=True, timeout=120
    )
    return sorted(p.decode() for p in r.stdout.split(b"\0") if p)


def walk_files(root: Path) -> list[str]:
    """Every file under a folder that is not a checkout, links included, .git left out."""
    return sorted(
        str(p.relative_to(root))
        for p in root.rglob("*")
        if (p.is_file() or p.is_symlink()) and ".git" not in p.relative_to(root).parts
    )


def visible_tree_bytes(root: Path) -> int:
    """Bytes of the files git sees in `root`: tracked, plus untracked and not ignored.

    `slim_findings` measures the index. At the point where an evidence commit is being
    assembled its records are intentionally untracked, so a check that asks the index
    alone cannot say whether that commit would cross MAX_TREE_BYTES. This is the same
    visibility rule as the key scan; ignored build residue is not prospective content.
    """
    total = 0
    for rel in git_files(root, "-co", "--exclude-standard"):
        path = root / rel
        if path.is_file() and not path.is_symlink():
            total += path.stat().st_size
    return total


# Nested compressed payloads are never admissible evidence, but the privacy scan still
# decodes hash-valid ones far enough to say they are not hiding a key. The byte ceiling is
# a second decompression-bomb ceiling across layers; the depth ceiling makes the audit finite.
COMPRESSED_PRIVACY_DEPTH = 4
COMPRESSED_PRIVACY_BYTES = 16_000_000


def compressed_privacy_findings(text: str, rel: str) -> list[str]:
    """Key/home-path findings inside compressed payloads, without echoing values.

    A valid top-level envelope is decoded once. A nested or noncanonical envelope is not
    accepted as a representation, but its object is still decoded when its own hashes and
    byte counts validate: silence here would make opacity a way around the privacy scan.
    """
    if not text.lstrip().startswith(("{", "[")):
        return []
    envelopes = egp.compressed_envelopes_in_text(text)
    if not envelopes:
        return []
    found = []
    queue = []
    top_level = (
        len(envelopes) == 1 and envelopes[0]["document"] == 1 and envelopes[0]["location"] == "$"
    )
    if top_level:
        try:
            payload = egp.decode_compressed(text, rel)
        except egp.PolicyError:
            try:
                payload = egp.decode_compressed_object(
                    envelopes[0]["object"], rel + " compressed object"
                )
            except egp.PolicyError:
                return [f"{rel}: compressed envelope cannot be decoded for the privacy scan"]
        queue.append((payload, rel + " compressed payload", 0))
    else:
        for row in envelopes:
            label = f"{rel} compressed envelope document {row['document']} at {row['location']}"
            try:
                payload = egp.decode_compressed_object(row["object"], label)
            except egp.PolicyError:
                found.append(f"{label}: cannot be decoded for the privacy scan")
            else:
                queue.append((payload, label + " payload", 0))
    total = 0
    seen = set()
    while queue:
        payload, label, depth = queue.pop(0)
        digest = hashlib.sha256(payload).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        if total + len(payload) > COMPRESSED_PRIVACY_BYTES:
            found.append(
                f"{label}: compressed payload privacy audit crosses the "
                f"{COMPRESSED_PRIVACY_BYTES}-byte ceiling; opacity is not cleared"
            )
            break
        total += len(payload)
        found += key_findings(payload.decode("utf-8", errors="replace"), label)
        nested = egp.nested_compressed_envelopes(payload)
        if nested and depth >= COMPRESSED_PRIVACY_DEPTH:
            found.append(
                f"{label}: compressed payload nesting exceeds depth "
                f"{COMPRESSED_PRIVACY_DEPTH}; opacity is not cleared"
            )
            continue
        for row in nested:
            nested_label = (
                f"{label} nested compressed envelope document {row['document']} "
                f"at {row['location']}"
            )
            try:
                nested_payload = egp.decode_compressed_object(row["object"], nested_label)
            except egp.PolicyError:
                found.append(f"{nested_label}: cannot be decoded for the privacy scan")
            else:
                queue.append((nested_payload, nested_label + " payload", depth + 1))
    return found


def scan_keys_and_sidecars(root: Path, files: list[str]) -> list[str]:
    found = []
    for rel in files:
        path = root / rel
        if path.is_symlink() or not path.is_file():
            found += sidecar_findings(rel, b"")
            continue
        data = path.read_bytes()
        found += sidecar_findings(rel, data[:4])
        text = data.decode("utf-8", errors="replace")
        found += key_findings(text, rel)
        found += compressed_privacy_findings(text, rel)
    return found


def check_tree(root: Path = ROOT) -> dict[str, list[str]]:
    """Every check on a checkout, by name. An empty list is a pass."""
    tracked = git_files(root)
    seen = git_files(root, "-co", "--exclude-standard")
    if not tracked:
        return {"tree": ["git lists no tracked file, which is never a pass"]}
    artifacts = [
        rel
        for rel in tracked
        if rel.endswith((".json", ".jsonl"))
        and (root / rel).is_file()
        and not (root / rel).is_symlink()
    ]
    manifest = json.loads(FROZEN_MANIFEST.read_text()) if FROZEN_MANIFEST.is_file() else {}
    ignored = git_files(root, "-ci", "--exclude-standard")
    return {
        "keys and sidecars": scan_keys_and_sidecars(root, seen) + ignore_findings(root),
        "artifacts": [
            f for rel in artifacts for f in artifact_findings(rel, (root / rel).read_bytes())
        ],
        "frozen": frozen_findings(root, tracked, manifest),
        "slim": slim_findings(root, tracked)
        + [f"{rel}: tracked, and .gitignore ignores it" for rel in ignored],
    }


def write_frozen(root: Path = ROOT) -> dict:
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True
    ).stdout.strip()
    manifest = {
        "what": (
            "SHA-256 of each frozen file as tracked at `recorded_at`. It says the bytes have "
            "not changed since that commit, not that they are the bytes of the freeze."
        ),
        "recorded_at": head,
        "closed": list(FROZEN_CLOSED),
        "open": list(FROZEN_OPEN),
        "sha256": frozen_now(root, git_files(root)),
    }
    FROZEN_MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return manifest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    how = ap.add_mutually_exclusive_group()
    how.add_argument("--root", type=Path, help="scan this folder for keys and sidecars only")
    how.add_argument("--write-frozen", action="store_true", help="rewrite the frozen manifest")
    how.add_argument(
        "--privacy-compressed",
        action="store_true",
        help=(
            "scan compressed payloads in the caller's checkout for privacy opacity; "
            "no output on clean"
        ),
    )
    a = ap.parse_args(argv)
    if a.privacy_compressed:
        root = Path.cwd()
        try:
            files = git_files(root, "-co", "--exclude-standard")
        except (OSError, subprocess.SubprocessError) as e:
            print(f"privacy-gate: git cannot list the files ({e})", file=sys.stderr)
            return 2
        if not files:
            print("privacy-gate: no files to scan, which is never a pass", file=sys.stderr)
            return 2
        found = []
        for rel in files:
            path = root / rel
            if path.is_symlink() or not path.is_file():
                continue
            found += compressed_privacy_findings(
                path.read_bytes().decode("utf-8", errors="replace"), rel
            )
        for line in found[:40]:
            print(f"  {line}", file=sys.stderr)
        if len(found) > 40:
            print(f"  +{len(found) - 40} more", file=sys.stderr)
        if found:
            print(
                "privacy-gate: compressed payload privacy scan found opacity or private material",
                file=sys.stderr,
            )
            return 1
        return 0
    if a.write_frozen:
        print(f"{FROZEN_MANIFEST.relative_to(ROOT)}: {len(write_frozen()['sha256'])} files")
        return 0
    if a.root is not None:
        if not a.root.is_dir():
            print(f"{a.root}: no such folder", file=sys.stderr)
            return 2
        files = walk_files(a.root)
        if not files:
            print(f"{a.root}: no files to scan, which is never a pass", file=sys.stderr)
            return 2
        results = {"keys and sidecars": scan_keys_and_sidecars(a.root, files)}
    else:
        try:
            results = check_tree(ROOT)
        except (OSError, subprocess.SubprocessError) as e:
            print(f"hygiene: git cannot list this tree ({e})", file=sys.stderr)
            return 2
    bad = 0
    for name, found in results.items():
        bad += len(found)
        print(f"{name}: {'clean' if not found else f'{len(found)} findings'}")
        for line in found[:40]:
            print(f"  {line}", file=sys.stderr)
        if len(found) > 40:
            print(f"  +{len(found) - 40} more", file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
