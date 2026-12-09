"""The documents' claims of availability are held to what the registries answered.

`scripts/check_availability.py` asks DataCite, doi.org, PyPI, Hugging Face, the public Git
remote and arXiv, and writes artifacts/availability.json. These tests read that file and
no network: they fail when README.md, CITATION.cff, .zenodo.json or llms.txt says
something the lookup does not support (AGENTS.md rule 2; D124). They do not show that
the lookup is still current; the artifact carries its time.
"""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = ROOT / "artifacts" / "availability.json"
ZENODO_DOI = re.compile(r"10\.5281/zenodo\.\d+")
TAG = re.compile(r"`((?:paper-v|prereg-)[\w.-]+|v\d+\.\d+\.\d+\w*)`")
NOT_DEPOSITED = re.compile(r"(?i)\bnot(?: yet)? deposited\b")
ARXIV_CLAIM = re.compile(r"(?i)(?:arxiv[:.]\s*|arxiv\.org/abs/)(\d{4}\.\d{4,5})(?:v\d+)?")
ARXIV_ABSENT = re.compile(r"(?i)no identifier is recorded|returned no record")
# The documents that tell a reader where things are. .zenodo.json is the metadata of a
# deposit to be made and is read apart.
PROSE = ("README.md", "CITATION.cff", "llms.txt")


def _docs() -> dict[str, str]:
    return {name: (ROOT / name).read_text() for name in PROSE}


def _lookup() -> dict:
    return json.loads(ARTIFACT.read_text())


def _meta() -> dict:
    return json.loads((ROOT / ".zenodo.json").read_text())


def _arxiv_ids(lookup: dict) -> set[str]:
    """The arXiv records the lookup found, without their version suffixes."""
    return {re.sub(r"v\d+$", "", r) for r in lookup["arxiv"].get("records", [])}


def _arxiv_claims(text: str) -> set[str]:
    return set(ARXIV_CLAIM.findall(text))


def _arxiv_absent_lines(text: str) -> list[str]:
    return [
        line.strip()
        for line in text.splitlines()
        if "arxiv" in line.lower() and ARXIV_ABSENT.search(line)
    ]


def _records(lookup: dict) -> dict[str, dict]:
    return {doi: entry["datacite"] for doi, entry in lookup["zenodo"].items()}


def _concept(lookup: dict, title: str) -> tuple[str, dict]:
    """The all-versions record of the paper: the one with its title that has versions."""
    found = [
        (doi, r)
        for doi, r in _records(lookup).items()
        if r.get("title") == title and r.get("has_version")
    ]
    assert len(found) == 1, f"all-versions records with the paper's title: {found}"
    return found[0]


def _deposited(lookup: dict, title: str) -> dict[str, str]:
    """{version label: DOI} for each looked-up version of the paper."""
    concept, _ = _concept(lookup, title)
    return {
        r["version"]: doi
        for doi, r in _records(lookup).items()
        if concept in r.get("is_version_of", [])
    }


def availability_problems(
    lookup: dict, docs: dict[str, str], meta: dict, package_version: str
) -> list[str]:
    """Each claim of the documents that the lookup does not support."""
    problems: list[str] = []
    for part in ("git", "huggingface", "arxiv"):
        if "error" in lookup[part]:
            problems.append(f"the lookup of {part} failed: {lookup[part]['error']}")
    records = _records(lookup)
    for doi, entry in lookup["zenodo"].items():
        if "error" in entry["datacite"] or entry["datacite"].get("state") != "findable":
            problems.append(f"{doi} is not findable at DataCite")
        if not entry["handle"].get("registered"):
            problems.append(f"{doi} is not a registered handle at doi.org")
    for name, text in {**docs, ".zenodo.json": json.dumps(meta)}.items():
        for doi in sorted(set(ZENODO_DOI.findall(text)) - records.keys()):
            problems.append(f"{name} names {doi}, which was not looked up")
    if problems:
        return problems

    concept, concept_record = _concept(lookup, meta["title"])
    deposited = _deposited(lookup, meta["title"])
    latest = concept_record["version"]
    version = meta["version"]
    if latest not in deposited:
        problems.append(f"the latest version, {latest}, has no looked-up record of its own")
        return problems
    for name, text in docs.items():
        if concept not in text:
            problems.append(f"{name} does not give the all-versions DOI {concept}")
        if version in deposited or version == latest:
            if NOT_DEPOSITED.search(text):
                problems.append(f"{name} says {version} is not deposited; DataCite lists it")
            continue
        # The tree's version is not deposited: say so, name the latest one that is by
        # its own DOI, and give the tree's version no DOI.
        if not NOT_DEPOSITED.search(text):
            problems.append(f"{name} does not say that {version} is not deposited")
        if latest not in text or deposited[latest] not in text:
            problems.append(
                f"{name} does not name the latest deposited version, {latest}, "
                f"with its DOI {deposited[latest]}"
            )
        for line in text.splitlines():
            for doi in ZENODO_DOI.findall(line):
                if version in line and latest not in line and doi != concept:
                    problems.append(f"{name} puts {doi} beside {version} alone: {line.strip()}")
    cff = dict(re.findall(r"(?m)^(doi|url|version):[ \t]+\"?([^\"\n]+)", docs["CITATION.cff"]))
    if version not in deposited and cff.get("doi") != concept:
        problems.append(f"CITATION.cff gives doi {cff.get('doi')} to a version not deposited")

    found_arxiv = _arxiv_ids(lookup)
    claimed_arxiv = {name: _arxiv_claims(text) for name, text in docs.items()}
    if not found_arxiv:
        for name, ids in claimed_arxiv.items():
            if ids:
                problems.append(
                    f"{name} gives the paper arXiv identifiers {sorted(ids)}; the search found none"
                )
    else:
        for name, text in docs.items():
            if not found_arxiv & claimed_arxiv[name]:
                problems.append(
                    f"{name} does not name the arXiv record(s) the search found: "
                    f"{sorted(found_arxiv)}"
                )
            absent = _arxiv_absent_lines(text)
            if absent:
                problems.append(
                    f"{name} says no arXiv record exists although one was found: {absent}"
                )

    releases = next(iter(lookup["pypi"].values())).get("releases", [])
    if package_version not in releases:
        problems.append(f"pyproject's version {package_version} is not on PyPI: {releases}")

    hf = lookup["huggingface"]
    if hf.get("private") is not False or hf.get("gated") is not False:
        problems.append("the dataset is not public and ungated")
    remote = set(lookup["git"]["tags"])
    for name in ("README.md", "llms.txt"):
        tail = docs[name].split("## Data and license", 1)[-1]
        # A draft's label is a label and not a tag (D134): it is excused here only while
        # no remote has it, and only if the document does not call it a tag.
        draft = {version} if version.endswith("-draft") else set()
        for tag in sorted(set(TAG.findall(tail)) - remote - set(hf.get("tags", {})) - draft):
            problems.append(f"{name} names the tag {tag}, which is on no remote looked up")
        if draft and re.search(rf"(?i)\btag\s+`?{re.escape(version)}(?![\w.-])", docs[name]):
            problems.append(f"{name} calls {version} a tag; it is on no remote looked up")
    pushed = sorted(t for t in remote if t.startswith("paper-v") and f"`{t}`" in docs["README.md"])
    if pushed and re.search(r"(?i)owner's to push|not pushed\b(?!\))", docs["README.md"]):
        problems.append(f"README.md says the tag {pushed[-1]} is not pushed; the remote has it")
    return problems


def _package_version() -> str:
    return tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]


def test_the_lookup_is_of_this_tree():
    lookup = _lookup()
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", lookup["checked_utc"])
    assert lookup["tree"] == {
        "paper_version": _meta()["version"],
        "package_version": _package_version(),
    }, "artifacts/availability.json is of another version: rerun scripts/check_availability.py"


def test_the_documents_claim_what_the_registries_answered():
    problems = availability_problems(_lookup(), _docs(), _meta(), _package_version())
    assert not problems, "\n".join(problems)


def test_the_tree_s_version_is_not_deposited_and_the_latest_is_named():
    """The state D120 to D124 record, read from the lookup and not from the documents."""
    lookup, meta = _lookup(), _meta()
    deposited = _deposited(lookup, meta["title"])
    _, concept_record = _concept(lookup, meta["title"])
    assert meta["version"] not in deposited, (
        f"{meta['version']} is deposited as {deposited.get(meta['version'])}: the README, "
        "CITATION.cff and llms.txt take its DOI, by a dated DECISIONS entry"
    )
    assert concept_record["version"] in deposited


def test_llms_txt_links_only_files_that_exist_and_states_no_measurement():
    text = (ROOT / "llms.txt").read_text()
    assert text.startswith("# lacuna\n\n> ")
    links = re.findall(r"\]\(([^)\s]+)\)", text)
    assert len(links) >= 10
    missing = [p for p in links if not p.startswith("http") and not (ROOT / p).exists()]
    assert not missing, f"llms.txt links files that are not there: {missing}"
    ticked = re.findall(r"`([\w./-]+/[\w./-]+|[\w.-]+\.(?:json|cff|md|tex|py))`", text)
    gone = sorted({p for p in ticked if not (ROOT / p).exists()})
    assert not gone, f"llms.txt names files that are not there: {gone}"
    # A decimal outside a DOI, a version or a code span would be a transcribed number.
    bare = re.sub(
        r"`[^`]*`|10\.5281/zenodo\.\d+|arXiv:\d{4}\.\d{4,5}(?:v\d+)?"
        r"|arxiv\.org/abs/\d{4}\.\d{4,5}(?:v\d+)?|\(CC BY 4\.0\)|Apache-2\.0|CC BY 4\.0",
        "",
        text,
    )
    assert not re.findall(r"\d+\.\d+", bare), re.findall(r"\d+\.\d+", bare)


# --- each check fires on a changed copy --------------------------------------


def _changed(name: str, old: str, new: str) -> dict[str, str]:
    docs = _docs()
    assert old in docs[name], f"{name} no longer holds {old!r}: the mutation tests nothing"
    docs[name] = docs[name].replace(old, new)
    return docs


def _problems(docs=None, lookup=None, meta=None, package_version=None) -> str:
    return "\n".join(
        availability_problems(
            lookup or _lookup(),
            docs or _docs(),
            meta or _meta(),
            package_version or _package_version(),
        )
    )


def test_a_doi_that_was_not_looked_up_is_reported():
    docs = _changed("README.md", "10.5281/zenodo.24484013", "10.5281/zenodo.99999999")
    assert "was not looked up" in _problems(docs)


@pytest.mark.parametrize("name", PROSE)
def test_a_document_that_drops_not_deposited_is_reported(name):
    docs = _docs()
    docs[name] = NOT_DEPOSITED.sub("deposited", docs[name])
    assert f"{name} does not say" in _problems(docs)


def test_a_version_doi_given_to_the_tree_s_version_is_reported():
    docs = _docs()
    docs["CITATION.cff"] = re.sub(
        r"(?m)^doi: .*$", "doi: 10.5281/zenodo.24484013", docs["CITATION.cff"]
    )
    assert "to a version not deposited" in _problems(docs)
    docs = _docs()
    version = _meta()["version"]
    docs["llms.txt"] += f"\n- `{version}`: DOI 10.5281/zenodo.24484013\n"
    assert f"beside {version} alone" in _problems(docs)


def test_a_deposit_of_the_tree_s_version_makes_the_documents_stale():
    lookup, version = _lookup(), _meta()["version"]
    concept, record = _concept(lookup, _meta()["title"])
    lookup["zenodo"]["10.5281/zenodo.1"] = {
        "datacite": {**record, "version": version, "has_version": [], "is_version_of": [concept]},
        "handle": {"registered": True},
    }
    record["version"] = version
    assert f"says {version} is not deposited; DataCite lists it" in _problems(lookup=lookup)


def test_a_record_that_is_not_findable_is_reported():
    lookup = _lookup()
    next(iter(lookup["zenodo"].values()))["datacite"]["state"] = "registered"
    assert "is not findable" in _problems(lookup=lookup)
    lookup = _lookup()
    lookup["git"] = {"error": "TimeoutExpired"}
    assert "the lookup of git failed" in _problems(lookup=lookup)


def test_an_unreleased_package_version_and_an_absent_tag_are_reported():
    assert "is not on PyPI" in _problems(package_version="9.9.9")
    lookup = _lookup()
    del lookup["git"]["tags"]["prereg-study5"]
    assert "names the tag prereg-study5" in _problems(lookup=lookup)


def test_the_claim_that_a_pushed_tag_is_unpushed_is_reported():
    docs = _docs()
    docs["README.md"] += "\nIts tag was made on a local copy and is the owner's to push.\n"
    assert "is not pushed; the remote has it" in _problems(docs)


def test_a_draft_label_is_no_tag_and_a_release_label_is_held_to_the_remote():
    """D134: the tree's `-draft` label may be named though no remote has it, but not as
    a tag; a label with no `-draft` that no remote has is still reported."""
    version = _meta()["version"]
    assert version.endswith("-draft") and version not in _lookup()["git"]["tags"]
    assert "a tag" not in _problems()
    docs = _docs()
    docs["llms.txt"] += f"\n- The tag `{version}` marks this text.\n"
    assert f"llms.txt calls {version} a tag" in _problems(docs)
    release = version.removesuffix("-draft")
    docs = {n: text.replace(version, release) for n, text in _docs().items()}
    meta = {**_meta(), "version": release}
    assert f"names the tag {release}, which is on no remote" in _problems(docs, meta=meta)


def test_an_arxiv_identifier_the_search_did_not_find_is_reported():
    lookup = _lookup()
    lookup["arxiv"]["records"] = []
    assert "the search found none" in _problems(lookup=lookup)


def test_a_stale_no_arxiv_claim_and_a_missing_identifier_are_reported():
    lookup = _lookup()
    if not _arxiv_ids(lookup):
        pytest.skip("the lookup found no arXiv record")
    docs = _docs()
    docs["README.md"] += "\nPaper on arXiv: no identifier is recorded in this tree.\n"
    assert "says no arXiv record exists" in _problems(docs, lookup=lookup)
    docs = _docs()
    for arxiv_id in _arxiv_ids(lookup):
        docs["llms.txt"] = docs["llms.txt"].replace(arxiv_id, "9999.99999")
    assert "llms.txt does not name the arXiv record" in _problems(docs, lookup=lookup)
