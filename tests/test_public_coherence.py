"""Offline public-artifact coherence gate for the round-31 operations round."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_zenodo_citation_llms_and_paper_label_are_mutually_consistent():
    zenodo = json.loads((ROOT / ".zenodo.json").read_text())
    cff = (ROOT / "CITATION.cff").read_text()
    paper = (ROOT / "paper" / "lacuna-v1.tex").read_text()
    llms = (ROOT / "llms.txt").read_text()
    version = zenodo["version"]
    assert version.endswith("-draft")
    assert f"version: {version}" in cff
    assert f"\\texttt{{{version}}}" in paper
    assert version in llms
    assert "This version, paper-v2.2" not in zenodo["notes"]
    assert "not deposited" in zenodo["notes"]
    assert "no version DOI" in zenodo["notes"]


def test_6s_7s_headline_counts_are_artifact_bound_across_public_surfaces():
    s6 = json.loads((ROOT / "artifacts" / "study6s" / "confirm.json").read_text())
    s7 = json.loads((ROOT / "artifacts" / "study7s" / "confirm.json").read_text())
    six = s6["conditions"]["q1"]["itt"]
    q1 = s7["conditions"]["q1"]
    seven = q1["itt"]
    prereg = (ROOT / "docs" / "PREREG-STUDY7S.md").read_text()
    m = re.search(r"covers at least (\d+) of the (\d+)\s+planned q1 runs", prereg)
    assert m
    required = int(m.group(1))
    rule_add = q1["head_to_head_rules"]["rule_add"]["coverage"]["covered"]
    rule_ratio = q1["head_to_head_rules"]["rule_ratio"]["coverage"]["covered"]
    fragments = {
        "six": f"{six['covered']} of {six['planned']}",
        "seven": f"{seven['covered']} of {seven['planned']}",
        "required": str(required),
        "rules": f"{rule_add} each" if rule_add == rule_ratio else f"{rule_add} and {rule_ratio}",
    }
    assert fragments == {
        "six": "144 of 150",
        "seven": "51 of 60",
        "required": "54",
        "rules": "50 each",
    }
    combined = "\n".join(
        (ROOT / name).read_text()
        for name in ("README.md", "llms.txt", "CITATION.cff", ".zenodo.json")
    )
    for fragment in fragments.values():
        assert fragment in combined
    assert "did not replicate" in combined
    assert "quiet check is not reassurance" in combined.lower()
    paper = (ROOT / "paper" / "lacuna-v1.tex").read_text()
    for macro in (
        "\\SsixQoneCovered",
        "\\SsevenQoneCovered",
        "\\SsevenQoneRequired",
        "\\SsevenRuleAddCovered",
    ):
        assert macro in paper


def test_generated_study67_macros_are_exactly_what_the_generator_writes(tmp_path):
    sys.path.insert(0, str(ROOT / "scripts"))
    import paper_tables

    target = tmp_path / "study67_macros.tex"
    paper_tables.study67_macros(target)
    assert target.read_text() == (ROOT / "paper" / "study67_macros.tex").read_text()
    text = target.read_text()
    assert "\\newcommand{\\SsevenQoneCovered}{51}" in text
    assert "\\newcommand{\\SsevenQoneRequired}{54}" in text


def test_claim_diff_exists_and_stale_reliability_language_is_absent():
    claims = (ROOT / "docs" / "PUBLIC-CLAIMS.md").read_text()
    assert "reliability clearance" in claims
    assert "EV-1 is blocked" in claims
    assert "Artifact consistency is not independent truth" in claims
    paper = (ROOT / "paper" / "lacuna-v1.tex").read_text()
    assert "Five pre-registered studies establish when that count can be relied on" not in paper
    assert "five pre-registered studies say when" not in paper
    llms = (ROOT / "llms.txt").read_text()
    assert "docs/PUBLIC-CLAIMS.md" in llms


def test_no_unverified_release_or_external_validity_claim():
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert pyproject["project"]["version"] == "1.0.0"
    init = (ROOT / "src" / "lacuna" / "__init__.py").read_text()
    assert "NOT_THE_PYPI_WHEEL" in init
    release = (ROOT / "docs" / "RELEASE.md").read_text()
    assert "None of it was done here" in release
    assert "prepared" in release or "owner" in release
    readiness = json.loads((ROOT / "artifacts" / "ev1" / "readiness.json").read_text())
    assert readiness["status"] == "BLOCKED"
    ev1_doc = (ROOT / "docs" / "EV1-READINESS.md").read_text()
    assert "protocol plus partial offline validation prototypes" in ev1_doc
    assert "harness implemented" in ev1_doc and "never" in ev1_doc
    assert "caller-supplied ID lists" in ev1_doc
    assert any("no executing transformer" in x for x in readiness["non_claims"])
    assert any("no cleaned public study archive" in x for x in readiness["non_claims"])
    public = "\n".join(
        (ROOT / name).read_text() for name in ("README.md", "llms.txt", "paper/lacuna-v1.tex")
    )
    assert "independent-host external validity" not in public or "no independent-host" in public
    assert "1.0.1 exists" not in public


def test_repro_stable_is_current_enough_to_pass_in_a_scratch_file(tmp_path):
    out = tmp_path / "stable.json"
    got = subprocess.run(
        [sys.executable, "scripts/repro_public_path.py", "--out", str(out)],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert got.returncode == 0, got.stdout + got.stderr
    report = json.loads(out.read_text())
    assert report["schema"] == "lacuna.repro-stable/v1"
    assert report["ok"] is True
    assert report["cases"]["boundary"]["checks"]["integer_lo_exact"] is True
    assert report["tolerance"] == {"relative": 1e-9, "absolute": 1e-9}


def test_ev1_power_script_check_and_schema():
    got = subprocess.run(
        [sys.executable, "scripts/ev1_power.py", "--check"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert got.returncode == 0, got.stderr
    power = json.loads((ROOT / "artifacts" / "ev1" / "power.json").read_text())
    assert power["schema"] == "lacuna.ev1.power/v1"
    assert "not the 0.7767" in power["endpoints"]["E-N1"]["discarded_effective_n_note"]
