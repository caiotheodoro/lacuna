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
    python paper/build_manifest.py --epoch    # print the SOURCE_DATE_EPOCH of the build
    python paper/build_manifest.py --toolchain  # the tectonic and bundles here, and recorded

The time of the build is not recorded: the manifest of an unchanged build is the same
file. SOURCE_DATE_EPOCH is, because the PDF's bytes depend on it.

Which epoch a build takes (`--epoch`, read by `make paper`; D162). While every source
has the hash the manifest records, the epoch is the one the manifest records: the PDF is
then a function of the committed files alone, the same in a clone, a shallow clone, a
merge of branches that left the sources alone, and an unpacked archive with no git.
When a source has changed, the epoch is the time of the last commit that touched a file
the build reads (not any file of paper/tables: most tables there are not read by the
paper), or 0 where git cannot say; the build then records it. A SOURCE_DATE_EPOCH already
in the environment wins over both, and the manifest records what was used.

Which tectonic made it (`toolchain`; D172). The PDF is also a function of the tectonic
that set it and of the TeX bundle tectonic downloaded. The manifest records both as they
were on the machine that built the recorded PDF: the version tectonic prints, the SHA-256
of its executable, the platform, and every bundle in tectonic's cache (the address asked
for, the digest tectonic keeps for it, and the address it was sent on to). They are a
record and not a condition: the PDF's hash is the test, and a PDF with the recorded hash
is the recorded PDF whatever built it. So `--check` never fails on a toolchain alone; when
the PDF differs it says how the toolchain here differs from the recorded one, which is the
first thing to look at. A build that makes the recorded PDF again leaves the recorded
toolchain as it is (the manifest of an unchanged build is the same file, on any machine);
a manifest written before D172 has no toolchain, and the first such build writes one.
Not recorded: the fonts and libraries are inside the bundle and the executable; a format
file tectonic generates from the bundle is not hashed.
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


TOOLCHAIN_ABOUT = (
    "The tectonic on the machine that built the recorded PDF, and the bundles in its cache "
    "then (`make paper` names no bundle, so with one entry it is the one the build read). "
    "A record, not a condition: a PDF with the recorded hash is the recorded PDF."
)
_UNSET = object()


def _stdout(cmd: list[str]) -> str | None:
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def cached_bundles(cache: Path) -> list[dict]:
    """The bundles in a tectonic cache: for each address tectonic was asked for (the file
    names of urls/, in which a character that is not a letter or digit is `,<code>,`), the
    digest it keeps there and the address redirects/ says it was sent on to."""
    found = []
    urls = cache / "urls"
    for entry in sorted(urls.iterdir()) if urls.is_dir() else []:
        if not entry.is_file():
            continue
        digest = entry.read_text().strip()
        sent_on = cache / "redirects" / f"{digest}.txt"
        found.append(
            {
                "url": re.sub(r",(\d+),", lambda m: chr(int(m.group(1))), entry.name),
                "digest": digest,
                "resolved": sent_on.read_text().strip() if sent_on.is_file() else None,
            }
        )
    return found


def toolchain(tectonic: str | None = None) -> dict | None:
    """The tectonic on this machine and the bundles in its cache; None with no tectonic.
    The cache's place is asked of tectonic and is not recorded (it is a path of a home)."""
    exe = tectonic or shutil.which("tectonic")
    if not exe:
        return None
    printed = _stdout([exe, "--version"])
    version = re.search(r"\d+\.\d+\.\d+", printed or "")
    cache = _stdout([exe, "-X", "show", "user-cache-dir"])
    return {
        "about": TOOLCHAIN_ABOUT,
        "tectonic": {
            "version": version.group(0) if version else None,
            "sha256": sha256(Path(exe)),
            "platform": f"{platform.system()} {platform.machine()}",
        },
        "bundles": cached_bundles(Path(cache.splitlines()[-1])) if cache else [],
    }


def toolchain_differences(recorded: dict | None, here: dict | None) -> list[str]:
    """How the toolchain here differs from a recorded one. Empty when either is unknown:
    nothing is said about what cannot be read."""
    if not recorded or not here:
        return []
    why = []
    was, now = recorded.get("tectonic") or {}, here.get("tectonic") or {}
    if was.get("version") != now.get("version"):
        why.append(f"tectonic {now.get('version')} here, {was.get('version')} recorded")
    elif (was.get("platform"), was.get("sha256")) != (now.get("platform"), now.get("sha256")):
        why.append(
            f"another tectonic {now.get('version')} executable here "
            f"({now.get('platform')}, sha256 {str(now.get('sha256'))[:12]}) than the recorded "
            f"one ({was.get('platform')}, sha256 {str(was.get('sha256'))[:12]})"
        )
    had = {b["digest"]: b["url"] for b in recorded.get("bundles") or []}
    has = {b["digest"]: b["url"] for b in here.get("bundles") or []}
    if set(had) != set(has):

        def show(d: dict) -> str:
            return ", ".join(f"{u} ({k[:12]})" for k, u in sorted(d.items())) or "none"

        why.append(f"bundles in the cache here: {show(has)}; recorded: {show(had)}")
    return why


def manifest(paper: Path = HERE, epoch: int | None = None, tools: object = _UNSET) -> dict:
    pdf = paper / f"{NAME}.pdf"
    return {
        "about": "Written by paper/build_manifest.py after a build. Hashes are SHA-256.",
        "pdf": {"file": pdf.name, "sha256": sha256(pdf), "bytes": pdf.stat().st_size},
        "source_date_epoch": epoch,
        "sources": source_hashes(paper),
        "toolchain": toolchain() if tools is _UNSET else tools,
    }


def write(paper: Path = HERE, epoch: int | None = None, tools: object = _UNSET) -> Path:
    """Write the manifest of the build beside it. The toolchain is the one here (`tools`
    stands in for it in tests), unless this build made the recorded PDF again from the
    recorded sources at the recorded epoch and a toolchain is recorded: that one stays, so
    the manifest of an unchanged build is the same file whichever machine rebuilt it."""
    out = paper / f"{NAME}.build.json"
    new = manifest(paper, epoch, tools)
    if out.exists():
        try:
            old = json.loads(out.read_text())
        except ValueError:
            old = {}
        same = all(old.get(k) == new[k] for k in ("pdf", "source_date_epoch", "sources"))
        if same and old.get("toolchain"):
            for line in toolchain_differences(old["toolchain"], new["toolchain"]):
                print(f"paper: the recorded PDF, built again with {line}", file=sys.stderr)
            new["toolchain"] = old["toolchain"]
    out.write_text(json.dumps(new, indent=1) + "\n")
    return out


def problems(paper: Path = HERE, tools: object = _UNSET) -> list[str]:
    """What differs between the manifest and the files beside it. The toolchain is never
    one of them; when the PDF differs, how the toolchain here differs is added to that line."""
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
    pdf = paper / f"{NAME}.pdf"
    if not pdf.exists():
        why.append(f"{pdf.name} is not built")
    elif sha256(pdf) != recorded["pdf"]["sha256"]:
        line = f"{pdf.name} is not the file the manifest records"
        here = toolchain() if tools is _UNSET else tools
        tool = toolchain_differences(recorded.get("toolchain"), here)
        if tool:
            line += " (the toolchain differs: " + "; ".join(tool) + ")"
        elif not recorded.get("toolchain"):
            line += " (the manifest records no toolchain to compare with)"
        why.append(line)
    return why


def recorded_epoch(paper: Path = HERE) -> int | None:
    """The manifest's epoch, if every source still has the hash the manifest records."""
    out = paper / f"{NAME}.build.json"
    if not out.exists():
        return None
    recorded = json.loads(out.read_text())
    epoch = recorded.get("source_date_epoch")
    if not isinstance(epoch, int) or isinstance(epoch, bool):
        return None
    try:
        now = source_hashes(paper)
    except OSError:
        return None
    return epoch if now == recorded.get("sources") else None


def git_epoch(paper: Path = HERE) -> int | None:
    """Time of the last commit that touched a file the build reads; None with no git."""
    try:
        done = subprocess.run(
            ["git", "log", "-1", "--format=%ct", "--", *sources(paper)],
            cwd=paper,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    text = done.stdout.strip()
    return int(text) if done.returncode == 0 and text.isdigit() else None


def build_epoch(paper: Path = HERE, environ: dict[str, str] | None = None) -> tuple[int, str]:
    """The SOURCE_DATE_EPOCH a build of these sources takes, and where it came from."""
    env = os.environ if environ is None else environ
    given = env.get("SOURCE_DATE_EPOCH", "").strip()
    if given:
        return int(given), "environment"
    pinned = recorded_epoch(paper)
    if pinned is not None:
        return pinned, "manifest"
    from_git = git_epoch(paper)
    if from_git is not None:
        return from_git, "git"
    return 0, "none"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--check", action="store_true")
    p.add_argument("--epoch", action="store_true", help="print the epoch a build takes")
    p.add_argument(
        "--toolchain",
        action="store_true",
        help="print the tectonic and bundles here and how they differ from the recorded ones",
    )
    a = p.parse_args(argv)
    if a.toolchain:
        here = toolchain()
        out = HERE / f"{NAME}.build.json"
        recorded = json.loads(out.read_text()).get("toolchain") if out.exists() else None
        print(json.dumps({"here": here, "recorded": recorded}, indent=1))
        if here is None:
            print("paper: tectonic is not installed here", file=sys.stderr)
        elif recorded is None:
            print("paper: the manifest records no toolchain", file=sys.stderr)
        else:
            same = ["the toolchain here is the recorded one"]
            why = toolchain_differences(recorded, here) or same
            print("\n".join(f"paper: {line}" for line in why), file=sys.stderr)
        return 0
    if a.epoch:
        epoch, origin = build_epoch()
        print(f"paper: SOURCE_DATE_EPOCH={epoch} (from: {origin})", file=sys.stderr)
        print(epoch)
        return 0
    if a.check:
        why = problems()
        print("\n".join(why) if why else "paper/lacuna-v1.pdf is the build of the sources")
        return 1 if why else 0
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    print(f"wrote {write(epoch=int(epoch) if epoch else None)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
