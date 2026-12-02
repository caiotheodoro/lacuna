#!/usr/bin/env python3
"""Ask the public registries what is available, and write artifacts/availability.json.

The README, CITATION.cff, .zenodo.json and llms.txt say where the paper, the package,
the dataset and the tags can be had. Those are claims about other machines, and D120 and
D121 recorded that none of them had been resolved over the network. This script resolves
them and writes what came back; tests/test_availability.py holds the documents to it.

What it asks, with no key:
  - DataCite, for each Zenodo DOI the documents name, and for each version DataCite lists
    under one of them (D194: a version deposited after the documents were written is
    looked up without first being typed into them): its state, version label, issued
    date and version links. (Zenodo's own API is also asked; its answer or refusal is
    recorded and nothing is read from it, so which file a record holds is not seen.)
  - doi.org, for whether each DOI is a registered handle.
  - PyPI, for the releases of the distribution in pyproject.toml.
  - Hugging Face, for the dataset's visibility, head commit and tags.
  - The public Git remote, for the tags named paper-v*, prereg-* and v*.
  - arXiv, for a record with the paper's title, by more than one road (D201), since
    arXiv's search API refuses some addresses with HTTP 403: (1) that API's title search;
    (2) DataCite's index of the DOIs arXiv registers (10.48550/arXiv.*), searched by the
    same title; (3) arXiv's OAI-PMH endpoint, asked by identifier for each record a
    search found or the file being replaced already holds. Every request is a GET with
    no key; nothing is submitted to arXiv and no account is used.

It is not part of `make validate`, which runs offline. A check that could not be made
is written as an error string in its place and never as an answer. A registry that
refuses (arXiv and Hugging Face answer a status that is not 200) is such a check. Where
the file being replaced holds an answer for a part that could not be read this time, that
answer is kept and marked: `carried.from_checked_utc` is the time it was read and
`carried.error_now` what stopped the reading, so an old answer is never dated as new.

What a carried answer is, and is not (D201). It is the last answer read, with its time.
It is not an answer of the lookup whose time the file carries, and "no record", carried,
does not show there is none now: the carried "no record" for arXiv was false when it was
carried, the record having been registered between the two lookups. So (a) a part is
carried only when every road to it failed; (b) an answer carried for more than
CARRY_MAX_DAYS before the lookup is reported as stale by `stale()`, by this script and
by tests/test_availability.py; (c) the roads are not equal, and the file says which
answered: a record found by any road and confirmed by arXiv's OAI-PMH is read, while
"none found" is read only from arXiv's own search (`search_complete`), since DataCite
holds a record only after arXiv registers its DOI.

`--drift` writes nothing. It asks again and lists every difference between what the
registries answer now and the committed file (D194): exit 0 when nothing moved, 1 when
something did, 2 when nothing moved among what could be read and a lookup failed. For
arXiv the identifiers, the title asked and each record's versions are compared, and not
which road answered; a road that refused is a `note` when the records were read without
it, and `unknown` when "none found" rests on DataCite alone.

Usage: uv run python scripts/check_availability.py [--out PATH] [--timeout SECONDS]
       uv run python scripts/check_availability.py --drift
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tomllib
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts" / "availability.json"
DOCS = ("README.md", "CITATION.cff", ".zenodo.json", "llms.txt")
ZENODO_DOI = re.compile(r"10\.5281/zenodo\.\d+")
REPO = "https://github.com/caiotheodoro/lacuna"
DATASET = "caiotheodoro/lacuna-capture-histories"
AGENT = "lacuna-check-availability (https://github.com/caiotheodoro/lacuna)"
# A carried answer older than this at the lookup is stale (D201): reported, not quoted.
CARRY_MAX_DAYS = 7
ARXIV_ID = re.compile(r"\d{4}\.\d{4,5}")
ARXIV_DOI = "10.48550/arxiv."
OAI = "{http://www.openarchives.org/OAI/2.0/}"
RAW = "{http://arxiv.org/OAI/arXivRaw/}"


def _get(url: str, timeout: float) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""


def _try(fn, *args) -> dict:
    """The answer, or {"error": ...}: a check that failed is never an answer."""
    try:
        return fn(*args)
    except Exception as e:  # noqa: BLE001 - whatever stopped the check is the record
        return {"error": f"{type(e).__name__}: {e}"}


def named_dois() -> list[str]:
    found: set[str] = set()
    for name in DOCS:
        path = ROOT / name
        if path.exists():
            found |= set(ZENODO_DOI.findall(path.read_text()))
    return sorted(found)


def datacite(doi: str, timeout: float) -> dict:
    status, body = _get(f"https://api.datacite.org/dois/{doi}", timeout)
    if status == 404:  # an answer: DataCite holds no such DOI
        return {"http_status": status, "state": None}
    if status != 200:
        return {"http_status": status, "state": None, "error": f"HTTP {status}"}
    a = json.loads(body)["data"]["attributes"]
    related = a.get("relatedIdentifiers") or []

    def rel(kind: str) -> list[str]:
        return sorted(r["relatedIdentifier"] for r in related if r.get("relationType") == kind)

    return {
        "http_status": status,
        "state": a.get("state"),
        "version": a.get("version"),
        "title": (a.get("titles") or [{}])[0].get("title"),
        "issued": sorted(d["date"] for d in a.get("dates") or [] if d.get("dateType") == "Issued"),
        "registered": a.get("registered"),
        "url": a.get("url"),
        "is_version_of": rel("IsVersionOf"),
        "has_version": rel("HasVersion"),
        "rights": sorted(r.get("rightsIdentifier") or "" for r in a.get("rightsList") or []),
    }


def handle(doi: str, timeout: float) -> dict:
    status, body = _get(f"https://doi.org/api/handles/{doi}", timeout)
    code = json.loads(body).get("responseCode") if status == 200 else None
    answer = {"http_status": status, "registered": status == 200 and code == 1}
    if status not in (200, 404):  # 404 is an answer: no such handle
        answer["error"] = f"HTTP {status}"
    return answer


def zenodo_api(doi: str, timeout: float) -> dict:
    record = doi.rsplit(".", 1)[1]
    status, _ = _get(f"https://zenodo.org/api/records/{record}", timeout)
    return {"http_status": status, "read": False}


def pypi(name: str, timeout: float) -> dict:
    status, body = _get(f"https://pypi.org/pypi/{name}/json", timeout)
    if status == 404:  # an answer: no such distribution
        return {"http_status": status, "releases": []}
    if status != 200:
        return {"http_status": status, "releases": [], "error": f"HTTP {status}"}
    d = json.loads(body)
    return {
        "http_status": status,
        "latest": d["info"]["version"],
        "releases": sorted(v for v, files in d["releases"].items() if files),
    }


def huggingface(timeout: float) -> dict:
    status, body = _get(f"https://huggingface.co/api/datasets/{DATASET}", timeout)
    if status != 200:
        return {"http_status": status, "error": f"HTTP {status}"}
    d = json.loads(body)
    rstatus, rbody = _get(f"https://huggingface.co/api/datasets/{DATASET}/refs", timeout)
    tags = json.loads(rbody).get("tags", []) if rstatus == 200 else []
    return {
        "http_status": status,
        "id": d.get("id"),
        "private": d.get("private"),
        "gated": d.get("gated"),
        "head": d.get("sha"),
        "last_modified": d.get("lastModified"),
        "license": (d.get("cardData") or {}).get("license"),
        "tags": {t["name"]: t["targetCommit"] for t in tags},
    }


def git_tags(timeout: float) -> dict:
    """The remote's tags and the commit each names (an annotated tag is peeled)."""
    r = subprocess.run(
        ["git", "ls-remote", "--tags", REPO],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=True,
    )
    plain: dict[str, str] = {}
    peeled: dict[str, str] = {}
    for line in r.stdout.splitlines():
        sha, ref = line.split("\t")
        name = ref.removeprefix("refs/tags/")
        if name.endswith("^{}"):
            peeled[name[:-3]] = sha
        else:
            plain[name] = sha
    return {"remote": REPO, "tags": {n: peeled.get(n, sha) for n, sha in sorted(plain.items())}}


def _title_phrase(title: str) -> str:
    return title.split(":", 1)[0]


def _same_title(found: str | None, phrase: str) -> bool:
    """Whether a record's title begins with the phrase asked, spaces and case aside."""
    norm = " ".join((found or "").split()).casefold()
    return norm.startswith(" ".join(phrase.split()).casefold())


def arxiv_api(phrase: str, timeout: float) -> dict:
    """arXiv's own title search. It answers both ways: the records, or that there are
    none. A search that finds none does not show that the paper is not there under
    another title."""
    query = urllib.parse.quote(f'ti:"{phrase}"')
    status, body = _get(f"https://export.arxiv.org/api/query?search_query={query}", timeout)
    if status != 200:
        return {"http_status": status, "error": f"HTTP {status}"}
    ids = re.findall(r"<id>https?://arxiv\.org/abs/([^<]+)</id>", body)
    # The API gives an identifier with its version (2611.01234v2); the record is the same.
    return {"http_status": status, "records": sorted({re.sub(r"v\d+$", "", i) for i in ids})}


def arxiv_datacite(phrase: str, timeout: float) -> dict:
    """The DOIs arXiv has registered with DataCite whose title begins with the phrase.

    arXiv registers a DOI some time after it announces a record, so a record found here
    is on arXiv and "none found" here is weaker than arXiv's own: it shows no DOI yet.
    DataCite matches words; a hit whose title does not begin with the phrase is counted
    in `other_titles` and is not a record of the paper.
    """
    query = urllib.parse.quote(f'titles.title:"{phrase}"')
    status, body = _get(
        f"https://api.datacite.org/dois?client-id=arxiv.content&query={query}&page%5Bsize%5D=25",
        timeout,
    )
    if status != 200:
        return {"http_status": status, "error": f"HTTP {status}"}
    d = json.loads(body)
    entries: dict[str, dict] = {}
    other = 0
    for item in d.get("data", []):
        a = item["attributes"]
        doi = (a.get("doi") or "").lower()
        title = (a.get("titles") or [{}])[0].get("title")
        if not doi.startswith(ARXIV_DOI) or not _same_title(title, phrase):
            other += 1
            continue
        entries[doi.removeprefix(ARXIV_DOI)] = {
            "doi": doi,
            "title": title,
            "state": a.get("state"),
            "version": a.get("version"),
            "registered": a.get("registered"),
            "url": a.get("url"),
        }
    answer = {
        "http_status": status,
        "records": sorted(entries),
        "entries": dict(sorted(entries.items())),
        "other_titles": other,
    }
    total = (d.get("meta") or {}).get("total")
    if isinstance(total, int) and total > len(d.get("data", [])):
        answer["error"] = f"DataCite holds {total} hits and gave {len(d.get('data', []))}"
    return answer


def arxiv_oai(identifier: str, timeout: float) -> dict:
    """arXiv's own record of one identifier, from its OAI-PMH endpoint: whether it
    exists, its title, each version with its time, and the submitter's comment. That
    there is no such identifier is an answer (`exists` false)."""
    status, body = _get(
        "https://oaipmh.arxiv.org/oai?verb=GetRecord&metadataPrefix=arXivRaw"
        f"&identifier=oai:arXiv.org:{urllib.parse.quote(identifier)}",
        timeout,
    )
    if status != 200:
        return {"http_status": status, "error": f"HTTP {status}"}
    root = ET.fromstring(body)
    error = root.find(f"{OAI}error")
    if error is not None:
        if error.get("code") == "idDoesNotExist":
            return {"http_status": status, "exists": False}
        return {"http_status": status, "error": f"OAI-PMH {error.get('code')}"}
    raw = root.find(f".//{RAW}arXivRaw")
    if raw is None or (raw.findtext(f"{RAW}id") or "").strip() != identifier:
        return {"http_status": status, "error": "OAI-PMH gave no record of the identifier"}

    def text(tag: str) -> str | None:
        found = raw.findtext(f"{RAW}{tag}")
        return " ".join(found.split()) if found else None

    versions = []
    for v in raw.findall(f"{RAW}version"):
        when = parsedate_to_datetime((v.findtext(f"{RAW}date") or "").strip())
        versions.append(
            {
                "version": v.get("version"),
                "submitted_utc": when.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
        )
    return {
        "http_status": status,
        "exists": True,
        "title": text("title"),
        "versions": versions,
        "categories": text("categories"),
        "comments": text("comments"),
        "license": text("license"),
    }


# The roads to arXiv's records of a title, first the one that answers both ways.
ARXIV_SEARCHES = {"arxiv_api": arxiv_api, "datacite": arxiv_datacite}


def arxiv(title: str, timeout: float, known: tuple[str, ...] = (), ask: dict | None = None) -> dict:
    """arXiv's records with the paper's title, by every road that answers (D201).

    `known` are identifiers an earlier lookup recorded; each is asked of arXiv's OAI-PMH
    with those the searches find, so a record already known is confirmed (or found gone)
    when both searches refuse. The part is a failed check, with the error of arXiv's own
    search, only when no search answered and no known identifier could be confirmed.

      records          the identifiers a search that answered gave, and the known ones
                       OAI-PMH confirms; one that OAI-PMH says does not exist is dropped
      searched         the searches that answered
      search_complete  whether arXiv's own search answered: only then is the list of
                       records, an empty list included, all there is under the title
      searches         each search's answer or error, as given
      confirmed        OAI-PMH's answer or error for each identifier asked
    """
    ask = ask or {**ARXIV_SEARCHES, "oai_pmh": arxiv_oai}
    phrase = _title_phrase(title)
    searches = {name: _try(ask[name], phrase, timeout) for name in ARXIV_SEARCHES}
    searched = [name for name, a in searches.items() if "error" not in a]
    sure = {i for name in searched for i in searches[name]["records"]}
    # A search that failed after reading some hits (DataCite's page cut short) still
    # names records, and so does the earlier file: each is a record only if confirmed.
    maybe = {i for a in searches.values() for i in a.get("records", [])} | set(known)
    asked = sorted(i for i in sure | maybe if ARXIV_ID.fullmatch(i))
    confirmed = {i: _try(ask["oai_pmh"], i, timeout) for i in asked}
    gone = {i for i, a in confirmed.items() if a.get("exists") is False}
    there = {i for i in maybe if confirmed.get(i, {}).get("exists") is True}
    records = sorted((sure | there) - gone)
    answer = {
        "query_title": phrase,
        "records": records,
        "searched": searched,
        "search_complete": "arxiv_api" in searched,
        "searches": searches,
        "confirmed": confirmed,
    }
    if not searched and not there and not (gone and gone >= maybe):
        primary = searches["arxiv_api"]
        answer = {**answer, "error": primary["error"]}
        if "http_status" in primary:
            answer["http_status"] = primary["http_status"]
    return answer


def known_arxiv(previous: dict | None) -> tuple[str, ...]:
    """The arXiv identifiers the file being replaced holds, to be asked again."""
    part = (previous or {}).get("arxiv") or {}
    return tuple(sorted(i for i in part.get("records") or [] if ARXIV_ID.fullmatch(i)))


def zenodo_records(dois: list[str], timeout: float, ask=None) -> dict:
    """Each DOI's answers, and those of every version DataCite lists under one of them.

    The documents name the DOIs they know. A version deposited since is a DOI under
    `has_version` of the all-versions record that no document names yet; it is looked up
    too, so the file holds its label and the documents can be held to it.
    """
    ask = ask or {"datacite": datacite, "handle": handle, "zenodo_api": zenodo_api}
    out: dict[str, dict] = {}
    queue = sorted(dois)
    while queue:
        doi = queue.pop(0)
        if doi in out:
            continue
        out[doi] = {part: _try(fn, doi, timeout) for part, fn in ask.items()}
        listed = out[doi]["datacite"].get("has_version") or []
        queue += sorted(d for d in listed if ZENODO_DOI.fullmatch(d) and d not in out)
    return dict(sorted(out.items()))


def collect(timeout: float, previous: dict | None = None) -> dict:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    meta = json.loads((ROOT / ".zenodo.json").read_text())
    return {
        "about": (
            "Written by scripts/check_availability.py from public registries, with no key. "
            "An entry with an `error` is a check that could not be made, not an answer. An "
            "entry with `carried` is the answer of an earlier lookup, kept because the "
            "registry could not be read this time: `from_checked_utc` is when it was read. "
            "It is not this lookup's answer, and a carried `none found` does not show there "
            f"is none now; carried for more than {CARRY_MAX_DAYS} days it is stale (D201). "
            "`arxiv` is read by more than one road: `searched` names the searches that "
            "answered, `search_complete` is whether arXiv's own did, and `confirmed` is "
            "arXiv's OAI-PMH answer for each identifier."
        ),
        "checked_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tree": {"paper_version": meta["version"], "package_version": project["version"]},
        "zenodo": zenodo_records(named_dois(), timeout),
        "pypi": {project["name"]: _try(pypi, project["name"], timeout)},
        "huggingface": _try(huggingface, timeout),
        "git": _try(git_tags, timeout),
        "arxiv": _try(arxiv, meta["title"], timeout, known_arxiv(previous)),
    }


# The parts read from one registry each, and the parts of a DOI's entry.
PARTS = ("huggingface", "git", "arxiv")


def _slots(result: dict) -> dict[str, tuple[dict, str]]:
    """{name: (the dict that holds the part, its key)} for every part that is one lookup."""
    slots = {part: (result, part) for part in PARTS if part in result}
    for name in result.get("pypi", {}):
        slots[f"pypi/{name}"] = (result["pypi"], name)
    for doi, entry in result.get("zenodo", {}).items():
        slots[f"zenodo/{doi}/datacite"] = (entry, "datacite")
        slots[f"zenodo/{doi}/handle"] = (entry, "handle")
    return slots


def failed(answer: dict) -> str | None:
    """Why a part is not an answer, or None. A DOI that DataCite does not hold is an
    answer (`state` null with the status), not a failure of the lookup."""
    if "error" in answer:
        return str(answer["error"])
    return None


def carry(result: dict, previous: dict | None) -> dict:
    """`result` with each part that could not be read replaced by `previous`'s answer for
    it, marked with the time that answer was read. A part `previous` has no answer for
    stays a failure."""
    if not previous:
        return result
    was = _slots(previous)
    for name, (holder, key) in _slots(result).items():
        why = failed(holder[key])
        if why is None or name not in was:
            continue
        old_holder, old_key = was[name]
        old = old_holder[old_key]
        if failed(old) is not None:
            continue
        since = (old.get("carried") or {}).get("from_checked_utc") or previous["checked_utc"]
        kept = {k: v for k, v in old.items() if k != "carried"}
        kept["carried"] = {"from_checked_utc": since, "error_now": why}
        holder[key] = kept
    return result


def carried(result: dict) -> dict[str, dict]:
    """{part: its `carried` mark} for every part that is an earlier lookup's answer."""
    return {
        name: holder[key]["carried"]
        for name, (holder, key) in _slots(result).items()
        if "carried" in holder[key]
    }


def _when(stamp: str) -> datetime:
    return datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def stale(result: dict, max_days: int = CARRY_MAX_DAYS) -> dict[str, float]:
    """{part: days carried} for every carried answer read more than `max_days` before the
    lookup. Such an answer is too old to be quoted as the state at the lookup (D201)."""
    at = _when(result["checked_utc"])
    out: dict[str, float] = {}
    for name, mark in carried(result).items():
        days = (at - _when(mark["from_checked_utc"])).total_seconds() / 86400
        if days > max_days:
            out[name] = round(days, 1)
    return out


# What of arXiv's part is compared and quoted: the answer, and not which road gave it.
ARXIV_ROADS = ("http_status", "searched", "search_complete", "searches", "confirmed")


def _comparable(name: str, answer: dict) -> dict:
    """The part of an answer that `drift` compares. For arXiv: the title asked, the
    identifiers, and for each identifier OAI-PMH answered for, its title and versions."""
    kept = {k: v for k, v in answer.items() if k != "carried"}
    if name != "arxiv":
        return kept
    flat = {k: v for k, v in kept.items() if k not in ARXIV_ROADS}
    for ident, record in (kept.get("confirmed") or {}).items():
        if "error" in record:
            continue
        flat[f"{ident}/title"] = record.get("title")
        flat[f"{ident}/versions"] = [v.get("version") for v in record.get("versions") or []]
    return flat


def arxiv_unread(answer: dict) -> list[str]:
    """What of arXiv's part rests on a road that did not answer, for an answer that is
    not a failed check: a record OAI-PMH did not confirm, and "none found" that arXiv's
    own search did not give. An answer of the earlier shape (one search, no roads) has
    neither."""
    if "error" in answer or "searches" not in answer:
        return []
    out = []
    for ident in answer.get("records") or []:
        why = failed((answer.get("confirmed") or {}).get(ident, {"error": "not asked"}))
        if why is not None:
            out.append(f"arxiv/{ident}: arXiv's OAI-PMH did not confirm it now ({why})")
    if not answer.get("records") and not answer.get("search_complete"):
        why = failed(answer["searches"].get("arxiv_api", {})) or "not asked"
        out.append(
            f"arxiv: none found, by DataCite alone; arXiv's own search did not answer ({why}), "
            "and a record whose DOI is not yet registered would not be seen"
        )
    return out


def drift_notes(now: dict) -> list[str]:
    """Roads that refused now where the answer was read without them."""
    part = now.get("arxiv") or {}
    if "error" in part or "searches" not in part or arxiv_unread(part):
        return []
    return [
        f"arxiv: the search `{name}` did not answer now ({a['error']}); the records were "
        f"read from {', '.join(part['searched']) or 'the identifiers the file holds'} "
        "and arXiv's OAI-PMH, and a second record under the title that only the search "
        "that refused would list is not ruled out"
        for name, a in part["searches"].items()
        if "error" in a
    ]


def drift(committed: dict, now: dict) -> tuple[list[str], list[str]]:
    """(what moved, what could not be read): `now` against `committed`, part by part.

    `checked_utc`, the Zenodo API's refusal and the marks of a carried answer are not
    compared. A DOI in one file and not the other has moved. Of arXiv's part the answer
    is compared and not the roads to it (`_comparable`); what of it rests on a road
    that did not answer is not read (`arxiv_unread`).
    """
    moved: list[str] = []
    unread: list[str] = []
    if committed.get("tree") != now.get("tree"):
        moved.append(f"tree: the file is of {committed.get('tree')}, the tree is {now.get('tree')}")
    for doi in sorted(set(now.get("zenodo", {})) - set(committed.get("zenodo", {}))):
        label = now["zenodo"][doi]["datacite"].get("version")
        moved.append(f"zenodo/{doi}: not in the file; DataCite's label for it is {label!r}")
    for doi in sorted(set(committed.get("zenodo", {})) - set(now.get("zenodo", {}))):
        moved.append(f"zenodo/{doi}: in the file; no document or record names it now")
    was, new = _slots(committed), _slots(now)
    for name in sorted(set(was) & set(new)):
        raw = new[name][0][new[name][1]]
        answer = _comparable(name, raw)
        old = _comparable(name, was[name][0][was[name][1]])
        why = failed(answer)
        if why is not None:
            unread.append(f"{name}: could not be read now ({why})")
            continue
        if name == "arxiv":
            unread += arxiv_unread(raw)
            # A record OAI-PMH did not answer for now is not compared on what it holds.
            dark = {i for i, a in (raw.get("confirmed") or {}).items() if "error" in a}
            old = {k: v for k, v in old.items() if k.split("/")[0] not in dark}
        for key in sorted(set(old) | set(answer)):
            if old.get(key) != answer.get(key):
                moved.append(
                    f"{name}/{key}: the file has {old.get(key)!r}, now {answer.get(key)!r}"
                )
    return moved, unread


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--timeout", type=float, default=30.0)
    ap.add_argument(
        "--drift",
        action="store_true",
        help="write nothing: list what the registries answer now that the file does not hold",
    )
    args = ap.parse_args(argv)
    previous = json.loads(args.out.read_text()) if args.out.exists() else None
    result = collect(args.timeout, previous=previous)
    if args.drift:
        committed = json.loads(args.out.read_text())
        moved, unread = drift(committed, result)
        for line in moved:
            print(f"MOVED   {line}")
        for line in unread:
            print(f"unknown {line}")
        for line in drift_notes(result):
            print(f"note    {line}")
        for name, mark in carried(committed).items():
            print(f"note    {name}: the file's answer is carried from {mark['from_checked_utc']}")
        for name, days in stale(committed).items():
            print(f"note    {name}: the file's answer was {days} days old at its lookup: stale")
        verdict = "moved" if moved else "unknown" if unread else "same"
        print(
            f"availability-drift: {verdict} ({len(moved)} moved, {len(unread)} not read) "
            f"against the lookup of {committed['checked_utc']}, at {result['checked_utc']}; "
            "nothing was written"
        )
        return 1 if moved else 2 if unread else 0
    result = carry(result, previous)
    args.out.write_text(json.dumps(result, indent=1, sort_keys=True) + "\n")
    for name, mark in carried(result).items():
        print(f"carried {name}: read {mark['from_checked_utc']}; now {mark['error_now']}")
    for name, days in stale(result).items():
        print(f"STALE   {name}: carried {days} days, more than {CARRY_MAX_DAYS}")
    for line in arxiv_unread(result["arxiv"]):
        print(f"unknown {line}")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
