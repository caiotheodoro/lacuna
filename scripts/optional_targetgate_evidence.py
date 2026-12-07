#!/usr/bin/env python3
"""The wave-22 optional target-gated surface evidence record.

`--write` reads the lane's primary logs, held outside the tracked tree under the git
directory, and writes `tests/fixtures/repro/optional_targetgate_2781158.json`. The
committed record carries reconstructed invocations because the raw logs are outside the
tracked tree. Embedded command echo lines are classified and machine-checked rather than
claimed byte-exact. `--check` validates the committed record's shape and internal
arithmetic; it does not turn a historical execution into a claim that the same surface
runs now.

Nothing here uploads, creates a holder, or treats a smoke run as release evidence.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests" / "fixtures" / "repro" / "optional_targetgate_2781158.json"
RIG_RECORD = ROOT / "tests" / "fixtures" / "repro" / "rig_smoke_2781158.json"
SCHEMA = "lacuna-optional-targetgate-evidence/2"
DECISION = "D335"
HOME = Path.home()
SHARED_VENV = HOME / "repos" / "lacuna-swarm" / ".venv"
SHARED_PYTHON = str(SHARED_VENV / "bin" / "python")

# In the order in which the lane ran them. The docker read-only probes preceded the
# smoke run; their words "nothing was run" are about that earlier moment, not a denial
# of the later smoke run.
LOG_SURFACES = (
    (
        "dist-check",
        "target execution",
        ("dist-check.log",),
        "Build and install the distribution in a temporary venv; upload nothing.",
    ),
    (
        "paper-build",
        "tectonic execution",
        ("paper-build.log",),
        "Regenerate paper tables/figures, compile the PDF, and rewrite its build manifest.",
    ),
    (
        "paper-check",
        "target execution",
        ("paper-check.log",),
        "Run the final paper checks against the built PDF, log, sources and pdftotext.",
    ),
    (
        "paper-versions",
        "static paper surface",
        ("paper-versions.log",),
        "Rewrite and check the paper-version record from git tags; move no tag.",
    ),
    (
        "docker-static-read-only",
        "docker/tectonic static surface",
        (
            "rig-status.log",
            "rig-preflight.log",
            "rig-run-envelope.log",
            "rig-run-gate.log",
            "rig-run-steps.log",
            "rig-current-evidence.log",
            "rig-current-evidence-plan.log",
            "rig-current-evidence-controls.log",
        ),
        "Read-only rig status, preflight, envelope, gate, steps, age, plan and controls.",
    ),
    (
        "rig-smoke",
        "docker execution",
        ("rig-smoke-run.log",),
        "One ordinary unstressed rig smoke run; not a holder run and not release evidence.",
    ),
    (
        "release-static-read-only",
        "static release surface",
        ("static-release-surfaces.log",),
        "Release-evidence rehearsal and read-only status/check surfaces; no holder is made.",
    ),
)

# Reconstructed invocations with the artifact's interpreter placeholder; they are machine
# evidence, not instructions to reuse another lane's venv.
COMMANDS = {
    "dist-check": (
        "LACUNA_DIST_CHECK=1 PYTHONPATH=src <shared-venv-python> -m pytest -q "
        "tests/test_dist.py tests/test_hygiene.py",
    ),
    "paper-build": (
        "PYTHONPATH=src <shared-venv-python> scripts/paper_tables.py",
        "PYTHONPATH=src <shared-venv-python> scripts/paper_figures.py",
        "cd paper && SOURCE_DATE_EPOCH=1796221838 tectonic -X compile --keep-logs lacuna-v1.tex",
        "PYTHONPATH=src <shared-venv-python> paper/build_manifest.py",
        "cd paper && SOURCE_DATE_EPOCH=1796221838 <shared-venv-python> build_manifest.py",
    ),
    "paper-check": (
        "PAPER_FINAL=1 PYTHONPATH=src <shared-venv-python> -m pytest -q tests/test_paper.py "
        "tests/test_paper_number_ledger.py tests/test_zenodo_and_bib.py",
    ),
    "paper-versions": (
        "PYTHONPATH=src <shared-venv-python> scripts/paper_versions.py",
        "PYTHONPATH=src <shared-venv-python> scripts/paper_versions.py --check",
    ),
    "docker-static-read-only": (
        "PYTHONPATH=src <shared-venv-python> scripts/rig_inputs_equal.py status",
        "PYTHONPATH=src <shared-venv-python> scripts/rig_inputs_equal.py preflight",
        "PYTHONPATH=src <shared-venv-python> scripts/rig_run_envelope.py status",
        "PYTHONPATH=src <shared-venv-python> scripts/rig_run_envelope.py gate",
        "PYTHONPATH=src <shared-venv-python> scripts/rig_run_envelope.py steps",
        "PYTHONPATH=src <shared-venv-python> scripts/rig_current_evidence.py age",
        "PYTHONPATH=src <shared-venv-python> scripts/rig_current_evidence.py plan",
        "PYTHONPATH=src <shared-venv-python> scripts/rig_current_evidence.py controls",
    ),
    "rig-smoke": (
        "/usr/bin/time -v env PYTHONPATH=src <shared-venv-python> scripts/rig_run.py "
        "--run smoke --sessions 4 --pace 0.5 --stagger 1",
    ),
    "release-static-read-only": (
        "PYTHONPATH=src <shared-venv-python> -m pytest -q tests/test_release_evidence_rehearsal.py",
        "PYTHONPATH=src <shared-venv-python> scripts/release_rehearsal.py --check",
        "PYTHONPATH=src <shared-venv-python> scripts/release_holder.py status",
        "PYTHONPATH=src <shared-venv-python> scripts/release_evidence.py status",
    ),
}

# These are explicit non-attempts, not failed executions. The reason field is the exact
# boundary recorded for the lane; no output is invented for a command that did not run.
NOT_ATTEMPTED = (
    {
        "surface": "make release-manifest",
        "exact_reason": (
            "not attempted: it reads the Hub's public listing and builds holder evidence; "
            "this lane excludes network and holder-evidence creation"
        ),
    },
    {
        "surface": "make release-rehearsal",
        "exact_reason": (
            "not attempted: it needs the network and holder-sequence time; the static "
            "`--check` surface was run instead"
        ),
    },
    {
        "surface": (
            "make release-holder / make release-evidence-run / collect / register / commit"
        ),
        "exact_reason": (
            "not attempted: the lawful holder/evidence sequence is outside this lane and "
            "no holder is created"
        ),
    },
    {
        "surface": "make rig-current-evidence-run",
        "exact_reason": (
            "not attempted: it is the release-evidence rig-run path; only the gate, "
            "controls and an ordinary non-holder smoke run were exercised"
        ),
    },
    {
        "surface": (
            "make availability / make availability-drift / make bibliography-record / "
            "make ci-runs / make release-drift online / live dataset or post-holder "
            "network surfaces"
        ),
        "exact_reason": "not attempted: live-network lookup surfaces are outside the lane boundary",
    },
    {
        "surface": "make availability-owner-rehearsal",
        "exact_reason": (
            "not attempted: it rehearses owner availability plans and is not needed for "
            "this non-owner optional-surface evidence"
        ),
    },
    {
        "surface": "make repro-fresh / make dataset / dataset-profile renewal / broad validation",
        "exact_reason": (
            "not attempted: broad or heavyweight validation is reserved to integration "
            "under the wave-worker rule"
        ),
    },
    {
        "surface": "make release-manifest-check",
        "exact_reason": (
            "not attempted here: the wave-21 independent verifier reran this check green "
            "at the same base commit, and this lane prioritized surfaces that remained unrun"
        ),
    },
    {
        "surface": "release upload / tag / pull request / arXiv action",
        "exact_reason": (
            "not attempted: prohibited by the lane; nothing was uploaded, tagged, "
            "submitted or opened"
        ),
    },
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def normalized(text: str) -> str:
    """Machine-local paths are placeholders; every other byte of the log text is kept."""
    for old, new in (
        (str(ROOT), "<repo>"),
        (SHARED_PYTHON, "<shared-venv-python>"),
        (str(SHARED_VENV), "<shared-venv>"),
        (str(HOME), "<home>"),
    ):
        text = text.replace(old, new)
    return text


SELECTIVE_SURFACES = {"docker-static-read-only", "release-static-read-only"}
SELECTIVE_NEEDLES = (
    "passed in",
    "agrees with the manifest",
    "HEAD:",
    "release commit:",
    "HEAD is a release commit",
    "would be refused",
    "is not a holder",
    "no record of repro-fresh",
    "no record of dataset-profile",
    "gate:",
    "preflight:",
    "record-holds:",
    "run-at-this-holder:",
    "read-is-accepted:",
    "not said:",
)


def evidence_text(text: str, selective: bool) -> str:
    """The normalized log, or its exact evidence-bearing lines where repetition is large."""
    if not selective:
        return text
    kept = []
    for line in text.splitlines():
        if line.startswith(
            ("--- primary log ", "=== ", "command:", "exit=", "write_exit=", "check_exit=")
        ):
            kept.append(line)
        elif any(needle in line for needle in SELECTIVE_NEEDLES):
            kept.append(line)
    return "\n".join(kept) + "\n"


def read_log(logs: Path, names: tuple[str, ...], selective: bool = False) -> dict:
    chunks = []
    raw = b""
    for name in names:
        data = (logs / name).read_bytes()
        raw += data
        chunks.append(f"--- primary log {name} ---\n" + data.decode("utf-8"))
    full = normalized("\n".join(chunks))
    exits = [int(n) for n in re.findall(r"(?m)^(?:exit|write_exit|check_exit)=(\d+)$", full)]
    return {
        "raw_sha256": sha256_bytes(raw),
        "raw_bytes": len(raw),
        "text_scope": (
            "selected lines; repetitive status context is omitted and not claimed"
            if selective
            else "full normalized log"
        ),
        "exit_codes_in_order": exits,
        "text": evidence_text(full, selective),
    }


def count_passed(text: str) -> int | None:
    m = re.search(r"(?m)^(\d+) passed in ", text)
    return int(m.group(1)) if m else None


def echo_kind(commands: list[str], text: str) -> str:
    echoes = [line[9:] for line in text.splitlines() if line.startswith("command: ")]
    if echoes == commands:
        return "exact"
    if not echoes:
        return "absent"
    if len(echoes) < len(commands) and any("&& --check" in x for x in echoes):
        return "collapsed"
    if any("shared-venv-python" in x and "<shared-venv-python>" not in x for x in echoes):
        return "bare-python"
    prefix = "/usr/bin/time -v env "
    if commands and commands[0].startswith(prefix) and echoes[0] == commands[0][len(prefix) :]:
        return "inner-only"
    return "mismatch"


EXACTNESS = {"raw_logs_in_tree": False, "commands": "reconstructed in the checker"}


def build(logs: Path) -> dict:
    surfaces = []
    for index, (surface, kind, names, what) in enumerate(LOG_SURFACES, 1):
        log = read_log(logs, names, selective=surface in SELECTIVE_SURFACES)
        entry = {
            "sequence": index,
            "surface": surface,
            "kind": kind,
            "attempted": True,
            "what": what,
            "command_echo": echo_kind(list(COMMANDS[surface]), log["text"]),
            "log": log,
        }
        passed = count_passed(log["text"])
        if passed is not None:
            entry["pytest_passed_count_printed"] = passed
        if surface == "rig-smoke":
            record = json.loads(RIG_RECORD.read_text())
            entry["committed_record"] = {
                "path": RIG_RECORD.relative_to(ROOT).as_posix(),
                "sha256": sha256_file(RIG_RECORD),
                "commit": record["commit"],
                "integrity": record["integrity"],
                "headline": record["headline"],
                "timing": record.get("timing"),
            }
        if surface == "paper-build":
            manifest = json.loads((ROOT / "paper/lacuna-v1.build.json").read_text())
            entry["observed_build_manifest_pdf"] = manifest["pdf"]
            entry["operator_correction"] = (
                "the first post-compile manifest rewrite lacked the exported epoch and was "
                "corrected by rerunning the same manifest writer with SOURCE_DATE_EPOCH set; "
                "both invocations remain in the normalized log"
            )
        surfaces.append(entry)
    skips = [dict(row, attempted=False) for row in NOT_ATTEMPTED]
    summary = {
        "executed_surface_logs": len(surfaces),
        "surface_logs_with_any_zero_exit": sum(
            0 in s["log"]["exit_codes_in_order"] for s in surfaces
        ),
        "not_attempted_entries": len(skips),
        "docker_smoke_integrity_ok": surfaces[5]["committed_record"]["integrity"]["ok"],
        "paper_pdf_sha256": surfaces[1]["observed_build_manifest_pdf"]["sha256"],
    }
    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "about": (
            "Wave-22 optional target-gated execution evidence at the lane base commit. "
            "Historical process evidence, not a prediction that the surfaces run now, not "
            "holder evidence, not release evidence, and not a scientific result."
        ),
        "base_commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        "lane": "hillclimb/w22/lacuna-optional-targetgate-dist-paper-docker-evidence",
        "boundary": {
            "release_upload": False,
            "holder_created": False,
            "evidence_commit_created": False,
            "tag_created": False,
            "pull_request_opened": False,
            "arxiv_action": False,
            "live_network_lookup": False,
            "ordinary_rig_smoke_is_release_evidence": False,
        },
        "execution_environment": {
            "python_environment": (
                "existing shared venv reused read-only; no torch/nvidia environment installed"
            ),
            "path_normalization": "machine-local paths are placeholders in embedded logs",
        },
        "exactness": dict(EXACTNESS),
        "surfaces": surfaces,
        "not_attempted": skips,
        "summary": summary,
    }


def problems(record: dict) -> list[str]:
    found = []
    if record.get("schema") != SCHEMA:
        found.append("schema differs")
    if record.get("decision") != DECISION:
        found.append("decision differs")
    surfaces = record.get("surfaces") or []
    if [s.get("surface") for s in surfaces] != [s[0] for s in LOG_SURFACES]:
        found.append("surface order differs")
    for seq, surface in enumerate(surfaces, 1):
        name = surface.get("surface")
        log = surface.get("log") or {}
        if surface.get("sequence") != seq or surface.get("attempted") is not True:
            found.append(f"{name}: sequence/attempt marker wrong")
        if not re.fullmatch(r"[0-9a-f]{64}", str(log.get("raw_sha256"))):
            found.append(f"{name}: raw log digest missing")
        if not log.get("exit_codes_in_order"):
            found.append(f"{name}: no exit code recorded")
        if isinstance(log.get("text"), str) and (
            "/home/" in log["text"] or str(ROOT) in log["text"]
        ):
            found.append(f"{name}: machine-local path leaked into normalized log")
        kind = echo_kind(list(COMMANDS.get(name, ())), log.get("text", ""))
        if (
            "commands" in surface
            or "commands_exact_after_path_normalization" in surface
            or surface.get("command_echo") != kind
            or kind == "mismatch"
        ):
            found.append(f"{name}: command contract does not recompute")
    if record.get("exactness") != EXACTNESS:
        found.append("exactness boundary missing or strengthened")
    boundary = record.get("boundary") or {}
    for key, wanted in {
        "release_upload": False,
        "holder_created": False,
        "evidence_commit_created": False,
        "tag_created": False,
        "pull_request_opened": False,
        "arxiv_action": False,
        "live_network_lookup": False,
        "ordinary_rig_smoke_is_release_evidence": False,
    }.items():
        if boundary.get(key) is not wanted:
            found.append(f"boundary {key} moved")
    skips = record.get("not_attempted") or []
    if len(skips) != len(NOT_ATTEMPTED) or any(
        row.get("attempted") is not False or not row.get("exact_reason") for row in skips
    ):
        found.append("not-attempted entries are missing, attempted, or reasonless")
    summary = record.get("summary") or {}
    recomputed = {
        "executed_surface_logs": len(surfaces),
        "surface_logs_with_any_zero_exit": sum(
            0 in (s.get("log") or {}).get("exit_codes_in_order", []) for s in surfaces
        ),
        "not_attempted_entries": len(skips),
    }
    for key, wanted in recomputed.items():
        if summary.get(key) != wanted:
            found.append(f"summary {key} is not recomputed")
    rig = next(
        (s.get("committed_record") for s in surfaces if s.get("surface") == "rig-smoke"), None
    )
    if rig is None:
        found.append("rig smoke committed record missing")
    elif RIG_RECORD.is_file() and rig.get("sha256") != sha256_file(RIG_RECORD):
        found.append("rig smoke record digest no longer matches the committed fixture")
    return found


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--logs", type=Path, default=ROOT / ".git" / "w22-lane-logs")
    args = ap.parse_args(argv)
    if args.write:
        OUT.write_text(json.dumps(build(args.logs), indent=1, sort_keys=True) + "\n")
        print(f"wrote {OUT}")
        return 0
    if args.check:
        try:
            record = json.loads(OUT.read_text())
        except (OSError, ValueError) as exc:
            print(f"optional-targetgate: no readable record: {exc}", file=sys.stderr)
            return 1
        found = problems(record)
        for line in found:
            print(f"optional-targetgate: {line}", file=sys.stderr)
        if found:
            return 1
        print("optional-targetgate: record internally consistent")
        return 0
    ap.error("one of --write or --check is needed")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
