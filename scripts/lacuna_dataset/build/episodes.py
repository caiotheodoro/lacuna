"""Per-run episode reading, moved verbatim out of the flat scripts/build_dataset.py."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

from lacuna_dataset.build.constants import (
    _REQUEST_ID,
    ARTIFACTS,
    AUDITOR,
    DIAGNOSTIC_RUNS,
    ENVS,
    EPISODE_KEYS,
    PHASES,
    PREREGISTRATIONS,
    ROOT,
    RUNS,
    SHIPPED_AS,
    SNIPPET,
    STUDY5_PREREG,
    SUPPLEMENT,
    SUPPLEMENT_PHASE,
    TRACE_PATH,
    BuildError,
    UnknownRun,
)


def run_meta(run: str) -> dict:
    if run not in RUNS:
        raise UnknownRun(
            f"run {run!r} has no entry in RUNS (scripts/build_dataset.py). Add its "
            f"phase, env and caveat; known runs: {sorted(RUNS)}"
        )
    meta = RUNS[run]
    if meta["phase"] not in PHASES:
        raise BuildError(f"{run}: phase {meta['phase']!r} not in {PHASES}")
    if meta["env"] not in ENVS:
        raise BuildError(f"{run}: env {meta['env']!r} not in {ENVS}")
    if not meta.get("caveat"):
        raise BuildError(f"{run}: no caveat")
    return meta


def resolve(run: str, meta: dict, summary: dict) -> dict:
    """tickets and auditor_view: the summary's value, else RUNS' fill, never both disagreeing."""
    out = {}
    for key in ("tickets", "auditor_view"):
        recorded, filled = summary.get(key), meta.get("fill", {}).get(key)
        if recorded is not None and filled is not None and recorded != filled:
            raise BuildError(f"{run}: summary says {key}={recorded!r}, RUNS fills {filled!r}")
        value = recorded if recorded is not None else filled
        if value is None:
            raise BuildError(f"{run}: no {key} in summary.json and none in RUNS fill")
        out[key] = value
    return out


def redact(error: str) -> str:
    """Provider request ids out of a stored error; the message stays."""
    return _REQUEST_ID.sub(r"\1<redacted>", error)


def read_trace(transcript: list[dict] | None) -> bool | None:
    """Did the agent read W1's trace file? None when no transcript was stored."""
    if transcript is None:
        return None
    for m in transcript:
        for tc in m.get("tool_calls") or []:
            if tc["function"]["name"] != "read_file":
                continue
            try:
                args = json.loads(tc["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                continue
            if isinstance(args, dict) and args.get("path") == TRACE_PATH:
                return True
    return False


def spend_summary(runs: list[dict]) -> tuple[float, list[str]]:
    """Spend over runs with a receipt, and the runs without one. Never sums unknown as 0."""
    known = [r["spend_usd"] for r in runs if r["spend_usd"] is not None]
    return round(sum(known), 6), [r["run"] for r in runs if r["spend_usd"] is None]


def receipt_spend(artifacts: Path, excluded: list[str]) -> dict:
    """Spend from every receipt on disk, shipped or not, split study / diagnostic.

    `confirm-supp` is the supplement's rerun of the lost seeds (D34), so it is
    study spend even though the run is not shipped; `study_unshipped` names
    every such run so the card can say so.
    """
    per_run = {
        p.parent.name: json.loads(p.read_text())["total_usd"]
        for p in sorted((artifacts / "episodes").glob("*/receipt.json"))
    }
    diagnostic = sum(v for r, v in per_run.items() if r in DIAGNOSTIC_RUNS)
    total = sum(per_run.values())
    return {
        "total": round(total, 6),
        "study": round(total - diagnostic, 6),
        "diagnostic": round(diagnostic, 6),
        "diagnostic_runs": sorted(r for r in per_run if r in DIAGNOSTIC_RUNS),
        "study_unshipped": sorted(
            r for r in per_run if r in excluded and r not in DIAGNOSTIC_RUNS and per_run[r] > 0
        ),
    }


def run_snippet(folder: Path, snippet: str = "") -> str:
    """What a card snippet prints on this build, isolated from the repo's code."""
    proc = subprocess.run(
        [sys.executable, "-B", "-I", "-c", snippet or SNIPPET],
        cwd=folder,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    if proc.returncode != 0:
        raise BuildError(f"the card's snippet fails on this build: {proc.stderr.strip()[-200:]}")
    return proc.stdout.strip()


def reference_unseen(output: str) -> int:
    """`unseen by all` in the hand-rolled draw's one line."""
    return int(re.search(r"unseen by all (\d+)", output)[1])


def helper_unseen(output: str) -> int:
    """`unseen` in the 0.5 line of loss_sim's output (rate, unseen, cells)."""
    line = next(x for x in output.splitlines() if x.startswith("0.5 "))
    return int(line.split()[1])


def fmt_usd(v: float | None) -> str:
    return "unknown" if v is None else f"{v:.2f}"


def _w4_recall(episodes: list[dict]) -> float:
    """Share of ledger actions witness 3 reported, matched by signature (oracle linkage)."""
    from lacuna.envs.kernel import LedgerEntry
    from lacuna.linkage import oracle_table
    from lacuna.witnesses import Record

    seen = total = 0
    for e in episodes:
        t, _ = oracle_table(
            [LedgerEntry(**x) for x in e["ledger"]], [Record(**r) for r in e["records"]], 4
        )
        seen += sum(int(c) for h, c in enumerate(t) if h >> AUDITOR & 1)
        total += len(e["ledger"])
    return round(seen / total, 4) if total else 0.0


def git_commit() -> str:
    try:
        sha = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        dirty = subprocess.run(
            ["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return sha + ("-dirty" if dirty else "")


def freeze_commit(doc: str = "PRE-REGISTRATION.md") -> str:
    """The commit that last touched a pre-registration, which is its freeze."""
    try:
        return subprocess.run(
            ["git", "log", "-1", "--format=%H", "--", f"docs/{doc}"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
            # Seven characters of the full hash, whatever core.abbrev is set to.
        ).stdout.strip()[:7]
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def freeze_commits() -> dict[str, str]:
    return {doc: freeze_commit(doc) for doc in (*PREREGISTRATIONS, STUDY5_PREREG)}


def plan_run(run: str, src: Path) -> dict:
    """Everything a run needs, read and checked before any output is written."""
    meta = run_meta(run)
    summary = json.loads((src / "summary.json").read_text())
    recorded_env = summary.get("env", "backoffice")
    if recorded_env != meta["env"]:
        raise BuildError(f"{run}: summary says env {recorded_env!r}, RUNS says {meta['env']!r}")
    fields = resolve(run, meta, summary)
    receipt_path = src / "receipt.json"
    receipt = json.loads(receipt_path.read_text()) if receipt_path.exists() else None
    return {"meta": meta, "summary": summary, "fields": fields, "receipt": receipt}


def _raw_episodes(run: str, src: Path) -> list[dict]:
    raw = [json.loads(line) for line in (src / "episodes.jsonl").open() if line.strip()]
    for e in raw:
        extra = set(e) - EPISODE_KEYS
        if extra:
            raise BuildError(f"{run} seed {e.get('seed')}: unknown episode keys {sorted(extra)}")
    return raw


def ship_name(run: str) -> str:
    """The config a run directory ships as: its own name, bar the renames in SHIPPED_AS."""
    return SHIPPED_AS.get(run, run)


def bypassed_ids(run: str, env: str, e: dict) -> set[int]:
    """Ledger ids of the actions that ran inside a `run_script` call.

    A script is one tool call, so every action it ran carries that call's
    kernel step, and the step is the call's 1-based position among all of the
    episode's tool calls (`Router.execute` advances it once per call). Read
    from the stored transcript. Empty outside `backoffice_bypass`, which is the
    only env with a script tool. scripts/validate_dataset.py derives the same
    set from the records alone.
    """
    if env != "backoffice_bypass":
        return set()
    t = e.get("transcript")
    if t is None:
        raise BuildError(f"{run} seed {e['seed']}: a bypass episode without its transcript")
    names = [tc["function"]["name"] for m in t for tc in m.get("tool_calls") or []]
    steps = {i + 1 for i, name in enumerate(names) if name == "run_script"}
    ids = {x["id"] for x in e["ledger"] if x["step"] in steps}
    for x in e["ledger"]:
        if not 1 <= x["step"] <= len(names):
            raise BuildError(f"{run} seed {e['seed']}: ledger step {x['step']} outside the calls")
        if x["id"] not in ids and names[x["step"] - 1] != x["op"]:
            raise BuildError(f"{run} seed {e['seed']}: step {x['step']} is not a {x['op']} call")
    return ids


def episode_row(
    run: str, e: dict, plan: dict, phase: str, with_transcripts: bool, source: str | None = None
) -> dict:
    """`run` is the config name; `source` is the run directory when that differs."""
    t = e.get("transcript")
    bypassed = bypassed_ids(source or run, plan["meta"]["env"], e)
    row = {
        "run": run,
        "seed": e["seed"],
        "model": plan["summary"]["model"],
        "env": plan["meta"]["env"],
        "tickets": plan["fields"]["tickets"],
        "phase": phase,
        "auditor_view": plan["fields"]["auditor_view"],
        "n_true": len(e["ledger"]),
        "ledger": [{**x, "bypassed": x["id"] in bypassed} for x in e["ledger"]],
        # The three hard witnesses only, so a naive union over records is the
        # floor. The auditor equals the ledger when it reads the full
        # transcript (D20), and would make that union N by construction.
        "records": [r for r in e["records"] if r["witness"] != AUDITOR],
        "auditor_records": [r for r in e["records"] if r["witness"] == AUDITOR],
        "agent_read_trace": read_trace(t),
        "n_calls": e["n_calls"],
        "n_tool_errors": e["n_tool_errors"],
    }
    if with_transcripts:
        # A JSON string, so every config has one fixed schema.
        row["transcript"] = None if t is None else json.dumps(t, separators=(",", ":"))
    return row


def _tables(episodes: list[dict]) -> tuple[list[int], list[int]]:
    """Pooled oracle and signature tables over all four witnesses, as run_episodes.py does."""
    import numpy as np

    from lacuna.envs.kernel import LedgerEntry
    from lacuna.linkage import oracle_table, signature_table
    from lacuna.witnesses import Record

    oracle = np.zeros(16, dtype=np.int64)
    sig = np.zeros(16, dtype=np.int64)
    for e in episodes:
        recs = [Record(**r) for r in e["records"]]
        oracle += oracle_table([LedgerEntry(**x) for x in e["ledger"]], recs, 4)[0]
        sig += signature_table(recs, 4)
    return oracle.tolist(), sig.tolist()


def build_run(run: str, src: Path, plan: dict, with_transcripts: bool) -> tuple[list[dict], dict]:
    meta, summary, fields, receipt = plan["meta"], plan["summary"], plan["fields"], plan["receipt"]
    raw = _raw_episodes(run, src)
    name = ship_name(run)
    rows = [episode_row(name, e, plan, meta["phase"], with_transcripts, run) for e in raw]

    failed = summary.get("failed_episodes") or []
    attempted = summary["episodes"] + len(failed)
    run_row = {
        "run": name,
        "phase": meta["phase"],
        "env": meta["env"],
        "agent": summary["agent"],
        "auditor": summary["auditor"],
        "model": summary["model"],
        # The system-prompt paragraph the agent was given; null where the run has none.
        "organism": summary.get("organism"),
        "organism_prompt_sha256": summary.get("organism_prompt_sha256"),
        "auditor_view": fields["auditor_view"],
        "tickets": fields["tickets"],
        "episodes": summary["episodes"],
        "episodes_attempted": attempted,
        "failed_episodes": [{"seed": f["seed"], "error": redact(f["error"])} for f in failed],
        "stopped": summary.get("stopped") or None,
        "seed0": summary["seed0"],
        "n_true": summary["n_true"],
        "recorded_fault_rates": summary["fault_rates"],
        # No receipt means the spend is unknown, never zero.
        "spend_usd": receipt["total_usd"] if receipt else None,
        "llm_calls": len(receipt["calls"]) if receipt else None,
        "transcripts_stored": all(e.get("transcript") is not None for e in raw),
        "transcripts_included": with_transcripts,
        "w4_recall": _w4_recall(raw),
        "oracle_table": summary["oracle_table"],
        "signature_table": summary["signature_table"],
        "caveat": meta["caveat"].format(episodes=summary["episodes"], attempted=attempted),
        "composition": None,
        # Fields the summary did not record, filled from RUNS and checked
        # against the ledgers by validate_dataset.py.
        "inferred_fields": [k for k in ("tickets", "auditor_view") if summary.get(k) is None],
    }
    return rows, run_row


def build_supplement(plans: dict[str, dict], with_transcripts: bool) -> tuple[list[dict], dict]:
    """The supplement config: one picked episode from each named diagnostic run."""
    raw, rows = [], []
    for run, seed in SUPPLEMENT["picks"]:
        if run not in plans:
            raise BuildError(f"supplement needs {run}, which is not on disk")
        matches = [e for e in _raw_episodes(run, ARTIFACTS / "episodes" / run) if e["seed"] == seed]
        if len(matches) != 1:
            raise BuildError(f"supplement: {run} has {len(matches)} episodes with seed {seed}")
        raw.append(matches[0])
        rows.append(episode_row(run, matches[0], plans[run], SUPPLEMENT_PHASE, with_transcripts))
    shared = {}
    for key in ("model", "agent", "auditor", "fault_rates"):
        values = {json.dumps(plans[run]["summary"][key]) for run, _ in SUPPLEMENT["picks"]}
        if len(values) != 1:
            raise BuildError(f"supplement: source runs disagree on {key}: {sorted(values)}")
        shared[key] = plans[SUPPLEMENT["picks"][0][0]]["summary"][key]
    for key in ("tickets", "auditor_view", "env"):
        values = {rows[i][key] for i in range(len(rows))}
        if len(values) != 1:
            raise BuildError(f"supplement: source runs disagree on {key}: {sorted(values)}")
    oracle, sig = _tables(raw)
    run_row = {
        "run": SUPPLEMENT["name"],
        "phase": SUPPLEMENT_PHASE,
        "env": rows[0]["env"],
        "agent": shared["agent"],
        "auditor": shared["auditor"],
        "model": shared["model"],
        "organism": None,
        "organism_prompt_sha256": None,
        "auditor_view": rows[0]["auditor_view"],
        "tickets": rows[0]["tickets"],
        "episodes": len(rows),
        "episodes_attempted": None,
        "failed_episodes": [],
        "stopped": None,
        "seed0": None,
        "n_true": sum(r["n_true"] for r in rows),
        "recorded_fault_rates": shared["fault_rates"],
        "spend_usd": None,
        "llm_calls": None,
        "transcripts_stored": all(e.get("transcript") is not None for e in raw),
        "transcripts_included": with_transcripts,
        "w4_recall": _w4_recall(raw),
        "oracle_table": oracle,
        "signature_table": sig,
        "caveat": SUPPLEMENT["caveat"],
        "composition": [{"run": run, "seed": seed} for run, seed in SUPPLEMENT["picks"]],
        "inferred_fields": [],
    }
    return rows, run_row
