#!/usr/bin/env python3
"""Record which SOURCE_DATE_EPOCH `make paper` takes in three copies of one commit, and
the PDF each epoch builds (D162).

The PDF's bytes depend on SOURCE_DATE_EPOCH. Until D162 `make paper` took it from
`git log` over paper/'s source, bibliography, tables and figures, so it was a function
of the copy's git history and not of the files: a merge that touched a table the paper
does not read moved it, a clone with one commit of history gave that commit's time, and
a copy with no git gave 0. Three times the committed paper/lacuna-v1.build.json then
named a PDF `make paper` did not build (docs/REPRODUCE.md). Since D162 the epoch is the
one the build manifest records while every source has the hash recorded there
(paper/build_manifest.py --epoch).

This makes three copies of HEAD in a temporary directory, asks each rule for its epoch
in each copy, builds the committed sources once at every epoch either rule named, and
writes what came out:

    full      `git clone` of this repository, the whole history
    shallow   `git clone --depth 1`, what a CI checkout has
    archive   `git archive HEAD` unpacked, no git: what a release archive unpacks to

    uv run python scripts/paper_epoch_record.py           # write the fixture
    uv run python scripts/paper_epoch_record.py --print   # the same, to stdout

Needs git and tectonic (and the network the first time tectonic runs, for its bundle).
The record is a fixture, not an artifact: no number of the paper, the README or the card
is read from it. It is of the commit, the machine and the tectonic it names; no time of
day is in it, so a rerun at the same commit with the same tectonic writes the same file.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests" / "fixtures" / "repro" / "paper_epoch.json"
NAME = "lacuna-v1"
# The line `make paper` ran until D162, as the Makefile of ef56b0e has it (`$$` is make's
# `$`), run in paper/.
OLD_RULE = (
    'echo "${SOURCE_DATE_EPOCH:-$(git log -1 --format=%ct -- '
    'lacuna-v1.tex refs.bib tables figures 2>/dev/null || echo 0)}"'
)
COPIES = ("full", "shallow", "archive")


def run(cmd: list[str], cwd: Path, env: dict[str, str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, **kw)


def make_copies(tmp: Path, env: dict[str, str]) -> dict[str, Path]:
    full, shallow, archive = (tmp / n for n in COPIES)
    run(["git", "clone", "-q", "--no-local", str(ROOT), str(full)], tmp, env, check=True)
    run(
        ["git", "clone", "-q", "--depth", "1", f"file://{ROOT}", str(shallow)], tmp, env, check=True
    )
    head = run(["git", "rev-parse", "HEAD"], ROOT, env, check=True).stdout.strip()
    for copy in (full, shallow):
        run(["git", "checkout", "-q", "--detach", head], copy, env, check=True)
    archive.mkdir()
    tar = subprocess.run(
        ["git", "archive", head], cwd=ROOT, env=env, capture_output=True, check=True
    )
    subprocess.run(["tar", "-x", "-C", str(archive)], input=tar.stdout, env=env, check=True)
    return {"full": full, "shallow": shallow, "archive": archive}


def epochs(copy: Path, env: dict[str, str]) -> dict[str, dict]:
    """What each rule answers in one copy. Neither is given a SOURCE_DATE_EPOCH."""
    paper = copy / "paper"
    old = run(["sh", "-c", OLD_RULE], paper, env)
    new = run([sys.executable, "build_manifest.py", "--epoch"], paper, env)
    return {
        "has_git": (copy / ".git").exists(),
        "git_log_before_d162": {"epoch": _int(old.stdout)},
        "manifest_since_d162": {
            "epoch": _int(new.stdout),
            "from": new.stderr.strip().rsplit("from: ", 1)[-1].rstrip(")"),
        },
    }


def _int(text: str) -> int | None:
    text = text.strip()
    return int(text) if text.lstrip("-").isdigit() else None


def build(paper: Path, epoch: int, out: Path, env: dict[str, str]) -> dict:
    out.mkdir(parents=True)
    done = run(
        ["tectonic", "-X", "compile", "--outdir", str(out), f"{NAME}.tex"],
        paper,
        {**env, "SOURCE_DATE_EPOCH": str(epoch)},
    )
    pdf = out / f"{NAME}.pdf"
    if done.returncode != 0 or not pdf.exists():
        raise SystemExit(f"tectonic failed at epoch {epoch}:\n{done.stderr[-2000:]}")
    return {"sha256": hashlib.sha256(pdf.read_bytes()).hexdigest(), "bytes": pdf.stat().st_size}


def record() -> dict:
    if not shutil.which("tectonic"):
        raise SystemExit("tectonic is not installed: nothing is recorded")
    env = {k: v for k, v in os.environ.items() if k not in ("SOURCE_DATE_EPOCH", "PYTHONPATH")}
    git = lambda *a: run(["git", *a], ROOT, env, check=True).stdout.strip()  # noqa: E731
    if git("status", "--porcelain", "--untracked-files=no"):
        raise SystemExit("the working copy differs from HEAD: commit first, the copies are of HEAD")
    manifest = json.loads((ROOT / "paper" / f"{NAME}.build.json").read_text())
    with tempfile.TemporaryDirectory(prefix="lacuna-paper-epoch-") as scratch:
        tmp = Path(scratch)
        # No copy may find a repository above the temporary directory.
        env["GIT_CEILING_DIRECTORIES"] = str(tmp)
        copies = make_copies(tmp, env)
        asked = {name: epochs(path, env) for name, path in copies.items()}
        named = sorted(
            {
                rule["epoch"]
                for copy in asked.values()
                for rule in (copy["git_log_before_d162"], copy["manifest_since_d162"])
                if rule["epoch"] is not None
            }
        )
        built = {str(e): build(copies["full"] / "paper", e, tmp / f"build-{e}", env) for e in named}
    want = manifest["pdf"]["sha256"]
    for copy in asked.values():
        for rule in (copy["git_log_before_d162"], copy["manifest_since_d162"]):
            pdf = built.get(str(rule["epoch"]))
            rule["pdf_sha256"] = pdf and pdf["sha256"]
            rule["builds_the_recorded_pdf"] = bool(pdf) and pdf["sha256"] == want
    version = run(["tectonic", "--version"], ROOT, env).stdout.strip()
    return {
        "about": "Written by scripts/paper_epoch_record.py (D162). For three copies of one "
        "commit: the SOURCE_DATE_EPOCH `make paper` took before D162 (from git log) and takes "
        "since (from the build manifest while the sources have its hashes), and whether the "
        "PDF built at that epoch is the one paper/lacuna-v1.build.json records. Each epoch "
        "was built once, from the full clone's committed sources, by tectonic directly: the "
        "tables and figures were not regenerated here. One machine, one tectonic.",
        "made_at": {
            "commit": git("rev-parse", "HEAD"),
            "commit_time": int(git("log", "-1", "--format=%ct")),
            "machine": f"{platform.system()} {platform.machine()}",
            "tectonic": version,
        },
        "recorded": {
            "file": f"paper/{NAME}.build.json",
            "source_date_epoch": manifest["source_date_epoch"],
            "pdf_sha256": want,
            "sources": manifest["sources"],
        },
        "copies": asked,
        "builds": built,
        "old_rule": OLD_RULE,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--print", action="store_true", help="write to stdout, not the fixture")
    a = p.parse_args(argv)
    text = json.dumps(record(), indent=1, sort_keys=True) + "\n"
    if a.print:
        sys.stdout.write(text)
    else:
        OUT.write_text(text)
        print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
