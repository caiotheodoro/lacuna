#!/usr/bin/env python3
"""Ask the public registries what is available, and write artifacts/availability.json.

The README, CITATION.cff, .zenodo.json and llms.txt say where the paper, the package,
the dataset and the tags can be had. Those are claims about other machines, and D120 and
D121 recorded that none of them had been resolved over the network. This script resolves
them and writes what came back; tests/test_availability.py holds the documents to it.

What it asks, with no key:
  - DataCite, for each Zenodo DOI the documents name: its state, version label, issued
    date and version links. (Zenodo's own API is also asked; its answer or refusal is
    recorded and nothing is read from it.)
  - doi.org, for whether each DOI is a registered handle.
  - PyPI, for the releases of the distribution in pyproject.toml.
  - Hugging Face, for the dataset's visibility, head commit and tags.
  - The public Git remote, for the tags named paper-v*, prereg-* and v*.
  - arXiv, for a record with the paper's title.

It is not part of `make validate`, which runs offline. A check that could not be made
is written as an error string in its place and never as an answer.

Usage: uv run python scripts/check_availability.py [--out PATH] [--timeout SECONDS]
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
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
    if status != 200:
        return {"http_status": status, "state": None}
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
    return {"http_status": status, "registered": status == 200 and code == 1}


def zenodo_api(doi: str, timeout: float) -> dict:
    record = doi.rsplit(".", 1)[1]
    status, _ = _get(f"https://zenodo.org/api/records/{record}", timeout)
    return {"http_status": status, "read": False}


def pypi(name: str, timeout: float) -> dict:
    status, body = _get(f"https://pypi.org/pypi/{name}/json", timeout)
    if status != 200:
        return {"http_status": status, "releases": []}
    d = json.loads(body)
    return {
        "http_status": status,
        "latest": d["info"]["version"],
        "releases": sorted(v for v, files in d["releases"].items() if files),
    }


def huggingface(timeout: float) -> dict:
    status, body = _get(f"https://huggingface.co/api/datasets/{DATASET}", timeout)
    if status != 200:
        return {"http_status": status}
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
        return {"http_status": status}
    ids = re.findall(r"<id>https?://arxiv\.org/abs/([^<]+)</id>", body)
    return {"http_status": status, "query_title": phrase, "records": sorted(ids)}


def collect(timeout: float) -> dict:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    meta = json.loads((ROOT / ".zenodo.json").read_text())
    dois = named_dois()
    return {
        "about": (
            "Written by scripts/check_availability.py from public registries, with no key. "
            "An entry with an `error` is a check that could not be made, not an answer."
        ),
        "checked_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tree": {"paper_version": meta["version"], "package_version": project["version"]},
        "zenodo": {
            doi: {
                "datacite": _try(datacite, doi, timeout),
                "handle": _try(handle, doi, timeout),
                "zenodo_api": _try(zenodo_api, doi, timeout),
            }
            for doi in dois
        },
        "pypi": {project["name"]: _try(pypi, project["name"], timeout)},
        "huggingface": _try(huggingface, timeout),
        "git": _try(git_tags, timeout),
        "arxiv": _try(arxiv, meta["title"], timeout),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--timeout", type=float, default=30.0)
    args = ap.parse_args()
    result = collect(args.timeout)
    args.out.write_text(json.dumps(result, indent=1, sort_keys=True) + "\n")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
