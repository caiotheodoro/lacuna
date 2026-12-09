"""The public surfaces agree on what the evidence is and on what is released where.

`llms.txt` is the index a language model reads first; it went on describing the tree as
it was before studies 6S and 7S existed, and `.zenodo.json` went on calling paper-v2.2
"this version" after the tree's text became paper-v2.3-draft. These tests hold the index
to the registrations and findings the tree actually carries, the deposit metadata to the
label it actually bears and to the refreshed registry lookup, and the package-availability
sentences of the README, the guide and the index to one another and to
`artifacts/release/pypi-diff.json`. They read files only; no network, no build.
"""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LLMS = (ROOT / "llms.txt").read_text()
README = (ROOT / "README.md").read_text()
GUIDE = (ROOT / "docs" / "GUIDE.md").read_text()
META = json.loads((ROOT / ".zenodo.json").read_text())
DIFF = json.loads((ROOT / "artifacts" / "release" / "pypi-diff.json").read_text())
AVAILABILITY = json.loads((ROOT / "artifacts" / "availability.json").read_text())
PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text())
PAPER_V22_DOI = "10.5281/zenodo.24693360"


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def _near(text: str, pattern: str, window: int = 700) -> list[str]:
    flat = _flat(text)
    return [flat[max(0, m.start() - window) : m.end() + window] for m in re.finditer(pattern, flat)]


def _registrations() -> list[str]:
    return sorted(p.name for p in (ROOT / "docs").glob("PREREG*.md")) + ["PRE-REGISTRATION.md"]


def _missing_registrations(llms_text: str) -> list[str]:
    return [name for name in _registrations() if f"docs/{name}" not in llms_text]


def _mislabelled_versions(meta: dict) -> list[str]:
    """Labels the notes call 'this version' that are not the record's version."""
    return [
        m.group(1)
        for m in re.finditer(r"(?i)this version,?\s*`?(paper-v[\w.-]+)`?", meta.get("notes", ""))
        if m.group(1) != meta["version"]
    ]


def _deposited_paper_versions() -> dict[str, str]:
    """{version label: DOI} in the availability lookup for versions of this paper."""
    found = {}
    for doi, entry in AVAILABILITY["zenodo"].items():
        record = entry["datacite"]
        if record.get("title") == META["title"] and record.get("is_version_of"):
            found[record.get("version")] = doi
    return found


def _v22_doi_contexts(text: str) -> list[str]:
    flat = _flat(text)
    near_doi = rf"(?:paper-v2\.2.{{0,260}}{PAPER_V22_DOI}|{PAPER_V22_DOI}.{{0,260}}paper-v2\.2)"
    return [m.group(0) for m in re.finditer(near_doi, flat)]


def _v22_deposit_denials(text: str) -> list[str]:
    """Wording of the stale state corrected at D162, in a text that may be flattened."""
    flat = _flat(text)
    patterns = (
        r"paper-v2\.2[^.\n]{0,100}"
        r"(?:was never deposited|is not deposited either|not deposited; no DOI)\.?",
        r"[Nn]either[^.\n]{0,80}paper-v2\.2[^.\n]{0,80}deposited",
        r"Do not give `paper-v2\.2`[^.\n]*a DOI",
    )
    return [m.group(0) for pattern in patterns for m in re.finditer(pattern, flat)]


# --- llms.txt indexes the studies the tree carries ----------------------------


def test_llms_txt_indexes_every_frozen_registration():
    missing = _missing_registrations(LLMS)
    assert not missing, f"frozen registrations llms.txt does not index: {missing}"


def test_llms_txt_indexes_the_scripted_studies_findings_and_their_provenance():
    for doc in ("docs/STUDY6S.md", "docs/STUDY7S.md"):
        assert (ROOT / doc).is_file() and doc in LLMS, doc
    hits = _near(LLMS, r"[Ss]tudy [67]S")
    assert hits, "llms.txt never names study 6S or 7S"
    for hit in hits:
        assert "scripted" in hit.lower(), hit


def test_llms_txt_carries_the_failed_replication_and_the_comparator_evidence():
    flat = _flat(LLMS)
    # 7S's H1 did not replicate and 6S's comparators scored better; an index that omits
    # both invites the summary the studies exist to prevent.
    assert re.search(r"(?i)does not replicate|did not replicate", flat)
    assert re.search(r"(?i)comparator", flat)
    assert re.search(r"(?i)width, not coverage", flat)


def test_llms_txt_does_not_call_the_work_five_studies_without_the_two_scripted_ones():
    first_line = LLMS.splitlines()[2]
    if "Five pre-registered studies" in first_line:
        assert re.search(r"(?i)6S and 7S|studies 6S", first_line), first_line
        assert "scripted" in first_line.lower(), first_line


# --- .zenodo.json names one version, its own ----------------------------------


def test_zenodo_notes_do_not_mislabel_the_version():
    wrong = _mislabelled_versions(META)
    assert not wrong, (
        f"the notes call {wrong} 'this version'; the record's version is {META['version']}"
    )
    if META["version"].endswith("-draft"):
        assert re.search(r"(?i)not deposited", META.get("notes", "")), (
            "a draft's notes must say it is not deposited"
        )


def test_paper_v22_is_the_deposited_version_the_lookup_and_surfaces_describe():
    # D162 corrects D161 here: paper-v2.2 is a public tag on an earlier text and is
    # deposited as its own DOI; paper-v2.3-draft is the text with no deposit.
    deposited = _deposited_paper_versions()
    assert deposited.get("paper-v2.2") == PAPER_V22_DOI, deposited
    assert META["version"] not in deposited, deposited
    surfaces = {
        "README.md": README,
        "CITATION.cff": (ROOT / "CITATION.cff").read_text(),
        "llms.txt": LLMS,
        ".zenodo.json notes": META.get("notes", ""),
    }
    for name, text in surfaces.items():
        assert _v22_doi_contexts(text), f"{name} does not put paper-v2.2 with its DOI"
        denied = _v22_deposit_denials(text)
        assert not denied, f"{name} still denies the paper-v2.2 deposit: {denied}"


def test_the_arxiv_record_is_the_lookup_and_the_surfaces_describe():
    records = AVAILABILITY["arxiv"].get("records", [])
    assert any(r.startswith("2611.41784") for r in records), records
    surfaces = {
        "README.md": README,
        "CITATION.cff": (ROOT / "CITATION.cff").read_text(),
        "llms.txt": LLMS,
        ".zenodo.json notes": META.get("notes", ""),
    }
    for name, text in surfaces.items():
        assert "2611.41784" in text, f"{name} does not name the arXiv record"
        absent = [
            line.strip()
            for line in text.splitlines()
            if "arxiv" in line.lower()
            and re.search(r"(?i)no identifier is recorded|returned no record", line)
        ]
        assert not absent, f"{name} still says no arXiv record exists: {absent}"


# --- the package-availability sentences agree ---------------------------------


def test_the_tree_and_the_wheel_sharing_a_version_is_stated_the_same_way_everywhere():
    if not (DIFF["differ"] or DIFF["only_in_tree"] or DIFF["only_in_wheel"]):
        return  # nothing to reconcile once a current release exists
    for name, text in (("README.md", README), ("llms.txt", LLMS), ("docs/GUIDE.md", GUIDE)):
        flat = _flat(text)
        assert re.search(r"(?i)same version number", flat), f"{name} is silent on the shared number"
        assert re.search(r"(?i)older (code|than)", flat), f"{name} does not say the wheel is older"
    assert "not a current release of this tree" in _flat(README)


def test_the_compared_version_is_the_tree_s_version():
    assert DIFF["version"] == PYPROJECT["project"]["version"]
    assert DIFF["project"] == PYPROJECT["project"]["name"]


def test_no_surface_claims_a_release_that_was_not_made():
    for name, text in (("llms.txt", LLMS), ("README.md", README)):
        assert not re.search(r"(?i)1\.0\.1 (?:is|was) (?:on|uploaded|released)", _flat(text)), name


# --- each gate fires on a changed copy ----------------------------------------


def test_the_registration_index_gate_fires():
    broken = LLMS.replace("docs/PREREG-STUDY6S.md", "docs/PREREG-STUDY6S-absent.md")
    assert broken != LLMS, "the mutation changed nothing"
    assert _missing_registrations(broken) == ["PREREG-STUDY6S.md"]


def test_the_mislabel_gate_fires_on_the_state_it_corrected():
    stale = dict(META, notes="This version, paper-v2.2, is of 30 November 2026.")
    assert _mislabelled_versions(stale) == ["paper-v2.2"]


def test_the_v22_deposit_denial_gate_fires_on_the_false_round_one_premise():
    stale = "paper-v2.2, of 30 November 2026, was never deposited."
    assert _v22_deposit_denials(stale) == [stale]
    assert not _v22_doi_contexts(stale)
