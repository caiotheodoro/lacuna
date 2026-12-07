#!/usr/bin/env python3
"""Record which sources paper/lacuna-v1.pdf was built from.

The PDF is not committed, so nothing in the tree says whether the PDF beside the
source is the one the source makes. Run after the build, this writes
paper/lacuna-v1.build.json: a SHA-256 of every file the build reads (the source, the
bibliography, each table it \\input's and each figure it includes) and of the PDF it
made. tests/test_paper.py fails when a source no longer has its recorded hash, and
when a PDF that is there is not the one recorded.

    python paper/build_manifest.py            # after `make paper`: write the manifest
    python paper/build_manifest.py --check    # exit 1 if the PDF or a source differs

The time of the build is not recorded: the manifest of an unchanged build is the same
file. SOURCE_DATE_EPOCH is, because the PDF's bytes depend on it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAME = "lacuna-v1"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sources(paper: Path = HERE) -> list[str]:
    """The files the build of lacuna-v1.tex reads, relative to paper/."""
    tex = re.sub(r"(?m)(?<!\\)%.*$", "", (paper / f"{NAME}.tex").read_text())
    read = [f"{NAME}.tex"]
    read += [
        f"{b}.bib" for g in re.findall(r"\\bibliography\{([^}]*)\}", tex) for b in g.split(",")
    ]
    read += [f"{t}.tex" for t in re.findall(r"\\input\{([^}]*)\}", tex)]
    for fig in re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]*)\}", tex):
        read.append(fig if Path(fig).suffix else f"{fig}.pdf")
    return sorted(set(read))


def source_hashes(paper: Path = HERE) -> dict[str, str]:
    return {rel: sha256(paper / rel) for rel in sources(paper)}


def manifest(paper: Path = HERE, epoch: int | None = None) -> dict:
    pdf = paper / f"{NAME}.pdf"
    return {
        "about": "Written by paper/build_manifest.py after a build. Hashes are SHA-256.",
        "pdf": {"file": pdf.name, "sha256": sha256(pdf), "bytes": pdf.stat().st_size},
        "source_date_epoch": epoch,
        "sources": source_hashes(paper),
    }


def pinned_epoch(paper: Path = HERE) -> int | None:
    """The repository-pinned reproduction epoch, or None when absent/malformed."""
    try:
        text = (paper / "SOURCE_DATE_EPOCH").read_text().strip()
    except OSError:
        return None
    try:
        return int(text)
    except ValueError:
        return None


def write(paper: Path = HERE, epoch: int | None = None) -> Path:
    if epoch is None:
        epoch = pinned_epoch(paper)
    out = paper / f"{NAME}.build.json"
    out.write_text(json.dumps(manifest(paper, epoch), indent=1) + "\n")
    return out


def problems(paper: Path = HERE) -> list[str]:
    """What differs between the manifest and the files beside it."""
    out = paper / f"{NAME}.build.json"
    if not out.exists():
        return [f"{out.name} does not exist"]
    recorded = json.loads(out.read_text())
    now = source_hashes(paper)
    why = [
        f"{rel} changed since the build"
        for rel in sorted(set(now) | set(recorded["sources"]))
        if now.get(rel) != recorded["sources"].get(rel)
    ]
    pinned = pinned_epoch(paper)
    if pinned is None:
        why.append("SOURCE_DATE_EPOCH is missing or is not an integer")
    elif recorded.get("source_date_epoch") != pinned:
        why.append("SOURCE_DATE_EPOCH changed since the build")
    pdf = paper / f"{NAME}.pdf"
    if not pdf.exists():
        why.append(f"{pdf.name} is not built")
    elif sha256(pdf) != recorded["pdf"]["sha256"]:
        why.append(f"{pdf.name} is not the file the manifest records")
    return why


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--check", action="store_true")
    a = p.parse_args(argv)
    if a.check:
        why = problems()
        print("\n".join(why) if why else "paper/lacuna-v1.pdf is the build of the sources")
        return 1 if why else 0
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    print(f"wrote {write(epoch=int(epoch) if epoch else None)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
