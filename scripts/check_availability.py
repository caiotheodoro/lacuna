#!/usr/bin/env python3
"""Ask the public registries what is available, and write artifacts/availability.json.

The README, CITATION.cff, .zenodo.json and llms.txt say where the paper, the package,
the dataset and the tags can be had. Those are claims about other machines, and D120 and
D121 recorded that none of them had been resolved over the network. This script resolves
them and writes what came back; tests/test_availability.py holds the documents to it.

What it asks, with no key:
  - DataCite, for each Zenodo DOI the documents name, and for each version DataCite lists
    under one of them (D187: a version deposited after the documents were written is
    looked up without first being typed into them): its state, version label, issued
    date and version links. (Zenodo's own API is also asked; its answer or refusal is
    recorded and nothing is read from it, so which file a record holds is not seen.)
  - doi.org, for whether each DOI is a registered handle.
  - PyPI, for the releases of the distribution in pyproject.toml.
  - Hugging Face, for the dataset's visibility, head commit and tags.
  - The public Git remote, for the tags named paper-v*, prereg-* and v*.
  - arXiv, for a record with the paper's title.

It is not part of `make validate`, which runs offline. A check that could not be made
is written as an error string in its place and never as an answer. A registry that
refuses (arXiv and Hugging Face answer a status that is not 200) is such a check. Where
the file being replaced holds an answer for a part that could not be read this time, that
answer is kept and marked: `carried.from_checked_utc` is the time it was read and
`carried.error_now` what stopped the reading, so an old answer is never dated as new.

`--drift` writes nothing. It asks again and lists every difference between what the
registries answer now and the committed file (D187): exit 0 when nothing moved, 1 when
something did, 2 when nothing moved among what could be read and a lookup failed.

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
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts" / "availability.json"
DOCS = ("README.md", "CITATION.cff", ".zenodo.json", "llms.txt")
ZENODO_DOI = re.compile(r"10\.5281/zenodo\.\d+")
REPO = "https://github.com/caiotheodoro/lacuna"
DATASET = "caiotheodoro/lacuna-capture-histories"
AGENT = "lacuna-check-availability (https://github.com/caiotheodoro/lacuna)"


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


def arxiv(title: str, timeout: float) -> dict:
    """Records whose title is the paper's. A search that finds none does not show that
    the paper is not there under another title."""
    phrase = title.split(":", 1)[0]
    query = urllib.parse.quote(f'ti:"{phrase}"')
    status, body = _get(f"https://export.arxiv.org/api/query?search_query={query}", timeout)
    if status != 200:
        return {"http_status": status, "error": f"HTTP {status}"}
    ids = re.findall(r"<id>https?://arxiv\.org/abs/([^<]+)</id>", body)
    return {"http_status": status, "query_title": phrase, "records": sorted(ids)}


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


def collect(timeout: float) -> dict:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    meta = json.loads((ROOT / ".zenodo.json").read_text())
    return {
        "about": (
            "Written by scripts/check_availability.py from public registries, with no key. "
            "An entry with an `error` is a check that could not be made, not an answer. An "
            "entry with `carried` is the answer of an earlier lookup, kept because the "
            "registry could not be read this time: `from_checked_utc` is when it was read."
        ),
        "checked_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tree": {"paper_version": meta["version"], "package_version": project["version"]},
        "zenodo": zenodo_records(named_dois(), timeout),
        "pypi": {project["name"]: _try(pypi, project["name"], timeout)},
        "huggingface": _try(huggingface, timeout),
        "git": _try(git_tags, timeout),
        "arxiv": _try(arxiv, meta["title"], timeout),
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


def drift(committed: dict, now: dict) -> tuple[list[str], list[str]]:
    """(what moved, what could not be read): `now` against `committed`, part by part.

    `checked_utc`, the Zenodo API's refusal and the marks of a carried answer are not
    compared. A DOI in one file and not the other has moved.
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
        answer = {k: v for k, v in new[name][0][new[name][1]].items() if k != "carried"}
        old = {k: v for k, v in was[name][0][was[name][1]].items() if k != "carried"}
        why = failed(answer)
        if why is not None:
            unread.append(f"{name}: could not be read now ({why})")
            continue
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
    result = collect(args.timeout)
    if args.drift:
        committed = json.loads(args.out.read_text())
        moved, unread = drift(committed, result)
        for line in moved:
            print(f"MOVED   {line}")
        for line in unread:
            print(f"unknown {line}")
        for name, mark in carried(committed).items():
            print(f"note    {name}: the file's answer is carried from {mark['from_checked_utc']}")
        verdict = "moved" if moved else "unknown" if unread else "same"
        print(
            f"availability-drift: {verdict} ({len(moved)} moved, {len(unread)} not read) "
            f"against the lookup of {committed['checked_utc']}, at {result['checked_utc']}; "
            "nothing was written"
        )
        return 1 if moved else 2 if unread else 0
    previous = json.loads(args.out.read_text()) if args.out.exists() else None
    result = carry(result, previous)
    args.out.write_text(json.dumps(result, indent=1, sort_keys=True) + "\n")
    for name, mark in carried(result).items():
        print(f"carried {name}: read {mark['from_checked_utc']}; now {mark['error_now']}")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
