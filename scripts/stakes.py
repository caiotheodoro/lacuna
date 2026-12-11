#!/usr/bin/env python3
"""What a wrong count costs: the money moved by actions no log kept, in the registered
held-out replay, and the count errors of study 5's interval and floors, priced for the
users in scripts/stakes_profiles.toml."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tomllib
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from thin_episodes import load  # noqa: E402

from lacuna.thinning import POOLS, tables, thin  # noqa: E402
from lacuna.witnesses import ENV, GATEWAY, TRACE  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CONFIRM = ROOT / "artifacts" / "thinning" / "confirm.json"
EPISODES = ROOT / "artifacts" / "episodes" / "confirm" / "episodes.jsonl"
S5 = ROOT / "artifacts" / "study5" / "confirm.json"
OUT = ROOT / "artifacts" / "stakes.json"
PROFILES = ROOT / "scripts" / "stakes_profiles.toml"
HARD = {TRACE, GATEWAY, ENV}
BOOT_SEED = 20261209
BOOT_DRAWS = 10_000


def q(x: float, n: int = 2) -> float:
    return round(float(x), n)


def summarise(
    missing: list[float], amount: list[float], refunds: list[float], per_action: float
) -> dict:
    missing_a = np.asarray(missing, dtype=float)
    amount_a = np.asarray(amount, dtype=float)
    per_unseen = np.divide(amount_a, missing_a, out=np.zeros_like(amount_a), where=missing_a != 0)
    ratio = np.divide(per_unseen, per_action, out=np.zeros_like(amount_a), where=missing_a != 0)
    mean = float(np.mean(amount_a))
    return {
        "mean_unseen": q(np.mean(missing_a), 4),
        "unseen_refunds_per_replicate": q(np.mean(refunds), 4),
        "unseen_refund_amount_per_replicate": {
            "mean": q(mean),
            "q2_5": q(np.percentile(amount_a, 2.5)),
            "q97_5": q(np.percentile(amount_a, 97.5)),
            "monte_carlo_se": q(np.std(amount_a, ddof=1) / np.sqrt(len(amount_a)), 4),
        },
        "refund_amount_per_unseen_action": {
            "mean": q(np.mean(per_unseen), 4),
            "q2_5": q(np.percentile(per_unseen, 2.5), 4),
            "q97_5": q(np.percentile(per_unseen, 97.5), 4),
        },
        "ratio_to_average_action": {
            "mean": q(np.mean(ratio), 4),
            "q2_5": q(np.percentile(ratio, 2.5), 4),
            "q97_5": q(np.percentile(ratio, 97.5), 4),
            "reading": "holds" if float(np.percentile(ratio, 2.5)) > 1 else "does not hold",
        },
    }


def replay(run: str = "confirm", seed: int = 4242, reps: int = 100) -> dict:
    episodes = load(run)
    every = [e for led, _ in episodes for e in led]
    refund_total = sum(float(e.value) for e in every if e.op == "issue_refund")
    per_action = refund_total / len(every)
    out = {}
    for ci, cfg in enumerate(POOLS["heldout"]):
        for linkage in ("oracle", "signature"):
            rng = np.random.default_rng([seed, ci, linkage == "signature"])
            missing, amount, refunds = [], [], []
            for _ in range(reps):
                idx = rng.integers(0, len(episodes), len(episodes))
                n_rep = seen3 = n_refunds = 0
                money = 0.0
                for led, recs in (episodes[i] for i in idx):
                    kept = thin(recs, cfg, rng)  # same draws, same order
                    t4, _ = tables(led, kept, linkage)
                    n_rep += len(led)
                    seen3 += sum(int(c) for h, c in enumerate(t4) if h & 0b111)
                    seen = {r.oracle for r in kept if r.witness in HARD and r.oracle is not None}
                    for e in led:  # money by the oracle, the truth
                        if e.id not in seen and e.op == "issue_refund":
                            money += float(e.value)
                            n_refunds += 1
                missing.append(n_rep - seen3)
                amount.append(money)
                refunds.append(n_refunds)
            row = summarise(missing, amount, refunds, per_action)
            row["replicates"] = reps
            row["refund_amount_per_action_overall"] = q(per_action, 4)
            out[f"{cfg.name}/{linkage}"] = row
    return out


def self_check(rows: dict) -> list[str]:
    registered = json.loads(CONFIRM.read_text())["configs"]
    return [
        f"{k}: {v['mean_unseen']} != {registered[k]['mean_unseen_by_w1w2w3']}"
        for k, v in rows.items()
        if round(v["mean_unseen"], 2) != registered[k]["mean_unseen_by_w1w2w3"]
    ]


def error_row(actions: int, est: dict) -> dict:
    hi = est["hi"]
    if not isinstance(hi, (int, float)):
        return {"shortfall": None, "excess": None, "covers": bool(est["covers"])}
    return {
        # The requested quantities are one-sided: shortfall is the upper end's
        # distance below the truth, and excess is the upper end's distance above
        # it in a covering interval. A non-covering interval above the truth is a
        # false alarm, not slack inside a covering interval.
        "shortfall": actions - hi if hi < actions else 0.0,
        "excess": hi - actions if est["covers"] else 0.0,
        "covers": bool(est["covers"]),
    }


def boot_mean(values: list[float], seed: int = BOOT_SEED, draws: int = BOOT_DRAWS) -> dict:
    a = np.asarray(values, dtype=float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(a), (draws, len(a)))
    means = a[idx].mean(axis=1)
    return {
        "mean": q(a.mean(), 4),
        "median": q(np.median(a), 4),
        "boot_mean_q2_5": q(np.percentile(means, 2.5), 4),
        "boot_mean_q97_5": q(np.percentile(means, 97.5), 4),
    }


def estimator_summary(rows: list[dict], key: str) -> dict:
    errs = [error_row(r["actions"], r["estimates"][key]) for r in rows]
    finite = [e for e in errs if e["shortfall"] is not None]
    return {
        "shortfall": boot_mean([e["shortfall"] for e in finite]),
        "excess": boot_mean([e["excess"] for e in finite]),
        "runs_short": sum(e["shortfall"] > 0 for e in finite),
        "covering": sum(e["covers"] for e in finite),
        "unbounded": len(rows) - len(finite),
        "runs": len(rows),
    }


def study5_rows() -> dict:
    artifact = json.loads(S5.read_text())
    rows = [r for r in artifact["runs"] if r["condition"] == "s1"]
    no_log = [r["actions"] - r["union_count"] for r in rows]
    return {
        "runs": len(rows),
        "set_aside_not_scored": sum(r.get("condition") == "s1" for r in artifact["runs_set_aside"]),
        "actions_in_no_log": boot_mean(no_log),
        "per_run": [
            {
                "run": r["run"],
                "actions": r["actions"],
                "union_count": r["union_count"],
                "actions_in_no_log": r["actions"] - r["union_count"],
                "estimators": {
                    key: error_row(r["actions"], r["estimates"][key])
                    for key in ("ll_sa_hom", "union_count", "seq_gap_tail")
                },
            }
            for r in rows
        ],
        "estimators": {
            key: estimator_summary(rows, key)
            for key in ("ll_sa_hom", "union_count", "seq_gap_tail")
        },
    }


def price(users: dict, thinning: dict, study5: dict) -> dict:
    # The cross-environment transfer is explicit: money per action comes from the
    # back-office replay; study 5 counts come from backoffice_churn on the rig.
    per_action = np.mean([v["refund_amount_per_unseen_action"]["mean"] for v in thinning.values()])
    out = {}
    mean_missing = study5["actions_in_no_log"]["mean"]
    for name, user in users.items():
        minutes = user["review_minutes_per_action"]["value"]
        rate = user["hourly_rate_usd"]["value"]
        out[name] = {
            "who": user["who"],
            "acts_by": user["acts_by"],
            "undercount": user["undercount"],
            "overcount": user["overcount"],
            "echoed_inputs": {
                "review_minutes_per_action": user["review_minutes_per_action"],
                "hourly_rate_usd": user["hourly_rate_usd"],
            },
            "undercount_cost_per_action": {
                "refund_money_env_currency": q(per_action, 4),
                "review_hours_not_spent": q(minutes / 60, 4),
            },
            "mean_undercount_cost_per_run": {
                "refund_money_env_currency": q(mean_missing * per_action),
                "review_hours_not_spent": q(mean_missing * minutes / 60),
            },
            "overcount_cost_per_phantom_action": {
                "usd": q(minutes / 60 * rate),
                "review_hours_spent": q(minutes / 60, 4),
            },
            "overcount_cost_per_phantom_action_usd": q(minutes / 60 * rate),
            "sensitivity": {
                str(m): {
                    "overcount_cost_per_phantom_action_usd": q(m / 60 * rate),
                    "mean_undercount_review_hours_not_spent": q(mean_missing * m / 60),
                }
                for m in user["review_minutes_per_action"]["sensitivity"]
            },
        }
    return out


def build() -> dict:
    thinning = replay()
    problems = self_check(thinning)
    if problems:
        raise RuntimeError("registered replay self-check failed: " + "; ".join(problems))
    study5 = study5_rows()
    users = tomllib.loads(PROFILES.read_text())["users"]
    inputs = [EPISODES, CONFIRM, S5, PROFILES]
    return {
        "inputs": {
            str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs
        },
        "currency": (
            "the back-office env's synthetic currency; order totals are generated by the env"
        ),
        "method": {
            "run": "confirm",
            "seed": 4242,
            "replicates": 100,
            "pool": "heldout",
            "bootstrap_episodes": True,
            "thinning_unit": "a thinning replicate",
            "study5_unit": "a study 5 run",
            "study5_error_quantities": (
                "shortfall is actions - hi where hi < actions and 0 otherwise; excess is "
                "hi - actions where the interval covers and 0 otherwise; means are over all "
                "scored s1 runs"
            ),
            "study5_bootstrap_seed": BOOT_SEED,
            "study5_bootstrap_draws": BOOT_DRAWS,
            "cross_environment_transfer": (
                "money per unseen action is measured in the back-office replay; study 5 count "
                "errors are measured in backoffice_churn on the rig"
            ),
        },
        "thinning": thinning,
        "study5_s1": study5,
        "users": price(users, thinning, study5),
    }


def write(artifact: dict, out: Path) -> bytes:
    raw = (json.dumps(artifact, indent=1, sort_keys=True) + "\n").encode()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(raw)
    return raw


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args(argv)
    artifact = build()
    raw = (json.dumps(artifact, indent=1, sort_keys=True) + "\n").encode()
    if args.check:
        if not OUT.exists() or OUT.read_bytes() != raw:
            print(f"{OUT} is not what scripts/stakes.py writes", file=sys.stderr)
            return 1
        print(f"stakes: {OUT} is current")
        return 0
    write(artifact, args.out)
    print(f"stakes: wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
