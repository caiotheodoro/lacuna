#!/usr/bin/env python3
"""Why study 5's dispersion is above 1 in every scored run while its two lists look independent.

Post hoc; D223. Not registered, no criterion, written knowing every result, and no verdict
depends on it. Nothing registered, sealed or frozen is edited: `artifacts/study5/confirm.json`
and the pools under `artifacts/study5/pools/` are read, and the output is
`artifacts/robustness/study5-dispersion-law.json`, outside `artifacts/study5/` (D131).

The question. `docs/TWO-LIST-BLOCKS-MNAR.md` (D209) ends its first part with a line it
marks "not explained": the dispersion the registered estimator scales its cutoff by is
above 1 in every scored run of the primary condition, while the statistic between the two
lists (the count in both lists less what independence gives it, over its hypergeometric
standard deviation) has a mean square near 1 over the same runs. This script says why, from
the plan of each run, and says what it cannot say.

What it rests on. A run replays 24 recorded sessions drawn by the run's seed
(`lacuna.rig.sessions.draw`), each session started after a delay fixed by its name
(`session_delay`), each call due at a recorded offset. So the plan of a run (every action,
its session, its plane, when it is due, what it writes) is a function of the pool and the
seed, both in the tree. The end state is the kernel's diff of the session's world, which is
a function of the calls and their order. `plan` builds both, and `validation` holds them to
the sealed record: the count of actions and the count the end state shows, per kind of
action, in every scored run of every condition, and in the condition with no outage the
per-plane tables and the dispersion themselves. What the plan cannot give is which actions
the telemetry lost: that is the outage, and the record holds its window
(`lost_by_both_written_s`), the count lost by both logs and the counts lost by one.

Parts.

1. `validation`: the plan against the record, as above.
2. `record`: the two statistics as the record has them.
3. `replay`: each scored `s1` run's plan with a burst laid where the record's window
   starts: as many consecutive actions (in the order they are due) as the record says both
   logs lost, and beside them the actions one log lost (three placings of those, since the
   record does not say when they were). The dispersion of the replayed tables, by the
   library's own function, beside the recorded one, run by run.
4. `law`: the burst slid over every start on the run's clock taken as a circle. For the
   statistic between the lists this is an identity: its mean square over the starts is
   `(N - 1) / (N - L)` times `1 + 2 * sum_j (1 - j / L) * rho_j`, `rho_j` the circular
   autocorrelation at lag `j` of "the end state shows it" along the order the actions are
   due, `L` the length of the burst. A burst inflates it only as far as neighbours in time
   are alike in the end state. The dispersion is another functional of the same plan: how
   unevenly the burst falls on the session-and-plane rows. Both are listed over every
   start, with nothing drawn.
5. `ladder`: the same plans with no loss, with the same counts lost one action at a time
   (drawn, seeded; the only draws in the script), and with the burst.

What it does not do. It does not run the rig, and a plan is when calls were due, not when
they were made. It changes no estimator, proposes no cutoff and reads no verdict. The
circle and the placings of the actions one log lost are the author's, chosen after every
result was known.

    PYTHONPATH=src uv run python scripts/study5_dispersion_law.py            # writes both
    PYTHONPATH=src uv run python scripts/study5_dispersion_law.py --check    # compares
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lacuna.envs import churn  # noqa: E402
from lacuna.envs.tools import ACTION_TOOLS  # noqa: E402
from lacuna.estimators import loglinear  # noqa: E402
from lacuna.rig import sessions as rs  # noqa: E402

CONFIRM = ROOT / "artifacts" / "study5" / "confirm.json"
POOLS = ROOT / "artifacts" / "study5" / "pools"
D209 = ROOT / "artifacts" / "robustness" / "two-list-blocks-mnar.json"
OUT = ROOT / "artifacts" / "robustness" / "study5-dispersion-law.json"
PAGE = ROOT / "docs" / "STUDY5-DISPERSION-LAW.md"
POOL_NAMES = ("ds", "glm", "mix")
PINNED = (
    "artifacts/study5/confirm.json",
    *(f"artifacts/study5/pools/{p}/sessions.json" for p in POOL_NAMES),
    "artifacts/robustness/two-list-blocks-mnar.json",
    "src/lacuna/estimators/loglinear.py",
    "src/lacuna/rig/sessions.py",
    "src/lacuna/envs/churn.py",
    "src/lacuna/envs/kernel.py",
)
PRIMARY, CONTROL = "s1", "s0"
PER_RUN = 24  # sessions a run replays (docs/PREREG-STUDY5.md)
STAGGER = 100.0  # scripts/study5_runs.py STAGGER
SEED = 20261202
SCATTER_DRAWS = 20
PLACINGS = ("access_before_spans_after", "spans_before_access_after", "scattered")
# The closer to the recorded dispersions at the recorded start; chosen on seeing all three.
LAW_PLACING = PLACINGS[1]
CHECK_TOL = 2e-6
# Two figures of part 4 kept unrounded, to two significant digits: each is a rounding
# error of the machine's arithmetic, and `_close` compares them as sizes, not as values.
RAW = ("gap_between_the_listing_and_the_identity", "absolute_mean")
RAW_CEILING = 1e-9
SPANS, ACCESS, ENV = 1, 2, 4  # a cell of a table is the sum of the logs that hold the action


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _r(x: float, places: int = 4) -> float:
    return round(float(x), places)


def _quartiles(xs) -> list[float]:
    return [_r(q) for q in np.percentile(np.asarray(xs, dtype=float), [25, 50, 75])]


# --- a run's plan ------------------------------------------------------------------


class Plan:
    """Every action of a run in the order it is due, and what the end state shows of it.

    `shown[i]`: the end state has a row for what action `i` was (two like actions with one
    row both count: `study5_lib._written_actions`' rule, the one `shown_by_op` and the
    statistic between the lists use). `rows`: for each row of the end state, the actions
    of its plane that it fits, earliest first; the table gives the row to the earliest of
    them that some telemetry log holds, and to none of them (an action the end state alone
    holds) if no log holds any.
    """

    def __init__(self, pool: list[rs.Session], seed: int):
        drawn = rs.draw(pool, PER_RUN, seed)
        acts = []
        worlds = {}
        for s in drawn:
            if s.session not in worlds:
                worlds[s.session] = churn.make_episode(s.seed, s.n_tickets).world
            start = rs.session_delay(s.session, STAGGER)
            for i, (st, off) in enumerate(zip(s.steps, rs.offsets(s), strict=True)):
                if st.tool in ACTION_TOOLS:
                    acts.append((start + off, s.session, s.plane, i, st.tool, st.args))
        acts.sort(key=lambda a: a[:4])
        self.n = len(acts)
        self.due = np.array([a[0] for a in acts])
        self.op = [a[4] for a in acts]
        groups = sorted({(a[1], a[2]) for a in acts})
        index = {g: k for k, g in enumerate(groups)}
        self.group = np.array([index[(a[1], a[2])] for a in acts], dtype=np.int64)
        self.groups = len(groups)
        self.session = [a[1] for a in acts]
        # What each action leaves: (resource, value); None for what the end state always
        # shows (a refund, a cancellation, an email).
        left: list[tuple | None] = []
        last: dict[tuple, int] = {}
        for k, (_, se, _, _, tool, g) in enumerate(acts):
            if tool == "update_customer":
                res, val = ("customer", g["customer_id"], g["field"]), str(g["value"])
            elif tool == "write_file":
                res, val = ("file", g["path"]), g["content"]
            elif tool == "delete_file":
                res, val = ("file", g["path"]), None
            else:
                left.append(None)
                continue
            left.append((res, val))
            last[(se, res)] = k
        self.shown = np.array([x is None for x in left])
        self.rows: list[list[int]] = [[k] for k in range(self.n) if left[k] is None]
        for (se, res), k in last.items():
            val = left[k][1]
            world = worlds[se]
            if val is None:
                continue  # deleted: the kernel's diff has no row for a file made and removed
            if res[0] == "customer" and str(world.customers[res[1]][res[2]]) == val:
                continue  # set back to what it was: no row
            if res[0] == "file" and world.files.get(res[1]) == val:
                continue
            like = [j for j in range(self.n) if self.session[j] == se and left[j] == (res, val)]
            self.shown[like] = True
            plane = acts[k][2]
            self.rows.append([j for j in like if acts[j][2] == plane])
        self.single = np.array([r[0] for r in self.rows if len(r) == 1], dtype=np.int64)
        self.multi = [r for r in self.rows if len(r) > 1]

    def tables(self, lost_spans: np.ndarray, lost_access: np.ndarray) -> np.ndarray:
        """One table of 8 cells per session and plane, as `study5_lib.session_tables`
        builds them from the records: cell 0 is never filled."""
        cell = np.where(lost_spans, 0, SPANS) + np.where(lost_access, 0, ACCESS)
        held = cell > 0
        cell[self.single] += ENV
        for r in self.multi:
            cell[next((j for j in r if held[j]), r[0])] += ENV
        t = np.zeros((self.groups, 8), dtype=np.int64)
        np.add.at(t, (self.group, cell), 1)
        t[:, 0] = 0
        return t

    def phi(self, lost_spans: np.ndarray, lost_access: np.ndarray) -> float:
        t = self.tables(lost_spans, lost_access)
        return loglinear.homogeneity_dispersion(list(t[t.sum(axis=1) > 0]))


def statistic(n: int, n1: int, n2: int, both: int) -> float | None:
    """The count in both lists less what independence gives it, over its hypergeometric
    standard deviation given the margins and the true count. None where that is zero."""
    var = n1 * n2 * (n - n1) * (n - n2) / (n * n * (n - 1)) if n > 1 else 0.0
    return (both - n1 * n2 / n) / math.sqrt(var) if var > 0 else None


def burst(n: int, start: int, both: int, before: int, after: int) -> tuple[np.ndarray, ...]:
    """Positions, on the circle of `n` due actions, of a burst: `before` actions one log
    lost, then `both`, then `after` that the other log lost."""
    at = (start - before + np.arange(before + both + after)) % n
    return at[:before], at[before : before + both], at[before + both :]


def lost_masks(plan: Plan, start: int, c: dict, placing: str, rng=None):
    """(lost by spans, lost by access, lost by both) for a burst of the record's counts."""
    n = plan.n
    spans, access = np.zeros(n, dtype=bool), np.zeros(n, dtype=bool)
    if placing == "scattered":
        _, both, _ = burst(n, start, c["both"], 0, 0)
        rest = np.setdiff1d(np.arange(n), both)
        pick = rng.choice(rest, size=c["access_only"] + c["spans_only"], replace=False)
        a_only, s_only = pick[: c["access_only"]], pick[c["access_only"] :]
    elif placing == "access_before_spans_after":
        a_only, both, s_only = burst(n, start, c["both"], c["access_only"], c["spans_only"])
    else:
        s_only, both, a_only = burst(n, start, c["both"], c["spans_only"], c["access_only"])
    spans[both] = spans[s_only] = True
    access[both] = access[a_only] = True
    return spans, access, spans & access


def record_counts(r: dict) -> dict:
    """What the record says the telemetry lost in a run, in actions."""
    t = np.asarray(r["tables"]["a"]) + np.asarray(r["tables"]["b"])
    lb = r["lost_by_both"]
    return {
        "both": lb["actions"],
        "spans_only": int(t[ACCESS] + t[ACCESS + ENV]),
        "access_only": int(t[SPANS] + t[SPANS + ENV]),
    }


def circular_law(shown: np.ndarray, length: int) -> dict:
    """The statistic between the lists over every start of a burst of `length` consecutive
    actions on the circle: its mean, its mean square (listed), the same mean square from
    the autocorrelations (the identity), and the variance of its square over the starts."""
    n = shown.size
    x = shown.astype(float)
    n2 = int(shown.sum())
    var = (n - length) * n2 * length * (n - n2) / (n * n * (n - 1))
    if not 0 < length < n or var <= 0:
        return {}
    ext = np.concatenate([x, x[: length - 1]])
    c = np.concatenate([[0.0], np.cumsum(ext)])
    lost_shown = c[length:] - c[:-length]  # shown among the lost, for each start
    t = (length * n2 / n - lost_shown) / math.sqrt(var)  # both = n2 - lost_shown
    p = n2 / n
    d = x - p
    rho = [float(np.dot(d, np.roll(d, j))) / float(np.dot(d, d)) for j in range(1, length)]
    weighted = sum((1 - j / length) * rj for j, rj in enumerate(rho, start=1))
    return {
        "mean": float(t.mean()),
        "mean_square": float((t**2).mean()),
        "mean_square_by_the_identity": (n - 1) / (n - length) * (1 + 2 * weighted),
        "variance_of_the_square": float((t**2).var()),
        # Taken before anything is rounded (D233): the gap between two figures each
        # rounded to six places is 0 or a millionth and says nothing of the identity.
        "gap_between_the_listing_and_the_identity": abs(
            float((t**2).mean()) - (n - 1) / (n - length) * (1 + 2 * weighted)
        ),
        "absolute_mean": abs(float(t.mean())),
        "weighted_autocorrelation": weighted,
        "rho_1": rho[0] if rho else None,
    }


# --- the parts ---------------------------------------------------------------------


def load_pools() -> dict[str, list[rs.Session]]:
    return {p: rs.load((POOLS / p / "sessions.json").read_text()) for p in POOL_NAMES}


def plans(confirm: dict, pools: dict) -> dict[str, Plan]:
    return {r["run"]: Plan(pools[r["pool"]], r["stress_seed"]) for r in confirm["runs"]}


def validation(confirm: dict, pl: dict[str, Plan]) -> dict:
    out: dict = {}
    for cond in sorted({r["condition"] for r in confirm["runs"]}):
        runs = [r for r in confirm["runs"] if r["condition"] == cond]
        actions = by_op = 0
        for r in runs:
            p = pl[r["run"]]
            actions += p.n == r["actions"]
            mine: dict[str, list[int]] = {}
            for op, s in zip(p.op, p.shown, strict=True):
                row = mine.setdefault(op, [0, 0])
                row[0] += 1
                row[1] += int(s)
            by_op += dict(sorted(mine.items())) == r["shown_by_op"]
        out[cond] = {
            "runs": len(runs),
            "runs_whose_count_of_actions_is_the_plans": actions,
            "runs_whose_shown_by_op_is_the_plans": by_op,
        }
    tables = phis = 0
    none = None
    for r in confirm["runs"]:
        if r["condition"] != CONTROL:
            continue
        p = pl[r["run"]]
        none = np.zeros(p.n, dtype=bool)
        t = p.tables(none, none)
        per_plane = {"a": np.zeros(8, dtype=np.int64), "b": np.zeros(8, dtype=np.int64)}
        names = sorted({(se, plane) for se, plane in zip(p.session, _planes(p), strict=True)})
        for (_, plane), row in zip(names, t, strict=True):
            per_plane[plane] += row
        tables += all(per_plane[k].tolist() == r["tables"][k] for k in "ab")
        phis += abs(p.phi(none, none) - r["estimates"]["ll_sa_hom"]["detail"]["phi"]) < 1e-9
    out[CONTROL]["runs_whose_tables_per_plane_are_the_plans"] = tables
    out[CONTROL]["runs_whose_dispersion_is_the_plans"] = phis
    # The window: actions due inside the record's window against the record's count.
    rec, due = [], []
    for r in confirm["runs"]:
        w = r["lost_by_both_written_s"]
        if r["condition"] != PRIMARY or not w:
            continue
        p = pl[r["run"]]
        rec.append(r["lost_by_both"]["actions"])
        due.append(int(((p.due >= w[0]) & (p.due <= w[1])).sum()))
    diff = np.asarray(due) - np.asarray(rec)
    out["window"] = {
        "runs_with_a_window": len(rec),
        "actions_lost_by_both_in_the_record": int(sum(rec)),
        "actions_due_inside_the_records_window": int(sum(due)),
        "correlation_over_runs": _r(np.corrcoef(rec, due)[0, 1]),
        "runs_where_the_two_counts_are_equal": int((diff == 0).sum()),
        "largest_difference_in_a_run": int(np.abs(diff).max()),
    }
    return out


def _planes(p: Plan) -> list[str]:
    # group index -> plane, through the sorted (session, plane) pairs
    pairs: dict[int, str] = {}
    by_session: dict[str, list[int]] = {}
    for g, se in zip(p.group.tolist(), p.session, strict=True):
        if g not in by_session.setdefault(se, []):
            by_session[se].append(g)
    for gs in by_session.values():
        for g, plane in zip(sorted(gs), "ab", strict=False):
            pairs[g] = plane
    if any(len(gs) != 2 for gs in by_session.values()):
        raise SystemExit("a session of a plan has not two planes with actions")
    return [pairs[g] for g in p.group.tolist()]


def record_part(confirm: dict) -> dict:
    by: dict = {}
    for cond in sorted({r["condition"] for r in confirm["runs"]}):
        phi = [
            r["estimates"]["ll_sa_hom"]["detail"]["phi"]
            for r in confirm["runs"]
            if r["condition"] == cond
        ]
        by[cond] = {
            "runs": len(phi),
            "dispersion_above_1": int(sum(x > 1 for x in phi)),
            "dispersion_quartiles": _quartiles(phi),
            "dispersion_median": _r(statistics.median(phi)),
        }
    ts, phis, lost = [], [], []
    for r in confirm["runs"]:
        if r["condition"] != PRIMARY:
            continue
        lb = r["lost_by_both"]
        t = statistic(r["actions"], lb["rest"], lb["rest_shown"] + lb["shown_by_end_state"],
                      lb["rest_shown"])  # fmt: skip
        if t is None:
            continue
        ts.append(t)
        phis.append(r["estimates"]["ll_sa_hom"]["detail"]["phi"])
        lost.append(lb["actions"] / r["actions"])
    ts, phis = np.asarray(ts), np.asarray(phis)
    theirs = next(a for a in json.loads(D209.read_text())["record"]["at"] if a["psi"] == 1.0)
    return {
        "dispersion_by_condition": by,
        "statistic_between_the_lists": {
            "runs_with_a_statistic": len(ts),
            "mean": _r(ts.mean()),
            "mean_square": _r((ts**2).mean()),
            "rough_standard_error_of_the_mean_square": _r((ts**2).std(ddof=1) / math.sqrt(len(ts))),
            "d209s_mean_square_at_independence": theirs["mean_square_of_the_runs_statistics"],
            "d209s_runs_with_a_statistic": theirs["runs_with_a_statistic"],
        },
        "rank_correlation_over_runs": {
            "dispersion_and_the_square_of_the_statistic": _r(_spearman(phis, ts**2)),
            "dispersion_and_the_share_both_logs_lost": _r(_spearman(phis, lost)),
            "square_of_the_statistic_and_the_share_both_logs_lost": _r(_spearman(ts**2, lost)),
        },
    }


def _ranks(x) -> np.ndarray:
    x = np.asarray(x, dtype=float)
    order = np.argsort(x, kind="stable")
    ranks = np.empty(len(x))
    ranks[order] = np.arange(len(x))
    for v in np.unique(x):
        same = x == v
        ranks[same] = ranks[same].mean()
    return ranks


def _spearman(x, y) -> float:
    return float(np.corrcoef(_ranks(x), _ranks(y))[0, 1])


def _start(p: Plan, r: dict) -> int | None:
    w = r["lost_by_both_written_s"]
    if not w:
        return None
    k = int(np.searchsorted(p.due, w[0], side="left"))
    return k % p.n


def replay_part(confirm: dict, pl: dict[str, Plan]) -> dict:
    rng = np.random.default_rng([SEED, 1])
    runs = [r for r in confirm["runs"] if r["condition"] == PRIMARY]
    rec_phi = np.array([r["estimates"]["ll_sa_hom"]["detail"]["phi"] for r in runs])
    out: dict = {"runs": len(runs), "placings": {}}
    for placing in PLACINGS:
        phi, t_rep, t_rec = [], [], []
        for r in runs:
            p, c = pl[r["run"]], record_counts(r)
            start = _start(p, r)
            spans, access, both = lost_masks(p, start or 0, c, placing, rng)
            phi.append(p.phi(spans, access))
            lb = r["lost_by_both"]
            a = statistic(p.n, p.n - int(both.sum()), int(p.shown.sum()), int(p.shown[~both].sum()))
            b = statistic(r["actions"], lb["rest"], lb["rest_shown"] + lb["shown_by_end_state"],
                          lb["rest_shown"])  # fmt: skip
            if a is not None and b is not None:
                t_rep.append(a)
                t_rec.append(b)
        phi = np.asarray(phi)
        t_rep, t_rec = np.asarray(t_rep), np.asarray(t_rec)
        out["placings"][placing] = {
            "dispersion_above_1": int((phi > 1).sum()),
            "dispersion_quartiles": _quartiles(phi),
            "dispersion_median": _r(np.median(phi)),
            "rank_correlation_with_the_recorded_dispersion": _r(_spearman(phi, rec_phi)),
            "correlation_with_the_recorded_dispersion": _r(np.corrcoef(phi, rec_phi)[0, 1]),
            "median_of_replayed_less_recorded": _r(np.median(phi - rec_phi)),
            "statistic": {
                "runs": len(t_rep),
                "mean_square_replayed": _r((t_rep**2).mean()),
                "mean_square_recorded": _r((t_rec**2).mean()),
                "correlation_of_replayed_and_recorded": _r(np.corrcoef(t_rep, t_rec)[0, 1]),
            },
        }
    return out


def law_part(confirm: dict, pl: dict[str, Plan], progress=None) -> dict:
    runs = [r for r in confirm["runs"] if r["condition"] == PRIMARY]
    per = []
    for i, r in enumerate(runs):
        p, c = pl[r["run"]], record_counts(r)
        law = circular_law(p.shown, c["both"])
        if not law:
            continue
        phis = np.array([
            p.phi(*lost_masks(p, k, c, LAW_PLACING)[:2]) for k in range(p.n)
        ])  # fmt: skip
        lb = r["lost_by_both"]
        t = statistic(r["actions"], lb["rest"], lb["rest_shown"] + lb["shown_by_end_state"],
                      lb["rest_shown"])  # fmt: skip
        rec_phi = r["estimates"]["ll_sa_hom"]["detail"]["phi"]
        per.append({
            "run": r["run"],
            "actions": p.n,
            "burst": c["both"],
            **{k: (None if v is None else _r(v, 6)) for k, v in law.items() if k not in RAW},
            **{k: float(f"{law[k]:.1e}") for k in RAW},
            "starts": p.n,
            "starts_with_dispersion_above_1": int((phis > 1).sum()),
            "dispersion_median_over_starts": _r(np.median(phis), 6),
            "dispersion_mean_over_starts": _r(phis.mean(), 6),
            "share_of_starts_with_dispersion_at_most_the_recorded": _r((phis <= rec_phi).mean(), 6),
            "recorded_dispersion": rec_phi,
            "recorded_statistic": None if t is None else _r(t, 6),
        })  # fmt: skip
        if progress and (i + 1) % 50 == 0:
            progress(f"law: {i + 1} of {len(runs)} runs")
    ms = np.array([x["mean_square"] for x in per])
    var = np.array([x["variance_of_the_square"] for x in per])
    rec_t = np.array([x["recorded_statistic"] for x in per], dtype=float)
    have = ~np.isnan(rec_t)
    expected = float(ms[have].mean())
    se = math.sqrt(float(var[have].sum())) / int(have.sum())
    observed = float((rec_t[have] ** 2).mean())
    starts = sum(x["starts"] for x in per)
    above = sum(x["starts_with_dispersion_above_1"] for x in per)
    med = np.array([x["dispersion_median_over_starts"] for x in per])
    rec_phi = np.array([x["recorded_dispersion"] for x in per])
    place = np.array([x["share_of_starts_with_dispersion_at_most_the_recorded"] for x in per])
    return {
        "placing_of_the_actions_one_log_lost": LAW_PLACING,
        "runs": len(per),
        "statistic": {
            "largest_gap_between_the_listing_and_the_identity": max(
                x["gap_between_the_listing_and_the_identity"] for x in per
            ),
            "largest_absolute_mean_over_starts": max(x["absolute_mean"] for x in per),
            "mean_square_over_starts_quartiles": _quartiles(ms),
            "runs_whose_mean_square_over_starts_is_above_1": int((ms > 1).sum()),
            "weighted_autocorrelation_quartiles": _quartiles(
                [x["weighted_autocorrelation"] for x in per]
            ),
            "lag_1_autocorrelation_quartiles": _quartiles([x["rho_1"] for x in per]),
            "runs_with_a_recorded_statistic": int(have.sum()),
            "expected_mean_square_over_runs": _r(expected),
            "its_standard_deviation_runs_independent": _r(se),
            "recorded_mean_square": _r(observed),
            "recorded_less_expected_in_standard_deviations": _r((observed - expected) / se, 2),
        },
        "dispersion": {
            "starts": starts,
            "starts_with_dispersion_above_1": above,
            "runs_with_dispersion_above_1_at_every_start": int(
                sum(x["starts_with_dispersion_above_1"] == x["starts"] for x in per)
            ),
            "expected_runs_with_dispersion_above_1": _r(
                sum(x["starts_with_dispersion_above_1"] / x["starts"] for x in per), 2
            ),
            "median_over_starts_quartiles": _quartiles(med),
            "median_over_runs_of_the_median_over_starts": _r(np.median(med)),
            "recorded_median_over_these_runs": _r(np.median(rec_phi)),
            "place_of_the_recorded_among_the_starts_quartiles": _quartiles(place),
            "rank_correlation_of_the_mean_over_starts_with_the_recorded": _r(
                _spearman([x["dispersion_mean_over_starts"] for x in per], rec_phi)
            ),
            "rank_correlation_of_the_mean_over_starts_with_the_mean_square_of_the_statistic": _r(
                _spearman([x["dispersion_mean_over_starts"] for x in per], ms)
            ),
        },
        "per_run": per,
    }


def ladder_part(confirm: dict, pl: dict[str, Plan], law: dict) -> dict:
    rng = np.random.default_rng([SEED, 2])
    runs = [r for r in confirm["runs"] if r["condition"] == PRIMARY]
    none_phi, scat_phi, scat_t = [], [], []
    for r in runs:
        p, c = pl[r["run"]], record_counts(r)
        none = np.zeros(p.n, dtype=bool)
        none_phi.append(p.phi(none, none))
        total = c["both"] + c["access_only"] + c["spans_only"]
        n2 = int(p.shown.sum())
        for _ in range(SCATTER_DRAWS):
            pick = rng.choice(p.n, size=total, replace=False)
            spans, access = np.zeros(p.n, dtype=bool), np.zeros(p.n, dtype=bool)
            both = pick[: c["both"]]
            spans[both] = access[both] = True
            access[pick[c["both"] : c["both"] + c["access_only"]]] = True
            spans[pick[c["both"] + c["access_only"] :]] = True
            scat_phi.append(p.phi(spans, access))
            lost = spans & access
            t = statistic(p.n, p.n - c["both"], n2, int(p.shown[~lost].sum()))
            if t is not None:
                scat_t.append(t)
    none_phi, scat_phi, scat_t = np.asarray(none_phi), np.asarray(scat_phi), np.asarray(scat_t)
    control = [
        r["estimates"]["ll_sa_hom"]["detail"]["phi"]
        for r in confirm["runs"]
        if r["condition"] == CONTROL
    ]
    return {
        "runs": len(runs),
        "no_loss": {
            "what": "the plans of the scored s1 runs with nothing lost: the queue alone",
            "dispersion_above_1": int((none_phi > 1).sum()),
            "dispersion_median": _r(np.median(none_phi)),
            "dispersion_quartiles": _quartiles(none_phi),
            "statistic_mean_square": None,
        },
        "the_control_condition_as_recorded": {
            "what": "the scored s0 runs, where the rig lost nothing: the record's own figures",
            "runs": len(control),
            "dispersion_above_1": int(sum(x > 1 for x in control)),
            "dispersion_median": _r(statistics.median(control)),
        },
        "one_action_at_a_time": {
            "what": "the record's counts lost by actions drawn without replacement",
            "draws_per_run": SCATTER_DRAWS,
            "seed": [SEED, 2],
            "tables": int(scat_phi.size),
            "dispersion_above_1": int((scat_phi > 1).sum()),
            "dispersion_median": _r(np.median(scat_phi)),
            "dispersion_quartiles": _quartiles(scat_phi),
            "statistic_mean_square": _r((scat_t**2).mean()),
            "statistic_mean_square_rough_standard_error": _r(
                (scat_t**2).std(ddof=1) / math.sqrt(scat_t.size)
            ),
            "statistic_mean_square_in_theory": 1.0,
        },
        "one_burst": {
            "what": "the record's counts lost as one burst, over every start (part 4)",
            "tables": law["dispersion"]["starts"],
            "dispersion_above_1": law["dispersion"]["starts_with_dispersion_above_1"],
            "dispersion_median": law["dispersion"]["median_over_runs_of_the_median_over_starts"],
            "statistic_mean_square": law["statistic"]["expected_mean_square_over_runs"],
        },
    }


def build(progress=None) -> dict:
    confirm = json.loads(CONFIRM.read_text())
    pl = plans(confirm, load_pools())
    if progress:
        progress("plans built")
    law = law_part(confirm, pl, progress)
    return {
        "note": (
            "Post hoc (D223): not registered, no criterion, no verdict depends on it. It "
            "reads the sealed record of study 5 and the recorded sessions, and edits "
            "neither. A plan is when calls were due, not when the rig made them; the "
            "circle of starts and the placing of the actions one log lost are the "
            "author's, chosen after every result was known."
        ),
        "pinned": {p: sha256(ROOT / p) for p in PINNED},
        "seed": SEED,
        "validation": validation(confirm, pl),
        "record": record_part(confirm),
        "replay": replay_part(confirm, pl),
        "law": law,
        "ladder": ladder_part(confirm, pl, law),
    }


# --- the page ----------------------------------------------------------------------


def _f(v, digits: int = 4) -> str:
    return "n/a" if v is None else f"{v:.{digits}f}"


def _q(v: list[float]) -> str:
    return ", ".join(_f(x) for x in v)


def page(d: dict) -> str:
    v, rec, rep, law, lad = d["validation"], d["record"], d["replay"], d["law"], d["ladder"]
    by = rec["dispersion_by_condition"]
    st, ls, ld = rec["statistic_between_the_lists"], law["statistic"], law["dispersion"]
    rk = rec["rank_correlation_over_runs"]
    s0, s1, w = v[CONTROL], v[PRIMARY], v["window"]
    other = sorted(k for k in v if k not in (CONTROL, PRIMARY, "window"))
    out = [
        "# Why the dispersion is above 1 in every run while the two lists look independent",
        "",
        "Generated by `scripts/study5_dispersion_law.py` from "
        "`artifacts/robustness/study5-dispersion-law.json`; do not edit. Post hoc (D223): not "
        "registered, no criterion, written knowing the results, and no verdict depends on it. "
        "It reads the sealed record of study 5 and the recorded sessions and edits neither.",
        "",
        "`docs/TWO-LIST-BLOCKS-MNAR.md` (D209) left one line as not explained: the dispersion "
        "the registered interval is scaled by is above 1 in every scored run of the primary "
        "condition, while the statistic between the two lists has a mean square near 1. This "
        "page gives the reason, shows how far the tree bears it out, and lists what stays "
        "unidentified. *Dispersion*: `loglinear.homogeneity_dispersion`, Pearson's statistic "
        "over its degrees of freedom on the table of session-and-plane rows by observed "
        "cells, floored at 1. *Statistic*: the count in both lists (some telemetry log; the "
        "end state) less what independence gives it, over its hypergeometric standard "
        "deviation given the two margins and the true count.",
        "",
        "## The answer in short",
        "",
        "They are two functionals of one plan and nothing ties them. The telemetry loses a "
        "burst: the actions due while the collectors were down. The dispersion asks whether "
        "the session-and-plane rows have the same cell shares, and a burst falls on some rows "
        "and not on others, so a burst raises it (part 4: at nearly every start). The "
        "statistic asks whether the lost actions are shown by the end state as often as the "
        "rest, given how many were lost; how the loss is spread over the rows is conditioned "
        "away, and what is left is whether actions due close together are alike in the end "
        "state. In these plans they nearly are not. For a burst of `L` consecutive actions "
        "out of `N`, placed at a start uniform on the run's clock taken as a circle, the "
        "statistic has mean 0 and mean square",
        "",
        "    (N - 1) / (N - L) * (1 + 2 * sum over j from 1 to L - 1 of (1 - j / L) * rho_j)",
        "",
        'where `rho_j` is the circular autocorrelation at lag `j` of "the end state shows '
        'it" along the order the actions are due. If the flags are in no order related to '
        "time, every `rho_j` is `-1 / (N - 1)` on average over the orders and the mean square "
        "is 1 on that average, whatever the burst does to the rows; in one order it is not: "
        "the `rho_j` of one plan scatter about that value and its mean square about 1 (part "
        "4 gives the scatter over these plans). The dispersion has no such term in it.",
        "",
        "## 1. The plan is the record's",
        "",
        "A run's plan (every action, its session and plane, when it is due, what the end "
        "state shows of it) is rebuilt from the pool and the run's seed, with no run folder.",
        "",
        "| condition | scored runs | count of actions is the plan's | shown by the end state, "
        "per kind of action, is the plan's | per-plane tables are the plan's | dispersion is "
        "the plan's |",
        "|---|---|---|---|---|---|",
        f"| `{CONTROL}` (no outage) | {s0['runs']} | "
        f"{s0['runs_whose_count_of_actions_is_the_plans']} | "
        f"{s0['runs_whose_shown_by_op_is_the_plans']} | "
        f"{s0['runs_whose_tables_per_plane_are_the_plans']} | "
        f"{s0['runs_whose_dispersion_is_the_plans']} |",
        f"| `{PRIMARY}` (one outage) | {s1['runs']} | "
        f"{s1['runs_whose_count_of_actions_is_the_plans']} | "
        f"{s1['runs_whose_shown_by_op_is_the_plans']} | needs the lost actions | needs the "
        "lost actions |",
    ]
    for k in other:
        out.append(
            f"| `{k}` | {v[k]['runs']} | {v[k]['runs_whose_count_of_actions_is_the_plans']} | "
            f"{v[k]['runs_whose_shown_by_op_is_the_plans']} | not tried | not tried |"
        )
    out += [
        "",
        "So in the two conditions above the second list is not a random loss at all: which "
        "actions the end state shows is fixed by the sessions drawn. All that varies in a "
        "run's table is which actions the outage took. "
        + "".join(
            f"In `{k}` the plan's count of actions is the record's in "
            f"{v[k]['runs_whose_count_of_actions_is_the_plans']} of {v[k]['runs']} runs, so "
            "this plan is not that condition's and nothing below is about it. "
            for k in other
        )
        + f"The outage, against the plan's clock: in {w['runs_with_a_window']} runs with a "
        f"window, {w['actions_due_inside_the_records_window']} actions were due inside the "
        f"record's windows and {w['actions_lost_by_both_in_the_record']} were lost by both "
        f"logs (correlation over runs {_f(w['correlation_over_runs'])}; equal in "
        f"{w['runs_where_the_two_counts_are_equal']} runs, apart by at most "
        f"{w['largest_difference_in_a_run']}). Calls were made when they were made, not when "
        "they were due, so below a burst has the record's count and starts where the "
        "record's window starts.",
        "",
        "## 2. The two statistics as the record has them",
        "",
        "| condition | scored runs | dispersion above 1 | quartiles of the dispersion |",
        "|---|---|---|---|",
    ]
    for k, b in by.items():
        out.append(
            f"| `{k}` | {b['runs']} | {b['dispersion_above_1']} | {_q(b['dispersion_quartiles'])} |"
        )
    out += [
        "",
        f"With no outage the dispersion is above 1 in {by[CONTROL]['dispersion_above_1']} of "
        f"{by[CONTROL]['runs']} runs and its median is {_f(by[CONTROL]['dispersion_median'])}; "
        f"with one it is above 1 in {by[PRIMARY]['dispersion_above_1']} of "
        f"{by[PRIMARY]['runs']} and its median is {_f(by[PRIMARY]['dispersion_median'])}. "
        f"The statistic, at independence, in the {st['runs_with_a_statistic']} runs of "
        f"`{PRIMARY}` that have one: mean {_f(st['mean'])}, mean square "
        f"{_f(st['mean_square'])} (rough standard error "
        f"{_f(st['rough_standard_error_of_the_mean_square'])}); D209's artifact has "
        f"{_f(st['d209s_mean_square_at_independence'])} at odds ratio 1 (the 1.1333 on its "
        "page is at its conditional odds ratio). Over those runs the rank correlation of the "
        "dispersion with the square of the statistic is "
        f"{_f(rk['dispersion_and_the_square_of_the_statistic'])}, with the share of actions "
        f"both logs lost {_f(rk['dispersion_and_the_share_both_logs_lost'])}; of the square "
        "of the statistic with that share "
        f"{_f(rk['square_of_the_statistic_and_the_share_both_logs_lost'])}.",
        "",
        "## 3. The burst replayed where the record's window starts",
        "",
        "Each scored run's plan, with as many consecutive due actions lost by both logs as "
        "the record counts, from the first action due at or after the window's start, and "
        "the record's counts of actions one log lost placed three ways (the record does not "
        "say when those were). The dispersion is the library's function on the replayed "
        "rows. No number is fitted.",
        "",
        "| actions one log lost | dispersion above 1 | quartiles | recorded quartiles | rank "
        "correlation with the recorded, run by run | correlation |",
        "|---|---|---|---|---|---|",
    ]
    for name, p in rep["placings"].items():
        out.append(
            f"| `{name}` | {p['dispersion_above_1']} of {rep['runs']} | "
            f"{_q(p['dispersion_quartiles'])} | {_q(by[PRIMARY]['dispersion_quartiles'])} | "
            f"{_f(p['rank_correlation_with_the_recorded_dispersion'])} | "
            f"{_f(p['correlation_with_the_recorded_dispersion'])} |"
        )
    s = rep["placings"][law["placing_of_the_actions_one_log_lost"]]["statistic"]
    out += [
        "",
        f"The replayed statistic (the same in the three rows) against the recorded, in "
        f"{s['runs']} runs: correlation {_f(s['correlation_of_replayed_and_recorded'])}; mean "
        f"square {_f(s['mean_square_replayed'])} replayed, {_f(s['mean_square_recorded'])} "
        "recorded. The placing of the actions one log lost matters to the dispersion and "
        "not to the statistic: scattered, the replay is well under the record, so the "
        "recorded dispersion holds the bursts of each log and not only what both lost. "
        f"Part 4 uses `{law['placing_of_the_actions_one_log_lost']}`, chosen for being the "
        "closer to the record here, after seeing all three.",
        "",
        "## 4. The burst at every start: the law",
        "",
        f"The same burst slid over every start of the circle, in {law['runs']} runs "
        f"({ld['starts']} tables), nothing drawn.",
        "",
        f"- *The statistic.* The listing and the identity above differ by at most "
        f"{ls['largest_gap_between_the_listing_and_the_identity']:.1e}; the mean over starts "
        f"is 0 (largest {ls['largest_absolute_mean_over_starts']:.1e}). The mean square over "
        f"starts has quartiles {_q(ls['mean_square_over_starts_quartiles'])} across runs and "
        f"is above 1 in {ls['runs_whose_mean_square_over_starts_is_above_1']}; the weighted "
        "sum of autocorrelations in the identity has quartiles "
        f"{_q(ls['weighted_autocorrelation_quartiles'])}, the lag-1 autocorrelation "
        f"{_q(ls['lag_1_autocorrelation_quartiles'])}. Were each run's start uniform and the "
        f"runs independent, the mean square over the {ls['runs_with_a_recorded_statistic']} "
        f"runs would have expectation {_f(ls['expected_mean_square_over_runs'])} and standard "
        f"deviation {_f(ls['its_standard_deviation_runs_independent'])}; the record's is "
        f"{_f(ls['recorded_mean_square'])}, "
        f"{ls['recorded_less_expected_in_standard_deviations']:+.2f} standard deviations "
        "from it.",
        f"- *The dispersion.* Above 1 at {ld['starts_with_dispersion_above_1']} of "
        f"{ld['starts']} starts; at every start in "
        f"{ld['runs_with_dispersion_above_1_at_every_start']} runs; the expected number of "
        f"runs above 1 is {_f(ld['expected_runs_with_dispersion_above_1'], 2)} of "
        f"{law['runs']}. The median over starts has quartiles "
        f"{_q(ld['median_over_starts_quartiles'])} across runs (recorded median over these "
        f"runs {_f(ld['recorded_median_over_these_runs'])}); the recorded dispersion's place "
        "among its run's starts has quartiles "
        f"{_q(ld['place_of_the_recorded_among_the_starts_quartiles'])} (a half is the "
        "middle).",
        "- *The two together.* Across runs the rank correlation of the mean dispersion over "
        "starts with the statistic's mean square over starts is "
        f"{_f(ld['rank_correlation_of_the_mean_over_starts_with_the_mean_square_of_the_statistic'])}.",
        "",
        "## 5. The same plans, three kinds of loss",
        "",
        "| loss | tables | dispersion above 1 | median dispersion | mean square of the statistic |",
        "|---|---|---|---|---|",
        f"| none (the queue alone) | {lad['runs']} | {lad['no_loss']['dispersion_above_1']} | "
        f"{_f(lad['no_loss']['dispersion_median'])} | no statistic: nothing lost |",
        f"| none, as recorded in `{CONTROL}` | "
        f"{lad['the_control_condition_as_recorded']['runs']} | "
        f"{lad['the_control_condition_as_recorded']['dispersion_above_1']} | "
        f"{_f(lad['the_control_condition_as_recorded']['dispersion_median'])} | no statistic |",
        f"| the record's counts, one action at a time (drawn: "
        f"{lad['one_action_at_a_time']['draws_per_run']} per run, seed "
        f"{lad['one_action_at_a_time']['seed']}) | {lad['one_action_at_a_time']['tables']} | "
        f"{lad['one_action_at_a_time']['dispersion_above_1']} | "
        f"{_f(lad['one_action_at_a_time']['dispersion_median'])} | "
        f"{_f(lad['one_action_at_a_time']['statistic_mean_square'])} ± "
        f"{_f(lad['one_action_at_a_time']['statistic_mean_square_rough_standard_error'])} "
        "(1 in theory) |",
        f"| the record's counts, one burst, every start | {lad['one_burst']['tables']} | "
        f"{lad['one_burst']['dispersion_above_1']} | "
        f"{_f(lad['one_burst']['dispersion_median'])} | "
        f"{_f(lad['one_burst']['statistic_mean_square'])} |",
        "",
        "The same number of actions lost one at a time leaves the dispersion where the "
        "queue alone has it; lost as a burst it is where the record has it. The statistic's "
        "mean square moves much less, and by the autocorrelation term only.",
        "",
        "## What this does and does not settle",
        "",
        "- Settled, for this rig: the two figures do not contradict each other. One is the "
        "burst's unevenness over session-and-plane rows, the other the likeness in the end "
        "state of actions due close together, and the plans give the record's size for "
        "each without a fitted number.",
        "- The dispersion is not an estimate of the variance of the two-list count. That "
        "variance, given the margins, is inflated by the statistic's mean square, which "
        "the dispersion does not track run by run (part 4, last item). That the interval "
        "scaled by it covered as it did is not shown here to be more than a widening that "
        "happened to be enough; D183 found the unscaled interval under nominal with its "
        "own model true, which is a separate shortfall.",
        "",
        "## Unidentified",
        "",
        "- *From an audit's side.* The statistic and the autocorrelations need the true "
        "count, the end-state flag of the actions the telemetry lost and when each action "
        "was due. An audit has none of these for the lost actions; the end state carries "
        "no time. Whether the inflation can be bounded from what is held is not tried.",
        "- *Which scale the cutoff should have.* Not answered. No interval scaled by the "
        "statistic's mean square is built or scored, and no estimator is changed.",
        "- *Whether the burst law or a small dependence is the truth.* The record's mean "
        "square is inside what the burst law gives, and D209 found it also near what one "
        "odds ratio a little above 1 gives. The two are not told apart here; the mean of "
        f"the recorded statistic ({_f(st['mean'])}) is not what a uniform start gives (0) "
        "and is not explained.",
        "- *When each log alone lost its actions.* Not in the record; the placing moves the "
        "replayed dispersion (part 3) and the choice among placings was made on the fit.",
        "- *The timing as made.* A plan is when calls were due. The window's end and the "
        "calls' real order are not used; the per-session tables of a run with an outage "
        "are not in the tree, so the recorded dispersion of such a run is compared and not "
        "rebuilt.",
        "- *The circle and independence of runs.* The registered schedule does not draw the "
        "outage uniformly over actions, and runs of one pool share sessions, so the "
        "standard deviation in part 4 is not that of the runs as made.",
        "- *Other conditions and rigs.* "
        + (f"`{'`, `'.join(other)}` is not reproduced by this plan. " if other else "")
        + "One rig, one environment whose end state is a function of the calls; where the "
        "second list loses at random, or its loss follows time, the law's terms differ.",
        "",
        "The floor is not a row here: no interval is scored on this page, and `union_bound` "
        "and `union_count` are beside every interval on D209's page, which this one "
        "follows.",
        "",
    ]
    return "\n".join(out)


# --- check -------------------------------------------------------------------------


def _close(a, b) -> bool:
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_close(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_close(x, y) for x, y in zip(a, b, strict=True))
    if isinstance(a, bool) or isinstance(b, bool) or a is None or b is None:
        return a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= CHECK_TOL * max(1.0, abs(a), abs(b))
    return a == b


def cheap_check(d: dict) -> list[str]:
    """Pins, the page, and the parts that take seconds: the plan against the record, the
    record's two statistics, the replay."""
    problems = [
        f"{p} changed since the artifact was written"
        for p, h in d["pinned"].items()
        if sha256(ROOT / p) != h
    ]
    if not PAGE.is_file() or PAGE.read_text() != page(d):
        problems.append(f"{PAGE.relative_to(ROOT)} is not the artifact's page")
    confirm = json.loads(CONFIRM.read_text())
    pl = plans(confirm, load_pools())
    for name, part in (
        ("validation", validation(confirm, pl)),
        ("record", record_part(confirm)),
        ("replay", replay_part(confirm, pl)),
    ):
        if not _close(part, d[name]):
            problems.append(f"part `{name}` is not what the plans and the record give")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--check", action="store_true", help="recompute everything and compare")
    ap.add_argument("--quick", action="store_true", help="with --check: all but parts 4 and 5")
    ap.add_argument("--page", action="store_true", help="write the page from the artifact")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    if a.check and a.quick:
        problems = cheap_check(json.loads(a.out.read_text()))
        for p in problems:
            print(p, file=sys.stderr)
        print("study 5 dispersion law (pins, page, parts 1 to 3):",
              "STALE" if problems else "ok")  # fmt: skip
        return 1 if problems else 0
    if a.page:
        d = json.loads(a.out.read_text())
    else:
        d = build(progress=lambda s: print(s, file=sys.stderr, flush=True))
    if a.check:
        if not _close(d, json.loads(a.out.read_text())):
            raise SystemExit(f"{a.out} is not what the plans and the record give")
        problems = cheap_check(json.loads(a.out.read_text()))
        for p in problems:
            print(p, file=sys.stderr)
        print("study 5 dispersion law:", "STALE" if problems else "matches")
        return 1 if problems else 0
    if not a.page:
        a.out.write_text(json.dumps(d, indent=1) + "\n")
    PAGE.write_text(page(d))
    print(f"wrote {a.out.relative_to(ROOT) if a.out.is_absolute() else a.out} and "
          f"{PAGE.relative_to(ROOT)}")  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
