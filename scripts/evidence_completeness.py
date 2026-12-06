#!/usr/bin/env python3
"""What the records of runs at a release holder are complete for, and what they are not.

  uv run python scripts/evidence_completeness.py [--ref REF] [--json] [--require a,b,..]
  uv run python scripts/evidence_completeness.py --doc      # rewrite the generated block of
                                                            # docs/EVIDENCE-COMPLETENESS.md
  uv run python scripts/evidence_completeness.py --check    # fail if that block is not the
                                                            # one this script writes

Reads git and the records in the commit. Runs no clone, no rig, no test; writes nothing
but the block of the document with `--doc`; no network. D216.

`scripts/release_evidence.py status` (D202) answers one question with yes or no: is the
ref a holder, and has each of the three kinds a record that holds and passed. Yes was
read as more than it says. At the first tip the order was walked on, the three records
were `evidence-only`, each of one attempt, with no word in them on which machine, and
the report of the clone had not been asked for its `dataset` step. This script says each
of those apart, from the records, as CLAIMS: a name, true or false, and the reason.

  held                 what `status` asks: every kind has a record that holds and passed.
  exact                the strongest such record of every kind is `exact` or
                       `same-content`: the run saw every file of the ref's content.
                       Never true of the records in the tree of the last holder: a
                       record is committed after the commit it names, so the commit of
                       evidence lies between the two (D202). It can be true of a record
                       kept outside the tree, and the claim is here to say that it is
                       not what the tree holds. A record in the tree that reads as of
                       the whole content is not a stronger record: no run of a commit
                       can have written a file of that commit, and a record that names
                       its commit by a few characters can be made to read so. It is
                       named, and the claim is false (D230;
                       scripts/evidence_out_of_tree.py reads a report kept outside).
  clone-dataset-step   a report of a clone that holds and passed ran `dataset`.
  clone-dataset-exact  such a report also holds what the step printed and built (D253),
                       every check of the publisher's dry run in it passed, its card
                       names the commit the report names, and the dataset the clone
                       built is, file for file and by hash without the card, the one the
                       holder's manifest names. `clone-dataset-step` says that the
                       commands ended with status 0 in a clone; this says what they
                       ended on and that it is the release's dataset. DATASET_EXACT.
  dataset-dry-run      the holder's own rehearsal (artifacts/release/rehearsal.json) holds
                       a dry run of the publisher that would upload, of the commit the
                       ref releases. It is what stands in for the step above, and it is
                       not the same thing: see DATASET_NOT_SHOWN.
  hosted-at-holder     a hosted run of the validate workflow, concluded `success`, of a
                       commit with the ref's content (the holder or a holder beside it).
                       The one record here that is of another machine by what it is.
  repeated             every kind has two records in its strongest class. One attempt
                       says that the run can pass; two say that it does again.
  repeated-agree       two or more reports of a clone in the strongest class are of one
                       commit, were asked for the same steps, are not copies of one
                       another, and hold the same results (scripts/repro_repeat.py,
                       D253). `repeated` counts; this reads. Where they agree or
                       differ, the reason given ends on what the reports say of the
                       load (D267), which makes the claim neither more nor less true:
                       two runs that agree under load agree, and read as under load.
                       Of the report of a clone
                       alone: the other two kinds have comparisons of their own
                       (`make rig-inputs-equal`, `make dataset-tests-profile-repeat`).
  load-disclosed       every report of a clone in the strongest class holds the load
                       averages the machine gave before its first step (D253). A report
                       made before D253 holds none, and is read as having said nothing
                       of the load, never as quiet.
  quiet-start          every such report was quiet at the start by its own rule
                       (scripts/fresh_clone_repro.py, QUIET_START_LOAD_PER_CPU). False
                       says that the seconds are of a busy machine and that a time
                       limit may have decided an outcome; it takes nothing from a step
                       that passed. What the one who started the run said the machine
                       was doing besides is printed as said, and makes nothing true.

What `evidence-only` leaves unseen is listed for each kind in two parts, because they
are not the same risk: records and documents (a run that does not read them cannot be
changed by them, except the tests that hold a document to a record), and code: the
test files that had to change to register a record. A test changed after the run was
not run by it, whatever the record says of `make test`. `unseen_code` names them; a
hosted run with the ref's content is the run that did see them, and is said beside.

The machine. A record holds a system and an architecture and no host name, on purpose
(no private data in the tree). So the tree cannot show that two local records are of
two machines, or of one. `environments` lists what the records do hold; the claim that
all three local kinds ran on one machine is the log entry's, not the records'.

A ref on top of a holder that adds observations alone (D201) is read at the holder
under it: an observation is outside the content the holder releases, and the records
are compared with that content. The observations themselves are read from the ref.

Exit 0 if every claim named by `--require` is true (default: `held`), 1 if not, 2 if
the question cannot be asked (a name that is no claim, a ref git does not have).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import post_holder_record as ph  # noqa: E402
import release_evidence as ev  # noqa: E402
import release_holder as rh  # noqa: E402
import repeat_external_artifacts as rea  # noqa: E402
import repro_repeat as rr  # noqa: E402

SCHEMA = "lacuna-evidence-completeness/1"
DECISION = "D216"
DOC = ROOT / "docs" / "EVIDENCE-COMPLETENESS.md"
# The commit the block of the document is written for: the tip of the first walk of
# D202's order on this repository (D213), which is its second holder with one hosted run
# recorded on top (D201). A commit, so the block does not move.
DOC_REF = "3dfca818e454c5cfa1d6e7ac7c72be40aba28691"
BEGIN = "<!-- generated by scripts/evidence_completeness.py: begin -->"
END = "<!-- generated by scripts/evidence_completeness.py: end -->"
REHEARSAL = "artifacts/release/rehearsal.json"
# Strongest first. A record that holds is in one of these (release_evidence.HOLDS).
RANK = ("exact", "same-content", "evidence-only", "inputs-equal")
WHOLE = ("exact", "same-content")
CLAIMS = (
    "held",
    "exact",
    "clone-dataset-step",
    "clone-dataset-exact",
    "dataset-dry-run",
    "hosted-at-holder",
    "repeated",
    "repeated-agree",
    "load-disclosed",
    "quiet-start",
)
LOCAL = ev.RUNNABLE  # the kinds a person runs on a machine of their own
# What no record on file shows when the report of the clone did not run `dataset`, even
# with the rehearsal's dry run and the timed tests on file. Not a count: two sentences.
DATASET_NOT_SHOWN = (
    "that a clone holding nothing but the committed tree installs the dataset group from "
    "uv.lock, builds dataset/ and passes the dry run there: the rehearsal's dry run is in "
    "a worktree of the commit, with the environment of the working copy that made the "
    "holder",
    "tests/test_dataset_shards.py under the dataset group's packages: `make test` runs "
    "it under the default ones",
)
MANIFEST = "artifacts/release/manifest.json"
# What `clone-dataset-exact` asks of the reading of the `dataset` step, as (field, the
# value or the beginning it must have). The words are the publisher's own
# (scripts/publish_dataset.py); scripts/release_rehearsal.py asks the same of its dry run.
DATASET_EXACT = (
    ("release_check", "RELEASE CHECK: PASS", False),
    ("tests", "TESTS: PASS", True),
    ("rescan", "pre-upload re-scan: [PASS]", True),
    ("upload_gate", "upload gate: card matches a clean HEAD", False),
    ("last_line", "Dry run. Nothing uploaded", True),
)
# The step that makes a claim true, for the one who integrates. The first holder is H1 of
# D202's order, where the runs are made; the last is H2.
NEXT = {
    "held": "`make release-evidence-plan` says which run is missing and where HEAD is in the order",
    "exact": "not to be had in the tree (D202). Out of the tree: at the last holder, "
    "`uv run python scripts/fresh_clone_repro.py --ref <its 40 characters> --lanes "
    "--with-dataset --report FILE` with FILE outside the clone, and the report named, "
    "with its SHA-256, in the integration's own report; `make evidence-out-of-tree "
    'FILES=FILE OUT=RECEIPT EVIDENCE_OUT_OF_TREE_ARGS="--ref <the same> --require '
    'no-impossible-record,exact-out-of-tree:repro-fresh,clone-dataset-exact"` reads '
    "it and writes that receipt (D230, D275)",
    "clone-dataset-step": "at the first holder, `make release-evidence-run "
    "KIND=repro-fresh RELEASE_EVIDENCE_ARGS=--with-dataset` in place of the run without "
    "it (the dataset group needs the network)",
    "clone-dataset-exact": "the same run, made with this tree's "
    "scripts/fresh_clone_repro.py: its report holds what the step printed and built "
    "(D253). A report made before D253 cannot be made exact afterwards; `make "
    "release-evidence-collect RELEASE_EVIDENCE_ARGS=--require-dataset-step` exits 1 on a "
    "report without the step",
    "dataset-dry-run": "`make release-holder` without `--no-dry-run`: the rehearsal "
    "then holds the publisher's dry run of the commit it releases",
    "hosted-at-holder": "send the last holder, wait for its run of validate.yml, then "
    "`make post-holder-record RUN=<id>` (D201): the holder stays a holder",
    "repeated-agree": "two attempts of repro-fresh that passed at the first holder "
    '(`make release-evidence-run KIND=repro-fresh RELEASE_EVIDENCE_ARGS="--with-dataset '
    '--again"` for the second), then `make release-evidence-collect '
    "RELEASE_EVIDENCE_ARGS=--repeats`, which copies both and prints the comparison; "
    '`make repro-repeat FILES="A B"` compares any two reports, in the tree or out',
    "load-disclosed": "a report made with this tree's scripts/fresh_clone_repro.py "
    "holds the readings; one made before D253 cannot be given them afterwards",
    "quiet-start": "start the run on a machine doing nothing else: "
    "`RELEASE_EVIDENCE_ARGS=--require-quiet` starts nothing unless the one-minute load "
    "average is low enough, and writes no attempt. On a machine that is never quiet "
    "the claim stays false and is said, with `--disclose TEXT` for what else ran",
    "repeated": "a second report of the same holder, made again or on another machine "
    "(`uv run python scripts/fresh_clone_repro.py --ref <first holder> --lanes --report "
    "tests/fixtures/repro/fresh_clone_<name>_<short>.json`), in the same commit of "
    "evidence; `collect` copies one attempt of a kind and names the others, so the "
    "second file is added by hand and registered like the first; a report kept outside "
    "the tree is read with the records by `make evidence-out-of-tree` (D230)",
}


class CompletenessError(Exception):
    pass


def evidence_ref(repo: Path, ref: str = "HEAD") -> tuple[str, list[str]]:
    """The commit the records are compared with, and the commits of observations above
    it that were walked over (newest first). A ref that is no holder is itself."""
    at = rh.head_of(repo, ref)
    over: list[str] = []
    for commit in rh.holders_of(repo, ref):
        if rh.records_only(repo, commit):
            return commit, over
        over.append(commit)
    return at, []


def _show(repo: Path, ref: str, path: str) -> str | None:
    return ev._try(repo, "show", f"{ref}:{path}")


def recipe(makefile: str, target: str) -> list[str]:
    """The command lines of one target of a Makefile, as written."""
    out, inside = [], False
    for line in makefile.splitlines():
        if inside and line.startswith("\t"):
            out.append(line.strip())
        elif inside:
            break
        elif line.startswith(f"{target}:"):
            inside = True
    return out


def environment(kind: str, body: dict) -> dict:
    """What a record holds of where it ran. No host name is in any of them."""
    m = body.get("machine") or {}
    python = body.get("python") or (body.get("environment") or {}).get("python")
    return {
        "system": m.get("system"),
        "arch": m.get("machine") or m.get("arch"),
        "python": python,
    }


def unseen(rel: dict) -> dict:
    """What a run did not see of the ref, from the relation of its record to it."""
    registration = rel.get("registration_moved") or []
    return {
        "records": rel.get("records_moved") or [],
        "documents": [p for p in registration if not p.endswith(".py")],
        "code": [p for p in registration if p.endswith(".py")],
        "other_paths": rel.get("other_moved", 0),
    }


def kind_report(repo: Path, at: str, kind: str, k: dict) -> dict:
    bodies = ev.records_at(repo, at, kind)
    found = k["records"]
    classes = {p: found[p]["relation"]["class"] for p in k["counting"]}
    best = min(classes.values(), key=RANK.index) if classes else None
    strongest = sorted(p for p, c in classes.items() if c == best)
    out = {
        "counting": len(classes),
        "strongest_class": best,
        "strongest": strongest,
        "commits": sorted({str(found[p]["commit"]) for p in strongest}),
        "attempts_in_strongest_class": len(strongest),
        "unseen": unseen(found[strongest[0]]["relation"]) if strongest else None,
        "environments": [environment(kind, bodies[p]) for p in strongest],
    }
    if kind == "repro-fresh":
        out["reports"] = {p: fresh_scope(bodies[p]) for p in strongest}
    return out


def fresh_scope(body: dict) -> dict:
    """What a report of a clone says of its own reach: the steps, the ones not asked
    for, whether it was taken up, and the word its rerun of the headline ended on."""
    steps = {s.get("step"): s for s in body.get("steps") or []}
    headline = (steps.get("repro-headline") or {}).get("headline") or {}
    return {
        "scope": list(body.get("scope") or []),
        "not_requested": list(body.get("not_requested") or []),
        "dataset_passed": (steps.get("dataset") or {}).get("status") == "passed",
        "load": load_scope(body),
        "disclosed": list(body["disclosed"]) if isinstance(body.get("disclosed"), list) else None,
        "resumed": body.get("resumed") or 0,
        "headline_outcome": headline.get("outcome"),
        "lanes": bool(body.get("lanes")),
    }


def load_scope(body: dict) -> dict | None:
    """What a report says of the load, or None for one that says nothing (before D253)."""
    load = body.get("load")
    if not isinstance(load, dict) or not load.get("before"):
        return None
    return {
        "cpus": load.get("cpus"),
        "before": load.get("before"),
        "starts": len(load.get("before_each_start") or [load.get("before")]),
        "after": load.get("after"),
        "greatest_step_reading_1m": load.get("greatest_step_reading_1m"),
        "rule": load.get("rule"),
        "quiet_at_start": load.get("quiet_at_start"),
    }


def manifest_dataset(repo: Path, at: str) -> dict | None:
    """The dataset the manifest in the commit `at` names, or None if it names none."""
    text = _show(repo, at, MANIFEST)
    try:
        d = (json.loads(text) if text else {}).get("dataset")
    except (json.JSONDecodeError, AttributeError):
        return None
    return d if isinstance(d, dict) else None


def dataset_exact_problems(body: dict, manifest: dict | None) -> list[str]:
    """Why a report's `dataset` step is not shown to be the release's dataset built in a
    clone. Empty when it is. `manifest` is the `dataset` of the holder's manifest."""
    step = next((s for s in body.get("steps") or [] if s.get("step") == "dataset"), None)
    if step is None:
        return ["the step was not asked for"]
    found = []
    if step.get("status") != "passed" or step.get("exit_status") != 0:
        found.append(f"the step ended `{step.get('status')}`, exit {step.get('exit_status')}")
    if step.get("command") != "make dataset":
        found.append(f"the step's command is `{step.get('command')}`, not `make dataset`")
    if step.get("changed"):
        found.append("the step left the clone differing from the commit")
    reading = step.get("dataset")
    if not isinstance(reading, dict):
        return [
            *found,
            "the report holds no reading of what the step printed and built (it was "
            "made before D253)",
        ]
    for key, want, begins in DATASET_EXACT:
        got = str(reading.get(key) or "")
        if not (got.startswith(want) if begins else got == want):
            found.append(f"`{key}` is not `{want}`: {got or 'nothing'}")
    checks = reading.get("validation") or []
    if not checks or not all(str(v).startswith("[PASS]") for v in checks):
        found.append("a check of the validator did not pass, or none was printed")
    if not re.fullmatch(r"\d+ passed(, \d+ skipped)?", str(reading.get("shards_tests") or "")):
        found.append(
            "the tests of the publisher's sharding did not print passes, with or without "
            "skips, and nothing else: "
            f"{reading.get('shards_tests') or 'nothing'}"
        )
    commit = str(body.get("commit") or "")
    card = re.fullmatch(
        r"card built from lacuna commit ([0-9a-f]{7,40}); HEAD is ([0-9a-f]{7,40})",
        str(reading.get("card") or ""),
    )
    if not card or not all(commit.startswith(c) for c in card.groups()):
        found.append(f"the card does not name the commit of the report: {reading.get('card')}")
    if manifest is None:
        return [*found, "the commit holds no manifest that names a dataset"]
    if reading.get("listed") != sorted(manifest.get("listing") or []):
        found.append("the files the publisher listed in the clone are not the manifest's")
    if reading.get("built_files") != manifest.get("files"):
        found.append(
            f"the clone built {reading.get('built_files')} files, the manifest names "
            f"{manifest.get('files')}"
        )
    if not reading.get("built_digest_without_card") or reading.get(
        "built_digest_without_card"
    ) != manifest.get("digest_without_card"):
        found.append(
            "the dataset the clone built is not, by hash without the card, the one the "
            "manifest names"
        )
    return found


def hosted_runs(repo: Path, ref: str, at: str, status: dict) -> list[dict]:
    """Every hosted run on file: the ordinary records of the commit `at` and the
    observations in the tree of `ref` (D201), each with its relation to `at`."""
    out = []
    for path, r in status["kinds"]["ci-run"]["records"].items():
        out.append(
            {
                "path": path,
                "commit": r["commit"],
                "conclusion": r["verdict"],
                "class": r["relation"]["class"],
                "holds": bool(r["relation"]["holds"]),
                "observation": False,
            }
        )
    for commit in ph.folders(repo, ref):
        for run, (rec, _) in sorted(ph.read_folder(repo, ref, commit).items()):
            seen = (rec.get("observed") or {}).get("run") or {}
            named = str(seen.get("commit") or "")
            rel = ev.relation(repo, named, at) if named else {"class": "unknown", "holds": False}
            out.append(
                {
                    "path": f"{ph.FOLDER}/{commit}/{run}.json",
                    "commit": named or None,
                    "conclusion": seen.get("conclusion"),
                    "class": rel["class"],
                    "holds": bool(rel["holds"]),
                    "observation": True,
                }
            )
    return out


def rehearsal_dry_run(repo: Path, at: str, releases: str) -> dict:
    """The publisher's dry run the holder's rehearsal holds, and whose commit it is."""
    text = _show(repo, at, REHEARSAL)
    try:
        body = json.loads(text) if text else {}
    except json.JSONDecodeError:
        body = {}
    d = body.get("dry_run") if isinstance(body, dict) else None
    if not isinstance(d, dict):
        return {"on_file": False, "passed": False, "of_the_release_commit": False}
    validation = d.get("validation") or []
    passed = (
        d.get("exit_code") == 0
        and d.get("would_upload") is True
        and str(d.get("tests") or "").startswith("TESTS: PASS")
        and bool(validation)
        and all(str(v).startswith("[PASS]") for v in validation)
    )
    named = str(body.get("commit") or "")
    return {
        "on_file": True,
        "passed": passed,
        "commit": named or None,
        "of_the_release_commit": bool(named) and ev.resolve(repo, named) == releases,
        "command": d.get("command"),
        "tests": d.get("tests"),
        "checks_passed": sum(str(v).startswith("[PASS]") for v in validation),
        "checks": len(validation),
        "loads_with_datasets": any("datasets loads" in str(v) for v in validation),
    }


def dataset_step(
    repo: Path, at: str, fresh: dict, dry: dict, profile: dict, bodies: dict | None = None
) -> dict:
    """The `dataset` step of the report of a clone: whether it ran, the commands it is,
    and for each of them what else on file ran it, where, and of which commit."""
    reports = fresh.get("reports") or {}
    ran = sorted(p for p, s in reports.items() if s["dataset_passed"])
    commands = recipe(_show(repo, at, "Makefile") or "", "dataset")
    tests_ran = any("test" in s["scope"] for s in reports.values())
    parts = []
    for command in commands:
        elsewhere = []
        if "tests/test_dataset_shards.py" in command and tests_ran:
            elsewhere.append(
                "the `test` step of the same report (`make test` is the whole of tests/), "
                "under the default packages"
            )
        if ("build_dataset.py" in command or "publish_dataset.py" in command) and dry["passed"]:
            of = "the commit the holder releases" if dry["of_the_release_commit"] else "another"
            elsewhere.append(
                f"the rehearsal's dry run ({dry['command']}), of {str(dry['commit'])[:12]}, {of}"
            )
        if "publish_dataset.py" in command and profile["counting"]:
            elsewhere.append(
                "the dataset tests timed, which are the tests of its second phase, of "
                f"{', '.join(c[:12] for c in profile['commits'])} ({profile['strongest_class']})"
            )
        parts.append({"command": command, "also_run_by": elsewhere})
    manifest = manifest_dataset(repo, at)
    exact = {p: dataset_exact_problems((bodies or {}).get(p) or {}, manifest) for p in ran}
    readings = {p: ((bodies or {}).get(p) or {}) for p in ran}
    same_as_dry = {}
    for p, body in readings.items():
        step = next((s for s in body.get("steps") or [] if s.get("step") == "dataset"), {})
        reading = step.get("dataset")
        if isinstance(reading, dict) and dry["on_file"]:
            same_as_dry[p] = reading.get("tests") == dry.get("tests")
    return {
        "exact_in": sorted(p for p, why in exact.items() if not why),
        "not_exact": {p: why for p, why in exact.items() if why},
        "tests_line_same_as_the_rehearsals": same_as_dry,
        "ran_in_a_clone": bool(ran),
        "reports_with_it": ran,
        "commands": commands,
        "parts": parts,
        "not_shown": [] if ran else list(DATASET_NOT_SHOWN),
    }


def report(repo: Path = ROOT, ref: str = "HEAD") -> dict:
    if ev.resolve(repo, ref) is None:
        raise CompletenessError(f"{ref} is not a commit of this clone")
    head = rh.head_of(repo, ref)
    at, over = evidence_ref(repo, ref)
    status = ev.status(repo, at)
    kinds = {k: kind_report(repo, at, k, status["kinds"][k]) for k in LOCAL}
    hosted = hosted_runs(repo, ref, at, status)
    dry = rehearsal_dry_run(repo, at, status["releases"])
    fresh_bodies = ev.records_at(repo, at, "repro-fresh")
    dataset = dataset_step(
        repo, at, kinds["repro-fresh"], dry, kinds["dataset-profile"], fresh_bodies
    )
    strongest = kinds["repro-fresh"]["strongest"]
    scopes = kinds["repro-fresh"].get("reports") or {}
    silent = sorted(p for p in strongest if scopes[p]["load"] is None)
    busy = sorted(
        p for p in strongest if scopes[p]["load"] and scopes[p]["load"]["quiet_at_start"] is False
    )
    untold = sorted(
        p for p in strongest if scopes[p]["load"] and scopes[p]["load"]["quiet_at_start"] is None
    )
    repeat = rr.compare([(p, fresh_bodies[p]) for p in strongest]) if len(strongest) > 1 else None
    repeat_packets = rea.packets_at(repo, at)
    whole_hosted = [
        h for h in hosted if h["holds"] and h["class"] in WHOLE and h["conclusion"] == "success"
    ]
    not_whole = [k for k, v in kinds.items() if v["strongest_class"] not in WHOLE]
    # A record in the tree of a commit cannot be of that commit's whole content (D230).
    impossible = sorted(
        p for v in kinds.values() if v["strongest_class"] in WHOLE for p in v["strongest"]
    )
    once = [k for k, v in kinds.items() if v["attempts_in_strongest_class"] < 2]
    claims = {
        "held": (
            status["ok"],
            "every kind has a record that holds and passed"
            if status["ok"]
            else (
                "not a holder"
                if not status["is_holder"]
                else f"no record that holds and passed: {', '.join(status['missing'])}"
            ),
        ),
        "exact": (
            status["ok"] and not not_whole and not impossible,
            "a record in the tree reads as of the whole content of the commit that holds "
            f"it, which no run of that commit can have written: {', '.join(impossible)}"
            if impossible
            else f"not of the whole content: {', '.join(not_whole)}"
            if not_whole
            else "every kind's strongest record is of the whole content",
        ),
        "clone-dataset-step": (
            dataset["ran_in_a_clone"],
            "a report that holds ran `dataset` and it passed"
            if dataset["ran_in_a_clone"]
            else "no report that holds ran `dataset`",
        ),
        "clone-dataset-exact": (
            bool(dataset["exact_in"]),
            "a report that holds built in its clone the dataset the manifest names, and "
            "every check of the dry run there passed"
            if dataset["exact_in"]
            else "; ".join(
                f"{Path(p).name}: {'; '.join(why)}" for p, why in dataset["not_exact"].items()
            )
            or "no report that holds ran `dataset`",
        ),
        "dataset-dry-run": (
            dry["passed"] and dry["of_the_release_commit"],
            "the rehearsal holds a dry run that would upload, of the commit released"
            if dry["passed"] and dry["of_the_release_commit"]
            else "the rehearsal holds no dry run that would upload, of the commit released",
        ),
        "hosted-at-holder": (
            bool(whole_hosted),
            f"{len(whole_hosted)} hosted run(s) of this content concluded success"
            if whole_hosted
            else "no hosted run of this content is on file",
        ),
        "repeated": (
            not once,
            f"one record in its strongest class: {', '.join(once)}"
            if once
            else "every kind has two records in its strongest class",
        ),
        "repeated-agree": (
            bool(repeat) and repeat["verdict"] == "agree",
            f"{repeat['verdict']}: {repeat['why']}"
            + (f"; load: {repeat['load']['word']}" if "load" in repeat else "")
            if repeat
            else "fewer than two reports of a clone in the strongest class: nothing to compare",
        ),
        "load-disclosed": (
            bool(strongest) and not silent,
            "no report of a clone that holds and passed"
            if not strongest
            else f"no reading of the load in: {', '.join(Path(p).name for p in silent)}"
            if silent
            else "every report in the strongest class holds the load before its first step",
        ),
        "quiet-start": (
            bool(strongest) and not silent and not busy and not untold,
            "no report of a clone that holds and passed"
            if not strongest
            else f"not quiet at the start by the report's rule: "
            f"{', '.join(Path(p).name for p in busy)}"
            if busy
            else "not told: "
            + ", ".join(Path(p).name for p in [*silent, *untold])
            + " hold no reading that the rule can be asked of"
            if silent or untold
            else "every report in the strongest class was quiet at the start by its rule",
        ),
    }
    claims = {name: claims[name] for name in CLAIMS}
    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "ref": head,
        "read_at": at,
        "observation_commits_walked_over": over,
        "is_holder": status["is_holder"],
        "releases": status["releases"],
        "kinds": kinds,
        "impossible_in_tree": impossible,
        "hosted": hosted,
        "hosted_of_this_content": [h["path"] for h in whole_hosted],
        "rehearsal_dry_run": dry,
        "dataset_step": dataset,
        "repeat": repeat,
        # Process metadata only (D295): an external reference in a packet is not an
        # attempt, is not scanned as a run record, and changes no claim above.
        "repeat_agreement_packets": repeat_packets,
        "machines": "not told by the records: none holds a host name. `environments` is "
        "what each holds. A hosted run is of GitHub's machines.",
        "claims": {name: {"true": bool(t), "why": why} for name, (t, why) in claims.items()},
        "next": {name: NEXT[name] for name, (t, _) in claims.items() if not t},
    }


def _env(e: dict) -> str:
    return f"{e['system']} {e['arch']}" + (f", Python {e['python']}" if e["python"] else "")


def lines(r: dict) -> list[str]:
    out = [
        f"completeness: {r['ref'][:12]} "
        + (f"is a holder of {r['releases'][:12]}" if r["is_holder"] else "is not a holder")
    ]
    if r["observation_commits_walked_over"]:
        out.append(
            f"completeness:   read at the holder {r['read_at'][:12]}; "
            f"{len(r['observation_commits_walked_over'])} commit(s) of observations above it "
            "add nothing a run reads (D201)"
        )
    for kind, k in r["kinds"].items():
        if not k["strongest"]:
            out.append(f"completeness: {kind}: no record that holds and passed")
            continue
        u = k["unseen"]
        out.append(
            f"completeness: {kind}: {k['strongest_class']}, of "
            f"{', '.join(c[:12] for c in k['commits'])}; "
            f"{k['attempts_in_strongest_class']} record(s) in that class, "
            f"{k['counting']} that hold and passed in all; "
            f"{'; '.join(sorted({_env(e) for e in k['environments']}))}"
        )
        if k["strongest_class"] == "evidence-only":
            out.append(
                f"completeness:   not seen by the run: {len(u['records'])} record(s), "
                f"{len(u['documents'])} document(s) ({', '.join(u['documents'])}), "
                f"{len(u['code'])} file(s) of code ({', '.join(u['code']) or 'none'})"
            )
        if k["strongest_class"] == "inputs-equal":
            out.append(
                f"completeness:   {u['other_paths']} other path(s) moved since the run, "
                "none the kind reads"
            )
        for path, s in (k.get("reports") or {}).items():
            what = f"completeness:   {path}: {len(s['scope'])} steps"
            if s["not_requested"]:
                what += f", not asked for: {', '.join(s['not_requested'])}"
            if s["resumed"]:
                what += f", taken up {s['resumed']} time(s)"
            if s["headline_outcome"]:
                what += f"; repro-headline ended `{s['headline_outcome']}`"
            out.append(what)
            load = s.get("load")
            if load is None:
                out.append("completeness:     load: the report says nothing of it (before D253)")
            else:
                word = {True: "quiet", False: "not quiet", None: "not told"}[load["quiet_at_start"]]
                most = (load.get("rule") or {}).get("quiet_start_load_1m_per_cpu_at_most")
                out.append(
                    f"completeness:     load: {load['before']} before the first step on "
                    f"{load['cpus']} processor(s), {word} at the start (at most {most} for "
                    f"each); greatest one-minute reading at a step's start or end "
                    f"{load['greatest_step_reading_1m']}, which holds the run's own work"
                )
            for text in s.get("disclosed") or []:
                out.append(f"completeness:     said of the machine, and shown by nothing: {text}")
    d = r["dataset_step"]
    if d["ran_in_a_clone"]:
        out.append("completeness: the `dataset` step ran in a clone and passed")
        for p in d["exact_in"]:
            out.append(
                f"completeness:   {p}: the clone built the dataset the manifest names "
                "(by hash without the card), and every check of the dry run passed"
            )
        for p, why in d["not_exact"].items():
            out += [f"completeness:   {p}: not shown to be exact: {w}" for w in why]
        for p, same in d["tests_line_same_as_the_rehearsals"].items():
            out.append(
                f"completeness:   {p}: the dataset tests counted in the clone are "
                f"{'' if same else 'not '}what the rehearsal's dry run counted"
            )
    else:
        out.append(
            "completeness: the `dataset` step ran in no clone. Its commands, and what ran them:"
        )
        for part in d["parts"]:
            out.append(f"completeness:   {part['command']}")
            for by in part["also_run_by"] or ["nothing on file"]:
                out.append(f"completeness:     {by}")
        for what in d["not_shown"]:
            out.append(f"completeness:   not shown by any record: {what}")
    n = len(r["hosted_of_this_content"])
    out.append(
        f"completeness: hosted runs on file: {len(r['hosted'])}; of this content and "
        f"concluded success: {n}"
        + (f" ({', '.join(Path(p).stem for p in r['hosted_of_this_content'])})" if n else "")
    )
    if r.get("repeat"):
        out += [f"completeness: {line}" for line in rr.lines(r["repeat"])]
    for p in r.get("repeat_agreement_packets") or []:
        out.append(
            f"completeness: repeat agreement packet {p['path']}: {p['verdict']} of "
            f"{p['artifacts']} external artifact reference(s), chain {str(p['chain_id'])[:12]}; "
            "process metadata only, never an attempt, and counted for no claim"
            + (
                ""
                if p["schema_ok"] and p.get("shape_ok", True) and p["self_hash_ok"]
                else "; PACKET DOES NOT READ CLEANLY"
            )
        )
    out.append(f"completeness: machines: {r['machines']}")
    for name, c in r["claims"].items():
        out.append(f"completeness: {'yes' if c['true'] else 'no ':<3} {name}: {c['why']}")
    for name, step in r["next"].items():
        out.append(f"completeness: for {name}: {step}")
    return out


# The block of the document ---------------------------------------------------------------


def block(r: dict) -> str:
    body = [
        BEGIN,
        "",
        f"`uv run python scripts/evidence_completeness.py --ref {r['ref'][:12]}`, unedited:",
        "",
        "```",
        *[re.sub(r"^completeness: ?", "", line) for line in lines(r)],
        "```",
        "",
        END,
    ]
    return "\n".join(body)


def doc_block(text: str) -> str | None:
    if text.count(BEGIN) != 1 or text.count(END) != 1 or text.index(BEGIN) > text.index(END):
        return None
    return text[text.index(BEGIN) : text.index(END) + len(END)]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--ref", default="HEAD")
    ap.add_argument("--json", action="store_true")
    ap.add_argument(
        "--require", default="held", help=f"comma-separated claims; of {', '.join(CLAIMS)}"
    )
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--doc", action="store_true", help=f"rewrite the block for {DOC_REF[:12]}")
    mode.add_argument("--check", action="store_true", help="fail if the block is not current")
    args = ap.parse_args(argv)
    try:
        if args.doc or args.check:
            if ev.resolve(ROOT, DOC_REF) is None:
                raise CompletenessError(f"{DOC_REF[:12]} is not in this clone")
            text = DOC.read_text()
            old, new = doc_block(text), block(report(ROOT, DOC_REF))
            if old is None:
                raise CompletenessError(f"{DOC.name} has not one generated block")
            if args.check:
                same = old == new
                print(f"completeness: the block of {DOC.name} is {'' if same else 'not '}current")
                return 0 if same else 1
            DOC.write_text(text.replace(old, new))
            return 0
        wanted = [w for w in args.require.split(",") if w]
        unknown = [w for w in wanted if w not in CLAIMS]
        if unknown:
            raise CompletenessError(f"not a claim: {', '.join(unknown)} (of {', '.join(CLAIMS)})")
        r = report(ROOT, args.ref)
    except (CompletenessError, ev.EvidenceError, rh.HolderError) as e:
        print(f"completeness: {e}", file=sys.stderr)
        return 2
    print(json.dumps(r, indent=1) if args.json else "\n".join(lines(r)))
    failed = [w for w in wanted if not r["claims"][w]["true"]]
    if failed and not args.json:
        print(f"completeness: asked for and not true: {', '.join(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
