#!/usr/bin/env python3
"""The wave-22 optional target-gated surface evidence record.

`--write` reads the lane's primary logs, held outside the tracked tree under the git
directory, and writes `tests/fixtures/repro/optional_targetgate_2781158.json`. The
committed record carries the normalized output text itself: the only normalization is
replacement of machine-local paths by named placeholders, and the record says so. Raw
log digests are kept with it. `--check` validates the committed record's shape and
internal arithmetic; it does not turn a historical execution into a claim that the same
surface runs now.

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
RENEWAL_OUT = OUT
RIG_RECORD = ROOT / "tests" / "fixtures" / "repro" / "rig_smoke_2781158.json"
SCHEMA = "lacuna-optional-targetgate-evidence/1"
DECISION = "D332"
RENEWAL_SCHEMA = "lacuna-optional-targetgate-evidence/2"
RENEWAL_DECISION = "D335"
RENEWAL_LANE = "hillclimb/w23/lacuna-optionaltargetgate-finalhead-evidence-renewal"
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
    "wrote ",
    "Writing `lacuna-v1.pdf`",
    "integrity",
    "Elapsed (wall clock)",
    "Exit status:",
    "`make release-holder`",
    "20 of 20 held",
)

RENEWAL_COMMANDS = dict(COMMANDS)
RENEWAL_COMMANDS["paper-build"] = (
    "PYTHONPATH=src <shared-venv-python> scripts/paper_tables.py",
    "PYTHONPATH=src <shared-venv-python> scripts/paper_figures.py",
    "cd paper && SOURCE_DATE_EPOCH=1796221838 tectonic -X compile --keep-logs lacuna-v1.tex",
    "cd paper && SOURCE_DATE_EPOCH=1796221838 <shared-venv-python> build_manifest.py",
)
RENEWAL_EXITS = {
    "dist-check": (0,),
    "paper-build": (0, 0, 0, 0),
    "paper-check": (0,),
    "paper-versions": (0, 0),
    "docker-static-read-only": (0, 0, 0, 0, 0, 0, 0, 0),
    "rig-smoke": (0,),
    "release-static-read-only": (0, 0, 1, 1),
}
RIG_KEEP = (
    "commit",
    "source_worktree_dirty",
    "docker_server",
    "agent_exit_codes",
    "integrity",
    "headline",
    "timing",
    "note",
)
RENEWAL_STATIC_KEEP = (
    "passed in",
    "agrees with the manifest",
    "HEAD:",
    "release commit:",
    "HEAD is a release commit",
    "`make release-holder`",
    "is not a holder",
    "no record of repro-fresh",
    "no record of dataset-profile",
    "record-holds:",
    "run-at-this-holder:",
    "ready to run:",
    "gate: at ",
    "gate: note:",
    "gate: go:",
    "20 of 20 held",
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
            "included lines are exact except machine-local paths replaced by <repo>, "
            "<shared-venv-python>, <shared-venv> and <home>"
        ),
        "text_scope": (
            "selected exact lines; repetitive status context is omitted and not claimed"
            if selective
            else "full normalized log"
        ),
        "exit_codes_in_order": exits,
        "command_echoes_in_order": re.findall(r"(?m)^command: (.*)$", full),
        "text": evidence_text(full, selective),
    }


def count_passed(text: str) -> int | None:
    m = re.search(r"(?m)^(\d+) passed in ", text)
    return int(m.group(1)) if m else None


def build(logs: Path, renewal: bool = False) -> dict:
    rig_file = logs / "rig_smoke_c722baa6.json"
    rig = json.loads(rig_file.read_text()) if renewal else None
    commit = (
        rig["commit"]
        if renewal
        else subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    )
    historical = (
        subprocess.check_output(
            ["git", "show", f"{commit}:tests/fixtures/repro/optional_targetgate_2781158.json"],
            cwd=ROOT,
        )
        if renewal
        else b""
    )
    surfaces = []
    for index, (surface, kind, names, what) in enumerate(LOG_SURFACES, 1):
        log = read_log(logs, names, selective=renewal or surface in SELECTIVE_SURFACES)
        if renewal and surface in SELECTIVE_SURFACES:
            log["text"] = (
                "\n".join(
                    line
                    for line in log["text"].splitlines()
                    if line.startswith(("--- primary log ", "=== ", "command:", "exit="))
                    or any(needle in line for needle in RENEWAL_STATIC_KEEP)
                )
                + "\n"
            )
        entry = {
            "sequence": index,
            "surface": surface,
            "kind": kind,
            "attempted": True,
            "what": what,
            "commands_exact_after_path_normalization": list(
                (RENEWAL_COMMANDS if renewal else COMMANDS)[surface]
            ),
            "log": log,
        }
        passed = count_passed(log["text"])
        if passed is not None:
            entry["pytest_passed_count_printed"] = passed
        if surface == "rig-smoke":
            if renewal:
                entry["distilled_record_scope"] = (
                    "pass/fail, commit, cleanliness, counts and timing fields; the full "
                    "lane-local record is represented by its digest"
                )
                entry["distilled_record"] = {k: rig[k] for k in RIG_KEEP if k in rig}
                entry["distilled_record_raw_sha256"] = sha256_file(rig_file)
            else:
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
            if not renewal:
                entry["operator_correction"] = (
                    "the first post-compile manifest rewrite lacked the exported epoch and was "
                    "corrected by rerunning the same manifest writer with SOURCE_DATE_EPOCH set; "
                    "both invocations remain in the normalized log"
                )
        surfaces.append(entry)
    skips = [dict(row, attempted=False) for row in NOT_ATTEMPTED]
    if renewal:
        for row in skips:
            if row["surface"] == "make release-manifest-check":
                row["exact_reason"] = (
                    "not attempted here: the wave-22 independent verifier reran this check green "
                    "at the same final head, and this lane prioritized surfaces it did not rerun"
                )
    rig_integrity = (
        rig["integrity"]["ok"] if renewal else surfaces[5]["committed_record"]["integrity"]["ok"]
    )
    summary = {
        "executed_surface_logs": len(surfaces),
        "surface_logs_with_any_zero_exit": sum(
            0 in s["log"]["exit_codes_in_order"] for s in surfaces
        ),
        "not_attempted_entries": len(skips),
        "docker_smoke_integrity_ok": rig_integrity,
        "paper_pdf_sha256": surfaces[1]["observed_build_manifest_pdf"]["sha256"],
    }
    out = {
        "schema": RENEWAL_SCHEMA if renewal else SCHEMA,
        "decision": RENEWAL_DECISION if renewal else DECISION,
        "about": (
            "Wave-23 optional target-gated execution evidence at the wave-22 final head. "
            "Historical process evidence, not holder evidence, release evidence, a "
            "prediction or a scientific result."
            if renewal
            else "Wave-22 optional target-gated execution evidence at the lane base commit. "
            "Historical process evidence, not a prediction that the surfaces run now, not "
            "holder evidence, not release evidence, and not a scientific result."
        ),
        "base_commit": commit,
        "lane": RENEWAL_LANE
        if renewal
        else "hillclimb/w22/lacuna-optional-targetgate-dist-paper-docker-evidence",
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
    if renewal:
        out.update(
            {
                "base_commit_source": "rig smoke record commit",
                "historical_record_json": historical.decode(),
                "historical_record_sha256": sha256_bytes(historical),
                "historical_record_preservation": "exact v1 JSON bytes as a string",
                "prior_record_exactness_disclosure": (
                    "The v1 record is preserved byte-for-byte in its compression envelope. The "
                    "wave-22 verifier found bare shared-venv-python echoes where its command array "
                    "uses the placeholder, and one collapsed paper-versions echo; because the raw "
                    "lane logs are outside the tracked tree, that defect is disclosed rather than "
                    "corrected. This renewal checks one exact echo per command."
                ),
            }
        )
        out["execution_environment"]["worker_parallelism"] = "surface commands were run serially"
    return out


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


def build_renewal(logs: Path) -> dict:
    """Build the wave-23 final-head renewal record from lane-local primary logs."""
    return build(logs, renewal=True)


def problems_renewal(record: dict) -> list[str]:
    """The stricter v2 controls, including exact command/echo correspondence."""
    found = []
    if record.get("schema") != RENEWAL_SCHEMA or record.get("decision") != RENEWAL_DECISION:
        found.append("schema or decision differs")
    surfaces = record.get("surfaces") or []
    if [s.get("surface") for s in surfaces] != [x[0] for x in LOG_SURFACES]:
        found.append("surface order differs")
    for seq, surface in enumerate(surfaces, 1):
        name, log = surface.get("surface"), surface.get("log") or {}
        commands = surface.get("commands_exact_after_path_normalization") or []
        text = log.get("text") or ""
        if surface.get("sequence") != seq or surface.get("attempted") is not True:
            found.append(f"{name}: sequence/attempt marker wrong")
        if log.get("command_echoes_in_order") != commands:
            found.append(f"{name}: command echoes differ from the command array")
        if tuple(log.get("exit_codes_in_order") or ()) != RENEWAL_EXITS.get(name):
            found.append(f"{name}: exits differ from the recorded pass/refusal shape")
        if re.findall(r"(?m)^command: (.*)$", text) != commands:
            found.append(f"{name}: selected text omits or reorders a command echo")
        if len(re.findall(r"(?m)^exit=\d+$", text)) != len(commands):
            found.append(f"{name}: selected text omits an exit line")
        if not re.fullmatch(r"[0-9a-f]{64}", str(log.get("raw_sha256"))):
            found.append(f"{name}: raw log digest missing")
        if "/home/" in text or str(ROOT) in text:
            found.append(f"{name}: machine-local path leaked into normalized log")
    if not record.get("boundary") or any(record["boundary"].values()):
        found.append("a boundary marker moved")
    skips = record.get("not_attempted") or []
    if len(skips) != len(NOT_ATTEMPTED) or any(
        row.get("attempted") is not False or not row.get("exact_reason") for row in skips
    ):
        found.append("not-attempted entries are missing, attempted, or reasonless")
    rig = next((s for s in surfaces if s.get("surface") == "rig-smoke"), {}).get(
        "distilled_record", {}
    )
    if rig.get("commit") != record.get("base_commit"):
        found.append("rig record commit is not the recorded base commit")
    if rig.get("integrity") != {"ok": True, "problems": []}:
        found.append("rig smoke integrity is not the recorded pass")
    if "collapsed paper-versions echo" not in record.get("prior_record_exactness_disclosure", ""):
        found.append("prior-record exactness disclosure missing")
    try:
        historical_text = record["historical_record_json"]
        historical = json.loads(historical_text)
        if (historical.get("schema"), historical.get("decision")) != (SCHEMA, DECISION):
            found.append("embedded historical record is not the v1 D332 record")
        if sha256_bytes(historical_text.encode()) != record.get("historical_record_sha256"):
            found.append("embedded historical record digest is not recomputed")
    except (KeyError, TypeError, ValueError):
        found.append("embedded historical record missing or not JSON")
    summary = record.get("summary") or {}
    wanted = {
        "executed_surface_logs": len(surfaces),
        "surface_logs_with_any_zero_exit": sum(
            0 in (s.get("log") or {}).get("exit_codes_in_order", []) for s in surfaces
        ),
        "not_attempted_entries": len(skips),
        "docker_smoke_integrity_ok": rig.get("integrity", {}).get("ok"),
    }
    found += [f"summary {k} is not recomputed" for k, v in wanted.items() if summary.get(k) != v]
    return found


def load_payload_record(path: Path = OUT) -> dict:
    """Read the top-level JSON value in plain or exact-byte compressed form."""
    text = path.read_text()
    if egp.top_level_compressed_envelope(text) is not None:
        return json.loads(egp.decode_compressed(text, str(path)).decode("utf-8"))
    return json.loads(text)


def load_record(path: Path = OUT) -> dict:
    """Read the v1 record, including when preserved inside the v2 renewal envelope."""
    obj = load_payload_record(path)
    if isinstance(obj.get("historical_record_json"), str):
        return json.loads(obj["historical_record_json"])
    return obj


def write_record(path: Path, record: dict) -> None:
    """Write the current representation: exact payload bytes in a compression envelope."""
    raw = (json.dumps(record, indent=1) + "\n").encode()
    path.write_text(egp.dumps_compressed_exact(raw, egp.JSON_BYTES_SCHEMA, str(path)))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--write-renewal", action="store_true")
    ap.add_argument("--check-renewal", action="store_true")
    ap.add_argument("--logs", type=Path, default=ROOT / ".git" / "w22-lane-logs")
    ap.add_argument("--renewal-logs", type=Path, default=ROOT / ".git" / "w23-lane-logs")
    args = ap.parse_args(argv)
    if args.write_renewal:
        write_record(RENEWAL_OUT, build_renewal(args.renewal_logs))
        print(f"wrote {RENEWAL_OUT}")
        return 0
    if args.check_renewal:
        try:
            record = load_payload_record(RENEWAL_OUT)
        except (OSError, ValueError, egp.PolicyError) as exc:
            print(f"optional-targetgate-renewal: no readable record: {exc}", file=sys.stderr)
            return 1
        found = problems_renewal(record)
        for line in found:
            print(f"optional-targetgate-renewal: {line}", file=sys.stderr)
        if found:
            return 1
        print("optional-targetgate-renewal: record internally consistent")
        return 0
    if args.write:
        write_record(OUT, build(args.logs))
        print(f"wrote {OUT}")
        return 0
    if args.check:
        try:
            record = load_record(OUT)
        except (OSError, ValueError, egp.PolicyError) as exc:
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
