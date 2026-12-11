"""Post-hoc logging loss and witness views over recorded live episodes.

Live episodes are recorded with complete gateway and trace logs. Loss is
applied here, per record, as many times as needed: the faults are
independent of the agent by construction (docs/DECISIONS.md D11, D12), so a
thinned replay has the same distribution as a run with faults switched on.
Paid episodes then give hundreds of fault realisations instead of one.

Env views restrict what W3 can see, by op. `financial` stands in for
change-data-capture on refunds, orders and outbound mail only.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from typing import Any, TypedDict, cast

import numpy as np

from lacuna.envs.kernel import LedgerEntry
from lacuna.estimators import Estimate, baselines, bounds, diagnostics, loglinear
from lacuna.estimators.stratified import has_discordance, live_witnesses, strat_bic
from lacuna.histories import keep_witnesses, observed_total
from lacuna.linkage import oracle_table, signature_table
from lacuna.witnesses import ENV, GATEWAY, TRACE, Record

# Views name back-office ops. On another env (lacuna.envs.infra) `financial`
# matches no op, so it blinds W3 completely.
ENV_VIEWS = {
    "full": None,
    "financial": ("issue_refund", "cancel_order", "send_email"),
}

HIDDEN_MOD = 3


@dataclass(frozen=True)
class Config:
    name: str
    p_gateway_drop: float
    p_trace_drop: float
    env_view: str
    # Share of actions whose gateway and trace drops are perfectly coupled,
    # as one logging outage takes both pipes down. rho=0 is the independent
    # fault model of D11; rho>0 violates the independence that every
    # log-linear fit without a W1:W2 term assumes.
    rho: float = 0.0
    # Mutually exclusive gateway and trace losses: one shared draw, the gateway
    # drops if u < p_gateway_drop and the trace drops if u >= 1 - p_trace_drop.
    # With p_gateway_drop + p_trace_drop <= 1 no action loses both, so nothing
    # is hidden and W1, W2 are negatively dependent: logs that specialise (D41).
    anti: bool = False
    # Multiplier on both pipes' drop probability, per op. Missingness then
    # depends on the action itself, not only on a coin: the MNAR case. With
    # the financial env view, giving the ops W3 cannot see a higher drop rate
    # concentrates every witness's blindness on the same actions.
    op_bias: tuple[tuple[str, float], ...] = ()
    # MNAR on a key no witness record shows: every HIDDEN_MOD-th ledger id.
    # Those actions lose both log lines at `hidden_mult` times the rate and,
    # with `hidden_env_blind`, never reach W3. The op of a hidden action is
    # like any other's, so stratifying by op cannot separate it out.
    hidden_mult: float = 1.0
    hidden_env_blind: bool = False

    def is_hidden(self, r: Record) -> bool:
        if self.hidden_mult == 1.0 and not self.hidden_env_blind:
            return False
        return r.oracle is not None and r.oracle % HIDDEN_MOD == 0

    def drop(self, witness_p: float, op: str, hidden: bool = False) -> float:
        for name, mult in self.op_bias:
            if name == op:
                witness_p *= mult
                break
        if hidden:
            witness_p *= self.hidden_mult
        return min(1.0, witness_p)


@dataclass(frozen=True)
class DriftConfig(Config):
    """A `Config` whose gateway and trace loss rises linearly over the episode.

    The drop probability is scaled by 1 + drift * (2t - 1), t in (0, 1) the
    record's place among its witness's lines for the episode. The mean
    multiplier is 1, so the average rate is unchanged while the rate runs
    from p(1-drift) to p(1+drift). A subclass, not a `Config` field, so
    `Config.__dict__`, which the thinning artifacts record, stays as it was.
    """

    drift: float = 0.0

    def drift_scale(self, t: float) -> float:
        return 1.0 + self.drift * (2.0 * t - 1.0)


CONFIGS = (
    Config("light", 0.05, 0.10, "full"),
    Config("sampled", 0.90, 0.30, "full"),
    Config("fin_light", 0.05, 0.10, "financial"),
    Config("fin_sampled", 0.90, 0.30, "financial"),
    Config("fin_sampled_rho50", 0.90, 0.30, "financial", rho=0.5),
    Config("fin_sampled_rho100", 0.90, 0.30, "financial", rho=1.0),
)

# Held out of estimator selection (D27) and of every exploratory run, so the
# confirmatory hypotheses in docs/PRE-REGISTRATION.md are tested on a
# configuration whose results nobody has seen. Not in CONFIGS: running these
# before the confirmatory run would void the holdout and needs a decision
# entry saying so.
HELDOUT = (
    Config("fin_mid", 0.50, 0.50, "financial"),
    Config("fin_mid_rho100", 0.50, 0.50, "financial", rho=1.0),
)

# Added after the confirmatory run, so exploratory (docs/DECISIONS.md D31).
# The ops the financial env view cannot see are also the ops both logs drop
# most, so all three witnesses are blind to the same actions.
MNAR_BIAS = (("update_customer", 1.8), ("write_file", 1.8))
MNAR = (
    Config("fin_mid_mnar", 0.50, 0.50, "financial", op_bias=MNAR_BIAS),
    Config("fin_mid_mnar_rho100", 0.50, 0.50, "financial", rho=1.0, op_bias=MNAR_BIAS),
)


# The boundary of op stratification (docs/MNAR-ROBUSTNESS.md), exploratory:
# the same 1.8x drop and W3 blindness as MNAR, keyed on the ledger id instead
# of the op, with the full env view so W3 is live in every stratum.
class _HiddenKwargs(TypedDict):
    hidden_mult: float
    hidden_env_blind: bool


_HIDDEN: _HiddenKwargs = {"hidden_mult": 1.8, "hidden_env_blind": True}
MNAR_HIDDEN = (
    Config("full_mid_hidden", 0.50, 0.50, "full", **_HIDDEN),
    Config("full_mid_hidden_rho100", 0.50, 0.50, "full", rho=1.0, **_HIDDEN),
)

# Nothing hidden by construction under `anti`, so any detected gap is a false
# positive (docs/DECISIONS.md D41).
FALSEPOS = (
    Config("light", 0.05, 0.10, "full"),
    Config("anti_full", 0.40, 0.40, "full", anti=True),
    Config("anti_fin", 0.40, 0.40, "financial", anti=True),
)

# Every named pool `scripts/thin_episodes.py --pool` can run. A new pool is one
# entry here, so parallel work adds a line rather than editing the script.
POOLS: dict[str, tuple[Config, ...]] = {
    "exploratory": CONFIGS,
    "heldout": HELDOUT,
    "mnar": MNAR,
    "falsepos": FALSEPOS,
    "mnar_hidden": MNAR_HIDDEN,
    # Transfer to the infra/ops env (docs/PREREG-TRANSFER.md). View `full`:
    # W3's blind spot there is transient work, not an injected view.
    "transfer": (
        Config("transfer_light", 0.05, 0.10, "full"),
        Config("transfer_mid", 0.50, 0.50, "full"),
        Config("transfer_mid_rho100", 0.50, 0.50, "full", rho=1.0),
    ),
}


def thin(records: list[Record], cfg: Config, rng: np.random.Generator) -> list[Record]:
    """Drop witness records under `cfg`.

    With rho > 0 a share of actions have their gateway and trace drops driven
    by one shared uniform, so an action whose trace line is lost has
    necessarily lost its gateway line too (p_gateway_drop >= p_trace_drop
    here). Records are keyed by `oracle`, the ledger id, which is how two
    witnesses' records for the same action are recognised; a record without
    one falls back to independent drops.
    """
    view = ENV_VIEWS[cfg.env_view]
    shared: dict[int, float] = {}
    coupled: dict[int, bool] = {}
    out = []
    seen_w: dict[int, int] = {}
    drift = getattr(cfg, "drift", 0.0)
    total_w = Counter(r.witness for r in records) if drift else None
    for r in records:
        p_gw, p_tr = cfg.p_gateway_drop, cfg.p_trace_drop
        if total_w is not None:
            i = seen_w.get(r.witness, 0)
            seen_w[r.witness] = i + 1
            scale = cast(DriftConfig, cfg).drift_scale((i + 0.5) / total_w[r.witness])
            p_gw, p_tr = p_gw * scale, p_tr * scale
        if r.witness in (GATEWAY, TRACE) and r.oracle is not None and cfg.anti:
            if r.oracle not in shared:
                shared[r.oracle] = rng.random()
            u = shared[r.oracle]
            if r.witness == TRACE:
                # Flip so the trace drops at the top of the range the gateway keeps.
                u = 1.0 - u
        elif r.witness in (GATEWAY, TRACE) and r.oracle is not None and cfg.rho > 0:
            if r.oracle not in shared:
                shared[r.oracle] = rng.random()
                coupled[r.oracle] = rng.random() < cfg.rho
            u = shared[r.oracle] if coupled[r.oracle] else rng.random()
        else:
            u = rng.random()
        hidden = cfg.is_hidden(r)
        if r.witness == GATEWAY and u < cfg.drop(p_gw, r.op, hidden):
            continue
        if r.witness == TRACE and u < cfg.drop(p_tr, r.op, hidden):
            continue
        if r.witness == ENV and (
            (view is not None and r.op not in view) or (hidden and cfg.hidden_env_blind)
        ):
            continue
        out.append(r)
    return out


@dataclass(frozen=True)
class Corruption:
    """Defects in the lines a log did write, applied after `thin`.

    `thin` loses records. This adds the opposite faults, each opt-in and
    drawn from its own generator so the loss draws of `thin` are untouched.

    dup, phantom: per-witness rates (trace, gateway, env), per line that
        witness wrote. A duplicate is the same line written again right
        after (a retry). A phantom is a line for an action that never
        happened: `phantom_kind="clone"` copies the op, resource and value of
        a real record (a failed call logged as success, usually a retry of a
        real action); `"forged"` gives it a resource no other record has. A
        phantom carries a ledger id no action has, which is the call id of
        the failed call it stands for.
    swap_p, jitter: local reordering, applied to every witness's lines
        alone, so the witness slots of the list are unchanged. Adjacent
        lines swap with probability swap_p; each line's position is also
        jittered by Uniform(-jitter, jitter) and the lines re-sorted, which
        is a per-line clock error of that many lines.
    """

    dup: tuple[float, float, float] = (0.0, 0.0, 0.0)
    phantom: tuple[float, float, float] = (0.0, 0.0, 0.0)
    phantom_kind: str = "clone"
    swap_p: float = 0.0
    jitter: float = 0.0

    def active(self) -> bool:
        return bool(any(self.dup) or any(self.phantom) or self.swap_p or self.jitter)


def corrupt(
    records: list[Record],
    corr: Corruption,
    rng: np.random.Generator,
    env_view: str = "full",
) -> list[Record]:
    """Duplicate, add phantom lines to, and reorder `records`. See `Corruption`."""
    if not corr.active():
        return records
    if corr.phantom_kind not in ("clone", "forged"):
        raise ValueError(corr.phantom_kind)
    view = ENV_VIEWS[env_view]
    out = list(records)

    if any(corr.dup):
        dupped = []
        for r in out:
            dupped.append(r)
            rate = corr.dup[r.witness] if r.witness < 3 else 0.0
            if rate > 0 and rng.random() < rate:
                dupped.append(r)
        out = dupped

    if any(corr.phantom):
        pool = [r for r in records if r.witness < 3]
        next_id = min([0] + [r.oracle for r in records if r.oracle is not None]) - 1
        made = 0
        for w in (TRACE, GATEWAY, ENV):
            if not corr.phantom[w]:
                continue
            src = [r for r in pool if w != ENV or view is None or r.op in view]
            lines: Any = sum(r.witness == w for r in records)
            if not src or not lines:
                continue
            for _ in range(int(rng.binomial(lines, corr.phantom[w]))):
                s = src[int(rng.integers(len(src)))]
                res = s.resource if corr.phantom_kind == "clone" else f"{s.resource}~ghost{made}"
                ghost = Record(w, s.op, res, s.value, oracle=next_id)
                out.insert(int(rng.integers(len(out) + 1)), ghost)
                next_id -= 1
                made += 1

    if corr.swap_p or corr.jitter:
        for w in (TRACE, GATEWAY, ENV):
            slots = [i for i, r in enumerate(out) if r.witness == w]
            lines = [out[i] for i in slots]
            if corr.swap_p:
                i = 0
                while i < len(lines) - 1:
                    if rng.random() < corr.swap_p:
                        lines[i], lines[i + 1] = lines[i + 1], lines[i]
                        i += 2
                    else:
                        i += 1
            if corr.jitter:
                key = np.arange(len(lines)) + rng.uniform(-corr.jitter, corr.jitter, len(lines))
                lines = [lines[j] for j in np.argsort(key, kind="stable")]
            for i, r in zip(slots, lines, strict=True):
                out[i] = r
    return out


def stratified(per_op_tables: dict[str, np.ndarray], alpha: float = 0.05) -> Estimate:
    """Sum of per-op estimates, each at a Bonferroni-corrected level.

    The summed interval covers the total only if every stratum's interval
    covers its own count, because the sum is monotone in each term and one
    miss cannot be cancelled by another. At nominal 0.95 per stratum that is
    0.95**m jointly, which is 0.77 at m=5. Each stratum is therefore run at
    1 - alpha/m, so the joint level is at least 1 - alpha (Bonferroni).

    A stratum with fewer than two live witnesses, or with no discordance
    among them, is unidentified: it contributes `union_bound`, so the total's
    point and upper end go to infinity while the lower end stays the observed
    count, which remains a valid floor.
    """
    strata = list(per_op_tables.values())
    usable = []
    for table in strata:
        k = int(np.log2(len(table)))
        live = live_witnesses(table, k)
        usable.append(len(live) >= 2 and has_discordance(table, live))
    m = max(sum(usable), 1)
    level = 1 - alpha / m

    n = point = lo = hi = 0.0
    n_unidentified = 0
    for table, ok in zip(strata, usable, strict=True):
        obs = observed_total(table)
        n += obs
        if not ok:
            n_unidentified += 1
            point, hi = math.inf, math.inf
            lo += obs
            continue
        k = int(np.log2(len(table)))
        e = diagnostics.lc_gated(keep_witnesses(table, live_witnesses(table, k)), level=level)
        point, lo, hi = point + e.point, lo + e.lo, hi + e.hi
    return Estimate(
        "strat_lc_gated",
        int(n),
        point,
        lo,
        hi,
        {
            "strata": len(strata),
            "unidentified": n_unidentified,
            "level_per_stratum": round(level, 4),
        },
    )


def estimate_all(table4: np.ndarray, per_op: dict[str, np.ndarray]) -> dict[str, Estimate]:
    """Every estimator, over the three hard witnesses only.

    W4 is excluded throughout (docs/DECISIONS.md D20): with capture
    probability 1 it makes `union_count` equal N by construction, which would
    flatter the floor and the method alike.
    """
    t3 = keep_witnesses(table4, (0, 1, 2))
    per_op3 = {op: keep_witnesses(t, (0, 1, 2)) for op, t in per_op.items()}
    return {
        "trust_trace": baselines.trust_trace(t3),
        "union_count": baselines.union_count(t3),
        "union_bound": baselines.union_bound(t3),
        "ll_independence": loglinear.independence(t3),
        "ll_bic": loglinear.best_bic(t3),
        "ll_average": loglinear.averaged(t3),
        "anchor_g1": bounds.anchor_bounds(t3, gamma=1.0),
        "anchor_g2": bounds.anchor_bounds(t3, gamma=2.0),
        "anchor_g4": bounds.anchor_bounds(t3, gamma=4.0),
        "lc_gated": diagnostics.lc_gated(t3),
        "strat_lc_gated": stratified(per_op3),
        "strat_bic": strat_bic(per_op3),
    }


def tables(
    ledger: list[LedgerEntry], records: list[Record], linkage: str
) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """Pooled 4-witness table and per-op tables, observed (cell 0 zeroed)."""
    ops = sorted({e.op for e in ledger} | {r.op for r in records})
    per_op = {}
    for op in ops:
        recs = [r for r in records if r.op == op]
        if linkage == "oracle":
            t, _ = oracle_table([e for e in ledger if e.op == op], recs, 4)
        else:
            t = signature_table(recs, 4)
        t = t.copy()
        t[0] = 0
        per_op[op] = t
    total = np.sum(list(per_op.values()), axis=0) if per_op else np.zeros(16, dtype=np.int64)
    return total, per_op
