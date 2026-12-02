#!/usr/bin/env python3
"""Blocks, bursts and loss not at random in the two-list table: what each can explain.

Post hoc; D209. Not registered, no criterion, written knowing every result, and no verdict
depends on it. Nothing registered, sealed or frozen is edited: `artifacts/study5/confirm.json`
is read, and the output is `artifacts/robustness/two-list-blocks-mnar.json`, outside
`artifacts/study5/` (D131).

The objection it answers. D193 (`scripts/two_list_dependence.py`) listed every table of two
lists that are not independent, one action at a time, and its page says what it left out:
blocks, bursts and shared sessions, which the rig has and a multinomial table has not. It
also set one world (every run at the average rates) beside the runs' shares and found that
dependence of the size the record shows does not put the model's figures where the runs'
are. That leaves a reader three questions, and this script takes them without a simulator:

1. `record`: the sealed record again, each scored `s1` run with its own true count, its own
   two margins and its own recorded dispersion. Given a run's margins, the count in both
   lists has Fisher's noncentral hypergeometric law at an odds ratio `psi`, however the
   first list came to lose what it lost (one burst, in the rig). So the number of runs an
   interval should cover, were the lists dependent by `psi` and nothing else, is a sum of
   277 exact probabilities with a Poisson-binomial law, and the record's own count can be
   set against it. The same conditioning gives the record's own estimate of `psi` and a
   dispersion of the runs about it. That is the question "what can dependence explain".
2. `blocks`: tables whose cells move in blocks. Both lists losing whole blocks (the same
   partition) is the multinomial over blocks times the block size, so every table is still
   listed; the first list alone losing whole blocks, and the first list losing one burst
   of a fixed length (what the rig's outage is), are products of binomials.
3. `mnar`: a class of action both lists hold less often (loss not at random: the class is
   not in the table), over shares and strengths; and mixtures of runs, a share of them
   from a world that is worse. A mixture's coverage is the weighted sum of its parts, so
   no new table is listed for it. For each kind of bad run: the share of runs that would
   put `chapman` at the runs' share, and what that share then says of `ll_sa_hom` and of
   the dispersion of the runs' conditional statistic, which the record also holds.

The floor is in every block (`union_bound`, `union_count`, the first list's count as
`trust_trace`), with `lacuna.floor.against_union_bound`'s reading (AGENTS.md rule 5).

A table's verdict is `verdict_tables`: `two_list_exact_coverage.verdicts`' closed form on a
list of tables instead of a grid, with every table it does not settle handed to the library
function. `validation` in the artifact compares it with that function on whole grids, and
with the sealed record: the covers flag of `ll_sa_hom`, `chapman_te` and `union_count` on
each run's own table, at the run's recorded dispersion.

What it does not do. It tries no other interval and changes no estimator. A run's
dispersion is taken as recorded and held fixed while the table varies; the registered
estimator estimates it from sessions, so the conditional figures for `ll_sa_hom` at the
recorded dispersion are not the estimator's own law. Runs are taken as independent. The
grids were chosen by the author of D209 after every result was known.

    PYTHONPATH=src uv run python scripts/two_list_blocks_mnar.py            # writes both
    PYTHONPATH=src uv run python scripts/two_list_blocks_mnar.py --check    # compares
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import two_list_dependence as td  # noqa: E402
import two_list_exact_coverage as tl  # noqa: E402

from lacuna import floor  # noqa: E402
from lacuna.estimators import baselines, loglinear  # noqa: E402

D183 = ROOT / "artifacts" / "robustness" / "two-list-exact-coverage.json"
D193 = ROOT / "artifacts" / "robustness" / "two-list-dependence.json"
OUT = ROOT / "artifacts" / "robustness" / "two-list-blocks-mnar.json"
PAGE = ROOT / "docs" / "TWO-LIST-BLOCKS-MNAR.md"
PINNED = (*td.PINNED, "scripts/two_list_dependence.py")
NOMINAL, BAR, DIGITS = tl.NOMINAL, tl.BAR, tl.DIGITS
CENTRAL = 0.95  # the central share of a Poisson-binomial count a record is set against
Z = 1.96
# The design. Chosen by the author of D209 after the results of every study were known.
RECORD_PSI = (0.8, 0.9, 0.95, 1.0, 1.05, 1.1, 1.15, 1.2, 1.3, 1.5, 2.0)
BLOCK_SIZES = (1, 2, 3, 4, 6, 9)
BLOCK_PSI = (1.0, 1.2)
FIRST_LIST_BLOCKS = (1, 3, 9, 37)  # divisors of study 5's median count
MNAR_SHARES = (0.005, 0.01, 0.02, 0.03, 0.05, 0.08)
MNAR_STRENGTHS = (0.25, 0.5, 0.75, 1.0)  # how much of both rates the class loses
MIXTURE_PSI = (1.5, 2.0, 3.0)
MIXTURE_MNAR = ((0.05, 0.5), (0.05, 1.0), (0.08, 1.0))
MIXTURE_BLOCKS = (3, 9)  # with N = 333, so the mixture is of runs of one true count
VALIDATE_N = (9, 14, 24)
ESTIMATORS = ("ll_sa_hom", "anchor_g1", "chapman")


# --- tables and their verdicts ---------------------------------------------------


def verdict_tables(n_true: int, a, b, m, phi: float, look: tl.Lookup) -> dict:
    """`tl.verdicts` on arrays of tables (a first only, b second only, m both), any shape.

    Per estimator: (covered, ends below the true count, undecided). The arithmetic is
    that function's, line for line; `validation` holds the two to each other.
    """
    a, b, m = (np.asarray(v, dtype=np.int64) for v in (a, b, m))
    n = a + b + m
    out = {}
    na, nb = a + m, b + m
    point = (na + 1) * (nb + 1) / (m + 1) - 1
    var = (na + 1) * (nb + 1) * (na - m) * (nb - m) / ((m + 1) ** 2 * (m + 2))
    half = baselines.Z * np.sqrt(var)
    lo, hi = np.maximum(n, point - half), np.maximum(n, point + half)
    edge = (np.abs(lo - n_true) < 1e-9) | (np.abs(hi - n_true) < 1e-9)
    out["chapman"] = ((lo <= n_true) & (n_true <= hi), hi < n_true, edge)

    none = m == 0  # no action in both lists: the library returns [n, no upper end]
    ms = np.where(none, 1, m)
    cap = loglinear.CAP_RATIO * n
    z0 = a * b / ms
    capped = n + z0 > cap
    start = np.clip(np.rint(n + z0).astype(np.int64), n, cap)

    def ll(x):
        return look.lg[x] - look.lg[x - n] + look.xlx[x - na] + look.xlx[x - nb] - 2 * look.xlx[x]

    best_ll = np.full(n.shape, -np.inf)
    best_x = np.zeros(n.shape, dtype=np.int64)
    for d in (-2, -1, 0, 1, 2):
        x = np.clip(start + d, n, cap)
        v = ll(x)
        better = v > best_ll
        best_ll = np.where(better, v, best_ll)
        best_x = np.where(better, x, best_x)
    past_cap = n_true > cap
    at = np.where(past_cap, cap, n_true)
    margin = ll(at) - (best_ll - loglinear.CHI2_1_95 * phi / 2)
    inside = margin >= 0
    below = ~inside & (best_x < n_true)
    undecided = past_cap | (np.abs(margin) < tl.KNIFE)
    out["ll_sa_hom"] = (
        none | capped | inside,
        ~none & ~capped & below,
        ~none & undecided & ~capped,
    )
    out["anchor_g1"] = (
        none | np.where(capped, inside | below, inside),
        ~none & ~capped & below,
        ~none & undecided,
    )
    return out


def settled(n_true: int, a, b, m, phi: float, look: tl.Lookup, names=ESTIMATORS) -> dict:
    """Per estimator (covered, ends below), every undecided table sent to the library."""
    v = verdict_tables(n_true, a, b, m, phi, look)
    out = {"sent_to_the_library": 0}
    for e in names:
        cov, below, und = (np.array(x, dtype=bool) for x in v[e])
        cov, below = cov & ~und, below & ~und
        for i in np.flatnonzero(und):
            c, bl = tl._slow(e, int(a[i]), int(b[i]), int(m[i]), n_true, phi)
            cov[i], below[i] = c, bl
            out["sent_to_the_library"] += 1
        out[e] = (cov, below)
    return out


class Tables:
    """Every table of a true count `n` whose three cells are multiples of `step`, with the
    verdicts of each dispersion asked for, made once and kept."""

    def __init__(self, n: int, step: int = 1):
        if n % step:
            raise ValueError(f"{n} is not a whole number of blocks of {step}")
        self.n, self.step, self.units = n, step, n // step
        k = self.units
        aa, bb, mm = [], [], []
        for m in range(k + 1):
            r = k - m
            a = np.repeat(np.arange(r + 1), r + 1)
            b = np.tile(np.arange(r + 1), r + 1)
            keep = a + b <= r
            aa.append(a[keep])
            bb.append(b[keep])
            mm.append(np.full(int(keep.sum()), m))
        # in blocks
        self.ua, self.ub, self.um = (np.concatenate(x).astype(np.int64) for x in (aa, bb, mm))
        self.a, self.b, self.m = self.ua * step, self.ub * step, self.um * step
        self.z = n - self.a - self.b - self.m
        self.look = tl.Lookup(loglinear.CAP_RATIO * n + 3)
        self._verdicts: dict[float, dict] = {}
        self._stat = None

    def verdicts(self, phi: float) -> dict:
        if phi not in self._verdicts:
            names = ESTIMATORS if phi == 1.0 else ("ll_sa_hom",)
            self._verdicts[phi] = settled(self.n, self.a, self.b, self.m, phi, self.look, names)
        return self._verdicts[phi]

    def statistic(self):
        """The count in both lists less what independence gives it, over the hypergeometric
        standard deviation given the two margins and the true count; and where that is
        defined."""
        if self._stat is None:
            n, n1, n2 = self.n, self.a + self.m, self.b + self.m
            var = n1 * n2 * (n - n1) * (n - n2) / (n * n * (n - 1))
            ok = var > 0
            z = np.where(ok, (self.m - n1 * n2 / n) / np.sqrt(np.where(ok, var, 1.0)), 0.0)
            self._stat = (z, ok)
        return self._stat


def _lbinom(look: tl.Lookup, k, n, p: float):
    """log of the binomial probability of `k` of `n` at rate `p`, arrays; 0 < p < 1."""
    return look.lg[n] - look.lg[k] - look.lg[n - k] + k * math.log(p) + (n - k) * math.log(1 - p)


def law_multinomial(t: Tables, c: list[float]) -> np.ndarray:
    """Blocks of `t.step` actions, each block in one of the four cells with probabilities
    `c` (neither, first only, second only, both)."""
    if min(c) <= 0 or abs(sum(c) - 1) > 1e-12:
        raise ValueError(f"not four positive cell probabilities: {c}")
    lg, k = t.look.lg, t.units
    uz = k - t.ua - t.ub - t.um
    return np.exp(
        lg[k] - lg[t.ua] - lg[t.ub] - lg[t.um] - lg[uz]
        + uz * math.log(c[0]) + t.ua * math.log(c[1]) + t.ub * math.log(c[2])
        + t.um * math.log(c[3])
    )  # fmt: skip


def law_first_list_blocks(t: Tables, size: int, c: list[float]) -> np.ndarray:
    """The first list keeps or loses whole blocks of `size` actions, each block kept with
    the first margin of `c`; the second list holds each action on its own, at the rate
    `c` gives it among the actions the first list holds and among those it lost."""
    if t.step != 1 or t.n % size:
        raise ValueError("needs every table of a whole number of blocks")
    p1 = c[1] + c[3]
    n1 = t.a + t.m
    whole = n1 % size == 0
    k = np.where(whole, n1 // size, 0)
    n1s = k * size
    ms, bs = np.minimum(t.m, n1s), np.minimum(t.b, t.n - n1s)
    logp = (
        _lbinom(t.look, k, t.n // size, p1)
        + _lbinom(t.look, ms, n1s, c[3] / p1)
        + _lbinom(t.look, bs, t.n - n1s, c[2] / (1 - p1))
    )
    return np.where(whole, np.exp(logp), 0.0)


def law_one_burst(t: Tables, lost: int, q_held: float, q_lost: float) -> np.ndarray:
    """The first list loses exactly `lost` actions (one burst) and holds the rest; the
    second list holds each action on its own, at `q_held` among the actions the first
    list holds and `q_lost` among the burst."""
    if t.step != 1 or not 0 < lost < t.n:
        raise ValueError("needs every table and a burst shorter than the run")
    n1 = t.n - lost
    on = (t.a + t.m) == n1
    ms, bs = np.where(on, t.m, 0), np.where(on, t.b, 0)
    logp = _lbinom(t.look, ms, n1, q_held) + _lbinom(t.look, bs, lost, q_lost)
    return np.where(on, np.exp(logp), 0.0)


def evaluate(t: Tables, p: np.ndarray, phis: dict[str, float]) -> dict:
    """One world: the law `p` over `t`'s tables. `phis` names the dispersions `ll_sa_hom`
    is cut at beside 1 (the key is the suffix of the row's name)."""
    total = float(p.sum())
    hidden = t.z.astype(float)
    short = (t.n - t.a - t.m).astype(float)  # what the first list alone is short of
    out = {
        "n": t.n,
        "block_size": t.step,
        "total_mass_error": float(f"{abs(total - 1):.1e}"),
        "mean_hidden_from_both": round(float(p @ hidden), 2),
    }

    def three(cov, below) -> dict:
        c, bl = float(p[cov].sum()), float(p[below].sum())
        return {
            "coverage": round(c, DIGITS),
            "ends_below_the_true_count": round(bl, DIGITS),
            "starts_above_the_true_count": round(max(0.0, total - c - bl), DIGITS),
        }

    v1 = t.verdicts(1.0)
    for e in ESTIMATORS:
        out[e] = three(*v1[e])
    for suffix, phi in phis.items():
        out[f"ll_sa_hom_{suffix}"] = three(*t.verdicts(phi)["ll_sa_hom"]) | {"phi": phi}

    def flr(miss, covers: float | None, unbounded: float) -> dict:
        return {
            "coverage": round(float(p[miss == 0].sum()) if covers is None else covers, DIGITS),
            "unbounded_rate": unbounded,
            "bias": round(-float(p @ miss), 4),
            "rmse": round(math.sqrt(float(p @ (miss * miss))), 4),
        }

    out["trust_trace"] = flr(short, None, 0.0)
    out["union_count"] = flr(hidden, None, 0.0)
    out["union_bound"] = flr(hidden, 1.0, 1.0)
    out["against_union_bound"] = {
        e: floor.against_union_bound(out[e], out["union_bound"], NOMINAL)
        for e in out
        if e in ESTIMATORS or e.startswith("ll_sa_hom_")
    }
    z, ok = t.statistic()
    w = float(p[ok].sum())
    mean = float(p[ok] @ z[ok]) / w
    out["conditional_statistic"] = {
        "defined_mass": round(w, DIGITS),
        "mean": round(mean, 4),
        "mean_square": round(float(p[ok] @ (z[ok] ** 2)) / w, 4),
    }
    return out


# --- part 1: the sealed record, run by run ---------------------------------------


def run_tables(confirm: dict) -> list[dict]:
    """Per scored `s1` run: the true count, the two margins, the count in both, the
    recorded dispersion and the recorded covers flags."""
    rows = []
    for r in confirm["runs"]:
        if r["condition"] != tl.CONDITION:
            continue
        lb, est = r["lost_by_both"], r["estimates"]
        n1, both = lb["rest"], lb["rest_shown"]
        n2 = both + lb["shown_by_end_state"]
        if lb["actions"] + n1 != r["actions"] or lb["no_link"]:
            raise SystemExit(f"{r['run']}: the record's cells do not add up to its actions")
        rows.append(
            {
                "run": r["run"],
                "n": r["actions"],
                "n1": n1,
                "n2": n2,
                "both": both,
                "phi": est["ll_sa_hom"]["detail"]["phi"],
                "covers": {
                    "ll_sa_hom": est["ll_sa_hom"]["covers"],
                    "chapman": est["chapman_te"]["covers"],
                    "union_count": est["union_count"]["covers"],
                    "union_bound": est["union_bound"]["covers"],
                    "trust_trace": est["trust_trace"]["covers"],
                },
                "by_op": r["shown_by_op"],
            }
        )
    return rows


def poisson_binomial(ps: list[float]) -> np.ndarray:
    pmf = np.zeros(len(ps) + 1)
    pmf[0] = 1.0
    for i, p in enumerate(ps):
        pmf[1 : i + 2] = pmf[1 : i + 2] * (1 - p) + pmf[: i + 1] * p
        pmf[0] *= 1 - p
    return pmf


def _count_against(ps: list[float], observed: int) -> dict:
    """The record's count of covered runs beside the law of that count, were each run
    covered with its own probability and the runs independent."""
    pmf = poisson_binomial(ps)
    cdf = np.cumsum(pmf)
    tail = (1 - CENTRAL) / 2
    lo = int(np.searchsorted(cdf, tail - 1e-12))
    hi = int(np.searchsorted(cdf, 1 - tail - 1e-12))
    return {
        "expected": round(math.fsum(ps), 2),
        "central_range": [lo, hi],
        "observed": observed,
        "where": "below" if observed < lo else "above" if observed > hi else "inside",
        "chance_of_at_most_the_observed": round(float(cdf[observed]), 4),
        "chance_of_at_least_the_observed": round(
            float(1 - cdf[observed - 1]) if observed else 1.0, 4
        ),
    }


def _one_outage(schedule: list[dict]) -> bool:
    """Both collectors killed at one moment and started at one later moment, and no more."""
    kills = [s for s in schedule if s["action"] == "kill"]
    starts = [s for s in schedule if s["action"] == "start"]
    return (
        len(schedule) == 4
        and len(kills) == len(starts) == 2
        and len({s["at_s"] for s in kills}) == len({s["at_s"] for s in starts}) == 1
        and {s["service"] for s in kills} == {s["service"] for s in starts}
        and kills[0]["at_s"] < starts[0]["at_s"]
    )


class Run:
    """One run given its margins: every count in both lists that they allow, each one's
    verdicts, and the count's law at any odds ratio."""

    def __init__(self, row: dict):
        self.row = row
        n, n1, n2 = row["n"], row["n1"], row["n2"]
        self.m = np.arange(max(0, n1 + n2 - n), min(n1, n2) + 1)
        self.a, self.b = n1 - self.m, n2 - self.m
        look = tl.Lookup(loglinear.CAP_RATIO * n + 3)
        lg = look.lg
        self.base = (
            lg[n1] - lg[self.m] - lg[n1 - self.m]
            + lg[n - n1] - lg[n2 - self.m] - lg[n - n1 - n2 + self.m]
        )  # fmt: skip
        own = settled(n, self.a, self.b, self.m, row["phi"], look, ("ll_sa_hom",))
        one = settled(n, self.a, self.b, self.m, 1.0, look)
        self.sent = own["sent_to_the_library"] + one["sent_to_the_library"]
        self.cov = {
            "ll_sa_hom_at_the_runs_dispersion": own["ll_sa_hom"][0],
            "ll_sa_hom_at_dispersion_1": one["ll_sa_hom"][0],
            "chapman": one["chapman"][0],
            "union_count": self.a + self.b + self.m == n,
            "first_list_count": np.full(self.m.shape, n1 == n),
            "union_bound": np.full(self.m.shape, True),
        }
        self.at = int(row["both"] - self.m[0])

    def law(self, psi: float) -> np.ndarray:
        w = self.base + self.m * math.log(psi)
        w = np.exp(w - w.max())
        return w / w.sum()

    def moments(self, psi: float) -> tuple[float, float]:
        p = self.law(psi)
        mean = float(p @ self.m)
        return mean, float(p @ (self.m - mean) ** 2)


COVERS_AS = {
    "ll_sa_hom_at_the_runs_dispersion": "ll_sa_hom",
    "ll_sa_hom_at_dispersion_1": None,  # the record holds no such interval
    "chapman": "chapman",
    "union_count": "union_count",
    "union_bound": "union_bound",
    # The first list here is "some telemetry log"; the record's `trust_trace` is the trace
    # alone, another count, so the record holds no flag for this row. Its own is the
    # `trust_trace` of every row of `at`.
    "first_list_count": None,
}


def _bisect(f, lo: float, hi: float) -> float:
    """The root of a monotone `f` between `lo` and `hi`, on the log scale."""
    flo = f(lo)
    if flo * f(hi) > 0:
        raise SystemExit("no root between the ends given")
    a, b = math.log(lo), math.log(hi)
    for _ in range(60):
        mid = (a + b) / 2
        if f(math.exp(mid)) * flo > 0:
            a = mid
        else:
            b = mid
    return math.exp((a + b) / 2)


def _at_psi(runs: list[Run], psi: float) -> dict:
    total = sum(r.row["both"] for r in runs)
    traced = sum(r.row["covers"]["trust_trace"] for r in runs)
    mom = [r.moments(psi) for r in runs]
    mean, var = math.fsum(m for m, _ in mom), math.fsum(v for _, v in mom)
    zs = [(r.row["both"] - m) / math.sqrt(v) for r, (m, v) in zip(runs, mom, strict=True) if v > 0]
    out = {
        "psi": round(psi, 4),
        "both_lists_expected": round(mean, 2),
        "both_lists_observed": total,
        "z_of_the_total": round((total - mean) / math.sqrt(var), 3),
        "runs_with_a_statistic": len(zs),
        "mean_of_the_runs_statistics": round(statistics.fmean(zs), 4),
        # About 1 if the runs are draws at this one odds ratio, one action at a time.
        "mean_square_of_the_runs_statistics": round(statistics.fmean(z * z for z in zs), 4),
    }
    for name in COVERS_AS:
        ps = [float(r.law(psi) @ r.cov[name]) for r in runs]
        observed = sum(r.row["covers"][COVERS_AS[name]] for r in runs) if COVERS_AS[name] else None
        if observed is None:
            out[name] = {
                "expected": round(math.fsum(ps), 2),
                "runs": len(ps),
                "coverage": round(math.fsum(ps) / len(ps), DIGITS),
            }
            continue
        out[name] = _count_against(ps, observed) | {
            "runs": len(ps),
            "coverage": round(math.fsum(ps) / len(ps), DIGITS),
        }
        if name == "union_bound":
            out[name]["unbounded_rate"] = 1.0
    # The record's own, the same at every odds ratio: the trace alone is not a list of
    # this table, so it has no law here.
    out["trust_trace"] = {
        "runs": len(runs),
        "observed": traced,
        "coverage": round(traced / len(runs), DIGITS),
        "as_recorded": True,
    }
    return out


def record(confirm: dict) -> dict:
    rows = run_tables(confirm)
    runs = [Run(r) for r in rows]
    # The reading of the record, held to the record: each run's own table.
    agree = {
        name: sum(bool(r.cov[name][r.at]) == r.row["covers"][key] for r in runs)
        for name, key in COVERS_AS.items()
        if key
    }
    total = sum(r["both"] for r in rows)

    def excess(psi: float) -> float:
        return math.fsum(r.moments(psi)[0] for r in runs) - total

    def zed(psi: float, target: float) -> float:
        mom = [r.moments(psi) for r in runs]
        return (total - math.fsum(m for m, _ in mom)) / math.sqrt(
            math.fsum(v for _, v in mom)
        ) - target

    hat = _bisect(excess, 0.2, 5.0)
    lo = _bisect(lambda p: zed(p, Z), 0.2, 5.0)
    hi = _bisect(lambda p: zed(p, -Z), 0.2, 5.0)
    grid = sorted({*RECORD_PSI, round(hat, 4), round(lo, 4), round(hi, 4)})
    at = [_at_psi(runs, psi) for psi in grid]
    at_hat = next(x for x in at if x["psi"] == round(hat, 4))
    count = len(runs)
    # The margins' own spread over the runs, against one rate for every run and one action
    # at a time. Runs that differ in rate and blocks within a run both raise it; run
    # totals cannot tell the two apart.
    acts = sum(r["n"] for r in rows)
    spread = {}
    for key, label in (("n1", "first_list"), ("n2", "second_list")):
        p = sum(r[key] for r in rows) / acts
        spread[label] = {
            "pooled_rate": round(p, 4),
            "variance_over_binomial": round(
                sum((r[key] - r["n"] * p) ** 2 / (r["n"] * p * (1 - p)) for r in rows)
                / (count - 1),
                4,
            ),
        }
    ops: dict[str, list[int]] = {}
    for r in rows:
        for op, (n_op, shown) in r["by_op"].items():
            o = ops.setdefault(op, [0, 0, 0, 0, 0])
            o[0] += n_op
            o[1] += shown
            o[2] += 1
            o[3] += shown == n_op
            o[4] += shown == 0
    lost = [(r["n"] - r["n1"]) / r["n"] for r in rows]
    inside = {
        name: [x["psi"] for x in at if x[name]["where"] == "inside"]
        for name in ("ll_sa_hom_at_the_runs_dispersion", "chapman")
    }
    in_interval = [x["psi"] for x in at if round(lo, 4) <= x["psi"] <= round(hi, 4)]
    return {
        "condition": tl.CONDITION,
        "runs": count,
        "runs_whose_first_list_lost_nothing": sum(r["n1"] == r["n"] for r in rows),
        "share_lost_by_the_first_list_quartiles": [
            round(v, 4) for v in statistics.quantiles(lost, n=4)
        ],
        "runs_whose_schedule_is_one_outage": sum(
            _one_outage(r["schedule"]) for r in confirm["runs"] if r["condition"] == tl.CONDITION
        ),
        "tables_sent_to_the_library": sum(r.sent for r in runs),
        "recorded_dispersion": {
            "runs_above_1": sum(r["phi"] > 1 for r in rows),
            "median": round(statistics.median(r["phi"] for r in rows), 4),
        },
        "the_reading_agrees_with_the_record_in": agree,
        "conditional_odds_ratio": round(hat, 4),
        "conditional_odds_ratio_interval": [round(lo, 4), round(hi, 4)],
        "dispersion_at_the_conditional_odds_ratio": at_hat["mean_square_of_the_runs_statistics"],
        # The standard error of a mean of squares of standard normal draws: a rough scale.
        "dispersion_rough_standard_error": round(math.sqrt(2 / at_hat["runs_with_a_statistic"]), 4),
        "margins_spread": spread,
        "second_list_by_op": {
            op: {
                "actions": v[0],
                "shown": v[1],
                "rate": round(v[1] / v[0], 4),
                "runs": v[2],
                "runs_all_shown": v[3],
                "runs_none_shown": v[4],
            }
            for op, v in sorted(ops.items())
        },
        "at": at,
        "odds_ratios_where_the_record_count_is_inside": inside,
        "odds_ratios_inside_the_conditional_interval": in_interval,
        "odds_ratios_that_fit_all_three": sorted(
            set(in_interval)
            & set(inside["chapman"])
            & set(inside["ll_sa_hom_at_the_runs_dispersion"])
        ),
    }


# --- validation ------------------------------------------------------------------


def validation(n_s5: int, phi: float) -> dict:
    """`verdict_tables` against `tl.verdicts`, whole grids: every table of three small
    true counts, and every table of study 5's count at a few counts in both lists."""
    compared = differ = 0

    def grid(n: int, m: int, ph: float, look: tl.Lookup) -> None:
        nonlocal compared, differ
        a0, b0, valid, theirs = tl.verdicts(n, m, ph, look)
        a = np.broadcast_to(a0, valid.shape)[valid]
        b = np.broadcast_to(b0, valid.shape)[valid]
        mine = verdict_tables(n, a, b, np.full(a.shape, m), ph, look)
        for e in ESTIMATORS:
            for x, y in zip(mine[e], theirs[e], strict=True):
                y = np.broadcast_to(y, valid.shape)[valid]
                compared += int(y.size)
                differ += int((np.asarray(x, dtype=bool) != y).sum())

    for n in VALIDATE_N:
        look = tl.Lookup(loglinear.CAP_RATIO * n + 3)
        for m in range(n + 1):
            for ph in (1.0, phi):
                grid(n, m, ph, look)
    look = tl.Lookup(loglinear.CAP_RATIO * n_s5 + 3)
    for m in (0, 1, 40, 167, 250, n_s5 - 1, n_s5):
        for ph in (1.0, phi):
            grid(n_s5, m, ph, look)
    return {
        "small_true_counts": list(VALIDATE_N),
        "verdicts_compared_with_the_grid_function": compared,
        "verdicts_that_differ": differ,
    }


# --- parts 2 and 3 ---------------------------------------------------------------


def observed_floor(confirm: dict) -> dict:
    """The floor's shares in the same runs, as recorded, beside the two D183 reads."""
    rows = run_tables(confirm)
    out = {}
    for name in ("trust_trace", "union_count", "union_bound"):
        covered = sum(r["covers"][name] for r in rows)
        out[name] = {
            "runs": len(rows),
            "covered": covered,
            "coverage": round(covered / len(rows), 4),
        }
    out["union_bound"]["unbounded_rate"] = 1.0
    return out


def mnar_tipping(mnar: list[dict]) -> list[dict]:
    """Per interval and strength: the first share of the grid under nominal, and under
    the bar. Rows, not a block keyed by interval: it is not a table of estimators."""
    out = []
    for e in ("ll_sa_hom", "ll_sa_hom_scaled", "chapman"):
        for strength in MNAR_STRENGTHS:
            rows = [r for r in mnar if r["strength"] == strength]
            out.append(
                {
                    "interval": e,
                    "strength": strength,
                    "first_share_under_nominal": next(
                        (r["share"] for r in rows if r[e]["coverage"] < NOMINAL), None
                    ),
                    "first_share_under_the_bar": next(
                        (r["share"] for r in rows if r[e]["coverage"] < BAR), None
                    ),
                }
            )
    return out


def _nearest(n: int, size: int) -> int:
    return size * int(n / size + 0.5)


def build(progress=None) -> dict:
    say = progress or (lambda *_: None)
    confirm = json.loads(tl.CONFIRM.read_text())
    world = tl.study5_world(confirm)
    n, p1, p2, phi = world["n"], world["p_logs"], world["p_state"], world["phi_median"]
    say("the record, run by run")
    rec = record(confirm)
    psi_rec = rec["conditional_odds_ratio"]
    say("validation")
    val = validation(n, phi)
    full = Tables(n)
    med = {"scaled": phi}

    say("blocks in both lists")
    both = []
    for size in BLOCK_SIZES:
        t = full if size == 1 else Tables(_nearest(n, size), size)
        for psi in (*BLOCK_PSI, psi_rec):
            phis = med | ({"scaled_by_the_block": float(size)} if size > 1 else {})
            row = {"name": f"both_lists_blocks_of_{size}_psi_{psi}", "psi": psi}
            both.append(row | evaluate(t, law_multinomial(t, td.cells(p1, p2, psi)), phis))
            say(f"  blocks of {size}, psi = {psi}")
    say("blocks in the first list alone")
    first = []
    for size in FIRST_LIST_BLOCKS:
        for psi in (*BLOCK_PSI, psi_rec):
            row = {"name": f"first_list_blocks_of_{size}_psi_{psi}", "psi": psi}
            p = law_first_list_blocks(full, size, td.cells(p1, p2, psi))
            first.append(row | evaluate(full, p, med) | {"block_size": size})
            say(f"  blocks of {size}, psi = {psi}")
    say("one burst")
    burst = []
    for share in rec["share_lost_by_the_first_list_quartiles"]:
        lost = max(1, round(n * share))
        for psi in (*BLOCK_PSI, psi_rec):
            c = td.cells(1 - lost / n, p2, psi)
            row = {"name": f"one_burst_of_{lost}_psi_{psi}", "psi": psi, "burst": lost}
            p = law_one_burst(full, lost, c[3] / (c[1] + c[3]), c[2] / (c[0] + c[2]))
            burst.append(row | evaluate(full, p, med))
            say(f"  burst of {lost}, psi = {psi}")

    say("a class both lists hold less often")
    mnar = []
    for strength in MNAR_STRENGTHS:
        for share in MNAR_SHARES:
            keep = 1 - strength
            spec = [(share, p1 * keep, p2 * keep), (1 - share, p1, p2)]
            c = td.mixed(spec)
            row = {
                "name": f"class_share_{share}_loses_{strength}",
                "share": share,
                "strength": strength,
                "odds_ratio": round(td.odds_ratio(c), 4),
                "target_over_truth": round((c[1] + c[3]) * (c[2] + c[3]) / c[3], 4),
            }
            mnar.append(row | evaluate(full, law_multinomial(full, c), med))
            say(f"  share {share}, strength {strength}")
    tipping = mnar_tipping(mnar)

    say("mixtures of runs")
    base = {"name": "independent"} | evaluate(
        full, law_multinomial(full, td.cells(p1, p2, 1.0)), med
    )
    kinds = []
    for psi in MIXTURE_PSI:
        kinds.append(
            {"name": f"odds_ratio_{psi}"}
            | evaluate(full, law_multinomial(full, td.cells(p1, p2, psi)), med)
        )
    for share, strength in MIXTURE_MNAR:
        kinds.append(next(r for r in mnar if r["share"] == share and r["strength"] == strength))
    for size in MIXTURE_BLOCKS:
        kinds.append(next(r for r in both if r["block_size"] == size and r["psi"] == 1.0))
    obs = world["observed"] | observed_floor(confirm)
    target = obs["chapman_te"]["coverage"]
    stat = rec["at"][[x["psi"] for x in rec["at"]].index(1.0)]
    mixtures = []
    for k in kinds:
        gap = base["chapman"]["coverage"] - k["chapman"]["coverage"]
        share = (base["chapman"]["coverage"] - target) / gap if gap > 0 else None
        row = {"bad_runs": k["name"], "bad_runs_chapman": k["chapman"]["coverage"]}
        if share is None or not 0 <= share <= 1:
            mixtures.append(row | {"share_of_bad_runs": None})
            continue

        def mix(f, share=share, k=k):
            return (1 - share) * f(base) + share * f(k)

        figures = {
            "chapman": mix(lambda r: r["chapman"]["coverage"]),
            "ll_sa_hom": mix(lambda r: r["ll_sa_hom"]["coverage"]),
            "ll_sa_hom_scaled": mix(lambda r: r["ll_sa_hom_scaled"]["coverage"]),
            "union_count": mix(lambda r: r["union_count"]["coverage"]),
        }
        lo_w, hi_w = obs["ll_sa_hom"]["wilson_lo"], obs["ll_sa_hom"]["wilson_hi"]
        mixtures.append(
            row
            | {
                "share_of_bad_runs": round(share, 4),
                "mixture_covers": {e: round(v, DIGITS) for e, v in figures.items()},
                "mixture_union_bound_covers": 1.0,
                "ll_sa_hom_against_the_runs": td._where(figures["ll_sa_hom"], lo_w, hi_w),
                "ll_sa_hom_scaled_against_the_runs": td._where(
                    figures["ll_sa_hom_scaled"], lo_w, hi_w
                ),
                "statistic_mean": round(mix(lambda r: r["conditional_statistic"]["mean"]), 4),
                "statistic_mean_square": round(
                    mix(lambda r: r["conditional_statistic"]["mean_square"]), 4
                ),
            }
        )
    every = both + first + burst + mnar + [base] + kinds[: len(MIXTURE_PSI)]
    names = sorted({e for r in every for e in r["against_union_bound"]})
    return {
        "note": (
            "Post hoc (D209): not registered, no criterion, no verdict depends on it. Part 1 "
            "reads the scored runs of study 5's primary condition from the sealed record, each "
            "given its own margins; the other parts are worlds of a table of two lists, every "
            "table listed, nothing simulated, and say nothing about any run, episode or log."
        ),
        "nominal": NOMINAL,
        "bar": BAR,
        "central": CENTRAL,
        "pinned": {p: tl.sha256(ROOT / p) for p in PINNED},
        "world": {
            k: world[k] for k in ("condition", "runs", "n", "p_logs", "p_state", "phi_median")
        }
        | {"observed": obs},
        "validation": val,
        "record": rec,
        "blocks": {
            "both_lists": both,
            "first_list_alone": first,
            "one_burst": burst,
        },
        "mnar": {
            "shares": list(MNAR_SHARES),
            "strengths": list(MNAR_STRENGTHS),
            "rows": mnar,
            "tipping": tipping,
        },
        "mixtures": {
            "target": {"chapman_runs_share": target},
            "record_statistic_at_independence": {
                "mean": stat["mean_of_the_runs_statistics"],
                "mean_square": stat["mean_square_of_the_runs_statistics"],
            },
            "independent": base,
            "kinds": kinds[: len(MIXTURE_PSI)],
            "rows": mixtures,
        },
        "floor": {
            "blocks": len(every),
            "blocks_where_union_bound_covers_1": sum(
                r["union_bound"]["coverage"] == 1.0 for r in every
            ),
            "interval_readings": sum(len(r["against_union_bound"]) for r in every),
            "readings": {
                v: sum(x == v for r in every for x in r["against_union_bound"].values())
                for v in (floor.BEATS, floor.NO_MORE, floor.NOT_WORSE, floor.LOSES)
            },
            "beats_by_interval": {
                e: sum(r["against_union_bound"].get(e) == floor.BEATS for r in every) for e in names
            },
            "worlds_by_interval": {
                e: sum(e in r["against_union_bound"] for r in every) for e in names
            },
        },
    }


# --- the page --------------------------------------------------------------------


def _f(v, digits: int = 4) -> str:
    return "—" if v is None else f"{v:.{digits}f}"


def _cnt(v: dict) -> str:
    if "observed" not in v:
        return f"{v['expected']:.1f}"
    lo, hi = v["central_range"]
    return f"{v['expected']:.1f} ({lo} to {hi}); {v['observed']}, {v['where']}"


WORLD_HEAD = (
    "| world | N | mean hidden from both | `ll_sa_hom` | cutoff scaled | cutoff scaled by "
    "the block | `chapman` | `chapman` ends below | `union_count` covers | statistic mean "
    "| statistic mean square |",
    "|---|---|---|---|---|---|---|---|---|---|---|",
)


def _world_row(r: dict) -> str:
    by_block = r.get("ll_sa_hom_scaled_by_the_block")
    st = r["conditional_statistic"]
    return (
        f"| {r['name']} | {r['n']} | {r['mean_hidden_from_both']:.2f} | "
        f"{_f(r['ll_sa_hom']['coverage'])} | {_f(r['ll_sa_hom_scaled']['coverage'])} | "
        f"{_f(by_block['coverage']) if by_block else '—'} | {_f(r['chapman']['coverage'])} | "
        f"{_f(r['chapman']['ends_below_the_true_count'])} | "
        f"{_f(r['union_count']['coverage'])} | {st['mean']:+.3f} | {st['mean_square']:.3f} |"
    )


def _spread(rows: list[dict], base: dict) -> float:
    """The largest distance of the rows' coverages from the independent row's, over the
    three intervals a world has at dispersion 1 and the median dispersion."""
    return max(
        abs(r[e]["coverage"] - base[e]["coverage"])
        for r in rows
        for e in ("ll_sa_hom", "ll_sa_hom_scaled", "chapman")
    )


NEAR = "both_list_blocks_whose_statistic_is_within_two_rough_errors_of_the_records"


def readings(d: dict) -> dict:
    """What the page's last part says, as counts made from the artifact."""
    rec, mix = d["record"], d["mixtures"]
    base = mix["independent"]
    at_one = [
        r for k in ("first_list_alone", "one_burst") for r in d["blocks"][k] if r["psi"] == 1.0
    ]
    both_one = [r for r in d["blocks"]["both_lists"] if r["psi"] == 1.0 and r["block_size"] > 1]
    target = mix["record_statistic_at_independence"]["mean_square"]
    se = rec["dispersion_rough_standard_error"]
    solved = [r for r in mix["rows"] if r["share_of_bad_runs"] is not None]
    return {
        "first_list_worlds_at_independence": len(at_one),
        "first_list_worlds_largest_move": round(_spread(at_one, base), DIGITS),
        "first_list_worlds_statistic_mean_square": [
            min(r["conditional_statistic"]["mean_square"] for r in at_one),
            max(r["conditional_statistic"]["mean_square"] for r in at_one),
        ],
        "both_list_blocks_scaled_by_the_block_coverage": [
            min(r["ll_sa_hom_scaled_by_the_block"]["coverage"] for r in both_one),
            max(r["ll_sa_hom_scaled_by_the_block"]["coverage"] for r in both_one),
        ],
        "both_list_blocks_ll_sa_hom_coverage": [
            min(r["ll_sa_hom"]["coverage"] for r in both_one),
            max(r["ll_sa_hom"]["coverage"] for r in both_one),
        ],
        "both_list_block_sizes": [r["block_size"] for r in both_one],
        "both_list_blocks_under_the_bar": [
            r["block_size"] for r in both_one if r["ll_sa_hom"]["coverage"] < BAR
        ],
        "both_list_blocks_scaled_by_the_block_under_the_bar": [
            r["block_size"]
            for r in both_one
            if r["ll_sa_hom_scaled_by_the_block"]["coverage"] < BAR
        ],
        NEAR: [
            r["block_size"]
            for r in both_one
            if abs(r["conditional_statistic"]["mean_square"] - target) <= 2 * se
        ],
        "mixtures_solved": len(solved),
        "mixtures": len(mix["rows"]),
        "mixtures_with_ll_sa_hom_inside": sum(
            r["ll_sa_hom_against_the_runs"] == "inside" for r in solved
        ),
        "mixtures_with_ll_sa_hom_scaled_inside": sum(
            r["ll_sa_hom_scaled_against_the_runs"] == "inside" for r in solved
        ),
        "mixtures_whose_statistic_is_within_two_rough_errors_of_the_records": [
            r["bad_runs"] for r in solved if abs(r["statistic_mean_square"] - target) <= 2 * se
        ],
    }


def page(d: dict) -> str:
    w, rec, val, fl = d["world"], d["record"], d["validation"], d["floor"]
    obs, mix, rd = w["observed"], d["mixtures"], readings(d)
    ci = rec["conditional_odds_ratio_interval"]
    ag = rec["the_reading_agrees_with_the_record_in"]
    q = rec["share_lost_by_the_first_list_quartiles"]
    sp = rec["margins_spread"]
    tt = rec["at"][0]["trust_trace"]
    stat = mix["record_statistic_at_independence"]
    fits = rec["odds_ratios_that_fit_all_three"]
    ins = rec["odds_ratios_where_the_record_count_is_inside"]
    at_one = next(x for x in rec["at"] if x["psi"] == 1.0)
    out = [
        "# Blocks, bursts and loss not at random in the two-list table",
        "",
        "Generated by `scripts/two_list_blocks_mnar.py` from "
        "`artifacts/robustness/two-list-blocks-mnar.json`; do not edit. Post hoc (D209): not "
        "registered, no criterion, written knowing the results, and no verdict depends on it. "
        "It follows `docs/TWO-LIST-DEPENDENCE.md` (D193), which left blocks, bursts and "
        "mixtures of runs out and said so. Part 1 reads the sealed record of study 5 and "
        "edits nothing; parts 2 to 4 are worlds of a table of two lists, every table listed, "
        "nothing simulated, no Monte Carlo error, and they say nothing about any run.",
        "",
        f"Nominal is {d['nominal']}; the bar is {d['bar']}. *Odds ratio*: above 1, an action "
        "one list missed is likelier missed by the other. *Cutoff scaled*: the profile cutoff "
        f"times the median dispersion of study 5's runs, {w['phi_median']}, fixed and not "
        "estimated. *Statistic*: the count in both lists less what independence gives it, "
        "over its hypergeometric standard deviation given the two margins and the true "
        "count; mean 0 and mean square 1 when the lists are independent and actions are lost "
        "one at a time. It needs the true count, so an audit cannot compute it. "
        "`union_bound` covers with certainty in every row, with no upper end.",
        "",
        "What the listing was held to: "
        f"{val['verdicts_compared_with_the_grid_function']} verdicts compared with D183's "
        f"grid function, {val['verdicts_that_differ']} differ; on each run's own table the "
        f"reading gives the record's covers flag in {ag['ll_sa_hom_at_the_runs_dispersion']} "
        f"(`ll_sa_hom`), {ag['chapman']} (`chapman_te`), {ag['union_count']} (`union_count`) "
        f"and {ag['union_bound']} (`union_bound`) of {rec['runs']} runs.",
        "",
        "## 1. The sealed record, each run given its own margins",
        "",
        f"The {rec['runs']} scored runs of `{rec['condition']}` in "
        '`artifacts/study5/confirm.json`. The first list is "some telemetry log holds the '
        'action", the second "the end state shows it". '
        f"{rec['runs_whose_schedule_is_one_outage']} of the {rec['runs']} schedules are one "
        "outage (both collectors killed at one moment and started at one later moment): the "
        "first list loses a burst, not actions one at a time. The share of a run's actions "
        f"the first list lost has quartiles {_f(q[0])}, {_f(q[1])}, {_f(q[2])}; it lost "
        f"nothing in {rec['runs_whose_first_list_lost_nothing']}. The first list's count "
        f"over the runs varies {_f(sp['first_list']['variance_over_binomial'], 2)} times as "
        "much as one rate and one action at a time would make it; the second list's, "
        f"{_f(sp['second_list']['variance_over_binomial'], 2)} times.",
        "",
        "The second list's loss is by operation, and the record shows it:",
        "",
        "| operation | actions | shown by the end state | rate | runs where all are shown "
        "| runs where none is |",
        "|---|---|---|---|---|---|",
        *[
            f"| `{op}` | {v['actions']} | {v['shown']} | {_f(v['rate'])} | "
            f"{v['runs_all_shown']} | {v['runs_none_shown']} |"
            for op, v in rec["second_list_by_op"].items()
        ],
        "",
        "That is loss not at random in one list. By itself it leaves the odds ratio at 1 "
        "(D193, part 3); it moves it only if the first list's loss also goes by operation.",
        "",
        "Given a run's true count and two margins, the count in both lists has Fisher's "
        "noncentral hypergeometric law at an odds ratio, whatever made the margins: a burst, "
        "blocks in one list, runs that differ in rate. So the margins' spread above is "
        "conditioned away, and what is left is the dependence. The conditional estimate of "
        f"one odds ratio for all runs is {_f(rec['conditional_odds_ratio'])} ({_f(ci[0])} to "
        f"{_f(ci[1])}, runs and actions taken as independent given the margins). At it, the "
        "mean square of the runs' statistics is "
        f"{_f(rec['dispersion_at_the_conditional_odds_ratio'])} (rough standard error "
        f"{_f(rec['dispersion_rough_standard_error'])}); 1 is what one odds ratio and "
        "actions one at a time give.",
        "",
        "The count of runs each interval should cover, were every run a draw at one odds "
        "ratio given its margins (expected, central "
        f"{d['central']} range of the Poisson-binomial count; then the record's count and "
        "where it falls). `ll_sa_hom` is cut at each run's recorded dispersion, held fixed "
        "(the estimator estimates it, so this is not the estimator's own law); the column at "
        "dispersion 1 has no recorded count to set beside it.",
        "",
        "| odds ratio | z of the total in both lists | mean square of the runs' statistics "
        "| `ll_sa_hom`, run's dispersion | `ll_sa_hom`, dispersion 1 | `chapman` "
        "| `union_count` | `union_bound` |",
        "|---|---|---|---|---|---|---|---|",
        *[
            f"| {x['psi']} | {x['z_of_the_total']:+.2f} | "
            f"{x['mean_square_of_the_runs_statistics']:.3f} | "
            f"{_cnt(x['ll_sa_hom_at_the_runs_dispersion'])} | "
            f"{_cnt(x['ll_sa_hom_at_dispersion_1'])} | {_cnt(x['chapman'])} | "
            f"{_cnt(x['union_count'])} | {_cnt(x['union_bound'])} |"
            for x in rec["at"]
        ],
        "",
        f"The record's `trust_trace` (the trace alone, another list than the first here) "
        f"covers {tt['observed']} of {tt['runs']}; the first list's own count would cover "
        f"{at_one['first_list_count']['expected']:.0f}, whatever the odds ratio.",
        "",
        "Odds ratios of the grid at which the record's count is inside the range: "
        f"`ll_sa_hom` {ins['ll_sa_hom_at_the_runs_dispersion'] or 'none'}; `chapman` "
        f"{ins['chapman'] or 'none'}. Inside the conditional interval and both ranges: "
        f"{fits or 'none'}. At independence `chapman`'s count is "
        f"{at_one['chapman']['where']} its range and `ll_sa_hom`'s is "
        f"{at_one['ll_sa_hom_at_the_runs_dispersion']['where']}.",
        "",
        "D193 set one world (every run at the average rates and the median dispersion) "
        "beside the runs' shares and found none of its figures inside. This part takes each "
        "run as it was, and the reading differs where the line above names an odds ratio: "
        "there the record's counts are what a small dependence between the lists gives. "
        "The grid and the test were chosen after the results, the runs' dispersions are "
        "held fixed, and a count inside a range is not evidence that the model is true.",
        "",
        "## 2. Blocks and bursts",
        "",
        f"True count {w['n']} (the nearest whole number of blocks where that is not one), "
        f"rates {w['p_logs']} and {w['p_state']}, at independence, at 1.2 and at the "
        "record's conditional odds ratio. *Both lists*: whole blocks of actions fall in one "
        "cell together, as a shared session or a shared key would make them. *Cutoff scaled "
        "by the block*: the cutoff times the block size, which is what a dispersion "
        "estimated without error would be.",
        "",
        *WORLD_HEAD,
        *[_world_row(r) for r in d["blocks"]["both_lists"]],
        "",
        "*First list alone*: the first list keeps or loses whole blocks; the second holds "
        "each action on its own.",
        "",
        *WORLD_HEAD,
        *[_world_row(r) for r in d["blocks"]["first_list_alone"]],
        "",
        "*One burst*: the first list loses exactly one run of actions, of the length the "
        "quartiles of part 1 give; this is the rig's outage.",
        "",
        *WORLD_HEAD,
        *[_world_row(r) for r in d["blocks"]["one_burst"]],
        "",
        f"Over the {rd['first_list_worlds_at_independence']} worlds at independence where "
        "the first list alone loses blocks or a burst, no interval's coverage is further "
        f"than {_f(rd['first_list_worlds_largest_move'])} from the row where actions are "
        "lost one at a time (the margins' law differs, the law given the margins does "
        "not), and the statistic's mean square is between "
        f"{_f(rd['first_list_worlds_statistic_mean_square'][0], 3)} and "
        f"{_f(rd['first_list_worlds_statistic_mean_square'][1], 3)}. Blocks in both lists "
        f"(sizes {rd['both_list_block_sizes']}): `ll_sa_hom` is under the bar at sizes "
        f"{rd['both_list_blocks_under_the_bar'] or 'none'}; with the cutoff scaled by the "
        f"block, at sizes {rd['both_list_blocks_scaled_by_the_block_under_the_bar'] or 'none'}"
        "; the statistic's mean square is about the block size, and is within two rough "
        f"standard errors of the record's ({_f(stat['mean_square'])} at independence) at "
        "sizes "
        f"{rd[NEAR] or 'none'}.",
        "",
        "## 3. A class of action both lists hold less often",
        "",
        "A share of actions, drawn one at a time, whose rate in both lists is cut by a "
        "strength (1: no list can hold it); the rest at study 5's rates, the lists "
        "independent within each class. The class is not in the table, so this is loss not "
        "at random that the two lists cannot show.",
        "",
        "| world | odds ratio | estimate's target / N | mean hidden from both | `ll_sa_hom` "
        "| cutoff scaled | `chapman` | `chapman` ends below | `union_count` covers "
        "| statistic mean square |",
        "|---|---|---|---|---|---|---|---|---|---|",
        *[
            f"| {r['name']} | {_f(r['odds_ratio'])} | {_f(r['target_over_truth'])} | "
            f"{r['mean_hidden_from_both']:.2f} | {_f(r['ll_sa_hom']['coverage'])} | "
            f"{_f(r['ll_sa_hom_scaled']['coverage'])} | {_f(r['chapman']['coverage'])} | "
            f"{_f(r['chapman']['ends_below_the_true_count'])} | "
            f"{_f(r['union_count']['coverage'])} | "
            f"{r['conditional_statistic']['mean_square']:.3f} |"
            for r in d["mnar"]["rows"]
        ],
        "",
        f"The smallest share of the grid ({d['mnar']['shares']}) that puts an interval "
        "under nominal, and under the bar:",
        "",
        "| interval | strength | first share under nominal | first share under the bar |",
        "|---|---|---|---|",
        *[
            f"| `{v['interval']}` | {v['strength']} | "
            f"{v['first_share_under_nominal'] or '—'} | "
            f"{v['first_share_under_the_bar'] or '—'} |"
            for v in d["mnar"]["tipping"]
        ],
        "",
        "## 4. Mixtures of runs",
        "",
        "Most runs from the independent world, a share from a worse one. The share is "
        "solved so that the mixture's `chapman` coverage is the runs' share, "
        f"{_f(mix['target']['chapman_runs_share'])}; the other columns are then what that "
        "mixture says of `ll_sa_hom` (the runs' share is "
        f"{_f(obs['ll_sa_hom']['coverage'])}, Wilson {obs['ll_sa_hom']['wilson_lo']} to "
        f"{obs['ll_sa_hom']['wilson_hi']}) and of the statistic (the record's at "
        f"independence: mean {stat['mean']:+.3f}, mean square {_f(stat['mean_square'], 3)}).",
        "",
        "| bad runs | their `chapman` | share of bad runs | `ll_sa_hom` | against the runs "
        "| cutoff scaled | against the runs | `union_count` covers | statistic mean "
        "| statistic mean square |",
        "|---|---|---|---|---|---|---|---|---|---|",
        *[
            f"| {r['bad_runs']} | {_f(r['bad_runs_chapman'])} | — | — | — | — | — | — | — | — |"
            if r["share_of_bad_runs"] is None
            else f"| {r['bad_runs']} | {_f(r['bad_runs_chapman'])} | "
            f"{_f(r['share_of_bad_runs'])} | {_f(r['mixture_covers']['ll_sa_hom'])} | "
            f"{r['ll_sa_hom_against_the_runs']} | "
            f"{_f(r['mixture_covers']['ll_sa_hom_scaled'])} | "
            f"{r['ll_sa_hom_scaled_against_the_runs']} | "
            f"{_f(r['mixture_covers']['union_count'])} | {r['statistic_mean']:+.3f} | "
            f"{r['statistic_mean_square']:.3f} |"
            for r in mix["rows"]
        ],
        "",
        f"{rd['mixtures_solved']} of the {rd['mixtures']} kinds of bad run have a share "
        "that gives `chapman` the runs' share. With it, `ll_sa_hom` at dispersion 1 is "
        f"inside the runs' Wilson interval in {rd['mixtures_with_ll_sa_hom_inside']}, and "
        f"with the cutoff scaled in {rd['mixtures_with_ll_sa_hom_scaled_inside']}. The "
        "mixture's mean square of the statistic is within two rough standard errors of the "
        "record's for: "
        + (
            ", ".join(rd["mixtures_whose_statistic_is_within_two_rough_errors_of_the_records"])
            or "none"
        )
        + ". A mixture is not identified by one coverage figure: several kinds reach the "
        "same share, and the statistic is what tells them apart, where the truth is known.",
        "",
        "## 5. The floor beside every row",
        "",
        f"In all {fl['blocks_where_union_bound_covers_1']} of the {fl['blocks']} worlds of "
        "parts 2 to 4, and in every run of part 1 at every odds ratio, `union_bound` covers "
        "with certainty: the union of two lists never exceeds the true count when links are "
        "exact, whatever the dependence, the blocks or the class. `lacuna.floor`'s reading "
        f"of the {fl['interval_readings']} interval figures against it: "
        + ", ".join(f"{v} *{k}*" for k, v in fl["readings"].items())
        + ". *Beats*, by interval, of the worlds that have it: "
        + ", ".join(
            f"`{e}` {fl['beats_by_interval'][e]} of {n}"
            for e, n in fl["worlds_by_interval"].items()
        )
        + ". As on the other page, *loses* is the repository's rule on an exact figure "
        "(under nominal by any amount) and does not say the floor is the better answer: it "
        "has no upper end, and `union_count` is the true count in the share of tables its "
        "column gives.",
        "",
        "## What dependence can and cannot explain",
        "",
        "Each line is a reading of the figures above, made by the script from the artifact.",
        "",
        "- The first list's burst, and blocks in the first list alone: at independence, "
        f"no more than {_f(rd['first_list_worlds_largest_move'])} of coverage in any row of "
        "part 2. Given the margins the count in both lists has the same law as with losses "
        "one at a time. The outage the rig is built around is not, by itself, what moves "
        "the two-list intervals.",
        "- The second list's loss by operation: nothing by itself (it is in one list).",
        "- One small odds ratio for every run: the record's counts for `chapman` and "
        "`ll_sa_hom` at the runs' dispersions are inside their ranges at "
        f"{fits or 'no odds ratio of the grid that is also inside the conditional interval'}"
        f"; at independence `chapman`'s is {at_one['chapman']['where']}.",
        "- Blocks in both lists: at independence `ll_sa_hom` covers "
        f"{_f(rd['both_list_blocks_ll_sa_hom_coverage'][0])} to "
        f"{_f(rd['both_list_blocks_ll_sa_hom_coverage'][1])} over the sizes of the grid, and "
        "with the cutoff scaled by the true block size "
        f"{_f(rd['both_list_blocks_scaled_by_the_block_coverage'][0])} to "
        f"{_f(rd['both_list_blocks_scaled_by_the_block_coverage'][1])}. The statistic's "
        "mean square rises with the block size; the sizes of the grid at which it is "
        "within two rough standard errors of the record's: "
        f"{rd[NEAR] or 'none'}.",
        "- A class both lists miss outright (strength 1.0): the first share of the grid "
        "that puts an interval under the bar is "
        + ", ".join(
            f"{v['first_share_under_the_bar'] or 'none'} for `{v['interval']}`"
            for v in d["mnar"]["tipping"]
            if v["strength"] == 1.0
        )
        + ". The table cannot show the class. The floor still covers; the union count "
        "undercounts by the class.",
        "- Not explained here: the recorded dispersion is above 1 in "
        f"{rec['recorded_dispersion']['runs_above_1']} of {rec['runs']} runs (median "
        f"{_f(rec['recorded_dispersion']['median'])}), while the mean square of the runs' "
        "statistics at the conditional odds ratio is "
        f"{_f(rec['dispersion_at_the_conditional_odds_ratio'])}. The first is estimated "
        "from sessions within a run and this page holds it fixed; the second is between "
        "the two lists given the margins. They measure different things, and the page does "
        "not say which the cutoff should be scaled by.",
        "",
        "## Not shown",
        "",
        "- An estimated dispersion: the interval's law with the session-level estimate in "
        "it. That needs sessions, which a table of counts has not.",
        "- Bursts in both lists at once that overlap in part; more than two lists; links "
        "that are not exact (then `union_bound` is not certain either).",
        "- Any other interval, or a bound widened by an assumed odds ratio.",
        "- Grids chosen before the results. These were chosen after.",
        "",
    ]
    return "\n".join(out)


# --- check -----------------------------------------------------------------------


def cheap_check(d: dict) -> list[str]:
    """What can be held without listing every world again: pins, page, part 1, and that
    the rows shared with D183 and D193 are theirs."""
    problems = [
        f"{p} changed since the artifact was written"
        for p, h in d["pinned"].items()
        if tl.sha256(ROOT / p) != h
    ]
    if not PAGE.is_file() or PAGE.read_text() != page(d):
        problems.append(f"{PAGE.relative_to(ROOT)} is not the artifact's page")
    if not td._close(record(json.loads(tl.CONFIRM.read_text())), d["record"]):
        problems.append("part 1 is not the sealed record's")
    keys = ("coverage", "ends_below_the_true_count", "starts_above_the_true_count")
    theirs = {r["psi"]: r for r in json.loads(D193.read_text())["dependence"]["rows"]}
    for r in d["blocks"]["both_lists"]:
        if r["block_size"] != 1 or r["psi"] not in theirs:
            continue
        for e in ("ll_sa_hom", "anchor_g1", "chapman", "ll_sa_hom_scaled"):
            for k in keys:
                if abs(r[e][k] - theirs[r["psi"]][e][k]) > tl.CHECK_TOL:
                    problems.append(f"at odds ratio {r['psi']} {e}'s {k} is not D193's")
    ex = json.loads(D183.read_text())["study5"]["exact"]["phi_1"]
    for e in ("ll_sa_hom", "anchor_g1", "chapman"):
        for k in keys:
            if abs(d["mixtures"]["independent"][e][k] - ex[e][k]) > tl.CHECK_TOL:
                problems.append(f"at independence {e}'s {k} is not D183's")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--check", action="store_true", help="recompute everything and compare")
    ap.add_argument("--quick", action="store_true", help="with --check: what needs no listing")
    ap.add_argument("--page", action="store_true", help="write the page from the artifact")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    if a.check and a.quick:
        problems = cheap_check(json.loads(a.out.read_text()))
        for p in problems:
            print(p, file=sys.stderr)
        print("two-list blocks and mnar (pins, page, part 1, shared rows):",
              "STALE" if problems else "ok")  # fmt: skip
        return 1 if problems else 0
    if a.page:
        d = json.loads(a.out.read_text())
    else:
        d = build(progress=lambda s: print(s, file=sys.stderr, flush=True))
    if a.check:
        if not td._close(d, json.loads(a.out.read_text())):
            raise SystemExit(f"{a.out} is not what the listing gives")
        problems = cheap_check(json.loads(a.out.read_text()))
        for p in problems:
            print(p, file=sys.stderr)
        print("two-list blocks and mnar:", "STALE" if problems else "matches")
        return 1 if problems else 0
    if not a.page:
        a.out.write_text(json.dumps(d, indent=1) + "\n")
    PAGE.write_text(page(d))
    print(f"wrote {a.out.relative_to(ROOT) if a.out.is_absolute() else a.out} and "
          f"{PAGE.relative_to(ROOT)}")  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
