from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def rendered_plan_status() -> str:
    spec = importlib.util.spec_from_file_location(
        "plan_status", ROOT / "scripts" / "plan_status.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.render()


def rows() -> list[list[str]]:
    result = []
    for line in (ROOT / "docs" / "PLAN-STATUS.md").read_text().splitlines():
        if line.startswith("| ") and not line.startswith("|---") and "Plan item" not in line:
            result.append([cell.strip() for cell in line.strip().strip("|").split("|")])
    return result


def test_plan_status_is_current():
    proc = subprocess.run(
        [sys.executable, "scripts/plan_status.py", "--check"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_stale_unintegrated_branches_sentence_cannot_return():
    text = rendered_plan_status()
    assert "issue branches for stakes, prior tools, τ², L2 and the" not in text
    assert "release have not integrated" not in text
    assert "preparation scaffolds have integrated" in text
    assert "owner review" in text
    assert "external assets" in text
    assert "paid authorization" in text
    assert "result evidence remain open" in text


def test_stakes_trigger_requires_owner_review_without_claiming_it():
    row = next(row for row in rows() if row[0] == "Action unit weighted by cost")
    assert row[2] == "open"
    assert row[3].startswith(
        "Trigger: owner review/acceptance of the landed `artifacts/stakes.json`"
    )
    assert "stakes artifact lands" not in row[3]


def test_every_open_row_has_a_trigger():
    open_rows = [row for row in rows() if row[2] == "open"]
    assert open_rows
    assert all(row[3].startswith("Trigger:") for row in open_rows)


def test_no_row_claims_l2_tau2_prior_tools_or_release_results_that_do_not_exist():
    text = (ROOT / "docs" / "PLAN-STATUS.md").read_text()
    for phrase in (
        "artifacts/l2/confirm.json",
        "artifacts/robustness/prior-tools-h2h.json`",
        "`src/lacuna/envs/tau2_retail/`",
    ):
        assert phrase not in text or "Trigger:" in text
    assert "lacuna-mse` 1.0.1" not in text


def test_statuses_are_controlled_and_rows_cover_plan_areas():
    allowed = {
        "delivered",
        "delivered with limitations",
        "delivered with auditor caveat",
        "closed not built",
        "partially delivered",
        "open",
    }
    assert all(row[2] in allowed for row in rows())
    joined = "\n".join(" | ".join(row) for row in rows())
    for phrase in (
        "L2 adaptive adversary",
        "τ²-bench environment",
        "Frontier-model check",
        "pip library",
        "Week 0",
        "Weeks 10-12",
    ):
        assert phrase in joined


def test_cited_decision_numbers_exist_in_log():
    log = (ROOT / "docs" / "DECISIONS.md").read_text()
    existing = {int(n) for n in re.findall(r"^\*\*D(\d+)\.", log, re.M)}
    cited = {
        int(n) for n in re.findall(r"\bD(\d+)\b", (ROOT / "docs" / "PLAN-STATUS.md").read_text())
    }
    assert cited <= existing
