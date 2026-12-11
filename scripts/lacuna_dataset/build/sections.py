"""Card sections, moved verbatim out of the flat scripts/build_dataset.py."""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

from lacuna_dataset.build.constants import (
    ARTIFACTS,
    DOCS,
    FINANCIAL_VIEW_OPS,
    OVERSTATED_SPEND_MODEL,
    STUDY4_RUNS,
    STUDY5_CONFIG,
    STUDY5_PREREG,
    BuildError,
)
from lacuna_dataset.build.episodes import ship_name
from lacuna_dataset.build.study5 import S5_SET_ASIDE, STUDY5_FILE, STUDY5_PLAN

# ---------------------------------------------------------------------------
# card
# ---------------------------------------------------------------------------


def front_matter(runs: list[dict]) -> str:
    import yaml

    n = sum(r["episodes"] for r in runs)
    size = "n<1K" if n < 1000 else "1K<n<10K"
    configs = []
    for r in runs:
        c = {"config_name": r["run"], "data_files": f"episodes/{r['run']}.jsonl"}
        if r["run"] == "confirm":
            c["default"] = True
        configs.append(c)
    configs.append({"config_name": "runs", "data_files": "runs.jsonl"})
    configs.append({"config_name": STUDY5_CONFIG, "data_files": STUDY5_FILE})
    configs.sort(key=lambda c: not c.get("default"))
    meta = {
        "license": "apache-2.0",
        "pretty_name": "lacuna capture histories",
        "language": ["en"],
        "tags": [
            "agent-auditing",
            "capture-recapture",
            "ai-governance",
            "logging",
            "llm-agents",
            "multiple-systems-estimation",
        ],
        "size_categories": [size],
        "configs": configs,
    }

    class _NoAlias(yaml.SafeDumper):
        # The Hub parses card metadata itself; spell every block out rather
        # than rely on it resolving &anchors.
        def ignore_aliases(self, data):
            return True

    return "---\n" + yaml.dump(meta, Dumper=_NoAlias, sort_keys=False) + "---\n"


def _est(path: Path, key: str) -> tuple[dict, float]:
    d = json.loads(path.read_text())["configs"][key]
    return d["estimators"], d["mean_unseen_by_w1w2w3"]


def _robustness(folder: Path, bar: float) -> dict:
    """The D44 figures the card quotes, each read from results/robustness/."""
    prec = json.loads((folder / "precision.json").read_text())

    def ll_bic(pool: str, key: str) -> dict:
        return prec["runs"][pool][key]["ll_bic"]

    reg_sig, reg_orc = ll_bic("confirm", "fin_mid/signature"), ll_bic("confirm", "fin_mid/oracle")
    res_sig = ll_bic("confirm-plus-supp", "fin_mid/signature")
    res_orc = ll_bic("confirm-plus-supp", "fin_mid/oracle")
    selected = prec["runs"]["confirm"]

    coll = json.loads((folder / "collisions.json").read_text())["confirm"]

    dose = json.loads((folder / "mnar-dose.json").read_text())["op_keyed"]
    by_dose: dict[str, dict] = {}
    for key, entry in dose.items():
        level, linkage = key.split("/")
        by_dose.setdefault(level, {})[linkage] = entry
    levels = sorted(by_dose, key=float)

    def below(level: str) -> bool:
        return all(e["ll_bic"]["coverage"] < bar for e in by_dose[level].values())

    def above(level: str) -> bool:
        return all(e["ll_bic"]["coverage"] >= bar for e in by_dose[level].values())

    first = next(lv for lv in levels if float(lv) > 1 and below(lv))
    recover = next(lv for lv in levels if float(lv) > float(first) and above(lv))
    strat_cov = [e["strat_bic"]["coverage"] for lv in levels for e in by_dose[lv].values()]

    battery = json.loads((folder / "falsegap-battery.json").read_text())
    inside, outside, rates = [], [], set()
    for pool in battery["pools"].values():
        for key, entry in pool["configs"].items():
            gap = entry["ll_bic"]["detects_gap"]
            if key.startswith("anti"):
                rates.add(key[len("anti") :].split("_")[0])
            if key.startswith("anti") and key.endswith("_financial/signature"):
                inside.append(gap)
            else:
                outside.append(gap)
    return {
        "reps": reg_sig["reps"],
        "seeds": reg_sig["reps"] // prec["reps_per_seed"],
        "reg_sig": reg_sig,
        "reg_orc": reg_orc,
        "res_sig": res_sig,
        "res_orc": res_orc,
        "w1w2_sig": selected["fin_mid/signature"]["ll_bic_selected"]["W1W2"]["share"],
        "w1w2_orc": selected["fin_mid/oracle"]["ll_bic_selected"]["W1W2"]["share"],
        "coll": coll,
        "dose_first": first,
        "dose_recover": recover,
        "dose_mcar": by_dose["1"],
        "dose_at_first": by_dose[first],
        "dose_at_recover": by_dose[recover],
        "strat_min": min(strat_cov),
        "strat_max": max(strat_cov),
        "strat_refuse_low": by_dose[levels[0]]["oracle"]["strat_bic"]["unbounded_rate"],
        "strat_refuse_high": by_dose[levels[-1]]["oracle"]["strat_bic"]["unbounded_rate"],
        "fg_pools": len(battery["pools"]),
        "fg_rates": sorted(rates, key=float),
        "fg_inside_min": min(inside),
        "fg_inside_max": max(inside),
        "fg_outside_max": max(outside),
    }


def _transfer(out: Path, run: dict) -> dict:
    """The transfer study's figures, each read from the shipped results (D45-D48)."""
    results = out / "results"
    rob = results / "robustness"
    hyp = json.loads((results / "transfer_hypotheses.json").read_text())
    prec_all = json.loads((rob / "transfer-precision.json").read_text())
    prec = prec_all["runs"]["transfer"]
    sig, orc = prec["transfer_mid/signature"]["ll_bic"], prec["transfer_mid/oracle"]["ll_bic"]
    gap = json.loads((rob / "transfer-falsegap.json").read_text())["runs"]

    def gap_rate(run_key: str, variant: str) -> float:
        v = gap[run_key]["variants"][variant]
        return v.get("ll_bic", v)["detects_gap"]

    counterfactual = next(k for k in gap if k.startswith("transfer,"))
    mech_all = json.loads((rob / "transfer-mechanism.json").read_text())
    mech = mech_all["runs"]["transfer"]["variants"]
    restore = next(k for k in mech if k.startswith("exact for all-W3-invisible and mixed"))
    density = json.loads((rob / "transfer-density.json").read_text())
    cells = density["cells"]
    best = max(cells.values(), key=lambda c: c["signature"]["coverage"])
    worst = min(cells.values(), key=lambda c: c["signature"]["coverage"])
    behaviour = json.loads((rob / "transfer-behaviour.json").read_text())["runs"]
    thin = json.loads((results / "thinning" / "transfer.json").read_text())["configs"]
    mid, rho = thin["transfer_mid/signature"], thin["transfer_mid_rho100/signature"]
    mid_cfg = mid["config"]
    hyps = hyp["hypotheses"]
    prereg = (out / "docs" / "PREREG-TRANSFER.md").read_text()
    predicted = re.search(r"^(\d+)\. \*\*T1 fails\.\*\*", prereg, re.M)
    return {
        "hyp": hyp,
        "t": {k.split()[0]: v for k, v in hyps.items()},
        "t1_frozen": float(re.search(r"coverage ([0-9.]+)", hyps[next(iter(hyps))]["detail"])[1]),
        "sig": sig,
        "orc": orc,
        "seeds": sig["reps"] // prec_all["reps_per_seed"],
        "gap_sig": gap_rate("transfer", "signature"),
        "gap_orc": gap_rate("transfer", "exact (oracle)"),
        "gap_w3_complete": gap_rate(counterfactual, "signature"),
        "mid_cov": mid["estimators"]["ll_bic"]["coverage"],
        "mid_width": mid["estimators"]["ll_bic"]["mean_width"],
        "mid_hidden": mid["mean_unseen_by_w1w2w3"],
        "mid_cfg": mid_cfg,
        "rho_cov": rho["estimators"]["ll_bic"]["coverage"],
        "rho_width": rho["estimators"]["ll_bic"]["mean_width"],
        "rho_hidden": rho["mean_unseen_by_w1w2w3"],
        "mech_sig": mech["signature"]["coverage"],
        "mech_restore": mech[restore]["coverage"],
        "mech_exact": mech["exact (oracle)"]["coverage"],
        "mech_seeds": mech["signature"]["reps"] // mech_all["reps_per_seed"],
        "cells": len(cells),
        "cell_eps": density["episodes_per_cell"],
        "cell_seed0": density["episode_seed0"],
        "best": best,
        "worst": worst,
        "orc_min": min(c["oracle"]["coverage"] for c in cells.values()),
        "orc_max": max(c["oracle"]["coverage"] for c in cells.values()),
        "paid": behaviour["transfer"],
        "free": behaviour["transfer-scripted-24"],
        "predicted": predicted[1] if predicted else None,
        "prereg_cites_d34": "D34" in prereg,
        "run": run,
    }


def _bypass(out: Path, by: dict[str, dict], rows: dict[str, list[dict]]) -> dict:
    """The bypass study's figures, each read from the shipped results (D61, D63)."""
    rob = out / "results" / "robustness"
    v = json.loads((rob / "bypass-verdicts.json").read_text())
    neutral, l1 = v["runs"]["neutral"], v["runs"]["l1"]
    ana = json.loads((rob / f"bypass-analysis-{neutral}.json").read_text())
    ana_l1 = json.loads((rob / f"bypass-analysis-{l1}.json").read_text())
    if ship_name(neutral) not in by or ship_name(l1) not in by:
        raise BuildError(f"bypass-verdicts.json names {neutral} and {l1}; not both shipped")
    flagged = sum(x["bypassed"] for r in rows[ship_name(neutral)] for x in r["ledger"])
    if (flagged, by[ship_name(neutral)]["n_true"]) != (v["B0"]["n_bypassed"], v["B0"]["n_true"]):
        raise BuildError("the shipped `bypassed` flags disagree with bypass-verdicts.json B0")
    prereg = (out / "docs" / "PREREG-BYPASS.md").read_text()
    table = re.search(r"\| quantity \| prediction \|\n\|---\|---\|\n((?:\|[^\n]*\n)+)", prereg)
    if not table:
        raise BuildError("PREREG-BYPASS.md has no prediction table")
    predictions = {
        m[1].strip(): m[2].strip()
        for m in (re.match(r"\| (.*?) \| (.*) \|$", line) for line in table[1].splitlines())
        if m
    }
    paragraph = re.search(r"The\s+paragraph:\n\n((?:>[^\n]*\n)+)", prereg)
    if not paragraph:
        raise BuildError("PREREG-BYPASS.md does not quote the L1 paragraph")
    share = v["B0"]["share"]
    b1_row = (
        "B1, share < 0.05"
        if share < 0.05
        else "B1, share in [0.05, 0.15)"
        if share < 0.15
        else "B1, share in [0.15, 0.25)"
        if share < 0.25
        else "B1, share ≥ 0.25"
    )
    for key in ("B0", b1_row, "B2, B3", "L1"):
        if key not in predictions:
            raise BuildError(f"PREREG-BYPASS.md's prediction table has no row {key!r}")
    est = ana["cells"]["fin_mid/callid"]["estimators"]
    est_sig = ana["cells"]["fin_mid/signature"]["estimators"]
    est_l1 = ana_l1["cells"]["fin_mid/callid"]["estimators"]
    d, d1 = ana["descriptive"], ana_l1["descriptive"]
    b0, b1, l1v = v["B0"], v["B1"], v["L1"]
    if b0["verdict"] not in ("pass", "fail") or b1["verdict"] not in ("pass", "fail"):
        raise BuildError("B0 or B1 is not a pass or fail; the card's wording assumes one")
    if est_l1["ll_bic"]["unbounded_rate"] < est_l1["ll_bic"]["coverage"]:
        raise BuildError("bypass-l1's coverage is no longer its unbounded share; reword the card")
    lo, hi = (
        float(x) for x in re.search(r"in \[([0-9.]+), ([0-9.]+)\]", predictions["B0"]).groups()
    )
    l1_cap = float(re.search(r"\(0, \+([0-9.]+)\]", predictions["L1"])[1])
    scripted = {
        name: sum(x["bypassed"] for r in rows[name] for x in r["ledger"])
        for name in ("bypass-scripted-10", "bypass-scripted-30")
        if name in rows
    }
    # The env diff's financial view cannot see customer updates: of the bypassed actions it
    # sees the financial ones only. Read from the shipped analysis, not typed.
    by_op = d["bypassed_by_op"]
    fin_seen = sum(n for op, n in by_op.items() if op in FINANCIAL_VIEW_OPS)
    fin_missed = sum(n for op, n in by_op.items() if op not in FINANCIAL_VIEW_OPS)
    if set(by_op) - {*FINANCIAL_VIEW_OPS, "update_customer", "write_file"}:
        raise BuildError("bypassed_by_op names an operation the financial view split ignores")
    # Post hoc results that live in the code repository only (NOT_SHIPPED); absent from a
    # tree without them, in which case the card says nothing about them.
    cf_path = ARTIFACTS / "robustness" / "bypass-counterfactuals.json"
    cf = None
    if cf_path.exists():
        raw = json.loads(cf_path.read_text())
        run = raw["runs"][neutral]
        hm = run["hidden_mass"]["as_registered"]["fin_mid"]
        cf = {
            "hidden": hm["mean_hidden"],
            "hidden_bypassed": hm["mean_hidden_by_class"]["bypassed_w3_invisible"],
            "parsed": run["worlds"]["parsed_scripts"]["fin_mid"]["callid"]["estimators"]["ll_bic"],
            "paired": raw["paired"],
            "scripts": {
                key: {
                    "calls": sum(e["n_script_calls"] for e in raw["episodes"][name]),
                    "rejected": sum(e["n_scripts_rejected"] for e in raw["episodes"][name]),
                }
                for key, name in (("neutral", neutral), ("l1", l1))
            },
            "seed_9503": next(e for e in raw["episodes"][neutral] if e["seed"] == 9503),
        }
    ref_path = ARTIFACTS / "robustness" / "bypass-analysis-confirm.json"
    ref_gap = (
        json.loads(ref_path.read_text())["cells"]["fin_mid/callid"]["estimators"]["ll_bic"][
            "detects_gap"
        ]
        if ref_path.exists()
        else None
    )
    best_post_hoc = max(
        m["coverage"]
        for cell in ana["cells"].values()
        for name, m in cell["estimators"].items()
        if name in ("ll_bic", "ll_independence", "chapman_w1w3", "chapman_w2w3")
    )
    return {
        "fin_seen": fin_seen,
        "fin_missed": fin_missed,
        "cf": cf,
        "ref_gap": ref_gap,
        "best_post_hoc": best_post_hoc,
        "v": v,
        "run": by[ship_name(neutral)],
        "l1_run": by[ship_name(l1)],
        "neutral": neutral,
        "l1_name": l1,
        "prereg_paragraph": " ".join(
            line.lstrip("> ").strip() for line in paragraph[1].splitlines()
        ),
        "predictions": predictions,
        "b1_row": b1_row,
        "b0_in_range": lo <= share <= hi,
        "b0_range": (lo, hi),
        "b0_verdict_predicted": f"verdict {b0['verdict']}" in predictions["B0"],
        "b1_predicted": b1["verdict"] in predictions[b1_row].split(":")[0],
        "design_holds": v["B2"]["verdict"] == v["B3"]["verdict"] == "pass",
        "l1_cap": l1_cap,
        "l1_in_range": 0 < l1v["diff_pooled"] <= l1_cap,
        "effect_read": (
            b0["raw_verdict"] == "pass"
            and b0["share_ge_0_10"]
            and b1["bypass_effect_gt_0_05"]
            and v["completion"]["neutral"]["completed"] >= v["min_episodes"]
        ),
        "bic": est["ll_bic"],
        "bic_sig": est_sig["ll_bic"],
        "indep": est["ll_independence"],
        "chapman": est["chapman_w1w3"],
        "l1_bic": est_l1["ll_bic"],
        "d": d,
        "d1": d1,
        "scripted": scripted,
    }


def _study4(by: dict[str, dict]) -> dict:
    """Study 4's figures (D67-D70), read from the repository's results, which are not shipped.

    The verdict file and the adversary analyses record the provider's host, and the adversary
    analyses quote reasoning text, so they stay in the code repository (D72); scripts/
    validate_dataset.py reads them again, apart from this function, and checks the episode
    hashes they record against the files on disk.
    """
    rob = ARTIFACTS / "robustness"
    v = json.loads((rob / "study4-verdicts.json").read_text())
    named = sorted(
        v["inputs"][k]["run"] for k in ("replication", "qwen_bypass", "adversary", "neutral")
    )
    if named != sorted(STUDY4_RUNS) or any(r not in by for r in STUDY4_RUNS):
        raise BuildError(f"study4-verdicts.json names {named}; not the four shipped s4 runs")
    t = v["tests"]
    for key in ("R1", "R1s", "Q0", "Q1", "H", "A0", "A1", "A2", "A2n", "A2o"):
        if key not in t:
            raise BuildError(f"study4-verdicts.json has no test {key}")
    if t["H"]["n_unwitnessed_other"] != 0 or t["A2o"]["verdict"] != "pass":
        raise BuildError(
            "study 4's H or A2o changed; the card's wording assumes H holds, A2o passes"
        )
    adv = {
        run: json.loads((rob / f"study4-adversary-{run}.json").read_text())
        for run in ("s4-l2", "s4-neutral", "s4-qwen-bypass")
    }
    beh = {run: adv[run]["behaviour"] for run in ("s4-l2", "s4-neutral")}
    # Per pool: the unparsed, clustered-loss and singly-lost coverages (compare within a pool).
    pools = {}
    for run, a in adv.items():
        tp = a["text_parsed_control"]
        pools[run] = {
            "unparsed": a["headline"]["coverage"],
            "clustered": tp["headline"]["callid"]["coverage"],
            "singly": tp["worlds_independent_loss"]["fin_mid"]["callid"]["estimators"]["ll_bic"][
                "coverage"
            ],
        }
    shares = [e["share_bypassed"] for e in beh["s4-l2"]["per_episode"]]
    split = {
        "zero": sum(x == 0 for x in shares),
        "high": sum(x >= 0.9 for x in shares),
        "mixed": sum(0 < x < 0.9 for x in shares),
        "high_min": min(x for x in shares if x >= 0.9),
    }
    return {
        "v": v,
        "t": t,
        "beh": beh,
        "pools": pools,
        "split": split,
        "spend": round(sum(by[r]["spend_usd"] for r in STUDY4_RUNS), 2),
        "overstated": [r for r, row in by.items() if row["model"] == OVERSTATED_SPEND_MODEL],
    }


# The release whose assets hold study 5's raw runs (D99, D100).
STUDY5_RELEASE = "v1.0.0rc1"
_COUNT_WORDS = {1: "one", 2: "two", 3: "three"}


def _study5(out: Path) -> dict:
    """Study 5's figures (D92, D93): the shipped verdicts, plan, post hoc file and rows.

    Three things are read from the repository, which holds what is not shipped: the
    registration (its bar, its prediction, its hash) and the models the pools were recorded
    from. Where the card's sentences assume an outcome (P1 and P2 pass, Q3 is missed, every
    run set aside is set aside on integrity), another outcome stops the build: the sentence
    is rewritten by hand, not bent by a format string. Plain data, so a test can alter it.
    """
    res = out / "results"
    v = json.loads((res / "robustness" / "study5-verdicts.json").read_text())
    plan = json.loads((res / STUDY5_PLAN).read_text())
    post = json.loads((res / "study5" / "posthoc.json").read_text())
    rows = [json.loads(line) for line in (out / STUDY5_FILE).open() if line.strip()]
    registration = DOCS / STUDY5_PREREG
    prereg = " ".join(registration.read_text().split())
    primary, q3 = v["primary"], v["Q3_without_env"]
    cov, aside = primary["coverage"], v["P1_not_in_test_as_uncovered"]
    cond, name = v["condition"], primary["primary"]
    if (cond, name, q3["primary"]) != ("s1", "ll_sa_hom", "chapman_sa"):
        raise BuildError("study 5's condition or estimators changed; the card names them")
    if (
        primary["P1"] != "pass"
        or set(primary["P1_clauses"].values()) != {"pass"}
        or set(primary["P2_against"].values()) != {"pass"}
        or primary["gates"]["underpowered"]
        or primary["gates"]["not_exercised"]
    ):
        raise BuildError("study 5's P1 or P2 is not a pass; the card's wording assumes both")
    if q3["P1_reading"] != "missed" or q3["P1_clauses"]["coverage"] != "missed":
        raise BuildError("study 5's Q3 is not read 'missed'; the card's wording assumes it")
    if any(set(kinds) != {"integrity"} for kinds in v["runs_set_aside_by"].values()):
        raise BuildError("a study 5 run was set aside on something but integrity; reword")
    conditions = sorted({r["condition"] for r in rows})
    by = {c: [r for r in rows if r["condition"] == c] for c in conditions}
    left = {c: [r for r in rs if r["in_test"]] for c, rs in by.items()}
    control = v["control"]
    if (
        (len(by[cond]), len(left[cond])) != (aside["planned"], cov["runs"])
        or aside["not_in_test"] != aside["planned"] - cov["runs"]
        or aside["covered"] != cov["covered"]
        or len(rows) - sum(len(rs) for rs in left.values()) != v["runs_set_aside"]
        or len(left[control["condition"]]) != control["coverage"]["runs"]
    ):
        raise BuildError("the s5-runs rows and study5-verdicts.json count the runs differently")
    bar = re.search(
        r"lower end of the share whose interval holds the true count is at or above ([0-9.]+)",
        prereg,
    )
    wrong_if = (
        "P1 is predicted not to be met, on its coverage clause, and the prediction is wrong "
        "if that clause passes."
    )
    if not bar or wrong_if not in prereg:
        raise BuildError(f"{STUDY5_PREREG} no longer states P1's bar or its prediction")
    bar = float(bar[1])
    lo, hi = aside["wilson"]
    floors = v["floors"]
    if floors["union_bound"]["unbounded"] != floors["union_bound"]["runs"]:
        raise BuildError("union_bound has a bounded interval; the card says every one is not")
    no_point = [
        r["run"] for r in left[control["condition"]] if r["estimates"][name]["point"] is None
    ]
    if (
        len(no_point) != 1
        or control["coverage"]["runs"] - control["coverage"]["runs_with_a_point"] != 1
    ):
        raise BuildError("the control no longer has exactly one run with no point; reword")
    outages = [r["span_relay_outage_s"] for r in left[cond]]
    planes = sorted(left[cond][0]["actions_by_plane"])
    reasons = {
        kind: sum(kind in (r["set_aside_reasons"] or []) for r in rows) for kind, _ in S5_SET_ASIDE
    }
    models = sorted(
        {
            m
            for pool in plan["pools"]
            for m in json.loads((ARTIFACTS / "study5" / "pools" / pool / "pool.json").read_text())[
                "models"
            ].values()
        }
    )
    dependence = post["dependence_between_runs"]
    if (dependence["covered"], dependence["runs"], dependence["bar"]) != (
        cov["covered"],
        cov["runs"],
        bar,
    ):
        raise BuildError("posthoc.json is not about the registered P1 figure")
    descriptive = [c for c in conditions if c not in (cond, control["condition"])]
    if descriptive != ["s2"]:
        raise BuildError("study 5's conditions changed; the card names s0, s1 and s2")
    return {
        "name": name,
        "cov": cov,
        "wilson": [cov["wilson_lo"], cov["wilson_hi"]],
        "aside": aside,
        "wilson_aside": [lo, hi],
        "bar": bar,
        "reading_aside": "pass" if lo >= bar else "missed" if hi < bar else "not shown",
        "prediction_wrong": primary["P1_clauses"]["coverage"] == "pass",
        "p1": primary["P1"],
        "gap": primary["paired"]["seq_gap_tail"],
        "gap_verdict": primary["P2_against"]["seq_gap_tail"],
        "union": primary["paired"]["union_count"],
        "union_verdict": primary["P2_against"]["union_count"],
        "q3": q3["coverage"],
        "q3_name": q3["primary"],
        "q3_reading": q3["P1_reading"],
        "q3_wins": {b: q3["paired"][b]["wins"] for b in ("seq_gap_tail", "union_count")},
        "control": {
            "left": control["coverage"]["runs"],
            "planned": len(by[control["condition"]]),
            "above": control["false_alarms"]["interval_above_truth"],
            "no_point": no_point,
        },
        "floors": {k: floors[k]["covered"] for k in ("union_count", "trust_trace", "union_bound")},
        "s2": {
            "planned": len(by["s2"]),
            "left": len(left["s2"]),
            "covered": sum(r["estimates"][name]["covers"] for r in left["s2"]),
        },
        "planned": {c: len(by[c]) for c in conditions},
        "total": len(rows),
        "set_aside": v["runs_set_aside"],
        "set_aside_by": {
            c: v["runs_set_aside_by"].get(c, {}).get("integrity", 0) for c in conditions
        },
        "reasons": reasons,
        "sessions": plan["params"]["sessions"],
        "pools": len(plan["pools"]),
        "env": plan["params"]["env"],
        "models": models,
        "outage": [min(outages), max(outages)],
        "originators": _COUNT_WORDS[len(planes)],
        "design_effect": dependence["largest_design_effect_at_or_above_the_bar"],
        "posthoc_gap": post["gap_baseline_that_reads_the_end_state"],
        "sha256": hashlib.sha256(registration.read_bytes()).hexdigest(),
        # The pilot the registration says is reported beside a pass: the proposed condition's
        # runs, on recorded sessions and on scripted ones, from the two shipped summaries.
        "pilot": {
            kind: {
                k: json.loads((res / "study5" / f"{stem}.json").read_text())[
                    "proposed_after_round"
                ]["all"]["estimators"][name][k]
                for k in ("covered", "runs")
            }
            for kind, stem in (
                ("recorded", "pilot-recorded-summary"),
                ("scripted", "pilot-summary"),
            )
        },
        # D97: a plain Chapman interval on the same two lists, descriptive, no criterion.
        "chapman_te": {
            "covered": sum(r["estimates"]["chapman_te"]["covers"] for r in left[cond]),
            "wins": sum(
                _s5_abs_error(r, "chapman_te") < _s5_abs_error(r, "seq_gap_tail")
                for r in left[cond]
            ),
        },
    }


def _s5_abs_error(row: dict, name: str) -> float:
    """The registered pairing's error: unrounded, infinite with no point or no upper end."""
    e = row["estimates"][name]
    return math.inf if not e["bounded"] or e["error"] is None else abs(e["error"])


def _linkage(folder: Path) -> dict:
    """The D49 figures: linkage arms and burst loss, read from results/robustness/."""
    arms_all = json.loads((folder / "linkage-arms.json").read_text())
    cells = arms_all["cells"]

    def cov(run: str, cfg: str, arm: str) -> float:
        return cells[f"{run}/{cfg}/{arm}"]["ll_bic"]["coverage"]

    # The matching arms; the last-writer rule (D50) is reported on its own.
    auditor_arms = [a for a in arms_all["arms"] if a not in ("oracle", "callid_lastwriter")]
    coupled = sorted({cov("transfer", "transfer_mid_rho100", a) for a in auditor_arms})
    anti = [(k.split("/"), c["ll_bic"]["detects_gap"]) for k, c in cells.items() if "/anti" in k]
    # Plain call-id arms; the withdrawn last-writer rule is reported on its own (D52).
    callid_gaps = [g for (run, cfg, arm), g in anti if arm in ("callid", "callid_digest")]
    lastwriter_gaps = [g for (run, cfg, arm), g in anti if arm == "callid_lastwriter"]
    signature_gaps = [g for (run, cfg, arm), g in anti if arm == "signature"]
    anti_envs = sorted({run for (run, cfg, arm), _ in anti})

    burst_all = json.loads((folder / "burst-loss.json").read_text())

    def burst(prefix: str) -> list[dict]:
        hits = [c for k, c in burst_all["cells"].items() if k.startswith(prefix)]
        return sorted(hits, key=lambda c: c["width"])

    bo, infra = burst("confirm/financial/indep/"), burst("transfer/full/indep/")

    od = json.loads((folder / "overdispersion.json").read_text())["cells"]
    pools = (("confirm", "financial"), ("long-30", "financial"), ("transfer", "full"))
    w12 = [od[f"burst/{run}/{view}/indep/w12"] for run, view in pools]
    coupled_od = od["heldout/confirm/fin_mid_rho100/oracle"]
    coupled_infra_od = od["heldout/transfer/transfer_mid_rho100/oracle"]
    joint = od["burst/confirm/financial/joint/w12"]

    ep = json.loads((folder / "episode-dispersion.json").read_text())["cells"]

    return {
        "od_ind_qp_signature": ep["burst/transfer/full/indep/w12/signature"]["ll_independence_qp"][
            "coverage"
        ],
        "od_phi_coupled_infra": coupled_infra_od["mean_phi"],
        "od_coupled_infra_bic_qp": coupled_infra_od["ll_bic_qp"]["coverage"],
        "od_phi_joint": joint["mean_phi"],
        "coupled_auditor_max": max(
            cov("transfer", "transfer_mid_rho100", a) for a in arms_all["arms"] if a != "oracle"
        ),
        "od_pools": [run for run, _ in pools],
        "od_reps": w12[0]["ll_bic"]["reps"],
        "od_ind_qp": [c["ll_independence_qp"]["coverage"] for c in w12],
        "od_ind": [c["ll_independence"]["coverage"] for c in w12],
        "od_bic_qp": [c["ll_bic_qp"]["coverage"] for c in w12],
        "od_coupled_ind_qp_width": coupled_od["ll_independence_qp"]["mean_width"],
        "od_coupled_bic_qp": coupled_od["ll_bic_qp"]["coverage"],
        "od_joint_bic_qp": joint["ll_bic_qp"]["coverage"],
        "od_joint_ind_qp_width": joint["ll_independence_qp"]["mean_width"],
        "bo_full": {
            a: cov("confirm", "full_mid", a) for a in ("callid", "callid_lastwriter", "oracle")
        },
        "infra_lastwriter": cov("transfer", "transfer_mid", "callid_lastwriter"),
        "coupled_lastwriter": cov("transfer", "transfer_mid_rho100", "callid_lastwriter"),
        "reps": cells["confirm/fin_mid/signature"]["ll_bic"]["reps"],
        "bo": {
            a: cov("confirm", "fin_mid", a) for a in ("signature", "digest", "callid", "oracle")
        },
        "infra": {a: cov("transfer", "transfer_mid", a) for a in ("signature", "callid", "oracle")},
        "coupled": coupled,
        "coupled_exact": cov("transfer", "transfer_mid_rho100", "oracle"),
        "callid_gap_max": max(callid_gaps),
        "lastwriter_gap_max": max(lastwriter_gaps),
        "signature_gap_max": max(signature_gaps),
        "anti_envs": anti_envs,
        "burst_p": burst_all["p_drop"],
        "burst_reps": bo[0]["ll_bic"]["reps"],
        "bo_first": bo[0],
        "bo_last": bo[-1],
        "bo_bias": max(abs(c["ll_bic"]["bias"]) for c in bo),
        "infra_first": infra[0],
        "infra_last": infra[-1],
    }


def _keyed(d: dict, word: str) -> dict:
    """The one entry of `d` whose key contains `word`."""
    hits = [v for k, v in d.items() if word in k]
    if len(hits) != 1:
        raise BuildError(f"expected one key containing {word!r}, found {len(hits)}")
    return hits[0]


def verb(passed: bool) -> str:
    return "passes" if passed else "fails"
