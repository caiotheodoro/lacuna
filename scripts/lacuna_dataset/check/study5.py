"""Study-5 checks, moved verbatim out of the flat scripts/validate_dataset.py."""

from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
from pathlib import Path

from lacuna_dataset.check.constants import (
    DOCS,
    ROOT,
    S5_BASELINES,
    S5_CONDITION,
    S5_CONDITIONS,
    S5_CONTROL,
    S5_COVERAGE_FLOOR,
    S5_ESTIMATORS,
    S5_FLOORS,
    S5_LOGS,
    S5_MEASURED,
    S5_PLANES,
    S5_PRIMARY,
    S5_SET_ASIDE_KINDS,
    S5_SET_ASIDE_MARKS,
    S5_UNBOUNDED_MAX,
    S5_WIN_RATE_FLOOR,
    S5_WITHOUT_ENV,
    STUDY5_ANALYSIS,
    STUDY5_CONFIG,
    STUDY5_FILE,
    STUDY5_FREEZE,
    STUDY5_MODELS,
    STUDY5_PHASE,
    STUDY5_PLAN,
    STUDY5_POSTHOC,
    STUDY5_PREREG,
    STUDY5_PREREG_SHA256,
    STUDY5_PREREG_TAG,
    STUDY5_RELEASE,
    STUDY5_SEAL,
    STUDY5_VERDICTS,
    Check,
)
from lacuna_dataset.check.util import _git, _jsonl, _sha, last_commit

# ---------------------------------------------------------------------------
# study 5
# ---------------------------------------------------------------------------

# The registered z of a 95% interval (`Z` in scripts/study5_lib.py), written here.
_Z95 = 1.959963984540054


def wilson(k: int, n: int) -> tuple[float, float]:
    """Wilson 95% score interval for k of n, this file's own."""
    if n == 0:
        return 0.0, 1.0
    z2 = _Z95 * _Z95
    centre = (k / n + z2 / (2 * n)) / (1 + z2 / n)
    half = _Z95 * math.sqrt((k / n) * (1 - k / n) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def exact_lower(k: int, n: int, alpha: float = 0.025) -> float:
    """Clopper-Pearson one-sided lower bound on a share: the p with P(X >= k | n, p) = alpha."""
    if k == 0:
        return 0.0

    def upper_tail(p: float) -> float:
        return sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k, n + 1))

    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if upper_tail(mid) < alpha else (lo, mid)
    return (lo + hi) / 2


def set_aside_kinds(why: list[str]) -> list[str]:
    """The kinds of the analysis's set-aside sentences: one kind per sentence, each kind once."""
    found = set()
    for text in why:
        kinds = [kind for kind, mark in S5_SET_ASIDE_MARKS.items() if mark in text]
        if len(kinds) != 1:
            raise ValueError(f"a set-aside reason is of {len(kinds)} kinds, not one")
        found.add(kinds[0])
    if not found:
        raise ValueError("a run set aside with no reason")
    return [kind for kind in S5_SET_ASIDE_KINDS if kind in found]


def finite_or_none(v) -> float | None:
    """The analysis's "inf" is null in a row; every other value is a finite JSON number."""
    if v == "inf" and type(v) is str:
        return None
    if type(v) not in (int, float) or not math.isfinite(v):
        raise ValueError(f'neither a finite number nor "inf": {v!r}')
    return float(v)


def study5_expected_rows(artifacts: Path) -> list[dict]:
    """What s5-runs.jsonl must hold: this file's own reading of the plan and the analysis.

    One row per run of the registered plan, in its order. The plan gives condition, pool,
    seed and the hash of the sessions replayed; the analysis gives which runs were set aside
    (their reasons reduced to kinds) and, for every other run, what it scored.
    """
    plan = json.loads((artifacts / STUDY5_PLAN).read_text())["runs"]
    analysis = json.loads((artifacts / STUDY5_ANALYSIS).read_text())
    scored = {r["run"]: r for r in analysis["runs"]}
    aside = {s["run"]: s for s in analysis["runs_set_aside"]}
    if set(scored) & set(aside) or set(scored) | set(aside) != set(plan):
        raise ValueError("the analysis does not place every planned run exactly once")
    # The analysis read each run's own manifest; it must be the run the plan registered.
    for run, r in scored.items():
        said = (r["condition"], r["pool"], r["stress_seed"], r["sessions_sha256"])
        want = tuple(plan[run][k] for k in ("condition", "pool", "seed", "sessions_sha256"))
        if said != want:
            raise ValueError(f"{run}: the analysis is of another run than the plan registered")
    for run, s in aside.items():
        if s["condition"] != plan[run]["condition"]:
            raise ValueError(f"{run}: set aside under another condition than the plan's")
    rows = []
    for run, planned in plan.items():
        head = {
            "run": run,
            "phase": STUDY5_PHASE,
            **{k: planned[k] for k in ("condition", "pool", "seed", "sessions_sha256")},
        }
        if run in aside:
            kinds = set_aside_kinds(aside[run]["why"])
            rows.append(
                {
                    **head,
                    "in_test": False,
                    "set_aside_kind": aside[run]["kind"],
                    "set_aside_reasons": kinds,
                    **{key: None for key in S5_MEASURED},
                }
            )
            continue
        r = scored[run]
        estimates = {}
        for name in S5_ESTIMATORS:
            e = r["estimates"][name]
            point = finite_or_none(e["point"])
            estimates[name] = {
                "point": point,
                "lo": finite_or_none(e["lo"]),
                "hi": finite_or_none(e["hi"]),
                "covers": e["covers"],
                "bounded": e["bounded"],
                "error": None if point is None else float(e["error"]),
                "nonconverged": bool(e["detail"].get("nonconverged")),
            }
        outage = r["span_relay_outage_s"]
        rows.append(
            {
                **head,
                "in_test": True,
                "set_aside_kind": None,
                "set_aside_reasons": None,
                "actions": r["actions"],
                "actions_by_plane": {p: r["actions_by_plane"][p] for p in S5_PLANES},
                "tables": {p: r["tables"][p] for p in S5_PLANES},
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
                "estimates": estimates,
            }
        )
    return rows


def _wilson_lower(share: float, n: float) -> float:
    """The Wilson lower end of a share over `n` runs, where `n` need not be whole."""
    z2 = _Z95 * _Z95
    spread = _Z95 * math.sqrt(share * (1 - share) / n + z2 / (4 * n * n))
    return (share + z2 / (2 * n) - spread) / (1 + z2 / n)


def largest_design_effect(covered: int, runs: int) -> float | None:
    """D98's figure, recomputed: the largest design effect d, in steps of 0.01 from 1, at
    which the Wilson lower end of covered/runs over runs/d is still at the registered bar."""
    largest, d = None, 1.0
    while d <= runs and _wilson_lower(covered / runs, runs / d) >= S5_COVERAGE_FLOOR:
        largest = round(d, 2)
        d += 0.01
    return largest


def exact_upper(k: int, n: int, alpha: float = 0.025) -> float:
    return 1.0 - exact_lower(n - k, n, alpha)


def _s5_row_problems(row: dict) -> list[str]:
    """What must hold inside one shipped row, whatever the artifacts say."""
    run = row.get("run")
    reasons = row.get("set_aside_reasons")
    if reasons is not None and (
        not isinstance(reasons, list) or not set(map(str, reasons)) <= set(S5_SET_ASIDE_KINDS)
    ):
        return [f"{run}: a set-aside reason outside the vocabulary"]
    if row.get("phase") != STUDY5_PHASE or row.get("condition") not in S5_CONDITIONS:
        return [f"{run}: not a study-5 phase and condition"]
    if not row.get("in_test"):
        measured = [k for k in S5_MEASURED if row.get(k) is not None]
        if measured or not reasons or len(set(reasons)) != len(reasons):
            return [f"{run}: set aside, yet it carries {measured} or no kind of reason"]
        return []
    if reasons is not None or row.get("set_aside_kind") is not None:
        return [f"{run}: in the test, yet it has a reason to be set aside"]
    problems = []
    tables, by_plane = row["tables"], row["actions_by_plane"]
    if any(len(tables[p]) != 2 ** len(S5_LOGS) or tables[p][0] != 0 for p in S5_PLANES):
        problems.append(f"{run}: a table is not eight cells with the first empty")
    elif (
        sum(sum(tables[p]) for p in S5_PLANES) != row["union_count"]
        or sum(by_plane.values()) != row["actions"]
        or round(1 - row["union_count"] / row["actions"], 6) != row["share_in_no_log"]
    ):
        problems.append(f"{run}: tables, union, actions and the share in no log disagree")
    else:
        # The cell order: bit 0 spans, bit 1 access, bit 2 the end state. The analysis
        # computed each log's missed share another way, from the records themselves.
        for p in S5_PLANES:
            for bit, log in enumerate(S5_LOGS):
                seen = sum(n for i, n in enumerate(tables[p]) if i >> bit & 1)
                if round(1 - seen / by_plane[p], 4) != row["missed_share"][p][log]:
                    problems.append(f"{run}: plane {p}'s table is not in the documented order")
    for name, e in row["estimates"].items():
        if e["bounded"] is not (e["point"] is not None and e["hi"] is not None):
            problems.append(f"{run} {name}: bounded is not what its null ends say")
        if (e["error"] is None) != (e["point"] is None):
            problems.append(f"{run} {name}: error and point disagree on a missing point")
        if e["nonconverged"] and e["point"] is not None:
            problems.append(f"{run} {name}: a fit marked nonconverged has a point")
    return problems[:2]


def check_study5_rows(dataset_dir: Path, artifacts: Path) -> Check:
    """s5-runs.jsonl against this file's own reading of the registered plan and the analysis."""
    name = "s5-runs rows"
    path = dataset_dir / STUDY5_FILE
    if not path.exists():
        return (name, False, f"{STUDY5_FILE} is not built")
    rows = _jsonl(path)
    want = study5_expected_rows(artifacts)
    problems: list[str] = []
    if [r.get("run") for r in rows] != [r["run"] for r in want]:
        problems.append(
            f"{len(rows)} rows; the plan has {len(want)} runs, and these are not they, in order"
        )
    else:
        for row, expected in zip(rows, want, strict=True):
            if list(row) != list(expected):
                problems.append(f"{row['run']}: fields {list(row)} are not the pinned ones")
                continue
            for key, value in expected.items():
                if row[key] != value or type(row[key]) is not type(value):
                    # The value is not printed: a reason's sentence may hold a path.
                    problems.append(f"{row['run']}: {key} is not what the plan and analysis give")
    for row in rows:
        try:
            problems += _s5_row_problems(row)
        except (KeyError, TypeError, AttributeError, ZeroDivisionError):
            problems.append(f"{row.get('run')}: not shaped as a row of {STUDY5_CONFIG}")
    aside = sum(not r.get("in_test") for r in rows)
    return (
        name,
        not problems,
        "; ".join(problems[:4])
        or f"{len(rows)} rows equal the plan and the analysis, in the plan's order; {aside} set "
        "aside carry kinds of reason and nothing measured; every table is in the documented "
        "cell order",
    )


def _s5_coverage(records: list[dict], name: str) -> dict:
    """The registered coverage summary of one estimator, from shipped rows."""
    n = len(records)
    est = [r["estimates"][name] for r in records]
    k = sum(e["covers"] for e in est)
    unbounded = sum(not e["bounded"] for e in est)
    lo, hi = wilson(k, n)
    signed = [
        e["point"] - r["actions"]
        for e, r in zip(est, records, strict=True)
        if e["point"] is not None
    ]
    return {
        "runs": n,
        "covered": k,
        "coverage": round(k / n, 4),
        "wilson_lo": round(lo, 4),
        "wilson_hi": round(hi, 4),
        "unbounded": unbounded,
        "unbounded_rate": round(unbounded / n, 4),
        "bounded": n - unbounded,
        "covered_bounded": sum(e["covers"] and e["bounded"] for e in est),
        "runs_with_a_point": len(signed),
    }


def _s5_abs_error(row: dict, name: str) -> float:
    e = row["estimates"][name]
    return math.inf if not e["bounded"] or e["error"] is None else abs(e["error"])


def _s5_paired(records: list[dict], name: str, baseline: str) -> dict:
    """The registered sign test: strictly closer on the unrounded errors; a tie is a loss."""
    n = len(records)
    wins = sum(_s5_abs_error(r, name) < _s5_abs_error(r, baseline) for r in records)
    ties = sum(_s5_abs_error(r, name) == _s5_abs_error(r, baseline) for r in records)
    lower = exact_lower(wins, n)
    return {
        "runs": n,
        "wins": wins,
        "ties": ties,
        "win_rate": round(wins / n, 4),
        "lower_97_5": round(lower, 4),
        "passes": lower > S5_WIN_RATE_FLOOR,
    }


def _s5_verdict(records: list[dict], name: str, planned: int, min_runs: int) -> dict:
    """P1 and P2 for one estimator by the registered rules, from shipped rows."""
    n = len(records)
    shares = [r["share_in_no_log"] for r in records]
    cov = _s5_coverage(records, name)
    pairs = {b: _s5_paired(records, name, b) for b in S5_BASELINES}
    lo, hi = wilson(cov["covered"], n)
    clauses = {
        "coverage": "pass"
        if lo >= S5_COVERAGE_FLOOR
        else "missed"
        if hi < S5_COVERAGE_FLOOR
        else "not shown",
        "unbounded": "pass"
        if cov["unbounded"] / n < S5_UNBOUNDED_MAX
        else "missed"
        if exact_lower(cov["unbounded"], n) >= S5_UNBOUNDED_MAX
        else "not shown",
    }
    against = {
        b: "pass"
        if p["passes"]
        else "missed"
        if exact_upper(p["wins"], n) < S5_WIN_RATE_FLOOR
        else "not shown"
        for b, p in pairs.items()
    }
    return {
        "primary": name,
        "gates": {
            "runs_made": planned,
            "runs_passing_integrity": n,
            "underpowered": n < min_runs,
            "mean_union_missed_share": round(math.fsum(shares) / n, 4),
            "runs_with_nothing_in_no_log": sum(s == 0 for s in shares),
            "mean_telemetry_missed_share": {
                log: round(
                    math.fsum(r["missed_share"][p][log] for r in records for p in S5_PLANES)
                    / (n * len(S5_PLANES)),
                    4,
                )
                for log in S5_LOGS[:2]
            },
        },
        "coverage": cov,
        "paired": pairs,
        "P1": "pass" if set(clauses.values()) == {"pass"} else "fail",
        "P2": "pass" if set(against.values()) == {"pass"} else "fail",
        "P1_clauses": clauses,
        "P2_against": against,
    }


def _subset_differs(got, want) -> list[str]:
    """Paths at which `got`, a nested dict of recomputed figures, is not what `want` holds."""
    if isinstance(got, dict):
        if not isinstance(want, dict):
            return [""]
        return [f".{k}{path}" for k, v in got.items() for path in _subset_differs(v, want.get(k))]
    return [] if got == want and type(got) is type(want) else [f": {got!r}, not {want!r}"]


def _committed_sha(path: str) -> str:
    try:
        text = subprocess.run(
            ["git", "show", f"HEAD:{path}"], cwd=ROOT, capture_output=True, check=True
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return ""
    return hashlib.sha256(text).hexdigest()


def study5_problems(dataset_dir: Path, artifacts: Path) -> list[str]:
    """Everything that ties study 5's shipped rows, verdicts, plan and seal to each other.

    Every count the card quotes is recomputed here from the shipped rows by the registered
    rules (coverage and its Wilson interval, the unbounded share, the sign tests and their
    exact bounds, the gates, the control, the floors) and must equal the shipped verdict file,
    so a row or a verdict that drifts fails. The verdict file must be about the analysis the
    rows were built from, the plan must be the one registered at the freeze commit and name
    the pools on disk, and the seal must hold one hash per planned run. The registration,
    which is not shipped, is held to its pinned text, freeze commit and tag in the repository.
    """
    res = dataset_dir / "results"
    v = json.loads((res / STUDY5_VERDICTS).read_text())
    plan = json.loads((res / STUDY5_PLAN).read_text())
    seal = json.loads((res / STUDY5_SEAL).read_text())
    post = json.loads((res / STUDY5_POSTHOC).read_text())
    rows = _jsonl(dataset_dir / STUDY5_FILE)
    problems: list[str] = []
    by = {c: [r for r in rows if r.get("condition") == c] for c in S5_CONDITIONS}
    left = {c: [r for r in by[c] if r.get("in_test")] for c in S5_CONDITIONS}
    mine, quiet = left[S5_CONDITION], left[S5_CONTROL]
    planned = len(by[S5_CONDITION])

    # The verdicts, recomputed from the rows.
    if (v["condition"], v["control"]["condition"]) != (S5_CONDITION, S5_CONTROL):
        problems.append("the verdicts are not on the registered condition and control")
    above = {
        c: sum(r["estimates"][S5_PRIMARY]["lo"] > r["actions"] for r in left[c])
        for c in (S5_CONDITION, S5_CONTROL)
    }
    lo, hi = wilson(sum(r["estimates"][S5_PRIMARY]["covers"] for r in mine), planned)
    recomputed = {
        "primary": _s5_verdict(mine, S5_PRIMARY, planned, v["min_runs"]),
        "Q3_without_env": _s5_verdict(mine, S5_WITHOUT_ENV, planned, v["min_runs"]),
        "floors": {name: _s5_coverage(mine, name) for name in S5_FLOORS},
        "false_alarms": {"runs": len(mine), "interval_above_truth": above[S5_CONDITION]},
        "P1_not_in_test_as_uncovered": {
            "planned": planned,
            "not_in_test": planned - len(mine),
            "runs": planned,
            "covered": sum(r["estimates"][S5_PRIMARY]["covers"] for r in mine),
            "wilson": [round(lo, 4), round(hi, 4)],
        },
        "control": {
            "coverage": _s5_coverage(quiet, S5_PRIMARY),
            "false_alarms": {"runs": len(quiet), "interval_above_truth": above[S5_CONTROL]},
        },
        "runs_set_aside": sum(not r.get("in_test") for r in rows),
        "runs_set_aside_by": {
            c: {"integrity": len(by[c]) - len(left[c])}
            for c in S5_CONDITIONS
            if len(by[c]) != len(left[c])
        },
    }
    problems += [
        f"the rows give another figure than the verdicts at {path}"
        for path in _subset_differs(recomputed, v)
    ]
    if set(v["runs_set_aside_by"]) != set(recomputed["runs_set_aside_by"]) or any(
        r.get("set_aside_kind") != "integrity" for r in rows if not r.get("in_test")
    ):
        problems.append("the runs set aside are not, condition by condition, the verdicts'")
    not_covered = sorted(
        (r["run"], r["actions"], r["estimates"][S5_PRIMARY]["lo"], r["estimates"][S5_PRIMARY]["hi"])
        for r in mine
        if not r["estimates"][S5_PRIMARY]["covers"]
    )
    listed = sorted(
        (x["run"], x["actions"], x["lo"], x["hi"])
        for x in v["exploratory"]["not_covered"][S5_PRIMARY]
    )
    if not_covered != listed:
        problems.append("the runs the verdicts list as not covered are not the rows'")

    # The verdicts are about the analysis the rows were built from; the plan is the registered
    # one; the seal covers every planned run.
    if v["analysis"] != {"path": "confirm.json", "sha256": _sha(artifacts / STUDY5_ANALYSIS)}:
        problems.append("the verdicts' sha256 of the analysis is not the file's")
    analysis = json.loads((artifacts / STUDY5_ANALYSIS).read_text())
    if (
        analysis["planned_runs"] != len(rows)
        or analysis["planned_by_condition"] != {c: len(by[c]) for c in S5_CONDITIONS}
        or analysis["planned_not_read"]
        or analysis["summarised_at"]["dirty"] is not False
        or (v["registered"], analysis["registered"]) != ("registered.json", "registered.json")
    ):
        problems.append("the analysis did not read every planned run of the registered plan")
    if not plan["commit"].startswith(STUDY5_FREEZE):
        problems.append(f"the plan was registered at {plan['commit'][:7]}, not the freeze")
    if [r.get("run") for r in rows] != list(plan["runs"]) or any(
        tuple(r[k] for k in ("condition", "pool", "seed", "sessions_sha256"))
        != tuple(
            plan["runs"][r["run"]][k] for k in ("condition", "pool", "seed", "sessions_sha256")
        )
        for r in rows
        if r.get("run") in plan["runs"]
    ):
        problems.append("the rows are not the shipped plan's runs, in its order")
    models = set()
    for pool, sha in plan["pools"].items():
        folder = artifacts / "study5" / "pools" / pool
        if _sha(folder / "sessions.json") != sha:
            problems.append(f"the plan's hash of pool {pool} is not its sessions file's")
        models |= set(json.loads((folder / "pool.json").read_text())["models"].values())
    if models != set(STUDY5_MODELS) or set(plan["pools"]) != {r["pool"] for r in rows}:
        problems.append(f"the pools were recorded from {sorted(models)}, or the rows name others")
    if set(seal["runs"]) != set(plan["runs"]) or seal["planned_and_not_made"]:
        problems.append("the seal does not hold one hash for each planned run")
    # The raw runs are not in the repository, so the only other copy of a run's hash is the
    # repository's seal: value for value, and each a sha256.
    if seal["runs"] != json.loads((artifacts / STUDY5_SEAL).read_text())["runs"] or not all(
        isinstance(h, str) and re.fullmatch(r"[0-9a-f]{64}", h) for h in seal["runs"].values()
    ):
        problems.append("the seal's hashes are not the repository's, run for run")

    # D98's post hoc file is about the registered figure, and its baseline is the rows'.
    dep, gap = post["dependence_between_runs"], post["gap_baseline_that_reads_the_end_state"]
    cov = recomputed["primary"]["coverage"]
    if (dep["covered"], dep["runs"], dep["bar"]) != (
        cov["covered"],
        cov["runs"],
        S5_COVERAGE_FLOOR,
    ):
        problems.append("posthoc.json is not about the registered P1 figure")
    # As scripts/study5_posthoc.py has it: the rounded figures of the analysis, the baseline
    # being the larger of the two counts.
    wins = sum(
        (round(abs(e["error"]), 3) if e["bounded"] else math.inf)
        < abs(max(r["estimates"]["seq_gap_tail"]["point"], r["union_count"]) - r["actions"])
        for r in mine
        for e in [r["estimates"][S5_PRIMARY]]
    )
    if (gap["wins"], gap["runs"]) != (wins, len(mine)):
        problems.append("posthoc.json's baseline wins are not the rows'")
    if dep["largest_design_effect_at_or_above_the_bar"] != largest_design_effect(
        cov["covered"], cov["runs"]
    ) or any(
        d["wilson_lo"]
        != round(_wilson_lower(cov["covered"] / cov["runs"], cov["runs"] / d["design_effect"]), 4)
        for d in dep["by_design_effect"]
    ):
        problems.append("posthoc.json's design effect is not what the rows give")

    # The registration stays in the repository: pinned text, freeze commit and tag.
    registration = DOCS / STUDY5_PREREG
    text = " ".join(registration.read_text().split())
    if (
        _sha(registration) != STUDY5_PREREG_SHA256
        or _committed_sha(f"docs/{STUDY5_PREREG}") != STUDY5_PREREG_SHA256
    ):
        problems.append(f"docs/{STUDY5_PREREG} is not the pinned text, on disk or at HEAD")
    last = last_commit(f"docs/{STUDY5_PREREG}")
    tagged = _git("rev-parse", f"{STUDY5_PREREG_TAG}^{{commit}}").strip()
    if not (last.startswith(STUDY5_FREEZE) and tagged.startswith(STUDY5_FREEZE)):
        problems.append(
            f"{STUDY5_PREREG} was last touched at {last[:7] or 'nothing'} and tag "
            f"{STUDY5_PREREG_TAG} is at {tagged[:7] or 'nothing'}, not both at {STUDY5_FREEZE}"
        )
    if f"is at or above {S5_COVERAGE_FLOOR:.2f}" not in text:
        problems.append("the registration does not state the pinned coverage bar")
    if not _git("rev-parse", "--verify", "--quiet", f"refs/tags/{STUDY5_RELEASE}").strip():
        problems.append(f"no tag {STUDY5_RELEASE} for the release the card says holds the raw runs")
    if (dataset_dir / "docs" / STUDY5_PREREG).exists():
        problems.append(f"docs/{STUDY5_PREREG} is in the dataset; the privacy gate refuses it")
    return problems


def check_study5(dataset_dir: Path, artifacts: Path) -> Check:
    """Study 5 (D89-D93): rows, verdicts, plan, seal and registration tied together."""
    problems = study5_problems(dataset_dir, artifacts)
    v = json.loads((dataset_dir / "results" / STUDY5_VERDICTS).read_text())
    cov, aside = v["primary"]["coverage"], v["P1_not_in_test_as_uncovered"]
    return (
        "study 5",
        not problems,
        "; ".join(problems[:4])
        or f"{aside['planned']} planned {S5_CONDITION} runs, {cov['runs']} in the test, "
        f"{cov['covered']} covered by {S5_PRIMARY}, {aside['not_in_test']} set aside: the rows "
        f"reproduce every verdict count; plan at {STUDY5_FREEZE}, tag {STUDY5_PREREG_TAG}, seal "
        f"of {len(json.loads((dataset_dir / 'results' / STUDY5_SEAL).read_text())['runs'])} runs",
    )
