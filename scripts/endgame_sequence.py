#!/usr/bin/env python3
"""Orchestrate the integration endgame without executing it here (D362).

This script prepares an outside-tree sequence envelope around the schema-/3 endgame
package, then runs at most one named phase when integration invokes it. It refuses every
phase from ``pre-holder-prediction`` onward unless a machine-checkable certificate says
that the exact final-head serial gate exited 0 at the package's source commit. The
certificate is endpoint custody only: it is not continuous monitoring, not holder
validation, and not release evidence.

  uv run python scripts/endgame_sequence.py prepare OUT --base BASE --branch BRANCH
  uv run python scripts/endgame_sequence.py check OUT
  uv run python scripts/endgame_sequence.py run OUT repair-gates
  uv run python scripts/endgame_sequence.py serial-check OUT

The worker lane that added this machinery ran no endgame phase. Integration owns every
real execution decision and every heavy command.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import hygiene  # noqa: E402
import integration_endgame as ie  # noqa: E402

SCHEMA = "lacuna-endgame-sequence/1"
JOURNAL_SCHEMA = "lacuna-endgame-sequence-journal/1"
SERIAL_SCHEMA = "lacuna-final-head-serial-precondition/1"
CUSTODY_SCHEMA = "lacuna-endgame-sequence-custody/1"
DECISION = "D362"
SEQUENCE_DIR = "sequence"
PLAN_NAME = "sequence-plan.json"
JOURNAL_NAME = "journal.jsonl"
MANIFEST_NAME = "SHA256SUMS"
SERIAL_NAME = "serial-precondition.json"
BOUNDARY = (
    "endpoint custody only; transient edit-and-revert not excluded; no continuous "
    "monitoring, holder validation, release evidence or owner action"
)
HEX40 = re.compile(r"[0-9a-f]{40}\Z")
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
SAFE_REL = re.compile(r"(?:sequence/[A-Za-z0-9._/-]+|sequence-plan\.json)\Z")
MANIFEST_ROW = re.compile(r"([0-9a-f]{64})  ((?:sequence/[A-Za-z0-9._/-]+|sequence-plan\.json))\Z")

# The start-state contract is stated explicitly rather than inferred from prose. The
# source state is C, the integration commit the package was written at. State files are
# outside the tree and are read only as endpoint state; rollback remains the schema-/3
# package's own conservative mechanism.
SOURCE_START = {
    "repair-gates",
    "ordinary-broad-validation",
    "pre-holder-prediction",
    "holder-1",
}
STATE_START = {
    "validate-holder-1": "h1",
    "evidence-runs": "h1",
    "collect": "h1",
    "manual-register": "h1",
    "evidence-commit": "h1",
    "holder-2": "evidence",
    "validate-holder-2": "h2",
    "push-holder-2": "h2",
    "observe-holder-2": "h2",
    "push-observation": "observation",
    "hosted-last-link": "observation",
    "note-last-link": "observation",
    "final-evidence-audit": "observation",
    "integration-counts-block": "observation",
    "integration-report-check": "observation",
}
COMMIT_PHASES = {"holder-1", "evidence-commit", "holder-2", "observe-holder-2"}
# `collect` intentionally leaves release/evidence files uncommitted. The manual
# registration phase and the evidence commit therefore may start with dirty paths, but
# only paths the schema-/3 rollback classifier already recognizes as release/evidence.
DIRTY_EVIDENCE_PHASES = {"manual-register", "evidence-commit"}
CUSTODY_ROW_KEYS = (
    "schema phase log exit started_utc ended_utc wall_seconds head_before head_after "
    "tree_before tree_after clean_before clean_after boundary"
).split()

Runner = Callable[[list[str], Path, Path], int]


class SequenceError(Exception):
    """A fail-closed sequence precondition or custody error."""


def utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def canonical(row: dict) -> bytes:
    return json.dumps(row, sort_keys=True, separators=(",", ":")).encode()


def write_json(path: Path, body: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(body, indent=1, sort_keys=True) + "\n")


def read_json(path: Path, what: str) -> dict:
    try:
        body = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as e:
        raise SequenceError(f"{what} cannot be read: {e}") from e
    if not isinstance(body, dict):
        raise SequenceError(f"{what} is not a JSON object")
    return body


def _git(root: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    if r.returncode:
        raise SequenceError(r.stderr.strip() or f"git {' '.join(args)} failed")
    return r.stdout.strip()


def git_state(root: Path) -> dict:
    head = _git(root, "rev-parse", "HEAD")
    return {
        "head": head,
        "tree": _git(root, "rev-parse", "HEAD^{tree}"),
        "branch": _git(root, "symbolic-ref", "--quiet", "--short", "HEAD"),
        "clean": not _git(root, "status", "--porcelain"),
    }


def environment_facts() -> dict:
    """Non-secret endpoint environment disclosure; never a sterile-machine claim."""
    try:
        load = list(os.getloadavg())
    except (AttributeError, OSError):
        load = None
    return {
        "python_implementation": platform.python_implementation(),
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu_count": os.cpu_count(),
        "load_average": load,
        "boundary": "endpoint facts only; not proof of isolation, sterility or continuous custody",
    }


def environment_facts_sound(value) -> bool:
    return (
        isinstance(value, dict)
        and all(
            isinstance(value.get(key), str) and value[key]
            for key in (
                "python_implementation",
                "python_version",
                "platform",
                "machine",
                "boundary",
            )
        )
        and type(value.get("cpu_count")) is int
        and value["cpu_count"] > 0
        and (
            value.get("load_average") is None
            or (
                isinstance(value.get("load_average"), list)
                and len(value["load_average"]) == 3
                and all(type(x) in (int, float) and x >= 0 for x in value["load_average"])
            )
        )
    )


def phase_ids() -> list[str]:
    return [p["id"] for p in ie.PHASES]


def sequence_dir(out: Path) -> Path:
    return out / SEQUENCE_DIR


def journal_path(out: Path) -> Path:
    return sequence_dir(out) / JOURNAL_NAME


def serial_path(out: Path) -> Path:
    return sequence_dir(out) / SERIAL_NAME


def package_files(out: Path) -> dict:
    files = {}
    for name in ("package.json", "commands.sh"):
        data = (out / name).read_bytes()
        files[name] = {"sha256": sha256_bytes(data), "bytes": len(data)}
    return files


def require_base_ancestor(root: Path, base: str, commit: str) -> None:
    ancestor = subprocess.run(
        ["git", "-C", str(root), "merge-base", "--is-ancestor", base, commit],
        capture_output=True,
    )
    if ancestor.returncode:
        raise SequenceError("the sequence base is not an ancestor of the final integration commit")


def build_plan(root: Path, out: Path) -> dict:
    pkg, problems = ie.read_package(out)
    if problems:
        raise SequenceError("endgame package does not check: " + "; ".join(problems))
    state = git_state(root)
    source = pkg["source"]
    if source["commit"] != state["head"] or source["branch"] != state["branch"]:
        raise SequenceError("the endgame package source is not the clean current HEAD/branch")
    require_base_ancestor(root, source["base"], source["commit"])
    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "purpose": (
            "run the integration endgame in exact order, with the final-head serial gate "
            "as a machine-checked precondition and with durable endpoint custody"
        ),
        "boundary": BOUNDARY,
        "package": {
            "schema": ie.SCHEMA,
            "files": package_files(out),
        },
        "source": {
            "commit": source["commit"],
            "tree": state["tree"],
            "base": source["base"],
            "branch": source["branch"],
        },
        "phase_order": phase_ids(),
        "start_states": {
            "source": sorted(SOURCE_START),
            "state_files": STATE_START,
            "dirty_evidence_files_allowed_only_for": sorted(DIRTY_EVIDENCE_PHASES),
        },
        "serial_precondition": {
            "schema": SERIAL_SCHEMA,
            "phase": "ordinary-broad-validation",
            "command": ie.SERIAL_GATE,
            "required_before": "pre-holder-prediction",
            "required_facts": [
                "exit_status 0",
                "head_before/after equal the final integration commit C",
                "tree_before/after equal the tree of C",
                "branch is the prepared integration branch",
                "working copy clean at both endpoints",
                "captured output log and metadata hashes match the custody manifest",
            ],
            "hosted_or_parallel_shares_substitute": False,
        },
        "worker_execution": {
            "endgame_phase_started_by_authoring_lane": False,
            "holder_or_evidence_phase_started_by_authoring_lane": False,
        },
    }


def prepare(root: Path, out: Path, base: str, branch: str) -> dict:
    """Write a fresh endgame package plus its sequence envelope outside the tree."""
    out = out.resolve()
    ie.validate_inputs(base, branch)
    if out.exists() and any(out.iterdir()):
        raise SequenceError("sequence OUT exists and is not empty")
    require_base_ancestor(root, base, _git(root, "rev-parse", "HEAD"))
    out.mkdir(parents=True, exist_ok=True)
    ie.write_package(root, out, base, branch)
    plan = build_plan(root, out)
    write_json(out / PLAN_NAME, plan)
    seq = sequence_dir(out)
    (seq / "logs").mkdir(parents=True, exist_ok=True)
    update_manifest(out)
    return plan


def load_plan(out: Path, root: Path | None = None) -> tuple[dict, list[str]]:
    problems = []
    try:
        plan = read_json(out / PLAN_NAME, "sequence plan")
    except SequenceError as e:
        return {}, [str(e)]
    if plan.get("schema") != SCHEMA:
        problems.append(f"sequence plan schema is {plan.get('schema')!r}, not {SCHEMA!r}")
    if plan.get("decision") != DECISION:
        problems.append("sequence plan decision is not the authoring decision")
    if plan.get("boundary") != BOUNDARY:
        problems.append("sequence custody boundary moved")
    if plan.get("phase_order") != phase_ids():
        problems.append("sequence phase order is not the endgame package order")
    if (plan.get("package") or {}).get("schema") != ie.SCHEMA:
        problems.append("sequence plan does not name the schema-/3 endgame package")
    want_start_states = {
        "source": sorted(SOURCE_START),
        "state_files": STATE_START,
        "dirty_evidence_files_allowed_only_for": sorted(DIRTY_EVIDENCE_PHASES),
    }
    if plan.get("start_states") != want_start_states:
        problems.append("sequence start-state contract moved")
    if plan.get("worker_execution") != {
        "endgame_phase_started_by_authoring_lane": False,
        "holder_or_evidence_phase_started_by_authoring_lane": False,
    }:
        problems.append("sequence worker-execution boundary moved")
    serial = plan.get("serial_precondition") or {}
    if serial.get("command") != ie.SERIAL_GATE or serial.get("required_before") != (
        "pre-holder-prediction"
    ):
        problems.append("the exact final-head serial precondition moved")
    if serial.get("schema") != SERIAL_SCHEMA or serial.get("phase") != "ordinary-broad-validation":
        problems.append("serial precondition schema or phase moved")
    if serial.get("hosted_or_parallel_shares_substitute") is not False:
        problems.append("serial precondition no longer refuses hosted/parallel substitution")
    if root is not None:
        pkg, pkg_problems = ie.read_package(out)
        if not pkg_problems:
            want_source = {
                "commit": pkg["source"]["commit"],
                "tree": _git(root, "rev-parse", f"{pkg['source']['commit']}^{{tree}}"),
                "base": pkg["source"]["base"],
                "branch": pkg["source"]["branch"],
            }
            if plan.get("source") != want_source:
                problems.append("sequence plan source is not the final commit/tree/base/branch")
    try:
        files = package_files(out)
    except OSError as e:
        problems.append(f"endgame package file cannot be read: {e}")
    else:
        if (plan.get("package") or {}).get("files") != files:
            problems.append("package.json or commands.sh is not the bytes the sequence plan names")
    return plan, problems


def previous_hash(rows: list[dict]) -> str | None:
    return rows[-1].get("entry_hash") if rows else None


def journal_entry_hash(row: dict) -> str:
    unsigned = {k: v for k, v in row.items() if k != "entry_hash"}
    return sha256_bytes(canonical(unsigned))


def read_journal(out: Path) -> tuple[list[dict], list[str]]:
    path = journal_path(out)
    if not path.exists():
        return [], []
    rows, problems = [], []
    try:
        lines = path.read_text().splitlines()
    except OSError as e:
        return [], [f"sequence journal cannot be read: {e}"]
    open_phase = None
    for n, line in enumerate(lines, 1):
        where = f"journal line {n}"
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            problems.append(f"{where}: not JSON")
            continue
        if not isinstance(row, dict) or row.get("schema") != JOURNAL_SCHEMA:
            problems.append(f"{where}: bad journal schema")
            continue
        if row.get("event") not in {"phase_started", "phase_finished"}:
            problems.append(f"{where}: unknown journal event")
        if row.get("phase") not in phase_ids():
            problems.append(f"{where}: unknown journal phase")
        if row.get("event") == "phase_started":
            if open_phase is not None:
                problems.append(f"{where}: nested phase start after {open_phase}")
            open_phase = row.get("phase")
        elif row.get("event") == "phase_finished":
            if open_phase != row.get("phase"):
                problems.append(f"{where}: finish does not match the open phase start")
            open_phase = None
        if row.get("previous_entry_hash") != previous_hash(rows):
            problems.append(f"{where}: hash chain is broken")
        if not isinstance(row.get("entry_hash"), str) or not HEX64.fullmatch(row["entry_hash"]):
            problems.append(f"{where}: missing or malformed entry hash")
        elif journal_entry_hash(row) != row["entry_hash"]:
            problems.append(f"{where}: entry hash does not match its bytes")
        rows.append(row)
    return rows, problems


def append_journal(out: Path, event: str, **fields) -> dict:
    rows, problems = read_journal(out)
    if problems:
        raise SequenceError("not appending to a broken sequence journal: " + "; ".join(problems))
    row = {
        "schema": JOURNAL_SCHEMA,
        "event": event,
        "utc": utc(),
        "previous_entry_hash": previous_hash(rows),
    } | fields
    row["entry_hash"] = journal_entry_hash(row)
    path = journal_path(out)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n")
        f.flush()
        os.fsync(f.fileno())
    return row


def custody_payloads(out: Path) -> list[Path]:
    seq = sequence_dir(out)
    payloads = []
    plan = out / PLAN_NAME
    if plan.is_file():
        payloads.append(plan)
    if seq.is_dir():
        payloads += [
            p
            for p in seq.rglob("*")
            if p.is_file() and p.name != MANIFEST_NAME and not p.name.endswith(".tmp")
        ]
    return sorted(payloads)


def rel_payload(out: Path, path: Path) -> str:
    return path.relative_to(out).as_posix()


def safe_rel(rel: str) -> bool:
    return bool(SAFE_REL.fullmatch(rel)) and all(
        part not in ("", ".", "..") for part in rel.split("/")
    )


def update_manifest(out: Path) -> None:
    seq = sequence_dir(out)
    seq.mkdir(parents=True, exist_ok=True)
    lines = []
    for path in custody_payloads(out):
        rel = rel_payload(out, path)
        if not safe_rel(rel):
            raise SequenceError(f"custody payload has an unsafe relative name: {rel}")
        lines.append(f"{sha256_file(path)}  {rel}")
    (seq / MANIFEST_NAME).write_text("".join(x + "\n" for x in lines))


def secret_or_home_findings(data: bytes, rel: str) -> list[str]:
    return hygiene.key_findings(data.decode("utf-8", errors="ignore"), rel)


def custody_meta_sound(row) -> bool:
    return (
        isinstance(row, dict)
        and set(row) == set(CUSTODY_ROW_KEYS)
        and row["schema"] == CUSTODY_SCHEMA
        and row["boundary"] == BOUNDARY
        and isinstance(row["phase"], str)
        and re.fullmatch(r"[A-Za-z0-9._-]+", row["phase"])
        and isinstance(row["log"], str)
        and safe_rel(row["log"])
        and type(row["exit"]) is int
        and 0 <= row["exit"] <= 255
        and all(isinstance(row[k], str) for k in ("started_utc", "ended_utc"))
        and type(row["wall_seconds"]) in (int, float)
        and row["wall_seconds"] >= 0
        and all(type(row[k]) is bool for k in ("clean_before", "clean_after"))
        and all(
            isinstance(row[k], str) and HEX40.fullmatch(row[k])
            for k in ("head_before", "head_after", "tree_before", "tree_after")
        )
    )


def custody_check(out: Path) -> tuple[list[dict], list[str]]:
    rows, problems = [], []
    seq = sequence_dir(out)
    manifest = seq / MANIFEST_NAME
    if seq.is_symlink() or not seq.is_dir():
        return [], ["sequence custody directory is missing, symlinked or not a directory"]
    if manifest.is_symlink() or not manifest.is_file():
        return [], ["sequence custody manifest is missing, symlinked or not regular"]
    seen = set()
    for n, line in enumerate(manifest.read_text().splitlines(), 1):
        where = f"sequence custody line {n}"
        match = MANIFEST_ROW.fullmatch(line)
        if not match:
            problems.append(f"{where}: bad sha256 row")
            continue
        digest, rel = match.groups()
        if not safe_rel(rel):
            problems.append(f"{where}: unsafe payload path")
            continue
        if rel in seen:
            problems.append(f"{where}: repeated payload")
            continue
        seen.add(rel)
        path = out / rel
        try:
            contained = path.resolve().is_relative_to(out.resolve())
        except OSError:
            contained = False
        if not contained or path.is_symlink() or not path.is_file():
            problems.append(f"{where}: payload missing, escaping or not regular")
            continue
        data = path.read_bytes()
        if sha256_bytes(data) != digest:
            problems.append(f"{where}: payload bytes do not match")
        problems.extend(secret_or_home_findings(data, rel))
        if rel.endswith(".log.meta"):
            try:
                row = json.loads(data)
            except json.JSONDecodeError:
                problems.append(f"{where}: metadata is not JSON")
                continue
            if not custody_meta_sound(row):
                problems.append(f"{where}: bad metadata shape or boundary")
                continue
            if row["log"] != rel[:-5]:
                problems.append(f"{where}: metadata does not name its log")
            rows.append(row)
    actual = {rel_payload(out, p) for p in custody_payloads(out)}
    for rel in sorted(actual - seen):
        problems.append(f"unindexed sequence custody bytes: {rel}")
    for rel in sorted(seen - actual):
        problems.append(f"indexed sequence payload is absent: {rel}")
    pairs = {x for x in seen if x.endswith(".log")}
    pairs ^= {x[:-5] for x in seen if x.endswith(".log.meta")}
    for rel in sorted(pairs):
        problems.append(f"{rel}: sequence log/metadata pair is incomplete")
    return rows, problems


def successful_phases(rows: list[dict]) -> list[str]:
    return [
        row["phase"]
        for row in rows
        if row.get("event") == "phase_finished" and row.get("exit_status") == 0
    ]


def failed_phases(rows: list[dict]) -> list[str]:
    return [
        row["phase"]
        for row in rows
        if row.get("event") == "phase_finished" and row.get("exit_status") != 0
    ]


def validate_serial_certificate(root: Path, out: Path, pkg: dict) -> list[str]:
    path = serial_path(out)
    problems = []
    if not path.is_file():
        return ["final-head serial precondition certificate is missing"]
    try:
        cert = read_json(path, "final-head serial precondition")
    except SequenceError as e:
        return [str(e)]
    source = pkg["source"]
    expected = {
        "schema": SERIAL_SCHEMA,
        "decision": DECISION,
        "phase": "ordinary-broad-validation",
        "command": ie.SERIAL_GATE,
        "branch": source["branch"],
        "base": source["base"],
        "commit": source["commit"],
        "exit_status": 0,
        "boundary": BOUNDARY,
    }
    for key, want in expected.items():
        if cert.get(key) != want:
            problems.append(f"serial certificate {key} is {cert.get(key)!r}, not {want!r}")
    tree = _git(root, "rev-parse", f"{source['commit']}^{{tree}}")
    if cert.get("tree") != tree:
        problems.append("serial certificate tree is not the tree of the final integration commit")
    for key in ("head_before", "head_after"):
        if cert.get(key) != source["commit"]:
            problems.append(f"serial certificate {key} is not the final integration commit")
    for key in ("tree_before", "tree_after"):
        if cert.get(key) != tree:
            problems.append(f"serial certificate {key} is not the final integration tree")
    for key in ("clean_before", "clean_after"):
        if cert.get(key) is not True:
            problems.append(f"serial certificate {key} is not true")
    if cert.get("hosted_or_parallel_shares_substitute") is not False:
        problems.append("serial certificate does not refuse hosted/parallel substitution")
    for key in ("environment_before", "environment_after"):
        if not environment_facts_sound(cert.get(key)):
            problems.append(f"serial certificate {key} is missing or malformed")
    custody = cert.get("custody") or {}
    for key in ("log", "meta"):
        item = custody.get(key) or {}
        rel = item.get("path")
        if not isinstance(rel, str) or not safe_rel(rel):
            problems.append(f"serial certificate custody {key} path is unsafe or missing")
            continue
        file_path = out / rel
        try:
            contained = file_path.resolve().is_relative_to(out.resolve())
        except OSError:
            contained = False
        if not contained or file_path.is_symlink() or not file_path.is_file():
            problems.append(
                f"serial certificate custody {key} payload is missing, escaping or not regular"
            )
            continue
        digest = sha256_file(file_path)
        if item.get("sha256") != digest or item.get("bytes") != file_path.stat().st_size:
            problems.append(f"serial certificate custody {key} hash/bytes do not match")
    if cert.get("package_files") != package_files(out):
        problems.append("serial certificate is not bound to the current endgame package bytes")
    meta_item = custody.get("meta") or {}
    log_item = custody.get("log") or {}
    meta_rel = meta_item.get("path")
    if isinstance(meta_rel, str) and safe_rel(meta_rel) and (out / meta_rel).is_file():
        try:
            meta = read_json(out / meta_rel, "serial custody metadata")
        except SequenceError as e:
            problems.append(str(e))
        else:
            comparisons = {
                "phase": "ordinary-broad-validation",
                "log": log_item.get("path"),
                "exit": 0,
                "head_before": source["commit"],
                "head_after": source["commit"],
                "tree_before": tree,
                "tree_after": tree,
                "started_utc": cert.get("started_utc"),
                "ended_utc": cert.get("ended_utc"),
                "wall_seconds": cert.get("wall_seconds"),
            }
            for key, want in comparisons.items():
                if meta.get(key) != want:
                    problems.append(f"serial custody metadata {key} does not match the certificate")
            if meta.get("clean_before") is not True or meta.get("clean_after") is not True:
                problems.append("serial custody metadata does not have clean endpoints")
            if meta.get("boundary") != BOUNDARY:
                problems.append("serial custody metadata boundary moved")
    if not isinstance(cert.get("journal_entry_hash"), str) or not HEX64.fullmatch(
        cert.get("journal_entry_hash", "")
    ):
        problems.append("serial certificate is not bound to a journal entry hash")
    else:
        rows, journal_problems = read_journal(out)
        problems.extend(journal_problems)
        matches = [row for row in rows if row.get("entry_hash") == cert["journal_entry_hash"]]
        if len(matches) != 1:
            problems.append("serial certificate journal entry hash is absent or repeated")
        elif (
            matches[0].get("event") != "phase_started"
            or matches[0].get("phase") != "ordinary-broad-validation"
            or matches[0].get("head") != source["commit"]
            or matches[0].get("tree") != tree
        ):
            problems.append("serial certificate is bound to the wrong journal event")
    _meta_rows, custody_problems = custody_check(out)
    problems.extend(custody_problems)
    return problems


def write_serial_certificate(
    root: Path,
    out: Path,
    pkg: dict,
    before: dict,
    after: dict,
    meta_row: dict,
    started_row: dict,
    environment_before: dict,
    environment_after: dict,
) -> dict:
    source = pkg["source"]
    for rel_key in ("log",):
        rel = meta_row[rel_key]
        if not (out / rel).is_file():
            raise SequenceError(f"serial custody payload is missing: {rel}")
    meta_rel = rel_payload(out, Path(str(meta_row.get("meta_path", ""))))
    if not meta_rel.startswith(SEQUENCE_DIR + "/") or not (out / meta_rel).is_file():
        raise SequenceError("serial custody metadata payload is missing")
    log_path = out / meta_row["log"]
    meta_path = out / meta_rel
    cert = {
        "schema": SERIAL_SCHEMA,
        "decision": DECISION,
        "phase": "ordinary-broad-validation",
        "command": ie.SERIAL_GATE,
        "branch": source["branch"],
        "base": source["base"],
        "commit": source["commit"],
        "tree": before["tree"],
        "head_before": before["head"],
        "head_after": after["head"],
        "tree_before": before["tree"],
        "tree_after": after["tree"],
        "clean_before": before["clean"],
        "clean_after": after["clean"],
        "exit_status": meta_row["exit"],
        "started_utc": meta_row["started_utc"],
        "ended_utc": meta_row["ended_utc"],
        "wall_seconds": meta_row["wall_seconds"],
        "environment_before": environment_before,
        "environment_after": environment_after,
        "journal_entry_hash": started_row["entry_hash"],
        "package_files": package_files(out),
        "custody": {
            "log": {
                "path": meta_row["log"],
                "sha256": sha256_file(log_path),
                "bytes": log_path.stat().st_size,
            },
            "meta": {
                "path": meta_rel,
                "sha256": sha256_file(meta_path),
                "bytes": meta_path.stat().st_size,
            },
        },
        "hosted_or_parallel_shares_substitute": False,
        "boundary": BOUNDARY,
    }
    write_json(serial_path(out), cert)
    return cert


def state_file_value(out: Path, name: str) -> str:
    try:
        value = (out / name).read_text().strip()
    except OSError as e:
        raise SequenceError(f"endgame state {name} is missing: {e}") from e
    if not HEX40.fullmatch(value):
        raise SequenceError(f"endgame state {name} is not a full commit id")
    return value


def done_marker_shape(out: Path, phase: str) -> bool:
    """The prior phase marker exists and has its exact two-field shape.

    The marker's commit role was checked by the schema-/3 shell when the phase ended;
    this endpoint check exists so a rollback that removes markers cannot be mistaken for
    a continuing orchestrated sequence.
    """
    try:
        parts = (out / f"done-{phase}").read_text().strip().split()
    except OSError:
        return False
    return len(parts) == 2 and parts[0] == phase and bool(HEX40.fullmatch(parts[1]))


def done_marker_sound(root: Path, out: Path, phase: str, head: str) -> bool:
    path = out / f"done-{phase}"
    try:
        parts = path.read_text().strip().split()
    except OSError:
        return False
    return (
        parts == [phase, head] and HEX40.fullmatch(head) and head == _git(root, "rev-parse", "HEAD")
    )


def phase_start_state(out: Path, pkg: dict, phase: str) -> tuple[str, str]:
    if phase in SOURCE_START:
        return "source", pkg["source"]["commit"]
    if phase in STATE_START:
        name = STATE_START[phase]
        return name, state_file_value(out, name)
    raise SequenceError(f"no explicit start-state contract for phase {phase}")


def phase_precondition_problems(root: Path, out: Path, phase: str) -> list[str]:
    problems = []
    pkg, pkg_problems = ie.read_package(out)
    problems.extend(pkg_problems)
    plan, plan_problems = load_plan(out, root)
    problems.extend(plan_problems)
    rows, journal_problems = read_journal(out)
    problems.extend(journal_problems)
    _meta_rows, custody_problems = custody_check(out)
    problems.extend(custody_problems)
    if problems:
        return problems
    ids = phase_ids()
    if phase not in ids:
        return [f"{phase} is not a forward endgame phase"]
    state = git_state(root)
    source = pkg["source"]
    if state["branch"] != source["branch"]:
        problems.append(f"HEAD is on {state['branch']}, not the prepared branch")
    try:
        start_kind, expected = phase_start_state(out, pkg, phase)
    except SequenceError as e:
        problems.append(str(e))
    else:
        if state["head"] != expected:
            problems.append(
                f"phase {phase} must start at {start_kind} {expected[:12]}, not HEAD "
                f"{state['head'][:12]}"
            )
    successes = successful_phases(rows)
    for prior in ids[: ids.index(phase)]:
        if prior not in successes:
            problems.append(f"prior phase {prior} has no successful orchestrated finish")
        elif not done_marker_shape(out, prior):
            problems.append(f"prior phase {prior} has no intact endgame done marker")
    if phase in successes:
        problems.append(f"phase {phase} already has a successful orchestrated finish")
    if phase in failed_phases(rows) and phase in COMMIT_PHASES:
        problems.append(f"commit phase {phase} has a failed attempt; inspect/rollback before retry")
    index = ids.index(phase)
    if index >= ids.index("pre-holder-prediction"):
        problems.extend(validate_serial_certificate(root, out, pkg))
    if phase in DIRTY_EVIDENCE_PHASES:
        dirty = ie.porcelain(root)
        bad = [x["path"] for x in dirty if not ie.rollback_path_allowed(x["path"])]
        if bad:
            problems.append(
                "evidence-commit starts with non-evidence dirty paths: " + ", ".join(bad[:10])
            )
    elif not state["clean"]:
        problems.append("working copy is not clean at the phase endpoint precondition")
    return problems


def completion_problems(
    root: Path, out: Path, pkg: dict, phase: str, before: dict, after: dict
) -> list[str]:
    problems = []
    if not done_marker_sound(root, out, phase, after["head"]):
        problems.append(f"endgame done marker for {phase} is absent, malformed or not at HEAD")
    writes = next((p.get("writes_state") for p in ie.PHASES if p["id"] == phase), None)
    if writes:
        try:
            state_value = state_file_value(out, writes)
        except SequenceError as e:
            problems.append(str(e))
        else:
            if state_value != after["head"]:
                problems.append(f"state {writes} does not name the post-phase HEAD")
    elif before["head"] != after["head"]:
        problems.append("a non-commit phase moved HEAD")
    if phase in COMMIT_PHASES and before["head"] == after["head"]:
        problems.append("commit phase ended at the same commit at which it started")
    if phase == "integration-report-check":
        try:
            state_file_value(out, "counts-block")
        except SequenceError as e:
            problems.append(str(e))
    return problems


def subprocess_runner(argv: list[str], log: Path, cwd: Path) -> int:
    """Run one phase, byte-copying combined output to custody and to the operator."""
    with log.open("ab") as f:
        proc = subprocess.Popen(
            argv,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        assert proc.stdout is not None
        try:
            while True:
                chunk = proc.stdout.read(8192)
                if not chunk:
                    break
                f.write(chunk)
                f.flush()
                try:
                    sys.stdout.buffer.write(chunk)
                    sys.stdout.buffer.flush()
                except (AttributeError, OSError):
                    pass
            return proc.wait()
        except BaseException:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            raise


def unique_log_path(out: Path, phase: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", phase)
    base = sequence_dir(out) / "logs" / f"{safe}-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}"
    path = Path(str(base) + ".log")
    n = 1
    while path.exists():
        n += 1
        path = Path(f"{base}-{n}.log")
    return path


def run_phase(
    root: Path,
    out: Path,
    phase: str,
    runner: Runner | None = None,
) -> dict:
    """Run exactly one forward phase after machine preconditions; never a rollback phase."""
    runner = runner or subprocess_runner
    problems = phase_precondition_problems(root, out, phase)
    if problems:
        raise SequenceError("endgame sequence precondition refused: " + "; ".join(problems))
    pkg, _ = ie.read_package(out)
    before = git_state(root)
    environment_before = environment_facts()
    log = unique_log_path(out, phase)
    log.parent.mkdir(parents=True, exist_ok=True)
    log.touch()
    rel_log = rel_payload(out, log)
    started_row = append_journal(
        out,
        "phase_started",
        phase=phase,
        head=before["head"],
        tree=before["tree"],
        log=rel_log,
    )
    update_manifest(out)
    started = time.time()
    started_utc = utc()
    try:
        command_exit = runner(["sh", str(out / "commands.sh"), phase], log, root)
    except KeyboardInterrupt:
        with log.open("ab") as f:
            f.write(b"endgame-sequence runner interrupted; child termination requested\n")
        command_exit = 130
    except Exception as e:  # custody first: even a runner exception is durable
        with log.open("ab") as f:
            f.write(("endgame-sequence runner exception: " + str(e) + "\n").encode())
        command_exit = 2
    ended_utc = utc()
    wall = time.time() - started
    after = git_state(root)
    environment_after = environment_facts()
    final_exit = command_exit
    completion = []
    if command_exit == 0:
        completion = completion_problems(root, out, pkg, phase, before, after)
        if completion:
            final_exit = 2
            with log.open("ab") as f:
                for problem in completion:
                    f.write(("endgame-sequence completion refused: " + problem + "\n").encode())
    meta = {
        "schema": CUSTODY_SCHEMA,
        "phase": phase,
        "log": rel_log,
        "exit": final_exit,
        "started_utc": started_utc,
        "ended_utc": ended_utc,
        "wall_seconds": round(wall, 3),
        "head_before": before["head"],
        "head_after": after["head"],
        "tree_before": before["tree"],
        "tree_after": after["tree"],
        "clean_before": before["clean"],
        "clean_after": after["clean"],
        "boundary": BOUNDARY,
    }
    meta_path = Path(str(log) + ".meta")
    meta_path.write_text(json.dumps(meta, sort_keys=True, separators=(",", ":")) + "\n")
    meta_for_cert = dict(meta)
    meta_for_cert["meta_path"] = str(meta_path)
    serial_cert = None
    if phase == "ordinary-broad-validation" and final_exit == 0:
        serial_cert = write_serial_certificate(
            root,
            out,
            pkg,
            before,
            after,
            meta_for_cert,
            started_row,
            environment_before,
            environment_after,
        )
    finished = append_journal(
        out,
        "phase_finished",
        phase=phase,
        command_exit_status=command_exit,
        exit_status=final_exit,
        completion_problems=completion,
        head_before=before["head"],
        head_after=after["head"],
        tree_before=before["tree"],
        tree_after=after["tree"],
        clean_before=before["clean"],
        clean_after=after["clean"],
        log=rel_log,
        log_sha256=sha256_file(log),
        meta=rel_payload(out, meta_path),
        meta_sha256=sha256_file(meta_path),
        serial_precondition=bool(serial_cert),
    )
    update_manifest(out)
    return {
        "phase": phase,
        "command_exit_status": command_exit,
        "exit_status": final_exit,
        "completion_problems": completion,
        "log": rel_log,
        "meta": rel_payload(out, meta_path),
        "journal_entry_hash": finished["entry_hash"],
        "serial_precondition": serial_cert,
    }


def sequence_status(root: Path, out: Path) -> dict:
    pkg, package_problems = ie.read_package(out)
    plan, plan_problems = load_plan(out, root)
    rows, journal_problems = read_journal(out)
    meta_rows, custody_problems = custody_check(out)
    serial_problems = []
    if serial_path(out).exists() and not package_problems:
        serial_problems = validate_serial_certificate(root, out, pkg)
    successes = successful_phases(rows)
    failures = failed_phases(rows)
    unresolved_failures = sorted(set(failures) - set(successes))
    started = [r.get("phase") for r in rows if r.get("event") == "phase_started"]
    incomplete = sorted(set(started) - set(successes) - set(failures))
    problems = package_problems + plan_problems + journal_problems + custody_problems
    problems += serial_problems
    return {
        "schema": "lacuna-endgame-sequence-status/1",
        "decision": DECISION,
        "package_schema": pkg.get("schema"),
        "source": (plan.get("source") or {}),
        "successful_phases": successes,
        "failed_phases": failures,
        "unresolved_failed_phases": unresolved_failures,
        "incomplete_started_phases": incomplete,
        "serial_precondition_present": serial_path(out).is_file(),
        "serial_precondition_problems": serial_problems,
        "custody_rows": len(meta_rows),
        "boundary": BOUNDARY,
        "problems": problems,
        "ok": not problems and not incomplete and not unresolved_failures,
    }


def print_status(status: dict) -> None:
    print(json.dumps(status, indent=1, sort_keys=True))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="what", required=True)
    p = sub.add_parser("prepare", help="write the endgame package and sequence envelope")
    p.add_argument("out", type=Path)
    p.add_argument("--base", required=True)
    p.add_argument("--branch", required=True)
    r = sub.add_parser("run", help="run one forward endgame phase after exact preconditions")
    r.add_argument("out", type=Path)
    r.add_argument("phase")
    for name in ("check", "status", "serial-check"):
        c = sub.add_parser(name, help="inspect only; runs no endgame phase")
        c.add_argument("out", type=Path)
    args = ap.parse_args(argv)
    try:
        if args.what == "prepare":
            plan = prepare(ROOT, args.out, args.base, args.branch)
            print(
                f"endgame sequence prepared: {len(plan['phase_order'])} phases; "
                f"final-head serial gate required before pre-holder-prediction"
            )
            return 0
        if args.what == "run":
            result = run_phase(ROOT, args.out, args.phase)
            print(
                f"endgame sequence phase {result['phase']}: exit {result['exit_status']} "
                f"(command exit {result['command_exit_status']})"
            )
            return result["exit_status"]
        if args.what == "serial-check":
            pkg, problems = ie.read_package(args.out)
            if not problems:
                problems = validate_serial_certificate(ROOT, args.out, pkg)
            for problem in problems:
                print(problem)
            print("final-head serial precondition: " + ("FAIL" if problems else "pass"))
            return 1 if problems else 0
        status = sequence_status(ROOT, args.out)
        print_status(status)
        if args.what == "status":
            return 0
        print("endgame sequence custody/preconditions: " + ("FAIL" if not status["ok"] else "pass"))
        return 0 if status["ok"] else 1
    except SequenceError as e:
        print(str(e), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
