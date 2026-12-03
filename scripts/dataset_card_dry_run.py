#!/usr/bin/env python3
"""Record a build of the dataset by file, and what its gates say, with nothing uploaded.

  uv run --group dataset python scripts/dataset_card_dry_run.py            # record, clean tree
  uv run --group dataset python scripts/dataset_card_dry_run.py --status   # CURRENT or STALE
  uv run --group dataset python scripts/dataset_card_dry_run.py --check    # exit 1 if STALE

What it adds to what was there. scripts/release_manifest.py builds a release commit twice
in a worktree and holds one digest of the dataset, at a holder commit (D138, D148); it is
made once per release and takes the suite. This is the small check between releases: the
dataset is built twice here, the two builds must agree byte for byte, and the record keeps
every file's hash with the card's commit stamp held at a placeholder. The stamp is the one
thing in a build that names the commit, so with it held fixed a later commit can build
again and say file by file whether the dataset is still the recorded one, in seconds. A
commit that changes a shipped file, the card's words or a caveat then shows it as a named
file in `--status`, not as one digest that moved.

The dry run. On the first build, at a clean commit: the publisher's own release check, the
validator with the `datasets` load, the privacy scan again and the publisher's upload gate
(the card's stamp is a clean HEAD), each by the publisher's and the validator's own
functions. What is NOT run is said in the record: the dataset tests, which the publisher's
dry run (`make dataset`) runs in shares and this does not. Nothing is uploaded, no Hub is
read, no token is read: this file imports no client and has no code that could send.

The record names the commit it was made at and is committed after it, as a release
manifest is; it is not shipped, so committing it does not change the build it describes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "artifacts" / "dataset_card" / "dry-run.json"
PLACEHOLDER = "0" * 7
# The two places the card names the commit it was built from (scripts/build_dataset.py).
STAMPS = (
    re.compile(r"(from lacuna commit `)([^`]+)(`)"),
    re.compile(r"(built from commit )(\S+)( of GitHub)"),
)
TOKEN_VARIABLES = ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN", "HUGGINGFACE_HUB_TOKEN")
NOT_RUN = {
    "dataset_tests": (
        "tests/test_dataset.py and tests/test_dataset_mutations.py as the publisher runs "
        "them, in shares: not run by this script. `make dataset` runs them."
    ),
    "upload": "nothing was uploaded and no repository was created or read on the Hub",
}


def fix_stamp(card: str) -> tuple[str, list[str]]:
    """The card with each commit stamp replaced by the placeholder, and the stamps found."""
    found: list[str] = []

    def _sub(m: re.Match) -> str:
        found.append(m.group(2))
        return m.group(1) + PLACEHOLDER + m.group(3)

    for pattern in STAMPS:
        card = pattern.sub(_sub, card)
    return card, found


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def listing(folder: Path, fixed: bool) -> dict[str, dict]:
    out = {}
    for p in sorted(folder.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(folder).as_posix()
        data = p.read_bytes()
        if fixed and rel == "README.md":
            data = fix_stamp(data.decode())[0].encode()
        out[rel] = {"bytes": len(data), "sha256": _sha(data)}
    return out


def digest(files: dict[str, dict]) -> str:
    """One hash of a listing: of its `sha256  path` lines in byte order of path."""
    lines = "".join(f"{files[k]['sha256']}  {k}\n" for k in sorted(files, key=str.encode))
    return _sha(lines.encode())


def build_once(scratch: Path, name: str) -> Path:
    import build_dataset

    out = scratch / name
    build_dataset.build(out=out)
    return out


def differences(a: dict[str, dict], b: dict[str, dict]) -> list[str]:
    said = [f"{k}: only in the first" for k in sorted(set(a) - set(b))]
    said += [f"{k}: only in the second" for k in sorted(set(b) - set(a))]
    said += [f"{k}: differs" for k in sorted(set(a) & set(b)) if a[k] != b[k]]
    return said


def record_problems(rec: dict) -> list[str]:
    """What the record says against itself. Reads no build."""
    problems = []
    files = rec.get("files_with_the_stamp_fixed") or {}
    if not files:
        return ["the record lists no file"]
    if digest(files) != rec.get("digest_with_the_stamp_fixed"):
        problems.append("the digest is not that of the files listed")
    if rec.get("total_bytes_with_the_stamp_fixed") != sum(f["bytes"] for f in files.values()):
        problems.append("the total is not the sum of the files listed")
    if rec.get("two_builds_agree_byte_for_byte") is not True:
        problems.append("the record is of two builds that differ")
    if rec.get("uploaded") is not False:
        problems.append("the record does not say that nothing was uploaded")
    dry = rec.get("dry_run") or {}
    checks = dry.get("validator_checks") or []
    if not checks or not all(c.get("passed") is True for c in checks):
        problems.append("a validator check is missing or did not pass")
    if dry.get("release_blockers") != [] or dry.get("privacy_rescan_passed") is not True:
        problems.append("the release check or the privacy scan did not pass")
    if dry.get("upload_gate") != "card matches a clean HEAD":
        problems.append("the upload gate did not find the card at a clean HEAD")
    if rec.get("not_run") != NOT_RUN:
        problems.append("the list of what was not run is not this script's")
    commit = str(rec.get("made_at_commit", ""))
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        problems.append("no commit named")
    elif len(rec.get("card_stamps", [])) != len(STAMPS) or not all(
        s and commit.startswith(s) for s in rec["card_stamps"]
    ):
        problems.append("the card's stamps are not the commit the record names")
    return problems


def make(scratch: Path) -> dict:
    import build_dataset
    import publish_dataset
    import validate_dataset

    head = build_dataset.git_commit()
    if head.endswith("-dirty") or head == "unknown":
        raise SystemExit(f"the tree is {head}: commit first; the record is of a commit")
    first, second = build_once(scratch, "first"), build_once(scratch, "second")
    raw = listing(first, fixed=False)
    apart = differences(raw, listing(second, fixed=False))
    if apart:
        raise SystemExit(f"two builds of one commit differ: {apart[:5]}; nothing written")
    fixed = listing(first, fixed=True)
    _, stamps = fix_stamp((first / "README.md").read_text())
    checks = validate_dataset.validate(first, heavy=True)
    _, rescan, _ = validate_dataset.check_privacy(first)
    refusal = publish_dataset.upload_refusal(publish_dataset.card_commit(first), head)
    full = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()
    body = (first / "README.md").read_text().split("---", 2)[2]
    return {
        "about": (
            "Written by scripts/dataset_card_dry_run.py at the commit below. The dataset "
            "was built twice and the two builds compared byte for byte; the files are "
            "listed with the card's commit stamp replaced by the placeholder, so a later "
            "commit can build again and compare. Nothing was uploaded."
        ),
        "made_at_commit": full,
        "python": platform.python_version(),
        "target": build_dataset.REPO,
        "uploaded": False,
        "hub_token_in_environment": any(os.environ.get(v) for v in TOKEN_VARIABLES),
        "two_builds_agree_byte_for_byte": True,
        "files": len(raw),
        "digest_as_built": digest(raw),
        "card_sha256_as_built": raw["README.md"]["sha256"],
        "card_stamps": stamps,
        "stamp_placeholder": PLACEHOLDER,
        "digest_with_the_stamp_fixed": digest(fixed),
        "total_bytes_with_the_stamp_fixed": sum(f["bytes"] for f in fixed.values()),
        "card_words": {
            "body": len(body.split()),
            "before_details": len(body[: body.find(validate_dataset.DETAILS)].split()),
            "budget": [validate_dataset.CARD_WORD_BUDGET, validate_dataset.CARD_FRONT_BUDGET],
        },
        "dry_run": {
            "release_blockers": publish_dataset.release_blockers(first),
            "validator_checks": [{"check": n, "passed": bool(ok)} for n, ok, _ in checks],
            "privacy_rescan_passed": bool(rescan),
            "upload_gate": ("would refuse: " + refusal) if refusal else "card matches a clean HEAD",
        },
        "not_run": NOT_RUN,
        "files_with_the_stamp_fixed": fixed,
    }


def status(scratch: Path) -> tuple[bool, list[str]]:
    """Whether a build of this tree, stamp fixed, is the recorded one; and what is said."""
    if not RECORD.is_file():
        return False, [f"no {RECORD.relative_to(ROOT)}"]
    rec = json.loads(RECORD.read_text())
    problems = record_problems(rec)
    if problems:
        return False, [f"the record contradicts itself: {p}" for p in problems]
    now = listing(build_once(scratch, "now"), fixed=True)
    apart = differences(rec["files_with_the_stamp_fixed"], now)
    if apart:
        return False, [f"{a} (first: the record; second: this tree)" for a in apart]
    return True, [
        f"{len(now)} files, digest {digest(now)[:12]} with the stamp fixed: the build of "
        f"this tree is the one recorded at {rec['made_at_commit'][:12]}"
    ]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--status", action="store_true", help="say CURRENT or STALE; exit 0")
    mode.add_argument("--check", action="store_true", help="exit 1 unless CURRENT")
    args = ap.parse_args(argv)
    # Under a name .gitignore already holds, so that the scratch does not make the tree dirty.
    scratch = Path(tempfile.mkdtemp(prefix=".dataset-build-dry-run-", dir=ROOT))
    try:
        if args.status or args.check:
            current, said = status(scratch)
            print("CURRENT" if current else "STALE")
            for line in said:
                print(f"  {line}")
            return 0 if current or args.status else 1
        rec = make(scratch)
        bad = [c["check"] for c in rec["dry_run"]["validator_checks"] if not c["passed"]]
        problems = record_problems(rec)
        if bad or problems:
            print(f"FAIL, nothing written: validator {bad}; {problems}")
            return 1
        RECORD.parent.mkdir(parents=True, exist_ok=True)
        RECORD.write_text(json.dumps(rec, indent=1) + "\n")
        print(
            f"wrote {RECORD.relative_to(ROOT)}: {rec['files']} files, two builds equal, "
            f"{len(rec['dry_run']['validator_checks'])} validator checks passed, nothing uploaded"
        )
        return 0
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
