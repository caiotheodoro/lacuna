#!/usr/bin/env python3
"""Portable endpoint custody for the serial ordinary-head gate.

`pack` copies the serial-gate log and small fact payloads into a directory that can be
carried outside `.git`; `check` re-verifies it byte for byte in any clone holding the
measured commit; `reowing` decides whether the current checkout is exactly covered. The
rule is deliberately strict: HEAD must be the measured commit itself. Even a tree-empty
later commit re-owes the gate. This is endpoint provenance only, never continuous
monitoring, holder validation or release evidence.

`receipt` prints the one-line pointer a tree may carry for a package kept outside it;
`receipt-check` matches a pointer to a presented package. A pointer is hashes and the
measured commit only: it is not in-tree evidence, it counts for nothing while the package
is not presented, and a tracked pointer can only name a strict ancestor, so the tree that
carries it re-owes the gate.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import hygiene  # noqa: E402

SCHEMA = "lacuna-serial-gate-custody/1"
REOWING_SCHEMA = "lacuna-serial-gate-reowing/1"
SERIAL_GATE = "LACUNA_DATASET_TESTS_SHARDS=1 uv run pytest -q"
BOUNDARY = (
    "endpoint provenance only; transient edit-and-revert not excluded; "
    "no continuous monitoring, holder validation or release evidence"
)
REOWING_RULE = (
    "HEAD must equal the measured commit exactly; even a tree-empty later commit "
    "re-owes the serial gate"
)
CLAIMS = {
    "endpoint_provenance_only": True,
    "continuous_integrity": False,
    "holder_validation": False,
    "release_evidence": False,
    "self_authenticating": False,
    "hosted_or_parallel_shares_substitute": False,
    "edit_and_revert": "not excluded",
}
RECEIPT_SCHEMA = "lacuna-serial-gate-custody-receipt/1"
RECEIPT_CHECK_SCHEMA = "lacuna-serial-gate-custody-receipt-check/1"
RECEIPT_KEYS = {
    "schema",
    "measured_commit",
    "exit",
    "endpoint_clean",
    "provenance_kind",
    "custody_sha256",
    "serial_log_sha256",
    "serial_log_bytes",
    "in_tree_evidence",
}
RECEIPT_BOUNDARY = (
    "pointer to custody kept outside the tracked tree; not in-tree evidence; "
    "counts for nothing unless the package is presented and matches; " + BOUNDARY
)
PROVENANCE_KINDS = (
    "runner_observed_endpoint",
    "retrospective_residue_package",
    "tree_empty_provenance_commit",
)
HEX40 = re.compile(r"[0-9a-f]{40}\Z")
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
UTC = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z\Z")
SAFE_PAYLOAD = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,80}\Z")
SUM_ROW = re.compile(r"([0-9a-f]{64})  (custody\.json|payloads/[A-Za-z0-9][A-Za-z0-9._-]{0,80})\Z")
META_KEYS = {
    "schema",
    "command",
    "subject",
    "outcome",
    "payloads",
    "provenance",
    "boundary",
    "claims",
}
SUBJECT_KEYS = {
    "measured_commit",
    "measured_tree",
    "head_before",
    "head_after",
    "clean_before",
    "clean_after",
    "tracked_files_changed",
}
OUTCOME_KEYS = {"exit", "summary", "started_utc", "ended_utc", "environment"}
PROVENANCE_KEYS = {"kind", "commit", "self_authenticating"}
PAYLOAD_KEYS = ("path", "sha256", "bytes")


class CustodyError(Exception):
    """An operator-facing packaging or repository consistency failure."""


def _git(repo: Path, *args: str) -> str:
    run = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    if run.returncode:
        raise CustodyError(f"git {' '.join(args)} failed: {run.stderr.strip()}")
    return run.stdout.strip()


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _hex40(value: object) -> bool:
    return isinstance(value, str) and HEX40.fullmatch(value) is not None


def _inside(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def metadata_shape_problems(meta: object) -> list[str]:
    """Exact schema-shape problems, without reading payload bytes or git."""
    bad = []
    if not isinstance(meta, dict) or set(meta) != META_KEYS:
        return ["custody.json is not exactly the serial-gate custody schema keys"]
    if meta["schema"] != SCHEMA:
        bad.append("schema is missing or altered")
    if meta["command"] != SERIAL_GATE:
        bad.append("command is not the exact serial ordinary-head gate")
    if meta["boundary"] != BOUNDARY:
        bad.append("endpoint/non-monitoring boundary is missing or altered")
    if meta["claims"] != CLAIMS:
        bad.append("claims are not the exact endpoint-only false-claim set")

    subject = meta["subject"]
    if not isinstance(subject, dict) or set(subject) != SUBJECT_KEYS:
        bad.append("subject keys are missing or altered")
    else:
        for key in ("measured_commit", "measured_tree", "head_before", "head_after"):
            if not _hex40(subject[key]):
                bad.append(f"subject {key} is not a full lowercase git hash")
        if subject["head_before"] != subject["measured_commit"]:
            bad.append("head_before is not the measured commit")
        if subject["head_after"] != subject["measured_commit"]:
            bad.append("head_after is not the measured commit")
        if type(subject["clean_before"]) is not bool or type(subject["clean_after"]) is not bool:
            bad.append("endpoint clean flags are not booleans")
        if (
            type(subject["tracked_files_changed"]) is not int
            or subject["tracked_files_changed"] < 0
        ):
            bad.append("tracked_files_changed is not a nonnegative integer")

    outcome = meta["outcome"]
    if not isinstance(outcome, dict) or set(outcome) != OUTCOME_KEYS:
        bad.append("outcome keys are missing or altered")
    else:
        if type(outcome["exit"]) is not int or not 0 <= outcome["exit"] <= 255:
            bad.append("outcome exit is not an integer in 0..255")
        if outcome["summary"] is not None and not isinstance(outcome["summary"], str):
            bad.append("outcome summary is neither null nor a string")
        for key in ("started_utc", "ended_utc"):
            if outcome[key] is not None and (
                not isinstance(outcome[key], str) or not UTC.fullmatch(outcome[key])
            ):
                bad.append(f"outcome {key} is neither null nor exact UTC seconds")
        if (
            outcome["started_utc"]
            and outcome["ended_utc"]
            and outcome["ended_utc"] < outcome["started_utc"]
        ):
            bad.append("outcome ends before it starts")
        if not isinstance(outcome["environment"], dict) or not all(
            isinstance(k, str) and k and isinstance(v, str)
            for k, v in outcome["environment"].items()
        ):
            bad.append("outcome environment is not a string-to-string dictionary")

    provenance = meta["provenance"]
    if not isinstance(provenance, dict) or set(provenance) != PROVENANCE_KEYS:
        bad.append("provenance keys are missing or altered")
    else:
        if provenance["kind"] not in PROVENANCE_KINDS:
            bad.append("provenance kind is unknown")
        if provenance["self_authenticating"] is not False:
            bad.append("provenance claims to be self-authenticating")
        commit = provenance["commit"]
        if provenance["kind"] == "tree_empty_provenance_commit":
            if not _hex40(commit):
                bad.append("tree-empty provenance does not name a full commit hash")
        elif commit is not None:
            bad.append("a provenance commit is present outside the tree-empty kind")

    payloads = meta["payloads"]
    if not isinstance(payloads, dict) or "serial_log" not in payloads:
        bad.append("payloads do not include serial_log")
    else:
        for name, row in payloads.items():
            if not isinstance(name, str) or not SAFE_PAYLOAD.fullmatch(name):
                bad.append("a payload name is unsafe")
                continue
            if not isinstance(row, dict) or set(row) != set(PAYLOAD_KEYS):
                bad.append(f"payload {name} keys are missing or altered")
                continue
            path = row["path"]
            if (
                not isinstance(path, str)
                or not path.startswith("payloads/")
                or not SAFE_PAYLOAD.fullmatch(path.removeprefix("payloads/"))
            ):
                bad.append(f"payload {name} path is unsafe")
            if not isinstance(row["sha256"], str) or not HEX64.fullmatch(row["sha256"]):
                bad.append(f"payload {name} sha256 is malformed")
            if type(row["bytes"]) is not int or row["bytes"] < 0:
                bad.append(f"payload {name} bytes is not a nonnegative integer")
    return bad


def git_link_problems(repo: Path, meta: dict) -> list[str]:
    """Problems in the commit/tree links the custody metadata asserts."""
    bad = []
    subject = meta["subject"]
    try:
        tree = _git(repo, "show", "-s", "--format=%T", subject["measured_commit"])
    except CustodyError as e:
        return [f"measured commit cannot be read in this clone: {e}"]
    if tree != subject["measured_tree"]:
        bad.append("measured_tree is not the measured commit's tree")
    commit = meta["provenance"]["commit"]
    if meta["provenance"]["kind"] == "tree_empty_provenance_commit" and _hex40(commit):
        try:
            ptree = _git(repo, "show", "-s", "--format=%T", commit)
            parent = _git(repo, "show", "-s", "--format=%P", commit)
        except CustodyError as e:
            bad.append(f"provenance commit cannot be read in this clone: {e}")
        else:
            if parent != subject["measured_commit"]:
                bad.append("provenance commit's one parent is not the measured commit")
            if ptree != subject["measured_tree"]:
                bad.append("provenance commit is not tree-empty over the measurement")
    return bad


def _scan_bytes(data: bytes, rel: str) -> list[str]:
    return hygiene.key_findings(data.decode("utf-8", errors="ignore"), rel)


def _payload_specs(log: Path, extras: list[tuple[str, Path]]) -> dict[str, tuple[str, Path]]:
    specs: dict[str, tuple[str, Path]] = {"serial_log": ("serial-gate.log", log)}
    for name, path in extras:
        if name == "serial_log" or name in specs:
            raise CustodyError(f"payload name {name} is repeated")
        if not SAFE_PAYLOAD.fullmatch(name):
            raise CustodyError(f"payload name {name} is unsafe")
        specs[name] = (name, path)
    return specs


def make_metadata(
    *,
    measured_commit: str,
    measured_tree: str,
    head_before: str,
    head_after: str,
    clean_before: bool,
    clean_after: bool,
    tracked_files_changed: int,
    exit_code: int,
    payloads: dict[str, dict],
    provenance_kind: str,
    provenance_commit: str | None,
    summary: str | None = None,
    started_utc: str | None = None,
    ended_utc: str | None = None,
    environment: dict[str, str] | None = None,
) -> dict:
    return {
        "schema": SCHEMA,
        "command": SERIAL_GATE,
        "subject": {
            "measured_commit": measured_commit,
            "measured_tree": measured_tree,
            "head_before": head_before,
            "head_after": head_after,
            "clean_before": clean_before,
            "clean_after": clean_after,
            "tracked_files_changed": tracked_files_changed,
        },
        "outcome": {
            "exit": exit_code,
            "summary": summary,
            "started_utc": started_utc,
            "ended_utc": ended_utc,
            "environment": dict(environment or {}),
        },
        "payloads": payloads,
        "provenance": {
            "kind": provenance_kind,
            "commit": provenance_commit,
            "self_authenticating": False,
        },
        "boundary": BOUNDARY,
        "claims": dict(CLAIMS),
    }


def pack_package(
    repo: Path,
    out: Path,
    *,
    log: Path,
    measured_commit: str,
    measured_tree: str,
    head_before: str,
    head_after: str,
    clean_before: bool,
    clean_after: bool,
    tracked_files_changed: int,
    exit_code: int,
    provenance_kind: str = "retrospective_residue_package",
    provenance_commit: str | None = None,
    summary: str | None = None,
    started_utc: str | None = None,
    ended_utc: str | None = None,
    environment: dict[str, str] | None = None,
    extras: list[tuple[str, Path]] | None = None,
) -> dict:
    """Write a portable custody package, refusing the tracked working copy."""
    repo = repo.resolve()
    out = out.resolve()
    git_dir = repo / ".git"
    if _inside(out, repo) and not (git_dir.is_dir() and _inside(out, git_dir.resolve())):
        raise CustodyError("OUT must be outside the tracked working copy or inside .git")
    if out.exists() and any(out.iterdir()):
        raise CustodyError("OUT exists and is not empty")
    specs = _payload_specs(log, list(extras or []))
    rows = {}
    scans = []
    for name, (filename, source) in specs.items():
        source = source.resolve()
        if source.is_symlink() or not source.is_file():
            raise CustodyError(f"payload {name} is not a regular file")
        data = source.read_bytes()
        scans.extend(_scan_bytes(data, f"payloads/{filename}"))
        rows[name] = {
            "path": f"payloads/{filename}",
            "sha256": _sha256(data),
            "bytes": len(data),
            "_source": source,
        }
    meta = make_metadata(
        measured_commit=measured_commit,
        measured_tree=measured_tree,
        head_before=head_before,
        head_after=head_after,
        clean_before=clean_before,
        clean_after=clean_after,
        tracked_files_changed=tracked_files_changed,
        exit_code=exit_code,
        payloads={name: {key: row[key] for key in PAYLOAD_KEYS} for name, row in rows.items()},
        provenance_kind=provenance_kind,
        provenance_commit=provenance_commit,
        summary=summary,
        started_utc=started_utc,
        ended_utc=ended_utc,
        environment=environment,
    )
    problems = metadata_shape_problems(meta) + git_link_problems(repo, meta)
    if problems:
        raise CustodyError("; ".join(problems))
    encoded = json.dumps(meta, indent=1) + "\n"
    scans.extend(_scan_bytes(encoded.encode(), "custody.json"))
    if scans:
        raise CustodyError("custody bytes contain key-shaped or home-path strings")
    out.mkdir(parents=True, exist_ok=True)
    (out / "payloads").mkdir()
    for row in rows.values():
        shutil.copyfile(row["_source"], out / row["path"])
    (out / "custody.json").write_text(encoded)
    digests = {"custody.json": _sha256(encoded.encode())}
    for row in rows.values():
        digests[row["path"]] = row["sha256"]
    lines = [f"{digests['custody.json']}  custody.json"]
    lines.extend(f"{digests[path]}  {path}" for path in sorted(digests) if path != "custody.json")
    (out / "SHA256SUMS").write_text("\n".join(lines) + "\n")
    return meta


def check_package(repo: Path, out: Path) -> tuple[dict | None, list[str]]:
    """Verify a copied package without executing anything it contains."""
    out = out.resolve()
    bad = []
    meta = None
    if out.is_symlink() or not out.is_dir():
        return None, ["custody package is missing or not a regular directory"]
    manifest = out / "SHA256SUMS"
    files = sorted(p for p in out.rglob("*") if p.is_file() or p.is_symlink())
    rels = [p.relative_to(out).as_posix() for p in files]
    if any(p.is_symlink() for p in files):
        bad.append("custody package contains a symlink")
    indexed: dict[str, str] = {}
    if manifest.is_symlink() or not manifest.is_file():
        bad.append("SHA256SUMS is missing or not a regular file")
    else:
        for number, line in enumerate(manifest.read_text().splitlines(), 1):
            match = SUM_ROW.fullmatch(line)
            if not match:
                bad.append(f"SHA256SUMS line {number} is malformed")
                continue
            digest, rel = match.groups()
            if rel in indexed:
                bad.append(f"SHA256SUMS line {number} repeats a payload")
                continue
            indexed[rel] = digest
    actual = set(rels) - {"SHA256SUMS"}
    if set(indexed) != actual:
        bad.append("custody files and SHA256SUMS rows are not exactly the same set")
    for rel, digest in indexed.items():
        path = out / rel
        if not path.is_file() or path.is_symlink():
            bad.append(f"{rel}: indexed payload is missing or not regular")
            continue
        data = path.read_bytes()
        if _sha256(data) != digest:
            bad.append(f"{rel}: payload bytes do not match SHA256SUMS")
    custody = out / "custody.json"
    try:
        meta = json.loads(custody.read_text())
    except (OSError, json.JSONDecodeError) as e:
        bad.append(f"custody.json cannot be read: {e}")
        meta = None
    if meta is not None:
        shape = metadata_shape_problems(meta)
        bad.extend(shape)
        if not shape:
            bad.extend(git_link_problems(repo, meta))
            rows = meta["payloads"]
            payload_paths = {row["path"] for row in rows.values()}
            if payload_paths != set(indexed) - {"custody.json"}:
                bad.append("custody.json payloads are not exactly the indexed payload files")
            for name, row in rows.items():
                path = out / row["path"]
                if not path.is_file() or path.is_symlink():
                    continue
                data = path.read_bytes()
                if len(data) != row["bytes"] or _sha256(data) != row["sha256"]:
                    bad.append(f"payload {name}: bytes or hash do not match custody.json")
                bad.extend(_scan_bytes(data, row["path"]))
            bad.extend(_scan_bytes(custody.read_bytes(), "custody.json"))
    return meta, bad


def reowing_report(repo: Path, out: Path) -> dict:
    """Compute whether HEAD is exactly covered by a valid portable endpoint custody package."""
    meta, problems = check_package(repo, out)
    current_commit = _git(repo, "rev-parse", "HEAD")
    current_tree = _git(repo, "rev-parse", "HEAD^{tree}")
    worktree_clean = _git(repo, "status", "--porcelain") == ""
    reasons = []
    measurement = None
    same_tree = None
    if problems:
        reasons.append("no_valid_portable_custody")
    if meta is not None and not problems:
        subject = meta["subject"]
        measurement = {
            "commit": subject["measured_commit"],
            "tree": subject["measured_tree"],
            "provenance_kind": meta["provenance"]["kind"],
            "command": meta["command"],
        }
        same_tree = current_tree == subject["measured_tree"]
        if meta["outcome"]["exit"] != 0:
            reasons.append("serial_gate_exit_not_zero")
        if (
            not subject["clean_before"]
            or not subject["clean_after"]
            or subject["tracked_files_changed"] != 0
        ):
            reasons.append("endpoint_not_clean")
        if current_commit != subject["measured_commit"]:
            reasons.append("head_moved")
        if current_tree != subject["measured_tree"]:
            reasons.append("tree_moved")
    if not worktree_clean:
        reasons.append("worktree_not_endpoint_clean")
    return {
        "schema": REOWING_SCHEMA,
        "status": "covered_endpoint_only" if not reasons else "reowed",
        "rule": REOWING_RULE,
        "reasons": reasons,
        "current": {
            "commit": current_commit,
            "tree": current_tree,
            "worktree_clean": worktree_clean,
        },
        "measurement": measurement,
        "same_tree_as_measurement": same_tree,
        "custody_problems": problems,
        "boundary": BOUNDARY,
        "claims": dict(CLAIMS),
    }


def receipt_shape_problems(receipt: object) -> list[str]:
    """Exact pointer-shape problems, without reading a package or git."""
    if not isinstance(receipt, dict) or set(receipt) != RECEIPT_KEYS:
        return ["receipt is not exactly the serial-gate custody receipt keys"]
    bad = []
    if receipt["schema"] != RECEIPT_SCHEMA:
        bad.append("receipt schema is missing or altered")
    if not _hex40(receipt["measured_commit"]):
        bad.append("receipt measured_commit is not a full lowercase git hash")
    if type(receipt["exit"]) is not int or not 0 <= receipt["exit"] <= 255:
        bad.append("receipt exit is not an integer in 0..255")
    if type(receipt["endpoint_clean"]) is not bool:
        bad.append("receipt endpoint_clean is not a boolean")
    if receipt["provenance_kind"] not in PROVENANCE_KINDS:
        bad.append("receipt provenance kind is unknown")
    for key in ("custody_sha256", "serial_log_sha256"):
        if not isinstance(receipt[key], str) or not HEX64.fullmatch(receipt[key]):
            bad.append(f"receipt {key} is malformed")
    if type(receipt["serial_log_bytes"]) is not int or receipt["serial_log_bytes"] < 0:
        bad.append("receipt serial_log_bytes is not a nonnegative integer")
    if receipt["in_tree_evidence"] is not False:
        bad.append("receipt claims to be in-tree evidence")
    return bad


def encode_receipt(receipt: dict) -> str:
    """The one canonical byte form: sorted keys, no spaces, one LF."""
    return json.dumps(receipt, sort_keys=True, separators=(",", ":")) + "\n"


def _receipt_of(meta: dict, custody_bytes: bytes) -> dict:
    subject = meta["subject"]
    log = meta["payloads"]["serial_log"]
    return {
        "schema": RECEIPT_SCHEMA,
        "measured_commit": subject["measured_commit"],
        "exit": meta["outcome"]["exit"],
        "endpoint_clean": bool(
            subject["clean_before"]
            and subject["clean_after"]
            and subject["tracked_files_changed"] == 0
        ),
        "provenance_kind": meta["provenance"]["kind"],
        "custody_sha256": _sha256(custody_bytes),
        "serial_log_sha256": log["sha256"],
        "serial_log_bytes": log["bytes"],
        "in_tree_evidence": False,
    }


def make_receipt(repo: Path, out: Path) -> dict:
    """Derive the pointer from a package that verifies; nothing is taken from an operator."""
    meta, problems = check_package(repo, out)
    if meta is None or problems:
        raise CustodyError("no receipt for an unsound package: " + "; ".join(problems))
    return _receipt_of(meta, (out.resolve() / "custody.json").read_bytes())


def _read_receipt(path: Path) -> tuple[dict | None, list[str]]:
    def pairs(items):
        keys = [k for k, _ in items]
        if len(keys) != len(set(keys)):
            raise ValueError("duplicate key")
        return dict(items)

    if path.is_symlink() or not path.is_file():
        return None, ["receipt is missing or not a regular file"]
    data = path.read_bytes()
    try:
        receipt = json.loads(data.decode("utf-8"), object_pairs_hook=pairs)
    except (UnicodeDecodeError, ValueError) as e:
        return None, [f"receipt cannot be read: {e}"]
    bad = receipt_shape_problems(receipt)
    if not bad and data != encode_receipt(receipt).encode():
        bad.append("receipt is not in its one canonical byte form")
    return receipt, bad


def receipt_check_report(repo: Path, receipt_path: Path, package: Path | None = None) -> dict:
    """Match a pointer to a presented package; without one the pointer counts for nothing."""
    repo = repo.resolve()
    receipt_path = receipt_path.absolute()
    receipt, problems = _read_receipt(receipt_path)
    head = _git(repo, "rev-parse", "HEAD")
    tracked = False
    if _inside(receipt_path, repo):
        rel = receipt_path.relative_to(repo).as_posix()
        tracked = bool(_git(repo, "ls-files", "--", rel))
    reowing = None
    if receipt is not None and not problems:
        commit = receipt["measured_commit"]
        try:
            _git(repo, "show", "-s", "--format=%T", commit)
        except CustodyError as e:
            problems.append(f"measured commit cannot be read in this clone: {e}")
        else:
            if tracked:
                ancestor = subprocess.run(
                    ["git", "-C", str(repo), "merge-base", "--is-ancestor", commit, head],
                    capture_output=True,
                    check=False,
                ).returncode
                if commit == head or ancestor != 0:
                    problems.append(
                        "a tracked receipt must name a strict ancestor of HEAD: "
                        "no commit can hold a receipt of itself"
                    )
        if package is not None:
            if _inside(package.resolve(), repo) and not _inside(
                package.resolve(), (repo / ".git").resolve()
            ):
                problems.append("the presented package is inside the tracked working copy")
            meta, package_problems = check_package(repo, package)
            problems.extend("package: " + p for p in package_problems)
            if meta is not None and not package_problems:
                derived = _receipt_of(meta, (package.resolve() / "custody.json").read_bytes())
                for key in sorted(RECEIPT_KEYS):
                    if derived[key] != receipt[key]:
                        problems.append(f"receipt {key} does not match the presented package")
                report = reowing_report(repo, package)
                reowing = {"status": report["status"], "reasons": report["reasons"]}
    if problems:
        status = "refused"
    elif package is None:
        status = "pointer_only_package_not_presented"
    else:
        status = "matches_presented_package"
    return {
        "schema": RECEIPT_CHECK_SCHEMA,
        "status": status,
        "problems": problems,
        "receipt": receipt if not problems else None,
        "receipt_tracked": tracked,
        "package_presented": package is not None,
        "counts_as_in_tree_evidence": False,
        "head_reowing": reowing,
        "rule": REOWING_RULE,
        "boundary": RECEIPT_BOUNDARY,
    }


def _name_path(text: str) -> tuple[str, Path]:
    if "=" not in text:
        raise argparse.ArgumentTypeError("use NAME=PATH")
    name, path = text.split("=", 1)
    return name, Path(path)


def _key_value(text: str) -> tuple[str, str]:
    if "=" not in text:
        raise argparse.ArgumentTypeError("use KEY=VALUE")
    return tuple(text.split("=", 1))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="what", required=True)
    pk = sub.add_parser("pack", help="write a portable endpoint custody package")
    pk.add_argument("out", type=Path)
    pk.add_argument("--repo", type=Path, default=ROOT)
    pk.add_argument("--log", type=Path, required=True)
    pk.add_argument("--measured-commit", required=True)
    pk.add_argument("--measured-tree", required=True)
    pk.add_argument("--head-before", required=True)
    pk.add_argument("--head-after", required=True)
    pk.add_argument("--exit-code", required=True, type=int)
    pk.add_argument("--tracked-files-changed", required=True, type=int)
    pk.add_argument("--clean-before", action="store_true")
    pk.add_argument("--clean-after", action="store_true")
    pk.add_argument(
        "--provenance-kind", choices=PROVENANCE_KINDS, default="retrospective_residue_package"
    )
    pk.add_argument("--provenance-commit")
    pk.add_argument("--summary")
    pk.add_argument("--started-utc")
    pk.add_argument("--ended-utc")
    pk.add_argument("--env", action="append", type=_key_value, default=[])
    pk.add_argument("--payload", action="append", type=_name_path, default=[])
    for name in ("check", "reowing"):
        sp = sub.add_parser(name, help=f"{name} a portable custody package")
        sp.add_argument("out", type=Path)
        sp.add_argument("--repo", type=Path, default=ROOT)
        if name == "reowing":
            sp.add_argument("--json", action="store_true")
    rc = sub.add_parser("receipt", help="print the pointer of a package that verifies")
    rc.add_argument("out", type=Path)
    rc.add_argument("--repo", type=Path, default=ROOT)
    ck = sub.add_parser("receipt-check", help="match a pointer to a presented package")
    ck.add_argument("receipt", type=Path)
    ck.add_argument("--package", type=Path)
    ck.add_argument("--repo", type=Path, default=ROOT)
    ck.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        if args.what == "receipt":
            print(encode_receipt(make_receipt(args.repo, args.out)), end="")
            return 0
        if args.what == "receipt-check":
            report = receipt_check_report(args.repo, args.receipt, args.package)
            if args.json:
                print(json.dumps(report, indent=1))
            else:
                for problem in report["problems"]:
                    print(problem)
                print(f"serial-gate custody receipt: {report['status']}")
                if report["head_reowing"]:
                    print(f"HEAD: {report['head_reowing']['status']}")
                print(f"boundary: {RECEIPT_BOUNDARY}")
            return 0 if report["status"] == "matches_presented_package" else 1
        if args.what == "pack":
            meta = pack_package(
                args.repo,
                args.out,
                log=args.log,
                measured_commit=args.measured_commit,
                measured_tree=args.measured_tree,
                head_before=args.head_before,
                head_after=args.head_after,
                clean_before=args.clean_before,
                clean_after=args.clean_after,
                tracked_files_changed=args.tracked_files_changed,
                exit_code=args.exit_code,
                provenance_kind=args.provenance_kind,
                provenance_commit=args.provenance_commit,
                summary=args.summary,
                started_utc=args.started_utc,
                ended_utc=args.ended_utc,
                environment=dict(args.env),
                extras=args.payload,
            )
            print(
                "serial-gate custody: wrote "
                f"{args.out} for {meta['subject']['measured_commit'][:12]}; endpoint only"
            )
            return 0
        if args.what == "check":
            _meta, problems = check_package(args.repo, args.out)
            for problem in problems:
                print(problem)
            print("serial-gate custody: " + ("FAIL" if problems else "pass"))
            return 1 if problems else 0
        report = reowing_report(args.repo, args.out)
        if args.json:
            print(json.dumps(report, indent=1) + "\n", end="")
        else:
            print(f"serial-gate reowing: {report['status']}")
            for reason in report["reasons"]:
                print(f"reason: {reason}")
            print(f"boundary: {BOUNDARY}")
        return 0 if report["status"] == "covered_endpoint_only" else 1
    except CustodyError as e:
        print(f"serial-gate custody: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
