#!/usr/bin/env python3
"""Hold paper/refs.bib to the public record of each work, in tests/fixtures/paper/bibliography.json.

D118 and D120 say the bibliography was checked at Crossref and at arXiv, and nothing in
the tree shows what came back. This script asks again, with no key, and writes what was
answered beside what the entry says; tests/test_bibliography.py holds refs.bib to the
file with no network.

What it asks, for every entry of refs.bib (the ones the paper cites are marked):
  - an entry with an arXiv number (`eprint`, or `arXiv:NNNN.NNNNN` in `note`): DataCite's
    record of the DOI arXiv registers for it, 10.48550/arXiv.<number>;
  - an entry with a `doi`, or a DOI in `note`: Crossref's record of it, or DataCite's
    when the DOI is Zenodo's;
  - an @article or @inproceedings with neither: Crossref's search by title and first
    author, and the first answer whose title is the entry's;
  - any other entry (a book, a report, a web page, a regulation): nothing. It is written
    as `not_looked_up` with the reason, which is not a pass.

What it compares, where the record has the field: the title; the authors' family names,
in order (an entry that ends in "and others" is held to as many as it gives); the year;
and for an article the volume, the issue and the pages. Letters are compared without
case, accents, braces or punctuation. An entry that is a journal article with an arXiv
number in its note is held to the preprint's authors only: a preprint may have another
title and year than the article.

Each compared field gets a `relation`. `same` is the only one that says the entry is the
record. Three say less and are kept apart from `differs`, because the registry's answer
does not decide them:
  - `bib_is_main_title` / `record_is_main_title`: one title is the other up to its first
    colon or dash (a subtitle left out on one side);
  - `first_page_only`: the record gives one page and it is the entry's first (JSTOR's
    records at Crossref hold no last page);
  - `family_name_split`: one family name is the end of the other ("Rubio" and "Dulce
    Rubio"): a registry that splits a name into given and family by rule may cut a
    compound family name.

A lookup that fails is written as an error in its place and never as an answer. The
script is not part of `make validate`, which runs offline.

Usage: uv run python scripts/check_bibliography.py [--out PATH] [--timeout SECONDS]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

import evidence_growth_policy as egp

ROOT = Path(__file__).resolve().parents[1]
BIB = ROOT / "paper" / "refs.bib"
TEX = ROOT / "paper" / "lacuna-v1.tex"
OUT = ROOT / "tests" / "fixtures" / "paper" / "bibliography.json"
SCHEMA = "lacuna-bibliography/1"
AGENT = "lacuna-check-bibliography (https://github.com/caiotheodoro/lacuna)"
ARXIV_ID = r"\d{4}\.\d{4,5}"
DOI = r"10\.\d{4,9}/[^\s{}\",]+"
# The fields whose text decides what an entry prints. A change to one of them after a
# lookup makes the lookup stale (tests/test_bibliography.py).
HASHED = (
    "@ author title year journal booktitle volume number pages doi eprint note howpublished "
    "institution publisher edition address"
).split()


# --- refs.bib ----------------------------------------------------------------


def bib_entries(bib: str) -> dict[str, dict[str, str]]:
    """The entries of a .bib file by key: its type under "@" and each field's raw value,
    read by matching braces. The same reading as tests/test_zenodo_and_bib.py."""
    entries: dict[str, dict[str, str]] = {}
    for m in re.finditer(r"(?m)^@(\w+)\s*\{\s*([^,\s]+)\s*,", bib):
        depth, i = 1, m.end()
        while depth and i < len(bib):
            depth += {"{": 1, "}": -1}.get(bib[i], 0)
            i += 1
        if depth:
            raise ValueError(f"unbalanced braces in the entry {m.group(2)}")
        if m.group(2) in entries:
            raise ValueError(f"{m.group(2)} is defined twice")
        entries[m.group(2)] = {"@": m.group(1).lower(), **_fields(bib[m.end() : i - 1])}
    return entries


def _fields(body: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    i = 0
    while m := re.compile(r"\s*,?\s*([A-Za-z]+)\s*=\s*").match(body, i):
        i = m.end()
        if i < len(body) and body[i] in '{"':
            close = "}" if body[i] == "{" else '"'
            depth, j = 1, i + 1
            while depth and j < len(body):
                if body[j] == "{" and close == "}":
                    depth += 1
                elif body[j] == close and body[j - 1] != "\\":
                    depth -= 1
                j += 1
            value, i = body[i + 1 : j - 1], j
        else:
            j = body.find(",", i)
            j = len(body) if j < 0 else j
            value, i = body[i:j].strip(), j
        fields[m.group(1).lower()] = value
    return fields


def cited_keys(tex: str) -> set[str]:
    tex = re.sub(r"(?m)(?<!\\)%.*$", "", tex)
    groups = re.findall(r"\\(?:no)?cite[a-zA-Z]*\*?(?:\[[^\]]*\])*\{([^}]*)\}", tex)
    return {k.strip() for g in groups for k in g.split(",") if k.strip()}


def entry_sha256(entry: dict[str, str]) -> str:
    """A hash of the fields that decide what the entry prints, spaces collapsed."""
    kept = {f: " ".join(entry[f].split()) for f in HASHED if f in entry}
    return hashlib.sha256(json.dumps(kept, sort_keys=True).encode()).hexdigest()


# --- comparing text ----------------------------------------------------------

_TEX_ACCENT = re.compile(r"\\[\"'`^~=.Hcuvdbkr]\s*\{?\s*([A-Za-z])\s*\}?")
_TEX_LETTER = {"\\aa": "a", "\\AA": "A", "\\o": "o", "\\O": "O", "\\ss": "ss", "\\l": "l"}


def detex(s: str) -> str:
    s = _TEX_ACCENT.sub(r"\1", s)
    for macro, letter in _TEX_LETTER.items():
        s = re.sub(re.escape(macro) + r"(?![A-Za-z])\s*", letter, s)
    s = re.sub(r"\$([^$]*)\$", r"\1", s)
    return re.sub(r"[{}\\^]", "", s)


def norm(s: str) -> str:
    """Lower-case letters and digits only, accents folded: what a title or a name is
    compared by."""
    s = unicodedata.normalize("NFKD", detex(s))
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"<[^>]+>", "", s)  # Crossref keeps markup in some titles
    return re.sub(r"[^a-z0-9]", "", s.lower())


def bib_families(author: str) -> tuple[list[str], bool]:
    """The family names of a BibTeX author field in order, and whether it ends in
    "and others". A name in double braces is an institution and is kept whole."""
    names = [n.strip() for n in re.split(r"\s+and\s+", " ".join(author.split())) if n.strip()]
    truncated = bool(names) and names[-1].lower() == "others"
    out = []
    for n in names[: -1 if truncated else None]:
        if n.startswith("{") and n.endswith("}"):
            out.append(n)
        elif "," in n:
            out.append(n.split(",")[0])
        else:
            out.append(n.split()[-1])
    return out, truncated


def pages_norm(p: str) -> str:
    return re.sub(r"\s*-+\s*|\s*\u2013\s*", "-", p.strip())


_SUBTITLE = re.compile(r":|\s[-\u2013\u2014]+\s|-{3}|[\u2013\u2014]{2,}")


def main_title(s: str) -> str:
    """A title up to its first colon or dash (a spaced one, TeX's `---`, or two
    dash characters; one unspaced dash joins a compound word), for comparison."""
    return norm(_SUBTITLE.split(detex(s), maxsplit=1)[0])


def title_relation(bib: str, record: str) -> str:
    if norm(bib) == norm(record):
        return "same"
    if norm(bib) == main_title(record):
        return "bib_is_main_title"
    if norm(record) == main_title(bib):
        return "record_is_main_title"
    return "differs"


def family_relation(mine: list[str], theirs: list[str]) -> str:
    a, b = [norm(m) for m in mine], [norm(t) for t in theirs]
    if a == b:
        return "same"
    if len(a) == len(b) and all(
        x and y and (x.endswith(y) or y.endswith(x)) for x, y in zip(a, b, strict=True)
    ):
        return "family_name_split"
    return "differs"


def pages_relation(mine: str, theirs: str) -> str:
    if mine == theirs:
        return "same"
    if "-" not in theirs and mine.split("-")[0] == theirs:
        return "first_page_only"
    return "differs"


# --- the registries ----------------------------------------------------------


def _get(url: str, timeout: float, tries: int = 5) -> tuple[int, str]:
    """The status and body of a GET. A registry that says to slow down (429) or fails
    (5xx) is asked again, later each time; the last status is what is returned."""
    req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "application/json"})
    code = 0
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            code = e.code
            if code != 429 and code < 500:
                break
            time.sleep(2.0 * (attempt + 1))
    return code, ""


def datacite(doi: str, timeout: float) -> dict:
    url = f"https://api.datacite.org/dois/{urllib.parse.quote(doi, safe='/')}"
    status, body = _get(url, timeout)
    if status != 200:
        return {"registry": "datacite", "doi": doi, "http_status": status, "found": False}
    a = json.loads(body)["data"]["attributes"]
    return {
        "registry": "datacite",
        "doi": doi,
        "http_status": status,
        "found": True,
        "title": (a.get("titles") or [{}])[0].get("title"),
        "families": [c.get("familyName") or c.get("name") for c in a.get("creators") or []],
        "year": str(a["publicationYear"]) if a.get("publicationYear") else None,
    }


def _crossref_item(item: dict) -> dict:
    year = None
    for k in ("published-print", "issued", "published", "published-online"):
        parts = (item.get(k) or {}).get("date-parts") or [[None]]
        if parts[0] and parts[0][0]:
            year = str(parts[0][0])
            break
    return {
        "doi": item.get("DOI"),
        "type": item.get("type"),
        "title": (item.get("title") or [None])[0],
        "families": [a.get("family") or a.get("name") for a in item.get("author") or []],
        "year": year,
        "container": (item.get("container-title") or [None])[0],
        "volume": item.get("volume"),
        "number": item.get("issue"),
        "pages": item.get("page"),
    }


def crossref_doi(doi: str, timeout: float) -> dict:
    url = f"https://api.crossref.org/works/{urllib.parse.quote(doi, safe='/')}"
    status, body = _get(url, timeout)
    if status != 200:
        return {"registry": "crossref", "doi": doi, "http_status": status, "found": False}
    item = json.loads(body)["message"]
    return {"registry": "crossref", "http_status": status, "found": True, **_crossref_item(item)}


def crossref_search(entry: dict[str, str], timeout: float) -> dict:
    """Crossref's answers to the entry's title and first author; the first whose title is
    the entry's is the record. No answer with that title is `found: false`, with the
    titles that came back."""
    families, _ = bib_families(entry.get("author", ""))
    q = detex(entry["title"]) + (" " + detex(families[0]) if families else "")
    url = (
        "https://api.crossref.org/works?rows=8&query.bibliographic="
        + urllib.parse.quote(q)
        + "&select=DOI,type,title,author,issued,published-print,container-title,volume,issue,page"
    )
    status, body = _get(url, timeout)
    out = {"registry": "crossref", "by": "search", "http_status": status, "found": False}
    if status != 200:
        return out
    items = [_crossref_item(i) for i in json.loads(body)["message"]["items"]]
    first = norm(families[0]) if families else ""

    def is_the_work(i: dict) -> bool:
        """The entry's title (or one the main title of the other) by its first author."""
        if not i["title"] or title_relation(entry["title"], i["title"]) == "differs":
            return False
        theirs = norm(i["families"][0] or "") if i["families"] else ""
        return bool(first and theirs) and (first.endswith(theirs) or theirs.endswith(first))

    same = [i for i in items if is_the_work(i)]
    # One work can have two records (a proceedings paper at ACM and at IEEE). Prefer the
    # one whose year is the entry's, then the first.
    same.sort(key=lambda i: i["year"] != entry.get("year", "").strip())
    if not same:
        return {**out, "titles_returned": [i["title"] for i in items]}
    return {**out, "found": True, "other_records": [i["doi"] for i in same[1:]], **same[0]}


# --- one entry ---------------------------------------------------------------


def identifiers(entry: dict[str, str]) -> dict[str, str | None]:
    text = " ".join(entry.get(f, "") for f in ("note", "howpublished"))
    arxiv = None
    if entry.get("archiveprefix", "").strip().lower() == "arxiv" and entry.get("eprint"):
        arxiv = entry["eprint"].strip()
    elif m := re.search(rf"(?i)arxiv[:\s]*({ARXIV_ID})", text):
        arxiv = m.group(1)
    dois = re.findall(DOI, entry.get("doi", "") + " " + text)
    return {"arxiv": arxiv, "doi": dois[0].rstrip(".") if dois else None}


def is_published(entry: dict[str, str]) -> bool:
    """Whether the entry describes a publication other than the preprint: an article in a
    journal or a paper in proceedings."""
    return entry["@"] in ("article", "inproceedings")


def compare(entry: dict[str, str], record: dict, fields: tuple[str, ...]) -> dict:
    """{field: {bib, record, relation}} for each field the record has."""
    out: dict[str, dict] = {}
    if "title" in fields and record.get("title"):
        out["title"] = {
            "bib": detex(entry.get("title", "")),
            "record": record["title"],
            "relation": title_relation(entry.get("title", ""), record["title"]),
        }
    if "author" in fields and record.get("families"):
        mine, truncated = bib_families(entry.get("author", ""))
        theirs = [f for f in record["families"] if f]
        held = theirs[: len(mine)] if truncated else theirs
        out["author"] = {
            "bib": [detex(m) for m in mine] + (["others"] if truncated else []),
            "record": theirs,
            "relation": family_relation(mine, held),
        }
    if "year" in fields and record.get("year"):
        out["year"] = {
            "bib": entry.get("year", "").strip(),
            "record": record["year"],
            "relation": "same" if entry.get("year", "").strip() == record["year"] else "differs",
        }
    for f in ("volume", "number", "pages"):
        if f in fields and record.get(f) and entry.get(f):
            mine = pages_norm(entry[f]) if f == "pages" else entry[f].strip()
            theirs = pages_norm(record[f]) if f == "pages" else str(record[f]).strip()
            relation = pages_relation(mine, theirs) if f == "pages" else None
            relation = relation or ("same" if mine == theirs else "differs")
            out[f] = {"bib": mine, "record": theirs, "relation": relation}
    return out


ALL = ("title", "author", "year", "volume", "number", "pages")


def check_entry(key: str, entry: dict[str, str], timeout: float) -> dict:
    ids = identifiers(entry)
    lookups: list[dict] = []

    def run(fn, *args, fields=ALL, what=""):
        try:
            record = fn(*args, timeout)
        except Exception as e:  # noqa: BLE001 - whatever stopped the lookup is the record
            lookups.append({"what": what, "error": f"{type(e).__name__}: {e}"})
            return
        row = {"what": what, "record": record}
        if record.get("found"):
            row["compared"] = compare(entry, record, fields)
        lookups.append(row)

    published = is_published(entry)
    if ids["arxiv"]:
        # The preprint of a published article may have another title and year; its
        # authors are the article's.
        fields = ("author",) if published else ("title", "author", "year")
        run(datacite, f"10.48550/arXiv.{ids['arxiv']}", fields=fields, what="arxiv")
    if ids["doi"]:
        zenodo = ids["doi"].startswith("10.5281/")
        run(datacite if zenodo else crossref_doi, ids["doi"], what="doi")
    elif published:
        run(crossref_search, entry, what="search")
    out = {
        "cited": None,
        "type": entry["@"],
        "entry_sha256": entry_sha256(entry),
        "identifiers": ids,
        "lookups": lookups,
    }
    if not lookups:
        out["not_looked_up"] = (
            f"an @{entry['@']} with no arXiv number and no DOI; neither registry is asked"
        )
    return out


def status(result: dict) -> str:
    """`not_looked_up`; `error` (a lookup failed, or a registry answered neither 200 nor
    404); `not_found` (no lookup found a record); `differs` (a compared field is not the
    record's); `agrees_in_part` (no field differs and one is a main title, a first page
    or a split family name); or `agrees` (every compared field is the record's)."""
    if not result["lookups"]:
        return "not_looked_up"
    if any("error" in row for row in result["lookups"]):
        return "error"
    if any(row["record"].get("http_status") not in (200, 404) for row in result["lookups"]):
        return "error"
    found = [row for row in result["lookups"] if row["record"].get("found")]
    if not found:
        return "not_found"
    relations = {c["relation"] for row in found for c in row["compared"].values()}
    if "differs" in relations:
        return "differs"
    return "agrees" if relations <= {"same"} else "agrees_in_part"


def differences(result: dict) -> list[str]:
    """`lookup:field:relation` for every compared field that is not the record's."""
    return sorted(
        f"{row['what']}:{field}:{c['relation']}"
        for row in result["lookups"]
        for field, c in row.get("compared", {}).items()
        if c["relation"] != "same"
    )


def build(timeout: float, pause: float = 1.0) -> dict:
    entries = bib_entries(BIB.read_text())
    cited = cited_keys(TEX.read_text())
    out: dict[str, dict] = {}
    for key in sorted(entries):
        result = check_entry(key, entries[key], timeout)
        result["cited"] = key in cited
        result["status"] = status(result)
        result["differences"] = differences(result)
        out[key] = result
        time.sleep(pause)
    tally: dict[str, int] = {}
    for r in out.values():
        if r["cited"]:
            tally[r["status"]] = tally.get(r["status"], 0) + 1
    return {
        "schema": SCHEMA,
        "about": "Written by scripts/check_bibliography.py from DataCite and Crossref, with no "
        "key. `record` is what the registry answered and `bib` what paper/refs.bib says. A "
        "lookup with an `error` could not be made and is not an answer; `not_looked_up` is "
        "an entry neither registry was asked about, which is not a pass.",
        "checked_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "refs_bib_sha256": hashlib.sha256(BIB.read_bytes()).hexdigest(),
        "cited_status_counts": dict(sorted(tally.items())),
        "entries": out,
    }


def write_record(path: Path, doc: dict) -> None:
    raw = (json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(egp.dumps_compressed_exact(raw, egp.JSON_BYTES_SCHEMA, str(path)))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--timeout", type=float, default=30.0)
    args = ap.parse_args()
    doc = build(args.timeout)
    write_record(args.out, doc)
    for key, r in doc["entries"].items():
        mark = "cited" if r["cited"] else "     "
        print(f"{mark} {r['status']:<14} {key} {' '.join(r['differences'])}")
    print(f"wrote {args.out}: cited entries by status {doc['cited_status_counts']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
