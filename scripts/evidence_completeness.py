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
                       named, and the claim is false (D227;
                       scripts/evidence_out_of_tree.py reads a report kept outside).
  clone-dataset-step   a report of a clone that holds and passed ran `dataset`.
  dataset-dry-run      the holder's own rehearsal (artifacts/release/rehearsal.json) holds
                       a dry run of the publisher that would upload, of the commit the
                       ref releases. It is what stands in for the step above, and it is
                       not the same thing: see DATASET_NOT_SHOWN.
  hosted-at-holder     a hosted run of the validate workflow, concluded `success`, of a
                       commit with the ref's content (the holder or a holder beside it).
                       The one record here that is of another machine by what it is.
  repeated             every kind has two records in its strongest class. One attempt
                       says that the run can pass; two say that it does again.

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
    "dataset-dry-run",
    "hosted-at-holder",
    "repeated",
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
# The step that makes a claim true, for the one who integrates. The first holder is H1 of
# D202's order, where the runs are made; the last is H2.
NEXT = {
    "held": "`make release-evidence-plan` says which run is missing and where HEAD is in the order",
    "exact": "not to be had in the tree (D202). Out of the tree: at the last holder, "
    "`uv run python scripts/fresh_clone_repro.py --lanes "
    "--report FILE` with FILE outside the clone, and the report named, with its SHA-256, "
    "in the integration's own report; `make evidence-out-of-tree FILES=FILE` reads it and "
    "writes that receipt (D227)",
    "clone-dataset-step": "at the first holder, `make release-evidence-run "
    "KIND=repro-fresh RELEASE_EVIDENCE_ARGS=--with-dataset` in place of the run without "
    "it (the dataset group needs the network)",
    "dataset-dry-run": "`make release-holder` without `--no-dry-run`: the rehearsal "
    "then holds the publisher's dry run of the commit it releases",
    "hosted-at-holder": "send the last holder, wait for its run of validate.yml, then "
    "`make post-holder-record RUN=<id>` (D201): the holder stays a holder",
    "repeated": "a second report of the same holder, made again or on another machine "
    "(`uv run python scripts/fresh_clone_repro.py --ref <first holder> --lanes --report "
    "tests/fixtures/repro/fresh_clone_<name>_<short>.json`), in the same commit of "
    "evidence; `collect` copies one attempt of a kind and names the others, so the "
    "second file is added by hand and registered like the first; a report kept outside "
    "the tree is read with the records by `make evidence-out-of-tree` (D227)",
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
        "resumed": body.get("resumed") or 0,
        "headline_outcome": headline.get("outcome"),
        "lanes": bool(body.get("lanes")),
    }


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


def dataset_step(repo: Path, at: str, fresh: dict, dry: dict, profile: dict) -> dict:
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
    return {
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
    dataset = dataset_step(repo, at, kinds["repro-fresh"], dry, kinds["dataset-profile"])
    whole_hosted = [
        h for h in hosted if h["holds"] and h["class"] in WHOLE and h["conclusion"] == "success"
    ]
    not_whole = [k for k, v in kinds.items() if v["strongest_class"] not in WHOLE]
    # A record in the tree of a commit cannot be of that commit's whole content (D227).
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
    }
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
    d = r["dataset_step"]
    if d["ran_in_a_clone"]:
        out.append("completeness: the `dataset` step ran in a clone and passed")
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
