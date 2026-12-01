"""The committed build record names the epoch `make paper` would use at this commit.

`make paper` sets SOURCE_DATE_EPOCH to the time of the last commit that touched the
paper's sources (`git log -1 --format=%ct -- lacuna-v1.tex refs.bib tables figures`, run
in paper/), and the PDF's bytes depend on it. A commit or a merge that touches one of
those paths and does not rebuild leaves paper/lacuna-v1.build.json naming an earlier
epoch: the sources' hashes still match, tests/test_paper.py passes, and `make
repro-fresh` fails at its paper step because the build there rewrites the record. That
happened after a merge three times (D137; D144 and D150; D162). This test reads git and
the record only; it builds nothing, so it runs in `make validate`.

What it costs, and it is meant: at a commit that changes one of those paths the test
fails, since the epoch is that commit's own time and no build made before the commit can
have used it. The build is recorded in the commit after (docs/REPRODUCE.md).

Skipped where the answer cannot be had: no git, no repository, or a shallow clone, whose
boundary commit git reports as having touched every path.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

PAPER = Path(__file__).resolve().parents[1] / "paper"
RECORD = PAPER / "lacuna-v1.build.json"
# The paths of the Makefile's `paper` target, relative to paper/.
PATHS = ["lacuna-v1.tex", "refs.bib", "tables", "figures"]


def _git(*args: str) -> str | None:
    if shutil.which("git") is None:
        return None
    r = subprocess.run(["git", *args], cwd=PAPER, capture_output=True, text=True, check=False)
    return r.stdout.strip() if r.returncode == 0 else None


def test_the_makefile_still_takes_the_epoch_from_these_paths():
    """If the `paper` target reads other paths, PATHS above is wrong and so is the test."""
    makefile = (PAPER.parent / "Makefile").read_text()
    assert "git log -1 --format=%ct -- " + " ".join(PATHS) in makefile


def test_the_build_record_names_the_epoch_of_the_last_commit_on_the_sources():
    if _git("rev-parse", "--is-inside-work-tree") != "true":
        pytest.skip("not a git checkout: the epoch `make paper` would use is not known")
    if _git("rev-parse", "--is-shallow-repository") != "false":
        pytest.skip("shallow clone: the last commit on the paper's sources is not known")
    stamp = _git("log", "-1", "--format=%ct", "--", *PATHS)
    if not stamp:
        pytest.skip("git names no commit on the paper's sources")
    recorded = json.loads(RECORD.read_text())["source_date_epoch"]
    assert recorded == int(stamp), (
        f"paper/lacuna-v1.build.json records source_date_epoch {recorded}; the last commit "
        f"on the paper's sources is at {stamp}, which is what `make paper` uses here. The "
        "record is of an earlier build and `make repro-fresh` fails at `paper`: run `make "
        "paper` at this commit and commit the record"
    )
