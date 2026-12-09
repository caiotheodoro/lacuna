#!/usr/bin/env python3
"""Validate/read the quiet-start and second-environment evidence plan (D296).

`--check` validates the compressed curated artifact. `--interpret ROWS.json` reads normalized
strongest-class rows. `--preconditions` prints what is missing before each stage (D375).
Nothing is started; unknown quietness is not quiet, copies are not
attempts, and differing recorded environment fields are not a claim of two machines.
"""

from __future__ import annotations

import argparse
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
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "scripts"))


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


def order_probe():
    import release_evidence as release_evidence_module

    s = release_evidence_module.stage(ROOT)
    return {
        "stage": s["stage"],
        "dirty": len(s["dirty"]),
        "is_holder": s["status"]["is_holder"],
        "records_ok": s["status"]["ok"],
    }


def order_lawful(required, purpose):
    probe = order_probe()
    lawful = probe.get("stage") == required
    row = {"purpose": purpose, "required_stage": required, "actual_stage": probe.get("stage")}
    journal(
        "precondition_checked",
        **row,
        dirty_paths=probe.get("dirty"),
        is_holder=probe.get("is_holder"),
        records_ok=probe.get("records_ok"),
        lawful=lawful,
    )
    if not lawful:
        journal("precondition_refused", **row, effect="the gated command was not started")
    return lawful


def order_gate(required, purpose, effect):
    try:
        return order_lawful(required, purpose)
    except Exception as e:
        journal(
            "precondition_probe_failed",
            purpose=purpose,
            error=str(e),
            effect=effect,
            exit_status=2,
        )
        return None


def release_kind(argv: list[str]) -> str | None:
    """The kind of a release-evidence run command, or None for another stage."""
    at = next(
        (i for i, x in enumerate(argv) if x.endswith("scripts/release_evidence.py")),
        None,
    )
    if at is not None and len(argv) > at + 2 and argv[at + 1] == "run":
        return argv[at + 2]
    return None


def kind_problems(kind: str) -> list[str]:
    import release_evidence as release_evidence_module

    return release_evidence_module.run_problems(ROOT, kind)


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
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise RuntimeError(f"the release-evidence ledger is not JSON: {e}") from e
    try:
        import release_evidence as release_evidence_module

        current = (
            ledger.get("schema") == release_evidence_module.SCHEMA
            and ledger.get("content_sha256") == release_evidence_module.tree_digest(ROOT)
        )
    except Exception:
        current = False
    if not current:
        journal(
            "export_refused",
            reason="ledger is not of the current tree",
            effect="stale residue is not exported or treated as evidence",
        )
        return []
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
    order_checked = False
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
        if not SCOPED and sid != "position" and not order_checked:
            order_checked = True
            lawful = order_gate(
                "runs", "heavy-evidence-stages", "no heavy evidence command was started"
            )
            if lawful is not True:
                final = 2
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
        kind = release_kind(argv)
        if kind:
            try:
                problems = kind_problems(kind)
            except Exception as e:
                journal(
                    "stage_precondition_probe_failed",
                    stage=sid,
                    kind=kind,
                    error=str(e),
                    exit_status=2,
                )
                final = 2
                break
            if problems:
                journal(
                    "stage_precondition_refused",
                    stage=sid,
                    kind=kind,
                    problems=problems,
                    effect="the stage command was not started",
                    exit_status=2,
                )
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
        exact_lawful = order_gate(
            "final", "exact-repro-preparation", "the preparation command was not started"
        )
        if exact_lawful is None:
            final = 2
        argv = []
        missing = []
        for token in handoff.get("prepare") or []:
            text, miss = substitute(str(token))
            missing.extend(miss)
            argv.append(text)
        if exact_lawful is not True:
            if exact_lawful is False:
                journal(
                    "exact_prepare_not_started",
                    reason="release-order precondition",
                    commands_sh_executed=False,
                )
        elif missing:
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
        "preconditions": plan["execution"]["preconditions"],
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


PRECONDITIONS_SCHEMA = "lacuna-quiet-second-environment-preconditions/1"
PRECONDITIONS_DECISION = "D375"
STAGE_NEEDS = {
    "repro": ("tectonic", "pdftotext"),
    "rig": ("docker",),
}
CLAIM_STAGES = {
    "quiet-start": ("repro-primary",),
    "repeated": ("repro-primary", "rig-primary", "dataset-primary")
    + ("repro-alt-python", "dataset-alt-python", "rig-alt-docker"),
    "second-environment": ("repro-primary", "rig-primary", "dataset-primary")
    + ("repro-alt-python", "dataset-alt-python", "rig-alt-docker", "collect", "read"),
}
NOT_PROBED = (
    "disk budget of the scratch directory",
    "network reach for packages and the TeX bundle",
    "whether an alternate's recorded environment digest will differ",
    "whether a named alternate Python is one pyproject's requires-python admits",
    "load after the reading: a quiet reading now is not a quiet start of a later run",
    "pre-holder prediction, holder build and holder validation (the integration endgame's)",
)


def classify(plan: dict, facts: dict) -> dict:
    """Pure reading of probed facts: which stage could start, and the exact codes why not.

    It shows no evidence: every claim is absent here whatever the facts, because no
    report is read; `missing` names what stands between this state and a lawful run.
    """
    order = facts.get("order") or {}
    host = facts.get("host") or {}
    tools = host.get("tools") or {}
    alternates = host.get("alternates") or {}
    upstream = []
    serial = facts.get("serial_custody")
    if serial is None:
        upstream.append("serial-gate-custody-not-supplied")
    elif serial.get("status") != "covered_endpoint_only":
        upstream += [f"serial-gate-reowed:{r}" for r in serial.get("reasons") or ["unknown"]]
    if not (host.get("interpreter") or {}).get("uv_python"):
        upstream.append("interpreter-unpinned")
    stages = []
    for stage in plan["stages"]:
        sid, codes = str(stage.get("id")), []
        argv = [str(t) for t in stage.get("command_template") or []]
        if sid != "position":
            if order.get("dirty"):
                codes.append("dirty-worktree")
            if order.get("stage") != "runs":
                codes.append(
                    "not-at-first-holder"
                    if not order.get("is_holder")
                    else f"order-stage-{order.get('stage')}-not-runs"
                )
            run = argv[4:5] == ["run"] and argv[3].endswith("release_evidence.py")
            kind = argv[5] if run and len(argv) > 5 else None
            if kind and (facts.get("run_problems") or {}).get(kind):
                codes.append(f"release-run-refused:{kind}")
            for family, needed in STAGE_NEEDS.items():
                if sid.startswith(family):
                    codes += [f"tool-unavailable:{t}" for t in needed if not tools.get(t)]
            if sid.endswith("alt-python") and not alternates.get("python"):
                codes.append("alternate-python-unavailable")
            if sid.endswith("alt-docker") and not alternates.get("docker_host"):
                codes.append("alternate-docker-environment-unavailable")
            if "--require-quiet" in argv and (host.get("load") or {}).get("quiet") is not True:
                codes.append("quiet-gate-would-refuse-at-this-reading")
            if (stage.get("file_arguments") or {}).get("required"):
                codes.append("awaits-exports-of-earlier-stages")
        heavy = bool(stage.get("serial"))
        stages.append({"id": sid, "heavy": heavy, "startable": not codes, "codes": codes})
    by_id = {s["id"]: s["codes"] for s in stages}
    attempts = facts.get("ended_attempts") or {}
    claims = {}
    for claim, needs in CLAIM_STAGES.items():
        missing = sorted({c for sid in needs for c in by_id.get(sid, [])} | set(upstream))
        read = KINDS[:1] if claim == "quiet-start" else KINDS
        missing += [f"no-ended-passed-attempt:{k}" for k in read if not attempts.get(k)]
        claims[claim] = {"shown": False, "missing": missing}
    return {
        "schema": PRECONDITIONS_SCHEMA,
        "decision": PRECONDITIONS_DECISION,
        "ran_evidence": False,
        "evidence_claimed": False,
        "upstream": upstream,
        "stages": stages,
        "heavy_startable": all(s["startable"] for s in stages if s["heavy"]),
        "claims": claims,
        "not_probed": list(NOT_PROBED),
        "facts": facts,
    }


def _line(argv: list[str], env: dict | None = None) -> str | None:
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=30, env=env)
    except (OSError, subprocess.SubprocessError):
        return None
    text = (r.stdout or r.stderr).strip().splitlines()
    return text[0].strip() if r.returncode == 0 and text else None


def probe(
    root: Path = ROOT,
    alt_python: str | None = None,
    alt_docker_host: str | None = None,
    serial_custody: Path | None = None,
) -> dict:
    """Read-only facts of this tree and host. Starts no run and writes nothing."""
    import os

    import release_evidence as ev

    here = ev.stage(root)
    serial = None
    if serial_custody is not None:
        import serial_gate_custody as sgc

        r = sgc.reowing_report(root, serial_custody)
        serial = {"status": r["status"], "reasons": r["reasons"], "measurement": r["measurement"]}
    docker_env = dict(os.environ) | ({"DOCKER_HOST": alt_docker_host} if alt_docker_host else {})
    server = ["docker", "version", "--format", "{{.Server.Version}}"]
    return {
        "commit": subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=root, check=True, capture_output=True, text=True
        ).stdout.strip(),
        "content_sha256": ev.tree_digest(root),
        "order": {
            "stage": here["stage"],
            "dirty": len(here["dirty"]),
            "is_holder": here["status"]["is_holder"],
            "records_ok": here["status"]["ok"],
        },
        "run_problems": {k: ev.run_problems(root, k) for k in ev.RUNNABLE},
        "ended_attempts": {
            k: bool(v.get("passed")) for k, v in sorted(ev.ended_in_note(root).items())
        },
        "serial_custody": serial,
        "host": {
            "load": ev.load_now(),
            "interpreter": {
                "running": sys.version.split()[0],
                "uv_python": os.environ.get("UV_PYTHON") or None,
            },
            "tools": {
                "tectonic": _line(["tectonic", "--version"]),
                "pdftotext": _line(["pdftotext", "-v"]),
                "docker": _line(server),
            },
            "alternates": {
                "python": _line([alt_python, "--version"]) if alt_python else None,
                "docker_host": _line(server, docker_env) if alt_docker_host else None,
            },
        },
    }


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
    pre = exe.get("preconditions") if isinstance(exe.get("preconditions"), dict) else {}
    if pre != {
        "sharpened_by": "D348",
        "probe": "read-only release_evidence.stage; writes nothing and starts nothing",
        "heavy_stages": {
            "required_stage": "runs",
            "before": "first stage after position",
            "refusal": "precondition_refused; no heavy evidence command starts",
            "exit": 2,
        },
        "release_runs": {
            "probe": "read-only release_evidence.run_problems before each run stage",
            "refusal": "stage_precondition_refused; the stage command is not started",
            "exit": 2,
            "dataset-profile": "requires a passed repro-fresh attempt in this holder note",
            "sharpened_by": "D353",
        },
        "exact_prepare": {
            "required_stage": "final",
            "mode": "scoped",
            "refusal": "exact_prepare_not_started; preparation and commands.sh do not start",
        },
    }:
        bad.append("release-order preconditions are not the emitted machine gate")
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
    ap.add_argument(
        "--preconditions",
        action="store_true",
        help="read-only packet of what is missing before each stage; exit 0 if none",
    )
    ap.add_argument("--serial-custody", type=Path, metavar="DIR", help="serial-gate custody pack")
    ap.add_argument("--alt-python", help="concrete alternate Python for the emitted runner")
    ap.add_argument("--alt-docker-host", help="concrete alternate Docker endpoint for the runner")
    args = ap.parse_args(argv)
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
    if args.preconditions:
        if bad:
            print("quiet-second-environment-plan: the curated plan is not valid", file=sys.stderr)
            return 2
        try:
            facts = probe(ROOT, args.alt_python, args.alt_docker_host, args.serial_custody)
        except (OSError, ValueError, subprocess.CalledProcessError) as e:
            print(f"quiet-second-environment-plan: not probed: {e}", file=sys.stderr)
            return 2
        packet = classify(plan, facts)
        print(canon(packet), end="")
        return 0 if packet["heavy_startable"] and not packet["upstream"] else 1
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
