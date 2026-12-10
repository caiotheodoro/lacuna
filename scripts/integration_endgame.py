#!/usr/bin/env python3
# ruff: noqa: E501
"""Write the exact integration endgame package outside the tracked tree.

  uv run python scripts/integration_endgame.py write OUT --base BASE --branch BRANCH
  uv run python scripts/integration_endgame.py check OUT
  uv run python scripts/integration_endgame.py check-cap

Preparation, not evidence: `package.json` and executable `commands.sh` are written outside the working copy. The phase-wise shell has exact prediction/holder gates, a journal, and conservative rollback that preserves abandoned lines outside the tree. It pushes only the named branch; never a tag, notes ref, publish step, pull request or arXiv action. D304, D314 and D315.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shlex
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import hygiene  # noqa: E402
import serial_gate_custody  # noqa: E402
from endpoint_boundary import (  # noqa: E402
    ENDPOINT_EVIDENCE,
    DuplicateKeyError,
    endpoint_evidence_sound,
    loads_without_duplicate_keys,
)

SCHEMA = "lacuna-integration-endgame/3"
DECISION = "D304, D314, D315, D323, D352, D365"
RED_RUN = "47625707075"
RED_COMMIT = "b7008e964d5265bfee5d5ed468843b7c0ada1919"
REQUIRE_MISSING_HOLDER = (
    'make release-reconcile RECONCILE_ARGS="--require release-commit-missing-holder"'
)
REQUIRE_HOLDER_CURRENT = 'make release-reconcile RECONCILE_ARGS="--require holder-current"'
BRANCH_RX = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]*[A-Za-z0-9]")
HEX40 = re.compile(r"[0-9a-f]{40}\Z")
SERIAL_GATE = "LACUNA_DATASET_TESTS_SHARDS=1 uv run pytest -q"
HOLDER_PREDICTION = "pre-holder-prediction.json"
ORDER_PREDICTION = "evidence-order-prediction.json"
SWEEPS = {"h1": "h1-sweep.json", "h2": "h2-sweep.json"}
ROLLBACK_SCHEMA = "lacuna-integration-endgame-rollback/1"
CUSTODY_SCHEMA = "lacuna-endpoint-custody-index/2"
CUSTODY_BOUNDARY = (
    "endpoint custody only; transient edit-and-revert not excluded; "
    "no continuous monitoring, holder validation or release evidence"
)
CUSTODY_EVIDENCE = dict(ENDPOINT_EVIDENCE)
CUSTODY_META = {
    "schema": CUSTODY_SCHEMA,
    "manifest": "logs/SHA256SUMS",
    "row_metadata": "logs/*.log.meta",
    "boundary": CUSTODY_BOUNDARY,
    "evidence": CUSTODY_EVIDENCE,
    "self_authenticating": False,
}
CUSTODY_ROW_KEYS = (
    "schema phase log exit head_before head_after clean_after evidence boundary".split()
)
CUSTODY_SUM = re.compile(r"([0-9a-f]{64})  (logs/[A-Za-z0-9._-]+\.log(?:\.meta)?)\Z")
STATE_ORDER = ("h1", "evidence", "h2", "observation", "counts-block")
ROLLBACK_TARGETS = ("c", "h1", "evidence", "h2")

REPAIR_TESTS = (
    "tests/test_decisions_cited.py",
    "tests/test_owner_decision_packets.py",
    "tests/test_evidence_placement.py",
    "tests/test_profile_one_share_decision.py",
    "tests/test_study6_whatif.py",
)
REPAIR_SURFACES = (
    "scripts/decision_reference_audit.py / tests/test_decisions_cited.py tuple-string repair",
    "tests/fixtures/repro/owner_decision_packets.json and docs/OWNER-DECISION-PACKETS.md fixed point",
    "docs/PROFILE-ONE-SHARE-DECISION.md fixed point",
    "artifacts/study6/what-if.json input-hash fixed point",
)

PHASES: tuple[dict, ...] = (
    {
        "id": "repair-gates",
        "acts": "At C, prove the static/generated gates, the wave-18 repairs and the cap before broad validation.",
        "commands": (
            "make lint",
            "make privacy-gate",
            "make hygiene",
            "make decision-reference-audit",
            "make owner-decision-packets-check",
            "make dataset-tests-one-share-decision-check",
            "make dataset-tests-one-share-execution-check",
            "make availability-owner-execution-check",
            "uv run python scripts/study6_whatif.py --check",
            "make integration-counts-record-check",
            "make ci-runs-check",
            "make post-holder-check",
            "make post-holder-notes-check",
            "make release-evidence-register REGISTER_ARGS=--check",
            "make evidence-growth-policy",
            "make statistical-claim-audit-check",
            "make floor-census-fixtures-check",
            "make tree-cap-integration-check",
            "uv run pytest -q " + " ".join(REPAIR_TESTS),
        ),
    },
    {
        "id": "ordinary-broad-validation",
        "acts": "At C, run the whole ordinary-head pytest suite before any holder work.",
        "commands": (SERIAL_GATE,),
    },
    {
        "id": "pre-holder-prediction",
        "acts": "At C, predict holder/evidence placement before spending the holder hour.",
        "commands": (
            REQUIRE_MISSING_HOLDER,
            "make release-holder-preflight",
            "make release-holder-predict with an outside-tree record",
            "make evidence-order-predict --depth all with an outside-tree record",
            "check-predictions requires both exact pass verdicts at C",
        ),
    },
    {
        "id": "holder-1",
        "acts": "Make H1 from C; the commit is taken back by the repository's own holder script if bad.",
        "commands": (REQUIRE_MISSING_HOLDER, "make release-holder"),
        "writes_state": "h1",
    },
    {
        "id": "validate-holder-1",
        "acts": "Validate H1 before evidence is attributed to it.",
        "commands": (
            REQUIRE_HOLDER_CURRENT,
            "make release-holder-verify",
            "make release-holder-sweep with an outside-tree record",
            "check-sweep h1 requires an exact pass at HEAD",
            "make validate",
        ),
        "needs_state": "h1",
    },
    {
        "id": "evidence-runs",
        "acts": "Run the three evidence kinds once each at H1, serially; no run is started by this preparation.",
        "commands": (
            "make release-evidence-plan",
            "make release-evidence-run KIND=repro-fresh",
            "make release-evidence-run KIND=dataset-profile",
            "make release-evidence-run KIND=rig-smoke",
        ),
        "needs_state": "h1",
    },
    {
        "id": "collect",
        "acts": "Copy ended records into the working copy; do not commit yet.",
        "commands": ("make release-evidence-collect",),
        "needs_state": "h1",
    },
    {
        "id": "manual-register",
        "acts": "Manual registration half of D202/D261; commands.sh prints the exact checklist and stops.",
        "manual": True,
        "commands": (),
    },
    {
        "id": "evidence-commit",
        "acts": "Close and commit the evidence records alone as E.",
        "commands": (
            "make evidence-order-closure",
            "make release-evidence-register REGISTER_ARGS=--check",
            "make release-evidence-commit",
            "expect-stage evidence",
        ),
        "needs_state": "h1",
        "writes_state": "evidence",
    },
    {
        "id": "holder-2",
        "acts": "Make H2 from E.",
        "commands": (REQUIRE_MISSING_HOLDER, "make release-holder"),
        "needs_state": "evidence",
        "writes_state": "h2",
    },
    {
        "id": "validate-holder-2",
        "acts": "Validate H2 and the evidence walk before anything is pushed.",
        "commands": (
            REQUIRE_HOLDER_CURRENT,
            "expect-stage final",
            "make release-holder-verify",
            "make release-holder-sweep with an outside-tree record",
            "check-sweep h2 requires an exact pass at HEAD",
            "make validate",
            "make release-evidence-status",
            "make release-evidence-plan",
            "make evidence-order-walk",
            "make release-manifest-check",
        ),
        "needs_state": "h2",
    },
    {
        "id": "push-holder-2",
        "acts": "Push H2 only, without force, and verify the remote branch tip byte for byte.",
        "commands": ("<internal: fast-forward-only branch push and ls-remote comparison>",),
        "needs_state": "h2",
        "pushes": True,
    },
    {
        "id": "observe-holder-2",
        "acts": "After the hosted validate run at H2 is complete, record it green or red as O.",
        "commands": (
            "make post-holder-last-link   # identify the completed run first",
            "RUN=<id> sh commands.sh observe-holder-2",
            "make post-holder-check",
            REQUIRE_HOLDER_CURRENT,
            "make release-evidence-status",
        ),
        "needs_state": "h2",
        "writes_state": "observation",
        "manual_input": "RUN",
    },
    {
        "id": "push-observation",
        "acts": "Push O only, without force, and verify the remote branch tip byte for byte.",
        "commands": ("<internal: fast-forward-only branch push and ls-remote comparison>",),
        "needs_state": "observation",
        "pushes": True,
    },
    {
        "id": "hosted-last-link",
        "acts": "Read the hosted run at O; red is evidence too and is never rewritten green.",
        "commands": ("make post-holder-last-link",),
        "needs_state": "observation",
    },
    {
        "id": "note-last-link",
        "acts": "Keep the run at O as a git note and export it beside the integration report.",
        "commands": (
            "RUN=<id> sh commands.sh note-last-link",
            "make post-holder-notes-check",
            "make post-holder-notes-status",
        ),
        "needs_state": "observation",
        "manual_input": "RUN",
    },
    {
        "id": "final-evidence-audit",
        "acts": "Re-check the ordering, cap, growth policy and post-holder chain after the note.",
        "commands": (
            "make evidence-order-walk",
            "make evidence-growth-policy",
            "make hygiene",
            "make post-holder-check",
            "make post-holder-notes-check",
        ),
        "needs_state": "observation",
    },
    {
        "id": "integration-counts-block",
        "acts": "After O, generate the machine integration-counts and recorded-red-run block for the handover report.",
        "commands": ("make integration-counts BASE=<base> > integration-counts.block",),
        "needs_state": "observation",
        "writes_state": "counts-block",
    },
    {
        "id": "integration-report-check",
        "acts": "Atomically place the generated block in the handover report, then hold the report to it and to the red-run account.",
        "commands": ("REPORT=<path> sh commands.sh integration-report-check",),
        "needs_state": "counts-block",
        "manual_input": "REPORT",
    },
)

MANUAL_REGISTER = (
    "1. Run `make release-evidence-register` and inspect every file it writes.",
    "2. By hand, add the new rig record name to docs/REPRODUCE.md and tests/test_repro_record.py when R5 produced one.",
    "3. By hand, add the test of a new clone report to tests/test_repro_runs.py when R3 produced one.",
    "4. By hand, write the dated docs/DECISIONS.md entry, including every collect line marked `To be said where the record is registered` or `not copied`.",
    "5. Run `make release-evidence-register REGISTER_ARGS=--check`; only then invoke `sh commands.sh evidence-commit`.",
)


def _git(root: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(r.stderr.strip() or f"git {' '.join(args)} failed")
    return r.stdout.strip()


def clean(root: Path) -> bool:
    return not _git(root, "status", "--porcelain")


def check_cap(root: Path = ROOT) -> tuple[int, int, int]:
    visible = hygiene.visible_tree_bytes(root)
    limit = hygiene.MAX_TREE_BYTES
    return visible, limit, limit - visible


def cap_text(root: Path = ROOT) -> str:
    visible, limit, headroom = check_cap(root)
    return f"tracked/visible tree {visible} bytes; cap {limit}; headroom {headroom}"


def valid_branch(branch: str) -> bool:
    return bool(BRANCH_RX.fullmatch(branch)) and ".." not in branch and not branch.endswith("/")


def validate_inputs(base: str, branch: str) -> None:
    if not HEX40.fullmatch(base):
        raise SystemExit("integration-endgame: --base must be a full 40-character commit id")
    if not valid_branch(branch):
        raise SystemExit("integration-endgame: unsafe branch name")


def _read_json(path: Path) -> dict:
    try:
        body = json.loads(path.read_text())
    except (OSError, ValueError) as e:
        raise SystemExit(f"integration-endgame: {path} cannot be read: {e}") from e
    if not isinstance(body, dict):
        raise SystemExit(f"integration-endgame: {path} is not a JSON object")
    return body


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def check_prediction_files(out: Path, expected_commit: str) -> dict:
    """Hold the two stored predictions to the exact gates the endgame needs."""
    problems = []
    holder = _read_json(out / HOLDER_PREDICTION)
    order = _read_json(out / ORDER_PREDICTION)
    if holder.get("schema") != "lacuna-release-holder-prevalidate/2":
        problems.append(f"{HOLDER_PREDICTION}: not a holder prediction")
    if holder.get("question") != "predict" or holder.get("commit") != expected_commit:
        problems.append(f"{HOLDER_PREDICTION}: not a prediction of C")
    if holder.get("verdict") != "nothing stale found":
        problems.append(f"{HOLDER_PREDICTION}: verdict is {holder.get('verdict')!r}")
    tests = holder.get("tests")
    key = "pass_at_the_commit_and_fail_at_the_made_up_holder"
    if not isinstance(tests, dict) or not isinstance(tests.get(key), list):
        problems.append(f"{HOLDER_PREDICTION}: tests.{key} is missing or not a list")
    elif tests[key]:
        problems.append(f"{HOLDER_PREDICTION}: {len(tests[key])} test(s) flip at every holder")
    if order.get("schema") != "lacuna-evidence-order/1":
        problems.append(f"{ORDER_PREDICTION}: not an evidence-order prediction")
    if order.get("question") != "predict" or order.get("commit") != expected_commit:
        problems.append(f"{ORDER_PREDICTION}: not a prediction of C")
    if order.get("verdict") != "every made-up record can be placed":
        problems.append(f"{ORDER_PREDICTION}: verdict is {order.get('verdict')!r}")
    if order.get("depth") is not None:
        problems.append(f"{ORDER_PREDICTION}: depth is {order.get('depth')!r}, not all")
    for key in ("new", "outside", "registering_commands_failed", "placements_over_tree_limit"):
        if not isinstance(order.get(key), list):
            problems.append(f"{ORDER_PREDICTION}: {key} is missing or not a list")
        elif order[key]:
            problems.append(f"{ORDER_PREDICTION}: {key} is not empty")
    if not isinstance(order.get("flipped"), dict):
        problems.append(f"{ORDER_PREDICTION}: flipped is missing or not an object")
    elif order["flipped"]:
        problems.append(f"{ORDER_PREDICTION}: flipped is not empty: {sorted(order['flipped'])}")
    summary = {
        "schema": "lacuna-integration-endgame-predictions/1",
        "commit": expected_commit,
        "files": {},
        "verdict": "pass" if not problems else "fail",
        "problems": problems,
    }
    for name in (HOLDER_PREDICTION, ORDER_PREDICTION):
        data = (out / name).read_bytes()
        summary["files"][name] = {"sha256": _sha256_bytes(data), "bytes": len(data)}
    (out / "predictions.checked.json").write_text(json.dumps(summary, indent=1) + "\n")
    return summary


def check_sweep_file(out: Path, state: str, head: str) -> list[str]:
    """Why the stored sweep of h1/h2 is not an exact pass at that holder."""
    if state not in SWEEPS:
        raise SystemExit("integration-endgame: sweep state must be h1 or h2")
    path = out / SWEEPS[state]
    body = _read_json(path)
    problems = []
    if body.get("schema") != "lacuna-release-holder-prevalidate/2":
        problems.append("not a holder-prevalidate record")
    if body.get("question") != "sweep":
        problems.append(f"question is {body.get('question')!r}, not sweep")
    if body.get("commit") != head:
        problems.append(f"commit is {str(body.get('commit'))[:12]}, not HEAD {head[:12]}")
    if body.get("is_a_holder") is not True:
        problems.append("the swept commit is not a holder")
    if body.get("verdict") != "nothing stale found":
        problems.append(f"verdict is {body.get('verdict')!r}")
    tests = body.get("tests")
    if not isinstance(tests, dict) or not isinstance(tests.get("failing"), list):
        problems.append("tests.failing is missing or not a list")
    elif tests["failing"]:
        problems.append(f"{len(tests['failing'])} test(s) fail at the holder")
    return [f"{SWEEPS[state]}: {p}" for p in problems]


def expect_stage(want: str, repo: Path = ROOT) -> int:
    """Machine-check the release-evidence stage instead of trusting a printed plan."""
    import release_evidence as rel

    got = rel.stage(repo)["stage"]
    print(f"integration-endgame: release-evidence stage is {got}; required {want}")
    return 0 if got == want else 1


# Rollback ------------------------------------------------------------------------------


def porcelain(repo: Path) -> list[dict]:
    """Changed and untracked paths, parsed from git's NUL status format."""
    r = subprocess.run(
        ["git", "-C", str(repo), "status", "--porcelain=v1", "-z", "--untracked-files=all"],
        capture_output=True,
    )
    if r.returncode:
        raise SystemExit(r.stderr.decode(errors="replace") or "git status failed")
    out, fields = [], iter(r.stdout.split(b"\0"))
    for raw in fields:
        if not raw:
            continue
        text = raw.decode("utf-8", "surrogateescape")
        code, path = text[:2], text[3:]
        if code[0] in "RC":
            next(fields, None)
        out.append({"path": path, "code": code, "untracked": code == "??"})
    return out


def rollback_path_allowed(path: str) -> bool:
    """True only for paths the endgame itself may have made dirty."""
    import release_evidence as rel
    import release_manifest as rm

    return (
        path in rm.RECORD_PATHS
        or path.startswith(rm.OBSERVATIONS_DIR + "/")
        or rel.path_class(path) is not None
    )


def remote_branch_tip(repo: Path, branch: str) -> str | None:
    """The remote tip, failing closed when it cannot be read: rollback never guesses."""
    r = subprocess.run(
        ["git", "-C", str(repo), "ls-remote", "origin", f"refs/heads/{branch}"],
        capture_output=True,
        text=True,
    )
    if r.returncode:
        raise SystemExit(
            "integration-endgame: rollback cannot read the remote branch tip, so it does not "
            f"guess what is published: {r.stderr.strip()}"
        )
    first = r.stdout.splitlines()[0].split()[0] if r.stdout.splitlines() else ""
    return first or None


def _ancestor(repo: Path, old: str, new: str) -> bool:
    return (
        subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", old, new]).returncode
        == 0
    )


def _write_git_output(repo: Path, path: Path, *args: str) -> dict:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True)
    if r.returncode:
        raise SystemExit(r.stderr.decode(errors="replace") or f"git {' '.join(args)} failed")
    path.write_bytes(r.stdout)
    return {"sha256": _sha256_bytes(r.stdout), "bytes": len(r.stdout)}


def _state_commit(out: Path, name: str) -> str:
    try:
        commit = (out / name).read_text().strip()
    except OSError as e:
        raise SystemExit(f"integration-endgame: state {name} is missing: {e}") from e
    if not HEX40.fullmatch(commit):
        raise SystemExit(f"integration-endgame: state {name} is not a full commit id")
    return commit


def verify_rollback_target(repo: Path, out: Path, name: str, target: str, c: str) -> None:
    """Refuse to treat a bare hash in a state file as the role the endgame means."""
    import release_evidence as rel
    import release_holder as rh

    try:
        if name == "h1" and (target == c or rh.release_commit(repo, target) != c):
            raise SystemExit(f"integration-endgame: {target[:12]} is not H1, a holder of C")
        if name == "evidence":
            h1 = _state_commit(out, "h1")
            if not rel.evidence_only(repo, target) or rh.parents(repo, target) != [h1]:
                raise SystemExit(
                    f"integration-endgame: {target[:12]} is not E, records alone on H1"
                )
        if name == "h2":
            evidence = _state_commit(out, "evidence")
            if target == evidence or rh.release_commit(repo, target) != evidence:
                raise SystemExit(f"integration-endgame: {target[:12]} is not H2, a holder of E")
    except (rel.EvidenceError, rh.HolderError) as e:
        raise SystemExit(f"integration-endgame: rollback target cannot be read: {e}") from e


def rollback_package(repo: Path, out: Path, name: str) -> dict:
    """Reset the local line to a pre-push endgame state after preserving it outside git.

    The remote rule is deliberately stricter than git's: the remote tip must be absent,
    the target, or behind the target. Anything else means the line being abandoned may
    be public, and rollback refuses rather than rewriting or inventing a forward fix.
    """
    if name not in ROLLBACK_TARGETS:
        raise SystemExit(f"integration-endgame: rollback target must be one of {ROLLBACK_TARGETS}")
    pkg, problems = read_package(out)
    if problems:
        raise SystemExit("integration-endgame: package does not check: " + "; ".join(problems))
    branch = pkg["source"]["branch"]
    now_branch = _git(repo, "symbolic-ref", "--quiet", "--short", "HEAD")
    if now_branch != branch:
        raise SystemExit(f"integration-endgame: HEAD is on {now_branch}, not {branch}")
    c = pkg["source"]["commit"]
    target = c if name == "c" else _state_commit(out, name)
    verify_rollback_target(repo, out, name, target, c)
    before = _git(repo, "rev-parse", "HEAD")
    if not _ancestor(repo, target, before):
        raise SystemExit(
            f"integration-endgame: rollback target {target[:12]} is not an ancestor of HEAD"
        )
    remote = remote_branch_tip(repo, branch)
    if remote and remote != target and not _ancestor(repo, remote, target):
        raise SystemExit(
            "integration-endgame: rollback refused: the remote branch tip is neither the "
            "target nor behind it, so abandoning local commits could rewrite published work. "
            "No force push or remote deletion is part of this package."
        )
    dirty = porcelain(repo)
    bad = [x["path"] for x in dirty if not rollback_path_allowed(x["path"])]
    if bad:
        raise SystemExit(
            "integration-endgame: rollback refused: paths outside the release/evidence "
            f"surfaces would be lost: {', '.join(sorted(bad)[:10])}"
        )
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    keep = out / "rollback" / f"{stamp}-{name}"
    n = 1
    while keep.exists():
        n += 1
        keep = out / "rollback" / f"{stamp}-{name}-{n}"
    (keep / "untracked").mkdir(parents=True)
    record = {
        "schema": ROLLBACK_SCHEMA,
        "package_schema": SCHEMA,
        "rollback_dir": str(keep),
        "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "branch": branch,
        "target_name": name,
        "target": target,
        "head_before": before,
        "remote_tip_before": remote,
        "dirty": dirty,
        "preserved": {},
        "untracked": [],
    }
    record["preserved"]["status.z"] = _write_git_output(
        repo,
        keep / "status.z",
        "status",
        "--porcelain=v1",
        "-z",
        "--untracked-files=all",
    )
    record["preserved"]["commits.patch"] = _write_git_output(
        repo, keep / "commits.patch", "format-patch", "--binary", "--stdout", f"{target}..{before}"
    )
    record["preserved"]["staged.diff"] = _write_git_output(
        repo, keep / "staged.diff", "diff", "--cached", "--binary"
    )
    record["preserved"]["worktree.diff"] = _write_git_output(
        repo, keep / "worktree.diff", "diff", "--binary"
    )
    for item in dirty:
        if not item["untracked"]:
            continue
        src, dst = repo / item["path"], keep / "untracked" / item["path"]
        if src.is_file():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            data = src.read_bytes()
            record["untracked"].append(
                {"path": item["path"], "sha256": _sha256_bytes(data), "bytes": len(data)}
            )
    (keep / "rollback-planned.json").write_text(json.dumps(record, indent=1) + "\n")
    for item in dirty:
        if item["untracked"]:
            (repo / item["path"]).unlink(missing_ok=True)
    _git(repo, "reset", "--hard", target)
    after_dirty = porcelain(repo)
    if after_dirty:
        raise SystemExit(
            "integration-endgame: rollback reset but the copy is not clean; preserved state is "
            f"in {keep}: {after_dirty[:5]}"
        )
    order = list(STATE_ORDER)
    drop = order if name == "c" else order[order.index(name) + 1 :]
    for state in drop:
        (out / state).unlink(missing_ok=True)
    done = {p.name: p.read_text() for p in sorted(out.glob("done-*")) if p.is_file()}
    for marker in out.glob("done-*"):
        if marker.is_file():
            marker.unlink()
    record["head_after"] = _git(repo, "rev-parse", "HEAD")
    record["states_removed"] = drop
    record["done_markers_removed"] = done
    record["reversal"] = (
        "The abandoned commits remain as git objects. Before any further reset, "
        f"`git reset --hard {before}` restores the local committed line; the two diff files "
        "and untracked/ restore uncommitted evidence work. Never use this to rewrite a "
        "published branch."
    )
    (keep / "rollback.json").write_text(json.dumps(record, indent=1) + "\n")
    print(f"integration-endgame: rolled back {before[:12]} to {target[:12]} ({name})")
    print(f"integration-endgame: preserved the abandoned state in {keep}")
    return record


# Endpoint custody ----------------------------------------------------------------------


def custody_meta_sound(row):
    return (
        isinstance(row, dict)
        and set(row) == set(CUSTODY_ROW_KEYS)
        and row["schema"] == CUSTODY_SCHEMA
        and row["boundary"] == CUSTODY_BOUNDARY
        and endpoint_evidence_sound(row["evidence"])
        and isinstance(row["phase"], str)
        and re.fullmatch(r"[A-Za-z0-9._-]+", row["phase"])
        and isinstance(row["log"], str)
        and CUSTODY_SUM.fullmatch("0" * 64 + "  " + row["log"])
        and type(row["exit"]) is int
        and 0 <= row["exit"] <= 255
        and type(row["clean_after"]) is bool
        and all(
            isinstance(row[k], str) and HEX40.fullmatch(row[k])
            for k in ("head_before", "head_after")
        )
    )


def custody_check(out, repo: Path | None = None):
    (pkg, problems), rows, seen = read_package(out), [], set()
    bad = problems.append
    if pkg.get("endpoint_custody") != CUSTODY_META:
        bad("endpoint custody metadata is missing or altered")
    logs, manifest = out / "logs", out / "logs" / "SHA256SUMS"
    if logs.is_symlink() or manifest.is_symlink():
        bad("custody logs or manifest is a symlink")
    elif manifest.is_file():
        for n, line in enumerate(manifest.read_text().splitlines(), 1):
            where = f"custody line {n}"
            match = CUSTODY_SUM.fullmatch(line)
            if not match:
                bad(f"{where}: bad sha256sum row")
                continue
            digest, rel = match.groups()
            if rel in seen:
                bad(f"{where}: repeated payload")
                continue
            path = out / rel
            if path.is_symlink() or not path.is_file():
                bad(f"{where}: payload missing or not regular")
                continue
            data = path.read_bytes()
            seen.add(rel)
            if _sha256_bytes(data) != digest:
                bad(f"{where}: payload bytes do not match")
            if rel.endswith(".meta"):
                try:
                    row = loads_without_duplicate_keys(data)
                except DuplicateKeyError as exc:
                    bad(f"{where}: {exc}")
                    continue
                except ValueError:
                    bad(f"{where}: metadata is not JSON")
                    continue
                if not custody_meta_sound(row):
                    bad(f"{where}: bad metadata or boundary")
                    continue
                if row["log"] != rel[:-5] or not Path(rel).name.startswith(row["phase"] + "-"):
                    bad(f"{where}: metadata does not name its log")
                rows.append((rel, row))
            elif hygiene.key_findings(data.decode("utf-8", errors="ignore"), rel):
                bad(f"{where}: key-shaped/home-path string; value not echoed")
        pairs = {x for x in seen if x.endswith(".log")}
        pairs ^= {x[:-5] for x in seen if x.endswith(".log.meta")}
        for rel in sorted(pairs):
            bad(f"{rel}: log/metadata pair is incomplete")
        extra = [
            p.name
            for p in logs.iterdir()
            if p.name != "SHA256SUMS" and f"logs/{p.name}" not in seen
        ]
        if extra:
            bad("unindexed custody bytes: " + ", ".join(sorted(extra)))
    elif logs.exists() and any(logs.iterdir()):
        bad("durable logs exist without a custody manifest")
    serial = out / "serial-gate-custody"
    if serial.exists() or (out / "done-ordinary-broad-validation").exists():
        _meta, serial_problems = serial_gate_custody.check_package(repo or ROOT, serial)
        problems.extend("serial-gate custody: " + p for p in serial_problems)
    return rows, problems


def package(root: Path, base: str, branch: str) -> dict:
    validate_inputs(base, branch)
    visible, limit, headroom = check_cap(root)
    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "purpose": "Execute integration content C through H1, validation, evidence, E, H2, validation, push and hosted observation without spending a byte of the tracked tree on the package.",
        "endpoint_custody": dict(CUSTODY_META),
        "machine_gates": {
            "ordinary_validation": (
                "the integration plan's static/generated gates pass at C",
                f"{SERIAL_GATE} exits 0 at C before prediction or holder creation",
            ),
            "phase_order": "after repair-gates, each phase requires the prior phase's done marker at the same HEAD; rollback conservatively removes every done marker",
            "pre_holder": (
                "clean C on the prepared branch",
                "tree-cap headroom nonnegative",
                "make release-holder-preflight exits 0",
                f"{HOLDER_PREDICTION} is of C with verdict 'nothing stale found'",
                f"{ORDER_PREDICTION} is of C with verdict 'every made-up record can be placed'",
            ),
            "holders": (
                "each sweep is written outside the tree, names HEAD, is_a_holder true and verdict 'nothing stale found'",
                "make release-holder-verify, make validate and the evidence-order stage check pass before evidence or push",
            ),
        },
        "rollback": {
            "schema": ROLLBACK_SCHEMA,
            "commands": {name: f"sh commands.sh rollback-{name}" for name in ROLLBACK_TARGETS},
            "targets": {
                "c": "before H1 validation, evidence runs or a failed H1 build",
                "h1": "before evidence registration or after a failed evidence commit",
                "evidence": "after a failed H2 build or validation",
                "h2": "after a failed local observation commit",
            },
            "publication_rule": "rollback runs only when the remote tip is absent, the target, or behind the target; otherwise it refuses and never force-pushes",
            "point_of_no_return": "a successful H2 push closes rollback to evidence or earlier; a successful observation push closes rollback to H2 or earlier",
            "preservation_rule": "before reset it writes commits.patch, staged/worktree diffs, status bytes and copies of allowed untracked evidence files under rollback/",
        },
        "source": {
            "commit": _git(root, "rev-parse", "HEAD"),
            "base": base,
            "branch": branch,
            "visible_tree_bytes": visible,
            "tree_cap_bytes": limit,
            "headroom_bytes": headroom,
        },
        "wave18_account": {
            "red_hosted_run": RED_RUN,
            "red_hosted_run_commit": RED_COMMIT,
            "must_be_in_integration_report": True,
            "in_tree_record_required": False,
            "why": "The run was of ordinary red content, not of a holder; the report must account for it honestly and the byte cap is not spent on pretending it was post-holder evidence.",
        },
        "repair_surfaces": list(REPAIR_SURFACES),
        "byte_cap": {
            "rule": "check-cap runs before every commit phase and immediately after a holder or observation commit before that state is accepted; evidence-order prediction prices made-up evidence placement before the first holder; the package itself is outside the tracked tree",
            "carry_policy": "No post-holder carry is executed here. A carry requires rederivation with make post-holder-carry-path at the integration HEAD and a compliant owner/cap path; a cap refusal is not bypassed.",
        },
        "non_goals": (
            "no owner decision, adoption, removal, expiry, external-evidence substitution or cap move",
            "no tag, release upload, pull request, notes-ref push or arXiv action",
            "no force push and no branch other than the prepared branch",
            "no claim that a red hosted run is green",
        ),
        "phases": list(PHASES),
        "manual_register": list(MANUAL_REGISTER),
        "report_required_facts": (
            RED_RUN,
            RED_COMMIT,
            "the wave-18 branch was pushed after the integrator report and its hosted validate run failed",
            "the machine-generated integration-counts block is pasted after the observation commit, not before it",
        ),
    }


def q(value: str) -> str:
    return shlex.quote(value)


def commands_sh(pkg: dict) -> str:
    root = q(str(ROOT))
    branch = pkg["source"]["branch"]
    base = pkg["source"]["base"]
    c = pkg["source"]["commit"]
    repair_pytest = " ".join(REPAIR_TESTS)
    red_account = " ".join(pkg["report_required_facts"][:2])
    custody_schema = q(CUSTODY_SCHEMA)
    custody_boundary = q(CUSTODY_BOUNDARY)
    custody_evidence = q(json.dumps(CUSTODY_EVIDENCE, separators=(",", ":")))
    return f"""#!/bin/sh
# Generated by scripts/integration_endgame.py. Prepares nothing green: every gate decides.
set -eu
PKG=$(cd "$(dirname "$0")" && pwd)
ROOT={root}
BRANCH={q(branch)}
BASE={q(base)}
C={q(c)}
cd "$ROOT"

mark() {{
  printf '{{"phase":"%s","utc":"%s"}}\\n' "$1" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$PKG/journal.jsonl"
}}
need_clean() {{
  test -z "$(git status --porcelain)" || {{ echo "endgame: working copy is not clean" >&2; exit 2; }}
}}
need_head() {{
  test "$(git rev-parse HEAD)" = "$1" || {{ echo "endgame: HEAD is not $1" >&2; exit 2; }}
}}
need_state() {{
  test -f "$PKG/$1" || {{ echo "endgame: state $1 is missing; earlier phase not ended" >&2; exit 2; }}
}}
state_head() {{
  need_state "$1"; need_head "$(cat "$PKG/$1")"
}}
write_state() {{
  printf '%s\\n' "$(git rev-parse HEAD)" > "$PKG/$1"
}}
write_done() {{
  printf '%s %s\\n' "$1" "$(git rev-parse HEAD)" > "$PKG/done-$1"
}}
need_done() {{
  test -f "$PKG/done-$1" || {{ echo "endgame: phase $1 has not completed at this HEAD" >&2; exit 2; }}
  done_phase=; done_head=
  read done_phase done_head < "$PKG/done-$1" || {{ echo "endgame: done-$1 is unreadable" >&2; exit 2; }}
  test "$done_phase" = "$1" || {{ echo "endgame: done-$1 names $done_phase" >&2; exit 2; }}
  test "$done_head" = "$(git rev-parse HEAD)" || {{ echo "endgame: done-$1 is for $done_head, not HEAD" >&2; exit 2; }}
}}
cap() {{
  uv run python scripts/integration_endgame.py check-cap
}}
remote_tip() {{
  remote_out=$(git ls-remote origin "refs/heads/$BRANCH") || {{
    echo "endgame: the remote tip of $BRANCH cannot be read" >&2; exit 2
  }}
  printf '%s\n' "$remote_out" | awk 'NR==1 {{print $1}}'
}}
push_tip() {{
  before=$(remote_tip)
  if [ -n "$before" ] && ! git merge-base --is-ancestor "$before" HEAD; then
    echo "endgame: remote $BRANCH is not behind HEAD; refusing a non-fast-forward" >&2; exit 2
  fi
  git push origin HEAD:refs/heads/"$BRANCH"
  after=$(remote_tip)
  test "$after" = "$(git rev-parse HEAD)" || {{ echo "endgame: remote tip is not HEAD after push" >&2; exit 1; }}
}}
manual_register() {{
  cat <<'EOF'
{chr(10).join(MANUAL_REGISTER)}
EOF
}}

phase_repair_gates() {{
  need_head "$C"; need_clean; cap
  make lint
  make privacy-gate
  make hygiene
  make decision-reference-audit
  make owner-decision-packets-check
  make dataset-tests-one-share-decision-check
  make dataset-tests-one-share-execution-check
  make availability-owner-execution-check
  uv run python scripts/study6_whatif.py --check
  make integration-counts-record-check
  make ci-runs-check
  make post-holder-check
  make post-holder-notes-check
  make release-evidence-register REGISTER_ARGS=--check
  make evidence-growth-policy
  make statistical-claim-audit-check
  make floor-census-fixtures-check
  make tree-cap-integration-check
  uv run pytest -q {repair_pytest}
}}
phase_ordinary_broad_validation() {{
  need_head "$C"; need_clean; cap; need_done repair-gates
  LACUNA_DATASET_TESTS_SHARDS=1 uv run pytest -q
}}
phase_pre_holder_prediction() {{
  need_head "$C"; need_clean; cap; need_done ordinary-broad-validation
  {REQUIRE_MISSING_HOLDER}
  test "$(git symbolic-ref --quiet --short HEAD)" = "$BRANCH" || {{ echo "endgame: C is not on $BRANCH" >&2; exit 2; }}
  uv run python scripts/integration_endgame.py expect-stage content
  make release-holder-preflight
  make release-holder-predict "PREVALIDATE_ARGS=--out=$PKG/{HOLDER_PREDICTION}"
  make evidence-order-predict "EVIDENCE_ORDER_ARGS=--depth all --out=$PKG/{ORDER_PREDICTION}"
  uv run python scripts/integration_endgame.py check-predictions "$PKG"
}}
phase_holder_1() {{
  need_head "$C"; need_clean; cap; need_done pre-holder-prediction
  {REQUIRE_MISSING_HOLDER}
  make release-holder
  cap
  write_state h1
}}
phase_validate_holder_1() {{
  state_head h1; need_clean; cap; need_done holder-1
  {REQUIRE_HOLDER_CURRENT}
  make release-holder-verify
  make release-holder-sweep "PREVALIDATE_ARGS=--out=$PKG/{SWEEPS["h1"]}"
  uv run python scripts/integration_endgame.py check-sweep "$PKG" h1
  make validate
}}
phase_evidence_runs() {{
  state_head h1; need_clean; cap; need_done validate-holder-1
  make release-evidence-plan
  make release-evidence-run KIND=repro-fresh
  make release-evidence-run KIND=dataset-profile
  make release-evidence-run KIND=rig-smoke
}}
phase_collect() {{
  state_head h1; need_clean; cap; need_done evidence-runs
  make release-evidence-collect
}}
phase_manual_register() {{
  state_head h1; need_done collect
  manual_register
}}
phase_evidence_commit() {{
  state_head h1; cap; need_done manual-register
  make evidence-order-closure
  make release-evidence-register REGISTER_ARGS=--check
  make release-evidence-commit
  write_state evidence
  uv run python scripts/integration_endgame.py expect-stage evidence
}}
phase_holder_2() {{
  state_head evidence; need_clean; cap; need_done evidence-commit
  {REQUIRE_MISSING_HOLDER}
  make release-holder
  cap
  write_state h2
}}
phase_validate_holder_2() {{
  state_head h2; need_clean; cap; need_done holder-2
  {REQUIRE_HOLDER_CURRENT}
  uv run python scripts/integration_endgame.py expect-stage final
  make release-holder-verify
  make release-holder-sweep "PREVALIDATE_ARGS=--out=$PKG/{SWEEPS["h2"]}"
  uv run python scripts/integration_endgame.py check-sweep "$PKG" h2
  make validate
  make release-evidence-status
  make release-evidence-plan
  make evidence-order-walk
  make release-manifest-check
}}
phase_push_holder_2() {{
  state_head h2; need_clean; need_done validate-holder-2
  push_tip
}}
phase_observe_holder_2() {{
  state_head h2; need_clean; need_done push-holder-2
  test -n "${{RUN:-}}" || {{ echo "endgame: RUN=<completed hosted run id> is needed" >&2; exit 2; }}
  make post-holder-record RUN="$RUN"
  cap
  write_state observation
  uv run python scripts/integration_endgame.py expect-stage final
  make post-holder-check
  {REQUIRE_HOLDER_CURRENT}
  make release-evidence-status
}}
phase_push_observation() {{
  state_head observation; need_clean; need_done observe-holder-2
  push_tip
}}
phase_hosted_last_link() {{
  state_head observation; need_clean; need_done push-observation
  make post-holder-last-link
}}
phase_note_last_link() {{
  state_head observation; need_clean; need_done hosted-last-link
  test -n "${{RUN:-}}" || {{ echo "endgame: RUN=<completed hosted run id at the observation commit> is needed" >&2; exit 2; }}
  make post-holder-note RUN="$RUN"
  make post-holder-notes-check
  make post-holder-notes-status
  out="$PKG/post-holder-note-$RUN.export"
  make post-holder-notes-export RUN="$RUN" OUT="$out"
  sha256sum "$out"
}}
phase_final_evidence_audit() {{
  state_head observation; need_clean; cap; need_done note-last-link
  make evidence-order-walk
  make evidence-growth-policy
  make hygiene
  make post-holder-check
  make post-holder-notes-check
}}
phase_integration_counts_block() {{
  state_head observation; need_clean; need_done final-evidence-audit
  make integration-counts BASE="$BASE" > "$PKG/integration-counts.block"
  cat "$PKG/integration-counts.block"
  write_state counts-block
}}
phase_integration_report_check() {{
  state_head observation; need_clean; need_done integration-counts-block
  need_state counts-block
  test -n "${{REPORT:-}}" || {{ echo "endgame: REPORT=<integration report path> is needed" >&2; exit 2; }}
  test -f "$REPORT" || {{ echo "endgame: no such report: $REPORT" >&2; exit 2; }}
  make integration-counts BASE="$BASE" > "$PKG/integration-counts.now"
  cmp -s "$PKG/integration-counts.block" "$PKG/integration-counts.now" || {{ echo "endgame: the counts moved after the block was written" >&2; exit 1; }}
  cat "$PKG/integration-counts.block"
  make integration-counts-place BASE="$BASE" REPORT="$REPORT"
  make integration-counts-check BASE="$BASE" REPORT="$REPORT"
  grep -F {q(RED_RUN)} "$REPORT" >/dev/null
  grep -F {q(RED_COMMIT)} "$REPORT" >/dev/null
  grep -F "hosted validate run failed" "$REPORT" >/dev/null
  echo "endgame: report machine-count gate and red-run account tokens present ({red_account})"
}}

rollback_for() {{
  case "$1" in
    repair-gates|ordinary-broad-validation|pre-holder-prediction|holder-1|validate-holder-1|evidence-runs) echo c ;;
    collect|manual-register|evidence-commit) echo h1 ;;
    holder-2|validate-holder-2|push-holder-2) echo evidence ;;
    observe-holder-2|push-observation) echo h2 ;;
    *) echo none ;;
  esac
}}
endgame_exit() {{
  rc=$?
  if [ "$rc" -ne 0 ] && [ -n "${{ENDGAME_PHASE:-}}" ]; then
    target=$(rollback_for "$ENDGAME_PHASE")
    if [ "$target" != none ]; then
      echo "endgame: phase $ENDGAME_PHASE failed with exit $rc" >&2
      echo "endgame: exact local rollback, after inspection: sh $PKG/commands.sh rollback-$target" >&2
      echo "endgame: rollback refuses a published tip and preserves what it abandons" >&2
    fi
  fi
}}
trap endgame_exit EXIT
phase_rollback() {{
  uv run python scripts/integration_endgame.py rollback "$PKG" "$1"
}}

if [ "${{1:-}}" != --endgame-logged ]; then
  mkdir -p "$PKG/logs"
  phase_name=$(printf '%s' "${{1:-usage}}" | tr -c 'A-Za-z0-9._-' '_')
  log_base="$PKG/logs/$phase_name-$(date -u +%Y%m%dT%H%M%SZ)"
  phase_log="$log_base.log"
  log_n=1
  while [ -e "$phase_log" ]; do
    log_n=$((log_n + 1))
    phase_log="$log_base-$log_n.log"
  done
  head_before=$(git rev-parse HEAD)
  clean_before=false
  test -z "$(git status --porcelain)" && clean_before=true
  started_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  set +e
  sh "$PKG/commands.sh" --endgame-logged "$@" > "$phase_log.tmp" 2>&1
  rc=$?
  set -e
  mv "$phase_log.tmp" "$phase_log"
  head_after=$(git rev-parse HEAD)
  ended_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  clean_after=false
  test -z "$(git status --porcelain)" && clean_after=true
  rel_log=${{phase_log#$PKG/}}
  printf '{{"schema":"%s","phase":"%s","log":"%s","exit":%s,"head_before":"%s","head_after":"%s","clean_after":%s,"evidence":%s,"boundary":"%s"}}\n' \
    {custody_schema} "$phase_name" "$rel_log" "$rc" "$head_before" "$head_after" "$clean_after" {custody_evidence} {custody_boundary} > "$phase_log.meta"
  (cd "$PKG" && sha256sum "$rel_log" "$rel_log.meta") >> "$PKG/logs/SHA256SUMS"
  if [ "$phase_name" = ordinary-broad-validation ] && [ "$rc" -eq 0 ]; then
    measured_tree=$(git rev-parse 'HEAD^{{tree}}')
    clean_before_arg=
    test "$clean_before" = true && clean_before_arg=--clean-before
    clean_after_arg=
    test "$clean_after" = true && clean_after_arg=--clean-after
    tracked_changed=$({{ git diff --name-only "$head_before" "$head_after"; git status --porcelain --untracked-files=no; }} | wc -l | tr -d ' ')
    uv run python scripts/serial_gate_custody.py pack "$PKG/serial-gate-custody" \
      --log "$phase_log" \
      --measured-commit "$head_after" \
      --measured-tree "$measured_tree" \
      --head-before "$head_before" \
      --head-after "$head_after" \
      --exit-code "$rc" \
      --tracked-files-changed "$tracked_changed" \
      $clean_before_arg \
      $clean_after_arg \
      --started-utc "$started_utc" \
      --ended-utc "$ended_utc" \
      --provenance-kind runner_observed_endpoint
  fi
  cat "$phase_log"
  exit "$rc"
fi
if [ "${{1:-}}" = --endgame-logged ]; then
  shift
fi
ENDGAME_PHASE=${{1:-}}

case "${{1:-}}" in
  repair-gates) phase_repair_gates ;;
  ordinary-broad-validation) phase_ordinary_broad_validation ;;
  pre-holder-prediction) phase_pre_holder_prediction ;;
  holder-1) phase_holder_1 ;;
  validate-holder-1) phase_validate_holder_1 ;;
  evidence-runs) phase_evidence_runs ;;
  collect) phase_collect ;;
  manual-register) phase_manual_register ;;
  evidence-commit) phase_evidence_commit ;;
  holder-2) phase_holder_2 ;;
  validate-holder-2) phase_validate_holder_2 ;;
  push-holder-2) phase_push_holder_2 ;;
  observe-holder-2) phase_observe_holder_2 ;;
  push-observation) phase_push_observation ;;
  hosted-last-link) phase_hosted_last_link ;;
  note-last-link) phase_note_last_link ;;
  final-evidence-audit) phase_final_evidence_audit ;;
  integration-counts-block) phase_integration_counts_block ;;
  integration-report-check) phase_integration_report_check ;;
  rollback-c) phase_rollback c ;;
  rollback-h1) phase_rollback h1 ;;
  rollback-evidence) phase_rollback evidence ;;
  rollback-h2) phase_rollback h2 ;;
  *) echo "usage: sh commands.sh <phase>; phases are in package.json" >&2; exit 2 ;;
esac
case "$1" in
  rollback-*) ;;
  *) write_done "$1" ;;
esac
mark "$1"
"""


def inside(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def write_package(root: Path, out: Path, base: str, branch: str) -> dict:
    if not clean(root):
        raise SystemExit("integration-endgame: write the package from a clean commit")
    visible, limit, headroom = check_cap(root)
    if headroom < 0:
        raise SystemExit(f"integration-endgame: {cap_text(root)}")
    pkg = package(root, base, branch)
    out = out.resolve()
    root_resolved = root.resolve()
    git_dir = root_resolved / ".git"
    if inside(out, root_resolved) and not (git_dir.is_dir() and inside(out, git_dir.resolve())):
        raise SystemExit(
            "integration-endgame: OUT must be outside the tracked working copy or inside .git"
        )
    if any(x.isspace() for x in str(out)):
        raise SystemExit(
            "integration-endgame: OUT must not contain whitespace: make-variable gates use it exactly"
        )
    if out.exists() and any(out.iterdir()):
        raise SystemExit("integration-endgame: OUT exists and is not empty")
    out.mkdir(parents=True, exist_ok=True)
    commands = commands_sh(pkg)
    cpath = out / "commands.sh"
    cpath.write_text(commands)
    cpath.chmod(cpath.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    pkg["files"] = {
        "commands.sh": {
            "sha256": hashlib.sha256(commands.encode()).hexdigest(),
            "bytes": len(commands.encode()),
        }
    }
    (out / "package.json").write_text(json.dumps(pkg, indent=1) + "\n")
    return pkg


def read_package(out: Path) -> tuple[dict, list[str]]:
    problems = []
    try:
        pkg = json.loads((out / "package.json").read_text())
    except (OSError, json.JSONDecodeError) as e:
        return {}, [f"package.json cannot be read: {e}"]
    if pkg.get("schema") != SCHEMA:
        problems.append(f"schema is {pkg.get('schema')!r}, not {SCHEMA!r}")
    try:
        data = (out / "commands.sh").read_bytes()
    except OSError as e:
        problems.append(f"commands.sh cannot be read: {e}")
    else:
        want = (pkg.get("files") or {}).get("commands.sh") or {}
        got = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
        if want != got:
            problems.append("commands.sh is not the file package.json names")
    ids = [p.get("id") for p in pkg.get("phases", [])]
    if ids != [p["id"] for p in PHASES]:
        problems.append("the phase order is not the script's")
    ordinary = next(
        (p for p in pkg.get("phases", []) if p.get("id") == "ordinary-broad-validation"), {}
    )
    if ordinary.get("commands") != [SERIAL_GATE]:
        problems.append("the ordinary serial gate is not the exact one-shard command")
    rollback = pkg.get("rollback") or {}
    want_commands = {name: f"sh commands.sh rollback-{name}" for name in ROLLBACK_TARGETS}
    if rollback.get("schema") != ROLLBACK_SCHEMA or rollback.get("commands") != want_commands:
        problems.append("the rollback commands are not the script's exact four targets")
    for key in ("publication_rule", "point_of_no_return", "preservation_rule"):
        if key not in rollback:
            problems.append(f"the rollback {key.replace('_', ' ')} is missing")
    gates = pkg.get("machine_gates") or {}
    if "pre_holder" not in gates or "holders" not in gates:
        problems.append("the exact pre-holder or holder gates are missing")
    ordinary_gates = " ".join(gates.get("ordinary_validation") or ())
    if SERIAL_GATE not in ordinary_gates or "before prediction" not in ordinary_gates:
        problems.append("the ordinary serial gate is not bound before prediction")
    return pkg, problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="what", required=True)
    w = sub.add_parser("write", help="write package.json and commands.sh outside the tree")
    w.add_argument("out", type=Path)
    w.add_argument("--base", required=True)
    w.add_argument("--branch", required=True)
    c = sub.add_parser("check", help="check a written package and custody bytes; runs nothing")
    c.add_argument("out", type=Path)
    sub.add_parser("check-cap", help="exit 1 if the visible tracked tree is over the byte cap")
    cp = sub.add_parser("check-predictions", help="check the two stored pre-holder predictions")
    cp.add_argument("out", type=Path)
    cs = sub.add_parser("check-sweep", help="check a stored sweep against HEAD")
    cs.add_argument("out", type=Path)
    cs.add_argument("state", choices=tuple(SWEEPS))
    es = sub.add_parser("expect-stage", help="exit 1 unless release-evidence stage is this one")
    es.add_argument("stage", choices=("content", "runs", "collected", "evidence", "final"))
    rb = sub.add_parser("rollback", help="preserve and reset to a pre-push endgame state")
    rb.add_argument("out", type=Path)
    rb.add_argument("target", choices=ROLLBACK_TARGETS)
    args = ap.parse_args(argv)
    if args.what == "check-cap":
        visible, limit, headroom = check_cap(ROOT)
        print(cap_text(ROOT))
        return 0 if headroom >= 0 else 1
    if args.what == "write":
        pkg = write_package(ROOT, args.out, args.base, args.branch)
        print(
            f"wrote {args.out}: {len(pkg['phases'])} phases; "
            f"source {pkg['source']['commit'][:12]}; {cap_text(ROOT)}"
        )
        return 0
    if args.what == "check-predictions":
        pkg, problems = read_package(args.out)
        if problems:
            for p in problems:
                print(p)
            return 2
        summary = check_prediction_files(args.out, pkg["source"]["commit"])
        for p in summary["problems"]:
            print(p)
        print(f"integration-endgame predictions: {summary['verdict']}")
        return 0 if summary["verdict"] == "pass" else 1
    if args.what == "check-sweep":
        problems = check_sweep_file(args.out, args.state, _git(ROOT, "rev-parse", "HEAD"))
        for p in problems:
            print(p)
        print("integration-endgame sweep: " + ("FAIL" if problems else "pass"))
        return 1 if problems else 0
    if args.what == "expect-stage":
        return expect_stage(args.stage, ROOT)
    if args.what == "rollback":
        rollback_package(ROOT, args.out, args.target)
        return 0
    problems = custody_check(args.out)[1]
    for p in problems:
        print(p)
    print("integration-endgame package/custody: " + ("FAIL" if problems else "pass"))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
