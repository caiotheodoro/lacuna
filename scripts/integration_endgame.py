#!/usr/bin/env python3
# ruff: noqa: E501
"""Write the exact wave-19 integration endgame package outside the tracked tree.

  uv run python scripts/integration_endgame.py write OUT --base BASE --branch BRANCH
  uv run python scripts/integration_endgame.py check OUT
  uv run python scripts/integration_endgame.py check-cap

The package is preparation, not evidence: it writes `package.json`, an executable
`commands.sh`, and nothing in the working copy. The shell is phase-wise because the
evidence order has a manual registration half. It pushes only the branch named at
preparation, never a tag or notes ref, and has no publish, pull-request or arXiv step.
D304.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shlex
import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import hygiene  # noqa: E402

SCHEMA = "lacuna-integration-endgame/1"
DECISION = "D304"
RED_RUN = "47625707075"
RED_COMMIT = "b7008e964d5265bfee5d5ed468843b7c0ada1919"
REQUIRE_MISSING_HOLDER = (
    'make release-reconcile RECONCILE_ARGS="--require release-commit-missing-holder"'
)
REQUIRE_HOLDER_CURRENT = 'make release-reconcile RECONCILE_ARGS="--require holder-current"'
BRANCH_RX = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]*[A-Za-z0-9]")
HEX40 = re.compile(r"[0-9a-f]{40}\Z")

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
        "acts": "At C, prove the wave-18 content repairs and the cap before any holder work.",
        "commands": (
            "make lint",
            "make hygiene",
            "make privacy-gate",
            "make decision-reference-audit",
            "make owner-decision-packets-check",
            "make dataset-tests-one-share-decision-check",
            "uv run python scripts/study6_whatif.py --check",
            "uv run pytest " + " ".join(REPAIR_TESTS),
            "make integration-counts-record-check",
            "make ci-runs-check",
            "make post-holder-check",
            "make release-evidence-register REGISTER_ARGS=--check",
            "make evidence-growth-policy",
        ),
    },
    {
        "id": "pre-holder-prediction",
        "acts": "At C, predict holder/evidence placement before spending the holder hour.",
        "commands": (
            REQUIRE_MISSING_HOLDER,
            "make release-holder-preflight",
            "make release-holder-predict",
            "make evidence-order-predict",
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
            "make release-holder-sweep",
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
            "make release-holder-verify",
            "make release-holder-sweep",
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
        "acts": "After O, generate the machine integration-counts block for the handover report.",
        "commands": ("make integration-counts BASE=<base> > integration-counts.block",),
        "needs_state": "observation",
        "writes_state": "counts-block",
    },
    {
        "id": "integration-report-check",
        "acts": "After the generated block is pasted, hold the handover report to it and to the red-run account.",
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


def package(root: Path, base: str, branch: str) -> dict:
    validate_inputs(base, branch)
    visible, limit, headroom = check_cap(root)
    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "purpose": "Execute wave-19 integration from repaired content through H1, evidence, H2, push, hosted observation and post-holder evidence without spending a byte of the tracked tree on the package.",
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
            "rule": "check-cap runs before every commit phase; evidence-order prediction prices made-up evidence placement before the first holder; the package itself is outside the tracked tree",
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
cap() {{
  uv run python scripts/integration_endgame.py check-cap
}}
remote_tip() {{
  git ls-remote origin "refs/heads/$BRANCH" | awk 'NR==1 {{print $1}}'
}}
push_tip() {{
  before=$(remote_tip || true)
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
  make hygiene
  make privacy-gate
  make decision-reference-audit
  make owner-decision-packets-check
  make dataset-tests-one-share-decision-check
  uv run python scripts/study6_whatif.py --check
  uv run pytest {repair_pytest}
  make integration-counts-record-check
  make ci-runs-check
  make post-holder-check
  make release-evidence-register REGISTER_ARGS=--check
  make evidence-growth-policy
}}
phase_pre_holder_prediction() {{
  need_head "$C"; need_clean; cap
  {REQUIRE_MISSING_HOLDER}
  make release-holder-preflight
  make release-holder-predict
  make evidence-order-predict
}}
phase_holder_1() {{
  need_head "$C"; need_clean; cap
  {REQUIRE_MISSING_HOLDER}
  make release-holder
  write_state h1
}}
phase_validate_holder_1() {{
  state_head h1; need_clean; cap
  {REQUIRE_HOLDER_CURRENT}
  make release-holder-verify
  make release-holder-sweep
  make validate
}}
phase_evidence_runs() {{
  state_head h1; need_clean; cap
  make release-evidence-plan
  make release-evidence-run KIND=repro-fresh
  make release-evidence-run KIND=dataset-profile
  make release-evidence-run KIND=rig-smoke
}}
phase_collect() {{
  state_head h1; need_clean; cap
  make release-evidence-collect
}}
phase_manual_register() {{
  manual_register
}}
phase_evidence_commit() {{
  state_head h1; cap
  make evidence-order-closure
  make release-evidence-register REGISTER_ARGS=--check
  make release-evidence-commit
  write_state evidence
}}
phase_holder_2() {{
  state_head evidence; need_clean; cap
  {REQUIRE_MISSING_HOLDER}
  make release-holder
  write_state h2
}}
phase_validate_holder_2() {{
  state_head h2; need_clean; cap
  {REQUIRE_HOLDER_CURRENT}
  make release-holder-verify
  make release-holder-sweep
  make validate
  make release-evidence-status
  make release-evidence-plan
  make evidence-order-walk
  make release-manifest-check
}}
phase_push_holder_2() {{
  state_head h2; need_clean
  push_tip
}}
phase_observe_holder_2() {{
  state_head h2; need_clean
  test -n "${{RUN:-}}" || {{ echo "endgame: RUN=<completed hosted run id> is needed" >&2; exit 2; }}
  make post-holder-record RUN="$RUN"
  write_state observation
  make post-holder-check
  {REQUIRE_HOLDER_CURRENT}
  make release-evidence-status
}}
phase_push_observation() {{
  state_head observation; need_clean
  push_tip
}}
phase_hosted_last_link() {{
  state_head observation; need_clean
  make post-holder-last-link
}}
phase_note_last_link() {{
  state_head observation; need_clean
  test -n "${{RUN:-}}" || {{ echo "endgame: RUN=<completed hosted run id at the observation commit> is needed" >&2; exit 2; }}
  make post-holder-note RUN="$RUN"
  make post-holder-notes-check
  make post-holder-notes-status
  out="$PKG/post-holder-note-$RUN.export"
  make post-holder-notes-export RUN="$RUN" OUT="$out"
  sha256sum "$out"
}}
phase_final_evidence_audit() {{
  state_head observation; need_clean; cap
  make evidence-order-walk
  make evidence-growth-policy
  make hygiene
  make post-holder-check
  make post-holder-notes-check
}}
phase_integration_counts_block() {{
  state_head observation; need_clean
  make integration-counts BASE="$BASE" > "$PKG/integration-counts.block"
  cat "$PKG/integration-counts.block"
  write_state counts-block
}}
phase_integration_report_check() {{
  state_head observation; need_clean
  need_state counts-block
  test -n "${{REPORT:-}}" || {{ echo "endgame: REPORT=<integration report path> is needed" >&2; exit 2; }}
  test -f "$REPORT" || {{ echo "endgame: no such report: $REPORT" >&2; exit 2; }}
  make integration-counts BASE="$BASE" > "$PKG/integration-counts.now"
  cmp -s "$PKG/integration-counts.block" "$PKG/integration-counts.now" || {{ echo "endgame: the counts moved after the block was pasted" >&2; exit 1; }}
  cat "$PKG/integration-counts.block"
  make integration-counts-check BASE="$BASE" REPORT="$REPORT"
  grep -F {q(RED_RUN)} "$REPORT" >/dev/null
  grep -F {q(RED_COMMIT)} "$REPORT" >/dev/null
  grep -F "hosted validate run failed" "$REPORT" >/dev/null
  echo "endgame: report machine-count gate and red-run account tokens present ({red_account})"
}}

case "${{1:-}}" in
  repair-gates) phase_repair_gates ;;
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
  *) echo "usage: sh commands.sh <phase>; phases are in package.json" >&2; exit 2 ;;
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
    return pkg, problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="what", required=True)
    w = sub.add_parser("write", help="write package.json and commands.sh outside the tree")
    w.add_argument("out", type=Path)
    w.add_argument("--base", required=True)
    w.add_argument("--branch", required=True)
    c = sub.add_parser("check", help="check a written package; runs nothing")
    c.add_argument("out", type=Path)
    sub.add_parser("check-cap", help="exit 1 if the visible tracked tree is over the byte cap")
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
    _, problems = read_package(args.out)
    for p in problems:
        print(p)
    print("integration-endgame package: " + ("FAIL" if problems else "pass"))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
