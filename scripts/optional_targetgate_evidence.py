#!/usr/bin/env python3
"""The wave-22 optional target-gated surface evidence record.

`--write` reads the lane's primary logs, held outside the tracked tree under the git
directory, and writes `tests/fixtures/repro/optional_targetgate_2781158.json`. The
committed record carries the normalized output text itself: the only normalization is
replacement of machine-local paths by named placeholders, and the record says so. Raw
log digests are kept with it. `--write-echo-audit` writes the separate derivative
audit of whether embedded command echoes match the invocation list; `--check` requires
that audit as well as the committed record's shape and internal arithmetic. Neither turns
a historical execution into a claim that the same surface runs now.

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

import evidence_growth_policy as egp

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests" / "fixtures" / "repro" / "optional_targetgate_2781158.json"
ECHO_OUT = ROOT / "tests" / "fixtures" / "repro" / "optional_targetgate_echo_audit.json"
RIG_RECORD = ROOT / "tests" / "fixtures" / "repro" / "rig_smoke_2781158.json"
SCHEMA = "lacuna-optional-targetgate-evidence/1"
DECISION = "D332"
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

# The invocations as run, already using the artifact's placeholder for the reused
# interpreter. They are machine evidence, not instructions to reuse another lane's venv.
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


def payload_bytes(record: dict) -> bytes:
    return (json.dumps(record, indent=1, sort_keys=True) + "\n").encode()


def write_record(record: dict) -> None:
    raw = payload_bytes(record)
    OUT.write_text(egp.dumps_compressed_exact(raw, egp.JSON_BYTES_SCHEMA, str(OUT)))


def load_record(path: Path = OUT) -> dict:
    text = path.read_text()
    if egp.top_level_compressed_envelope(text) is not None:
        return json.loads(egp.decode_compressed(text, str(path)))
    return json.loads(text)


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
        "normalization": (
            "machine-local paths are replaced by <repo>, <shared-venv-python>, "
            "<shared-venv> and <home>; non-command output lines are otherwise exact, "
            "and command echo lines are qualified by the separate echo audit"
        ),
        "text_scope": (
            "selected exact lines; repetitive status context is omitted and not claimed"
            if selective
            else "full normalized log"
        ),
        "exit_codes_in_order": exits,
        "text": evidence_text(full, selective),
    }


def count_passed(text: str) -> int | None:
    m = re.search(r"(?m)^(\d+) passed in ", text)
    return int(m.group(1)) if m else None


def _canon(cmd: str) -> str:
    return cmd.removeprefix("/usr/bin/time -v env ").replace(
        "<shared-venv-python>", "shared-venv-python"
    )


def echoes_accounted(commands: list, echoes: list) -> bool:
    """Echoes equal the invocations modulo the shorthand grammar of D338."""
    got = []
    for echo in echoes:
        base = echo.removesuffix(" && --check")
        got += [base] + [base + " --check"] * (base != echo)
    return [_canon(c) for c in got] == [_canon(c) for c in commands]


def command_echo_audit(surface: dict) -> dict:
    """Whether embedded `command:` lines are exact evidence of the invocation list."""
    commands = list(surface.get("commands_exact_after_path_normalization") or [])
    text = (surface.get("log") or {}).get("text")
    echoes = re.findall(r"(?m)^command: (.*)$", text if isinstance(text, str) else "")
    if not echoes:
        state = "no_echo_lines"
    elif echoes == commands:
        state = "exact"
    else:
        state = "differs"
    out = {"echo_lines": len(echoes), "state": state}
    if state == "differs":
        out["echo_accounted"] = echoes_accounted(commands, echoes)
    return out


def exactness_boundary() -> str:
    return (
        "embedded `command:` lines are compared with the invocation list in each "
        "surface's command_echo_audit; `no_echo_lines` and `differs` are not exact "
        "invocation evidence. The raw lane logs are outside the "
        "tracked tree, so historical echo shorthand cannot be resolved from this record"
    )


def record_payload_bytes(path: Path = OUT) -> bytes:
    text = path.read_text()
    if egp.top_level_compressed_envelope(text) is not None:
        return egp.decode_compressed(text, str(path))
    return path.read_bytes()


def echo_audit(record: dict) -> dict:
    payload = record_payload_bytes()
    return {
        "schema": "lacuna-optional-targetgate-echo-audit/1",
        "decision": "D335",
        "about": (
            "Derivative audit of the committed optional-targetgate evidence record; "
            "it adds no execution evidence and does not rewrite the historical record"
        ),
        "subject": {
            "path": OUT.relative_to(ROOT).as_posix(),
            "sha256": sha256_file(OUT),
            "payload_sha256": sha256_bytes(payload),
            "payload_bytes": len(payload),
        },
        "boundary": exactness_boundary(),
        "raw_lane_logs_in_tracked_tree": False,
        "surfaces": {
            row["surface"]: command_echo_audit(row) for row in record.get("surfaces") or []
        },
    }


def echo_audit_bytes(record: dict) -> bytes:
    return egp.canonical(echo_audit(record)).encode()


def write_echo_audit(record: dict) -> None:
    raw = echo_audit_bytes(record)
    ECHO_OUT.write_bytes(raw)


def load_echo_audit() -> dict:
    return json.loads(ECHO_OUT.read_text())


def echo_audit_problems(record: dict, audit: dict) -> list[str]:
    if egp.canonical(audit) != egp.canonical(echo_audit(record)):
        return ["command echo audit is not recomputed from the evidence record"]
    return []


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
            "commands_exact_after_path_normalization": list(COMMANDS[surface]),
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
        log = surface.get("log") or {}
        if surface.get("sequence") != seq or surface.get("attempted") is not True:
            found.append(f"{surface.get('surface')}: sequence/attempt marker wrong")
        if not re.fullmatch(r"[0-9a-f]{64}", str(log.get("raw_sha256"))):
            found.append(f"{surface.get('surface')}: raw log digest missing")
        if not log.get("exit_codes_in_order"):
            found.append(f"{surface.get('surface')}: no exit code recorded")
        if isinstance(log.get("text"), str) and (
            "/home/" in log["text"] or str(ROOT) in log["text"]
        ):
            found.append(f"{surface.get('surface')}: machine-local path leaked into normalized log")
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
    ap.add_argument("--write-echo-audit", action="store_true")
    ap.add_argument("--logs", type=Path, default=ROOT / ".git" / "w22-lane-logs")
    args = ap.parse_args(argv)
    if args.write:
        record = build(args.logs)
        write_record(record)
        write_echo_audit(record)
        print(f"wrote {OUT} and {ECHO_OUT}")
        return 0
    if args.write_echo_audit:
        write_echo_audit(load_record())
        print(f"wrote {ECHO_OUT}")
        return 0
    if args.check:
        try:
            record = load_record()
            audit = load_echo_audit()
        except (OSError, ValueError, egp.PolicyError) as exc:
            print(f"optional-targetgate: no readable record: {exc}", file=sys.stderr)
            return 1
        found = problems(record) + echo_audit_problems(record, audit)
        for line in found:
            print(f"optional-targetgate: {line}", file=sys.stderr)
        if found:
            return 1
        print("optional-targetgate: record internally consistent")
        return 0
    ap.error("one of --write, --write-echo-audit or --check is needed")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
