"""Study 6S after the runs: the document and the card block are what the artifact gives."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
S6S = ROOT / "artifacts" / "study6s"
CONFIRM = S6S / "confirm.json"

pytestmark = pytest.mark.skipif(not CONFIRM.exists(), reason="study 6S has no analysis")


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def confirm() -> dict:
    return json.loads(CONFIRM.read_text())


def test_the_document_is_what_the_script_writes(confirm):
    report = _load("study6s_report")
    assert (ROOT / "docs" / "STUDY6S.md").read_text() == report.render(confirm)


def test_the_card_block_is_what_the_artifact_gives(confirm):
    card = json.loads((ROOT / "MEASUREMENT_CARD.json").read_text())
    assert card["study6s"] == _load("make_card").study6s_block(confirm)
    assert "not read it" in card["study6s"]["note"] and "Scripted" in card["study6s"]["note"]


def test_every_planned_run_is_in_a_denominator(confirm):
    reg = json.loads((S6S / "registered.json").read_text())
    assert confirm["plan_runs"] == len(reg["plan"]) == 264
    planned = {c: 0 for c in reg["conditions"]}
    for run in reg["plan"]:
        planned[run["condition"]] += 1
    for cond, c in confirm["conditions"].items():
        i = c["itt"]
        assert i["planned"] == planned[cond]
        assert (
            i["analysed"] + sum(1 for r in confirm["not_analysed"] if r.split("-")[1] == cond)
            == i["planned"]
        )
        assert i["covered"] <= i["analysed"]
    assert confirm["sessions_shared_between_runs"] == 0


def test_the_records_and_the_seal_are_the_ones_analysed(confirm):
    records = json.loads((S6S / "records.json").read_text())
    seal = json.loads((S6S / "runs-sha256.json").read_text())
    names = {r["run"] for r in records}
    assert len(names) == len(records) == confirm["plan_runs"] - len(confirm["not_analysed"])
    assert names <= set(seal["runs"])
    assert not names & set(confirm["not_analysed"])


def test_the_registration_was_frozen_before_the_runs_and_not_edited():
    reg = json.loads((S6S / "registered.json").read_text())
    for rel, want in reg["files_sha256"].items():
        assert hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() == want, rel


def test_the_readme_says_who_registered_it_wherever_it_names_the_study():
    text = re.sub(r"\s+", " ", (ROOT / "README.md").read_text())
    assert "study 6S" in text or "Study 6S" in text
    for m in re.finditer(r"[Ss]tudy 6S", text):
        near = text[max(0, m.start() - 700) : m.end() + 700]
        assert "scripted" in near.lower(), near
