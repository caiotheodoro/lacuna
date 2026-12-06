"""The integration validation plan is narrow at ordinary work and full at a holder."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "docs" / "INTEGRATION-VALIDATION-PLAN.md"
TIP_TESTS = (
    "tests/test_release_manifest.py::test_the_committed_manifest_is_the_tips",
    "tests/test_release_manifest.py::"
    "test_the_committed_manifest_names_a_commit_of_this_history_and_is_the_file_head_holds",
)


def text() -> str:
    return PLAN.read_text()


def test_the_plan_separates_worker_focused_closure_from_integration_broad_validation():
    page = text()
    words = " ".join(page.split())
    assert "A worker lane may run focused tests and static checks only" in words
    assert "must not run the broad pytest suite" in words
    assert "Integration may run the commands below" in page
    worker = page.index("## Worker closure surface")
    static = page.index("## Integration stage I")
    broad = page.index("## Integration stage II")
    holder = page.index("## Integration stage IV")
    assert worker < static < broad < holder
    focused = page.index("tests/test_ci_runs.py::test_the_tree_passes_the_check")
    assert focused < broad
    assert "These focused checks are not a substitute" in page


def test_the_ordinary_head_broad_command_controls_only_the_manifest_tip_tests():
    page = text()
    lines = [line.strip() for line in page.splitlines() if line.strip().startswith("--deselect")]
    assert [line.split()[1] for line in lines] == list(TIP_TESTS)
    source = (ROOT / "tests" / "test_release_manifest.py").read_text()
    for node in TIP_TESTS:
        name = node.rsplit("::", 1)[1]
        assert f"def {name}(" in source
    words = " ".join(page.split())
    assert "controlled for this stage only, not waived" in words
    assert "no other deselection is allowed" in words
    assert "The command must exit zero" in words
    assert "Do not broaden the deselection list" in words
    assert "partial/interrupted run" in words


def test_the_full_unmodified_validate_is_reserved_to_holder_validation():
    page = text()
    broad = page.index("## Integration stage II")
    preholder = page.index("## Integration stage III")
    holder = page.index("## Integration stage IV")
    assert broad < preholder < holder
    after = page[holder:]
    assert "make release-holder-preflight" in page[preholder:holder]
    assert "make validate" in after
    assert "No deselection is allowed at a holder" in after
    assert "must pass as part of holder validation" in after
    assert "docs/EVIDENCE-ORDER-RUNBOOK.md" in after


def test_the_plan_does_not_turn_ordinary_head_validation_into_release_clearance():
    words = " ".join(text().split())
    assert "never push an ordinary-work commit merely because stage II passed" in words
    assert "authorizes no push, tag, release upload, owner decision, public claim" in words
    assert "arXiv action" in words
    assert "ordinary-head broad validation is green" in words
    assert "holder validation is green" in words


def test_every_command_the_plan_names_exists():
    page = text()
    makefile = (ROOT / "Makefile").read_text()
    for target in re.findall(r"^make ([a-z0-9-]+)", page, re.MULTILINE):
        assert re.search(rf"^{re.escape(target)}:", makefile, re.MULTILINE), target
    for script in re.findall(r"uv run python (scripts/\S+\.py)", page):
        assert (ROOT / script).is_file(), script
    for line in page.splitlines():
        parts = line.strip().split()
        if not parts or not parts[0].startswith("tests/test"):
            continue
        path, name = parts[0].split("::", 1)
        assert f"def {name}(" in (ROOT / path).read_text(), parts[0]
