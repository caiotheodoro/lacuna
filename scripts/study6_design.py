#!/usr/bin/env python3
"""What study 6's open choices cost, computed from what is already committed.

    PYTHONPATH=src uv run python scripts/study6_design.py
    PYTHONPATH=src uv run python scripts/study6_design.py --check

**Design arithmetic, not a result.** No run of study 6 exists (`docs/DESIGN-STUDY6.md`,
D115, D123). Nothing here reads a run of the rig, calls a model or draws a number that
is not a function of committed files. It writes `artifacts/study6/design.json`:

- `study5_sharing`: how many sessions two runs of one pool share under study 5's plan,
  recomputed from the plan and the committed pools alone. Over the runs
  `artifacts/study5/confirm.json` analysed for `s1` it must give the pairs and the mean
  `artifacts/study5/posthoc3.json` reports; `agrees_with_posthoc3` says whether it does.
- `bar`: for a number of runs, the fewest covered runs that put the Wilson lower end at
  the bar, and the exact binomial chance of that many at each true coverage, **if runs
  are independent**, which is what disjoint sessions are for. Beside it, the same count
  when the runs are worth n / d, for the d's `posthoc3.json` reports for study 5.
- `sessions_and_cost`: sessions to record for a plan and a size of run, at what study
  5's pools cost a session (`spent_usd` over `sessions_recorded`, at the price study 5
  assumed; the provider's real price is not known, D89).
- `independent_outages`: for the two schedules the driver already has in which each
  relay has its own outage (`relays`, and `s2`'s two relays), how often and for how long
  the two outages overlap, over the seeds a condition would use. An action is in no
  telemetry log only where they overlap, so this is how much of `r2` could exercise the
  estimator at all. The schedules are candidates; `r2` is not defined.

Each part is computed once and kept in `.study6-design-journal/` (outside `artifacts/`,
which the dataset builder reads) under the hash
of its inputs, written whole or not at all, so a run that is stopped is started again
with the same command and redoes only what is missing; a part whose inputs changed is
computed again. The file is written from the journal when every part is there, and is
the same bytes however many times the job was stopped. `--check` recomputes everything
with no journal and fails if the committed file differs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import statistics
import sys
from collections.abc import Callable
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import study5_lib as lib  # noqa: E402
import study5_runs as s5  # noqa: E402
import study6_runs as s6  # noqa: E402
from study5_posthoc import wilson_lower  # noqa: E402

from lacuna.rig.sessions import draw, load  # noqa: E402
from lacuna.rig.stress import CONDITIONS, plan  # noqa: E402

OUT = ROOT / "artifacts" / "study6" / "design.json"
JOURNAL = ROOT / ".study6-design-journal"
CONFIRM = ROOT / "artifacts" / "study5" / "confirm.json"
POSTHOC3 = ROOT / "artifacts" / "study5" / "posthoc3.json"
NOTE = (
    "Design arithmetic for a study that is not registered and has no run "
    "(docs/DESIGN-STUDY6.md, docs/DECISIONS.md D123). Every figure is a function of "
    "committed files; none is a measurement of study 6 and no verdict depends on one."
)
RUNS = (100, 150, 200, 277, 300, 400, 500, 600)
TRUE_COVERAGE = (0.90, 0.92, 0.93, 0.94, 0.95, 0.96, 0.97, 0.98)
SESSIONS_A_RUN = (8, 12, 24)
PLANS = {
    "r1 only": "r0=0,r2=0,r3=0",
    "placeholder counts": "",
    "300 in each": "r0=300,r2=300,r3=300",
}
OUTAGE_SEEDS = 300  # the seeds one condition of 300 runs would use, from its first


# Parts ------------------------------------------------------------------------------


def shared(run_names: set[str] | None = None, condition: str | None = None) -> dict:
    """Sessions shared by two runs of one pool, over study 5's plan or a part of it."""
    pools = {p: load(s5.pool_file(s5.POOLS_DIR, p).read_text()) for p in s5.POOLS}
    drawn: dict[str, list[frozenset[str]]] = {p: [] for p in s5.POOLS}
    for r in s5.runs():
        if condition is not None and r["condition"] != condition:
            continue
        if run_names is not None and r["run"] not in run_names:
            continue
        drawn[r["pool"]].append(
            frozenset(s.session for s in draw(pools[r["pool"]], s5.SESSIONS, r["seed"]))
        )
    counts = [len(a & b) for sets in drawn.values() for a, b in combinations(sets, 2)]
    replays: dict[tuple[str, str], int] = {}
    for pool, sets in drawn.items():
        for one in sets:
            for name in one:
                replays[(pool, name)] = replays.get((pool, name), 0) + 1
    return {
        "runs": sum(len(v) for v in drawn.values()),
        "pairs_of_one_pool": len(counts),
        "shared_sessions": {
            "mean": round(statistics.fmean(counts), 3),
            "least": min(counts),
            "most": max(counts),
        },
        "pairs_sharing_none": sum(c == 0 for c in counts),
        "runs_a_session_is_in": {
            "mean": round(statistics.fmean(replays.values()), 2),
            "most": max(replays.values()),
        },
    }


def study5_sharing() -> dict:
    confirm = json.loads(CONFIRM.read_text())
    ph3 = json.loads(POSTHOC3.read_text())["dependence_between_runs"]
    analysed = {
        r["run"]
        for r in confirm["runs"]
        if r["condition"] == ph3["condition"] and r["run"] not in confirm["runs_set_aside"]
    }
    mine = shared(analysed)
    return {
        "plan_s1": shared(condition="s1"),
        "analysed_s1": mine,
        "agrees_with_posthoc3": all(
            mine[k] == ph3[k] for k in ("runs", "pairs_of_one_pool", "shared_sessions")
        ),
        "study6_by_construction": {"shared_sessions": 0, "runs_a_session_is_in": 1},
    }


def min_covered(n: float, bar: float, total: int | None = None) -> int | None:
    """The fewest covered of `total` runs with the Wilson lower end at `bar`, the runs
    counted as `n` (n = total / d under a design effect d). None: not even all of them."""
    total = int(n) if total is None else total
    for k in range(total + 1):
        if wilson_lower(k / total, n) >= bar:
            return k
    return None


def tail(k: int, n: int, p: float) -> float:
    """P(X >= k) for X binomial(n, p), summed exactly."""
    return math.fsum(math.comb(n, j) * p**j * (1 - p) ** (n - j) for j in range(k, n + 1))


def bar() -> dict:
    floor = lib.COVERAGE_FLOOR
    ph3 = json.loads(POSTHOC3.read_text())["dependence_between_runs"]
    effects = {
        "1 (independent runs)": 1.0,
        "study 5, misses, estimate": ph3["by_outcome"]["miss"]["design_effect"],
        "study 5, the bound bears": ph3["design_effect_the_bound_bears"],
        "study 5, misses, upper limit": ph3["by_outcome"]["miss"]["design_effect_upper_95"],
    }
    rows = []
    for n in RUNS:
        k = min_covered(n, floor)
        assert k is not None and lib.wilson(k, n)[0] >= floor > lib.wilson(k - 1, n)[0]
        rows.append(
            {
                "runs": n,
                "min_covered": k,
                "min_coverage": round(k / n, 4),
                "may_miss": n - k,
                "chance_of_pass_if_independent": {
                    f"{p:.2f}": round(tail(k, n, p), 4) for p in TRUE_COVERAGE
                },
                "min_covered_at_design_effect": {
                    name: min_covered(n / d, floor, n) for name, d in effects.items()
                },
            }
        )
    return {"bar": floor, "design_effects": effects, "by_runs": rows}


def sessions_and_cost() -> dict:
    spent = recorded = 0.0
    for pool in s5.POOLS:
        meta = json.loads((s5.POOLS_DIR / pool / "pool.json").read_text())
        spent += meta["spent_usd"]
        recorded += meta["sessions_recorded"]
    rows = []
    for label, counts in PLANS.items():
        plan_runs = s6.runs(s6.parse_counts(counts))
        for per_run in SESSIONS_A_RUN:
            by_pool = s6.needs(plan_runs, per_run)
            rows.append(
                {
                    "plan": label,
                    "runs": len(plan_runs),
                    "sessions_a_run": per_run,
                    "sessions": sum(by_pool.values()),
                    "by_pool": by_pool,
                    "usd_at_study5_assumed_price": round(
                        sum(by_pool.values()) * spent / recorded, 2
                    ),
                }
            )
    return {
        "study5_pools": {"spent_usd": round(spent, 3), "sessions_recorded": int(recorded)},
        "usd_a_session": round(spent / recorded, 4),
        "caveat": "The price is the one study 5 assumed, not one the provider charged (D89). "
        "A session of a smaller run is the same session; what a smaller run changes is the run.",
        "rows": rows,
    }


def _outage(events: list, service: str) -> tuple[float, float]:
    kill = next(e.at_s for e in events if e.service == service and e.action == "kill")
    start = next(e.at_s for e in events if e.service == service and e.action == "start")
    return kill, start


def independent_outages() -> dict:
    out = {}
    for condition in ("relays", "s2", "s1"):
        seed0 = s5.CONDITIONS.get(condition, (0, 0))[1]
        overlaps = []
        for seed in range(seed0, seed0 + OUTAGE_SEEDS):
            events = plan(condition, seed)
            g, n = _outage(events, "otelcol-gw"), _outage(events, "otelcol-node")
            overlaps.append(round(max(0.0, min(g[1], n[1]) - max(g[0], n[0])), 3))
        cuts = statistics.quantiles(overlaps, n=20)
        out[condition] = {
            "items": [
                {k: v for k, v in item.items() if k != "one_of"}
                for item in CONDITIONS[condition]
                if "one_of" not in item
            ],
            "seeds": [seed0, seed0 + OUTAGE_SEEDS - 1],
            "draws_with_no_overlap": sum(o == 0 for o in overlaps),
            "draws_overlapping_under_15_s": sum(o < 15.0 for o in overlaps),
            "overlap_s": {
                "p05": round(cuts[0], 1),
                "median": round(statistics.median(overlaps), 1),
                "p95": round(cuts[-1], 1),
                "mean": round(statistics.fmean(overlaps), 1),
            },
        }
    return {
        "what": "Seconds both relays are down at once, by schedule and seed. `s1` kills both "
        "together and is the reference; its shortest outage is 15 s. `s2` also kills an "
        "originator, which is left out here. Only the schedule is read: what a run loses "
        "in an overlap is a measurement and is not here.",
        "by_schedule": out,
    }


PARTS: dict[str, tuple[Callable[[], dict], tuple[Path, ...]]] = {
    "study5_sharing": (
        study5_sharing,
        (CONFIRM, POSTHOC3, *(s5.pool_file(s5.POOLS_DIR, p) for p in s5.POOLS)),
    ),
    "bar": (bar, (POSTHOC3,)),
    "sessions_and_cost": (
        sessions_and_cost,
        tuple(s5.POOLS_DIR / p / "pool.json" for p in s5.POOLS),
    ),
    "independent_outages": (independent_outages, ()),
}
# Every part also depends on the code that computes it.
CODE = tuple(
    ROOT / f
    for f in (
        "scripts/study6_design.py", "scripts/study6_runs.py", "scripts/study5_runs.py",
        "scripts/study5_posthoc.py", "scripts/study5_lib.py",
        "src/lacuna/rig/sessions.py", "src/lacuna/rig/stress.py",
    )
)  # fmt: skip


# The journal ------------------------------------------------------------------------


def key(name: str, inputs: tuple[Path, ...]) -> str:
    """One hash over a part's name and every file it is a function of."""
    h = hashlib.sha256(name.encode())
    for f in (*inputs, *CODE):
        h.update(f.relative_to(ROOT).as_posix().encode() + b"\0" + f.read_bytes())
    return h.hexdigest()


def inputs_of() -> dict[str, str]:
    files = sorted({f for _, inputs in PARTS.values() for f in inputs} | set(CODE))
    return {
        f.relative_to(ROOT).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest() for f in files
    }


def write_whole(path: Path, text: str) -> None:
    """The file with all of `text`, or the file as it was: never a part of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    with tmp.open("w") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def part(name: str, journal: Path | None, say: Callable[[str], None] = print) -> dict:
    """A part's value: from the journal if it is there for these inputs, else computed."""
    fn, inputs = PARTS[name]
    if journal is None:
        return fn()
    kept = journal / f"{name}-{key(name, inputs)[:16]}.json"
    if kept.exists():
        try:
            value = json.loads(kept.read_text())
            say(f"{name}: kept")
            return value
        except json.JSONDecodeError:
            pass  # not something write_whole leaves; compute it again
    value = fn()
    write_whole(kept, json.dumps(value, indent=1) + "\n")
    say(f"{name}: computed")
    return value


def build(journal: Path | None, say: Callable[[str], None] = print) -> str:
    doc = {"note": NOTE, "inputs_sha256": inputs_of()}
    doc |= {name: part(name, journal, say) for name in PARTS}
    return json.dumps(doc, indent=1) + "\n"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--journal", type=Path, default=JOURNAL)
    p.add_argument(
        "--check",
        action="store_true",
        help="recompute with no journal; fail if --out differs; write nothing",
    )
    a = p.parse_args()
    if a.check:
        text = build(None)
        if not a.out.exists() or a.out.read_text() != text:
            sys.exit(f"{a.out} is not what the committed inputs give")
        print(f"{a.out} is what the committed inputs give")
        return
    write_whole(a.out, build(a.journal))
    print(f"wrote {a.out}")


if __name__ == "__main__":
    main()
