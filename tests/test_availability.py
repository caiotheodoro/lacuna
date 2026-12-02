"""The documents' claims of availability are held to what the registries answered.

`scripts/check_availability.py` asks DataCite, doi.org, PyPI, Hugging Face, the public Git
remote and arXiv, and writes artifacts/availability.json. These tests read that file and
no network: they fail when README.md, CITATION.cff, .zenodo.json or llms.txt says
something the lookup does not support (AGENTS.md rule 2; D124). They do not show that
the lookup is still current; the artifact carries its time.
"""

from __future__ import annotations

import copy
import json
import re
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = ROOT / "artifacts" / "availability.json"
ZENODO_DOI = re.compile(r"10\.5281/zenodo\.\d+")
TAG = re.compile(r"`((?:paper-v|prereg-)[\w.-]+|v\d+\.\d+\.\d+\w*)`")
NOT_DEPOSITED = re.compile(r"(?i)\bnot(?: yet)? deposited\b")
# The documents that tell a reader where things are. .zenodo.json is the metadata of a
# deposit to be made and is read apart.
PROSE = ("README.md", "CITATION.cff", "llms.txt")

sys.path.insert(0, str(ROOT / "scripts"))

import check_availability  # noqa: E402


def _docs() -> dict[str, str]:
    return {name: (ROOT / name).read_text() for name in PROSE}


def _lookup() -> dict:
    return json.loads(ARTIFACT.read_text())


def _meta() -> dict:
    return json.loads((ROOT / ".zenodo.json").read_text())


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
    # An answer kept from an earlier lookup (D187) is said to be one where it is quoted,
    # with the day it was read: the README's table is headed "state at the lookup".
    for part, mark in check_availability.carried(lookup).items():
        day = mark["from_checked_utc"][:10]
        if "carried" not in docs["README.md"] or day not in docs["README.md"]:
            problems.append(
                f"the answer for {part} is carried from {day}; README.md does not say so"
            )
        if mark["from_checked_utc"] >= lookup["checked_utc"]:
            problems.append(f"the answer for {part} is carried from no earlier lookup")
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

    if lookup["arxiv"].get("records") == [] and any(
        re.search(r"(?i)arxiv[:.]\s*\d{4}\.\d{4,5}|arxiv\.org/abs/", docs[n])
        for n in ("CITATION.cff", "llms.txt")
    ):
        problems.append("a document gives the paper an arXiv identifier; the search found none")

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
    bare = re.sub(r"`[^`]*`|10\.5281/zenodo\.\d+|\(CC BY 4\.0\)|Apache-2\.0|CC BY 4\.0", "", text)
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
    docs = _docs()
    docs["llms.txt"] += "\n- arXiv:2611.01234\n"
    assert "arXiv identifier" in _problems(docs)


# --- D187: versions the documents do not name yet, refusals, and drift --------


def test_every_version_datacite_lists_under_a_looked_up_doi_is_looked_up_too():
    """The state D187 found: a version deposited after the documents were written. The
    file must hold a record for every version listed, so `_deposited` sees it."""
    records = _records(_lookup())
    listed = {d for r in records.values() for d in r.get("has_version", [])}
    assert listed, "no all-versions record in the lookup"
    assert not sorted(listed - records.keys())


def test_the_latest_deposit_is_registered_on_the_day_the_readme_gives():
    lookup, meta = _lookup(), _meta()
    _, concept_record = _concept(lookup, meta["title"])
    latest = concept_record["version"]
    doi = _deposited(lookup, meta["title"])[latest]
    registered = lookup["zenodo"][doi]["datacite"]["registered"][:10]
    year, month, day = registered.split("-")
    months = "January February March April May June July August September October".split()
    months += ["November", "December"]
    said = f"DataCite registered it on {int(day)} {months[int(month) - 1]} {year}"
    readme = " ".join((ROOT / "README.md").read_text().split())
    assert f"`{latest}`, [{doi}]" in readme
    assert said in readme, f"README.md does not say: {said}"


def _stand_in(versions: dict[str, list[str]]):
    asked: list[str] = []

    def datacite(doi, timeout):
        asked.append(doi)
        return {"http_status": 200, "state": "findable", "has_version": versions.get(doi, [])}

    return asked, {"datacite": datacite, "handle": lambda doi, timeout: {"registered": True}}


def test_a_version_no_document_names_is_followed_from_the_record_that_lists_it():
    asked, ask = _stand_in({"10.5281/zenodo.1": ["10.5281/zenodo.3", "10.5281/zenodo.2"]})
    out = check_availability.zenodo_records(["10.5281/zenodo.2", "10.5281/zenodo.1"], 1.0, ask)
    assert list(out) == ["10.5281/zenodo.1", "10.5281/zenodo.2", "10.5281/zenodo.3"]
    assert sorted(asked) == list(out), "a DOI was asked twice or not at all"
    # A listed identifier that is not a Zenodo DOI is not followed.
    asked, ask = _stand_in({"10.5281/zenodo.1": ["10.1234/other"]})
    assert list(check_availability.zenodo_records(["10.5281/zenodo.1"], 1.0, ask)) == [
        "10.5281/zenodo.1"
    ]


@pytest.mark.parametrize("fn", ["arxiv", "huggingface"])
def test_a_registry_that_refuses_is_a_failed_check_and_not_an_answer(fn, monkeypatch):
    monkeypatch.setattr(check_availability, "_get", lambda url, timeout: (403, ""))
    args = ("A title: with a subtitle", 1.0) if fn == "arxiv" else (1.0,)
    answer = getattr(check_availability, fn)(*args)
    assert check_availability.failed(answer) == "HTTP 403"
    lookup = _lookup()
    lookup[fn] = answer
    assert f"the lookup of {fn} failed" in _problems(lookup=lookup)


def test_a_doi_datacite_does_not_hold_is_an_answer_and_a_refusal_is_not(monkeypatch):
    monkeypatch.setattr(check_availability, "_get", lambda url, timeout: (404, ""))
    assert check_availability.failed(check_availability.datacite("10.5281/zenodo.1", 1.0)) is None
    monkeypatch.setattr(check_availability, "_get", lambda url, timeout: (429, ""))
    assert check_availability.failed(check_availability.datacite("10.5281/zenodo.1", 1.0))
    assert check_availability.failed(check_availability.handle("10.5281/zenodo.1", 1.0))
    assert check_availability.failed(check_availability.pypi("lacuna-mse", 1.0))


def _refused(lookup: dict, part: str = "arxiv") -> dict:
    now = copy.deepcopy(lookup)
    now["checked_utc"] = "2099-01-01T00:00:00Z"
    now[part] = {"http_status": 403, "error": "HTTP 403"}
    return now


def test_a_part_that_could_not_be_read_keeps_the_earlier_answer_with_its_time():
    previous = _lookup()
    previous["arxiv"] = {"http_status": 200, "query_title": "t", "records": []}
    previous["checked_utc"] = "2026-01-01T00:00:00Z"
    once = check_availability.carry(_refused(previous), previous)
    assert once["arxiv"] == {
        "http_status": 200,
        "query_title": "t",
        "records": [],
        "carried": {"from_checked_utc": "2026-01-01T00:00:00Z", "error_now": "HTTP 403"},
    }
    assert once["checked_utc"] == "2099-01-01T00:00:00Z"
    # Carried a second time, the answer keeps the time it was read, not the time between.
    twice = check_availability.carry(_refused(once), once)
    assert twice["arxiv"]["carried"]["from_checked_utc"] == "2026-01-01T00:00:00Z"
    assert set(check_availability.carried(twice)) == {"arxiv"}


def test_a_failure_with_no_earlier_answer_stays_a_failure():
    failed = _refused(_lookup())
    assert "error" in check_availability.carry(copy.deepcopy(failed), None)["arxiv"]
    assert "error" in check_availability.carry(copy.deepcopy(failed), failed)["arxiv"]
    assert "the lookup of arxiv failed" in _problems(lookup=failed)


def test_a_carried_answer_the_readme_does_not_date_is_reported():
    lookup = _lookup()
    lookup["huggingface"]["carried"] = {
        "from_checked_utc": "2026-10-09T00:00:00Z",
        "error_now": "HTTP 503",
    }
    assert "huggingface is carried from 2026-10-09; README.md does not say so" in _problems(
        lookup=lookup
    )
    lookup["huggingface"]["carried"]["from_checked_utc"] = "2099-01-01T00:00:00Z"
    assert "carried from no earlier lookup" in _problems(lookup=lookup)


def test_what_the_committed_lookup_carries_is_dated_in_the_readme_and_nowhere_else():
    marks = check_availability.carried(_lookup())
    readme = (ROOT / "README.md").read_text()
    tail = readme.split("### Availability, as the registries answered", 1)[1]
    rows = [line for line in tail.splitlines() if line.startswith("|") and "carried" in line]
    assert len(rows) == len(marks), "the README's rows marked carried are not the file's"
    for part, mark in marks.items():
        assert any(mark["from_checked_utc"][:10] in row for row in rows), part


def test_drift_is_empty_on_the_same_answers_and_names_what_moved():
    committed = _lookup()
    now = copy.deepcopy(committed)
    now["checked_utc"] = "2099-01-01T00:00:00Z"
    for holder, key in check_availability._slots(now).values():
        holder[key].pop("carried", None)  # a fresh answer carries no mark
    assert check_availability.drift(committed, now) == ([], [])

    # The state D187 found: one more version under the all-versions DOI, with its label.
    concept, record = _concept(now, _meta()["title"])
    record["has_version"] = [*record["has_version"], "10.5281/zenodo.1"]
    record["version"] = "paper-v9.9"
    now["zenodo"]["10.5281/zenodo.1"] = {
        "datacite": {"version": "paper-v9.9", "state": "findable", "is_version_of": [concept]},
        "handle": {"registered": True},
    }
    moved, unread = check_availability.drift(committed, now)
    assert unread == []
    assert any(m.startswith("zenodo/10.5281/zenodo.1: not in the file") for m in moved)
    assert any(m.startswith(f"zenodo/{concept}/datacite/version:") for m in moved)
    assert any(m.startswith(f"zenodo/{concept}/datacite/has_version:") for m in moved)

    # A tag put on the remote, the dataset's head, a release on PyPI.
    for path, value in (
        (("git", "tags", "paper-v9.9"), "0" * 40),
        (("huggingface", "head"), "0" * 40),
        (("pypi", "lacuna-mse", "latest"), "9.9.9"),
    ):
        now = copy.deepcopy(committed)
        holder = now
        for key in path[:-1]:
            holder = holder[key]
        holder[path[-1]] = value
        moved, _ = check_availability.drift(committed, now)
        assert moved, f"a change at {path} is not reported"


def test_a_lookup_that_fails_is_unknown_and_never_the_same():
    committed = _lookup()
    moved, unread = check_availability.drift(committed, _refused(committed, "huggingface"))
    assert moved == []
    assert unread == ["huggingface: could not be read now (HTTP 403)"]


@pytest.mark.parametrize(
    ("change", "code", "word"),
    [("none", 0, "same"), ("moved", 1, "moved"), ("refused", 2, "unknown")],
)
def test_the_drift_command_writes_nothing_and_its_exit_says_which(
    change, code, word, tmp_path, monkeypatch, capsys
):
    committed = _lookup()
    for holder, key in check_availability._slots(committed).values():
        holder[key].pop("carried", None)
    file = tmp_path / "availability.json"
    file.write_text(json.dumps(committed))
    before = file.read_bytes()
    now = copy.deepcopy(committed)
    if change == "moved":
        now["huggingface"]["head"] = "0" * 40
    if change == "refused":
        now = _refused(now)
    monkeypatch.setattr(check_availability, "collect", lambda timeout: now)
    assert check_availability.main(["--drift", "--out", str(file)]) == code
    assert file.read_bytes() == before
    out = capsys.readouterr().out
    assert f"availability-drift: {word}" in out and "nothing was written" in out


def test_the_makefile_has_the_two_targets_and_validate_runs_neither():
    make = (ROOT / "Makefile").read_text()
    assert re.search(r"(?m)^availability:.*\n\tuv run python scripts/check_availability.py$", make)
    assert re.search(
        r"(?m)^availability-drift:.*\n\tuv run python scripts/check_availability.py --drift$", make
    )
    validate = make.split("\nvalidate:", 1)[1].split("\n\n", 1)[0]
    assert "availability" not in validate
