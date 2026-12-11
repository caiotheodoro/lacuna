from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import decisions_index  # noqa: E402


def test_owner_review_lists_every_unread_entry_exactly_once():
    entries = decisions_index.parse_entries((ROOT / "docs" / "DECISIONS.md").read_text())
    unread = [entry.number for entry in entries if entry.owner_pending]
    text = (ROOT / "docs" / "OWNER-REVIEW.md").read_text()
    listed = [int(n) for n in re.findall(r"^\| D(\d+) \|", text, re.M)]
    assert listed == unread
    assert len(listed) == len(set(listed))


def test_owner_review_is_pending_and_not_a_verdict():
    text = (ROOT / "docs" / "OWNER-REVIEW.md").read_text().lower()
    assert "**pending.**" in text
    assert "owner must read" in text
    verdict_rows = [
        line
        for line in text.splitlines()
        if line.startswith("| d")
        and (" accepted" in line or " rejected" in line or " amended" in line)
    ]
    assert verdict_rows == []


def test_owner_review_covers_the_38_entries_pending_at_base():
    text = (ROOT / "docs" / "OWNER-REVIEW.md").read_text()
    listed = [int(n) for n in re.findall(r"^\| D(\d+) \|", text, re.M)]
    assert listed == [121, 124, 128, 130, 132, 133, 134, 135, 136, 137, 139, *range(141, 169)]
