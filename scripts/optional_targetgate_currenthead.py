#!/usr/bin/env python3
"""Current-head renewal of worker-lawful optional target-gated evidence.

`--write` reads this lane's primary logs, held outside the tracked tree under the git
directory, and writes `tests/fixtures/repro/optional_targetgate_currenthead_eea302e.json`.
The committed record carries normalized output text itself. Normalization only replaces
machine-local paths by named placeholders; raw byte counts and digests remain with each
run. `--check` validates the record's shape and internal arithmetic.

The evidence target is the clean wave-25 integrated head at which the commands ran. The
artifact necessarily enters git later, so it is evidence about that target commit, never
self-referential evidence about the commit that adds it. It is process evidence only: not
holder evidence, not release evidence, not broad validation, and not a scientific result.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import evidence_growth_policy as egp

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests" / "fixtures" / "repro" / "optional_targetgate_currenthead_eea302e.json"
LOGS = ROOT / ".git" / "w26-optionaltargetgate-currenthead-final"
SCHEMA = "lacuna-optional-targetgate-currenthead-renewal/1"
DECISION = "D347"
TARGET_COMMIT = "eea302eff5d5e03198cf3dbce2fc64dd1811bedf"
HOME = Path.home()
SHARED_VENV = HOME / "repos" / "lacuna-swarm" / ".venv"
SHARED_PYTHON = str(SHARED_VENV / "bin" / "python")

# Run-name groups in execution order. The tree-state pairs bound the clean endpoints
# before and after the evidence commands.
SURFACES = (
    (
        "historical-record-readback",
        "process evidence readback",
        ("historical-record-check",),
        "Validate the historical wave-22 optional-targetgate record at the target commit.",
    ),
    (
        "dist-focused",
        "target execution",
        ("dist-focused",),
        (
            "Build and install the distribution in temporary locations through one focused "
            "test file; upload nothing."
        ),
    ),
    (
        "paper-static-and-focused",
        "paper read-only/static surface",
        ("paper-versions-check", "paper-focused-check"),
        (
            "Check paper-version metadata and run one focused final-paper test file without "
            "building or rewriting the paper."
        ),
    ),
    (
        "release-static-read-only",
        "static release surface",
        ("release-rehearsal-check", "release-holder-status", "release-evidence-status"),
        "Run release rehearsal/status surfaces that create no holder and no evidence sequence.",
    ),
    (
        "docker-static-read-only",
        "docker/tectonic static surface",
        (
            "rig-inputs-status",
            "rig-inputs-preflight",
            "rig-envelope-status",
            "rig-envelope-gate",
            "rig-envelope-steps",
            "rig-current-age",
            "rig-current-plan",
            "rig-current-controls",
        ),
        (
            "Run read-only rig status, preflight, envelope, gate, steps, age, plan and "
            "controls surfaces."
        ),
    ),
    (
        "tree-state-read-only",
        "git endpoint state",
        ("tree-status-before", "tree-diff-before", "tree-status-final", "tree-diff-final"),
        "Record clean endpoint state before and after every evidence command.",
    ),
)

NOT_RENEWED = (
    {
        "surface": "original dist-check shape",
        "exact_reason": (
            "not exactly renewed: the historical lane also ran tests/test_hygiene.py; "
            "this renewal ran only the focused tests/test_dist.py file and says so"
        ),
    },
    {
        "surface": "paper build",
        "exact_reason": (
            "not attempted: tectonic compilation rewrites paper outputs in the scientific/release "
            "surface and is outside this worker-lawful renewal; the focused final-paper probe's "
            "missing-PDF failures are kept as exact negative evidence"
        ),
    },
    {
        "surface": "full paper-check shape",
        "exact_reason": (
            "not exactly renewed: the historical lane ran three test files; this renewal ran "
            "only tests/test_paper.py under the wave-worker focused-test rule"
        ),
    },
    {
        "surface": "paper-versions write",
        "exact_reason": (
            "not attempted: only the read-only --check surface was run; no tag or generated "
            "file moved"
        ),
    },
    {
        "surface": "rig smoke",
        "exact_reason": (
            "not attempted: container execution is outside this non-heavy worker lane; only "
            "read-only rig surfaces were renewed"
        ),
    },
    {
        "surface": "release-evidence rehearsal pytest file",
        "exact_reason": (
            "not attempted: the static rehearsal/status commands were sufficient for this "
            "narrow renewal"
        ),
    },
    {
        "surface": (
            "holder/evidence sequence, upload, tag, pull request, network lookup, arXiv "
            "action, broad validation"
        ),
        "exact_reason": "not attempted: prohibited or reserved outside this worker lane",
    },
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def normalize(text: str) -> str:
    for old, new in (
        (str(ROOT), "<repo>"),
        (SHARED_PYTHON, "<shared-venv-python>"),
        (str(SHARED_VENV), "<shared-venv>"),
        (str(HOME), "<home>"),
    ):
        text = text.replace(old, new)
    return text


def pytest_counts(text: str) -> dict[str, int]:
    out = {}
    summary = ""
    for line in reversed(text.splitlines()):
        if re.search(r"\b(?:passed|failed|skipped)\b", line) and " in " in line:
            summary = line
            break
    for word in ("failed", "passed", "skipped"):
        m = re.search(rf"(\d+) {word}\b", summary)
        if m:
            out[word] = int(m.group(1))
    return out


def load_record(path: Path = OUT) -> dict:
    return egp.load_compressed_json(path.read_text(), str(path))


def write_record(record: dict) -> None:
    OUT.write_text(egp.dumps_compressed(record))


SELECTIVE_RUNS = {
    "paper-focused-check",
    "release-evidence-status",
    "rig-inputs-status",
    "rig-inputs-preflight",
    "rig-envelope-status",
    "rig-envelope-steps",
    "rig-current-age",
    "rig-current-plan",
}
SELECTIVE_NEEDLES = (
    "evidence: eea302",
    "evidence: repro-fresh:",
    "evidence: rig-smoke:",
    "evidence: dataset-profile:",
    "evidence: ci-run",
    "evidence: no record",
    "rig: at ",
    "read here:",
    "record-holds:",
    "run-at-this-holder:",
    "unhashed-equal:",
    "target-asks-same:",
    "images-pinned-same:",
    "not said:",
    "preflight:",
    "ready to run:",
    "envelope: at ",
    "envelope: the image copies",
    "envelope: they are exactly",
    "envelope: recipes",
    "record-of-its-commit:",
    "copy-is-hashed:",
    "copied-equal:",
    "recipes-equal:",
    "run-inputs-equal:",
    "current: at ",
    "current: read here:",
    "  release:",
    "read-is-accepted:",
    "within-holders:",
    "within-days:",
    "plan: HEAD",
    "plan: no record",
    "plan: ->",
    "plan: The rig",
    "steps: at ",
    "until step 8",
)


def embedded_text(text: str, selective: bool) -> str:
    if not selective:
        return text
    kept = []
    for line in text.splitlines():
        if (
            line.startswith(("command:", "exit=", "FAILED ", "E           Failed:"))
            or re.match(r"\d+ (?:failed|passed|skipped)", line)
            or any(needle in line for needle in SELECTIVE_NEEDLES)
        ):
            kept.append(line)
    return "\n".join(kept) + "\n"


def read_run(logs: Path, row: dict) -> dict:
    path = logs / row["log"]
    raw = path.read_bytes()
    full = normalize(raw.decode("utf-8"))
    selective = row["name"] in SELECTIVE_RUNS
    text = embedded_text(full, selective)
    lines = text.splitlines()
    if not lines or not lines[0].startswith("command: "):
        raise ValueError(f"{path}: first line is not the collector command echo")
    exits = [int(n) for n in re.findall(r"(?m)^exit=(\d+)$", full)]
    if exits != [row["exit"]]:
        raise ValueError(f"{path}: recorded exit does not match the collector summary")
    run = {
        "name": row["name"],
        "command_exact_after_path_normalization": lines[0].removeprefix("command: "),
        "started_utc": row["started_utc"],
        "ended_utc": row["ended_utc"],
        "seconds": row["seconds"],
        "exit": row["exit"],
        "log": {
            "raw_sha256": sha256_bytes(raw),
            "raw_bytes": len(raw),
            "normalized_sha256": sha256_bytes(full.encode()),
            "embedded_sha256": sha256_bytes(text.encode()),
            "normalization": (
                "machine-local paths are replaced by <repo>, <shared-venv-python>, "
                "<shared-venv> and <home>; embedded lines are otherwise exact"
            ),
            "text_scope": (
                "selected exact lines; repetitive or traceback context is omitted and not claimed"
                if selective
                else "full normalized collector log including its command echo and exit line"
            ),
            "text": text,
        },
    }
    counts = pytest_counts(text)
    if counts:
        run["pytest_counts_printed"] = counts
    return run


def build(logs: Path = LOGS) -> dict:
    summary_text = (logs / "summary.json").read_text()
    summary = json.loads(summary_text)
    if summary.get("head") != TARGET_COMMIT:
        raise ValueError("collector summary head is not the target commit")
    rows = {row["name"]: row for row in summary["runs"]}
    surfaces = []
    used = []
    for sequence, (name, kind, run_names, what) in enumerate(SURFACES, 1):
        missing = [x for x in run_names if x not in rows]
        if missing:
            raise ValueError(f"missing collector runs: {missing}")
        runs = [read_run(logs, rows[x]) for x in run_names]
        used.extend(run_names)
        surfaces.append(
            {
                "sequence": sequence,
                "surface": name,
                "kind": kind,
                "attempted": True,
                "what": what,
                "runs": runs,
            }
        )
    if set(rows) != set(used):
        raise ValueError("collector summary has rows outside the declared surfaces")
    all_runs = [run for surface in surfaces for run in surface["runs"]]
    before_status = rows["tree-status-before"]
    before_diff = rows["tree-diff-before"]
    final_status = rows["tree-status-final"]
    final_diff = rows["tree-diff-final"]

    def status_output(row: dict) -> str:
        text = normalize((logs / row["log"]).read_text())
        return "".join(text.splitlines(True)[1:-1])

    record = {
        "schema": SCHEMA,
        "decision": DECISION,
        "about": (
            "Worker-lawful current-head renewal of narrow optional target-gated surfaces at the "
            "clean wave-25 integrated head. Exact endpoint process evidence, not holder evidence, "
            "not release evidence, not broad validation, and not a scientific result."
        ),
        "target_commit": TARGET_COMMIT,
        "target_commit_relation": (
            "the commands ran in a clean checkout whose HEAD was target_commit; because the record "
            "itself is added later, it is not and cannot be self-referential evidence about the "
            "commit that adds it"
        ),
        "execution_window_utc": {
            "started": min(x["started_utc"] for x in all_runs),
            "ended": max(x["ended_utc"] for x in all_runs),
        },
        "collector": {
            "path_disclosure": (
                "primary raw logs are outside the tracked tree under the lane git directory"
            ),
            "raw_logs_in_tracked_tree": False,
            "script_sha256": sha256_file(logs / "collect.py"),
            "summary_sha256": sha256_bytes(summary_text.encode()),
            "invocation_exactness": (
                "each command echo is the exact argv array written by the collector after path "
                "normalization, including material environment assignments passed through "
                "/usr/bin/env; no shell expansion or complete inherited environment is claimed"
            ),
            "superseded_collection_boundary": (
                "an initial partial collection was not used because its direct-python echoes "
                "omitted the harness-wide PYTHONPATH; this record uses only the later "
                "single-harness final collection"
            ),
        },
        "boundary": {
            "release_upload": False,
            "holder_created": False,
            "evidence_commit_created": False,
            "tag_created": False,
            "pull_request_opened": False,
            "arxiv_action": False,
            "live_network_lookup": False,
            "broad_validation_run": False,
            "full_optional_surface_set_renewed": False,
            "paper_build_renewed": False,
            "rig_smoke_renewed": False,
            "artifact_commit_is_target_commit": False,
            "target_tree_clean_before_commands": before_status["exit"] == 0
            and before_diff["exit"] == 0
            and status_output(before_status) == "",
            "target_tree_clean_after_all_commands": final_status["exit"] == 0
            and final_diff["exit"] == 0
            and status_output(final_status) == "",
        },
        "surfaces": surfaces,
        "not_renewed": [dict(row, attempted=False) for row in NOT_RENEWED],
    }
    record["summary"] = {
        "surfaces": len(surfaces),
        "runs": len(all_runs),
        "exit_zero_runs": sum(x["exit"] == 0 for x in all_runs),
        "exit_nonzero_runs": sum(x["exit"] != 0 for x in all_runs),
        "not_renewed_entries": len(NOT_RENEWED),
        "collector_rows_accounted_in_surfaces": len(set(used)),
    }
    return record


def problems(record: dict) -> list[str]:
    found = []
    if record.get("schema") != SCHEMA:
        found.append("schema differs")
    if record.get("decision") != DECISION:
        found.append("decision differs")
    if record.get("target_commit") != TARGET_COMMIT:
        found.append("target commit differs")
    surfaces = record.get("surfaces") or []
    if [x.get("surface") for x in surfaces] != [x[0] for x in SURFACES]:
        found.append("surface order differs")
    runs = []
    for seq, surface in enumerate(surfaces, 1):
        if surface.get("sequence") != seq or surface.get("attempted") is not True:
            found.append(f"{surface.get('surface')}: sequence/attempt marker wrong")
        for run in surface.get("runs") or []:
            runs.append(run)
            log = run.get("log") or {}
            text = log.get("text")
            if not re.fullmatch(r"[0-9a-f]{64}", str(log.get("raw_sha256"))):
                found.append(f"{run.get('name')}: raw digest missing")
            if not isinstance(text, str) or not text.endswith(f"exit={run.get('exit')}\n"):
                found.append(f"{run.get('name')}: exact log text or exit line wrong")
            elif "/home/" in text or str(ROOT) in text:
                found.append(f"{run.get('name')}: machine-local path leaked into normalized log")
            if not run.get("command_exact_after_path_normalization"):
                found.append(f"{run.get('name')}: command missing")
    boundary = record.get("boundary") or {}
    for key in (
        "release_upload",
        "holder_created",
        "evidence_commit_created",
        "tag_created",
        "pull_request_opened",
        "arxiv_action",
        "live_network_lookup",
        "broad_validation_run",
        "full_optional_surface_set_renewed",
        "paper_build_renewed",
        "rig_smoke_renewed",
        "artifact_commit_is_target_commit",
    ):
        if boundary.get(key) is not False:
            found.append(f"boundary {key} moved")
    if boundary.get("target_tree_clean_before_commands") is not True:
        found.append("clean target startpoint is not recorded")
    if boundary.get("target_tree_clean_after_all_commands") is not True:
        found.append("clean target endpoint is not recorded")
    not_renewed = record.get("not_renewed") or []
    if len(not_renewed) != len(NOT_RENEWED) or any(
        row.get("attempted") is not False or not str(row.get("exact_reason", "")).startswith("not ")
        for row in not_renewed
    ):
        found.append("not-renewed entries are missing, attempted, or reasonless")
    summary = record.get("summary") or {}
    recomputed = {
        "surfaces": len(surfaces),
        "runs": len(runs),
        "exit_zero_runs": sum(x.get("exit") == 0 for x in runs),
        "exit_nonzero_runs": sum(x.get("exit") != 0 for x in runs),
        "not_renewed_entries": len(not_renewed),
    }
    for key, wanted in recomputed.items():
        if summary.get(key) != wanted:
            found.append(f"summary {key} is not recomputed")
    return found


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--logs", type=Path, default=LOGS)
    args = ap.parse_args(argv)
    if args.write:
        write_record(build(args.logs))
        print(f"wrote {OUT}")
        return 0
    if args.check:
        try:
            record = load_record()
        except (OSError, ValueError, egp.PolicyError) as exc:
            print(f"optional-targetgate-currenthead: no readable record: {exc}", file=sys.stderr)
            return 1
        found = problems(record)
        for line in found:
            print(f"optional-targetgate-currenthead: {line}", file=sys.stderr)
        if found:
            return 1
        print("optional-targetgate-currenthead: record internally consistent")
        return 0
    ap.error("one of --write or --check is needed")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
