"""Study 7S after the runs: the document and the card block are what the artifact gives,
the predictions shown are the registration's, and the floors are in every table."""

import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
S7S = ROOT / "artifacts" / "study7s"
CONFIRM = S7S / "confirm.json"
sys.path.insert(0, str(ROOT / "scripts"))

pytestmark = pytest.mark.skipif(not CONFIRM.exists(), reason="study 7S has no analysis")


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def confirm() -> dict:
    return json.loads(CONFIRM.read_text())


def test_the_document_is_what_the_script_writes(confirm):
    assert (ROOT / "docs" / "STUDY7S.md").read_text() == _load("study7s_report").render(confirm)


def test_the_card_block_is_what_the_artifact_gives(confirm):
    card = json.loads((ROOT / "MEASUREMENT_CARD.json").read_text())
    assert card["study7s"] == _load("make_card").study7s_block(confirm)
    assert "not read it" in card["study7s"]["note"] and "Scripted" in card["study7s"]["note"]


def test_the_predictions_the_document_shows_are_the_registrations():
    report = _load("study7s_report")
    text = " ".join((ROOT / "docs" / "PREREG-STUDY7S.md").read_text().split())
    for want in (*report.PREDICTED.values(), *report.PREDICTED_R.values()):
        assert want in text, want
    for line in ("Prediction: achieved", "Prediction: does not tell them",
                 "Prediction: does not repair"):  # fmt: skip
        assert line in text


def test_every_planned_run_is_in_a_denominator(confirm):
    reg = json.loads((S7S / "registered.json").read_text())
    assert confirm["plan_runs"] == len(reg["plan"]) == 96
    for cond, c in confirm["conditions"].items():
        planned = sum(r["condition"] == cond for r in reg["plan"])
        gone = sum(1 for r in confirm["not_analysed"] if r.split("-")[1] == cond)
        assert c["planned"] == planned == c["analysed"] + gone
        for row in c["itt_by_estimator"].values():
            assert row["planned"] == planned and row["covered"] <= c["analysed"]
    assert confirm["sessions_shared_between_runs"] == 0


def test_the_floors_and_the_rules_are_in_every_table(confirm):
    for c in confirm["conditions"].values():
        for name in ("trust_trace", "union_count", "union_bound", "rule_ratio", "rule_add",
                     "ll_sa_hom", "ll_sa_hom_gated"):  # fmt: skip
            assert name in c["itt_by_estimator"], name
    doc = (ROOT / "docs" / "STUDY7S.md").read_text()
    for name in ("trust_trace", "union_count", "union_bound"):
        assert doc.count(f"| `{name}` | floor |") == len(confirm["conditions"])


def test_the_records_and_the_seal_are_the_ones_analysed(confirm):
    records = json.loads((S7S / "records.json").read_text())
    seal = json.loads((S7S / "runs-sha256.json").read_text())
    names = {r["run"] for r in records}
    assert len(names) == len(records) == confirm["plan_runs"] - len(confirm["not_analysed"])
    assert names <= set(seal["runs"]) and not names & set(confirm["not_analysed"])
    assert len(seal["runs"]) == confirm["plan_runs"]


def test_one_correction_covers_all_six_tests(confirm):
    lib = _load("study7s_lib")
    tests = confirm["tests"]
    assert len(tests) == 6
    again = lib.family({k: v["p"] for k, v in tests.items()})
    assert {k: v["p_holm"] for k, v in tests.items()} == {k: v["p_holm"] for k, v in again.items()}


def test_the_readme_says_who_registered_it_wherever_it_names_the_study():
    text = re.sub(r"\s+", " ", (ROOT / "README.md").read_text())
    assert "tudy 7S" in text
    for m in re.finditer(r"[Ss]tudy 7S", text):
        near = text[max(0, m.start() - 700) : m.end() + 700]
        assert "scripted" in near.lower(), near
