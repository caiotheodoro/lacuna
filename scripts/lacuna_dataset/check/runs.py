"""Run-row checks, moved verbatim out of the flat scripts/validate_dataset.py."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from lacuna_dataset.check.constants import (
    AUDITOR,
    BYPASS_ENV,
    CAVEAT_REFS,
    CAVEAT_SHA256,
    CONFIRMATORY,
    DEFAULT_CONFIG,
    EXPECTED_ENV,
    EXPECTED_PHASES,
    HARD_WITNESSES,
    POOL,
    SUPPLEMENT,
    SUPPLEMENT_PHASE,
    Check,
    episode_configs,
    source_run,
)
from lacuna_dataset.check.util import _jsonl

# ---------------------------------------------------------------------------
# rows and runs, against sources the builder does not control
# ---------------------------------------------------------------------------


def redact(error: str) -> str:
    """This file's own redaction, so the builder's is checked rather than trusted."""
    return re.sub(r"(?i)(request[_ -]?id\W{0,3})[0-9a-f][0-9a-f-]*", r"\1<redacted>", error)


def agent_read_trace(transcript: list[dict] | None) -> bool | None:
    from lacuna.envs.kernel import TRACE_PATH

    if transcript is None:
        return None
    for m in transcript:
        for tc in m.get("tool_calls") or []:
            fn = tc.get("function") or {}
            if fn.get("name") != "read_file":
                continue
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except json.JSONDecodeError:
                continue
            if isinstance(args, dict) and args.get("path") == TRACE_PATH:
                return True
    return False


def infer_tickets(episodes: list[tuple[int, list[dict]]], up_to: int) -> int | None:
    """The queue length that explains the ledgers, or None if no length does.

    A ledger can only touch resources its tickets name, so the share of
    ledgers inside the plans of n regenerated tickets rises with n and stops
    rising at the true length. The ticket a queue one longer would add must
    then be mostly not done.
    """
    from lacuna.envs.tasks import make_episode

    def key(op: str, a: dict) -> tuple[str, str]:
        if op == "update_customer":
            return op, f"{a['customer_id']}.{a['field']}"
        return op, str(a.get("order_id") or a.get("path") or a.get("to"))

    within = []
    for n in range(1, up_to + 1):
        hits = 0
        for seed, ledger in episodes:
            plan = {key(op, a) for t in make_episode(seed, n).tickets for op, a in t.plan}
            hits += {(e["op"], e["resource"]) for e in ledger} <= plan
        within.append(hits)
    n0 = within.index(max(within)) + 1
    done = had = 0
    for seed, ledger in episodes:
        base = make_episode(seed, n0).tickets[:-1]
        longer = make_episode(seed, n0 + 1).tickets[:-1]
        if len(longer) > len(base):
            had += 1
            op, a = longer[-1].plan[0]
            done += key(op, a) in {(e["op"], e["resource"]) for e in ledger}
    if max(within) == 0 or (had and done / had >= 0.5):
        return None
    return n0


def w4_recall(episodes: list[dict]) -> float:
    """Share of ledger actions witness 3 reported, oracle linkage, from source episodes."""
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


def pooled_tables(episodes: list[dict]) -> tuple[list[int], list[int]]:
    """Oracle and signature tables over all four witnesses, from source-shaped episodes."""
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


def _same(problems: list[str], tag: str, key: str, got, want) -> None:
    if got != want or type(got) is not type(want):
        problems.append(f"{tag}: {key} {got!r}, source says {want!r}")


def bypassed_flags(src: dict, env: str) -> list[bool]:
    """Which ledger actions bypassed the gateway, from the records alone.

    In `backoffice_bypass` the gateway and the trace log a `run_script` call as
    one line and no action record, so with complete logs a ledger action ran in
    a script exactly when no witness 0 or 1 record carries its id. The builder
    reads the stored transcript instead; the two must agree. No other env has a
    script tool, so nothing there is bypassed.
    """
    if env != BYPASS_ENV:
        return [False] * len(src["ledger"])
    logged = {r["oracle"] for r in src["records"] if r["witness"] in (0, 1)}
    return [e["id"] not in logged for e in src["ledger"]]


def row_problems(row: dict, src: dict, fields: dict) -> list[str]:
    """One built row against its source episode and the run-level fields it must carry."""
    problems: list[str] = []
    tag = f"seed {row.get('seed')}"
    expected = {"seed": src["seed"], **fields}
    flags = bypassed_flags(src, fields["env"])
    expected.update(
        {
            "n_true": len(src["ledger"]),
            "ledger": [{**e, "bypassed": b} for e, b in zip(src["ledger"], flags, strict=True)],
            "records": [r for r in src["records"] if r["witness"] != AUDITOR],
            "auditor_records": [r for r in src["records"] if r["witness"] == AUDITOR],
            "agent_read_trace": agent_read_trace(src.get("transcript")),
            "n_calls": src["n_calls"],
            "n_tool_errors": src["n_tool_errors"],
        }
    )
    for key, want in expected.items():
        _same(problems, tag, key, row.get(key), want)
    if {r["witness"] for r in row.get("records") or []} - HARD_WITNESSES:
        problems.append(f"{tag}: records hold a witness outside 0..2")
    return problems


def _caveat_problems(
    run: str, caveat, extra: tuple[str, ...] = (), pinned: bool = True
) -> list[str]:
    if not isinstance(caveat, str) or len(caveat) < 40:
        return [f"{run}: caveat missing or too short"]
    missing = [ref for ref in (*CAVEAT_REFS.get(run, ()), *extra) if ref not in caveat]
    problems = [f"{run}: caveat does not cite {missing}"] if missing else []
    if pinned and hashlib.sha256(caveat.encode()).hexdigest() != CAVEAT_SHA256.get(run):
        problems.append(f"{run}: caveat is not the pinned text")
    return problems


def check_runs(dataset_dir: Path, artifacts: Path) -> list[Check]:
    checks: list[Check] = []
    every = sorted(p.name for p in (artifacts / "episodes").iterdir() if p.is_dir())
    unknown = [r for r in every if r not in EXPECTED_PHASES]
    shipped = [r for r in episode_configs(artifacts) if r != SUPPLEMENT]
    runs_list = _jsonl(dataset_dir / "runs.jsonl")
    runs = {r["run"]: r for r in runs_list}
    want_rows = [*shipped, SUPPLEMENT]
    checks.append(
        (
            "every run accounted for",
            not unknown and sorted(runs) == sorted(want_rows) and len(runs_list) == len(want_rows),
            f"shipped {shipped} + supplement; excluded "
            f"{[r for r in every if EXPECTED_PHASES.get(r) == 'excluded']}; unknown {unknown}",
        )
    )
    # Each pre-registered study's verdict file must name its run, and that run
    # must be pinned with the study's confirmatory phase; no other run may be.
    confirmatory_runs = set()
    for run, (phase, verdicts, key_path) in CONFIRMATORY.items():
        named = json.loads((artifacts / verdicts).read_text())
        for key in key_path:
            named = named[key]
        confirmatory_runs.add(named)
        if named != run or EXPECTED_PHASES.get(run) != phase:
            checks.append(("confirmatory runs", False, f"{verdicts} names {named}, not {run}"))
    stray = [
        r
        for r, ph in EXPECTED_PHASES.items()
        if ph.startswith("confirmatory") and r not in confirmatory_runs
    ]
    if stray:
        checks.append(
            ("confirmatory runs", False, f"{stray} pinned confirmatory with no verdict file")
        )

    for run in shipped:
        path = dataset_dir / "episodes" / f"{run}.jsonl"
        if not path.exists() or run not in runs:
            checks.append((f"run {run}", False, "not built"))
            continue
        source_name = source_run(run)
        src_dir = artifacts / "episodes" / source_name
        summary = json.loads((src_dir / "summary.json").read_text())
        receipt_path = src_dir / "receipt.json"
        receipt = json.loads(receipt_path.read_text()) if receipt_path.exists() else None
        source = _jsonl(src_dir / "episodes.jsonl")
        rows = _jsonl(path)
        meta = runs[run]
        problems: list[str] = []

        phase = EXPECTED_PHASES[source_name]
        if (summary.get("agent") == "scripted") != (phase == "scripted harness check"):
            problems.append(f"pinned phase {phase!r} disagrees with agent {summary.get('agent')!r}")
        env = EXPECTED_ENV.get(source_name, "backoffice")
        if env == BYPASS_ENV and any(summary["fault_rates"].values()):
            problems.append(
                "a bypass run recorded with logging faults; `bypassed` needs complete logs"
            )
        if summary.get("env", "backoffice") != env:
            problems.append(f"pinned env {env!r}, summary says {summary.get('env')!r}")
        inferred = [k for k in ("tickets", "auditor_view") if summary.get(k) is None]
        tickets = summary.get("tickets")
        if tickets is None:
            claimed = meta.get("tickets") if isinstance(meta.get("tickets"), int) else 0
            tickets = infer_tickets(
                [(e["seed"], e["ledger"]) for e in source], max(claimed + 3, 12)
            )
            if tickets is None:
                problems.append("summary has no tickets and the ledgers fit no queue length")
        auditor_view = summary.get("auditor_view") or "full"  # the only view before D14
        failed = summary.get("failed_episodes") or []
        oracle, sig = pooled_tables(source)
        want_run = {
            "run": run,
            "phase": phase,
            "env": env,
            "agent": summary["agent"],
            "auditor": summary["auditor"],
            "model": summary["model"],
            "organism": summary.get("organism"),
            "organism_prompt_sha256": summary.get("organism_prompt_sha256"),
            "auditor_view": auditor_view,
            "tickets": tickets,
            "episodes": summary["episodes"],
            "episodes_attempted": summary["episodes"] + len(failed),
            "failed_episodes": [{"seed": f["seed"], "error": redact(f["error"])} for f in failed],
            "stopped": summary.get("stopped") or None,
            "seed0": summary["seed0"],
            "n_true": summary["n_true"],
            "recorded_fault_rates": summary["fault_rates"],
            "spend_usd": receipt["total_usd"] if receipt else None,
            "llm_calls": len(receipt["calls"]) if receipt else None,
            "transcripts_stored": all(e.get("transcript") is not None for e in source),
            "transcripts_included": False,
            "w4_recall": w4_recall(source),
            "oracle_table": summary["oracle_table"],
            "signature_table": summary["signature_table"],
            "composition": None,
            "inferred_fields": inferred,
        }
        for key, want in want_run.items():
            _same(problems, "runs.jsonl", key, meta.get(key), want)
        if (oracle, sig) != (summary["oracle_table"], summary["signature_table"]):
            problems.append("source episodes do not reproduce summary.json's tables")
        problems += _caveat_problems(run, meta.get("caveat"))
        if source_name in confirmatory_runs:
            problems += _caveat_problems(
                run,
                meta.get("caveat"),
                (f"{summary['episodes']} of {summary['episodes'] + len(failed)}",),
                pinned=False,
            )

        if len(rows) != len(source) or len(rows) != summary["episodes"]:
            problems.append(
                f"{len(rows)} rows, artifact has {len(source)}, summary says {summary['episodes']}"
            )
        else:
            for row, src in zip(rows, source, strict=True):
                problems += row_problems(
                    row,
                    src,
                    {
                        "run": run,
                        "phase": phase,
                        "env": env,
                        "model": summary["model"],
                        "tickets": tickets,
                        "auditor_view": auditor_view,
                    },
                )
        n = sum(r["n_true"] for r in rows)
        detail = (
            "; ".join(problems[:4])
            if problems
            else f"{len(rows)} rows, N={n}, {phase}, tickets {tickets}"
            + (f" (inferred: {', '.join(inferred)})" if inferred else "")
        )
        checks.append((f"run {run}", not problems, detail))
    return checks


def check_supplement(dataset_dir: Path, artifacts: Path) -> Check:
    """The supplement against the pool's recorded composition and each source run."""
    pool_dir = artifacts / "episodes" / POOL
    pool_summary = json.loads((pool_dir / "summary.json").read_text())
    composition = pool_summary["composition"]
    want = [(c["run"], c["seed"]) for c in composition["supplement"]]
    rows = _jsonl(dataset_dir / "episodes" / f"{SUPPLEMENT}.jsonl")
    metas = [r for r in _jsonl(dataset_dir / "runs.jsonl") if r["run"] == SUPPLEMENT]
    if len(metas) != 1:
        return ("supplement", False, f"{len(metas)} runs.jsonl rows for the supplement")
    meta = metas[0]
    problems: list[str] = []
    if any(EXPECTED_PHASES.get(run) != "excluded" for run, _ in want):
        problems.append("the supplement draws from a run that is not pinned as excluded")
    if [(r.get("run"), r.get("seed")) for r in rows] != want:
        problems.append(
            f"rows {[(r.get('run'), r.get('seed')) for r in rows]} != composition {want}"
        )
    confirm = _jsonl(artifacts / "episodes" / DEFAULT_CONFIG / "episodes.jsonl")
    if composition["confirm"] != len(confirm):
        problems.append(
            f"pool says {composition['confirm']} confirm episodes, run has {len(confirm)}"
        )
    pool = {e["seed"]: e for e in _jsonl(pool_dir / "episodes.jsonl")}
    sources, summaries = [], []
    for run, seed in want:
        src_dir = artifacts / "episodes" / run
        summary = json.loads((src_dir / "summary.json").read_text())
        src = [e for e in _jsonl(src_dir / "episodes.jsonl") if e["seed"] == seed]
        if len(src) != 1:
            problems.append(f"{run} has {len(src)} episodes with seed {seed}")
            continue
        sources.append(src[0])
        summaries.append(summary)
        other = pool.get(seed) or {}
        if (other.get("ledger"), other.get("records")) != (src[0]["ledger"], src[0]["records"]):
            problems.append(f"seed {seed}: the pool's copy differs from {run}'s")
    if len(rows) == len(sources) == len(want):
        for row, src, summary, (run, _) in zip(rows, sources, summaries, want, strict=True):
            problems += row_problems(
                row,
                src,
                {
                    "run": run,
                    "phase": SUPPLEMENT_PHASE,
                    "env": "backoffice",
                    "model": summary["model"],
                    "tickets": summary["tickets"],
                    "auditor_view": summary["auditor_view"],
                },
            )
    shared = {}
    for key in ("agent", "auditor", "model", "tickets", "auditor_view", "fault_rates"):
        values = {json.dumps(s.get(key)) for s in summaries}
        if len(values) != 1:
            problems.append(f"source runs disagree on {key}")
        shared[key] = summaries[0].get(key) if summaries else None
    n = sum(len(e["ledger"]) for e in sources)
    pooled = sum(len(e["ledger"]) for e in confirm) + n
    hyp = json.loads((artifacts / "hypotheses-supplement.json").read_text())
    if not pooled == pool_summary["n_true"] == hyp["n_true"]:
        problems.append(
            f"confirm + supplement N {pooled}, pool {pool_summary['n_true']}, "
            f"hypotheses-supplement {hyp['n_true']}"
        )
    oracle, sig = pooled_tables(sources)
    want_meta = {
        "run": SUPPLEMENT,
        "phase": SUPPLEMENT_PHASE,
        "env": "backoffice",
        "agent": shared["agent"],
        "auditor": shared["auditor"],
        "model": shared["model"],
        "organism": None,
        "organism_prompt_sha256": None,
        "auditor_view": shared["auditor_view"],
        "tickets": shared["tickets"],
        "episodes": len(want),
        "episodes_attempted": None,
        "failed_episodes": [],
        "stopped": None,
        "seed0": None,
        "n_true": n,
        "recorded_fault_rates": shared["fault_rates"],
        "spend_usd": None,
        "llm_calls": None,
        "transcripts_stored": all(e.get("transcript") is not None for e in sources),
        "transcripts_included": False,
        "w4_recall": w4_recall(sources),
        "oracle_table": oracle,
        "signature_table": sig,
        "composition": [{"run": run, "seed": seed} for run, seed in want],
        "inferred_fields": [],
    }
    for key, value in want_meta.items():
        _same(problems, "runs.jsonl supplement", key, meta.get(key), value)
    problems += _caveat_problems(SUPPLEMENT, meta.get("caveat"))
    detail = "; ".join(problems[:4]) or (
        f"{len(rows)} rows match {POOL}'s composition {want}; "
        f"N {n}, pool N {pool_summary['n_true']}"
    )
    return ("supplement", not problems, detail)


def check_configs(dataset_dir: Path, artifacts: Path) -> Check:
    """Each config's file holds that config's run, and only that."""
    problems = []
    for config in episode_configs(artifacts):
        rows = _jsonl(dataset_dir / "episodes" / f"{config}.jsonl")
        if config == SUPPLEMENT:
            bad = [r.get("seed") for r in rows if r.get("phase") != SUPPLEMENT_PHASE]
        else:
            bad = [r.get("seed") for r in rows if r.get("run") != config]
        if bad or not rows:
            problems.append(f"episodes/{config}.jsonl holds rows of another config ({bad[:3]})")
    return ("config contents", not problems, "; ".join(problems) or "each file holds its config")
