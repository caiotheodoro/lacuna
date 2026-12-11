"""Static release-prefreeze machinery: rehearsals, blanks and explicit nonclaims."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import lock_normalize  # noqa: E402

FIXTURES = ROOT / "scratch" / "fixtures" / "release-prefreeze"


def fixture_text(name: str) -> str:
    return (FIXTURES / name).read_text()


def test_root_version_rehearsal_is_exactly_one_changed_line():
    diff = lock_normalize.root_version_only_diff(
        fixture_text("uv-lock-before.txt"),
        fixture_text("uv-lock-after-root-version-only.txt"),
    )
    assert diff["changed_lines"] == 1
    assert diff["before"] == 'version = "1.0.0"'
    assert diff["after"] == 'version = "1.0.1"'
    assert diff["normalised_equal"] is True


def test_root_version_rehearsal_rejects_a_dependency_change():
    with pytest.raises(ValueError, match="exactly one line"):
        lock_normalize.root_version_only_diff(
            fixture_text("uv-lock-before.txt"),
            fixture_text("uv-lock-after-dependency-change.txt"),
        )


def test_dependency_set_comparison_separates_root_version_from_dependencies():
    before = fixture_text("uv-lock-before.txt")
    root_only = fixture_text("uv-lock-after-root-version-only.txt")
    dependency_change = fixture_text("uv-lock-after-dependency-change.txt")
    assert lock_normalize.lock_dependency_set(before) == lock_normalize.lock_dependency_set(
        root_only
    )
    assert lock_normalize.lock_dependency_set(before) != lock_normalize.lock_dependency_set(
        dependency_change
    )


def test_root_version_rehearsal_rejects_line_count_and_nonroot_changes():
    before = fixture_text("uv-lock-before.txt")
    after = before.replace('version = "1.0.0"', 'version = "1.0.1"') + "\n# extra\n"
    with pytest.raises(ValueError, match="line count"):
        lock_normalize.root_version_only_diff(before, after)

    nonroot = before.replace('version = "2.4.6"', 'version = "2.5.0"')
    with pytest.raises(ValueError, match="root version line"):
        lock_normalize.root_version_only_diff(before, nonroot)


def test_rehearsal_cli_is_offline_and_names_only_scratch_fixtures():
    proc = subprocess.run(
        [sys.executable, "scripts/lock_normalize.py", "--rehearse"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stderr
    report = json.loads(proc.stdout)
    assert report["status"].startswith("offline rehearsal only")
    assert all(path.startswith("scratch/fixtures/") for path in report["fixtures"].values())
    assert report["diff"]["changed_lines"] == 1


def test_cost_template_has_explicit_null_blanks_and_triggers():
    template = json.loads((FIXTURES / "cost-trigger-template.json").read_text())
    assert template["status"].startswith("blank prefreeze template only")
    assert template["l2a"]["cap_status"] == "draft only; not registered"
    assert template["frontier"]["cap_status"] == "plan cap; no frontier registration exists"
    for arm in ("l2a", "frontier"):
        block = template[arm]
        assert block["model"] is None
        assert block["price_page_url"] is None
        assert block["price_page_accessed_utc"] is None
        assert block["estimated_cost_usd"] is None
        assert block["paid_budget_authorization"] is None
        assert block["trigger"]
    assert "no price page read" in template["status"]


def test_release_draft_cannot_be_read_as_a_publication_claim():
    text = (ROOT / "docs" / "RELEASE-PREFREEZE-DRAFT.md").read_text()
    assert "not a release" in text
    assert "No 1.0.1" in text
    assert "not inserted into `README.md`" in text
    assert "not inserted into `docs/GUIDE.md`" in text
    assert "No live price page was read" in text
    assert "No paid call was made" in text
    assert "docs/PREREG-L2.md` does not exist" in text


def test_l2_draft_is_explicitly_prefreeze_and_costs_are_blank():
    text = (ROOT / "docs" / "STUDY-L2-DRAFT.md").read_text()
    assert "not `docs/PREREG-L2.md` and is not frozen" in text
    assert "Null means unknown or unauthorized, never zero" in text
    assert "fake in-memory provider transport" in text
    assert not (ROOT / "docs" / "PREREG-L2.md").exists()


def test_dist_check_surface_uploads_nothing():
    makefile = (ROOT / "Makefile").read_text()
    recipe = makefile.split("\ndist-check:", 1)[1].split("\n\n", 1)[0]
    assert "LACUNA_DIST_CHECK=1" in recipe
    assert "uv publish" not in recipe
    assert "twine" not in recipe
    assert "gh workflow" not in recipe


def test_registered_exact_lock_checks_are_not_weakened_in_this_lane():
    for rel in ("tests/test_study6s_report.py", "tests/test_study7s.py"):
        text = (ROOT / rel).read_text()
        assert "lock_normalize" not in text
        assert "normalised_lock_digest" not in text
