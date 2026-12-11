"""The floor, as a thing a table cannot leave out (AGENTS.md rule 5).

Three pieces, none of them an estimator:

- `capture_diagnostics`: what each witness caught of a capture table, what
  only it caught, what it missed of the union (its noncoverage), and how much
  the witnesses overlap. With the true cell 0 it also gives what the union
  missed, which is the gap `union_count` cannot see.
- `compare_to_floor`: read a block of estimator summaries against
  `union_bound` and `union_count`, and say of each method whether it beat the
  floor, said no more than it, or lost to it.
- `require_floor`: raise `FloorOmitted` if a table is about to be rendered
  without the floor rows its source has.

The verdicts are readings of numbers already in an artifact. They were written
after every study was run and are post hoc (docs/DECISIONS.md D125).
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from typing import Any

import numpy as np

from lacuna.histories import WITNESSES, n_witnesses, seen_by

FLOOR = ("trust_trace", "union_count", "union_bound")
AUDITOR = "auditor_count"  # part of the floor only where W4 exists
MCSE_Z = 2.0  # a coverage within 2 MCSE of nominal is read as nominal

BEATS = "beats"
NO_MORE = "says no more"
NOT_WORSE = "under nominal, not below the floor"
LOSES = "loses"


class FloorOmitted(ValueError):
    """A table reports a method without the floor rows it has to be read against."""


def missing_floor(names: Iterable[str], *, auditor: bool = False) -> list[str]:
    have = {n.split("@")[0] for n in names}
    need = FLOOR + ((AUDITOR,) if auditor else ())
    return [n for n in need if n not in have]


def require_floor(names: Iterable[str], where: str, *, auditor: bool = False) -> None:
    """Call with the row names a table is about to print. Raises if the floor is not there."""
    gone = missing_floor(names, auditor=auditor)
    if gone:
        raise FloorOmitted(f"{where}: floor rows omitted: {', '.join(gone)} (AGENTS.md rule 5)")


# --- capture ------------------------------------------------------------------


def capture_diagnostics(counts: np.ndarray, *, truth_known: bool = False) -> dict:
    """Capture and noncoverage of one 2**K table.

    `counts[0]` is read only when `truth_known`; otherwise it is ignored, as
    everywhere else. `f1` and `f2` are the actions seen by exactly one and
    exactly two witnesses. `chao_lower_unseen` is Chao's lower bound on cell 0,
    f1^2 / (2 f2) (bias-corrected form f1(f1-1)/2 when f2 = 0): a bound under
    heterogeneity, not an estimate, and reported for reading only.
    """
    counts = np.asarray(counts)
    k = n_witnesses(counts)
    union = int(counts[1:].sum())
    per: dict[str, dict[str, Any]] = {}
    for w in range(k):
        seen = seen_by(counts, w)
        only = int(counts[1 << w])
        per[WITNESSES[w]] = {
            "seen": seen,
            "only": only,
            "missed_of_union": union - seen,
            "share_of_union": _ratio(seen, union),
        }
    by_depth = [0] * (k + 1)
    for h in range(1, len(counts)):
        by_depth[bin(h).count("1")] += int(counts[h])
    f1, f2 = by_depth[1], by_depth[2] if k >= 2 else 0
    chao = f1 * f1 / (2 * f2) if f2 else f1 * (f1 - 1) / 2
    out = {
        "k": k,
        "union": union,
        "witnesses": per,
        "f1": f1,
        "f2": f2,
        "overlap_fraction": _ratio(union - f1, union),
        "chao_lower_unseen": round(chao, 4),
    }
    if truth_known:
        unseen = int(counts[0])
        n = union + unseen
        out["n_true"] = n
        out["unseen_by_all"] = unseen
        out["union_coverage_of_truth"] = _ratio(union, n)
        for w in range(k):
            per[WITNESSES[w]]["missed_of_truth"] = n - per[WITNESSES[w]]["seen"]
            per[WITNESSES[w]]["share_of_truth"] = _ratio(per[WITNESSES[w]]["seen"], n)
    return out


def _ratio(a: float, b: float) -> float | None:
    return round(a / b, 4) if b else None


def mean_capture(tables: list[np.ndarray]) -> dict:
    """Capture diagnostics averaged over full tables (true cell 0 present) of one K."""
    ds = [capture_diagnostics(t, truth_known=True) for t in tables]
    names = list(ds[0]["witnesses"])

    def mean(get, stat=np.mean) -> float | None:
        vals = [get(d) for d in ds]
        vals = [v for v in vals if v is not None]
        return round(float(stat(vals)), 4) if vals else None

    return {
        "tables": len(ds),
        "k": ds[0]["k"],
        "mean_n_true": mean(lambda d: d["n_true"]),
        "mean_union": mean(lambda d: d["union"]),
        "mean_unseen_by_all": mean(lambda d: d["unseen_by_all"]),
        "share_tables_with_unseen": mean(lambda d: float(d["unseen_by_all"] > 0)),
        "mean_union_coverage_of_truth": mean(lambda d: d["union_coverage_of_truth"]),
        "mean_overlap_fraction": mean(lambda d: d["overlap_fraction"]),
        "mean_f1": mean(lambda d: d["f1"]),
        "mean_f2": mean(lambda d: d["f2"]),
        # median: with f2 = 0 the bound is f1(f1-1)/2, and a few such tables own the mean
        "median_chao_lower_unseen": mean(lambda d: d["chao_lower_unseen"], np.median),
        "share_chao_lower_at_most_unseen": mean(
            lambda d: float(d["chao_lower_unseen"] <= d["unseen_by_all"])
        ),
        "witnesses": {
            w: {
                key: mean(lambda d, w=w, key=key: d["witnesses"][w][key])
                for key in ("seen", "only", "missed_of_union", "missed_of_truth", "share_of_truth")
            }
            for w in names
        },
    }


# --- comparison ---------------------------------------------------------------


def _is_summary(m: object) -> bool:
    return isinstance(m, Mapping) and "coverage" in m


def split_sets(estimators: Mapping[str, Mapping]) -> dict[str, dict[str, Mapping]]:
    """Group `name@witness-set` rows by witness set. Unsuffixed rows go to every set."""
    sets: dict[str, dict[str, Mapping]] = {}
    bare = {}
    for name, m in estimators.items():
        if not _is_summary(m):
            continue
        if "@" in name:
            base, ws = name.split("@", 1)
            sets.setdefault(ws, {})[base] = m
        else:
            bare[name] = m
    if not sets:
        return {"": bare}
    return {ws: {**bare, **rows} for ws, rows in sets.items()}


def _covers_nominal(m: Mapping, nominal: float) -> bool:
    """Within MCSE_Z Monte Carlo standard errors of nominal; where the artifact stores a
    Wilson interval and no MCSE (study 5: runs, not replicates), its upper end."""
    if "coverage_mcse" not in m and "wilson_hi" in m:
        return m["wilson_hi"] >= nominal
    return m["coverage"] + MCSE_Z * m.get("coverage_mcse", 0.0) >= nominal


def against_union_bound(m: Mapping, floor: Mapping | None, nominal: float) -> str:
    """`union_bound` is [n, inf): it covers and gives no upper end. A method beats it by
    giving a finite upper end at least sometimes while covering at nominal; it says no
    more if it never gives one; it loses if it covers less than the floor does and is
    under nominal."""
    if m.get("unbounded_rate") == 1.0:
        return NO_MORE if _covers_nominal(m, nominal) else LOSES
    if _covers_nominal(m, nominal):
        return BEATS
    if floor is not None and m["coverage"] >= floor["coverage"]:
        return NOT_WORSE
    return LOSES


def against_union_count(m: Mapping, floor: Mapping | None) -> str | None:
    """On the point: RMSE against the truth, lower is better. None when either has no
    finite point to score."""
    key = "rmse" if "rmse" in m else "median_abs_error"
    if floor is None or m.get(key) is None or floor.get(key) is None:
        return None
    if m[key] < floor[key]:
        return BEATS
    return LOSES if m[key] > floor[key] else "ties"


KEEP = (
    "coverage",
    "coverage_mcse",
    "wilson_lo",
    "wilson_hi",
    "unbounded_rate",
    "mean_width",
    "bias",
    "rmse",
    "median_abs_error",
    "detects_gap",
)


def compare_to_floor(rows: Mapping[str, Mapping], nominal: float = 0.95) -> dict:
    """One witness set's summaries read against its floor. Never raises on a missing
    floor row: it is listed in `floor_missing`, so the absence is itself reported."""
    floor = {n: rows[n] for n in (*FLOOR, AUDITOR) if _is_summary(rows.get(n))}
    ub, uc = floor.get("union_bound"), floor.get("union_count")
    methods = {}
    for name, m in rows.items():
        if name in floor or not _is_summary(m):
            continue
        methods[name] = {
            **{key: m[key] for key in KEEP if key in m},
            "coverage_minus_union_count": (
                round(m["coverage"] - uc["coverage"], 4) if uc is not None else None
            ),
            "vs_union_bound": against_union_bound(m, ub, nominal),
            "vs_union_count_rmse": against_union_count(m, uc),
        }
    return {
        "floor": {n: {key: m[key] for key in KEEP if key in m} for n, m in floor.items()},
        "floor_missing": [n for n in FLOOR if n not in floor],
        "methods": methods,
        "lost_to_union_bound": sorted(
            n for n, v in methods.items() if v["vs_union_bound"] == LOSES
        ),
    }


def floor_cells(obj: object, path: str = "") -> Iterator[tuple[str, Mapping]]:
    """Every block of estimator summaries in a JSON artifact: a dict with at least two
    values that are summaries (have a `coverage`). Yields (path, block)."""
    if isinstance(obj, Mapping):
        if sum(_is_summary(v) for v in obj.values()) >= 2:
            yield path, obj
            return
        for key, v in obj.items():
            yield from floor_cells(v, f"{path}/{key}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from floor_cells(v, f"{path}[{i}]")
