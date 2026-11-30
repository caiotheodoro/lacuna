"""Three more things computed on study 5 after its verdicts were read. Post hoc.

None was registered, none has a criterion, and no verdict depends on any. Each was chosen
knowing the results, to answer an objection to the paper. The frozen analysis
(`scripts/study5_lib.py`), the sealed analysis artifact and `scripts/study5_posthoc3.py`
are read and not changed.

A. Where the primary estimate's error comes from, run by run. The registered point is the
   two-list estimate between "any telemetry" and the end state. Write D for the actions
   both telemetry logs lost, v_lost for the share of those the end state shows, and v_rest
   for the share it shows of every other action. Then the point's error is exactly

       D * (v_lost - v_rest) / v_rest,

   an identity, checked here on every run. The end state shows late actions of a session
   more often than early ones, so an outage that takes one end of the sessions moves
   v_lost away from v_rest. A run replays 24 sessions that start at different times, so an
   outage takes a mix of early and late actions. The gap v_lost - v_rest is split, for
   each run, into the part that comes from which fifths of their sessions the lost actions
   sat in (at the rates the end state shows the *other* actions of each fifth) and the
   part that is left within a fifth. The two parts sum to the gap exactly. The same split
   is made by kind of action. The split reads the receivers' own complete logs in the run
   folders, as the frozen `lost_by_both` and `shown_by_position` do; they are not a
   witness, and nothing here reaches an estimate.

B. A dependence bound beside the registered interval. `lacuna.estimators.bounds.
   anchor_bounds`, anchored on the end state, on each run's pooled table, over a grid of
   its dial gamma. Its point is the registered point; its interval assumes the odds ratio
   between the end state and the telemetry lies in [1, gamma]. The grid was chosen after
   the results were known.

C. The upper limit on the design effect without the normal approximation. `posthoc3.json`
   gives rho plus 1.645 standard deviations of the permuted slopes. Here the same
   permutations are drawn again and their own quantiles are read, and the runs are
   resampled with replacement within each pool (pairs of one run with itself left out)
   to give a distribution of rho, of the design effect and of the effective number of
   runs. The model is posthoc3's and is an assumption here too.

    PYTHONPATH=src uv run python scripts/study5_posthoc4.py

It reads `artifacts/study5/confirm.json`, `posthoc.json`, `posthoc3.json`, the pools and,
for the split in A, the run folders under `artifacts/rig/runs`, which are an asset of
release `v1.0.0rc1` and whose hashes are in `artifacts/study5/runs-sha256.json`.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study5_lib as lib  # noqa: E402
import study5_posthoc3 as post3  # noqa: E402
import study5_runs  # noqa: E402
from study5_posthoc import wilson_lower  # noqa: E402

from lacuna.envs.registry import ENVS  # noqa: E402
from lacuna.estimators.bounds import ENV as ANCHOR  # noqa: E402
from lacuna.estimators.bounds import anchor_bounds  # noqa: E402
from lacuna.rig import witnesses as rw  # noqa: E402

CONFIRM = ROOT / "artifacts" / "study5" / "confirm.json"
POSTHOC = ROOT / "artifacts" / "study5" / "posthoc.json"
POSTHOC3 = ROOT / "artifacts" / "study5" / "posthoc3.json"
SEAL = ROOT / "artifacts" / "study5" / "runs-sha256.json"
RUNS_DIR = ROOT / "artifacts" / "rig" / "runs"
OUT = ROOT / "artifacts" / "study5" / "posthoc4.json"

PRIMARY = "ll_sa_hom"
CONDITION = "s1"
# B. The dial of the bound. 1 is independence; the next two are the factors posthoc2
# counted runs within; 2 is a round figure above them. Chosen after the results.
GAMMAS = (1.0, 1.25, 1.5, 2.0)
# C. The permutations are posthoc3's, seed and all, so the same slopes are drawn.
PERMUTATIONS = post3.PERMUTATIONS
PERMUTATION_SEED = post3.SEED
BOOTSTRAPS = 10_000
BOOTSTRAP_SEED = 20261130
LEVEL = 0.95
Z = post3.Z_ONE_SIDED_95

NOTE = (
    "Post hoc: computed after the verdicts of study 5 were read, with no registered "
    "criterion, and chosen knowing the results (D118). No verdict depends on it."
)
IDENTITY = (
    "The registered point's error is D * (v_lost - v_rest) / v_rest: D the actions both "
    "telemetry logs lost, v_lost the share of them the end state shows, v_rest the share "
    "it shows of every other action. An identity of the two-list estimate, checked on "
    "every run."
)
SPLIT = (
    "v_lost - v_rest = mix + within. mix: the lost actions' shares by group less the other "
    "actions' shares by group, each times the share the end state shows of the other "
    "actions of that group. within: the lost actions' shares by group times the difference "
    "in the share shown within the group. Exact. Read from the receivers' own complete "
    "logs, which are not a witness. A description of one run each; the runs share sessions."
)
CHANCE = (
    "A run's gap over the deviation it would have if the end state showed each action, "
    "lost or not, independently at the run's one pooled rate. A yardstick, not a test: "
    "the actions of a session are not independent."
)
MOVED = (
    "The run's interval moved by the part of the error named, and not fitted again: a "
    "rough reading of whether that part alone accounts for a miss, and not a test."
)
ONE_END = (
    "Arithmetic on the pooled shares, not a run: the error for each action lost, as a "
    "share of an action, if every action lost sat in one fifth of its session and the end "
    "state showed it at that fifth's pooled rate. No run of the study was made that way."
)
BOUND = (
    "anchor_bounds anchored on the end state, on each run's table pooled over planes. Its "
    "point is the registered point. Its interval assumes the odds ratio between the end "
    "state and the telemetry is between 1 and gamma, and is not widened for the "
    "disagreement between sessions as the registered interval is. The grid of gamma was "
    "chosen after the results. Not a registered estimator; no verdict reads it."
)
MODEL = (
    "posthoc3's model: a run's outcome is its pool's mean, plus a term for each session it "
    "replays, plus noise of its own. An assumption. The permutation quantiles are of the "
    "slope when outcomes are shuffled among the runs of a pool, and carry Monte Carlo "
    "error. The bootstrap resamples runs within a pool and leaves out pairs of a run with "
    "itself; a bootstrap of a slope over pairs is approximate."
)


def _r(x: float | None, places: int = 4) -> float | None:
    return None if x is None or not math.isfinite(x) else round(float(x), places)


def _spread(xs: Sequence[float], places: int = 4) -> dict:
    """Mean, deviation and quartiles of a list; empty gives None throughout."""
    if not xs:
        return dict.fromkeys(("mean", "sd", "least", "q1", "median", "q3", "most"), None) | {
            "runs": 0
        }
    q = np.quantile(np.asarray(xs, dtype=float), [0.25, 0.5, 0.75])
    return {
        "runs": len(xs),
        "mean": _r(statistics.fmean(xs), places),
        "sd": _r(statistics.pstdev(xs), places),
        "least": _r(min(xs), places),
        "q1": _r(q[0], places),
        "median": _r(q[1], places),
        "q3": _r(q[2], places),
        "most": _r(max(xs), places),
    }


def condition_runs(confirm: dict, condition: str = CONDITION) -> list[dict]:
    return [r for r in confirm["runs"] if r["condition"] == condition]


# --- A. where the error comes from ---------------------------------------------------


def identity_error(lost: dict) -> float | None:
    """D * (v_lost - v_rest) / v_rest from the four counts of `lost_by_both`.

    None when the end state shows none of the other actions: the estimate has no both-seen
    cell and is unbounded.
    """
    d, d_shown = lost["actions"], lost["shown_by_end_state"]
    rest, rest_shown = lost["rest"], lost["rest_shown"]
    if rest_shown == 0:
        return None
    if d == 0:
        return 0.0
    return d * (d_shown / d - rest_shown / rest) / (rest_shown / rest)


def chance_z(lost: dict) -> float | None:
    """The gap between the two shares over its deviation if each action, lost or not, were
    shown by the end state independently at the one pooled rate of the run. None with no
    action lost or a rate of 0 or 1. Actions of one session are not independent (a later
    write hides an earlier one), so this is a yardstick and not a test."""
    d, rest = lost["actions"], lost["rest"]
    if not d or not rest:
        return None
    p = (lost["shown_by_end_state"] + lost["rest_shown"]) / (d + rest)
    if p in (0.0, 1.0):
        return None
    gap = lost["shown_by_end_state"] / d - lost["rest_shown"] / rest
    return gap / math.sqrt(p * (1 - p) * (1 / d + 1 / rest))


def visibility(run: dict) -> dict:
    """One run: what both logs lost, the two shares, their gap, and the estimate's error."""
    lost = run["lost_by_both"]
    e = run["estimates"][PRIMARY]
    d = lost["actions"]
    v_lost = lost["shown_by_end_state"] / d if d else None
    v_rest = lost["rest_shown"] / lost["rest"] if lost["rest"] else None
    side = None
    if not e["covers"]:
        side = "interval below the true count" if run["actions"] > e["hi"] else (
            "interval above the true count"
        )  # fmt: skip
    return {
        "run": run["run"],
        "pool": run["pool"],
        "actions": run["actions"],
        "lost_by_both": d,
        "lost_share": _r(d / run["actions"]),
        "shown_of_lost": _r(v_lost),
        "shown_of_rest": _r(v_rest),
        "gap": _r(v_lost - v_rest) if v_lost is not None and v_rest is not None else None,
        "gap_over_its_chance_deviation": _r(chance_z(lost), 3),
        "error": _r(e["error"], 3),
        "error_by_the_identity": _r(identity_error(lost), 3),
        "lo": e["lo"],
        "hi": e["hi"],
        "covers": e["covers"],
        "miss": side,
        "span_relay_outage_s": run["span_relay_outage_s"],
        "lost_by_both_written_s": run["lost_by_both_written_s"],
    }


def position_gradient(runs: Iterable[dict]) -> dict:
    """The share of actions the end state shows by fifth of a session, pooled over runs."""
    parts = [[0, 0] for _ in range(lib.POSITION_PARTS)]
    for r in runs:
        for part, (n, shown) in zip(parts, r["shown_by_position"], strict=True):
            part[0] += n
            part[1] += shown
    shares = [shown / n for n, shown in parts]
    total, total_shown = sum(n for n, _ in parts), sum(s for _, s in parts)

    def one_end(i: int) -> float:
        others = (total_shown - parts[i][1]) / (total - parts[i][0])
        return (shares[i] - others) / others

    return {
        "parts": lib.POSITION_PARTS,
        "actions": [n for n, _ in parts],
        "shown": [s for _, s in parts],
        "share_shown": [_r(s) for s in shares],
        "first": _r(shares[0]),
        "last": _r(shares[-1]),
        "if_every_lost_action_sat_in_one_fifth": {
            "reading": ONE_END,
            "error_per_lost_action_first_fifth": _r(one_end(0)),
            "error_per_lost_action_last_fifth": _r(one_end(-1)),
        },
    }


def _group(rows: list[dict]) -> dict:
    with_loss = [r for r in rows if r["gap"] is not None]
    errors = [abs(r["error"]) for r in rows]
    return {
        "runs": len(rows),
        "runs_with_a_lost_action": len(with_loss),
        "lost_by_both": _spread([float(r["lost_by_both"]) for r in rows], 2),
        "gap": _spread([r["gap"] for r in with_loss]),
        "abs_gap": _spread([abs(r["gap"]) for r in with_loss]),
        "abs_gap_over_its_chance_deviation": _spread(
            [abs(r["gap_over_its_chance_deviation"]) for r in with_loss], 3
        ),
        "gap_beyond_1.96_chance_deviations": sum(
            abs(r["gap_over_its_chance_deviation"]) > lib.Z for r in with_loss
        ),
        "abs_error": _spread(errors, 3),
        "width": _spread([r["hi"] - r["lo"] for r in rows if math.isfinite(r["hi"])], 3),
        "shown_of_lost_below_rest": sum(r["gap"] < 0 for r in with_loss),
        "shown_of_lost_above_rest": sum(r["gap"] > 0 for r in with_loss),
    }


def from_the_analysis(runs: list[dict]) -> dict:
    """What `confirm.json` alone gives: the identity, the gradient, the pooled shares, and
    the runs that missed beside the runs that covered."""
    rows = [visibility(r) for r in runs]
    worst = max(
        abs(r["error"] - r["error_by_the_identity"])
        for r in rows
        if r["error_by_the_identity"] is not None
    )
    lost = {k: sum(r["lost_by_both"][k] for r in runs) for k in lib.LOST_KEYS}
    missed = [r for r in rows if not r["covers"]]
    covered = [r for r in rows if r["covers"]]
    smallest = min(abs(r["error"]) for r in missed) if missed else None
    by_error = sorted(rows, key=lambda r: -abs(r["error"]))
    rank = {r["run"]: i + 1 for i, r in enumerate(by_error)}
    return {
        "identity": {
            "statement": IDENTITY,
            "runs": len(rows),
            "runs_it_is_defined_on": sum(r["error_by_the_identity"] is not None for r in rows),
            "largest_difference_from_the_recorded_error": _r(worst, 6),
        },
        "shown_by_fifth_of_a_session": position_gradient(runs),
        "pooled": {
            "lost_by_both": lost["actions"],
            "rest": lost["rest"],
            "no_link": lost["no_link"],
            "shown_of_lost": _r(lost["shown_by_end_state"] / lost["actions"]),
            "shown_of_rest": _r(lost["rest_shown"] / lost["rest"]),
            "gap": _r(
                lost["shown_by_end_state"] / lost["actions"] - lost["rest_shown"] / lost["rest"]
            ),
        },
        "chance_deviation": CHANCE,
        "all": _group(rows),
        "missed": _group(missed),
        "covered": _group(covered),
        "covered_runs_with_an_error_at_least_the_smallest_missed": sum(
            abs(r["error"]) >= smallest for r in covered
        )
        if smallest is not None
        else None,
        "runs_missed": [r | {"rank_by_abs_error": rank[r["run"]]} for r in missed],
    }


def split(cells: dict[str, list[int]]) -> dict | None:
    """v_lost - v_rest as mix + within over groups of actions.

    `cells` maps a group to [lost, lost and shown, rest, rest and shown]. None when no
    action was lost, or when some group holds a lost action and no other action, so the
    rate to hold it to is not defined.
    """
    d = sum(c[0] for c in cells.values())
    rest = sum(c[2] for c in cells.values())
    if d == 0 or rest == 0 or any(c[0] and not c[2] for c in cells.values()):
        return None
    mix = within = 0.0
    for lost, lost_shown, other, other_shown in cells.values():
        if not other:
            continue
        rate = other_shown / other
        mix += (lost / d - other / rest) * rate
        if lost:
            within += lost / d * (lost_shown / lost - rate)
    return {"gap": mix + within, "mix": mix, "within": within}


def placed_actions(folder: Path) -> tuple[list[tuple[int, str, bool, bool]], int]:
    """Each action a receiver wrote, once: (fifth of its session, kind, lost by both
    telemetry logs, shown by the end state), and how many could not be placed.

    The place and the two flags are the frozen library's: `shown_by_position`'s rank by
    the time written, `lost_by_both`'s meaning of delivered.
    """
    manifest = json.loads((folder / "manifest.json").read_text())
    env = ENVS[manifest["params"].get("env", "backoffice")]
    loaded = rw.load(folder, env)
    delivered = {o.link_id for o in loaded["obs"] if o.witness != rw.ENV and o.link_id is not None}
    sessions: dict[str, list[tuple[float, str, bool, bool]]] = {}
    unplaced = 0
    for o, seen in lib._written_actions(loaded, env):
        if o.ts is None or o.link_id is None:
            unplaced += 1
            continue
        sessions.setdefault(o.session, []).append((o.ts, o.op, o.link_id not in delivered, seen))
    out = []
    for rows in sessions.values():
        rows.sort(key=lambda row: row[0])
        for i, (_, op, dark, seen) in enumerate(rows):
            out.append((i * lib.POSITION_PARTS // len(rows), op, dark, bool(seen)))
    return out, unplaced


def cells_by(actions: Iterable[tuple[int, str, bool, bool]], which: int) -> dict[str, list[int]]:
    cells: dict[str, list[int]] = {}
    for a in actions:
        c = cells.setdefault(str(a[which]), [0, 0, 0, 0])
        c[0 if a[2] else 2] += 1
        c[1 if a[2] else 3] += a[3]
    return dict(sorted(cells.items()))


def _moved(run: dict, part: float) -> bool:
    """Whether the true count is inside the run's interval once it is moved by `part`
    actions of the point's error."""
    e = run["estimates"][PRIMARY]
    return e["lo"] - part <= run["actions"] <= e["hi"] - part


def _one_split(run: dict, cells: dict[str, list[int]]) -> dict | None:
    s = split(cells)
    lost = run["lost_by_both"]
    if s is None or not lost["rest_shown"]:
        return None
    per_gap = lost["actions"] / (lost["rest_shown"] / lost["rest"])
    return {
        "gap": s["gap"],
        "mix": s["mix"],
        "within": s["within"],
        "error_from_mix": per_gap * s["mix"],
        "error_from_within": per_gap * s["within"],
        "covers_without_mix": _moved(run, per_gap * s["mix"]),
        "covers_without_within": _moved(run, per_gap * s["within"]),
    }


def _over_runs(runs: list[dict], splits: list[dict | None]) -> dict:
    """One way of grouping, over the runs: how much of the gap between runs the mix
    carries, and what moving each interval by one part of its error does to the count of
    runs covered."""
    have = [(r, s) for r, s in zip(runs, splits, strict=True) if s is not None]
    gap = np.array([s["gap"] for _, s in have])
    mix = np.array([s["mix"] for _, s in have])
    within = np.array([s["within"] for _, s in have])
    var = float(gap.var())

    def share(x: np.ndarray) -> float | None:
        return _r(float(np.mean((x - x.mean()) * (gap - gap.mean()))) / var) if var else None

    def corr(x: np.ndarray) -> float | None:
        return _r(float(np.corrcoef(x, gap)[0, 1])) if var and x.var() else None

    missed = [(r, s) for r, s in have if not r["estimates"][PRIMARY]["covers"]]
    covered = [(r, s) for r, s in have if r["estimates"][PRIMARY]["covers"]]
    no_split = [r for r, s in zip(runs, splits, strict=True) if s is None]
    return {
        "runs": len(runs),
        "runs_split": len(have),
        "runs_not_split": {
            "no_action_lost": sum(r["lost_by_both"]["actions"] == 0 for r in no_split),
            "a_group_with_only_lost_actions": sum(
                r["lost_by_both"]["actions"] > 0 for r in no_split
            ),
        },
        "mix": _spread([float(x) for x in mix]),
        "within": _spread([float(x) for x in within]),
        "share_of_the_variance_of_the_gap": {"mix": share(mix), "within": share(within)},
        "correlation_with_the_gap": {"mix": corr(mix), "within": corr(within)},
        "interval_moved": {
            "reading": MOVED,
            "missed_runs": len(missed),
            "missed_that_cover_without_mix": sum(s["covers_without_mix"] for _, s in missed),
            "missed_that_cover_without_within": sum(s["covers_without_within"] for _, s in missed),
            "covered_runs": len(covered),
            "covered_that_miss_without_mix": sum(not s["covers_without_mix"] for _, s in covered),
            "covered_that_miss_without_within": sum(
                not s["covers_without_within"] for _, s in covered
            ),
        },
        "missed": [
            {
                "run": r["run"],
                "gap": _r(s["gap"]),
                "mix": _r(s["mix"]),
                "within": _r(s["within"]),
                "mix_has_the_sign_of_the_gap": s["mix"] * s["gap"] > 0,
                "error": _r(r["estimates"][PRIMARY]["error"], 3),
                "error_from_mix": _r(s["error_from_mix"], 3),
                "error_from_within": _r(s["error_from_within"], 3),
                "covers_without_mix": s["covers_without_mix"],
                "covers_without_within": s["covers_without_within"],
            }
            for r, s in missed
        ],
    }


def _pooled_cells(all_cells: list[dict[str, list[int]]]) -> dict:
    total: dict[str, list[int]] = {}
    for cells in all_cells:
        for key, c in cells.items():
            t = total.setdefault(key, [0, 0, 0, 0])
            for i in range(4):
                t[i] += c[i]
    total = dict(sorted(total.items()))
    d, rest = sum(c[0] for c in total.values()), sum(c[2] for c in total.values())
    s = split(total)
    return {
        "groups": list(total),
        "lost": [c[0] for c in total.values()],
        "rest": [c[2] for c in total.values()],
        "share_of_the_lost": [_r(c[0] / d) for c in total.values()],
        "share_of_the_rest": [_r(c[2] / rest) for c in total.values()],
        "shown_of_lost": [_r(c[1] / c[0]) if c[0] else None for c in total.values()],
        "shown_of_rest": [_r(c[3] / c[2]) if c[2] else None for c in total.values()],
        "gap": _r(s["gap"]) if s else None,
        "mix": _r(s["mix"]) if s else None,
        "within": _r(s["within"]) if s else None,
    }


def from_the_run_folders(
    runs: list[dict], actions_of: Callable[[str], tuple[list[tuple[int, str, bool, bool]], int]]
) -> dict:
    """The split of each run's gap, by fifth of a session and by kind of action."""
    by_place, by_kind, unplaced = [], [], 0
    for r in runs:
        actions, lost_out = actions_of(r["run"])
        unplaced += lost_out
        dark = [a for a in actions if a[2]]
        lost = r["lost_by_both"]
        # The counts must be the frozen library's, or the split is of something else.
        counted = (len(dark), sum(a[3] for a in dark), len(actions) - len(dark))
        if counted != (lost["actions"], lost["shown_by_end_state"], lost["rest"]):
            raise SystemExit(f"{r['run']}: the folder's actions are not the analysis's counts")
        by_place.append(cells_by(actions, 0))
        by_kind.append(cells_by(actions, 1))
    out = {"split": SPLIT, "actions_with_no_time_or_no_id": unplaced}
    for label, all_cells in (("by_fifth_of_a_session", by_place), ("by_kind_of_action", by_kind)):
        splits = [_one_split(r, c) for r, c in zip(runs, all_cells, strict=True)]
        out[label] = {"pooled": _pooled_cells(all_cells)} | _over_runs(runs, splits)
    return out


def folder_sha256(folder: Path) -> str:
    """One hash for a run folder, as `scripts/study5_runs.py --seal` makes it, over every
    file but the `._*` sidecars macOS writes beside a file when a folder is copied. No
    sealed file has such a name and the loader reads none."""
    files = [f for f in folder.rglob("*") if f.is_file() and not f.name.startswith("._")]
    return study5_runs.tree_hash(folder, files)


def sealed_actions(runs_dir: Path, seal: dict) -> Callable[[str], tuple[list, int]]:
    """Reads a run's folder after checking it is the folder that was sealed."""

    def read(name: str) -> tuple[list, int]:
        folder = runs_dir / name
        if folder_sha256(folder) != seal["runs"][name]:
            raise SystemExit(f"{name}: the folder is not the one that was sealed")
        return placed_actions(folder)

    return read


# --- B. a dependence bound beside the registered interval ----------------------------


def pooled_table(run: dict) -> np.ndarray:
    """The run's table summed over planes, as the frozen `estimates` pools it."""
    pooled = np.sum([np.asarray(t) for t in run["tables"].values()], axis=0).astype(np.int64)
    pooled[0] = 0
    return pooled


def _scored(rows: list[dict]) -> dict:
    """Coverage, width and error over runs. An unbounded interval covers, as registered,
    and has no width."""
    n = len(rows)
    covered = sum(r["covers"] for r in rows)
    lo, hi = lib.wilson(covered, n)
    widths = [r["hi"] - r["lo"] for r in rows if math.isfinite(r["hi"])]
    errors = [abs(r["point"] - r["actions"]) for r in rows if math.isfinite(r["point"])]
    return {
        "runs": n,
        "covered": covered,
        "coverage": _r(covered / n),
        "wilson": [_r(lo), _r(hi)],
        "unbounded": n - len(widths),
        "missed_below": sum(r["actions"] > r["hi"] for r in rows),
        "missed_above": sum(r["actions"] < r["lo"] for r in rows),
        "mean_width": _r(statistics.fmean(widths), 3) if widths else None,
        "median_width": _r(statistics.median(widths), 3) if widths else None,
        "mean_abs_error": _r(statistics.fmean(errors), 3) if errors else None,
        "median_abs_error": _r(statistics.median(errors), 3) if errors else None,
    }


def bound_row(run: dict, gamma: float) -> dict:
    e = anchor_bounds(pooled_table(run), gamma=gamma, anchor=ANCHOR)
    return {
        "run": run["run"],
        "actions": run["actions"],
        "point": e.point,
        "lo": e.lo,
        "hi": e.hi,
        "covers": bool(e.lo <= run["actions"] <= e.hi),
    }


def dependence_bounds(runs: list[dict], gammas: Sequence[float] = GAMMAS) -> dict:
    registered = [
        {
            "run": r["run"],
            "actions": r["actions"],
            "point": float(r["estimates"][PRIMARY]["point"]),
            "lo": float(r["estimates"][PRIMARY]["lo"]),
            "hi": float(r["estimates"][PRIMARY]["hi"]),
            "covers": r["estimates"][PRIMARY]["covers"],
        }
        for r in runs
    ]
    missed = {r["run"] for r in registered if not r["covers"]}
    by_gamma = {}
    for g in gammas:
        rows = [bound_row(r, g) for r in runs]
        by_gamma[f"{g:g}"] = _scored(rows) | {
            "gamma": g,
            "of_the_runs_the_registered_interval_missed": {
                "runs": len(missed),
                "covered": sum(r["covers"] for r in rows if r["run"] in missed),
            },
            "missed": sorted(r["run"] for r in rows if not r["covers"]),
        }
    return {
        "post_hoc": True,
        "reading": BOUND,
        "condition": CONDITION,
        "anchor": "the end state",
        "bar": lib.COVERAGE_FLOOR,
        "registered": {"estimator": PRIMARY} | _scored(registered),
        "anchor_bounds": by_gamma,
    }


# --- C. the design effect without the normal approximation ---------------------------


def permuted_rho(
    y: np.ndarray,
    pool: np.ndarray,
    k: np.ndarray,
    per_run: int = study5_runs.SESSIONS,
    permutations: int = PERMUTATIONS,
    seed: int = PERMUTATION_SEED,
) -> tuple[float, np.ndarray]:
    """rho and the rho of each permutation, drawn as `study5_posthoc3.dependence` draws
    them: same generator, same seed, same order."""
    c = post3._centred(np.asarray(y, dtype=float), pool)
    x, ss = post3._design(k, pool, per_run)
    pools = np.unique(pool)
    variance = float((c**2).sum() / sum((pool == p).sum() - 1 for p in pools))
    rho = post3.slope(c, x, ss) / variance if variance > 0 else 0.0
    rng = np.random.default_rng(seed)
    idx = [np.flatnonzero(pool == p) for p in pools]
    permuted = np.empty(permutations)
    for b in range(permutations):
        d = c.copy()
        for i in idx:
            d[i] = c[rng.permutation(i)]
        permuted[b] = post3.slope(d, x, ss) / variance if variance > 0 else 0.0
    return rho, permuted


def order_quantile(sorted_values: np.ndarray, level: float) -> float:
    """The value at rank ceil(level * n) of n sorted values: no interpolation."""
    n = len(sorted_values)
    return float(sorted_values[min(n, max(1, math.ceil(level * n))) - 1])


def quantile_band(sorted_values: np.ndarray, level: float, z: float = lib.Z) -> list[float]:
    """The Monte Carlo band of a quantile: the values at the ranks z binomial deviations
    either side of it."""
    n = len(sorted_values)
    half = z * math.sqrt(n * level * (1 - level))
    lo = min(n, max(1, math.floor(level * n - half)))
    hi = min(n, max(1, math.ceil(level * n + half)))
    return [float(sorted_values[lo - 1]), float(sorted_values[hi - 1])]


def pair_rho(
    y: np.ndarray, pool: np.ndarray, k: np.ndarray, origin: np.ndarray, per_run: int
) -> float | None:
    """rho over the pairs of one pool whose two runs are different runs of the study.

    With `origin` all distinct this is `study5_posthoc3`'s rho. None when the outcome
    does not vary within any pool, or no pair's shared sessions vary.
    """
    c = post3._centred(np.asarray(y, dtype=float), pool)
    pools = np.unique(pool)
    variance = float((c**2).sum() / sum((pool == p).sum() - 1 for p in pools))
    num = den = 0.0
    for p in pools:
        idx = np.flatnonzero(pool == p)
        i, j = np.triu_indices(len(idx), 1)
        a, b = idx[i], idx[j]
        keep = origin[a] != origin[b]
        if not keep.any():
            continue
        a, b = a[keep], b[keep]
        x = k[a, b] / per_run
        x = x - x.mean()
        num += float(x @ (c[a] * c[b]))
        den += float(x @ x)
    if variance <= 0 or den <= 0:
        return None
    return num / den / variance


def bootstrap_rho(
    y: np.ndarray,
    pool: np.ndarray,
    k: np.ndarray,
    per_run: int = study5_runs.SESSIONS,
    bootstraps: int = BOOTSTRAPS,
    seed: int = BOOTSTRAP_SEED,
) -> tuple[np.ndarray, int]:
    """rho on each resample of the runs, drawn with replacement within each pool, and how
    many resamples gave none (counted as rho = 0: no dependence can be read off them)."""
    rng = np.random.default_rng(seed)
    idx = [np.flatnonzero(pool == p) for p in np.unique(pool)]
    out = np.empty(bootstraps)
    undefined = 0
    for b in range(bootstraps):
        take = np.concatenate([rng.choice(i, size=len(i), replace=True) for i in idx])
        rho = pair_rho(y[take], pool[take], k[np.ix_(take, take)], take, per_run)
        if rho is None:
            undefined += 1
            rho = 0.0
        out[b] = rho
    return out, undefined


def _at(rho: float, weight: float, runs: int, share: float) -> dict:
    """The design effect a rho implies, the effective number of runs, and the Wilson
    lower end of the coverage at that number."""
    deff = 1 + max(rho, 0.0) * weight
    return {
        "rho": _r(rho),
        "design_effect": _r(deff, 2),
        "effective_runs": _r(runs / deff, 1),
        "wilson_lo": _r(wilson_lower(share, runs / deff)),
    }


def tail(
    y: np.ndarray,
    pool: np.ndarray,
    k: np.ndarray,
    share: float,
    bearable: float,
    bar: float = lib.COVERAGE_FLOOR,
    per_run: int = study5_runs.SESSIONS,
    permutations: int = PERMUTATIONS,
    bootstraps: int = BOOTSTRAPS,
    permutation_seed: int = PERMUTATION_SEED,
    bootstrap_seed: int = BOOTSTRAP_SEED,
) -> dict:
    """For one outcome: the normal upper limit, the permutation's own, the bootstrap's."""
    runs = len(y)
    weight = float((k / per_run).sum(axis=1).mean())
    rho, permuted = permuted_rho(y, pool, k, per_run, permutations, permutation_seed)
    null = np.sort(permuted)
    sd = float(permuted.std(ddof=1))
    centred = permuted - permuted.mean()
    q_hi, q_lo = order_quantile(null, LEVEL), order_quantile(null, 1 - LEVEL)
    normal = _at(rho + Z * sd, weight, runs, share)
    # Two ways to put the null's own tail in the normal limit's place. The first swaps
    # 1.645 deviations for the null's 95th percentile. The second inverts the test under a
    # shift: the largest rho the estimate is not below the 5th percentile of.
    upper = _at(rho + q_hi, weight, runs, share)
    pivot = _at(rho - q_lo, weight, runs, share)
    boot, undefined = bootstrap_rho(y, pool, k, per_run, bootstraps, bootstrap_seed)
    deff = 1 + np.maximum(boot, 0.0) * weight
    lows = np.array([wilson_lower(share, runs / d) for d in deff])
    quantiles = (0.05, 0.5, 0.95, 0.975)
    boot_upper = _at(float(np.quantile(boot, LEVEL)), weight, runs, share)

    def beside(other: dict) -> dict:
        return {
            "design_effect_normal_minus_this": _r(
                normal["design_effect"] - other["design_effect"], 2
            ),
            "normal_limit_is_the_higher": normal["design_effect"] > other["design_effect"],
        }

    return {
        "runs": runs,
        "mean_shared_weight": _r(weight, 3),
        "estimate": _at(rho, weight, runs, share),
        "normal": {"sd_of_permuted_rho": _r(sd), "z": _r(Z), "upper_95": normal},
        "permutation": {
            "permutations": permutations,
            "seed": permutation_seed,
            "mean": _r(float(permuted.mean())),
            "skewness": _r(float((centred**3).mean() / centred.std() ** 3))
            if centred.std()
            else None,
            "excess_kurtosis": _r(float((centred**4).mean() / centred.std() ** 4 - 3))
            if centred.std()
            else None,
            "distinct_values": int(len(np.unique(np.round(permuted, 12)))),
            "p_one_sided": _r(float((1 + (permuted >= rho).sum()) / (permutations + 1))),
            "percentile_5": _r(q_lo),
            "percentile_95": _r(q_hi),
            "percentile_95_monte_carlo_band": [_r(v) for v in quantile_band(null, LEVEL)],
            "normal_percentile_95": _r(float(permuted.mean()) + Z * sd),
            "upper_95_by_the_null_percentile": upper | beside(upper),
            "upper_95_by_inverting_the_test": pivot | beside(pivot),
        },
        "bootstrap": {
            "resamples": bootstraps,
            "seed": bootstrap_seed,
            "resampled": "runs, with replacement, within each pool; no pair of a run with itself",
            "resamples_with_no_rho": undefined,
            "rho": {f"percentile_{100 * q:g}": _r(float(np.quantile(boot, q))) for q in quantiles},
            "design_effect": {
                f"percentile_{100 * q:g}": _r(float(np.quantile(deff, q)), 2) for q in quantiles
            },
            "effective_runs": {
                f"percentile_{100 * q:g}": _r(float(np.quantile(runs / deff, 1 - q)), 1)
                for q in quantiles
            },
            "effective_runs_note": "the percentile is the design effect's: the 95th is the "
            "effective number of runs at the 95th percentile of the design effect",
            "share_with_design_effect_above_what_the_bound_bears": _r(
                float((deff > bearable).mean())
            ),
            "share_with_wilson_lo_below_the_bar": _r(float((lows < bar).mean())),
            "upper_95": boot_upper | beside(boot_upper),
        },
    }


def design_effect_tail(
    confirm: dict,
    pools: dict[str, list],
    bearable: float,
    posthoc3: dict,
    permutations: int = PERMUTATIONS,
    bootstraps: int = BOOTSTRAPS,
) -> dict:
    plan = {r["run"]: r for r in study5_runs.runs()}
    runs = condition_runs(confirm)
    rows = [plan[r["run"]] for r in runs]
    k = post3.shared_sessions(rows, pools)
    pool = np.array([r["pool"] for r in rows])
    covered = sum(r["estimates"][PRIMARY]["covers"] for r in runs)
    by_outcome = {}
    for label, y in post3.outcomes(runs).items():
        keep = np.array([v is not None for v in y])
        by_outcome[label] = tail(
            np.array([v for v in y if v is not None]),
            pool[keep],
            k[np.ix_(keep, keep)],
            covered / len(runs),
            bearable,
            permutations=permutations,
            bootstraps=bootstraps,
        )
    was = posthoc3["dependence_between_runs"]
    miss = by_outcome["miss"]
    limits = {
        "normal": miss["normal"]["upper_95"],
        "null_percentile": miss["permutation"]["upper_95_by_the_null_percentile"],
        "inverting_the_test": miss["permutation"]["upper_95_by_inverting_the_test"],
        "bootstrap": miss["bootstrap"]["upper_95"],
    }
    return {
        "post_hoc": True,
        "model": MODEL,
        "condition": CONDITION,
        "primary": PRIMARY,
        "runs": len(runs),
        "covered": covered,
        "missed": len(runs) - covered,
        "bar": lib.COVERAGE_FLOOR,
        "design_effect_the_bound_bears": bearable,
        "posthoc3": {
            "file": str(POSTHOC3.relative_to(ROOT)),
            "rho": was["by_outcome"]["miss"]["rho"],
            "sd_of_permuted_rho": was["by_outcome"]["miss"]["sd_of_permuted_rho"],
            "design_effect_upper_95": was["by_outcome"]["miss"]["design_effect_upper_95"],
            "wilson_lo_at_its_upper_limit": was["wilson_lo_at_its_upper_limit"],
        },
        "by_outcome": by_outcome,
        "misses": {
            "upper_95": {
                key: {
                    "design_effect": v["design_effect"],
                    "effective_runs": v["effective_runs"],
                    "wilson_lo": v["wilson_lo"],
                    "above_what_the_bound_bears": v["design_effect"] > bearable,
                    "wilson_lo_below_the_bar": v["wilson_lo"] < lib.COVERAGE_FLOOR,
                }
                for key, v in limits.items()
            },
            "normal_limit_is_the_highest": all(
                limits["normal"]["design_effect"] >= v["design_effect"] for v in limits.values()
            ),
            "normal_limit_is_the_lowest": all(
                limits["normal"]["design_effect"] <= v["design_effect"] for v in limits.values()
            ),
        },
    }


# --- main ----------------------------------------------------------------------------


def summarise(
    confirm: dict,
    pools: dict[str, list],
    posthoc: dict,
    posthoc3: dict,
    runs_dir: Path,
    seal: dict,
) -> dict:
    runs = condition_runs(confirm)
    bearable = posthoc["dependence_between_runs"]["largest_design_effect_at_or_above_the_bar"]
    return {
        "note": NOTE,
        "post_hoc": True,
        "condition": CONDITION,
        "primary": PRIMARY,
        "where_the_error_comes_from": {
            "post_hoc": True,
            "from_the_analysis": from_the_analysis(runs),
            "from_the_run_folders": from_the_run_folders(runs, sealed_actions(runs_dir, seal)),
        },
        "dependence_bounds": dependence_bounds(runs),
        "design_effect_tail": design_effect_tail(confirm, pools, bearable, posthoc3),
    }


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--analysis", type=Path, default=CONFIRM)
    p.add_argument("--runs", type=Path, default=RUNS_DIR)
    p.add_argument("--out", type=Path, default=OUT)
    args = p.parse_args(argv)
    if not args.runs.exists():
        sys.exit(f"no run folders at {args.runs}: they are an asset of release v1.0.0rc1")
    made = summarise(
        json.loads(args.analysis.read_text()),
        study5_runs.load_pools(study5_runs.POOLS_DIR),
        json.loads(POSTHOC.read_text()),
        json.loads(POSTHOC3.read_text()),
        args.runs,
        json.loads(SEAL.read_text()),
    )
    args.out.write_text(json.dumps(made, indent=1) + "\n")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
