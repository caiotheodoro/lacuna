#!/usr/bin/env python3
"""Validate/read the quiet-start and second-environment evidence plan (D296).

`--check` validates the compressed curated artifact. `--interpret ROWS.json` reads normalized
strongest-class rows. Nothing is started; unknown quietness is not quiet, copies are not
attempts, and differing recorded environment fields are not a claim of two machines.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

import evidence_growth_policy as egp

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests/fixtures/repro/quiet_second_environment_plan.json"
SCHEMA = "lacuna-quiet-second-environment-plan/1"
DECISION = "D296"
KINDS = ("repro-fresh", "rig-smoke", "dataset-profile")
ENV_KEYS = ("machine", "environment", "python", "python_requested", "tools", "docker_server")
EXECUTION_SCHEMA = "lacuna-heavy-evidence-execution/1"
RUNNER_JOURNAL_SCHEMA = "lacuna-heavy-evidence-runner-journal/1"
BLOCKER = ROOT / "tests/fixtures/repro/quiet_second_environment_blocker.json"
BLOCKER_SCHEMA = "lacuna-quiet-second-heavy-blocker/1"
BLOCKER_DECISION = "D329"
OPTIONAL_VARS = ("$ALT_PYTHON", "$ALT_DOCKER_HOST")
RUNNER = r'''#!/usr/bin/env python3
"""Serialized heavy-evidence runner emitted by quiet_second_environment_plan.py.

It runs the stages of the plan one at a time, writes every byte of stage output under
logs/, appends durable JSON lines to journal.jsonl, and exports ended attempt records
from the release-evidence ledger before the reading stage. It makes no evidence claim:
the reading command's exit status decides what the exported files support.
"""

from __future__ import annotations

import glob
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
EMITTED = json.loads((BASE / "emitted-plan.json").read_text())
EXECUTION = EMITTED
ROOT = Path(EXECUTION["paths"]["root"])
OUT = Path(EXECUTION["paths"]["qse_out"])
GITDIR = Path(EXECUTION["paths"]["gitdir"])
JOURNAL = BASE / "journal.jsonl"
LOGS = BASE / "logs"
EXPORTS = OUT / "exports"
INDEX = EXPORTS / "index.jsonl"
LEDGER = GITDIR / "lacuna-release-evidence.progress.json"
SCHEMA = "lacuna-heavy-evidence-runner-journal/1"
OPTIONAL = {"$ALT_PYTHON", "$ALT_DOCKER_HOST"}
SCOPED = os.environ.get("QSE_SCOPED") == "1"
SCOPED_STAGES = {"position"}
EXPORTED = set()


def utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def journal(event: str, **fields) -> None:
    JOURNAL.parent.mkdir(parents=True, exist_ok=True)
    row = {"schema": SCHEMA, "utc": utc(), "event": event} | fields
    with JOURNAL.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n")
        f.flush()
        os.fsync(f.fileno())


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def substitute(text: str) -> tuple[str, list[str]]:
    missing = []
    for key, value in EXECUTION["variables"].items():
        if key not in text:
            continue
        if value:
            text = text.replace(key, str(value))
        else:
            missing.append(key)
    return text, missing


def stage_command(stage: dict) -> tuple[list[str], dict[str, str], list[str], list[str]]:
    missing: list[str] = []
    argv = []
    for token in stage.get("command_template") or []:
        text, miss = substitute(str(token))
        missing.extend(miss)
        argv.append(text)
    env = {}
    for key, value in (stage.get("env") or {}).items():
        text, miss = substitute(str(value))
        missing.extend(miss)
        env[key] = text
    files: list[str] = []
    spec = stage.get("file_arguments") or {}
    if spec.get("required"):
        pattern, miss = substitute(str(spec.get("glob") or ""))
        missing.extend(miss)
        files = sorted(glob.glob(pattern))
        if not files:
            missing.append("exported-report-files")
        if spec.get("position") == "before all options":
            at = next((i for i, x in enumerate(argv) if x.startswith("--")), len(argv))
            argv[at:at] = files
        else:
            missing.append("file-argument-position")
    return argv, env, sorted(set(missing)), files


def copy_export(src: Path, dest: Path) -> None:
    if dest.exists():
        if sha256(dest) != sha256(src):
            raise RuntimeError(f"{dest} exists with other bytes")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)


def export_records() -> list[dict]:
    """Copy every ended attempt record named by the ledger, failed ones included."""
    if not LEDGER.exists():
        return []
    raw = LEDGER.read_bytes()
    ledger_hash = hashlib.sha256(raw).hexdigest()
    try:
        ledger = json.loads(raw)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"the release-evidence ledger is not JSON: {e}") from e
    rows = []
    kinds = ledger.get("kinds") or {}
    for kind, part in sorted(kinds.items()):
        for attempt in part.get("attempts") or []:
            if attempt.get("state") != "ended" or not attempt.get("file"):
                continue
            src = Path(attempt["file"])
            key = (kind, attempt.get("n"), attempt.get("sha256"), ledger_hash)
            if key in EXPORTED:
                continue
            EXPORTED.add(key)
            if not src.is_file() or sha256(src) != attempt.get("sha256"):
                journal(
                    "export_refused",
                    kind=kind,
                    attempt=attempt.get("n"),
                    file=str(src),
                    reason="file missing or not the bytes the ledger names",
                )
                continue
            name = f"{kind}-{ledger_hash[:12]}-attempt{attempt.get('n')}.json"
            dest = EXPORTS / name
            copy_export(src, dest)
            row = {
                "kind": kind,
                "attempt": attempt.get("n"),
                "passed": bool(attempt.get("passed")),
                "source": str(src),
                "export": str(dest),
                "sha256": sha256(dest),
                "ledger_sha256": ledger_hash,
            }
            INDEX.parent.mkdir(parents=True, exist_ok=True)
            with INDEX.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n")
                f.flush()
                os.fsync(f.fileno())
            journal(
                "export_copied",
                kind=kind,
                attempt=attempt.get("n"),
                export=str(dest),
                passed=row["passed"],
            )
            rows.append(row)
    return rows


def interrupted(signum, _frame) -> None:
    journal("runner_interrupted", signal=signum, exit_status=128 + signum)
    raise SystemExit(128 + signum)


def run() -> int:
    for path in (OUT / "tmp", OUT / "uv-cache", LOGS, EXPORTS):
        path.mkdir(parents=True, exist_ok=True)
    journal(
        "runner_started",
        stages=[s.get("id") for s in EXECUTION["stages"]],
        root=str(ROOT),
        mode="scoped" if SCOPED else "full",
        heavy_evidence_claimed=False,
    )
    final = 0
    for number, stage in enumerate(EXECUTION["stages"], 1):
        sid = str(stage.get("id"))
        if SCOPED and sid not in SCOPED_STAGES:
            journal(
                "stage_outside_scoped_execution",
                stage=sid,
                effect="not started; the scoped rehearsal stops before heavy evidence",
            )
            journal(
                "runner_scoped_boundary",
                after=sorted(SCOPED_STAGES),
                heavy_evidence_started=False,
            )
            break
        argv, extra_env, missing, files = stage_command(stage)
        optional_missing = sorted(OPTIONAL & set(missing))
        if optional_missing:
            journal(
                "stage_unavailable",
                stage=sid,
                missing=optional_missing,
                effect="stage skipped; repeated or second-environment evidence is not inferred",
            )
            continue
        if missing:
            journal("stage_refused", stage=sid, missing=missing, exit_status=2)
            final = 2
            break
        log = LOGS / f"{number:02d}-{sid}.log"
        env = dict(os.environ)
        env["UV_CACHE_DIR"] = str(OUT / "uv-cache")
        env["TMPDIR"] = str(OUT / "tmp")
        env.update(extra_env)
        journal("stage_started", stage=sid, command=argv, log=str(log), export_files=files)
        try:
            with log.open("wb") as out:
                done = subprocess.run(
                    argv,
                    cwd=ROOT,
                    env=env,
                    stdout=out,
                    stderr=subprocess.STDOUT,
                    check=False,
                )
            rc = done.returncode
        except KeyboardInterrupt:
            journal("stage_interrupted", stage=sid, signal=2, exit_status=130)
            final = 130
            break
        journal("stage_exited", stage=sid, exit_status=rc)
        try:
            export_records()
        except (OSError, RuntimeError, json.JSONDecodeError) as e:
            journal("export_failed", stage=sid, error=str(e), exit_status=2)
            final = 2
            break
        if rc:
            final = rc
            break
    if SCOPED and final == 0:
        handoff = EXECUTION.get("exact_repro_handoff") or {}
        argv = []
        missing = []
        for token in handoff.get("prepare") or []:
            text, miss = substitute(str(token))
            missing.extend(miss)
            argv.append(text)
        if missing:
            journal("exact_prepare_unavailable", missing=sorted(set(missing)))
        elif not argv:
            journal("exact_prepare_unavailable", missing=["prepare command"])
        else:
            log = LOGS / "exact-prepare.log"
            env = dict(os.environ)
            env["UV_CACHE_DIR"] = str(OUT / "uv-cache")
            env["TMPDIR"] = str(OUT / "tmp")
            journal(
                "exact_prepare_started",
                command=argv,
                log=str(log),
                commands_sh_executed=False,
            )
            try:
                with log.open("wb") as out:
                    done = subprocess.run(
                        argv,
                        cwd=ROOT,
                        env=env,
                        stdout=out,
                        stderr=subprocess.STDOUT,
                        check=False,
                    )
                rc = done.returncode
            except OSError as e:
                journal("exact_prepare_failed", error=str(e), exit_status=2)
                final = 2
            else:
                effect = (
                    "prepared only; commands.sh was not executed"
                    if rc == 0
                    else "preparation reported a refusal; commands.sh was not executed"
                    if rc == 1
                    else "preparation failed; commands.sh was not executed"
                )
                journal(
                    "exact_prepare_exited",
                    exit_status=rc,
                    effect=effect,
                    commands_sh_executed=False,
                )
                if rc not in (0, 1):
                    final = rc
    journal(
        "runner_exited",
        exit_status=final,
        mode="scoped" if SCOPED else "full",
        heavy_evidence_claimed=False,
    )
    return final


def main() -> int:
    for sig in (signal.SIGHUP, signal.SIGTERM):
        signal.signal(sig, interrupted)
    return run()


if __name__ == "__main__":
    sys.exit(main())
'''


def load() -> dict:
    return json.loads(egp.decode_compressed(OUT.read_text(), str(OUT.relative_to(ROOT))))


def canon(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n"


def row(measured: str, env: str, passed: bool = True) -> dict:
    return {"passed": passed, "measured_sha256": measured, "environment_sha256": env}


def environment(body: dict) -> dict:
    """The recorded environment surface `evidence_out_of_tree.py` compares."""
    return {k: body[k] for k in ENV_KEYS if body.get(k) is not None}


def quiet_reading(reports: list[dict]) -> dict:
    """Read strongest-class repro-fresh reports; unknown is never quiet evidence."""
    if not reports:
        return {"claim": False, "code": "no-strongest-repro-report", "bad": []}
    bad = []
    for i, report in enumerate(reports):
        load = report.get("load") if isinstance(report.get("load"), dict) else {}
        if load.get("quiet_at_start") is not True:
            bad.append({"index": i, "quiet_at_start": load.get("quiet_at_start")})
    return {
        "claim": not bad,
        "code": "all-strongest-starts-quiet" if not bad else "start-not-shown-quiet",
        "bad": bad,
    }


def kind_reading(kind: str, rows: list[dict]) -> dict:
    """Read normalized strongest-class rows of one kind by the out-of-tree rule."""
    attempts, copies, failed, seen = [], [], [], set()
    for row in rows:
        if not row.get("passed"):
            failed.append(row)
            continue
        key = row.get("measured_sha256") or "no measurement"
        if key in seen:
            copies.append(row)
        else:
            seen.add(key)
            attempts.append(row)
    envs = {r.get("environment_sha256") for r in attempts}
    repeated = len(attempts) >= 2 and not failed
    second = repeated and len(envs) >= 2
    code = (
        "failed-attempt-in-strongest-class"
        if failed
        else "fewer-than-two-distinct-passing-attempts"
        if len(attempts) < 2
        else "environment-digests-do-not-differ"
        if len(envs) < 2
        else "second-environment-shown-not-a-machine-claim"
    )
    return {
        "kind": kind,
        "attempts": len(attempts),
        "copies_not_attempts": len(copies),
        "failed": len(failed),
        "environment_digests": len(envs),
        "repeated": repeated,
        "second_environment": second,
        "code": code,
    }


def interpret(rows: dict[str, list[dict]]) -> dict:
    """Machine-readable reading of normalized strongest-class rows."""
    kinds = {k: kind_reading(k, rows.get(k, [])) for k in KINDS}
    return {
        "schema": "lacuna-quiet-second-environment-reading/1",
        "quiet_start": quiet_reading(rows.get("repro-fresh", [])),
        "kinds": kinds,
        "second_environment": all(v["second_environment"] for v in kinds.values()),
        "meaning": "recorded environment fields differ; not a claim of two machines",
    }


def _within(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def git_dir(root: Path) -> Path:
    r = subprocess.run(
        ["git", "rev-parse", "--git-common-dir"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    path = Path(r.stdout.strip())
    return (path if path.is_absolute() else root / path).resolve()


def emission(
    plan: dict,
    out: Path,
    root: Path = ROOT,
    alt_python: str | None = None,
    alt_docker_host: str | None = None,
) -> dict:
    """The out-of-tree emitted execution package. It is written, never run."""
    out = out.expanduser().resolve()
    gitdir = git_dir(root)
    variables = {
        "$QSE_OUT": str(out),
        "$GITDIR": str(gitdir),
        "$ALT_PYTHON": alt_python or "",
        "$ALT_DOCKER_HOST": alt_docker_host or "",
    }
    return {
        "schema": EXECUTION_SCHEMA,
        "decision": plan.get("decision"),
        "plan_schema": plan.get("schema"),
        "plan_sha256": egp.sha256(egp.canonical(plan).encode()),
        "emitted_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ran_evidence": False,
        "evidence_claimed": False,
        "paths": {
            "root": str(root.resolve()),
            "qse_out": str(out),
            "gitdir": str(gitdir),
            "runner": str(out / "heavy_runner.py"),
            "journal": str(out / "journal.jsonl"),
        },
        "variables": variables,
        "unresolved_optional": sorted(k for k in OPTIONAL_VARS if not variables[k]),
        "stages": plan["stages"],
        "serialization": plan["execution"]["serialization"],
        "durable_logs": plan["execution"]["durable_logs"],
        "exact_repro_handoff": plan["execution"]["exact_repro_handoff"],
        "scoped_execution": plan["execution"].get("scoped"),
    }


def emit(
    out: Path,
    root: Path = ROOT,
    alt_python: str | None = None,
    alt_docker_host: str | None = None,
) -> dict:
    """Write the executable package under an empty outside directory; run nothing."""
    out = out.expanduser().resolve()
    root = root.resolve()
    gitdir = git_dir(root)
    if _within(out, root) or _within(out, gitdir):
        raise ValueError(
            "the emission directory must be outside the working copy and git directory"
        )
    if out.exists() and any(out.iterdir()):
        raise ValueError("the emission directory is not empty; nothing is overwritten")
    plan = load()
    bad = problems(plan)
    if bad:
        raise ValueError("the curated plan is not valid: " + "; ".join(bad))
    out.mkdir(parents=True, exist_ok=True)
    body = emission(plan, out, root, alt_python, alt_docker_host)
    (out / "emitted-plan.json").write_text(egp.canonical(body))
    runner = out / "heavy_runner.py"
    runner.write_text(RUNNER)
    runner.chmod(0o755)
    return body | {
        "files": [str(out / "emitted-plan.json"), str(runner)],
        "entrypoint": str(runner),
    }


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _measurement_files(measured: Path) -> tuple[dict, dict, dict, str]:
    """Read one worker-local precondition measurement; never run its commands again."""
    summary_path = measured / "measurement-summary.json"
    summary = json.loads(summary_path.read_text())
    status_raw = (measured / "status.stdout").read_bytes()
    prepare_raw = (measured / "prepare.stdout").read_bytes()
    repro_raw = (measured / "repro_preflight.stdout").read_bytes()
    measurement_blobs = (
        ("status", status_raw),
        ("prepare", prepare_raw),
        ("repro_preflight", repro_raw),
    )
    for name, raw in measurement_blobs:
        part = summary.get(name) or {}
        if part.get("stdout_sha256") != _sha256_bytes(raw) or part.get("stdout_bytes") != len(raw):
            raise ValueError(f"measurement summary does not match {name}.stdout")
        err = (measured / f"{name}.stderr").read_bytes()
        if part.get("stderr_sha256") != _sha256_bytes(err) or part.get("stderr_bytes") != len(err):
            raise ValueError(f"measurement summary does not match {name}.stderr")
    return summary, json.loads(status_raw), json.loads(prepare_raw), repro_raw.decode()


def blocker_model(measured: Path, plan: dict | None = None) -> dict:
    """The measured pre-holder blocker for repeat/quiet/second-environment execution.

    The input is a measurement directory outside the tracked tree. This function reads
    the captured bytes and the current curated plan; it starts no command itself.
    """
    plan = plan or load()
    bad = problems(plan)
    if bad:
        raise ValueError("the curated plan is not valid: " + "; ".join(bad))
    summary, status, prepare, repro_stdout = _measurement_files(measured)
    commit = summary.get("measured_commit")
    if not isinstance(commit, str) or len(commit) != 40:
        raise ValueError("the measurement does not name one full commit")
    if status.get("ref") != commit:
        raise ValueError("the status measurement names another commit")
    if status.get("is_holder") is not False:
        raise ValueError("this blocker writer only reads a measured non-holder state")
    repro = summary.get("repro_preflight") or {}
    prep = summary.get("prepare") or {}
    short = commit[:12]
    refusal = f"{short} is not the current final holder at HEAD"
    if prep.get("exit_code") != 1 or prepare.get("refusals") != [refusal]:
        raise ValueError("the exact preparation measurement is not the holder refusal")
    if repro.get("exit_code") != 2 or "HEAD is not a holder" not in repro_stdout:
        raise ValueError("the repro-fresh preflight measurement is not the holder refusal")
    if summary.get("ledger_exists_afterward") is not False:
        raise ValueError("the measurement created a release-evidence ledger")
    if summary.get("refusals_file_exists_afterward") is not False:
        raise ValueError("the measurement created a refusals file")
    if summary.get("prepare_dir_entries_afterward") != 0:
        raise ValueError("the refused exact preparation left layout entries")

    stages = plan["stages"]
    ids = [s["id"] for s in stages]
    first_heavy = "repro-primary"
    heavy = ids[ids.index(first_heavy) : ids.index("collect")]
    repro_counting = len(status["kinds"]["repro-fresh"].get("counting") or ())
    dataset_counting = len(status["kinds"]["dataset-profile"].get("counting") or ())
    exact_scope = {
        "exit_code": prep.get("exit_code"),
        "stdout_bytes": prep.get("stdout_bytes"),
        "stdout_sha256": prep.get("stdout_sha256"),
        "stderr_bytes": prep.get("stderr_bytes"),
        "stderr_sha256": prep.get("stderr_sha256"),
        "dry_run": prepare.get("dry_run"),
        "ran_reproduction": prepare.get("ran_reproduction"),
        "refusals": list(prepare.get("refusals") or []),
        "commands_sh_written": False,
        "outside_layout_entries_afterward": summary.get("prepare_dir_entries_afterward"),
    }
    preflight_scope = {
        "exit_code": repro.get("exit_code"),
        "stdout": repro_stdout,
        "stdout_bytes": repro.get("stdout_bytes"),
        "stdout_sha256": repro.get("stdout_sha256"),
        "stderr_bytes": repro.get("stderr_bytes"),
        "stderr_sha256": repro.get("stderr_sha256"),
        "ledger_absent_after_preflight": not summary["ledger_exists_afterward"],
        "refusals_file_created": summary["refusals_file_exists_afterward"],
        "clone_started": False,
        "quiet_gate_reached": False,
    }
    return {
        "schema": BLOCKER_SCHEMA,
        "decision": BLOCKER_DECISION,
        "lane": "repeat-quiet-second-environment-heavy-execution",
        "measured_commit": commit,
        "recorded_at_utc": summary.get("recorded_at_utc"),
        "measurement_kind": (
            "non-heavy release-order preconditions; no serialized heavy runner was started"
        ),
        "position": {
            "head_is_holder": False,
            "status_exit_code": (summary.get("status") or {}).get("exit_code"),
            "status_stdout_sha256": (summary.get("status") or {}).get("stdout_sha256"),
            "status_stdout_bytes": (summary.get("status") or {}).get("stdout_bytes"),
            "missing_kinds": list(status.get("missing") or []),
            "current_passing_records": {
                "repro-fresh": repro_counting,
                "dataset-profile": dataset_counting,
            },
        },
        "plan_static": {
            "first_heavy_stage": first_heavy,
            "heavy_stages_before_collect": heavy,
            "collect_and_read": ids[ids.index("collect") :],
            "serialization_order": plan["execution"]["serialization"]["order"],
            "serialization_stop": plan["execution"]["serialization"]["stop"],
            "scoped_stages": plan["execution"]["scoped"]["stages"],
            "scoped_claims": plan["execution"]["scoped"]["claims"],
        },
        "measured_commands": {
            "exact_prepare": exact_scope | {"command": prep.get("command")},
            "repro_primary_preflight": preflight_scope | {"command": repro.get("command")},
        },
        "blocker": {
            "kind": "holder_and_primary_repro_fresh_preconditions_absent",
            "holder_precondition": "HEAD is not H1; the repro-primary command exits before cloning",
            "repro_fresh_precondition": (
                "no repro-fresh record that holds and passed exists at the measured commit, "
                "so there is no primary attempt for a repeat or second-environment reading"
            ),
            "exact_handoff_precondition": refusal,
            "missing_before_repeat_stages": [
                "R1: create H1 in the release sequence",
                "R2: validate H1",
                "R3: a passing primary repro-fresh attempt with the dataset step at H1",
            ],
            "serialized_consequence": (
                "repro-primary is the first heavy stage and its measured preflight exit is 2; "
                "the runner's stop rule means no rig, dataset, alternate, collect "
                "or read stage starts"
            ),
            "alternate_environments": (
                "not assessed: the release-order and primary-repro-fresh blockers occur before "
                "alternate availability can matter"
            ),
            "lawful_next_state": (
                "after H1 validation and a passing primary repro-fresh comparator; the exact "
                "handoff additionally waits for the current final holder H2"
            ),
        },
        "scoped_rehearsal_boundary": {
            "prior_scoped_rehearsal_used_as_evidence": False,
            "scoped_rehearsal_counts_as_evidence": False,
            "reason": plan["execution"]["scoped"]["claims"],
        },
        "evidence_claims": {
            "heavy_runner_started": False,
            "heavy_runner_completed": False,
            "reproduction_run_started": False,
            "repeat_stage_started": False,
            "quiet_start": False,
            "repeated": False,
            "second_environment": False,
            "exact_out_of_tree": False,
            "clone_dataset_exact": False,
        },
        "durable_worker_logs": [
            {
                "path": str(measured / "measurement-summary.json"),
                "sha256": _sha256_bytes((measured / "measurement-summary.json").read_bytes()),
            },
            *[
                {
                    "path": str(measured / f"{name}.{stream}"),
                    "sha256": _sha256_bytes((measured / f"{name}.{stream}").read_bytes()),
                }
                for name in ("status", "prepare", "repro_preflight")
                for stream in ("stdout", "stderr")
            ],
        ],
        "log_custody": (
            "worker-local durable audit logs under the lane clone's git directory; "
            "hashes are recorded here and the logs are not evidence"
        ),
        "interpretation": (
            "a measured precondition refusal, not evidence: no repeat, quiet-start, "
            "second-environment, exact-out-of-tree or clone-dataset-exact claim"
        ),
    }


def blocker_dump(model: dict) -> str:
    return egp.dumps_compressed_ordered(model)


def write_blocker(measured: Path) -> dict:
    model = blocker_model(measured)
    BLOCKER.write_text(blocker_dump(model))
    return model


def load_blocker() -> dict:
    text = BLOCKER.read_text()
    return json.loads(egp.decode_compressed(text, str(BLOCKER.relative_to(ROOT))))


def blocker_problems(body: dict) -> list[str]:
    """Why a blocker artifact is not internally and plan-consistently a non-evidence blocker."""
    found = []
    if body.get("schema") != BLOCKER_SCHEMA or body.get("decision") != BLOCKER_DECISION:
        found.append("wrong blocker schema or decision")
    if body.get("lane") != "repeat-quiet-second-environment-heavy-execution":
        found.append("wrong lane")
    try:
        plan = load()
        ids = [s["id"] for s in plan["stages"]]
        static = body.get("plan_static") or {}
        if static.get("first_heavy_stage") != "repro-primary":
            found.append("the first heavy stage moved or is misread")
        want_heavy = ids[ids.index("repro-primary") : ids.index("collect")]
        if static.get("heavy_stages_before_collect") != want_heavy:
            found.append("the heavy-stage list is not the curated plan's")
        if static.get("serialization_stop") != plan["execution"]["serialization"]["stop"]:
            found.append("the serialized stop rule is misquoted")
        if static.get("scoped_claims") != plan["execution"]["scoped"]["claims"]:
            found.append("the scoped no-evidence boundary is misquoted")
    except (OSError, ValueError, KeyError) as e:
        found.append(f"the curated plan cannot be compared: {e}")
    pos = body.get("position") or {}
    if pos.get("head_is_holder") is not False or pos.get("status_exit_code") != 1:
        found.append("the measured position is not a non-holder refusal")
    if (pos.get("current_passing_records") or {}).get("repro-fresh") != 0:
        found.append("the measured position has a primary repro-fresh comparator")
    prep = (body.get("measured_commands") or {}).get("exact_prepare") or {}
    commit = str(body.get("measured_commit") or "")
    refusal = f"{commit[:12]} is not the current final holder at HEAD"
    if prep.get("exit_code") != 1 or prep.get("refusals") != [refusal]:
        found.append("exact preparation is not the measured current-final-holder refusal")
    if prep.get("dry_run") is not True or prep.get("ran_reproduction") is not False:
        found.append("exact preparation is misread as a reproduction run")
    run = (body.get("measured_commands") or {}).get("repro_primary_preflight") or {}
    if run.get("exit_code") != 2 or "HEAD is not a holder" not in str(run.get("stdout")):
        found.append("repro-primary preflight is not the measured holder refusal")
    if run.get("stdout_sha256") != _sha256_bytes(str(run.get("stdout")).encode()):
        found.append("the embedded preflight output does not hash to its recorded hash")
    if not run.get("ledger_absent_after_preflight") or run.get("refusals_file_created"):
        found.append("the preflight measurement is not ledger/refusals clean")
    claims = body.get("evidence_claims") or {}
    want_claims = {
        "heavy_runner_started",
        "heavy_runner_completed",
        "reproduction_run_started",
        "repeat_stage_started",
        "quiet_start",
        "repeated",
        "second_environment",
        "exact_out_of_tree",
        "clone_dataset_exact",
    }
    if set(claims) != want_claims or any(claims.values()):
        found.append("an evidence claim is true, missing or unexpected")
    measured_commit = body.get("measured_commit")
    if (
        not isinstance(measured_commit, str)
        or len(measured_commit) != 40
        or not all(c in "0123456789abcdef" for c in measured_commit)
    ):
        found.append("the measured commit is not lowercase hexadecimal")
    logs = body.get("durable_worker_logs") or []
    if len(logs) != 7 or any(
        not isinstance(x.get("path"), str)
        or not isinstance(x.get("sha256"), str)
        or len(x.get("sha256")) != 64
        or not all(c in "0123456789abcdef" for c in x.get("sha256", ""))
        for x in logs
    ):
        found.append("the durable-log custody list is incomplete or malformed")
    else:
        by_suffix = {str(x["path"]).rsplit("/", 1)[-1]: x["sha256"] for x in logs}
        custody_pairs = (
            ("status.stdout", pos.get("status_stdout_sha256")),
            ("prepare.stdout", prep.get("stdout_sha256")),
            ("prepare.stderr", prep.get("stderr_sha256")),
            ("repro_preflight.stdout", run.get("stdout_sha256")),
            ("repro_preflight.stderr", run.get("stderr_sha256")),
        )
        if any(by_suffix.get(name) != want for name, want in custody_pairs):
            found.append("the durable-log custody hashes do not match the measured command fields")
    boundary = body.get("scoped_rehearsal_boundary") or {}
    if boundary.get("prior_scoped_rehearsal_used_as_evidence") is not False:
        found.append("a scoped rehearsal is used as evidence")
    if "not evidence" not in str(body.get("interpretation")):
        found.append("the interpretation hides the non-evidence reading")
    return found


def execution_problems(plan: dict) -> list[str]:
    """Why the execution serialization block is not the one the emitter honors."""
    exe = plan.get("execution") if isinstance(plan.get("execution"), dict) else {}
    bad = []
    if exe.get("schema") != EXECUTION_SCHEMA:
        bad.append("execution schema missing or wrong")
    if exe.get("state") != "emittable-only; emitting writes a runner and runs nothing":
        bad.append("execution state hides the no-run boundary")
    if exe.get("entrypoint") != "$QSE_OUT/heavy_runner.py":
        bad.append("execution entrypoint moved")
    serial = exe.get("serialization") if isinstance(exe.get("serialization"), dict) else {}
    if serial.get("order") != "stages in the order of stages[]; exactly one at a time":
        bad.append("serialization is not one stage at a time in artifact order")
    if "no later heavy stage starts" not in str(serial.get("stop")):
        bad.append("serialization does not stop after failure or refusal")
    if "not inferred" not in str(serial.get("missing_alternate")):
        bad.append("a missing alternate environment is silently evidence")
    logs = exe.get("durable_logs") if isinstance(exe.get("durable_logs"), dict) else {}
    want_logs = {
        "journal": "$QSE_OUT/journal.jsonl",
        "journal_schema": RUNNER_JOURNAL_SCHEMA,
        "stage_logs": "$QSE_OUT/logs/NN-stage.log",
        "export_index": "$QSE_OUT/exports/index.jsonl",
        "emitted_plan": "$QSE_OUT/emitted-plan.json",
    }
    if logs != want_logs:
        bad.append("durable log layout moved")
    exports = exe.get("exports") if isinstance(exe.get("exports"), dict) else {}
    if "failed attempts" not in str(exports.get("source")):
        bad.append("exports omit failed strongest-class attempts")
    if "SHA-256" not in str(exports.get("verification")):
        bad.append("exports are not hash-verified")
    handoff = (
        exe.get("exact_repro_handoff") if isinstance(exe.get("exact_repro_handoff"), dict) else {}
    )
    prepare = handoff.get("prepare") or []
    if (
        prepare[:4] != ["uv", "run", "python", "scripts/evidence_out_of_tree.py"]
        or "--prepare" not in prepare
    ):
        bad.append("exact repro-fresh handoff is not the existing preparation command")
    if handoff.get("execute") != ["sh", "$QSE_OUT/exact/commands.sh"]:
        bad.append("exact repro-fresh handoff is not executable")
    if "H2 does not exist" not in str(handoff.get("not_in_runner")):
        bad.append("the manual release-order checkpoint is hidden")
    checkpoint = (
        exe.get("manual_checkpoint") if isinstance(exe.get("manual_checkpoint"), dict) else {}
    )
    if "decision entry" not in str(checkpoint.get("reason")) or "R7-R10" not in str(
        checkpoint.get("continue_with")
    ):
        bad.append("the evidence-registration checkpoint is not explicit")
    scoped = exe.get("scoped") if isinstance(exe.get("scoped"), dict) else {}
    if scoped.get("env") != {"QSE_SCOPED": "1"} or scoped.get("stages") != ["position"]:
        bad.append("scoped execution is not the non-heavy position stage alone")
    if "never commands.sh" not in str(scoped.get("exact_repro_prepare")):
        bad.append("scoped exact preparation can execute the heavy handoff")
    if "no repeat" not in str(scoped.get("claims")) or "clone-dataset-exact" not in str(
        scoped.get("claims")
    ):
        bad.append("scoped execution hides its no-evidence boundary")
    return bad


def problems(plan: dict) -> list[str]:
    """Why the curated artifact is not the plan this script understands."""
    bad = []
    if plan.get("schema") != SCHEMA or plan.get("decision") != DECISION:
        bad.append("wrong schema or decision")
    if "no evidence claim is created" not in str(plan.get("status")):
        bad.append("status makes or hides an evidence claim")
    stages = plan.get("stages") if isinstance(plan.get("stages"), list) else []
    ids = [s.get("id") for s in stages if isinstance(s, dict)]
    want = [
        "position",
        "repro-primary",
        "rig-primary",
        "dataset-primary",
        "repro-alt-python",
        "dataset-alt-python",
        "rig-alt-docker",
        "collect",
        "read",
    ]
    if ids != want:
        bad.append("wrong stage order")
    for stage in stages:
        cmd = " ".join(map(str, stage.get("command_template") or []))
        if "--disclose-none" in cmd or "--beside" in cmd:
            bad.append(f"{stage.get('id')}: false exclusivity or beside override")
        if (
            stage.get("id", "").endswith(("primary", "python", "docker"))
            and "--require-quiet" not in cmd
        ):
            bad.append(f"{stage.get('id')}: no quiet gate")
    if (plan.get("resource_isolation") or {}).get("required_env") != {
        "UV_CACHE_DIR": "$QSE_OUT/uv-cache",
        "TMPDIR": "$QSE_OUT/tmp",
    }:
        bad.append("cache/temp isolation moved")
    refs = plan.get("refusal_taxonomy") if isinstance(plan.get("refusal_taxonomy"), list) else []
    codes = [r.get("code") for r in refs if isinstance(r, dict)]
    need = {
        "quiet-gate-refused",
        "busy-start-recorded",
        "quietness-unrecorded",
        "same-record-copy",
        "same-environment-digest",
        "failed-attempt-in-strongest-class",
        "alternate-docker-environment-unavailable",
        "scope-narrowed-profile",
    }
    if len(codes) != len(set(codes)) or not need <= set(codes):
        bad.append("refusal taxonomy incomplete or repeated")
    quiet = next((r for r in refs if r.get("code") == "quiet-gate-refused"), {})
    if quiet.get("starts") is not False or quiet.get("exit") != 4:
        bad.append("quiet refusal is not non-starting exit 4")
    for case in plan.get("rehearsals", []):
        got = interpret(case.get("rows", {}))
        if "quiet" in case:
            want_q, code = case["quiet"]
            if got["quiet_start"]["claim"] is not want_q or got["quiet_start"]["code"] != code:
                bad.append(f"{case.get('name')}: quiet reading differs")
        if "kind" in case:
            n, second = case["kind"]
            gotk = got["kinds"]["repro-fresh"]
            if gotk["attempts"] != n or gotk["second_environment"] is not second:
                bad.append(f"{case.get('name')}: kind reading differs")
        if "kind_code" in case and got["kinds"]["repro-fresh"]["code"] != case["kind_code"]:
            bad.append(f"{case.get('name')}: kind code differs")
    bad += execution_problems(plan)
    return bad


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--interpret", type=Path, metavar="ROWS.json")
    ap.add_argument("--emit", type=Path, metavar="DIR", help="empty dir outside the clone")
    ap.add_argument("--write-blocker", type=Path, metavar="MEASUREMENT_DIR")
    ap.add_argument("--check-blocker", action="store_true")
    ap.add_argument("--alt-python", help="concrete alternate Python for the emitted runner")
    ap.add_argument("--alt-docker-host", help="concrete alternate Docker endpoint for the runner")
    args = ap.parse_args(argv)
    if args.write_blocker:
        try:
            made = write_blocker(args.write_blocker)
        except (OSError, ValueError, KeyError, json.JSONDecodeError) as e:
            print(f"quiet-second-environment-blocker: not written: {e}", file=sys.stderr)
            return 2
        print(
            "quiet-second-environment-blocker: wrote "
            f"{BLOCKER.relative_to(ROOT)} for {made['measured_commit'][:12]}; no evidence claim"
        )
        return 0
    if args.check_blocker:
        try:
            body = load_blocker()
            bad = blocker_problems(body)
        except (OSError, ValueError, KeyError, json.JSONDecodeError) as e:
            bad = [f"artifact cannot be read: {e}"]
        for line in bad:
            print(f"quiet-second-environment-blocker: {line}", file=sys.stderr)
        if not bad:
            print(
                "quiet-second-environment-blocker: measured preconditions block heavy "
                "execution; no evidence claim"
            )
        return bool(bad)
    if args.interpret:
        print(canon(interpret(json.loads(args.interpret.read_text()))), end="")
        return 0
    if args.emit:
        try:
            written = emit(args.emit, ROOT, args.alt_python, args.alt_docker_host)
        except (OSError, ValueError, subprocess.CalledProcessError) as e:
            print(f"quiet-second-environment-plan: not emitted: {e}", file=sys.stderr)
            return 2
        print(canon(written), end="")
        return 0
    try:
        plan = load()
    except (OSError, ValueError) as e:
        print(f"{OUT.relative_to(ROOT)}: {e}", file=sys.stderr)
        return 2
    bad = problems(plan)
    if args.check:
        for line in bad:
            print(f"quiet-second-environment-plan: {line}", file=sys.stderr)
        if not bad:
            print("quiet-second-environment-plan: rehearsed design checks; no evidence claim")
        return bool(bad)
    print(canon({"problems": bad, "plan": plan}), end="")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
