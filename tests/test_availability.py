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
# An arXiv identifier a document gives the paper, and a document's denial that it has one.
ARXIV_GIVEN = re.compile(r"(?i)arxiv[:.]\s*(\d{4}\.\d{4,5})|arxiv\.org/abs/(\d{4}\.\d{4,5})")
ARXIV_DENIED = re.compile(r"(?i)no identifier is recorded|returned no record")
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
    # An answer kept from an earlier lookup (D194) is said to be one where it is quoted,
    # with the day it was read: the README's table is headed "state at the lookup".
    for part, mark in check_availability.carried(lookup).items():
        day = mark["from_checked_utc"][:10]
        if "carried" not in docs["README.md"] or day not in docs["README.md"]:
            problems.append(
                f"the answer for {part} is carried from {day}; README.md does not say so"
            )
        if mark["from_checked_utc"] >= lookup["checked_utc"]:
            problems.append(f"the answer for {part} is carried from no earlier lookup")
    # Carried too long, an answer is not quoted at all (D210).
    for part_name, days in check_availability.stale(lookup).items():
        problems.append(
            f"the answer for {part_name} was carried {days} days at the lookup, more than "
            f"{check_availability.CARRY_MAX_DAYS}: it is stale, ask again from another address"
        )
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

    problems += arxiv_problems(lookup, docs, meta)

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


def _arxiv_row(readme: str) -> str:
    rows = [line for line in readme.splitlines() if line.startswith("| Paper on arXiv")]
    return rows[0] if len(rows) == 1 else ""


def arxiv_problems(lookup: dict, docs: dict[str, str], meta: dict) -> list[str]:
    """What the documents say of arXiv that the lookup does not support (D210).

    The lookup's answer is its identifiers, read by whichever road answered. The
    documents give exactly those, deny none of them, name each version, and say so
    where the answer rests on a road that is not arXiv's own search.
    """
    problems: list[str] = []
    part = lookup["arxiv"]
    ids = part.get("records") or []
    for name in ("README.md", "CITATION.cff", "llms.txt"):
        given = {a or b for a, b in ARXIV_GIVEN.findall(docs[name])}
        for ident in sorted(given - set(ids)):
            found = "the search found none" if not ids else f"the lookup found {ids}"
            problems.append(f"{name} gives the paper an arXiv identifier, {ident}; {found}")
    row = _arxiv_row(docs["README.md"])
    if not row:
        problems.append("README.md has not one row `Paper on arXiv`")
    for name in ("README.md", "llms.txt"):
        for ident in ids:
            if ident not in docs[name]:
                problems.append(f"{name} does not give the arXiv identifier {ident} looked up")
        if ids and ARXIV_DENIED.search(docs[name]):
            problems.append(
                f"{name} says the paper has no arXiv identifier; the lookup found {ids}"
            )
    if "searches" not in part:  # a file of the one-search shape: nothing more is known
        return problems
    for ident in ids:
        record = part["confirmed"].get(ident, {"error": "not asked"})
        if record.get("exists") is not True:
            problems.append(f"arXiv's OAI-PMH did not confirm {ident}: {record.get('error')}")
            continue
        if not check_availability._same_title(record.get("title"), part["query_title"]):
            problems.append(f"arXiv's title for {ident} is not the paper's: {record.get('title')}")
        for v in record["versions"]:
            if f"`{v['version']}`" not in row:
                problems.append(f"README.md does not name the version {v['version']} of {ident}")
        for label in re.findall(r"`(paper-v[\w.-]+)`", row):
            if label not in (record.get("comments") or "") and label != meta["version"]:
                problems.append(
                    f"README.md puts {label} beside {ident}; arXiv's comment does not name it"
                )
    if not part["search_complete"]:
        # The answer does not rest on arXiv's own search: the row says which road it
        # was read by and that the search refused.
        for word in ("refused", *(w for w in ("DataCite",) if "datacite" in part["searched"])):
            if word not in row:
                problems.append(
                    f"arXiv's own search did not answer; README.md's row does not say `{word}`"
                )
    else:
        # arXiv's own search answered (D218): a line that still says it refused and not
        # that it answered, or that a second record under the title is not ruled out,
        # describes an earlier lookup. What a title search cannot reach is another matter
        # (a record under another title) and may be said.
        llms = "\n".join(x for x in docs["llms.txt"].splitlines() if x.startswith("- arXiv"))
        for name, line in (("README.md", row), ("llms.txt", llms)):
            if "refused" in line and "answered" not in line:
                problems.append(
                    f"arXiv's own search answered the lookup; {name} says it refused "
                    "and not that it answered"
                )
            if re.search(r"under the title is not ruled out", line):
                problems.append(
                    f"arXiv's own search answered the lookup; {name} says a record "
                    "under the title is not ruled out"
                )
    if not ids and not part["search_complete"] and "not ruled out" not in row:
        problems.append(
            "none found by DataCite alone; README.md's row does not say a record is not ruled out"
        )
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


# --- D194: versions the documents do not name yet, refusals, and drift --------


def test_every_version_datacite_lists_under_a_looked_up_doi_is_looked_up_too():
    """The state D194 found: a version deposited after the documents were written. The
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

    # The state D194 found: one more version under the all-versions DOI, with its label.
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
    monkeypatch.setattr(check_availability, "collect", lambda timeout, previous=None: now)
    assert check_availability.main(["--drift", "--out", str(file)]) == code
    assert file.read_bytes() == before
    out = capsys.readouterr().out
    assert f"availability-drift: {word}" in out and "nothing was written" in out


# --- D210: arXiv by more than one road, what a carried answer is, and drift -----

TITLE = "A title: with a subtitle"
IDENT = "2611.01234"


def _oai_record(ident: str = IDENT, title: str = TITLE, versions=("v1",)) -> dict:
    return {
        "http_status": 200,
        "exists": True,
        "title": title,
        "versions": [{"version": v, "submitted_utc": "2026-01-01T00:00:00Z"} for v in versions],
        "categories": "cs.AI",
        "comments": "Version paper-v2.2",
        "license": None,
    }


def _roads(api=None, datacite=None, oai=None) -> dict:
    """Stand-ins for the three roads. None is a refusal with HTTP 403."""
    refusal = {"http_status": 403, "error": "HTTP 403"}

    def search(answer):
        return lambda phrase, timeout: copy.deepcopy(
            refusal if answer is None else {"http_status": 200, "records": answer}
        )

    def confirm(ident, timeout):
        if oai is None:
            return copy.deepcopy(refusal)
        return copy.deepcopy(oai.get(ident, {"http_status": 200, "exists": False}))

    return {"arxiv_api": search(api), "datacite": search(datacite), "oai_pmh": confirm}


def test_arxiv_s_refusal_is_no_failure_when_datacite_finds_the_record_and_arxiv_confirms_it():
    """The state D210 found: 403 from arXiv's search, the record in DataCite's index."""
    answer = check_availability.arxiv(
        TITLE, 1.0, ask=_roads(datacite=[IDENT], oai={IDENT: _oai_record()})
    )
    assert check_availability.failed(answer) is None
    assert answer["records"] == [IDENT]
    assert answer["searched"] == ["datacite"] and answer["search_complete"] is False
    assert answer["searches"]["arxiv_api"] == {"http_status": 403, "error": "HTTP 403"}
    assert answer["confirmed"][IDENT]["exists"] is True
    assert check_availability.arxiv_unread(answer) == []
    # Nothing is carried: the part was read, so the earlier answer is replaced.
    previous = _lookup()
    previous["arxiv"] = {"http_status": 200, "query_title": "t", "records": []}
    now = copy.deepcopy(previous)
    now["checked_utc"], now["arxiv"] = "2099-01-01T00:00:00Z", answer
    assert "carried" not in check_availability.carry(now, previous)["arxiv"]


def test_arxiv_s_own_search_answers_both_ways_and_is_complete():
    found = check_availability.arxiv(
        TITLE, 1.0, ask=_roads(api=[IDENT], oai={IDENT: _oai_record()})
    )
    assert found["records"] == [IDENT] and found["search_complete"] is True
    none = check_availability.arxiv(TITLE, 1.0, ask=_roads(api=[], datacite=[], oai={}))
    assert none["records"] == [] and none["search_complete"] is True
    assert check_availability.failed(none) is None
    assert check_availability.arxiv_unread(none) == []


def test_none_found_by_datacite_alone_is_an_answer_marked_as_not_arxiv_s():
    """DataCite holds a record only after arXiv registers its DOI: "none" there is weak."""
    answer = check_availability.arxiv(TITLE, 1.0, ask=_roads(datacite=[], oai={}))
    assert check_availability.failed(answer) is None
    assert answer["records"] == [] and answer["search_complete"] is False
    (line,) = check_availability.arxiv_unread(answer)
    assert "by DataCite alone" in line and "HTTP 403" in line
    committed = _lookup()
    committed["arxiv"] = copy.deepcopy(answer)
    now = copy.deepcopy(committed)
    moved, unread = check_availability.drift(committed, now)
    assert moved == [] and unread == [line], "a weak `none` must not read as `same`"


def test_a_known_identifier_is_confirmed_when_both_searches_refuse():
    answer = check_availability.arxiv(
        TITLE, 1.0, known=(IDENT,), ask=_roads(oai={IDENT: _oai_record()})
    )
    assert check_availability.failed(answer) is None
    assert answer["records"] == [IDENT] and answer["searched"] == []
    assert check_availability.arxiv_unread(answer) == []
    assert check_availability.known_arxiv({"arxiv": {"records": [IDENT, "not an id"]}}) == (IDENT,)
    assert check_availability.known_arxiv(None) == ()


def test_every_road_refusing_is_a_failed_check_and_the_earlier_answer_is_carried():
    answer = check_availability.arxiv(TITLE, 1.0, known=(IDENT,), ask=_roads())
    assert check_availability.failed(answer) == "HTTP 403"
    previous = _lookup()
    previous["checked_utc"] = "2026-01-01T00:00:00Z"
    previous["arxiv"] = check_availability.arxiv(
        TITLE, 1.0, ask=_roads(api=[IDENT], oai={IDENT: _oai_record()})
    )
    now = copy.deepcopy(previous)
    now["checked_utc"], now["arxiv"] = "2026-01-03T00:00:00Z", answer
    kept = check_availability.carry(now, previous)["arxiv"]
    assert kept["records"] == [IDENT]
    assert kept["carried"] == {"from_checked_utc": "2026-01-01T00:00:00Z", "error_now": "HTTP 403"}


def test_an_identifier_arxiv_says_does_not_exist_is_dropped_and_drift_names_it():
    committed = _lookup()
    committed["arxiv"] = check_availability.arxiv(
        TITLE, 1.0, ask=_roads(api=[IDENT], oai={IDENT: _oai_record()})
    )
    now = copy.deepcopy(committed)
    now["arxiv"] = check_availability.arxiv(TITLE, 1.0, known=(IDENT,), ask=_roads(api=[], oai={}))
    assert now["arxiv"]["records"] == []
    assert now["arxiv"]["confirmed"][IDENT] == {"http_status": 200, "exists": False}
    moved, unread = check_availability.drift(committed, now)
    assert unread == []
    assert any(m.startswith("arxiv/records:") for m in moved)


def test_drift_compares_arxiv_s_answer_and_not_the_road_it_came_by():
    committed = _lookup()
    committed["arxiv"] = check_availability.arxiv(
        TITLE, 1.0, ask=_roads(datacite=[IDENT], oai={IDENT: _oai_record()})
    )
    now = copy.deepcopy(committed)
    now["arxiv"] = check_availability.arxiv(
        TITLE, 1.0, ask=_roads(api=[IDENT], datacite=None, oai={IDENT: _oai_record()})
    )
    assert check_availability.drift(committed, now) == ([], [])
    (note,) = check_availability.drift_notes(now)
    assert "`datacite` did not answer now (HTTP 403)" in note
    assert len(check_availability.drift_notes(committed)) == 1  # arXiv's search refused
    # A second version on arXiv has moved; so has a record under the title that is new.
    now["arxiv"] = check_availability.arxiv(
        TITLE, 1.0, ask=_roads(api=[IDENT], oai={IDENT: _oai_record(versions=("v1", "v2"))})
    )
    moved, _ = check_availability.drift(committed, now)
    assert moved == [f"arxiv/{IDENT}/versions: the file has ['v1'], now ['v1', 'v2']"]
    # A record OAI-PMH did not answer for is not read, and is not called moved.
    now["arxiv"] = check_availability.arxiv(TITLE, 1.0, ask=_roads(api=[IDENT]))
    moved, unread = check_availability.drift(committed, now)
    assert moved == []
    assert unread == [f"arxiv/{IDENT}: arXiv's OAI-PMH did not confirm it now (HTTP 403)"]


def test_a_file_of_the_one_search_shape_that_held_none_has_moved_when_a_record_is_found():
    """What `make availability-drift` said of the file D194 left: `[]`, carried."""
    committed = _lookup()
    committed["arxiv"] = {
        "http_status": 200,
        "query_title": check_availability._title_phrase(TITLE),
        "records": [],
        "carried": {"from_checked_utc": "2026-01-01T00:00:00Z", "error_now": "HTTP 403"},
    }
    now = copy.deepcopy(committed)
    now["arxiv"] = check_availability.arxiv(
        TITLE, 1.0, ask=_roads(datacite=[IDENT], oai={IDENT: _oai_record()})
    )
    moved, unread = check_availability.drift(committed, now)
    assert unread == []
    assert f"arxiv/records: the file has [], now ['{IDENT}']" in moved


OAI_BODY = """<?xml version="1.0" encoding="UTF-8"?>
<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/"><GetRecord><record><metadata>
<arXivRaw xmlns="http://arxiv.org/OAI/arXivRaw/"><id>2611.01234</id>
<version version="v1"><date>Mon, 30 Nov 2026 18:16:16 GMT</date><size>1kb</size></version>
<version version="v2"><date>Tue, 01 Dec 2026 01:00:00 +0100</date><size>1kb</size></version>
<title>A title: with
  a subtitle</title><categories>cs.AI</categories><comments>Version paper-v2.2</comments>
</arXivRaw></metadata></record></GetRecord></OAI-PMH>"""
OAI_NONE = (
    '<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">'
    "<error code='idDoesNotExist'>Nothing found for this ID</error></OAI-PMH>"
)
OAI_BAD = OAI_NONE.replace("idDoesNotExist", "badArgument")


def test_the_three_roads_parse_what_the_registries_give(monkeypatch):
    urls: list[str] = []

    def answers(body_of):
        def get(url, timeout):
            urls.append(url)
            return 200, body_of(url)

        monkeypatch.setattr(check_availability, "_get", get)

    answers(lambda url: OAI_BODY)
    record = check_availability.arxiv_oai(IDENT, 1.0)
    assert record["exists"] is True and record["title"] == TITLE
    assert record["versions"] == [
        {"version": "v1", "submitted_utc": "2026-11-30T18:16:16Z"},
        {"version": "v2", "submitted_utc": "2026-12-01T00:00:00Z"},
    ]
    assert record["comments"] == "Version paper-v2.2" and record["license"] is None
    # The record of another identifier is not an answer for this one.
    assert "error" in check_availability.arxiv_oai("2611.99999", 1.0)
    answers(lambda url: OAI_NONE)
    assert check_availability.arxiv_oai(IDENT, 1.0) == {"http_status": 200, "exists": False}
    answers(lambda url: OAI_BAD)
    assert check_availability.arxiv_oai(IDENT, 1.0)["error"] == "OAI-PMH badArgument"

    def hit(doi, title):
        return {"attributes": {"doi": doi, "titles": [{"title": title}], "state": "findable"}}

    page = {
        "data": [
            hit("10.48550/arXiv.2611.01234", "a  TITLE: with a subtitle"),
            hit("10.48550/arxiv.2611.05678", "Another paper with a title in it"),
            hit("10.5281/zenodo.1", TITLE),
        ],
        "meta": {"total": 3},
    }
    answers(lambda url: json.dumps(page))
    found = check_availability.arxiv_datacite("A title", 1.0)
    assert found["records"] == [IDENT] and found["other_titles"] == 2
    assert found["entries"][IDENT]["doi"] == "10.48550/arxiv.2611.01234"
    assert check_availability.failed(found) is None
    assert "client-id=arxiv.content" in urls[-1]
    # A page that does not hold every hit is not the whole answer.
    page["meta"]["total"] = 99
    assert check_availability.failed(check_availability.arxiv_datacite("A title", 1.0))

    answers(lambda url: "<id>http://arxiv.org/abs/2611.01234v2</id>")
    assert check_availability.arxiv_api("A title", 1.0)["records"] == [IDENT]
    assert urls[-1].startswith("https://export.arxiv.org/api/query?search_query=")


def test_a_lookup_only_reads_no_request_carries_a_body_a_key_or_a_login():
    """Nothing is submitted to arXiv or to any registry: every request is a GET built in
    one place, with no body, to the hosts listed here; `git ls-remote` is the one command."""
    source = (ROOT / "scripts" / "check_availability.py").read_text()
    code = source.split('"""', 2)[2]
    assert code.count("urllib.request.Request(") == 1 and code.count("urlopen(") == 1
    request = code.split("urllib.request.Request(", 1)[1].split("\n", 1)[0]
    assert "data" not in request and "method" not in request
    for word in ("POST", "PUT", "DELETE", "PATCH", "Authorization", "token", "password", "sword"):
        assert word not in code, word
    hosts = set(re.findall(r"https://([\w.-]+)/", code))
    assert hosts == {
        "api.datacite.org",
        "doi.org",
        "zenodo.org",
        "pypi.org",
        "huggingface.co",
        "export.arxiv.org",
        "oaipmh.arxiv.org",
        "github.com",
    }
    assert re.findall(r"subprocess\.run\(\s*\[([^\]]*)\]", code) == [
        '"git", "ls-remote", "--tags", REPO'
    ]
    req = {}

    class Reply:
        status = 200

        def read(self):
            return b""

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def urlopen(request, timeout):
        req["method"], req["data"] = request.get_method(), request.data
        req["headers"] = {k.lower() for k in request.headers}
        return Reply()

    import urllib.request

    real = urllib.request.urlopen
    urllib.request.urlopen = urlopen
    try:
        check_availability._get("https://export.arxiv.org/api/query?search_query=x", 1.0)
    finally:
        urllib.request.urlopen = real
    assert req == {"method": "GET", "data": None, "headers": {"user-agent", "accept"}}


def test_an_answer_carried_too_long_is_stale_and_reported():
    lookup = _lookup()
    lookup["checked_utc"] = "2026-06-10T00:00:00Z"
    lookup["huggingface"]["carried"] = {
        "from_checked_utc": "2026-06-03T00:00:00Z",
        "error_now": "HTTP 503",
    }
    assert check_availability.stale(lookup) == {}, "seven days is not more than seven"
    lookup["huggingface"]["carried"]["from_checked_utc"] = "2026-06-02T23:00:00Z"
    assert check_availability.stale(lookup) == {"huggingface": 7.0}
    assert "huggingface was carried 7.0 days at the lookup" in _problems(lookup=lookup)
    assert check_availability.stale(_lookup()) == {}


def test_the_committed_arxiv_answer_is_confirmed_by_arxiv_and_says_which_roads_answered():
    part = _lookup()["arxiv"]
    assert check_availability.failed(part) is None
    assert set(part["searches"]) == set(check_availability.ARXIV_SEARCHES)
    assert part["searched"] == [n for n, a in part["searches"].items() if "error" not in a]
    assert part["search_complete"] is ("arxiv_api" in part["searched"])
    assert part["query_title"] == check_availability._title_phrase(_meta()["title"])
    assert check_availability.arxiv_unread(part) == [], "rerun from an address arXiv answers"
    for ident in part["records"]:
        assert part["confirmed"][ident]["exists"] is True
        assert part["confirmed"][ident]["title"] == _meta()["title"]


def _found(lookup: dict, versions=("v1",), searched=("datacite",)) -> dict:
    """The committed lookup with a stand-in arXiv record found by the roads named."""
    title = _meta()["title"]
    roads = {name: [IDENT] for name in searched}
    lookup["arxiv"] = check_availability.arxiv(
        title, 1.0, ask=_roads(oai={IDENT: _oai_record(title=title, versions=versions)}, **roads)
    )
    return lookup


def _with_row(row: str, llms: str) -> dict[str, str]:
    docs = _docs()
    old = _arxiv_row(docs["README.md"])
    assert old, "README.md has no row `Paper on arXiv`"
    docs["README.md"] = docs["README.md"].replace(old, row)
    lines = [line for line in docs["llms.txt"].splitlines() if line.startswith("- arXiv")]
    assert len(lines) == 1
    docs["llms.txt"] = docs["llms.txt"].replace(lines[0], llms)
    return docs


GOOD_ROW = (
    f"| Paper on arXiv | `arXiv:{IDENT}` | one version, `v1`; its comment names `paper-v2.2`; "
    "read from DataCite, arXiv's own search having refused |"
)
GOOD_LLMS = f"- arXiv: `arXiv:{IDENT}`."


def test_the_documents_are_held_to_the_arxiv_answer_whichever_road_gave_it():
    lookup = _found(_lookup())
    assert _problems(_with_row(GOOD_ROW, GOOD_LLMS), lookup) == ""
    # The documents as they stood before the record was found: they deny it.
    denied = _with_row(
        "| Paper on arXiv | | no identifier is recorded in this tree, refused, DataCite, `v1` |",
        "- arXiv: no identifier is recorded in this tree.",
    )
    said = _problems(denied, lookup)
    assert f"README.md does not give the arXiv identifier {IDENT}" in said
    assert "llms.txt says the paper has no arXiv identifier" in said
    # Another identifier than the one looked up, in any of the three documents.
    for name in PROSE:
        docs = _with_row(GOOD_ROW, GOOD_LLMS)
        docs[name] += "\narXiv:2611.99999\n"
        assert f"{name} gives the paper an arXiv identifier, 2611.99999" in _problems(docs, lookup)
    # A version the row does not name, and a paper label arXiv's comment does not.
    two = _found(_lookup(), versions=("v1", "v2"))
    assert f"does not name the version v2 of {IDENT}" in _problems(
        _with_row(GOOD_ROW, GOOD_LLMS), two
    )
    wrong = _with_row(GOOD_ROW.replace("paper-v2.2", "paper-v9.9"), GOOD_LLMS)
    assert f"puts paper-v9.9 beside {IDENT}" in _problems(wrong, lookup)
    # The road is said: a row that does not say arXiv's search refused, or which
    # registry answered in its place, is reported; with arXiv's own answer it need not.
    silent = _with_row(GOOD_ROW.split("; read from")[0] + " |", GOOD_LLMS)
    said = _problems(silent, lookup)
    assert "does not say `refused`" in said and "does not say `DataCite`" in said
    assert _problems(silent, _found(_lookup(), searched=("api", "datacite"))) == ""
    # A record arXiv did not confirm, and one whose title is another paper's.
    dark = _found(_lookup())
    dark["arxiv"]["confirmed"][IDENT] = {"http_status": 403, "error": "HTTP 403"}
    assert f"OAI-PMH did not confirm {IDENT}" in _problems(_with_row(GOOD_ROW, GOOD_LLMS), dark)
    other = _found(_lookup())
    other["arxiv"]["confirmed"][IDENT]["title"] = "Another paper"
    assert "is not the paper's" in _problems(_with_row(GOOD_ROW, GOOD_LLMS), other)


def test_a_line_that_says_the_search_refused_after_it_answered_is_reported():
    """D218: the lookup the file holds was answered by arXiv's own search. The words of
    the lookup before it, kept in the README's row or the line of llms.txt, are reported."""
    answered = _found(_lookup(), searched=("api", "datacite"))
    assert answered["arxiv"]["search_complete"] is True
    said = _problems(_with_row(GOOD_ROW, GOOD_LLMS + " arXiv's own search refused."), answered)
    assert "README.md says it refused and not that it answered" in said
    assert "llms.txt says it refused and not that it answered" in said
    history = GOOD_ROW.replace("having refused", "answered; at an earlier lookup it had refused")
    assert _problems(_with_row(history, GOOD_LLMS), answered) == ""
    second = history.replace(" |", ", so a second record under the title is not ruled out |")
    assert "README.md says a record under the title is not ruled out" in _problems(
        _with_row(second, GOOD_LLMS), answered
    )
    # The same words are what a lookup that arXiv's search refused must say.
    assert _problems(_with_row(GOOD_ROW, GOOD_LLMS), _found(_lookup())) == ""


def test_the_committed_lookup_and_the_documents_say_the_same_of_arxiv_s_own_search():
    part, docs = _lookup()["arxiv"], _docs()
    row = _arxiv_row(docs["README.md"])
    if part["search_complete"]:
        assert "answered" in row and "another title" in row
        assert "another title" in docs["llms.txt"]
    else:
        assert "refused" in row and "not ruled out" in row


def test_none_found_by_datacite_alone_is_not_written_as_none_on_arxiv():
    lookup = _lookup()
    lookup["arxiv"] = check_availability.arxiv(
        _meta()["title"], 1.0, ask=_roads(datacite=[], oai={})
    )
    plain = _with_row(
        "| Paper on arXiv | | DataCite lists none; arXiv's own search refused |",
        "- arXiv: none found.",
    )
    assert "does not say a record is not ruled out" in _problems(plain, lookup)
    careful = _with_row(
        "| Paper on arXiv | | DataCite lists none; arXiv's own search refused, so a record "
        "is not ruled out |",
        "- arXiv: none found.",
    )
    assert _problems(careful, lookup) == ""


def test_the_makefile_has_the_two_targets_and_validate_runs_neither():
    make = (ROOT / "Makefile").read_text()
    assert re.search(r"(?m)^availability:.*\n\tuv run python scripts/check_availability.py$", make)
    assert re.search(
        r"(?m)^availability-drift:.*\n\tuv run python scripts/check_availability.py --drift$", make
    )
    validate = make.split("\nvalidate:", 1)[1].split("\n\n", 1)[0]
    assert "availability" not in validate
