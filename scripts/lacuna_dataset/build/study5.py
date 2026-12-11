"""The study-5 config rows, moved verbatim out of the flat scripts/build_dataset.py."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

from lacuna_dataset.build.constants import STUDY5_CONFIG, STUDY5_PHASE, BuildError

# ---------------------------------------------------------------------------
# study 5: one row per planned rig run
# ---------------------------------------------------------------------------

STUDY5_PLAN = "study5/registered.json"
STUDY5_ANALYSIS = "study5/confirm.json"
STUDY5_FILE = f"{STUDY5_CONFIG}.jsonl"
# Why a run was set aside, as a fixed vocabulary. The analysis keeps each reason as a
# sentence with its measurement, and one sentence quotes the driver's error with a local
# path in it, so the sentences stay in the code repository and a row carries their kinds.
# A sentence that matches no kind, or two, stops the build: a new reason is named here,
# never dropped.
S5_SET_ASIDE = (
    ("late_call", r"^agent-[a-z] made a call [0-9.]+ s late \(limit [0-9.]+ s\)$"),
    ("originator_not_ready", r"^agent-[a-z] was ready [0-9.]+ s after the run's start$"),
    ("clock_offset", r"^the containers' clock is -?[0-9.]+ s from the driver's, "),
    ("driver_stopped", r"^the run driver stopped: "),
    (
        "no_access_line_delivered",
        r"^plane [a-z]: the log relay delivered no line of its access log$",
    ),
)
# The estimators, floors and baselines the analysis scores for every run, in its order.
S5_ESTIMATORS = (
    "strat_bic",
    "ll_bic",
    "ll_average",
    "ll_bic_boot",
    "ll_bic_hom",
    "chapman_te",
    "ll_sa_hom",
    "chapman_sa",
    "union_count",
    "union_bound",
    "trust_trace",
    "ll_sa_hom_sig",
    "seq_gap",
    "seq_gap_tail",
)
S5_PLANES = ("a", "b")
# The three logs of a plane. A capture table has eight cells; cell i counts the actions
# seen by exactly the logs whose bit is set in i: spans bit 0, access bit 1, env (the end
# state) bit 2. Cell 0, seen by none, cannot be observed and is always 0.
S5_LOGS = ("spans", "access", "env")
# What a run in the test has and a run set aside does not.
S5_MEASURED = (
    "actions",
    "actions_by_plane",
    "tables",
    "union_count",
    "share_in_no_log",
    "missed_share",
    "schedule",
    "span_relay_outage_s",
    "estimates",
)


def set_aside_kinds(why: list[str]) -> list[str]:
    """The kinds of reason a run was set aside for, each once, in the vocabulary's order."""
    if not why:
        raise BuildError("a run is set aside with no reason")
    found = set()
    for text in why:
        kinds = [kind for kind, pattern in S5_SET_ASIDE if re.search(pattern, text)]
        if len(kinds) != 1:
            # The sentence is not quoted: it may be the one that holds a path.
            raise BuildError(
                f"a set-aside reason has no kind in S5_SET_ASIDE, or several ({kinds}); name it"
            )
        found.add(kinds[0])
    return [kind for kind, _ in S5_SET_ASIDE if kind in found]


def finite_or_none(v) -> float | None:
    """A number of the analysis as a JSON number, or null where the analysis wrote "inf".

    JSON has no infinity and the dataset's loader takes none. The analysis writes an
    infinite point or upper end as the string "inf" (never a lower end, never minus
    infinity), and a column cannot hold numbers and strings, so a row holds null there.
    Null means nothing else inside an estimate: a run with no estimate has no `estimates`
    at all, and `bounded` is false exactly when the point or the upper end is null.
    """
    if isinstance(v, str) and v == "inf":
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise BuildError(f'neither a finite number nor "inf": {v!r}')
    return float(v)


def _s5_estimate(run: str, name: str, e: dict) -> dict:
    point, lo, hi = (finite_or_none(e[k]) for k in ("point", "lo", "hi"))
    nonconverged = bool(e["detail"].get("nonconverged"))
    if nonconverged and point is not None:
        raise BuildError(f"{run} {name}: a fit marked nonconverged has a point")
    if lo is None:
        raise BuildError(f"{run} {name}: an infinite lower end")
    if (e["error"] is None) != (point is None):
        raise BuildError(f"{run} {name}: error and point disagree on whether there is a point")
    if e["bounded"] is not (point is not None and hi is not None) or e["covers"] not in (
        True,
        False,
    ):
        raise BuildError(f"{run} {name}: bounded or covers is not what the ends say")
    return {
        "point": point,
        "lo": lo,
        "hi": hi,
        "covers": e["covers"],
        "bounded": e["bounded"],
        # Unrounded, which is what the registered sign test compares.
        "error": None if point is None else float(e["error"]),
        # A fit that gave no answer, which a null point alone would pass off as an
        # infinite estimate.
        "nonconverged": nonconverged,
    }


def study5_rows(artifacts: Path) -> list[dict]:
    """The config `s5-runs`: one row per planned run of study 5, in the plan's order.

    Built from the registered plan (condition, pool, seed, the hash of the sessions a run
    replays) and from the analysis (which runs were set aside and why; for every other run
    the true counts, the capture tables, the stress schedule and each estimate). The two
    must agree on every run, and a planned run is in the test or set aside, never both and
    never neither. A run set aside carries the kinds of its reasons and nothing measured:
    the analysis read nothing else from it.

    `tables` is per plane the eight capture-history counts in the cell order S5_LOGS
    gives. Infinite values are null (`finite_or_none`).
    """
    plan = json.loads((artifacts / STUDY5_PLAN).read_text())["runs"]
    analysis = json.loads((artifacts / STUDY5_ANALYSIS).read_text())
    scored = {r["run"]: r for r in analysis["runs"]}
    aside = {s["run"]: s for s in analysis["runs_set_aside"]}
    if len(scored) != len(analysis["runs"]) or len(aside) != len(analysis["runs_set_aside"]):
        raise BuildError("study 5's analysis names a run twice")
    both = sorted(scored.keys() & aside.keys())
    if both:
        raise BuildError(f"runs both in the test and set aside: {both[:3]}")
    stray = sorted((scored.keys() | aside.keys()) - plan.keys())
    if stray:
        raise BuildError(f"runs of the analysis that are not in the plan: {stray[:3]}")
    missing = sorted(plan.keys() - scored.keys() - aside.keys())
    if missing:
        raise BuildError(f"planned runs neither in the test nor set aside: {missing[:3]}")
    rows = []
    for run, planned in plan.items():
        row = {
            "run": run,
            "phase": STUDY5_PHASE,
            "condition": planned["condition"],
            "pool": planned["pool"],
            "seed": planned["seed"],
            "sessions_sha256": planned["sessions_sha256"],
            "in_test": run in scored,
        }
        if run in aside:
            entry = aside[run]
            if entry["condition"] != planned["condition"]:
                raise BuildError(f"{run}: the analysis and the plan disagree on its condition")
            row["set_aside_kind"] = entry["kind"]
            row["set_aside_reasons"] = set_aside_kinds(entry["why"])
            row.update(dict.fromkeys(S5_MEASURED))
            rows.append(row)
            continue
        r = scored[run]
        said = {
            "condition": r["condition"],
            "pool": r["pool"],
            "seed": r["stress_seed"],
            "sessions_sha256": r["sessions_sha256"],
        }
        for key, got in said.items():
            if got != planned[key]:
                raise BuildError(f"{run}: the analysis says {key} {got!r}, the plan another")
        if tuple(r["estimates"]) != S5_ESTIMATORS:
            raise BuildError(f"{run}: its estimators are not S5_ESTIMATORS")
        if tuple(sorted(r["tables"])) != S5_PLANES or any(
            len(r["tables"][p]) != 2 ** len(S5_LOGS) or r["tables"][p][0] != 0 for p in S5_PLANES
        ):
            raise BuildError(f"{run}: its tables are not eight cells per plane, the first empty")
        outage = r["span_relay_outage_s"]
        row.update(
            {
                "set_aside_kind": None,
                # Null, as the kind is: not set aside. An empty list would read as set
                # aside for no reason, and the loader takes a null list.
                "set_aside_reasons": None,
                "actions": r["actions"],
                "actions_by_plane": {p: r["actions_by_plane"][p] for p in S5_PLANES},
                "tables": {p: list(r["tables"][p]) for p in S5_PLANES},
                "union_count": r["union_count"],
                "share_in_no_log": float(r["union_missed_share"]),
                "missed_share": {
                    p: {log: float(r["missed_share"][p][log]) for log in S5_LOGS} for p in S5_PLANES
                },
                "schedule": [
                    {"at_s": float(s["at_s"]), "action": s["action"], "service": s["service"]}
                    for s in r["schedule"]
                ],
                "span_relay_outage_s": None if outage is None else float(outage),
                "estimates": {
                    name: _s5_estimate(run, name, r["estimates"][name]) for name in S5_ESTIMATORS
                },
            }
        )
        rows.append(row)
    return rows


def _dump_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows))
