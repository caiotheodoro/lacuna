#!/usr/bin/env python3
"""The one-share record of the dataset tests is a record of another tree: what the owner
can do about it, with what each choice costs and what evidence it leaves (D254).

    (default)        rewrite docs/PROFILE-ONE-SHARE-DECISION.md and say what holds now
    --check          run nothing, write nothing: fail if the page is not what the records,
                     and the files that name the record, give
    --json           the facts the page is written from, and the live answer
    --refresh        the plan of a refresh at this tree: what is asked first, the command,
                     what is written; runs nothing
    --refresh --run  the refresh itself: the dataset tests twice in one share (long)

`artifacts/dataset_tests/profile_one_share.json` (D220) is a second record of the dataset
tests, timed, made at `3dfca81` in one share. It stands beside
`artifacts/dataset_tests/profile_eight_shares.json`, of the same hashed files (D225), and
`artifacts/dataset_tests/repeat.json` is arithmetic on the two. The hashed files have
moved since, `artifacts/dataset_tests/profile.json` is a later record of the later files,
and by D203's rule the one-share record is stale. D242 says of it "a stale one fails
nothing and is not asked for"; the verifier of the twelfth wave listed it as stale. Nothing
decided what is done with it. This script decides nothing either. It writes the choices
down, each with figures read from the records on file and with the files a choice would
touch, found in the tree and not typed.

What the page holds is fixed by committed files: the three records, the comparison, and
which files name the record. Whether a record is a record of the tree in front of you is
never stored (D203): it is computed and printed, and the page names the command.

The refresh moves no hashed file, adds no file and renames none: the record on file
(`profile.json`) is copied, byte for byte, over `profile_eight_shares.json`; the profiler
is run with LACUNA_DATASET_TESTS_SHARDS=1 into a scratch directory inside the git
directory; and only if that record agrees with itself, was made in one share and hashes
the same files as the record on file are the three files of the tree written, the
comparison by its own script. It is refused, with nothing run, unless the tree is at a
clean commit and the record on file is current for it. The two records it replaces stay
in the history.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_dataset  # noqa: E402
import dataset_tests_profile as profile  # noqa: E402
import dataset_tests_profile_doc as profile_doc  # noqa: E402
import dataset_tests_profile_repeat as repeat  # noqa: E402
import dataset_tests_profile_staleness as staleness  # noqa: E402
import evidence_growth_policy as egp  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D254"
DIR = "artifacts/dataset_tests"
ONE_SHARE = f"{DIR}/profile_one_share.json"
PAIRED = f"{DIR}/profile_eight_shares.json"
ON_FILE = f"{DIR}/profile.json"
REPEAT = f"{DIR}/repeat.json"
PAGE = "docs/PROFILE-ONE-SHARE-DECISION.md"
NEEDLE = "profile_one_share"
KINDS = ("memo", "no_memo")
# The limit D220's run was given: one share does not end inside the publisher's default.
REFRESH_TIMEOUT_S = "21600"
SCRATCH = "profile-one-share-refresh"
REFUSED_EXIT = 2
OPTIONS = ("keep-dated", "refresh", "remove")
# Sentences written by hand that name the commits of the two records now on file; a
# refresh makes them false, and no script rewrites them.
BY_HAND_AFTER_A_REFRESH = (
    "docs/REPRODUCE.md",
    "scripts/dataset_tests_profile_repeat.py",
    "Makefile",
)


def _read(rel: str, root: Path = ROOT) -> dict:
    return egp.read_json_representation(root / rel)


def _sha(rel: str, root: Path = ROOT) -> str:
    return hashlib.sha256(egp.read_json_payload(root / rel)[0]).hexdigest()


def _git(*args: str, root: Path = ROOT) -> list[str] | None:
    try:
        got = subprocess.run(
            ["git", *args], cwd=root, capture_output=True, text=True, timeout=120, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if got.returncode not in (0, 1):
        return None
    return [line for line in got.stdout.splitlines() if line]


def about(rel: str, root: Path = ROOT) -> dict:
    """What a record says of itself, by run: nothing here is measured or judged."""
    body = _read(rel, root)
    runs = {}
    for name in KINDS:
        run = (body.get("runs") or {}).get(name)
        runs[name] = run and {
            "shards": run["shards"],
            "collected": run["collected"],
            "passed": run["passed"],
            "skipped": run["skipped"],
            "cpu_s": run["cpu_s"],
            "wall_s": run["wall_s"],
            "timeout_s": run["timeout_s"],
            "finished_inside_default_timeout": run.get("finished_inside_default_timeout"),
            "load_average_1m_at_start": round(run["load_average_1m_at_start"], 2),
            "waited_for_quiet": run.get("waited_for_quiet"),
        }
    return {
        "path": rel,
        "sha256": _sha(rel, root),
        "commit": body.get("commit"),
        "written_utc": body.get("written_utc"),
        "default_timeout_s": body.get("default_timeout_s"),
        "cpus": (body.get("machine") or {}).get("cpus"),
        "record_problems": profile.record_problems(body),
        "runs": runs,
    }


def _moved(a: dict, b: dict) -> list[str]:
    x, y = a.get("inputs") or {}, b.get("inputs") or {}
    return sorted(k for k in set(x) | set(y) if x.get(k) != y.get(k))


def _tests(body: dict) -> set[str]:
    return set(body["runs"]["memo"]["per_test"])


def naming(root: Path = ROOT) -> list[dict] | None:
    """The files of the tree that name the record, with what each is to the profile.
    Git answers (ignored files are not read); None where it cannot. A compressed JSON
    envelope names it where its exact payload does. The page is not counted: it would
    name itself."""
    found = _git("grep", "-l", "--untracked", "-I", "-F", NEEDLE, "--", ".", root=root)
    if found is None:
        return None
    names = set(found)
    packed = set()
    for schema in sorted(egp.COMPRESSED_SCHEMAS):
        hits = _git("grep", "-l", "--untracked", "-I", "-F", schema, "--", ".", root=root)
        if hits is None:
            return None
        packed.update(hits)
    for rel in packed:
        try:
            payload = egp.decode_compressed((root / rel).read_text(), rel).decode()
        except (OSError, UnicodeDecodeError, egp.PolicyError):
            continue
        if NEEDLE in payload:
            names.add(rel)
    out = []
    for rel in sorted(names - {PAGE}):
        out.append({"path": rel, "hashed_by_the_profile": rel in profile.INPUTS})
    return out


def facts(root: Path = ROOT) -> dict:
    """Everything the page says, from files on disk. No answer about the tree's commit."""
    one, paired, on_file = (_read(r, root) for r in (ONE_SHARE, PAIRED, ON_FILE))
    refused_with_paired = repeat.refusals(paired, one)
    comparison_is_the_records = None
    dealt = None
    if not refused_with_paired:
        got = repeat.comparison(paired, one, root / PAIRED, root / ONE_SHARE)
        comparison_is_the_records = egp.read_json_representation(root / REPEAT) == got
        dealt = {k: got["dealt_again"][k]["one_share_over_dealt"] for k in KINDS}
    moved = _moved(on_file, one)
    one_tests, now_tests = _tests(one), _tests(on_file)
    one_row = next(r for r in profile_doc.other_share_counts(on_file) if r["shares"] == 1)
    names = naming(root)
    return {
        "decision": DECISION,
        "records": {
            "one_share": about(ONE_SHARE, root),
            "paired": about(PAIRED, root),
            "on_file": about(ON_FILE, root),
        },
        "one_share_and_paired": {
            "refusals": refused_with_paired,
            "same_hashed_inputs": not _moved(paired, one),
            "comparison": REPEAT,
            "comparison_is_what_the_two_give": comparison_is_the_records,
            "one_share_over_dealt": dealt,
        },
        "one_share_and_on_file": {
            "hashed_inputs_that_differ": moved,
            "hashed_inputs": len(profile.INPUTS),
            "tests_only_in_one_share": len(one_tests - now_tests),
            "tests_only_on_file": len(now_tests - one_tests),
            "tests_in_both": len(one_tests & now_tests),
            "comparison_would_be_refused": bool(repeat.refusals(on_file, one)),
        },
        "on_file_dealt_to_one_share": {
            "what": "arithmetic on the rows of the record on file "
            "(scripts/dataset_tests_profile_doc.py, other_share_counts); not run",
            "memo_rows_cpu_s": one_row["memo_rows_greatest_share_cpu_s"],
            "no_memo_rows_cpu_s": one_row["no_memo_rows_greatest_share_cpu_s"],
            "limit_over_collection_plus_no_memo_rows": one_row[
                "limit_over_collection_plus_no_memo_rows"
            ],
        },
        "naming": names,
        "hashed_files_that_name_it": None
        if names is None
        else [n["path"] for n in names if n["hashed_by_the_profile"]],
    }


def live(root: Path = ROOT) -> dict:
    """What holds at the working tree now. Never written to the page (D203)."""
    out = {}
    for key, rel in (("one_share", ONE_SHARE), ("paired", PAIRED), ("on_file", ON_FILE)):
        answer = staleness.status(_read(rel, root), record=rel)
        out[key] = {
            "path": rel,
            "verdict": answer["verdict"],
            "record_commit": answer["record_commit"],
            "tree_commit": answer["tree_commit"],
            "reasons": answer["reasons"],
        }
    return out


def _secs(run: dict | None) -> str:
    if not run:
        return "not run"
    return f"{run['cpu_s']} processor s, {run['wall_s']} wall s"


def _record_row(name: str, a: dict) -> str:
    memo, no_memo = a["runs"]["memo"], a["runs"]["no_memo"]
    inside = (
        "not run"
        if not no_memo
        else ("yes" if no_memo["finished_inside_default_timeout"] else "no")
    )
    return (
        f"| {name} | `{a['path']}` | `{a['commit']}` | {a['written_utc']} | {memo['shards']} | "
        f"{memo['collected']} | {memo['passed']} | {_secs(memo)} | {_secs(no_memo)} | {inside} |"
    )


def page(f: dict) -> str:
    one, paired, on_file = (f["records"][k] for k in ("one_share", "paired", "on_file"))
    pair, cur, dealt = (
        f["one_share_and_paired"],
        f["one_share_and_on_file"],
        f["on_file_dealt_to_one_share"],
    )
    hashed = f["hashed_files_that_name_it"]
    names = f["naming"]
    om, on = one["runs"]["memo"], one["runs"]["no_memo"]
    waited = [w for w in (om["waited_for_quiet"], on["waited_for_quiet"]) if w]
    lines = [
        "# The one-share record of the dataset tests: a decision for the owner",
        "",
        "<!-- Generated by scripts/profile_one_share_decision.py "
        "(`make dataset-tests-one-share-decision`). Do not edit by hand. -->",
        "",
        f"Post hoc ({f['decision']}). Written by a script an AI assistant wrote; the owner has "
        "not chosen. No result, estimator, table or sentence of the paper is touched by any "
        "choice below: these are records about how long the dataset's own checks take.",
        "",
        "## What is on file",
        "",
        "| | file | commit | written (UTC) | shares | tests | passed | with the memo | "
        "without the memo | without the memo, inside the publisher's default limit |",
        "|---|---|---|---|---|---|---|---|---|---|",
        _record_row("the one-share record", one),
        _record_row("the record it is read against", paired),
        _record_row("the record on file", on_file),
        "",
        "Every figure in the table is the named record's own. Wall seconds are of one shared "
        "machine at the load the record gives, and are not a property of the tests.",
        "",
        f"- The one-share record and the record it is read against hash the same files: "
        f"{'yes' if pair['same_hashed_inputs'] else 'no'}. `{pair['comparison']}` is what the "
        f"two give: {_yes(pair['comparison_is_what_the_two_give'])}.",
        "- The one-share record and the record on file differ in "
        f"{len(cur['hashed_inputs_that_differ'])} of the {cur['hashed_inputs']} files a record "
        "holds a hash of"
        + (
            ": " + ", ".join(f"`{p}`" for p in cur["hashed_inputs_that_differ"])
            if cur["hashed_inputs_that_differ"]
            else ""
        )
        + f". {cur['tests_in_both']} tests are in both, {cur['tests_only_on_file']} only in the "
        f"record on file, {cur['tests_only_in_one_share']} only in the one-share record.",
        "- `scripts/dataset_tests_profile_repeat.py` would "
        + ("refuse" if cur["comparison_would_be_refused"] else "not refuse")
        + " to read the one-share record against the record on file"
        + (": they are records of different tests." if cur["comparison_would_be_refused"] else "."),
        "- So the one-share record is a record of the tree of its commit and of no later tree "
        "in which one of those files moved. By D203's rule that is a stale record. Whether it "
        "is stale for the tree in front of you is computed, never stored: "
        "`make dataset-tests-one-share-decision` prints it, and so does "
        "`make dataset-records-status`.",
        "",
        "## What was not decided",
        "",
        "D220 committed the record as a repeat. D225 kept its pair under another name when the "
        'profile was run again. D242 gave it the status "a stale one fails nothing and is not '
        'asked for". The verifier of the twelfth wave listed it as stale. No entry says whether '
        "it is to be kept as a dated record, made again, or removed. Until the owner chooses, "
        "the tree is in the first state below, and from "
        f"{f['decision']} on the status commands say that a choice is open.",
        "",
        "## The choices",
        "",
        "### `keep-dated`: keep the three files as the record of one repeat at those commits",
        "",
        "- Cost: nothing is run and no file moves.",
        f"- What the tree then holds: one measured run in one share, of {om['collected']} tests "
        f"at `{one['commit']}`; the record on file is of {on_file['runs']['memo']['collected']} "
        f"tests at `{on_file['commit']}`. No run in one share exists of the tests the tree runs "
        "now.",
        f"- What stays unmeasured: for the record on file, one share is arithmetic on its rows "
        f"({dealt['memo_rows_cpu_s']} processor s from the rows with the memo, "
        f"{dealt['no_memo_rows_cpu_s']} from the rows without; `{ON_FILE}`, dealt by "
        '`other_share_counts`), marked "not run" in `docs/REPRODUCE.md`. The earlier repeat '
        f"measured one share at {_ratio(pair, 'memo')} of such a figure with the memo and "
        f"{_ratio(pair, 'no_memo')} without (`{REPEAT}`, `dealt_again`): one repeat on one "
        "shared machine, no verdict, and of other tests. It is not a correction to apply to "
        "the figures of the record on file.",
        "- What it leaves: `make dataset-records-status` goes on printing STALE for this "
        "record at every later tree. That is true and fails nothing.",
        "",
        "### `refresh`: time the tests of this tree in one share and read that against the "
        "record on file",
        "",
        "- Command: `make dataset-tests-one-share-refresh` prints the plan and runs nothing; "
        "`make dataset-tests-one-share-refresh ONE_SHARE_ARGS=--run` runs it.",
        "- Asked first, and refused with nothing run otherwise: the tree is at a clean commit, "
        "and the record on file is current for it (D203). A repeat needs a record of the same "
        "hashed files to stand beside; if the record on file is stale, that profile is owed "
        "first (D202's order).",
        f"- Cost: the dataset tests twice in one pytest process. Not forecast here. The only "
        f"measured run of that kind is the one-share record: {_secs(om)} with the memo and "
        f"{_secs(on)} without, {om['collected']} tests, one-minute load "
        f"{om['load_average_1m_at_start']} and {on['load_average_1m_at_start']} at the start on "
        f"{one['cpus']} processors"
        + (
            f", after waiting {waited[0]['waited_s']:g} s before each run for a load that "
            "did not fall"
            if waited and not any(w["found"] for w in waited)
            else ""
        )
        + ". The run without the memo did"
        + ("" if on["finished_inside_default_timeout"] else " not")
        + f" end inside the publisher's default limit of {one['default_timeout_s']} s, so the "
        f"refresh is given LACUNA_DATASET_TESTS_TIMEOUT={REFRESH_TIMEOUT_S} as that run was.",
        f"- What is written, and only after the new record agrees with itself, was made in one "
        f"share and hashes the files of the record on file: `{ON_FILE}` copied byte for byte "
        f"over `{PAIRED}`; the new record over `{ONE_SHARE}`; `{REPEAT}` by its own script. "
        "No file a record holds a hash of moves, no file is added or renamed, so the record on "
        "file stays current and the list of the dataset's files does not change.",
        f"- What leaves the tree: the bytes of the records of `{paired['commit']}` and "
        f"`{one['commit']}` and their comparison. They stay in the history; D220 and D225 "
        "describe them.",
        "- What is owed by hand after it: the new record is committed after the commit it "
        "names; the sentences that name the two commits are written again ("
        + ", ".join(f"`{p}`" for p in BY_HAND_AFTER_A_REFRESH)
        + "); this page is generated again; a decision entry; then the release holder, as after "
        "any commit (D148).",
        "- What it does not buy: the one-share record is not registered as evidence of a "
        "release (D202's kind reads the record on file alone), so `repeated` of "
        "`docs/EVIDENCE-COMPLETENESS.md` does not change. And it goes stale again with the "
        "next commit that moves a hashed file, together with the record on file.",
        "",
        "### `remove`: take the repeat out of the tree",
        "",
        f"- What goes: `{ONE_SHARE}`, `{PAIRED}`, `{REPEAT}`, "
        "`scripts/dataset_tests_profile_repeat.py`, its tests, the Makefile targets, and "
        "every mention."
        + (
            " Git cannot be asked in this copy which files name the record."
            if names is None
            else f" {len(names)} files name the record now (this page not counted): "
            + ", ".join(f"`{n['path']}`" for n in names)
            + "."
        ),
    ]
    if hashed:
        lines.append(
            f"- Cost: {len(hashed)} of those are files the record on file holds a hash of ("
            + ", ".join(f"`{p}`" for p in hashed)
            + "): the builder and the validator must place every file under `artifacts/`, "
            "and taking the rows out moves them. By D203 the record on file is then stale and "
            "the dataset tests are timed again in the publisher's shares at the final tree "
            f"(the record on file took {on_file['runs']['memo']['wall_s']} and "
            f"{on_file['runs']['no_memo']['wall_s'] if on_file['runs']['no_memo'] else 'no'} "
            "wall s for its two runs on a shared machine), then the dry-run record, then the "
            "release holder (`make dataset-records-status DATASET_RECORDS_ARGS=--plan` gives "
            "the order)."
        )
    elif hashed is not None:
        lines.append(
            "- Cost: none of those is a file the record on file holds a hash of; the removal "
            "moves no record but the release records."
        )
    lines += [
        "- What the tree loses: the only measured run in one share and the only repeat of the "
        "profile. D220's entry would point at files of the history. The arithmetic for other "
        "counts of shares in `docs/REPRODUCE.md` would stand with no measured run beside it.",
        "- A middle form, the files renamed after their commits: the same cost, since a "
        "renamed file is a row moved in the same two tables.",
        "",
        "## Not a recommendation the owner has read",
        "",
        "The script's author would keep the dated pair now (`keep-dated`), run `refresh` only "
        "at an integration that has just made the record on file current on a machine that is "
        "otherwise idle, and not remove. The reasons are the costs above: a removal buys "
        "nothing a reader needs and costs a long run; a refresh on a loaded machine is one "
        "more record whose wall seconds are the machine's. This is an AI assistant's reading "
        "and it changes nothing until the owner writes a choice into `docs/DECISIONS.md`.",
        "",
    ]
    return "\n".join(lines)


def _yes(value: bool | None) -> str:
    return (
        "not asked (the two are not read against each other)"
        if value is None
        else ("yes" if value else "no")
    )


def _ratio(pair: dict, name: str) -> str:
    got = (pair["one_share_over_dealt"] or {}).get(name)
    return "an unknown share" if got is None else f"{got}"


def said(f: dict, now: dict) -> list[str]:
    out = []
    for key in ("one_share", "paired", "on_file"):
        row = now[key]
        out.append(
            f"one-share: {row['path']}, of {row['record_commit']}, is "
            f"{row['verdict'].upper()} for the working tree at {row['tree_commit']}"
        )
    pair = f["one_share_and_paired"]
    out.append(
        "one-share: the record and the one it is read against hash the same files: "
        f"{pair['same_hashed_inputs']}; {REPEAT} is what the two give: "
        f"{pair['comparison_is_what_the_two_give']}"
    )
    if now["one_share"]["verdict"] == "current":
        out.append("one-share: the record is a record of this tree; no choice is owed while it is")
    else:
        out.append(
            f"one-share: an owner choice is open ({DECISION}): {', '.join(OPTIONS)}. {PAGE} "
            "gives what each costs and leaves; until one is written into docs/DECISIONS.md "
            "the tree is in `keep-dated`"
        )
    return out


# ---------------------------------------------------------------------------- refresh


def scratch_dir(root: Path = ROOT) -> Path | None:
    got = _git("rev-parse", "--absolute-git-dir", root=root)
    return Path(got[0]) / SCRATCH if got else None


def preflight(
    root: Path = ROOT, commit: str | None = None, on_file_status: dict | None = None
) -> list[str]:
    """Why a refresh is not run; empty if it may be."""
    found = []
    commit = build_dataset.git_commit() if commit is None else commit
    if commit == "unknown" or commit.endswith("-dirty"):
        found.append(
            f"the tree is at {commit!r}, not a clean commit: the record would be of no commit"
        )
    body = _read(ON_FILE, root)
    answer = staleness.status(body, record=ON_FILE) if on_file_status is None else on_file_status
    if answer["verdict"] != "current":
        found.append(
            f"{ON_FILE} is {answer['verdict']} for this tree: a repeat needs a record of the "
            "same hashed files to stand beside, and that profile is owed first (D202, D203)"
        )
    if not (body.get("runs") or {}).get("no_memo"):
        found.append(f"{ON_FILE} holds no run without the memo: the comparison reads both")
    if scratch_dir(root) is None:
        found.append("git gives no directory to keep the run's files outside the tree")
    return found


def command(out: Path, progress: Path, extra: list[str]) -> tuple[list[str], dict[str, str]]:
    env = {
        "LACUNA_DATASET_TESTS_SHARDS": "1",
        "LACUNA_DATASET_TESTS_TIMEOUT": os.environ.get(
            "LACUNA_DATASET_TESTS_TIMEOUT", REFRESH_TIMEOUT_S
        ),
    }
    argv = [
        sys.executable,
        "scripts/dataset_tests_profile.py",
        "--out",
        str(out),
        "--progress",
        str(progress),
        *extra,
    ]
    return argv, env


def accept(new: dict, on_file: dict) -> list[str]:
    """Why a record just made is not written into the tree; empty if it is."""
    found = [f"the new record: {p}" for p in profile.record_problems(new)]
    if found:
        return found
    return repeat.refusals(on_file, new)


def place(new_path: Path, root: Path = ROOT) -> dict:
    """Write the three files of the tree from a record already accepted (`accept`): the
    two records, then the comparison from them as they are on disk, as its own script
    would write it."""
    on_file_bytes, new_bytes = (root / ON_FILE).read_bytes(), new_path.read_bytes()
    refused = repeat.refusals(
        egp.load_json_representation(on_file_bytes.decode(), ON_FILE),
        egp.load_json_representation(new_bytes.decode(), str(new_path)),
    )
    if refused:
        raise ValueError("; ".join(refused))
    (root / PAIRED).write_bytes(on_file_bytes)
    (root / ONE_SHARE).write_bytes(new_bytes)
    body = repeat.comparison(
        _read(PAIRED, root), _read(ONE_SHARE, root), root / PAIRED, root / ONE_SHARE
    )
    (root / REPEAT).write_text(repeat.text(body))
    return body


def owed() -> list[str]:
    return [
        f"commit {PAIRED}, {ONE_SHARE} and {REPEAT} after the commit the new record names",
        "write again, by hand, the sentences that name the commits of the records replaced: "
        + ", ".join(BY_HAND_AFTER_A_REFRESH),
        "make dataset-tests-one-share-decision   # this page, from the new records",
        "make dataset-tests-profile-repeat-check && make dataset-records-status",
        "a decision entry that says the owner chose `refresh`, and the release holder (D148)",
    ]


def refresh(
    extra: list[str],
    do_run: bool,
    root: Path = ROOT,
    run=subprocess.run,
    refused: list[str] | None = None,
    scratch: Path | None = None,
) -> int:
    """`refused` and `scratch` are asked of the tree unless a test gives them."""
    refused = preflight(root) if refused is None else refused
    scratch = scratch_dir(root) if scratch is None else scratch
    out = (scratch or root / ".git" / SCRATCH) / "profile_one_share.json"
    argv, env = command(out, out.with_name("progress.json"), extra)
    shown = " ".join([*(f"{k}={v}" for k, v in env.items()), "python", *argv[1:]])
    if not do_run:
        print("one-share: the plan of a refresh; nothing is run")
        for line in refused:
            print(f"one-share: it would be refused now: {line}")
        print(f"one-share: would run, from the root of the tree: {shown}")
        print(f"one-share: the run's files are kept in {SCRATCH}/ of the git directory")
        print(
            f"one-share: then, only if the new record agrees with itself, was made in one "
            f"share and hashes the files of {ON_FILE}: copy {ON_FILE} over {PAIRED}, the new "
            f"record over {ONE_SHARE}, and write {REPEAT}"
        )
        for line in owed():
            print(f"one-share: owed after it: {line}")
        return 0
    if refused:
        for line in refused:
            print(f"one-share: refused, nothing was run: {line}")
        return REFUSED_EXIT
    scratch.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    before = profile.input_hashes()
    print(f"one-share: running {shown}", flush=True)
    done = run(argv, cwd=root, env={**os.environ, **env}, check=False)
    if done.returncode != 0 or not out.is_file():
        print(
            f"one-share: the profiler ended with {done.returncode} and "
            f"{'a' if out.is_file() else 'no'} record; nothing in the tree was written. What it "
            f"left is in {SCRATCH}/ of the git directory, and is not a record of a pass"
        )
        return 1
    if profile.input_hashes() != before:
        print("one-share: a hashed file moved while the tests ran; nothing was written")
        return 1
    problems = accept(egp.read_json_representation(out), _read(ON_FILE, root))
    if problems:
        for line in problems:
            print(f"one-share: the new record is not placed: {line}")
        return 1
    body = place(out, root)
    for line in repeat.said(body):
        print(line)
    for line in owed():
        print(f"one-share: owed now: {line}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument(
        "--check",
        action="store_true",
        help="run nothing and write nothing: fail if the page is not what the records give",
    )
    ap.add_argument("--json", action="store_true")
    ap.add_argument(
        "--refresh",
        action="store_true",
        help="print the plan of a refresh at this tree and run nothing",
    )
    ap.add_argument(
        "--run",
        action="store_true",
        help="with --refresh: run it (the dataset tests twice in one share; long)",
    )
    ap.add_argument(
        "profiler_args",
        nargs="*",
        help="with --refresh, after `--`: passed to scripts/dataset_tests_profile.py "
        "(for example --wait-quiet 300)",
    )
    args = ap.parse_args(argv)
    if args.run and not args.refresh:
        ap.error("--run needs --refresh")
    if args.profiler_args and not args.refresh:
        ap.error("arguments for the profiler need --refresh")
    if args.refresh:
        return refresh(args.profiler_args, args.run)
    f = facts()
    text = page(f)
    target = ROOT / PAGE
    if args.json:
        print(json.dumps({"facts": f, "now": live()}, indent=1))
        return 0
    if args.check:
        if not target.is_file() or target.read_text() != text:
            print(f"one-share: {PAGE} is not what the records and the tree give: write it again")
            return 1
        print(f"one-share: {PAGE} is what the records and the tree give")
    else:
        target.write_text(text)
        print(f"one-share: wrote {PAGE}")
    for line in said(f, live()):
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
