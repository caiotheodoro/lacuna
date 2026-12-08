"""The integration validation plan is narrow at ordinary work and full at a holder."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "docs" / "INTEGRATION-VALIDATION-PLAN.md"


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


def test_the_ordinary_head_broad_command_is_the_whole_suite_without_deselection():
    page = text()
    broad = page[page.index("## Integration stage II") : page.index("## Integration stage III")]
    assert "--deselect" not in broad
    assert "LACUNA_DATASET_TESTS_SHARDS=1 uv run pytest -q" in broad
    assert "mutation-test composition serial" in " ".join(broad.split())
    assert "D314" in broad and "lifecycle-aware" in broad
    words = " ".join(broad.split())
    assert "no deselection" in words
    assert "The command must exit zero" in words
    assert "Do not add a deselection" in words
    assert "partial/interrupted run" in words


def test_compositional_share_validation_is_not_the_serial_stage_ii_gate():
    page = text()
    broad = page[page.index("## Integration stage II") : page.index("## Integration stage III")]
    words = " ".join(broad.split())
    assert "make validate-shares" in words
    assert "not this stage-II serial command" in words
    assert "does not satisfy the endgame's pre-holder machine gate" in words
    assert "hosted four-share run" in words and "compositional" in words
    assert "endpoint_custody.py write OUT" in words
    assert "scattered `.git` residue" in page
    assert "not continuous monitoring, holder validation or release evidence" in words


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


def test_the_plan_distinguishes_integration_publication_from_release_publication():
    page = text()
    words = " ".join(page.split())
    boundary = page.index("## Publication boundary")
    acceptance = page.index("## Acceptance wording")
    assert boundary < acceptance
    assert "Integration publication" in words
    assert "pushing an ordinary-work commit to a worker or integration branch" in words
    assert "review or hosted validation can read that exact commit" in words
    assert "advances no release stage" in words
    assert "Release publication" in words
    assert "pushing a holder or evidence commit as part of that order" in words
    assert "pushing a tag or notes ref" in words


def test_the_plan_does_not_turn_ordinary_head_validation_into_release_clearance():
    words = " ".join(text().split())
    assert "Stage II green never authorizes release publication" in words
    assert "integration publication never upgrades ordinary-head validation" in words
    assert "into holder validation or release readiness" in words
    assert (
        "authorizes no release publication, tag, release upload, owner decision, "
        "public claim" in words
    )
    assert "arXiv action" in words
    assert "ordinary-head broad validation is green" in words
    assert "holder validation is green" in words
    assert "never push an ordinary-work commit merely because stage II passed" not in words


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
