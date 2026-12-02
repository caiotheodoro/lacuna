#!/usr/bin/env python3
"""Record which paper sources each `paper-v*` tag names, and write artifacts/paper_versions.json.

A version label is a claim that a text is one text. After the tag `paper-v2.2` was made,
the paper's source was edited and the tree went on calling itself `paper-v2.2`: two texts
under one label (D134). This script reads the tags of the local repository and, for each,
the git blob id of every file the build of paper/lacuna-v1.tex reads at that commit (the
source, the bibliography, each table it \\input's and each figure it includes; the rule is
paper/build_manifest.py's). tests/test_paper_versions.py holds the tree to the file with
no git and no network: a tree whose label is the name of a tag must have that tag's
sources, byte for byte.

A blob id is git's: sha1 of "blob <length>\\0" and the bytes. Anyone can check a line of
the artifact with `git rev-parse <tag>:paper/<file>`.

It needs git and the tags (`git fetch --tags`), so it is not part of `make validate`.
A tag is never made, moved or deleted here.

Usage: uv run python scripts/paper_versions.py [--out PATH] [--check]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts" / "paper_versions.json"
PAPER = "paper"
NAME = "lacuna-v1"
TAG_PATTERN = "paper-v*"
# A label that is a deposit's or a tag's: paper-v<major>.<minor>. Anything after it
# (`-draft`) marks a text that is neither.
RELEASE_LABEL = re.compile(r"paper-v\d+\.\d+")


def blob_id(data: bytes) -> str:
    """The id git gives these bytes as a blob."""
    return hashlib.sha1(b"blob %d\x00" % len(data) + data).hexdigest()  # noqa: S324 - git's id


def sources_of(tex: str) -> list[str]:
    """The files the build of this source reads, relative to paper/ (build_manifest.sources)."""
    tex = re.sub(r"(?m)(?<!\\)%.*$", "", tex)
    read = [f"{NAME}.tex"]
    read += [
        f"{b}.bib" for g in re.findall(r"\\bibliography\{([^}]*)\}", tex) for b in g.split(",")
    ]
    read += [f"{t}.tex" for t in re.findall(r"\\input\{([^}]*)\}", tex)]
    for fig in re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]*)\}", tex):
        read.append(fig if Path(fig).suffix else f"{fig}.pdf")
    return sorted(set(read))


def tree_sources(root: Path = ROOT) -> dict[str, str | None]:
    """{file: blob id} for what the working copy's paper reads; None for a file not there."""
    paper = root / PAPER
    out: dict[str, str | None] = {}
    for rel in sources_of((paper / f"{NAME}.tex").read_text()):
        path = paper / rel
        out[rel] = blob_id(path.read_bytes()) if path.is_file() else None
    return out


def tree_label(root: Path = ROOT) -> str:
    return json.loads((root / ".zenodo.json").read_text())["version"]


def _git(*args: str, root: Path = ROOT) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)


def tag_sources(tag: str, root: Path = ROOT) -> dict:
    """The commit a tag names and the blob ids of the paper's sources there."""
    commit = _git("rev-parse", f"{tag}^{{commit}}", root=root).stdout.strip()
    shown = _git("show", f"{commit}:{PAPER}/{NAME}.tex", root=root)
    if shown.returncode != 0:
        # An earlier paper was another file; nothing is said about it.
        return {"commit": commit, "sources": None}
    sources: dict[str, str | None] = {}
    for rel in sources_of(shown.stdout):
        r = _git("rev-parse", "--verify", "-q", f"{commit}:{PAPER}/{rel}", root=root)
        sources[rel] = r.stdout.strip() if r.returncode == 0 else None
    return {"commit": commit, "sources": sources}


def collect(root: Path = ROOT) -> dict:
    listed = _git("tag", "-l", TAG_PATTERN, root=root)
    if listed.returncode != 0:
        raise SystemExit(f"git tag failed: {listed.stderr.strip()}")
    tags = sorted(listed.stdout.split())
    if not tags:
        raise SystemExit("this copy has no paper-v* tag: run `git fetch --tags` first")
    return {
        "about": (
            "Written by scripts/paper_versions.py from the tags of the repository. For each "
            "paper-v* tag: the commit it names and git's blob id of each file the build of "
            "paper/lacuna-v1.tex reads there (null sources: that commit has no such file). "
            "tests/test_paper_versions.py holds the tree's version label to it."
        ),
        "tags": {tag: tag_sources(tag, root) for tag in tags},
    }


def differing(tree: dict[str, str | None], tagged: dict[str, str | None]) -> list[str]:
    """The files in which the tree's paper and a tag's are not the same bytes."""
    return sorted(rel for rel in tree.keys() | tagged.keys() if tree.get(rel) != tagged.get(rel))


def version_problems(
    recorded: dict, label: str, tree: dict[str, str | None], tex: str, docs: dict[str, str]
) -> list[str]:
    """Each way the tree's version label names more than one text, or a tag that is not there.

    `docs` are the documents that state the label ({name: text}); `tex` is the paper's source.
    """
    problems: list[str] = []
    tags = recorded["tags"]
    if not re.fullmatch(r"paper-v\d+\.\d+(-draft)?", label):
        problems.append(f"the version label {label!r} is neither paper-vX.Y nor paper-vX.Y-draft")
        return problems
    if label in tags:
        tagged = tags[label]["sources"]
        if tagged is None:
            problems.append(f"the tag {label} holds no {NAME}.tex; the tree's label is its name")
        elif diff := differing(tree, tagged):
            problems.append(
                f"two texts are labelled {label}: the tag (commit {tags[label]['commit'][:7]}) "
                f"and this tree differ in {', '.join(diff)}. The tag is not moved: give the "
                "tree the next label with -draft"
            )
    elif RELEASE_LABEL.fullmatch(label):
        problems.append(
            f"the tree is labelled {label}, which no tag names: a text that is not tagged "
            f"is {label}-draft until the tag is made on the commit deposited"
        )
    base = RELEASE_LABEL.match(label).group(0)
    if label.endswith("-draft") and base in tags:
        problems.append(f"{label} is a draft of {base}, already a tag: take the next number")
    dates = re.findall(r"(?m)^\\date\{.*$", tex)
    if len(dates) != 1 or f"\\texttt{{{label}}}" not in dates[0]:
        problems.append(f"the paper's \\date line does not carry the label {label}")
    for stale in sorted(set(re.findall(r"paper-v\d+\.\d+(?:-draft)?", " ".join(dates))) - {label}):
        problems.append(f"the paper's \\date line carries {stale}; the tree is {label}")
    for name, text in docs.items():
        if label not in text:
            problems.append(f"{name} does not name the tree's label {label}")
        if label not in tags and re.search(rf"(?i)\btag\s+`?{re.escape(label)}(?![\w.-])", text):
            problems.append(f"{name} calls {label} a tag; no tag has that name")
    return problems


# A file saying which version it is: "This version, paper-vX.Y", "this version
# (paper-vX.Y)", and the paper's date line, "this version 30 November 2026
# (\\texttt{paper-vX.Y})". The notes of .zenodo.json said "This version, paper-v2.2"
# beside `"version": "paper-v2.3-draft"` from D134 until D178.
THIS_VERSION = re.compile(
    r"(?i)\bthis version\b(?:\s+\d{1,2}\s+[a-z]+\s+\d{4})?[\s,(:`]*(?:\\texttt\{)?"
    r"(paper-v\d+\.\d+(?:-draft)?)"
)


def stated_version_problems(label: str, texts: dict[str, str]) -> list[str]:
    """Each place a text says "this version" of a label that is not the tree's.

    `texts` are {name: text}: the documents, the paper's source and each string field of
    .zenodo.json. A label named in any other sentence (an earlier version, a tag) is not
    this function's business.
    """
    return [
        f"{name} says this version is {stated}; the tree is {label}"
        for name, text in texts.items()
        for stated in sorted(set(THIS_VERSION.findall(text)) - {label})
    ]


def stated_texts(root: Path = ROOT) -> dict[str, str]:
    """The texts `stated_version_problems` reads in this tree."""
    texts = {n: (root / n).read_text() for n in ("README.md", "CITATION.cff", "llms.txt")}
    texts[f"{PAPER}/{NAME}.tex"] = (root / PAPER / f"{NAME}.tex").read_text()
    meta = json.loads((root / ".zenodo.json").read_text())
    texts |= {f".zenodo.json {k}": v for k, v in meta.items() if isinstance(v, str)}
    return texts


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 on a problem")
    args = ap.parse_args()
    if args.check:
        recorded = json.loads(args.out.read_text())
        problems = []
        if recorded != collect():
            problems.append(f"{args.out.name} is not what the tags give: rerun without --check")
        docs = {n: (ROOT / n).read_text() for n in ("README.md", "CITATION.cff", "llms.txt")}
        tex = (ROOT / PAPER / f"{NAME}.tex").read_text()
        problems += version_problems(recorded, tree_label(), tree_sources(), tex, docs)
        problems += stated_version_problems(tree_label(), stated_texts())
        for p in problems:
            print(p, file=sys.stderr)
        raise SystemExit(1 if problems else 0)
    args.out.write_text(json.dumps(collect(), indent=1, sort_keys=True) + "\n")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
