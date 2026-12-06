#!/usr/bin/env python3
"""D218's options as plans that can be run and taken back: the patch of each, the hash of
every file before and after it, what else in the tree moves with it, how it is undone at
each stage, and which commands reach which service (D227).

D218 (`scripts/availability_owner_decision.py`) lays the arXiv record, the citation files
and the day on the draft before the owner as options, each a list of edits. This script
adds what an owner who takes one needs and D218 did not give:

  a plan       one option or two, with the SHA-256 and git blob id of each file it edits,
               before and after, and its patch (tests/fixtures/repro/
               availability_owner_patches/NAME.patch, which `git apply` takes)
  --apply      makes the plan's edits if the files are the ones the record was made from,
               and writes what was made, by whom and under which decision entry into
               tests/fixtures/repro/availability_owner_adoption.json
  --revert     takes them back from that file alone, and writes nothing unless every byte
               returns to the hash recorded before
  checks       questions of version and checksum consistency, answered for the tree and
               for the tree after each plan
  consequences what a plan moves, found by reading the tree: the records that carry a hash
               of an edited file, the tests and scripts that name it, the release archives
               that pack it, the files of the dataset, D218's findings
  actions      each command by the service it reaches. A plan needs none outside the tree;
               the ones that reach GitHub alone are listed exactly; none is needed at
               Hugging Face; no command of this tree sends anything to Zenodo or arXiv.

It reads committed files only: no network, no git and no process. Of the two files a
release holder writes again (`HOLDER_RECORDS`) it takes two facts and no other, through
`holder_facts` alone: the name of GitHub's default branch and the dataset's listing. No
time, commit id or hash of either file is in the record or the page, so making a holder
leaves both as they were (D239). Nothing is adopted by
it: `--apply` is the owner's to run, the adoption file is empty in the tree, and no plan
is applied by the default run or by a test outside a copy. Nothing here submits, replaces
or withdraws anything at arXiv or Zenodo, and no plan has a step that does.

Usage: uv run python scripts/availability_owner_execution.py            # write the record,
                                                                        # the page, the patches
       uv run python scripts/availability_owner_execution.py --check    # compare, write nothing
       uv run python scripts/availability_owner_execution.py --status
       uv run python scripts/availability_owner_execution.py --plan cite_arxiv --diff
       uv run python scripts/availability_owner_execution.py --plan cite_arxiv --apply \\
           --decided-by NAME --decision D000
       uv run python scripts/availability_owner_execution.py --revert
"""

from __future__ import annotations

import argparse
import ast
import difflib
import hashlib
import json
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import availability_owner_decision as aod  # noqa: E402
import evidence_growth_policy as egp  # noqa: E402
import paper_versions  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RECORD = Path("tests/fixtures/repro/availability_owner_execution.json")
REHEARSAL = Path("tests/fixtures/repro/availability_owner_rehearsal.json")
PAGE = Path("docs/AVAILABILITY-OWNER-EXECUTION.md")
PATCHES = Path("tests/fixtures/repro/availability_owner_patches")
ADOPTION = aod.ADOPTION
DECISION = "D227"
DECISIONS = "docs/DECISIONS.md"
TEX = aod.TEX
BUILD = "paper/lacuna-v1.build.json"
# A plan is options of D218 in the order their edits are made. The two questions are
# apart, so the third plan is the two answers together.
PLANS = {
    "cite_arxiv": ("cite_arxiv",),
    "day_of_source": ("day_of_source",),
    "cite_arxiv_and_day_of_source": ("cite_arxiv", "day_of_source"),
}
EMPTY_ADOPTION = {
    "about": (
        "What the owner adopted of D218's options. Written only by "
        "`scripts/availability_owner_execution.py --plan NAME --apply`, which the owner "
        "runs, and emptied by its `--revert` (D227). Empty: no option is adopted and no "
        "edit is made."
    ),
    "adopted": [],
    "day": None,
    "decided_by": None,
    "decision": None,
    "edits": [],
    "files": {},
    "plan": None,
}
# Where a committed record that carries a hash of a file is looked for.
RECORD_FOLDERS = ("artifacts", "paper", "tests/fixtures")
DATASET_SCRIPTS = (
    "scripts/build_dataset.py",
    "scripts/validate_dataset.py",
    "scripts/publish_dataset.py",
)
OWN = (
    "availability_owner_execution",
    "availability_owner_adoption",
    "availability_owner_rehearsal",
)


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def blob(text: str) -> str:
    return paper_versions.blob_id(text.encode())


def dump(value: object) -> str:
    return json.dumps(value, separators=(",", ":")) + "\n"


def record_text(value: object) -> str:
    """The record's lossless compressed representation (D306)."""
    return egp.dumps_compressed(value)


def load_record(path: Path) -> dict:
    text = path.read_text()
    value = json.loads(text)
    if isinstance(value, dict) and value.get("schema") in egp.COMPRESSED_SCHEMAS:
        return egp.load_compressed_json(text, str(path))
    return value


def adoption(root: Path = ROOT) -> dict:
    return json.loads((root / ADOPTION).read_text())


# --- a plan: its edits, its hashes, its patch --------------------------------------


def plan_edits(name: str, texts: dict[str, str], root: Path, day: str | None = None) -> list[dict]:
    """The edits of the plan's options, each option's computed on the tree as it stands.
    The options of a plan edit apart from each other (a test makes them in both orders)."""
    choices = aod.options(aod.facts(texts, paper_versions.tree_sources(root)), texts, day)
    return [{"option": o, **e} for o in PLANS[name] if o in choices for e in choices[o]["edits"]]


def patch(before: dict[str, str], after: dict[str, str]) -> str:
    """The change as one patch that `git apply` takes, files in name order."""
    out = []
    for name in sorted(n for n in before if before[n] != after[n]):
        out.append(f"diff --git a/{name} b/{name}\n")
        out += difflib.unified_diff(
            before[name].splitlines(keepends=True),
            after[name].splitlines(keepends=True),
            f"a/{name}",
            f"b/{name}",
        )
    return "".join(out)


def reverse(edits: list[dict], texts: dict[str, str]) -> dict[str, str]:
    """`texts` with the edits taken back, last first. A `new` not there once is an error."""
    out = dict(texts)
    for edit in reversed(edits):
        n = out[edit["file"]].count(edit["new"])
        if n != 1:
            raise SystemExit(f"{edit['file']}: the text to take back occurs {n} times, not once")
        out[edit["file"]] = out[edit["file"]].replace(edit["new"], edit["old"])
    return out


def plan(name: str, texts: dict[str, str], root: Path, day: str | None = None) -> dict:
    edits = plan_edits(name, texts, root, day)
    after = aod.apply({"edits": edits}, texts)
    changed = sorted(n for n in texts if texts[n] != after[n])
    text = patch(texts, after)
    lines = [x for x in text.splitlines() if not x.startswith(("+++", "---"))]
    options = list(dict.fromkeys(e["option"] for e in edits))
    return {
        "options": list(PLANS[name]),
        "options_with_an_edit": options,
        "day": day or aod_day(texts, root) if "day_of_source" in options else None,
        "edits": edits,
        "files": {
            n: {
                "before_sha256": sha256(texts[n]),
                "after_sha256": sha256(after[n]),
                "before_git_blob": blob(texts[n]),
                "after_git_blob": blob(after[n]),
            }
            for n in changed
        },
        "patch": str(PATCHES / f"{name}.patch") if changed else None,
        "patch_sha256": sha256(text) if changed else None,
        "lines_added": sum(x.startswith("+") for x in lines),
        "lines_removed": sum(x.startswith("-") for x in lines),
        "taking_it_back_gives_the_bytes_before": reverse(edits, after) == texts,
    }


def aod_day(texts: dict[str, str], root: Path) -> str:
    f = aod.facts(texts, paper_versions.tree_sources(root))
    return f["days"]["last_source_change_day_utc"]


# --- checks of version and checksum consistency -----------------------------------

CFF_ID = re.compile(
    r'(?m)^  - type: (\S+)\n    value: "?([^"\n]+?)"?\n    description: "([^"\n]*)"$'
)


def checks(texts: dict[str, str], root: Path) -> list[dict]:
    """Questions answered true or false from the files. `required` is true for one that
    a plan may not turn to false; the others say what a plan moves."""
    out = []
    try:
        json.loads(texts[".zenodo.json"])
    except ValueError:
        # Nothing else can be read of a citation file that does not parse.
        return [
            {
                "id": "citation_files_parse",
                "question": "Is .zenodo.json a JSON object?",
                "holds": False,
                "required": True,
                "values": {"zenodo_json_parses": False},
                "read_from": ".zenodo.json",
            }
        ]
    f = aod.facts(texts, paper_versions.tree_sources(root))
    found = {x["id"]: x for x in aod.findings(f)}
    lookup = json.loads(texts["artifacts/availability.json"])
    cff = texts["CITATION.cff"]

    def add(ident: str, question: str, holds: bool, values: object, read: str, required=True):
        out.append(
            {
                "id": ident,
                "question": question,
                "holds": bool(holds),
                "required": required,
                "values": values,
                "read_from": read,
            }
        )

    meta = json.loads(texts[".zenodo.json"])
    parses = isinstance(meta, dict) and isinstance(meta.get("related_identifiers"), list)
    keys = ("cff-version", "version", "date-released", "doi", "identifiers")
    missing = [k for k in keys if not re.search(rf"(?m)^{k}:", cff)]
    add(
        "citation_files_parse",
        "Is .zenodo.json a JSON object with its identifiers, and has CITATION.cff its keys?",
        parses and not missing,
        {"zenodo_json_parses": parses, "citation_cff_keys_missing": missing},
        ".zenodo.json; CITATION.cff",
    )
    for key in ("one_label_on_every_surface", "one_day_on_every_surface"):
        x = found[key]
        add(key, x["question"], x["holds"], x["values"], x["read_from"])

    tree, latest = f["tree"]["label"], f["latest_deposited"]["label"]
    a, b = (int(n) for n in re.fullmatch(r"paper-v(\d+)\.(\d+)", latest).groups())
    add(
        "tree_label_is_the_draft_after_the_latest_deposited_version",
        "Is the tree's label the latest deposited label's next minor version, as a draft?",
        tree == f"paper-v{a}.{b + 1}-draft",
        {"tree": tree, "latest_deposited": latest},
        ".zenodo.json version; artifacts/availability.json zenodo.*.datacite.version",
    )
    stated = sorted(set(found["one_day_on_every_surface"]["values"].values()))
    issued = f["latest_deposited"]["issued"]
    add(
        "stated_day_is_not_before_the_latest_deposited_version_s",
        "Is every day the draft is given on or after the day DataCite gives the latest deposit?",
        all(s >= max(issued) for s in stated),
        {"stated": stated, "issued": issued},
        "the four dated surfaces; artifacts/availability.json zenodo.*.datacite.issued",
    )

    ids = CFF_ID.findall(cff)
    head = re.search(r"(?m)^doi: (\S+)$", cff)
    dois = sorted({v for kind, v, _ in ids if kind == "doi"} | ({head[1]} if head else set()))
    unknown = [d for d in dois if d not in lookup["zenodo"]]
    mislabelled = []
    for kind, value, said in ids:
        entry = lookup["zenodo"].get(value, {}).get("datacite", {})
        if kind == "doi" and entry.get("is_version_of") and entry.get("version") not in said:
            mislabelled.append(value)
    add(
        "every_doi_of_citation_cff_is_in_the_lookup_under_the_label_given",
        "Is each DOI in CITATION.cff one the lookup resolved, a version's under DataCite's label?",
        bool(dois) and not unknown and not mislabelled,
        {"dois": dois, "not_in_the_lookup": unknown, "label_not_datacite_s": mislabelled},
        "CITATION.cff doi, identifiers; artifacts/availability.json zenodo",
    )

    records = {r["identifier"]: r for r in f["arxiv"]["records"]}
    in_cff = {v.removeprefix("arXiv:"): said for kind, v, said in ids if v.startswith("arXiv:")}
    in_meta = sorted(
        r["identifier"].removeprefix("arXiv:")
        for r in meta.get("related_identifiers", [])
        if r.get("scheme") == "arxiv" and r.get("relation") != "cites"
    )
    wrong = []
    for ident, said in in_cff.items():
        record = records.get(ident)
        if record is None:
            wrong.append(f"{ident}: not a record of the lookup")
            continue
        version = record["versions"][-1]["version"]
        if f"version {version}," not in said:
            wrong.append(f"{ident}: the lookup's last version is {version}")
        if not all(label in said for label in record["labels_in_comment"]):
            wrong.append(f"{ident}: the comment names {record['labels_in_comment']}")
        if tree not in said:
            wrong.append(f"{ident}: not said to be another text than {tree}")
    wrong += [f"{i}: not a record of the lookup" for i in in_meta if i not in records]
    add(
        "arxiv_records_named_are_the_lookup_s_with_its_version_and_label",
        "Is each arXiv record the citation files give as the paper's a record of the lookup, "
        "in CITATION.cff with the lookup's last version and the label of its comment?",
        not wrong,
        {"citation_cff": sorted(in_cff), "zenodo_json": in_meta, "wrong": wrong},
        "CITATION.cff identifiers; .zenodo.json related_identifiers; "
        "artifacts/availability.json arxiv.confirmed",
    )
    add(
        "citation_cff_and_zenodo_json_name_the_same_arxiv_records",
        "Do CITATION.cff and .zenodo.json give the same arXiv records as the paper's?",
        sorted(in_cff) == in_meta,
        {"citation_cff": sorted(in_cff), "zenodo_json": in_meta},
        "CITATION.cff identifiers; .zenodo.json related_identifiers",
    )

    build = json.loads(texts[BUILD])
    differ = []
    for name, recorded in sorted(build["sources"].items()):
        path = f"paper/{name}"
        data = texts[path].encode() if path in texts else (root / path).read_bytes()
        if hashlib.sha256(data).hexdigest() != recorded:
            differ.append(name)
    add(
        "build_record_holds_the_hash_of_every_source_of_the_paper",
        "Has each source of the paper the SHA-256 the record of the last build holds?",
        not differ,
        {"differ": differ},
        f"{BUILD} sources; the files under paper/",
        required=False,
    )
    x = found["stated_day_is_the_day_of_the_last_source_change"]
    add(x["id"], x["question"], x["holds"], x["values"], x["read_from"], required=False)
    return out


def adoption_problems(
    texts: dict[str, str], taken: dict, decisions: str, root: Path = ROOT
) -> list[str]:
    """What the adoption file says against what the citation files say. An arXiv record
    in a citation file is an option made: it is there with the owner's name and a
    decision entry, or it is not there."""
    f_names = set()
    for name in ("CITATION.cff", ".zenodo.json"):
        f_names |= set(re.findall(r"arXiv:(\d{4}\.\d{4,5})", _own(name, texts)))
    lookup = json.loads(texts["artifacts/availability.json"])
    named = sorted(f_names & set(lookup["arxiv"]["records"]))
    adopted = taken["adopted"]
    problems = []
    if named and "cite_arxiv" not in adopted:
        problems.append(
            f"a citation file names arXiv:{named[0]} and {ADOPTION} does not say "
            "cite_arxiv was adopted: --apply writes it, with --decided-by and --decision"
        )
    if "cite_arxiv" in adopted and not named:
        problems.append(f"{ADOPTION} says cite_arxiv was adopted and no citation file names it")
    if "day_of_source" in adopted:
        f = aod.facts(texts, paper_versions.tree_sources(root))
        days = {v for k, v in f["days"].items() if not k.startswith(("last_", "paper_date_line_f"))}
        if days != {taken["day"]}:
            problems.append(
                f"{ADOPTION} says the day {taken['day']} was adopted; the surfaces give "
                f"{sorted(days)}"
            )
    if set(adopted) - {o for options in PLANS.values() for o in options}:
        problems.append(f"{ADOPTION} names an option no plan has: {adopted}")
    if adopted:
        if not (isinstance(taken["decided_by"], str) and taken["decided_by"].strip()):
            problems.append(
                f"{ADOPTION}: an option is made and no one is named as having decided it: "
                "--revert, or --apply again with --decided-by and --decision"
            )
        entry = taken["decision"]
        if not (isinstance(entry, str) and re.fullmatch(r"D\d+", entry)):
            problems.append(f"{ADOPTION}: an option is made under no decision entry")
        elif f"\n**{entry}. " not in decisions:
            problems.append(f"{ADOPTION} names {entry}, and {DECISIONS} has no such entry")
    elif any(taken[k] for k in ("day", "decided_by", "decision", "edits", "files", "plan")):
        problems.append(f"{ADOPTION} adopts nothing and is not empty")
    return problems


def _own(name: str, texts: dict[str, str]) -> str:
    """A citation file without the works the paper cites, whose arXiv ids are not its own."""
    if name != ".zenodo.json":
        return texts[name]
    try:
        meta = json.loads(texts[name])
    except ValueError:
        return texts[name]
    kept = [r for r in meta.get("related_identifiers", []) if r.get("relation") != "cites"]
    return json.dumps({**meta, "related_identifiers": kept})


# --- what a plan moves, read from the tree ----------------------------------------


def _carriers(root: Path, hashes: dict[str, list[str]]) -> dict[str, list[str]]:
    """The JSON records under RECORD_FOLDERS that hold a hash of a file, by file."""
    out: dict[str, set[str]] = {name: set() for name in hashes}
    for folder in RECORD_FOLDERS:
        for path in sorted((root / folder).rglob("*.json")):
            if path.name.startswith(OWN) or "/runs/" in path.as_posix():
                continue
            data = path.read_text(errors="replace")
            for name, values in hashes.items():
                if any(v in data for v in values):
                    out[name].add(path.relative_to(root).as_posix())
    return {name: sorted(v) for name, v in out.items()}


def _namers(root: Path, folder: str, names: list[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {name: [] for name in names}
    for path in sorted((root / folder).glob("*.py")):
        text = path.read_text()
        for name in names:
            if name in text or (name == TEX and "lacuna-v1.tex" in text):
                out[name].append(f"{folder}/{path.name}")
    return out


def consequences(p: dict, texts: dict[str, str], root: Path) -> dict:
    files = sorted(p["files"])
    after = aod.apply({"edits": p["edits"]}, texts)
    build = json.loads(texts[BUILD])
    bundle = (root / "scripts/release_bundle.py").read_text()
    common = ast.literal_eval(re.search(r"(?m)^COMMON = (\(.*\))$", bundle)[1])
    listing = holder_facts(root)["dataset_listing"]
    edited = sorted({e[k] for e in p["edits"] for k in ("old", "new")})
    scripts = {name: (root / name).read_text() for name in DATASET_SCRIPTS}
    carried = [name for name, text in scripts.items() if any(t in text for t in edited)]
    naming = [name for name, text in scripts.items() if any(t in text for t in files)]
    now = {x["id"]: x["holds"] for x in aod.findings(aod.facts(texts, _tree(root)))}
    then = {x["id"]: x["holds"] for x in aod.findings(aod.facts(after, _tree(root)))}
    before_checks = {x["id"]: x["holds"] for x in checks(texts, root)}
    after_checks = checks(after, root)
    return {
        "paper_sources_edited": [
            n.removeprefix("paper/") for n in files if n.removeprefix("paper/") in build["sources"]
        ],
        "records_that_carry_a_hash_of_an_edited_file": _carriers(
            root,
            {n: [p["files"][n]["before_sha256"], p["files"][n]["before_git_blob"]] for n in files},
        ),
        "tests_that_name_an_edited_file": _namers(root, "tests", files),
        "scripts_that_name_an_edited_file": _namers(root, "scripts", files),
        "edited_files_every_release_archive_packs": [n for n in files if n in common],
        "edited_files_in_the_dataset_listing": sorted(set(files) & set(listing)),
        "dataset_scripts_that_carry_an_edited_text": carried,
        "dataset_scripts_that_name_an_edited_file": naming,
        "d218_findings_that_move": {
            k: {"before": now[k], "after": then[k]} for k in now if now[k] != then[k]
        },
        "checks_after": after_checks,
        "checks_that_move": {
            x["id"]: {"before": before_checks[x["id"]], "after": x["holds"]}
            for x in after_checks
            if before_checks[x["id"]] != x["holds"]
        },
        "every_required_check_holds_after": all(x["holds"] for x in after_checks if x["required"]),
    }


# The two files a release holder writes again (scripts/release_holder.py, D148). A holder
# may change these and nothing else, so whatever this record takes from them must be the
# same at every holder of the same tree. `holder_facts` is the one place they are read,
# and what it returns is all that is taken: a name and a list of file names. The time a
# rehearsal read GitHub is not taken; it is in the rehearsal, at `github.checked_utc`.
HOLDER_DIR = Path("artifacts/release")
HOLDER_RECORDS = ("manifest.json", "rehearsal.json")


def holder_facts(root: Path = ROOT) -> dict:
    manifest, rehearsal = (json.loads((root / HOLDER_DIR / n).read_text()) for n in HOLDER_RECORDS)
    return {
        "github_default_branch": rehearsal["github"]["default_branch"],
        "dataset_listing": sorted(manifest["dataset"]["listing"]),
    }


def _tree(root: Path) -> dict[str, str | None]:
    return paper_versions.tree_sources(root)


# --- the actions, by the service each reaches --------------------------------------

SCRIPT = "uv run python scripts/availability_owner_execution.py"


def actions(root: Path) -> dict:
    default = holder_facts(root)["github_default_branch"]
    on_push = sorted(
        p.name
        for p in (root / ".github/workflows").glob("*.yml")
        if re.search(r"(?m)^on:\n(?:  .*\n)*?  push:", p.read_text())
    )
    listed = [
        {
            "id": "see",
            "reaches": ["tree"],
            "writes": False,
            "commands": [
                f"{SCRIPT} --status",
                f"{SCRIPT} --plan <plan> --diff",
                f"git apply --check {PATCHES}/<plan>.patch",
            ],
            "what": "The state of the tree against the record, and a plan's patch. Reads files.",
        },
        {
            "id": "apply",
            "reaches": ["tree"],
            "writes": True,
            "commands": [f"{SCRIPT} --plan <plan> --apply --decided-by <name> --decision <D000>"],
            "what": "Makes the plan's edits and writes the adoption file. Refuses if a file "
            "is not the one this record was made from. The decision entry is the owner's "
            "to write; without one a test fails.",
        },
        {
            "id": "take_back",
            "reaches": ["tree"],
            "writes": True,
            "commands": [f"{SCRIPT} --revert"],
            "what": "Takes the edits back from the adoption file and empties it. Refuses "
            "unless every byte returns to the hash recorded before.",
        },
        {
            "id": "records_again",
            "reaches": ["tree"],
            "writes": True,
            "commands": ["make availability-owner-decision", "make availability-owner-execution"],
            "what": "The two records and their pages made again from the edited files. No network.",
        },
        {
            "id": "paper_again",
            "reaches": ["tree"],
            "writes": True,
            "commands": [
                "git commit -m <message> -- paper/lacuna-v1.tex CITATION.cff .zenodo.json "
                f"{ADOPTION}",
                "make paper",
                "make paper-check",
            ],
            "what": "Only for a plan that edits a source of the paper. The commit comes "
            "first: the build takes its epoch from the commit that last changed a source "
            "(D162), and a build before the commit records the epoch of the commit before. "
            "`make paper` reads the TeX bundle from the machine's cache, or fetches it.",
        },
        {
            "id": "focused_tests",
            "reaches": ["tree"],
            "writes": False,
            "commands": [
                "uv run pytest -q tests/test_availability.py tests/test_zenodo_and_bib.py "
                "tests/test_paper_versions.py tests/test_availability_owner_decision.py "
                "tests/test_availability_owner_execution.py"
            ],
            "what": "The tests that hold the citation files, short of `make validate`.",
        },
        {
            "id": "push_a_branch",
            "reaches": ["tree", "github"],
            "writes": True,
            "commands": [
                "git switch -c <branch>",
                "git commit -m <message> -- <the files the plan and the records changed>",
                "git push origin <branch>",
            ],
            "what": f"A branch other than `{default}`, the default branch at the last "
            "rehearsal. GitHub stores the commits and runs the workflows that start on a "
            f"push ({', '.join(on_push) or 'none'}). No tag, no release, nothing merged.",
        },
    ]
    not_listed = [
        {
            "id": "merge_to_the_default_branch",
            "reaches": ["github"],
            "why_not": f"`{default}` is what a reader of the repository is shown. A plan on "
            "it is the plan published. The owner's, after the decision entry.",
        },
        {
            "id": "tag_or_release_on_github",
            "reaches": ["github", "zenodo: not known"],
            "why_not": "A release on GitHub is what an archive linked to the repository "
            "deposits, with .zenodo.json as its metadata. Whether such a link is on for "
            "this repository is in no file read here, so a release is not shown to reach "
            "GitHub alone. The commands of a release are in "
            "artifacts/release/rehearsal.json and are the owner's (D148).",
        },
        {
            "id": "upload_the_dataset",
            "reaches": ["huggingface"],
            "why_not": "No plan needs it: no edited file is in the dataset's listing and "
            "no script that builds or checks the dataset carries a text an edit removes "
            "or adds (section 3). The "
            "upload is the owner's (artifacts/release/rehearsal.json).",
        },
        {
            "id": "ask_the_registries_again",
            "reaches": ["datacite", "doi.org", "pypi", "huggingface", "github", "arxiv"],
            "why_not": "`make availability` and `make availability-drift` ask with GET "
            "to arXiv among others and submit nothing. They are a lookup and no step of a "
            "plan; a plan is made from the lookup the tree holds.",
        },
        {
            "id": "deposit_at_zenodo",
            "reaches": ["zenodo"],
            "why_not": "No script of this tree deposits. .zenodo.json is read by Zenodo at "
            "a deposit and not before, so a plan changes nothing there.",
        },
        {
            "id": "replace_or_withdraw_at_arxiv",
            "reaches": ["arxiv"],
            "why_not": "No script of this tree sends anything to arXiv, and no plan has "
            "such a step. D218's option `replace_on_arxiv` has no edit and is not a plan.",
        },
    ]
    return {
        "github_default_branch": default,
        "workflows_that_start_on_a_push": on_push,
        "listed": listed,
        "not_listed": not_listed,
        "run_by_this_script": [],
    }


# How a plan is undone, by how far it went. Words; what can be computed of them is in
# each plan (`taking_it_back_gives_the_bytes_before`) and what was run is in the rehearsal.
REVERSAL = (
    {
        "stage": "applied, nothing committed",
        "how": f"`{SCRIPT} --revert`",
        "what_comes_back": "Every edited file, to the hash recorded before, and the "
        "adoption file, to empty. Nothing else was written.",
        "what_does_not": "Nothing.",
    },
    {
        "stage": "applied and `make paper` run, nothing committed",
        "how": f"`{SCRIPT} --revert`, then `git checkout -- {BUILD}` and `make paper`",
        "what_comes_back": "The sources and the record of the build. The sources are then "
        "the ones the record lists, so the build takes the record's epoch (D162) and "
        "gives the recorded PDF.",
        "what_does_not": "The PDF on disk until it is built again; it is not committed.",
    },
    {
        "stage": "committed, not pushed",
        "how": "`git reset --hard <the commit before the plan>` on the branch of the plan",
        "what_comes_back": "The tree and its history, as if the plan had not been made.",
        "what_does_not": "Nothing, if no other work was committed on top.",
    },
    {
        "stage": "committed and pushed, or with work on top",
        "how": "`git revert <the plan's commits>`, then the two records made again",
        "what_comes_back": "The bytes of every file the plan and its records changed.",
        "what_does_not": "The history: both commits stay, on GitHub too. For a plan that "
        "edited a source of the paper, the commit that last changed a source is now the "
        "revert, so the time git gives for the last source change is no longer the epoch "
        "the record of the build holds, although the bytes are the ones it lists.",
    },
    {
        "stage": "merged to the default branch, released, deposited or sent to arXiv",
        "how": "Not by this script, and not rehearsed.",
        "what_comes_back": "Not read here.",
        "what_does_not": "Whatever a service keeps of what it was sent. No plan sends "
        "anything to a service.",
    },
)


# --- the record ---------------------------------------------------------------------


def collect(root: Path = ROOT) -> dict:
    texts = aod.read(root)
    taken = adoption(root)
    plans = {}
    for name in PLANS:
        p = plan(name, texts, root)
        plans[name] = p | {"consequences": consequences(p, texts, root)}
    both = plan_edits("cite_arxiv_and_day_of_source", texts, root)
    other_order = [e for e in both if e["option"] == "day_of_source"] + [
        e for e in both if e["option"] == "cite_arxiv"
    ]
    return {
        "about": (
            "Written by scripts/availability_owner_execution.py from committed files, "
            "with no network, no git and no process. A plan is options of D218 with the "
            "hash of each file before and after its edits; a check is a question answered "
            "true or false from the files; a consequence is found by reading the tree. "
            "Post hoc. No plan is applied in the tree unless `adopted` names its options."
        ),
        "decision": DECISION,
        "of": aod.DECISION,
        "adopted": taken["adopted"],
        "decided_by": taken["decided_by"],
        "adoption_problems": adoption_problems(texts, taken, (root / DECISIONS).read_text(), root),
        "inputs": {name: sha256(text) for name, text in sorted(texts.items())},
        "d218_record_sha256": hashlib.sha256((root / aod.RECORD).read_bytes()).hexdigest(),
        "checks_now": checks(texts, root),
        "plans": plans,
        "plans_in_order": list(PLANS),
        "the_two_options_edit_apart": aod.apply({"edits": other_order}, texts)
        == aod.apply({"edits": both}, texts),
        "reversal": list(REVERSAL),
        "actions": actions(root),
    }


def patches(root: Path = ROOT) -> dict[str, str]:
    """Each plan's patch, by the path it is written to."""
    texts = aod.read(root)
    out = {}
    for name in PLANS:
        after = aod.apply({"edits": plan_edits(name, texts, root)}, texts)
        if after != texts:
            out[str(PATCHES / f"{name}.patch")] = patch(texts, after)
    return out


def rehearsal_state(rec: dict, root: Path = ROOT) -> tuple[dict | None, str]:
    """The record of the rehearsal and whether it is of these plans."""
    path = root / REHEARSAL
    if not path.exists():
        return None, "none"
    seen = egp.load_compressed_json(path.read_text(), str(path))
    same = all(
        seen["plans"].get(name, {}).get("patch_sha256") == p["patch_sha256"]
        for name, p in rec["plans"].items()
    )
    return seen, "of these plans" if same else "of other patches"


def _yes(flag: bool) -> str:
    return "yes" if flag else "no"


def _code(items: list[str]) -> str:
    return ", ".join(f"`{x}`" for x in items) or "none"


def page(rec: dict, seen: dict | None = None, state: str = "none") -> str:
    plans = [(name, rec["plans"][name]) for name in rec["plans_in_order"]]
    out = [
        "# D218's options as plans that can be run and taken back",
        "",
        f"Written by `scripts/availability_owner_execution.py` from `{RECORD}`; not edited "
        f"by hand (`tests/test_availability_owner_execution.py` builds it again). Post hoc "
        f"({rec['decision']}, on {rec['of']}'s options in `{aod.PAGE}`). Read from "
        "committed files only, with no network. "
        + (
            f"**Adopted in the tree**: {_code(rec['adopted'])}, by "
            f"{rec['decided_by'] or 'no one named'} (`{ADOPTION}`). "
            if rec["adopted"]
            else f"**No plan is applied**: `{ADOPTION}` is empty, and the edits below are "
            "made in no file. "
        )
        + "Nothing was submitted, replaced or withdrawn at arXiv or Zenodo, and no plan "
        "has a step that does.",
        "",
        "## 1. The plans",
        "",
        "| plan | options of D218 | files | lines | patch | SHA-256 of the patch | taken "
        "back, the bytes before |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, p in plans:
        out.append(
            f"| `{name}` | {_code(p['options'])} | {_code(sorted(p['files']))} | "
            f"+{p['lines_added']} -{p['lines_removed']} | "
            + (f"`{p['patch']}` | `{p['patch_sha256']}`" if p["patch"] else "none | none")
            + f" | {_yes(p['taking_it_back_gives_the_bytes_before'])} |"
        )
    out += [
        "",
        f"The two options edit apart, so the third plan is the same bytes in either order: "
        f"{_yes(rec['the_two_options_edit_apart'])}. `day_of_source` here takes the day "
        "D218's record gives, the UTC day of the commit that last changed a source of the "
        "paper; `--day YYYY-MM-DD` on the command gives another, and section 5 says why "
        "the owner will want it.",
        "",
        "| plan | file | SHA-256 before | SHA-256 after | git blob before | git blob after |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for name, p in plans:
        for file, h in sorted(p["files"].items()):
            out.append(
                f"| `{name}` | `{file}` | `{h['before_sha256']}` | `{h['after_sha256']}` | "
                f"`{h['before_git_blob']}` | `{h['after_git_blob']}` |"
            )
    out += [
        "",
        "`--apply` refuses unless each file has the hash under `before`; `--revert` refuses "
        "unless each has the hash the adoption file holds as `after`, and writes only if "
        "every byte returns to `before`.",
        "",
        "```",
        f"{SCRIPT} --status",
        f"{SCRIPT} --plan cite_arxiv --diff",
        f"git apply --check {PATCHES}/cite_arxiv.patch",
        f"{SCRIPT} --plan cite_arxiv --apply --decided-by <name> --decision <D000>",
        f"{SCRIPT} --revert",
        "```",
        "",
        "## 2. Version and checksum consistency, now and after each plan",
        "",
        "Each is a question answered from the files. A required one may not turn to no "
        "under a plan; the two that are not required say what a plan moves.",
        "",
        "| check | required | now | " + " | ".join(f"after `{n}`" for n, _ in plans) + " |",
        "| --- | --- | --- | " + " | ".join("---" for _ in plans) + " |",
    ]
    for x in rec["checks_now"]:
        after = [
            next(c for c in p["consequences"]["checks_after"] if c["id"] == x["id"])["holds"]
            for _, p in plans
        ]
        out.append(
            f"| `{x['id']}` | {_yes(x['required'])} | {_yes(x['holds'])} | "
            + " | ".join(_yes(a) for a in after)
            + " |"
        )
    out += [""]
    out += [
        f"- `{x['id']}`: {x['question']} Read from: {x['read_from']}." for x in rec["checks_now"]
    ]
    out += [
        "",
        "## 3. What a plan moves",
        "",
        "Found by reading the tree, not typed: the JSON records under "
        + _code(list(RECORD_FOLDERS))
        + " that hold the SHA-256 or the git blob id of an edited file; the tests and "
        "scripts that name it; `COMMON` of `scripts/release_bundle.py`; the listing of "
        "the dataset in `artifacts/release/manifest.json`; D218's findings before and after.",
        "",
    ]
    for name, p in plans:
        c = p["consequences"]
        moved = "; ".join(
            f"`{k}` {_yes(v['before'])} to {_yes(v['after'])}"
            for k, v in sorted((c["d218_findings_that_move"] | c["checks_that_move"]).items())
        )
        out += [
            f"### `{name}`",
            "",
            f"- Sources of the paper edited: {_code(c['paper_sources_edited'])}"
            + (
                ". A build follows, after the commit (D162)."
                if c["paper_sources_edited"]
                else ". No build."
            ),
            "- Records that carry a hash of an edited file: "
            + (
                "; ".join(
                    f"`{f}` in {_code(r)}"
                    for f, r in c["records_that_carry_a_hash_of_an_edited_file"].items()
                    if r
                )
                or "none"
            )
            + ".",
            f"- Edited files that every release archive packs: "
            f"{_code(c['edited_files_every_release_archive_packs'])}. A commit of any kind "
            "is a new release commit and needs its holder made again (D148).",
            f"- Edited files in the dataset's listing: "
            f"{_code(c['edited_files_in_the_dataset_listing'])}. Dataset scripts that carry "
            f"a text a plan's edit removes or adds: "
            f"{_code(c['dataset_scripts_that_carry_an_edited_text'])}; that name an edited "
            f"file: {_code(c['dataset_scripts_that_name_an_edited_file'])}"
            + (
                ", which names it and was not seen to read it."
                if c["dataset_scripts_that_name_an_edited_file"]
                else "."
            ),
            f"- Findings and checks that move: {moved or 'none'}.",
            f"- Every required check holds after: {_yes(c['every_required_check_holds_after'])}.",
            "- Tests that name an edited file: "
            + "; ".join(
                f"`{f}`: {len(t)} ({_code(t) if len(t) <= 8 else 'listed in the record'})"
                for f, t in c["tests_that_name_an_edited_file"].items()
            )
            + ".",
            "- Scripts that name an edited file: "
            + "; ".join(
                f"`{f}`: {len(t)} ({_code(t) if len(t) <= 8 else 'listed in the record'})"
                for f, t in c["scripts_that_name_an_edited_file"].items()
            )
            + ".",
            "- Made again after it: "
            f"`{aod.RECORD}`, `{aod.PAGE}`, `{RECORD}`, `{PAGE}`, the patches.",
            "",
        ]
    out += [
        "## 4. Taking a plan back, by how far it went",
        "",
        "| stage | how | what comes back | what does not |",
        "| --- | --- | --- | --- |",
    ]
    out += [
        f"| {r['stage']} | {r['how']} | {r['what_comes_back']} | {r['what_does_not']} |"
        for r in rec["reversal"]
    ]
    a = rec["actions"]
    out += [
        "",
        "## 5. The commands, by the service each reaches",
        "",
        "A plan needs no service. The commands listed reach the tree, or the tree and "
        "GitHub; none reaches Hugging Face, Zenodo or arXiv, and "
        "`tests/test_availability_owner_execution.py` holds the list to that. This script "
        f"ran none of them: {_code(a['run_by_this_script'])}.",
        "",
        "| action | reaches | writes | commands | what |",
        "| --- | --- | --- | --- | --- |",
    ]
    for x in a["listed"]:
        out.append(
            f"| `{x['id']}` | {', '.join(x['reaches'])} | {_yes(x['writes'])} | "
            + "<br>".join(f"`{c}`" for c in x["commands"])
            + f" | {x['what']} |"
        )
    out += [
        "",
        "Not listed, and why:",
        "",
        "| action | reaches | why it is not a step of a plan |",
        "| --- | --- | --- |",
    ]
    out += [
        f"| `{x['id']}` | {', '.join(x['reaches'])} | {x['why_not']} |" for x in a["not_listed"]
    ]
    out += [
        "",
        f"The default branch, `{a['github_default_branch']}`, is the one "
        "`artifacts/release/rehearsal.json` read from GitHub. When it was read is in that "
        "file (`github.checked_utc`) and is not copied here: a release holder writes the "
        "file again, and this page is the same at every holder of one tree (D239). The day: "
        "the build's epoch is the time of "
        "the commit that last changed a source, so a plan that edits the paper's date line "
        "is itself the last source change. The day that will be true of the text is the "
        "UTC day of the commit that makes the plan: `--plan day_of_source --day "
        "$(date -u +%F)`, committed the same UTC day.",
        "",
        "## 6. The rehearsal",
        "",
    ]
    out += _rehearsal_lines(seen, state)
    out += [
        "## 7. What is not here",
        "",
        "- No plan is the owner's decision. `adopted` is what `--apply` wrote, and the "
        "decision entry it names is the owner's to write.",
        "- No command was run against Hugging Face, Zenodo or arXiv, and none against "
        "GitHub by this script.",
        "- Whether a release on GitHub deposits at Zenodo for this repository was not read.",
        "- `--day` with a day of the owner's choosing has no recorded hash: the record's "
        "`day_of_source` is the default day's.",
        "",
    ]
    return "\n".join(out)


def _rehearsal_lines(seen: dict | None, state: str) -> list[str]:
    if seen is None:
        return [
            "None is recorded. `uv run python scripts/availability_owner_rehearsal.py` "
            "runs each plan in a clone.",
            "",
        ]
    out = [
        f"`{REHEARSAL}`, written by `scripts/availability_owner_rehearsal.py`: each plan "
        f"run in a clone of the commit `{seen['ran_at']['commit'][:12]}`, on one machine, "
        f"once. The record is {state}"
        + (
            "."
            if state == "of these plans"
            else ": the patches have changed since, and what follows is of the earlier ones."
        )
        + " Nothing left the clone: no push, no upload, no request. A stage's tests are "
        + _code(seen["tests"])
        + (
            ", with " + _code(seen["tests_with_a_paper_source"]) + " for a plan that edits "
            "a source of the paper."
        ),
        "",
        "Failing before any plan: " + (_code(seen["failed_before_any_plan"]) + "."),
        "",
        "A test that pins the tree as it is with no option made fails once one is made; "
        "those are the owner's to change with the decision entry, and the table is the "
        "list of them. `tests/test_availability_owner_execution.py` skips its tests of "
        "the plans once one is applied, and says so.",
        "",
        "| plan | stage | tests that failed |",
        "| --- | --- | --- |",
    ]
    for name, p in seen["plans"].items():
        for stage in p["stages"]:
            failed = [t.removeprefix("tests/") for t in stage["failed"]]
            out.append(
                f"| `{name}` | {stage['stage']} | "
                + ("none" if not failed else "<br>".join(f"`{t}`" for t in failed))
                + " |"
            )
    out += ["", "What each run was held to, beside the tests:", ""]
    for name, p in seen["plans"].items():
        out.append(
            f"- `{name}`: "
            + "; ".join(f"{k.replace('_', ' ')}: {_yes(v)}" for k, v in sorted(p["held"].items()))
            + "."
        )
    out += [""] + [f"- {line}" for line in seen["not_run"]] + [""]
    return out


def check(root: Path = ROOT) -> list[str]:
    problems = []
    recorded = load_record(root / RECORD)
    now = collect(root)
    if recorded != now:
        keys = sorted(k for k in now.keys() | recorded.keys() if now.get(k) != recorded.get(k))
        problems.append(f"{RECORD} is not what the files give (in {keys}): run without --check")
    if (root / PAGE).read_text() != page(recorded, *rehearsal_state(recorded, root)):
        problems.append(f"{PAGE} is not the page of {RECORD}: run without --check")
    want = patches(root)
    have = {str(p.relative_to(root)): p.read_text() for p in sorted((root / PATCHES).glob("*"))}
    if want != have:
        problems.append(f"{PATCHES} does not hold the plans' patches: run without --check")
    problems += now["adoption_problems"]
    return problems


def write(root: Path = ROOT) -> None:
    rec = collect(root)
    (root / RECORD).write_text(record_text(rec))
    (root / PATCHES).mkdir(exist_ok=True)
    want = patches(root)
    for old in (root / PATCHES).glob("*"):
        if str(old.relative_to(root)) not in want:
            old.unlink()
    for name, text in want.items():
        (root / name).write_text(text)
    (root / PAGE).write_text(page(rec, *rehearsal_state(rec, root)))


# --- the commands -------------------------------------------------------------------


def status(root: Path = ROOT) -> tuple[int, str]:
    """0: the files are the ones the record was made from and nothing is adopted.
    3: a plan is applied and every file has the hash its adoption holds. 1: neither."""
    texts = aod.read(root)
    taken = adoption(root)
    problems = adoption_problems(texts, taken, (root / DECISIONS).read_text(), root)
    if taken["adopted"]:
        off = [n for n, h in taken["files"].items() if sha256(texts[n]) != h["after_sha256"]]
        if off:
            return 1, f"{taken['plan']} was applied and {', '.join(off)} changed since"
        said = f"{taken['plan']} is applied ({', '.join(taken['adopted'])})"
        return 3, said + "".join(f"\n  {p}" for p in problems)
    if problems:
        return 1, "\n".join(problems)
    recorded = load_record(root / RECORD)
    off = [n for n, h in recorded["inputs"].items() if sha256(texts[n]) != h]
    if off:
        return 1, f"nothing is adopted; the record is of other bytes of {', '.join(off)}"
    return 0, "nothing is adopted and the files are the ones the record was made from"


def do_apply(args: argparse.Namespace, root: Path = ROOT) -> int:
    texts = aod.read(root)
    taken = adoption(root)
    if taken["adopted"] or taken["files"]:
        raise SystemExit(f"{taken['plan']} is applied: --revert first")
    recorded = load_record(root / RECORD)
    off = [n for n, h in recorded["inputs"].items() if sha256(texts[n]) != h]
    if off:
        raise SystemExit(
            f"refused: {', '.join(off)} is not the file {RECORD} was made from. Make the "
            "record again, read its plans, then apply."
        )
    p = plan(args.plan, texts, root, args.day)
    if not p["files"]:
        raise SystemExit(f"{args.plan} has no edit left to make")
    if args.day is None and p["files"] != recorded["plans"][args.plan]["files"]:
        raise SystemExit(f"refused: the plan computed is not the plan {RECORD} holds")
    after = aod.apply({"edits": p["edits"]}, texts)
    for name in p["files"]:
        (root / name).write_text(after[name])
        print(f"edited {name}")
    (root / ADOPTION).write_text(
        dump(
            EMPTY_ADOPTION
            | {
                "adopted": p["options_with_an_edit"],
                "day": p["day"],
                "decided_by": args.decided_by,
                "decision": args.decision,
                "edits": p["edits"],
                "files": {
                    n: {k: h[k] for k in ("before_sha256", "after_sha256")}
                    for n, h in p["files"].items()
                },
                "plan": args.plan,
            }
        )
    )
    print(f"wrote {ADOPTION}")
    for line in (
        "make availability-owner-decision; make availability-owner-execution",
        *(
            ["commit the edit, then `make paper` and `make paper-check` (D162)"]
            if TEX in p["files"]
            else []
        ),
        f"the entry {args.decision or '<D000>'} in {DECISIONS}, which is the owner's to write",
        f"to take it back: {SCRIPT} --revert",
    ):
        print(f"then: {line}", file=sys.stderr)
    return 0


def do_revert(root: Path = ROOT) -> int:
    texts = aod.read(root)
    taken = adoption(root)
    if not taken["files"]:
        raise SystemExit("nothing is applied")
    off = [n for n, h in taken["files"].items() if sha256(texts[n]) != h["after_sha256"]]
    if off:
        raise SystemExit(
            f"refused: {', '.join(off)} changed since the plan was applied. Nothing is written."
        )
    before = reverse(taken["edits"], texts)
    wrong = [n for n, h in taken["files"].items() if sha256(before[n]) != h["before_sha256"]]
    if wrong:
        raise SystemExit(f"refused: {', '.join(wrong)} would not return to the bytes before")
    for name in taken["files"]:
        (root / name).write_text(before[name])
        print(f"restored {name}")
    (root / ADOPTION).write_text(dump(EMPTY_ADOPTION))
    print(f"emptied {ADOPTION}")
    print("then: the two records made again, if they were made after the plan", file=sys.stderr)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 on a difference")
    ap.add_argument("--status", action="store_true", help="what the tree is, against the record")
    ap.add_argument("--plan", choices=list(PLANS), help="a plan, for --diff or --apply")
    ap.add_argument("--day", help="YYYY-MM-DD for the option day_of_source")
    ap.add_argument("--diff", action="store_true", help="print the plan's patch")
    ap.add_argument("--apply", action="store_true", help="make the plan's edits (the owner's)")
    ap.add_argument("--revert", action="store_true", help="take the applied plan back")
    ap.add_argument("--decided-by", help="who decided; written to the adoption file")
    ap.add_argument("--decision", help="the decision entry, D and a number")
    args = ap.parse_args(argv)
    if args.day:
        date.fromisoformat(args.day)
    if args.decision and not re.fullmatch(r"D\d+", args.decision):
        ap.error("--decision is D and a number")
    if args.check:
        problems = check()
        for p in problems:
            print(p, file=sys.stderr)
        if not problems:
            print(f"{RECORD}, {PAGE} and the patches are what the files give")
        return 1 if problems else 0
    if args.status:
        code, said = status()
        print(said)
        return code
    if args.revert:
        return do_revert()
    if args.plan:
        if args.diff == args.apply:
            ap.error("--plan takes one of --diff and --apply")
        if args.apply:
            return do_apply(args)
        texts = aod.read()
        after = aod.apply({"edits": plan_edits(args.plan, texts, ROOT, args.day)}, texts)
        sys.stdout.write(patch(texts, after))
        return 0
    write()
    print(f"wrote {RECORD}, {PAGE} and {PATCHES}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
