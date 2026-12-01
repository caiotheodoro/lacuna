"""The record of which SOURCE_DATE_EPOCH `make paper` takes in three copies of one commit
(tests/fixtures/repro/paper_epoch.json, written by scripts/paper_epoch_record.py; D162).
The rule itself is tested in tests/test_paper.py; this holds the record to what it says."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "paper" / "lacuna-v1.build.json"
EPOCH_RECORD = ROOT / "tests" / "fixtures" / "repro" / "paper_epoch.json"


def test_the_recorded_copies_build_the_recorded_pdf_under_the_new_rule_only():
    """tests/fixtures/repro/paper_epoch.json (scripts/paper_epoch_record.py): at the commit
    it names, three copies of the tree (the whole history, one commit of it, no git) each
    gave another epoch under the old rule and none built the recorded PDF; under the new
    rule each gave the manifest's and built it. The record is of that commit: the
    committed manifest is compared only while the sources are still the ones it lists."""
    rec = json.loads(EPOCH_RECORD.read_text())
    assert set(rec["copies"]) == {"full", "shallow", "archive"}
    want, pinned = rec["recorded"]["pdf_sha256"], rec["recorded"]["source_date_epoch"]
    assert rec["builds"][str(pinned)]["sha256"] == want
    old = {name: c["git_log_before_d162"] for name, c in rec["copies"].items()}
    new = {name: c["manifest_since_d162"] for name, c in rec["copies"].items()}
    for name, rule in new.items():
        assert rule == {
            "epoch": pinned,
            "from": "manifest",
            "pdf_sha256": want,
            "builds_the_recorded_pdf": True,
        }, name
    for name, rule in old.items():
        assert rule["builds_the_recorded_pdf"] is (
            rec["builds"][str(rule["epoch"])]["sha256"] == want
        ), name
    assert not any(rule["builds_the_recorded_pdf"] for rule in old.values())
    assert len({rule["epoch"] for rule in old.values()}) == 3, "the old rule gave one epoch twice"
    assert old["archive"]["epoch"] == 0 and not rec["copies"]["archive"]["has_git"]
    assert old["shallow"]["epoch"] == rec["made_at"]["commit_time"]
    # One PDF per epoch: the epoch is the only thing that differed between the builds.
    hashes = [b["sha256"] for b in rec["builds"].values()]
    assert len(set(hashes)) == len(hashes) == 4
    now = json.loads(MANIFEST.read_text())
    if now["sources"] == rec["recorded"]["sources"]:
        assert (now["pdf"]["sha256"], now["source_date_epoch"]) == (want, pinned)
