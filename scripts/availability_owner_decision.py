#!/usr/bin/env python3
"""The arXiv record, the citation files and the day on the draft: what the tree's own
files say, where they disagree, and the owner's choices as edits that can be tried (D218).

The record on arXiv is of `paper-v2.2`; the tree is a later draft. CITATION.cff,
.zenodo.json and the paper do not name that record. The paper's date line, CITATION.cff
and .zenodo.json give the draft a day, and the paper's source changed after it. Whether
the citation carries the arXiv record, and which day a draft carries, are the owner's
(D114, D118, D120, D194, D205, D210). This script decides neither. It reads committed
files only, with no network and no git:

  artifacts/availability.json    what the registries answered, and when
  artifacts/paper_versions.json  the sources each paper tag names
  paper/lacuna-v1.build.json     the epoch of the last build: the time of the commit that
                                 last changed a source the build reads (D162)
  CITATION.cff, .zenodo.json, paper/lacuna-v1.tex, paper/refs.bib, README.md, llms.txt

and writes tests/fixtures/repro/availability_owner_decision.json (the facts, the findings
as true or false, each with the file it was read from, and the options with their edits)
and docs/AVAILABILITY-OWNER-DECISION.md (the same, as a page; not edited by hand).

An option is a list of exact edits, old text to new text. `--option NAME --diff` prints
them against the tree as a diff and writes nothing; `--option NAME --apply` makes them,
for the owner to run. No option is applied by this script's default run or by any test
outside a copy, and `adopted` is null. Nothing here submits, replaces or withdraws
anything at arXiv or Zenodo: the two options that need that say so and have no edit.

Usage: uv run python scripts/availability_owner_decision.py            # write both
       uv run python scripts/availability_owner_decision.py --check    # compare, write nothing
       uv run python scripts/availability_owner_decision.py --option cite_arxiv --diff
       uv run python scripts/availability_owner_decision.py --option day_of_source --diff
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from datetime import UTC, date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paper_versions  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RECORD = Path("tests/fixtures/repro/availability_owner_decision.json")
PAGE = Path("docs/AVAILABILITY-OWNER-DECISION.md")
DECISION = "D218"
# What the owner adopted, if anything: written only by
# scripts/availability_owner_execution.py --apply, which the owner runs (D227). Its
# `adopted` list is empty until then, and this record's `adopted` is null.
ADOPTION = Path("tests/fixtures/repro/availability_owner_adoption.json")
TEX = "paper/lacuna-v1.tex"
FILES = (
    "artifacts/availability.json",
    "artifacts/paper_versions.json",
    "paper/lacuna-v1.build.json",
    "CITATION.cff",
    ".zenodo.json",
    TEX,
    "paper/refs.bib",
    "README.md",
    "llms.txt",
)
MONTHS = (
    "January February March April May June July August September October November December"
).split()
LABEL = r"paper-v\d+\.\d+(?:-draft)?"
WORDS_DAY = r"\d{1,2} [A-Z][a-z]+ \d{4}"
DATE_LINE = re.compile(
    rf"(?m)^\\date\{{First version ({WORDS_DAY}); this version ({WORDS_DAY}) "
    rf"\(\\texttt\{{({LABEL})\}}\)\}}$"
)
NOTE_THIS = re.compile(rf"This version, ({LABEL}), is of ({WORDS_DAY})")
CFF_DAY = re.compile(r"(?m)^date-released: (\d{4}-\d{2}-\d{2})$")


def iso(words: str) -> str:
    """'30 November 2026' as 2026-11-30."""
    d, month, year = words.split()
    return date(int(year), MONTHS.index(month) + 1, int(d)).isoformat()


def in_words(day: str) -> str:
    """2026-11-30 as '30 November 2026'."""
    d = date.fromisoformat(day)
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def read(root: Path = ROOT) -> dict[str, str]:
    return {name: (root / name).read_text() for name in FILES}


def facts(texts: dict[str, str], tree_sources: dict[str, str | None]) -> dict:
    """What the files say. `tree_sources` are git's blob ids of the paper's sources in
    the tree (`paper_versions.tree_sources`), a hash of bytes and no call of git."""
    lookup = json.loads(texts["artifacts/availability.json"])
    tags = json.loads(texts["artifacts/paper_versions.json"])["tags"]
    build = json.loads(texts["paper/lacuna-v1.build.json"])
    meta = json.loads(texts[".zenodo.json"])
    part = lookup["arxiv"]

    records = []
    for ident in part["records"]:
        seen = part["confirmed"][ident]
        registered = part["searches"].get("datacite", {}).get("entries", {}).get(ident, {})
        records.append(
            {
                "identifier": ident,
                "versions": seen["versions"],
                "comment": seen["comments"],
                "labels_in_comment": sorted(set(re.findall(LABEL, seen["comments"] or ""))),
                "doi": registered.get("doi"),
                "doi_registered_utc": registered.get("registered"),
            }
        )

    concept = next(
        entry["datacite"]
        for entry in lookup["zenodo"].values()
        if entry["datacite"].get("has_version") and entry["datacite"]["title"] == meta["title"]
    )
    latest = concept["version"]
    latest_doi, latest_record = next(
        (doi, entry["datacite"])
        for doi, entry in lookup["zenodo"].items()
        if entry["datacite"].get("version") == latest and entry["datacite"].get("is_version_of")
    )

    (first, this, tex_label) = DATE_LINE.search(texts[TEX]).groups()
    (note_label, note_day) = NOTE_THIS.search(meta["notes"]).groups()
    epoch = build["source_date_epoch"]
    stamp = datetime.fromtimestamp(epoch, UTC)
    tagged = tags[latest]["sources"]
    return {
        "lookup_utc": lookup["checked_utc"],
        "arxiv": {
            "records": records,
            "title_asked": part["query_title"],
            "roads_that_answered": part["searched"],
            "arxiv_own_search_answered": part["search_complete"],
            "arxiv_own_search_records": part["searches"]["arxiv_api"].get("records"),
            "arxiv_own_search_error": part["searches"]["arxiv_api"].get("error"),
        },
        "tree": {
            "label": meta["version"],
            "label_in_citation_cff": re.search(r"(?m)^version: (\S+)$", texts["CITATION.cff"])[1],
            "label_in_paper_date_line": tex_label,
            "label_in_zenodo_notes": note_label,
        },
        "latest_deposited": {
            "label": latest,
            "doi": latest_doi,
            "issued": latest_record["issued"],
            "registered_utc": latest_record["registered"],
            "tag_commit": tags[latest]["commit"],
            "tree_sources_that_differ_from_the_tag": paper_versions.differing(tree_sources, tagged),
            "sources_compared": len(tree_sources.keys() | tagged.keys()),
        },
        "days": {
            "paper_date_line_first_version": iso(first),
            "paper_date_line_this_version": iso(this),
            "citation_cff_date_released": CFF_DAY.search(texts["CITATION.cff"])[1],
            "zenodo_publication_date": meta["publication_date"],
            "zenodo_notes_this_version": iso(note_day),
            "last_source_change_utc": stamp.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "last_source_change_day_utc": stamp.date().isoformat(),
            "last_source_change_epoch": epoch,
        },
        "names_an_arxiv_record_of_the_paper": {
            name: sorted(
                r["identifier"] for r in records if r["identifier"] in _own_arxiv(name, texts)
            )
            for name in ("CITATION.cff", ".zenodo.json", TEX, "README.md", "llms.txt")
        },
    }


def _own_arxiv(name: str, texts: dict[str, str]) -> str:
    """The text of a file in which an arXiv identifier would be the paper's own. The
    paper's bibliography is read with the source: a record cited there is named."""
    return texts[name] + (texts["paper/refs.bib"] if name == TEX else "")


def findings(f: dict) -> list[dict]:
    """Each question as true or false, from the facts alone."""
    days, tree, dep = f["days"], f["tree"], f["latest_deposited"]
    stated = {
        k: days[k]
        for k in (
            "paper_date_line_this_version",
            "citation_cff_date_released",
            "zenodo_publication_date",
            "zenodo_notes_this_version",
        )
    }
    labels = {r["identifier"]: r["labels_in_comment"] for r in f["arxiv"]["records"]}
    named = f["names_an_arxiv_record_of_the_paper"]
    one_day = len(set(stated.values())) == 1
    return [
        {
            "id": "arxiv_record_is_of_the_tree_s_text",
            "question": "Does a comment of an arXiv record name the tree's label?",
            "holds": any(tree["label"] in v for v in labels.values()),
            "read_from": "artifacts/availability.json arxiv.confirmed.*.comments; .zenodo.json",
            "values": {"tree": tree["label"], "arxiv_comment_names": labels},
        },
        {
            "id": "arxiv_record_is_of_the_latest_deposited_version",
            "question": "Does every arXiv record's comment name the latest deposited version?",
            "holds": bool(labels) and all(dep["label"] in v for v in labels.values()),
            "read_from": "artifacts/availability.json arxiv.confirmed, zenodo.*.datacite.version",
            "values": {"latest_deposited": dep["label"], "arxiv_comment_names": labels},
        },
        {
            "id": "tree_is_the_text_of_the_latest_deposited_tag",
            "question": "Are the tree's paper sources the bytes of the latest deposited tag?",
            "holds": not dep["tree_sources_that_differ_from_the_tag"],
            "read_from": "artifacts/paper_versions.json; the files under paper/",
            "values": {"differ": dep["tree_sources_that_differ_from_the_tag"]},
        },
        {
            "id": "citation_files_name_the_arxiv_record",
            "question": "Do CITATION.cff, .zenodo.json and the paper each name the record?",
            "holds": all(named[n] for n in ("CITATION.cff", ".zenodo.json", TEX)),
            "read_from": "CITATION.cff; .zenodo.json; paper/lacuna-v1.tex; paper/refs.bib",
            "values": {n: named[n] for n in ("CITATION.cff", ".zenodo.json", TEX)},
        },
        {
            "id": "readme_and_llms_name_the_arxiv_record",
            "question": "Do README.md and llms.txt each name the record?",
            "holds": all(named[n] for n in ("README.md", "llms.txt")),
            "read_from": "README.md; llms.txt",
            "values": {n: named[n] for n in ("README.md", "llms.txt")},
        },
        {
            "id": "one_label_on_every_surface",
            "question": "Do the four places that label this text give one label?",
            "holds": len(set(tree.values())) == 1,
            "read_from": ".zenodo.json version, notes; CITATION.cff version; the paper's \\date",
            "values": tree,
        },
        {
            "id": "one_day_on_every_surface",
            "question": "Do the four places that date this text give one day?",
            "holds": one_day,
            "read_from": "the paper's \\date; CITATION.cff date-released; .zenodo.json "
            "publication_date, notes",
            "values": stated,
        },
        {
            "id": "stated_day_is_the_day_of_the_last_source_change",
            "question": "Is that day the UTC day of the commit that last changed a source?",
            "holds": one_day
            and stated["zenodo_publication_date"] == days["last_source_change_day_utc"],
            "read_from": "paper/lacuna-v1.build.json source_date_epoch (D162)",
            "values": {
                "stated": sorted(set(stated.values())),
                "last_source_change_day_utc": days["last_source_change_day_utc"],
            },
        },
        {
            "id": "draft_carries_the_day_of_the_latest_deposited_version",
            "question": "Is the day on the draft the day DataCite gives the latest deposit?",
            "holds": one_day and stated["zenodo_publication_date"] in dep["issued"],
            "read_from": "artifacts/availability.json zenodo.*.datacite.issued",
            "values": {"stated": sorted(set(stated.values())), "issued": dep["issued"]},
        },
        {
            "id": "arxiv_s_own_title_search_answered",
            "question": "Did arXiv's own title search answer the lookup the file holds?",
            "holds": f["arxiv"]["arxiv_own_search_answered"],
            "read_from": "artifacts/availability.json arxiv.search_complete, searches.arxiv_api",
            "values": {
                "records": f["arxiv"]["arxiv_own_search_records"],
                "error": f["arxiv"]["arxiv_own_search_error"],
            },
        },
        {
            "id": "arxiv_s_own_search_gave_the_records_and_no_other",
            "question": "Are the records arXiv's search gave exactly the records the file reads?",
            "holds": f["arxiv"]["arxiv_own_search_records"]
            == [r["identifier"] for r in f["arxiv"]["records"]],
            "read_from": "artifacts/availability.json arxiv.records, searches.arxiv_api.records",
            "values": {"records": [r["identifier"] for r in f["arxiv"]["records"]]},
        },
    ]


# What a lookup by title cannot say, whichever road answers. Words, not measurements.
SEARCH_LIMITS = (
    "A search by title finds a record whose title begins with the phrase asked. A record "
    "of this paper under another title is found by none of the three roads, and none was "
    "looked for.",
    "The answer is of the lookup's moment. A record submitted after it is not in the file; "
    "`make availability-drift` asks again and writes nothing.",
    "DataCite holds a record only after arXiv registers its DOI, so DataCite alone never "
    "shows that there is none. `none found` is read from arXiv's own search only (D210).",
    "No file of a record was read: the label a record carries is its comment's, and that "
    "the PDF arXiv holds is the PDF of the tag was not checked.",
    "Who submitted a record is not in what was read.",
)


def options(f: dict, texts: dict[str, str], day: str | None = None) -> dict[str, dict]:
    """The owner's choices. An edit is (file, old, new); `old` occurs once in the file."""
    days, tree = f["days"], f["tree"]
    record = f["arxiv"]["records"][0] if f["arxiv"]["records"] else None
    out: dict[str, dict] = {
        "leave": {
            "question": "both",
            "what": "Change nothing. The citation files do not name the arXiv record and "
            "the draft keeps the day it has.",
            "needs_outside_the_tree": None,
            "edits": [],
            "then": [],
        }
    }
    if record:
        ident, v = record["identifier"], record["versions"][-1]["version"]
        labels = ", ".join(record["labels_in_comment"]) or "no paper label"
        named = f["names_an_arxiv_record_of_the_paper"]
        edits = []
        # A surface that already names the record has no edit: the option made is the
        # option with nothing left to do, and this script still runs (D227).
        if ident not in named["CITATION.cff"]:
            cff_anchor = re.search(
                r'(?m)^  - type: doi\n    value: \S+\n    description: "[^"\n]*"\n(?=license:)',
                texts["CITATION.cff"],
            )[0]
            cff_new = (
                f'{cff_anchor}  - type: other\n    value: "arXiv:{ident}"\n'
                f'    description: "The record on arXiv, version {v}, whose comment names '
                f'{labels}: an earlier text than {tree["label"]}."\n'
            )
            edits.append({"file": "CITATION.cff", "old": cff_anchor, "new": cff_new})
        if ident not in named[".zenodo.json"]:
            meta = json.loads(texts[".zenodo.json"])
            first_cite = next(r for r in meta["related_identifiers"] if r["relation"] == "cites")
            cite_old = json.dumps(first_cite, indent=2).replace("\n", "\n    ")
            related = {
                "relation": "isNewVersionOf",
                "identifier": f"arXiv:{ident}",
                "resource_type": "publication-preprint",
                "scheme": "arxiv",
            }
            cite_new = json.dumps(related, indent=2).replace("\n", "\n    ") + ",\n    " + cite_old
            edits.append({"file": ".zenodo.json", "old": cite_old, "new": cite_new})
        out["cite_arxiv"] = {
            "question": "arxiv",
            "what": (
                f"Name arXiv:{ident} in CITATION.cff and .zenodo.json as a record of "
                f"{labels}, an earlier text. The paper's source is not edited, so no build."
                if edits
                else f"CITATION.cff and .zenodo.json name arXiv:{ident}; nothing is left to edit."
            ),
            "needs_outside_the_tree": None,
            "edits": edits,
            "then": [
                "tests/test_availability.py and tests/test_zenodo_and_bib.py",
                "the comment of CITATION.cff's head, which says what each identifier is",
            ],
        }
        out["replace_on_arxiv"] = {
            "question": "arxiv",
            "what": f"Replace arXiv:{ident} with the tree's text once it is tagged and "
            "deposited, so that arXiv, Zenodo and the tree name one text.",
            "needs_outside_the_tree": "A replacement at arXiv by the owner. Not done by "
            "any script of this tree, and not done here.",
            "edits": [],
            "then": [
                "`make availability`: the record then has a second version",
                "the README's row `Paper on arXiv` names each version, or "
                "tests/test_availability.py fails",
                "this record made again",
            ],
        }
    target = day or days["last_source_change_day_utc"]
    old_words = in_words(days["paper_date_line_this_version"])
    new_words = in_words(target)
    label = tree["label"]
    out["day_of_source"] = {
        "question": "day",
        "what": f"Give the draft the day {target} on the four surfaces. By default it is "
        "the UTC day of the commit that last changed a source of the paper; `--day` "
        "gives another.",
        "needs_outside_the_tree": None,
        "day": target,
        # A surface that already carries the day has no edit (D227).
        "edits": [
            edit
            for edit in (
                {
                    "file": TEX,
                    "old": f"this version {old_words} (\\texttt{{{label}}})",
                    "new": f"this version {new_words} (\\texttt{{{label}}})",
                },
                {
                    "file": "CITATION.cff",
                    "old": f"date-released: {days['citation_cff_date_released']}\n",
                    "new": f"date-released: {target}\n",
                },
                {
                    "file": ".zenodo.json",
                    "old": f'"publication_date": "{days["zenodo_publication_date"]}"',
                    "new": f'"publication_date": "{target}"',
                },
                {
                    "file": ".zenodo.json",
                    "old": f"This version, {label}, is of "
                    f"{in_words(days['zenodo_notes_this_version'])}",
                    "new": f"This version, {label}, is of {new_words}",
                },
            )
            if edit["old"] != edit["new"]
        ],
        "then": [
            "`make paper` and the build record it writes: the date line is a source, so "
            "the PDF and `paper/lacuna-v1.build.json` change",
            "the epoch of that build is the time of the commit that makes this edit "
            "(D162): the day typed is the day of the last source change only if that "
            "commit is made on the day typed",
            "`make paper-check`; this record made again; the release holder made again",
        ],
    }
    out["day_at_the_tag"] = {
        "question": "day",
        "what": "Keep the day until the text is tagged; at the tag, run `day_of_source` "
        "with `--day` set to the day of the tagged commit, in that commit. Until then "
        "the draft's day is the latest deposited version's and not its own.",
        "needs_outside_the_tree": "The tag and the deposit, which are the owner's.",
        "edits": [],
        "then": ["at the tag: `--option day_of_source --day <the day of the tag> --apply`"],
    }
    return out


def apply(option: dict, texts: dict[str, str]) -> dict[str, str]:
    """`texts` with the option's edits made. An `old` that is not there once is an error."""
    out = dict(texts)
    for edit in option["edits"]:
        n = out[edit["file"]].count(edit["old"])
        if n != 1:
            raise SystemExit(f"{edit['file']}: the text to replace occurs {n} times, not once")
        out[edit["file"]] = out[edit["file"]].replace(edit["old"], edit["new"])
    return out


def adoption(root: Path = ROOT) -> dict:
    """What the owner adopted: the file `--apply` of the execution script writes."""
    return json.loads((root / ADOPTION).read_text())


def collect(root: Path = ROOT) -> dict:
    texts = read(root)
    f = facts(texts, paper_versions.tree_sources(root))
    return {
        "about": (
            "Written by scripts/availability_owner_decision.py from committed files, with "
            "no network and no git. Facts are what those files say; a finding is a "
            "question answered true or false from the facts; an option is a list of exact "
            "edits. Post hoc. No option is adopted and none is applied in the tree."
        ),
        "decision": DECISION,
        "adopted": (taken := adoption(root))["adopted"] or None,
        "decided_by": taken["decided_by"],
        **({"adoption": taken} if taken["adopted"] else {}),
        "default": "leave",
        "facts": f,
        "findings": findings(f),
        "search_limits": list(SEARCH_LIMITS),
        "options": (choices := options(f, texts)),
        "options_in_order": list(choices),
    }


def _yes(flag: bool) -> str:
    return "yes" if flag else "no"


def _cell(value: object) -> str:
    text = json.dumps(value, sort_keys=True) if not isinstance(value, str) else value
    return text.replace("|", "\\|")


def page(rec: dict) -> str:
    f = rec["facts"]
    days, dep, tree, ax = f["days"], f["latest_deposited"], f["tree"], f["arxiv"]
    by_id = {x["id"]: x for x in rec["findings"]}
    out = [
        "# The arXiv record, the citation files and the day on the draft: what the files "
        "say, and the owner's choices",
        "",
        f"Written by `scripts/availability_owner_decision.py` from `{RECORD}`; not edited "
        "by hand (`tests/test_availability_owner_decision.py` builds it again). Post hoc "
        f"({rec['decision']}). Read from committed files only, with no network: the "
        f"registries' answers are those of the lookup of {f['lookup_utc']} in "
        "`artifacts/availability.json`. "
        + (
            "**Adopted in the tree**: "
            + ", ".join(f"`{x}`" for x in rec["adopted"])
            + f", by {rec['decided_by'] or 'no one named'}"
            + f" ({rec['adoption']['decision'] or 'no decision entry named'}); the record "
            f"of it is `{ADOPTION}`, and an option made has no edit left below. "
            if rec["adopted"]
            else "**No option is adopted**: `adopted` is `null`, the "
            f"default is `{rec['default']}`, and no edit below is made in the tree. "
        )
        + "Nothing was submitted, replaced or withdrawn at arXiv or Zenodo.",
        "",
        "## 1. Three texts and what names each",
        "",
        "| text | label | where it is | day it carries |",
        "| --- | --- | --- | --- |",
    ]
    for r in ax["records"]:
        versions = ", ".join(f"`{v['version']}` {v['submitted_utc']}" for v in r["versions"])
        labels = ", ".join(f"`{x}`" for x in r["labels_in_comment"]) or "none"
        out.append(
            f"| the record on arXiv | {labels} (its comment's) | `arXiv:{r['identifier']}`, "
            f"`{r['doi']}` registered {r['doi_registered_utc']} | submitted: {versions} |"
        )
    out += [
        f"| the latest deposited version | `{dep['label']}` (DataCite's) | `{dep['doi']}`; "
        f"tag `{dep['label']}` at `{dep['tag_commit'][:7]}` | issued "
        f"{', '.join(dep['issued'])}; registered {dep['registered_utc']} |",
        f"| this tree | `{tree['label']}` | `{TEX}`; no tag, no DOI | stated "
        f"{days['zenodo_publication_date']}; last source change "
        f"{days['last_source_change_utc']} |",
        "",
        f"Of the {dep['sources_compared']} files the build of the paper reads, the tree "
        f"and the tag `{dep['label']}` differ in "
        f"{len(dep['tree_sources_that_differ_from_the_tag'])}: "
        + ", ".join(f"`{x}`" for x in dep["tree_sources_that_differ_from_the_tag"])
        + ". The comparison is of git's blob ids in `artifacts/paper_versions.json` with "
        "the bytes in the tree. That the file arXiv holds is the PDF of the tag was not "
        "read: the label is the comment's.",
        "",
        "## 2. Findings",
        "",
        "Each is a question the script answers from the files. None is a judgement.",
        "",
        "| finding | question | answer | values | read from |",
        "| --- | --- | --- | --- | --- |",
    ]
    for x in rec["findings"]:
        out.append(
            f"| `{x['id']}` | {x['question']} | {_yes(x['holds'])} | "
            f"`{_cell(x['values'])}` | {_cell(x['read_from'])} |"
        )
    out += [
        "",
        "Read together:",
        "",
        f"- **The record on arXiv is not of this text.** Its comment names "
        f"`{dep['label']}`; the tree is `{tree['label']}`. A reader who follows the arXiv "
        "identifier reads an earlier text than the one in this tree. `CITATION.cff`, "
        "`.zenodo.json` and the paper each name the record: "
        f"{_yes(by_id['citation_files_name_the_arxiv_record']['holds'])}. `README.md` and "
        f"`llms.txt` each name it: {_yes(by_id['readme_and_llms_name_the_arxiv_record']['holds'])}"
        ".",
        f"- **The day.** The four surfaces agree with each other: "
        f"{_yes(by_id['one_day_on_every_surface']['holds'])}. The day they give is the "
        "day of the last change to a source of the paper: "
        f"{_yes(by_id['stated_day_is_the_day_of_the_last_source_change']['holds'])} "
        f"(stated {days['zenodo_publication_date']}, last change "
        f"{days['last_source_change_day_utc']} UTC). It is the day DataCite gives the "
        f"latest deposited version: "
        f"{_yes(by_id['draft_carries_the_day_of_the_latest_deposited_version']['holds'])}. "
        "Where the first is yes and the second no, the files are consistent and say "
        "something that is not so of this text.",
        "- **The search.** arXiv's own title search answered the lookup: "
        f"{_yes(ax['arxiv_own_search_answered'])}; roads that answered: "
        + ", ".join(f"`{x}`" for x in ax["roads_that_answered"])
        + ". Its records are the file's and no other: "
        f"{_yes(by_id['arxiv_s_own_search_gave_the_records_and_no_other']['holds'])}.",
        "",
        "## 3. What a lookup by title does not say",
        "",
    ]
    out += [f"- {line}" for line in rec["search_limits"]]
    out += [
        "",
        "## 4. The choices, as commands",
        "",
        "Two questions, each the owner's: whether the citation files name the arXiv "
        "record, and which day a draft carries. An option with edits can be seen with "
        "`--diff` and made with `--apply`; "
        "`tests/test_availability_owner_decision.py` makes each on a copy and holds the "
        "copy to the checks named.",
        "",
        "| option | question | what it does | edits | needs outside the tree |",
        "| --- | --- | --- | --- | --- |",
    ]
    in_order = [(name, rec["options"][name]) for name in rec["options_in_order"]]
    for name, o in in_order:
        files = ", ".join(f"`{x}`" for x in dict.fromkeys(e["file"] for e in o["edits"])) or "none"
        out.append(
            f"| `{name}` | {o['question']} | {o['what']} | {files} | "
            f"{o['needs_outside_the_tree'] or 'nothing'} |"
        )
    out.append("")
    for name, o in in_order:
        if not o["edits"] and not o["then"]:
            continue
        out += [f"### `{name}`", ""]
        if o["edits"]:
            out += [
                "```",
                f"uv run python scripts/availability_owner_decision.py --option {name} --diff",
                f"uv run python scripts/availability_owner_decision.py --option {name} --apply",
                "```",
                "",
            ]
        out += ["After it:", ""] + [f"- {line}" for line in o["then"]] + [""]
    out += [
        "## 5. What is settled and what is not",
        "",
        "- Settled by this record: which text each identifier names, by the labels the "
        "registries give; that the four dated surfaces agree; whether their day is the "
        "source's; which roads answered the lookup.",
        "- Not settled, and the owner's: whether `CITATION.cff` and `.zenodo.json` name "
        "the arXiv record; whether the record is replaced; the day on the draft. The "
        "label `paper-v2.3-draft` is not in question here (D134).",
        "- Not read: any file a registry holds; who submitted the arXiv record; a record "
        "under another title.",
        "- Each option with edits as a plan, with its patch, the hash of every file before "
        "and after, how it is taken back and which commands reach which service: "
        "`docs/AVAILABILITY-OWNER-EXECUTION.md` (D227).",
        "",
    ]
    return "\n".join(out)


def check(root: Path = ROOT) -> list[str]:
    problems = []
    recorded = json.loads((root / RECORD).read_text())
    now = collect(root)
    if recorded != now:
        keys = sorted(k for k in now.keys() | recorded.keys() if now.get(k) != recorded.get(k))
        problems.append(f"{RECORD} is not what the files give (in {keys}): run without --check")
    if (root / PAGE).read_text() != page(recorded):
        problems.append(f"{PAGE} is not the page of {RECORD}: run without --check")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 on a difference")
    ap.add_argument("--option", help="an option of the record, for --diff or --apply")
    ap.add_argument("--day", help="YYYY-MM-DD for the option day_of_source")
    ap.add_argument("--diff", action="store_true", help="print the option's edits as a diff")
    ap.add_argument("--apply", action="store_true", help="make the option's edits in the tree")
    args = ap.parse_args(argv)
    if args.check:
        problems = check()
        for p in problems:
            print(p, file=sys.stderr)
        if not problems:
            print(f"{RECORD} and {PAGE} are what the files give")
        return 1 if problems else 0
    if args.option:
        if args.diff == args.apply:
            ap.error("--option takes one of --diff and --apply")
        if args.day:
            date.fromisoformat(args.day)
        texts = read()
        f = facts(texts, paper_versions.tree_sources())
        choices = options(f, texts, args.day)
        if args.option not in choices:
            ap.error(f"no option {args.option}: {', '.join(choices)}")
        option = choices[args.option]
        after = apply(option, texts)
        changed = [n for n in FILES if after[n] != texts[n]]
        if not changed:
            print(f"{args.option} has no edit: {option['what']}")
        for name in changed:
            if args.apply:
                (ROOT / name).write_text(after[name])
                print(f"edited {name}")
            else:
                sys.stdout.writelines(
                    difflib.unified_diff(
                        texts[name].splitlines(keepends=True),
                        after[name].splitlines(keepends=True),
                        f"a/{name}",
                        f"b/{name}",
                    )
                )
        for line in option["then"]:
            print(f"then: {line}", file=sys.stderr)
        return 0
    rec = collect()
    (ROOT / RECORD).write_text(json.dumps(rec, sort_keys=True, separators=(",", ":")) + "\n")
    (ROOT / PAGE).write_text(page(rec))
    print(f"wrote {RECORD} and {PAGE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
