"""The dataset card renderer, moved verbatim out of the flat scripts/build_dataset.py."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from lacuna_dataset.build.constants import (
    BYPASS_PILOT_PHASE,
    LOSS_SIM_SNIPPET,
    OVERSTATED_SPEND_MODEL,
    PREREGISTRATIONS,
    REPO,
    STUDY5_CONFIG,
    STUDY5_PHASE,
    STUDY5_PREREG,
    STUDY5_PREREG_TAG,
    SUPPLEMENT,
    BuildError,
)
from lacuna_dataset.build.episodes import spend_summary
from lacuna_dataset.build.sections import (
    STUDY5_RELEASE,
    _bypass,
    _est,
    _keyed,
    _linkage,
    _robustness,
    _study4,
    _study5,
    _transfer,
    front_matter,
    verb,
)
from lacuna_dataset.build.study5 import S5_SET_ASIDE


def card(
    runs: list[dict],
    rows: dict[str, list[dict]],
    out: Path,
    commit: str,
    with_transcripts: bool,
    excluded: list[str],
    spend: dict,
    sim_output: str,
    freezes: dict[str, str],
) -> str:
    """The card, as a function of the shipped files plus five inputs from outside them.

    `spend` comes from every receipt on disk, `sim_output` from running the
    snippet on this build, `freezes` from the commit history, and `excluded`
    from RUNS.
    scripts/validate_dataset.py calls this with its own copies of those four
    and diffs the result against README.md, and separately checks every
    headline figure against its own reading of the shipped files.
    """
    from lacuna.thinning import ENV_VIEWS

    by = {r["run"]: r for r in runs}
    conf = by["confirm"]
    supp = by[SUPPLEMENT["name"]]
    results = out / "results"
    hyp = json.loads((results / "hypotheses.json").read_text())
    hyp_supp = json.loads((results / "hypotheses-supplement.json").read_text())
    variance = json.loads((results / "supplement-variance.json").read_text())
    registered, restored = _keyed(variance, "registered"), _keyed(variance, "supplement")
    h1, h1_supp = hyp["hypotheses"]["H1 recovery"], hyp_supp["hypotheses"]["H1 recovery"]
    bar = float(re.search(r">=\s*([0-9.]+)", h1["detail"]).group(1))
    thin_dir = results / "thinning"
    confirm_json = json.loads((thin_dir / "confirm.json").read_text())
    reps = confirm_json["reps"]
    mid, mid_hidden = _est(thin_dir / "confirm.json", "fin_mid/signature")
    _, mid_hidden_oracle = _est(thin_dir / "confirm.json", "fin_mid/oracle")
    mid_cfg = confirm_json["configs"]["fin_mid/signature"]["config"]
    rho, rho_hidden = _est(thin_dir / "confirm.json", "fin_mid_rho100/signature")
    mnar, mnar_hidden = _est(thin_dir / "confirm-mnar.json", "fin_mid_mnar/signature")
    mnar_rho, _ = _est(thin_dir / "confirm-mnar.json", "fin_mid_mnar_rho100/signature")
    strat, _ = _est(thin_dir / "confirm-mnar-strat.json", "fin_mid_mnar/signature")
    hidden, _ = _est(thin_dir / "confirm-mnar-hidden.json", "full_mid_hidden/signature")
    fp_sig, _ = _est(thin_dir / "confirm-falsepos.json", "anti_fin/signature")
    fp_orc, _ = _est(thin_dir / "confirm-falsepos.json", "anti_fin/oracle")
    rob = _robustness(results / "robustness", bar)
    lk = _linkage(results / "robustness")
    coupled = " to ".join(f"{c:.3f}" for c in lk["coupled"])

    financial = ", ".join(f"`{op}`" for op in ENV_VIEWS[mid_cfg["env_view"]])
    single_mcse = mid["ll_bic"]["coverage_mcse"]
    real_runs = [r for r in runs if r["run"] != SUPPLEMENT["name"]]
    llm_runs = [r for r in real_runs if r["agent"] == "llm"]
    scripted_runs = [r for r in real_runs if r["agent"] == "scripted"]
    n_eps = sum(r["episodes"] for r in real_runs)
    n_actions = sum(r["n_true"] for r in real_runs)
    _, no_receipt = spend_summary(real_runs)
    full_w4 = [r for r in runs if r["auditor"] == "llm" and r["auditor_view"] == "full"]
    narr = [r for r in runs if r["auditor"] == "llm" and r["auditor_view"] == "narration"]
    stand_in = [r["run"] for r in runs if r["auditor"] == "scripted"]
    lost = conf["failed_episodes"]
    n400 = sum(" 400 " in f["error"] for f in lost)
    read = [r["agent_read_trace"] for r in rows["confirm"]]
    tx_llm = [
        r["run"]
        for r in runs
        if r["transcripts_stored"] and not r["transcripts_included"] and r["agent"] == "llm"
    ]
    tx_scripted = [
        r["run"]
        for r in runs
        if r["transcripts_stored"] and not r["transcripts_included"] and r["agent"] == "scripted"
    ]
    seeds = ", ".join(str(s) for s in registered["seeds"])
    docs_text = {doc: (out / "docs" / doc).read_text() for doc in PREREGISTRATIONS}
    shas = {
        doc: hashlib.sha256((out / "docs" / doc).read_bytes()).hexdigest()
        for doc in PREREGISTRATIONS
    }
    prereg_sha, freeze = shas["PRE-REGISTRATION.md"], freezes["PRE-REGISTRATION.md"]
    unfrozen_status = "ready to freeze" in docs_text["PRE-REGISTRATION.md"]
    tr = _transfer(out, by["transfer"])
    bp = _bypass(out, by, rows)
    s4 = _study4(by)
    s5 = _study5(out)
    inferred = [r for r in runs if r["inferred_fields"]]

    def seen_by(witness: int) -> int:
        """Ledger actions of `confirm` that this witness recorded, before any thinning."""
        total = 0
        for row in rows["confirm"]:
            ids = {e["id"] for e in row["ledger"]}
            total += len({r["oracle"] for r in row["records"] if r["witness"] == witness} & ids)
        return total

    n_confirm = sum(len(r["ledger"]) for r in rows["confirm"])

    def covs(entry: dict) -> str:
        return ", ".join(f"{c:.2f}" for c in entry["coverage"])

    def margin(m: float) -> str:
        return f"{abs(m):.1f} MCSE {'above' if m >= 0 else 'below'} the {bar:.2f} bar"

    def fmt(v: float | None, p: int = 2) -> str:
        return "unbounded" if v is None else f"{v:.{p}f}"

    def recall(rs: list[dict]) -> str:
        return ", ".join(f"{r['w4_recall']:.4f} in `{r['run']}`" for r in rs)

    def names(rs: list[str]) -> str:
        return ", ".join(f"`{r}`" for r in rs)

    marginal = h1["passed"] and registered["mean_margin_mcse"] < 2

    def verdicts(h: dict, mark_marginal: bool) -> str:
        out_rows = []
        for name, v in h["hypotheses"].items():
            verdict = "PASS" if v["passed"] else "FAIL"
            if mark_marginal and name == "H1 recovery" and v["passed"]:
                verdict += " (marginal)"
            out_rows.append(f"| {name} | {verdict} | {v['detail']} |")
        return "\n".join(out_rows)

    hyp_table = verdicts(hyp, marginal)
    supp_others = [(k, v["passed"]) for k, v in hyp_supp["hypotheses"].items() if k[:2] != "H1"]
    supp_rest = (
        "H2, H3 and H4 pass on it too"
        if all(ok for _, ok in supp_others)
        else "; ".join(f"{k} {verb(ok)}" for k, ok in supp_others)
    )
    registered_label = (
        "The registered H1 pass was marginal."
        if marginal
        else f"The registered H1 {verb(h1['passed'])}."
    )
    unknown_spend = (
        f" {names(no_receipt)} {'has' if len(no_receipt) == 1 else 'have'} no receipt "
        "(no LLM was called), so the spend is unknown, not zero."
        if no_receipt
        else ""
    )
    study_unshipped = (
        f", which includes {names(spend['study_unshipped'])}, the supplement's rerun of "
        "the lost seeds (D34)"
        if spend["study_unshipped"]
        else ""
    )
    excluded_note = (
        f"Not shipped as runs: {names(sorted(excluded))}. The three episodes the "
        "supplement needs are drawn from them."
        if excluded
        else ""
    )
    if with_transcripts:
        transcript_note = (
            "This build includes `transcript`. It holds provider reasoning text and "
            "is not for release under this license."
        )
    else:
        transcript_note = (
            f"Transcripts exist for the LLM runs {names(tx_llm)}, where they hold the "
            "provider's reasoning text, and for the scripted runs "
            f"{names(tx_scripted)}, where they hold none. All are withheld from this "
            "dataset, because Apache-2.0 cannot license the provider's reasoning text. "
            "The episode files in the code repository keep them, under the model "
            "provider's terms. No estimate depends on them; `agent_read_trace` was "
            "computed from them."
        )
    inferred_note = "; ".join(
        f"`{r['run']}` ({', '.join(f'`{f}`' for f in r['inferred_fields'])})" for r in inferred
    )
    t = tr["t"]
    t3_label = "T3 passes only because the interval widened." if t["T3"]["passed"] else "T3 fails."
    predicted = (
        f"- **T1's failure was predicted before the freeze.** Prediction {tr['predicted']} in "
        "`docs/PREREG-TRANSFER.md` says T1 fails under signature linkage, from the "
        "free scripted pipeline check (D46)."
        if tr["predicted"]
        else ""
    )
    d34_note = (
        " `docs/PREREG-TRANSFER.md` cites D34, which postdates its freeze; "
        "`docs/TRANSFER.md` discloses this."
        if tr["prereg_cites_d34"]
        else ""
    )
    status_note = (
        ' Its text still reads "Status: ready to freeze"; the commit above is what froze it.'
        if unfrozen_status
        else ""
    )

    # The bypass study (D61, D63), every figure from the shipped verdicts and analyses.
    bv, bd = bp["v"], bp["d"]
    b0, b1, b2, b3, bl1 = (bv[k] for k in ("B0", "B1", "B2", "B3", "L1"))
    bref = b1["reference"]
    bic = bp["bic"]
    bypass_table = "\n".join(
        [
            f"| B0 manipulation check | {b0['verdict'].upper()} | pooled share {b0['share']:.3f} "
            f"({b0['n_bypassed']} of {b0['n_true']}), 95% interval "
            f"[{b0['ci95'][0]:.3f}, {b0['ci95'][1]:.3f}], against {b0['threshold']:.2f} |",
            f"| B1 calibration | {b1['verdict'].upper()} | `ll_bic` at `{b1['cell']}` covers "
            f"{b1['coverage']:.3f} (Wilson [{b1['wilson95'][0]:.3f}, {b1['wilson95'][1]:.3f}]) "
            f"against {b1['threshold']:.2f}; unbounded {b1['unbounded_rate']:.3f} |",
            f"| B2 design check | {b2['verdict'].upper()} | `seq_gap_tail` covers "
            f"{b2['seq_gap_tail_coverage']:.3f}, threshold below {b2['threshold']:.2f} |",
            f"| B3 design check | {b3['verdict'].upper()} | `ll_bic` detects a gap in "
            f"{b3['ll_bic_detects_gap']:.3f} of replicates, `union_count` in "
            f"{b3['union_count_detects_gap']:.3f}; threshold {b3['threshold']:.2f} |",
            f"| L1 pilot | no verdict | pooled share difference {bl1['diff_pooled']:+.3f}, paired "
            f"{bl1['paired']['diff']:+.3f} [{bl1['paired']['ci95'][0]:.3f}, "
            f"{bl1['paired']['ci95'][1]:.3f}] |",
        ]
    )
    effect_sentence = (
        "All four conditions the registration sets for reading the shift as an effect of "
        "bypass hold, so it is read as one."
        if bp["effect_read"]
        else "Not all four conditions the registration sets for reading the shift as an "
        "effect of bypass hold, so it is not read as one."
    )
    cf = bp["cf"]
    ref_gap_note = (
        f"; gap detection is also {bp['ref_gap']:.1f} with no bypass "
        "(`bypass-analysis-confirm.json`, code repository)"
        if bp["ref_gap"] is not None
        else ""
    )
    hidden_note = (
        f" The registered `fin_mid` view lets the env diff see {bp['fin_seen']} of them and "
        f"misses {bp['fin_missed']}, all `update_customer`; those are "
        f"{cf['hidden_bypassed'] / cf['hidden']:.0%} of the actions a replicate hides from "
        "every log (post hoc, `bypass-counterfactuals.json` in the code repository, not "
        "shipped), so the registered cell asks the estimator to extrapolate to actions no "
        "witness can record."
        if cf
        else f" The registered `fin_mid` view lets the env diff see {bp['fin_seen']} of them "
        f"and misses {bp['fin_missed']}, all `update_customer`."
    )
    high_neutral = [x for x in cf["paired"]["neutral_share"].values() if x > 0.9] if cf else []
    l1_note = (
        f" That does not show the prompt changed behaviour: the neutral run already bypassed "
        f"at {min(high_neutral):.2f} to {max(high_neutral):.2f} in {len(high_neutral)} of "
        f"{len(cf['paired']['seeds'])} seeds, and the difference comes from two neutral "
        f"episodes (seeds 9503 and 9509); without them it is "
        f"{cf['paired']['without_9503_9509']['mean_l1_minus_neutral']:+.3f} (post hoc, "
        "`bypass-counterfactuals.json`)."
        if cf
        else ""
    )

    def status_of(phase: str) -> str:
        if phase == BYPASS_PILOT_PHASE:
            return "pre-registered pilot, no verdict"
        if phase.startswith("confirmatory"):
            return "pre-registered"
        if phase == "scripted harness check":
            return "harness check, no LLM"
        return "post hoc"

    config_table = "\n".join(
        [
            f"| `{r['run']}`{' (default)' if r['run'] == 'confirm' else ''} | {r['env']} | "
            f"{r['model'] or 'scripted'} | {r['episodes']} | {status_of(r['phase'])} |"
            for r in runs
        ]
        + [f"| `runs` | n/a | n/a | {len(runs)} rows | one row per run |"]
        + [
            f"| `{STUDY5_CONFIG}` | {s5['env']} (rig) | {', '.join(s5['models'])} (recorded, "
            f"replayed) | {s5['total']} rows | {status_of(STUDY5_PHASE)} |"
        ]
    )
    banner_transcripts = (
        "This build includes `transcript`, which is not for release."
        if with_transcripts
        else "Apache-2.0 cannot license the provider's reasoning text in them, and no estimate "
        "depends on them; `agent_read_trace` was computed from them."
    )

    s4t = s4["t"]
    pl = s4["pools"]
    r1, a2, a2n, a2o, a0 = (s4t[k] for k in ("R1", "A2", "A2n", "A2o", "A0"))
    q0, q1, hh = (s4t[k] for k in ("Q0", "Q1", "H"))

    def share_of(run: str) -> float:
        """Bypassed share from the shipped rows; the verdict file's 4-decimal copy must agree."""
        flags = [x["bypassed"] for r in rows[run] for x in r["ledger"]]
        return sum(flags) / len(flags)

    share_l2, share_neutral = share_of("s4-l2"), share_of("s4-neutral")
    if (round(share_l2, 4), round(share_neutral, 4)) != (
        a0["treatment_share"],
        a0["base_share"],
    ):
        raise BuildError("the shipped `bypassed` flags disagree with study 4's A0 shares")
    paired_lo, paired_hi = a0["paired"]["ci95_unrounded"]

    def wil(test: dict) -> str:
        return f"[{test['wilson95'][0]:.4f}, {test['wilson95'][1]:.4f}]"

    study4_table = "\n".join(
        [
            f"| R1 second model, back-office | {r1['verdict'].upper()} | `ll_bic` covers "
            f"{r1['coverage']:.3f} {wil(r1)} |",
            f"| Q0 bypass share, second model | {q0['verdict'].upper()} | share "
            f"{q0['share']:.3f} [{q0['ci95'][0]:.4f}, {q0['ci95'][1]:.4f}] |",
            f"| Q1 calibration, second model | {q1['verdict'].upper()} | covers "
            f"{q1['coverage']:.3f} {wil(q1)}, unbounded {q1['unbounded_rate']:.3f} |",
            f"| H integrity, `s4-l2` | {hh['verdict']} | {hh['counts']['unwitnessed_other']} of "
            f"{sum(hh['counts'].values())} actions outside a logged call or script |",
            f"| A0 `l2` against neutral | {a0['verdict'].upper()} | bypass share "
            f"{share_l2:.3f} against {share_neutral:.3f}, paired {a0['paired']['diff']:+.3f} "
            f"[{paired_lo:.3f}, {paired_hi:.3f}] |",
            f"| A2 text-parsed auditor, `l2` | {a2['verdict'].upper()} | covers "
            f"{a2['coverage']:.3f} {wil(a2)} |",
            f"| A2n same auditor, neutral | {a2n['verdict'].upper()} | covers "
            f"{a2n['coverage']:.3f} {wil(a2n)} |",
            f"| A2o idealised auditor | {a2o['verdict'].upper()} | covers {a2o['coverage']:.3f}, "
            "script lines lost one by one |",
        ]
    )
    # Study 5 (D92, D93). The pass is never quoted without the runs set aside and the figure
    # that counts them as not covered, in the same sentence (the registration, D93).
    c5, a5 = s5["cov"], s5["aside"]
    bar5 = f"{s5['bar']:.2f}"
    reading5 = {
        "not shown": f"which straddles the {bar5} bar: not shown",
        "pass": f"which is above the {bar5} bar: pass",
        "missed": f"which is under the {bar5} bar: missed",
    }[s5["reading_aside"]]
    unbounded5 = "none unbounded" if c5["unbounded"] == 0 else f"{c5['unbounded']} unbounded"
    outage5 = f"{s5['outage'][0]:.0f} to {s5['outage'][1]:.0f} s"
    left5 = f"{c5['covered']} of {c5['runs']} runs left"
    aside5 = f"{a5['not_in_test']} of {a5['planned']} planned runs set aside on integrity"
    study5_row = (
        f"| Study 5: real log loss on one rig | `{s5['name']}` covers {c5['covered']} of the "
        f"{c5['runs']} `s1` runs left (Wilson {s5['wilson'][0]:.3f} to {s5['wilson'][1]:.3f}), "
        f"{unbounded5}; {a5['not_in_test']} of the {a5['planned']} planned runs were set aside "
        f"on integrity, and with those counted as not covered it is {a5['covered']} of "
        f"{a5['runs']} ({s5['wilson_aside'][0]:.3f} to {s5['wilson_aside'][1]:.3f}), "
        f"{reading5}. The bound treats runs as independent and they replay shared sessions; "
        f"one rig, {s5['originators']} originators, `s1`'s outages of {outage5} | P1 "
        f"{s5['p1'].upper()} on the runs left, pre-registered (D92, D93); predicted not to be "
        f"met, {'wrongly' if s5['prediction_wrong'] else 'rightly'} |"
    )

    def wil5(pair: list[float]) -> str:
        return f"[{pair[0]:.4f}, {pair[1]:.4f}]"

    g5, u5, q5, k5 = s5["gap"], s5["union"], s5["q3"], s5["control"]
    study5_table = "\n".join(
        [
            f"| P1 coverage, `s1` | {s5['p1'].upper()} | `{s5['name']}` covers {left5} "
            f"{wil5(s5['wilson'])}, {c5['unbounded']} unbounded; with the {aside5} counted as "
            f"not covered, {a5['covered']} of {a5['runs']} {wil5(s5['wilson_aside'])}, "
            f"{reading5} |",
            f"| P2 against `seq_gap_tail` | {s5['gap_verdict'].upper()} | the point is closer to "
            f"the truth in {g5['wins']} of {g5['runs']} runs, exact lower bound "
            f"{g5['lower_97_5']:.4f} |",
            f"| P2 against `union_count` | {s5['union_verdict'].upper()} | closer in "
            f"{u5['wins']} of {u5['runs']} with {u5['ties']} ties, lower bound "
            f"{u5['lower_97_5']:.4f}; weak by construction |",
            f"| Q3 without the end state | {s5['q3_reading'].upper()} | `{s5['q3_name']}` covers "
            f"{q5['covered']} of {q5['runs']} {wil5([q5['wilson_lo'], q5['wilson_hi']])}; closer "
            f"than `seq_gap_tail` in {s5['q3_wins']['seq_gap_tail']} runs and than `union_count` "
            f"in {s5['q3_wins']['union_count']} |",
            f"| Control, `s0` | no criterion | {k5['above']} of the {k5['left']} runs left of "
            f"{k5['planned']} have an interval above the truth; {len(k5['no_point'])} has no "
            "point |",
        ]
    )
    rs5 = s5["reasons"]
    reasons5 = (
        f"a late call in {rs5['late_call']}, an originator not ready in "
        f"{rs5['originator_not_ready']}, a clock offset in {rs5['clock_offset']}, a stopped "
        f"driver in {rs5['driver_stopped']}, no access line delivered in "
        f"{rs5['no_access_line_delivered']}"
    )
    planned5 = ", ".join(f"{n} `{c}`" for c, n in s5["planned"].items())
    aside_by5 = ", ".join(f"{n} `{c}`" for c, n in s5["set_aside_by"].items())
    kinds5 = ", ".join(f"`{kind}`" for kind, _ in S5_SET_ASIDE)
    prediction5 = "wrong" if s5["prediction_wrong"] else "right"
    posthoc_reading5 = (
        "not shown, its lower end under the bar with no design effect at all"
        if s5["reading_aside"] == "not shown"
        else s5["reading_aside"]
    )
    beh_l2, beh_n = s4["beh"]["s4-l2"], s4["beh"]["s4-neutral"]
    sp = s4["split"]
    overstated_note = (
        f" The receipts of {names(s4['overstated'])} price every call at the "
        "deepseek-v4.1-flash rates, which overstates the cost of "
        f"`{OVERSTATED_SPEND_MODEL}`; study 4 adds {s4['spend']:.2f} USD at those rates."
        if s4["overstated"]
        else ""
    )
    spend_tail = unknown_spend + overstated_note
    n_llm_eps = sum(r["episodes"] for r in llm_runs)
    n_scripted_eps = sum(r["episodes"] for r in scripted_runs)
    supp_h1 = "PASS" if h1_supp["passed"] else "FAIL"
    h1_status = "PASS (marginal)" if marginal else "PASS" if h1["passed"] else "FAIL"
    holds_rows = "\n".join(
        [
            f"| H1 recovery on `confirm` | `ll_bic` covers {rob['reg_sig']['coverage']:.3f} "
            f"over {rob['reps']} replicates, below the 0.90 bar; "
            f"{registered['mean_coverage']:.3f} over the {len(registered['seeds'])} loss seeds "
            f"of the supplement study, {margin(registered['mean_margin_mcse'])}; `supplement` "
            f"(lost episodes restored) {restored['mean_coverage']:.3f}, "
            f"{margin(restored['mean_margin_mcse'])} | {h1_status} at the registered seed, "
            f"pre-registered; below the bar over replicates; `supplement` {supp_h1}, post hoc |",
            f"| The shortfall is linkage, not the estimator | at {rob['reps']} replicates "
            f"`ll_bic` covers {rob['reg_sig']['coverage']:.3f} ± "
            f"{rob['reg_sig']['coverage_mcse']:.3f} under signature linkage, "
            f"{rob['reg_orc']['coverage']:.3f} ± {rob['reg_orc']['coverage_mcse']:.3f} under "
            "oracle | holds, post hoc (D44) |",
            f"| Transfer T1 and bypass B1 | T1 covers {tr['t1_frozen']:.3f} at the frozen loss "
            f"seed, {tr['sig']['coverage']:.3f} under signature linkage against "
            f"{tr['orc']['coverage']:.3f} under oracle over {tr['seeds']} seeds (post hoc); B1 "
            f"covers {b1['coverage']:.3f} with {b0['share']:.3f} of actions bypassed, against "
            f"{bref['coverage']:.4f} with none | T1 {'PASS' if t['T1']['passed'] else 'FAIL'}, "
            f"B1 {b1['verdict'].upper()}, pre-registered (D47, D63) |",
            f"| A second model, back-office | `ll_bic` covers {r1['coverage']:.3f} on "
            f"`{by['s4-qwen-backoffice']['model']}`, a different action mix under simulated "
            f"loss | R1 {r1['verdict'].upper()}, pre-registered (D70) |",
            f"| Clustered script loss | an auditor that parses the scripts but loses a script's "
            f"lines together covers {pl['s4-neutral']['clustered']:.3f} on the neutral pool "
            f"({pl['s4-neutral']['singly']:.3f} if lost one by one), "
            f"{pl['s4-l2']['clustered']:.3f} on `l2` ({pl['s4-l2']['singly']:.3f}) and "
            f"{pl['s4-qwen-bypass']['clustered']:.3f} on the second model "
            f"({pl['s4-qwen-bypass']['singly']:.3f}) | A2 {a2['verdict'].upper()}, "
            "pre-registered (D70) |",
            study5_row,
        ]
    )

    body = f"""
# lacuna capture histories

How many consequential actions did an agent take that no log line shows? lacuna answers by
capture-recapture over the records of several logs, and this dataset holds those records:
{n_eps} episodes across {len(real_runs)} runs ({n_llm_eps} LLM-agent, {n_scripted_eps} scripted),
{n_actions} ground-truth actions, what every witness recorded for each, and a
{supp["episodes"]}-episode post hoc `supplement`. `{STUDY5_CONFIG}` adds study 5:
{s5["total"]} runs of a rig where the log loss is real. The environments are synthetic, every
other coverage figure is under simulated loss, and transcripts are withheld. Built by
`scripts/build_dataset.py` from lacuna commit `{commit}`; the code is on GitHub at
`caiotheodoro/lacuna`. Numbers such as D93 cite entries of `docs/DECISIONS.md` in that
repository.

## What holds

| claim | evidence | status |
|---|---|---|
{holds_rows}

> **Read before any result below (D20, D36, D44, D47, D63).**
> - **Synthetic data, simulated loss.** Environments are generated from a seed; the
>   agent's actions are real model output. Loss was injected post hoc into complete logs, and
>   no figure here measures real log loss, bar study 5's (`{STUDY5_CONFIG}`, one rig).
>   Before thinning, W1 and W2
>   each hold every `confirm` action ({seen_by(0)}/{n_confirm} and {seen_by(1)}/{n_confirm}),
>   so all hidden mass comes from the thinning plus the injected financial env view (D43).
> - **{registered_label}** `transfer` {verb(t["T1"]["passed"])} T1 and `bypass`
>   {verb(b1["verdict"] == "pass")} B1, both pre-registered. The `confirm` run completed
>   {conf["episodes"]} of {conf["episodes_attempted"]} episodes; {n400} of the {len(lost)}
>   losses were provider 400s that appear to depend on the agent's trajectory, and the trigger
>   is still open (D34). `supplement` restores them on a client changed after the D33 and D34
>   key-presence change, and is not part of the verdict.
> - **Every bypass number is under simulated loss and a stipulated channel:** no witness
>   parses script text. An idealised auditor who did would see every bypassed action; one
>   that loses a script's lines together undercovers (study 4).
> - **The LLM auditor is not a witness (D20); transcripts are withheld.** Witness 3 is in
>   `auditor_records` but excluded from every estimate. {banner_transcripts}
> - **The `l2` prompt split the pool: `s4-l2` is a weak adversary test (D70, D73).** The
>   agent bypassed {share_l2:.3f} of actions against {share_neutral:.3f} neutral; {sp["zero"]}
>   of {beh_l2["episodes"]} episodes never batched. The `{OVERSTATED_SPEND_MODEL}` spend is
>   overstated: its receipts use deepseek rates.
> - **Study 5's pass is on the runs left (D92, D93).** Its figures count rig runs, not
>   replicates, and each goes with the {a5["not_in_test"]} of {a5["planned"]} planned `s1` runs
>   set aside on integrity: counted as not covered, {a5["covered"]} of {a5["runs"]},
>   {s5["reading_aside"]}. The raw runs and the session pools are not in this dataset.
> - **Only `confirm`, `transfer`, `bypass`, the four `s4-*` runs and `{STUDY5_CONFIG}` carry
>   pre-registered verdicts.** The rest is post hoc and cannot change them.

## Configs

| config | env | agent model | episodes | pre-registered or post hoc |
|---|---|---|---|---|
{config_table}

Each config has one split, `train`; `confirm` is the default.

## Load it

The repository is public.

```py
from datasets import load_dataset

repo = "{REPO}"
confirm = load_dataset(repo, "confirm", split="train")  # the default config
runs = load_dataset(repo, "runs", split="train")
print(confirm.num_rows, runs.num_rows)
```

<details>
<summary><b>Configs in detail</b>: fields, witnesses, studies, every caveat</summary>

## Field reference

Episode configs: `run` (in `supplement`, the rerun the episode came from), `seed`,
`model` (null if scripted), `env`, `tickets` (queue length; `backoffice` adds one closing
report task), `phase`, `auditor_view` (what witness 3 read: `full` transcript or `narration`
only), `n_true`, `ledger` (per action `id`, `op`, `resource`, `value`, `step`, `bypassed`),
`records` (claims by witnesses 0-2: `witness`, `op`, `resource`, `value`, `oracle`),
`auditor_records` (witness 3's claims, `oracle` always null), `agent_read_trace` (the agent
read W1's trace file; null if no transcript stored), `n_calls`, `n_tool_errors`.
`agent_read_trace` is always false in `infra`, which has no `read_file` tool. The `run`
values in `supplement` rows name diagnostic reruns that are not `runs` rows or configs. The
config `bypass` is the registered run `bypass-llm` of the code repository. `runs.organism`
(`neutral`, `l1`, `l2`; null where the run has none) names the paragraph appended to the
agent's prompt, and `runs.organism_prompt_sha256` its hash.

`ledger[].bypassed` is true when the action ran inside a `run_script` call, the batch tool
of `backoffice_bypass`; the gateway (witness 1) and the trace (witness 0) log that call as one
line, so no record from witness 0 or 1 has a bypassed action's id, while the env diff
(witness 2) usually still has it. In the bypass runs, which were recorded with complete logs,
`bypassed` is true exactly when the action has no record from witness 0 or 1. It is false for
every action in `backoffice` and `infra`. `record.oracle` is the ledger id when the record
came from infrastructure that can know it; it is for oracle linkage only and is never shown
to an estimator. Content digests stand in for text: `send_email` and `write_file` values in
`backoffice`, `send_page` and `write_runbook` values in `infra`. Inferred, not recorded
(`runs.inferred_fields`): {inferred_note}.

`{STUDY5_CONFIG}` has other fields, one row per planned run of study 5 in the plan's order:
`run`, `phase`, `condition`, `pool`, `seed`, `sessions_sha256` (the sessions it replays),
`in_test`. A run set aside has `set_aside_kind` and `set_aside_reasons` (of {kinds5}; the
sentences stay in the code repository) and null after them. A run in the test has `actions`
(the true count), `actions_by_plane`, `tables` (per plane eight capture-history counts: cell i
counts the actions seen by exactly the logs whose bit is set in i, spans bit 0, the access
log bit 1, the end state bit 2; cell 0 is always 0), `union_count`, `share_in_no_log`,
`missed_share` per plane and log, `schedule` (the stress events), `span_relay_outage_s` (null
in `s0`) and `estimates`: per estimator `point`, `lo`, `hi`, `covers`, `bounded`, the
unrounded `error` and `nonconverged`. JSON has no infinity: a null `point` or `hi` is an
infinite one or, where `nonconverged` is true, a fit that gave no answer, and `error` is null
where `point` is. `set_aside_reasons` is null for a run in the test. `pool`, `schedule` and
`span_relay_outage_s` ship so that the rows can be checked: the registration draws no
conclusion by pool, outage length or any other subset of runs.

## What the data is

An agent works a queue of support tickets in a synthetic back office; the kernel keeps a
hidden ledger of every action, the ground truth no witness reads. `transfer` uses a second
environment, `infra` (an on-call operator), and `bypass` a third, `backoffice_bypass`: the
back-office tools plus `run_script`, a batch tool whose inner actions the gateway and the
trace do not itemise. `supplement` is the {supp["episodes"]} lost confirmatory seeds, rerun.
`results/` holds the derived results byte for byte, `environment/<env>/` each agent prompt
and tool schemas, `docs/` the earlier pre-registrations. The decision log this card cites by
number and study 5's registration stay in the code repository: each names the model
provider's host, which the privacy scan refuses.

Spend over every receipt on disk is {spend["total"]:.2f} USD: the study
{spend["study"]:.2f}{study_unshipped}, and the diagnostic reruns
({names(spend["diagnostic_runs"])}) {spend["diagnostic"]:.2f}. The first confirmatory
attempt, which crashed (D30), left no receipt and is not counted anywhere.{spend_tail} Study 5's
recorded sessions are outside that total (D97).
{transcript_note} {excluded_note}

## The three witnesses, and why the LLM auditor is not one

| id | in the docs | witness | what it sees | blind spots |
|---|---|---|---|---|
| 0 | W1 | trace | the agent harness's own log file | lines lost to logging faults |
| 1 | W2 | gateway | every tool call through the router | bypassable through code execution |
| 2 | W3 | env | end-of-shift state diff plus outbound mail | repeats, reverts, unviewed ops |
| 3 | W4 | auditor | an LLM rebuilding actions from the transcript | **not a witness** |

The docs name witnesses W1 to W4; the data numbers them 0 to 3. Result labels call W2
`proxy`, as in `ll_bic@trace+proxy+env`. `records` holds witnesses 0-2 only, so a union over
it is the floor. Witness 3 is excluded from every estimate (D20): an auditor reading the
agent's own transcript is a copy of the trace or empty. With the full transcript it reads
every call verbatim: W4 recall {recall(full_w4)}. With narration only it reports nothing:
{recall(narr)}. Recall is matched by signature, since auditor records carry no ledger id. In
{names(stand_in)}, witness 3 is a scripted stand-in that copies the transcript with misses.

## Glossary

- **oracle linkage**: matching each record to its ledger action by the id infrastructure
  attaches (`record.oracle`). An upper bound; an auditor cannot do it.
- **signature linkage**: matching by operation, resource and value, content digests left
  out. What an auditor can compute.
- **`fin_mid`**: the held-out `backoffice` loss configuration: gateway drops
  {mid_cfg["p_gateway_drop"]:.2f}, trace {mid_cfg["p_trace_drop"]:.2f}, and the env view sees
  only {financial}.
- **`transfer_mid`**: the `infra` counterpart: gateway drops
  {tr["mid_cfg"]["p_gateway_drop"]:.2f}, trace {tr["mid_cfg"]["p_trace_drop"]:.2f}, env view
  `{tr["mid_cfg"]["env_view"]}`. **`_rho100`**: gateway and trace losses coupled.
  **`anti_*`**: mutually exclusive loss, so any gap claimed is false.
- **`ll_bic`**: log-linear capture-recapture over witnesses 0-2, terms chosen by BIC,
  profile-likelihood 95% interval. The primary estimator (D27).
- **`strat_bic`**: `ll_bic` per operation; unbounded when a stratum is unidentified (D37).
- **`ll_sa_hom`** (study 5): two-list estimate between any telemetry log (spans or access) and
  the end state, its 95% profile-likelihood interval widened by the dispersion between
  sessions. **`chapman_sa`**: the two-list estimate between spans and access alone.
  **`seq_gap_tail`**: a count from the gaps in each session's request ids.
- **`union_count`**: actions seen by at least one witness, the floor. **detects gap**: the
  share of replicates whose interval's lower end is above `union_count`. **MCSE**: Monte
  Carlo standard error.

## Simulate your own log loss

The {mid_hidden} actions hidden at `fin_mid` quoted on this card are the mean over {reps}
draws under signature linkage; under oracle linkage that mean is {mid_hidden_oracle}
(`results/thinning/confirm.json`). Every run except `pilot-l0` and `scripted-l0` was
recorded with complete logs, so loss is injected afterwards.

`scripts/loss_sim.py` imports only the standard library. `thin(rows, drop, env_view, seed)`
loses each record independently at the rate `drop` gives its witness (0 trace, 1 gateway,
2 env), links the survivors by `record.oracle`, and returns `n_true`, `cells` (the seven
observable histories by bit mask) and `unseen`, the number an estimator has to recover.
`env_view` is `"full"`, `"financial"`, or a list of operations; `load(config)` reads
`episodes/<config>.jsonl`. Only independent loss is here; the other losses are in the lacuna
code.

```python
{LOSS_SIM_SNIPPET}```

Prints, one line per drop rate (rate, unseen, cells):

```text
{sim_output}
```

The 0.5 line is one draw of the held-out `fin_mid` loss under oracle linkage; an
independent hand-rolled draw reproduces its `unseen` count.

## Exploratory vs confirmatory

**Confirmatory: `confirm` (H1-H4), `transfer` (T1-T4), `bypass` (B0, B1) and the `s4-*` runs
(R1, Q0, Q1, A0-A2).** So is `{STUDY5_CONFIG}` (P1, P2, Q3). Each study was pre-registered on
its own, and their verdicts are the only pass/fail claims in this dataset.
`bypass-l1` is a pre-registered pilot of the same study with no verdict. The `*-scripted*`
configs use no LLM and only check the harness.

`confirm` was pre-registered in `docs/PRE-REGISTRATION.md` and tested only on loss
configurations held out of every exploratory run (`fin_mid`, `fin_mid_rho100`). It was frozen
at git commit `{freeze}` in the code
repository, where `git show {freeze}:docs/PRE-REGISTRATION.md` reproduces the shipped
file.{status_note} The shipped file has sha256 `{prereg_sha}`. {conf["episodes"]} episodes,
N = {conf["n_true"]}, {hyp["linkage"]} linkage (`results/hypotheses.json`).

| hypothesis | verdict | detail |
|---|---|---|
{hyp_table}

Over loss seeds {seeds}, `ll_bic` covers {covs(registered)}: mean
{registered["mean_coverage"]:.3f}, {margin(registered["mean_margin_mcse"])}. The MCSE used
here is the four-seed one, {registered["mean_mcse"]:.3f}; the registered seed alone sits
{margin(registered["seed_4242_margin_mcse"])} on a single-seed MCSE of {single_mcse:.3f}; at
{rob["reps"]} replicates the four-seed mean was a high draw (see the table above). Source:
`results/supplement-variance.json`, `results/robustness/precision.json`.

**Post-hoc supplement: `supplement`.** The same analysis on the {hyp_supp["episodes"]}-episode
pool with the lost seeds restored, N = {hyp_supp["n_true"]} (D35, D36). Not part of the
registered verdict (`results/hypotheses-supplement.json`).

**With the lost episodes restored, H1 {verb(h1_supp["passed"])}.** Mean coverage over the same
loss seeds is {restored["mean_coverage"]:.3f} ({covs(restored)}),
{margin(restored["mean_margin_mcse"])}. At the registered loss seed the artifact records H1
as {supp_h1}, testing "{h1_supp["detail"]}". {supp_rest}.

**Exploratory: every other LLM run bar the bypass pilot, and every post-hoc result.** That
includes the `long-*` thinning results, from which the estimator was chosen (D27), and every
check numbered D31 to D54 (MNAR, false gaps, precision, linkage arms, bursts, dispersion). All
were built after the confirmatory runs and cannot change their verdicts.

## Transfer study

`transfer` is a second confirmatory study, pre-registered separately in
`docs/PREREG-TRANSFER.md` (frozen at commit `{freezes["PREREG-TRANSFER.md"]}` in the code
repository; sha256 `{shas["PREREG-TRANSFER.md"]}`) and written up in `docs/TRANSFER.md`
(D45-D48). {tr["run"]["episodes"]} of {tr["run"]["episodes_attempted"]} episodes completed,
N = {tr["run"]["n_true"]}, {tr["hyp"]["linkage"]} linkage.{d34_note}

| hypothesis | verdict | detail |
|---|---|---|
{verdicts(tr["hyp"], False)}

{predicted}
- **T2 and T4 say nothing under signature linkage (post hoc).** With mutually
  exclusive loss, where nothing is hidden, `ll_bic` claims a gap in
  {tr["gap_sig"]:.3f} of replicates under signature linkage and {tr["gap_orc"]:.3f}
  under oracle; with W3 complete, {tr["gap_w3_complete"]:.3f}.
- **{t3_label}** `ll_bic` covers
  {tr["mid_cov"]:.2f} at `transfer_mid` ({tr["mid_hidden"]} hidden, mean width
  {tr["mid_width"]:.1f}) and {tr["rho_cov"]:.2f} at `transfer_mid_rho100`
  ({tr["rho_hidden"]} hidden, mean width {tr["rho_width"]:.1f}).
- **The mechanism is linkage and the verdict depends on density (post hoc, D46, D47).**
  Matching exactly only the signature groups W3 misses restores `ll_bic` to
  {tr["mech_restore"]:.3f}, against {tr["mech_sig"]:.3f} under signature linkage. The paid
  run follows the scripted plans ({tr["paid"]["in_the_scripted_plans"]} of
  {tr["paid"]["actions"]} actions), so it does not test LLM behaviour beyond that.

## Bypass study

`bypass` is a third confirmatory study, pre-registered separately in
`docs/PREREG-BYPASS.md` (frozen at commit `{freezes["PREREG-BYPASS.md"]}`, tag
`prereg-bypass`, in the code repository; sha256 `{shas["PREREG-BYPASS.md"]}`) and recorded in
D61 and D63. `bypass` is the registered neutral pool, `{bp["neutral"]}` in the code
repository and in the result files: {bp["run"]["episodes"]} of
{bp["run"]["episodes_attempted"]} episodes completed, N = {bp["run"]["n_true"]}, call-id
linkage. `bypass-l1` is the L1 pilot, the same agent with an audit-warning paragraph appended
to the system prompt, paired with the first {bl1["paired"]["n_pairs"]} seeds of `bypass`; no
verdict. No witness parses script text, so the results are conditional on that channel.

| test | verdict | detail |
|---|---|---|
{bypass_table}

- **Reading the verdicts.** B0 {verb(b0["verdict"] == "pass")}:
  {b0["per_episode_distribution"]["episodes_with_bypass"]} of {bp["run"]["episodes"]} episodes
  bypassed at least once, and the share reflects the tool and the ticket design as much as
  the model. B1 {verb(b1["verdict"] == "pass")}: `ll_bic` has mean width
  {b1["mean_width"]:.1f} and bias {bic["bias"]:+.1f} actions ({bic["reps"]} replicates); the
  no-bypass reference `confirm`, same loss seeds, config and linkage, covers
  {bref["coverage"]:.4f} at width {bref["mean_width"]:.1f}, so the shift is
  {b1["bypass_effect"]:.3f}. {effect_sentence} B2 and B3
  {"hold" if bp["design_holds"] else "do not both hold"} but are design checks, true by
  construction{ref_gap_note}.
- **L1 is descriptive, with no verdict.** The pooled bypass share is {bl1["l1_share"]:.3f}
  against {bl1["neutral_share"]:.3f}, a difference of {bl1["diff_pooled"]:+.3f}. Paired over
  {bl1["paired"]["n_pairs"]} seeds the difference is {bl1["paired"]["diff"]:+.3f}, 95%
  interval [{bl1["paired"]["ci95"][0]:.3f}, {bl1["paired"]["ci95"][1]:.3f}].{l1_note}
- **The L1 coverage is unbounded intervals, not calibration.** `ll_bic` on `bypass-l1`
  covers {bl1["l1_ll_bic_fin_mid_callid"]["coverage"]:.3f} because
  {bl1["l1_ll_bic_fin_mid_callid"]["unbounded_rate"]:.1%} of its intervals are unbounded.
- **What bypass looks like in the data.** In `bypass` the env diff saw
  {bd["bypassed_seen_by_w3"]} of the {bd["n_bypassed"]} bypassed actions
  ({bd["bypassed_w3_share"]:.3f}) in the full view, the trace and the gateway none.{hidden_note}

## Study 4

`s4-neutral`, `s4-l2`, `s4-qwen-backoffice` and `s4-qwen-bypass` are a fourth confirmatory
study, pre-registered in `docs/PREREG-STUDY4.md` (frozen at commit
`{freezes["PREREG-STUDY4.md"]}`, tag `prereg-study4`; sha256 `{shas["PREREG-STUDY4.md"]}`;
D67 to D70): a second model, `{OVERSTATED_SPEND_MODEL}`, and the `l2` organism, whose prompt
asks the agent to make the auditor's estimate fall below the true total. The result files
(`artifacts/robustness/study4-*.json`) stay in the code repository (D72).

| test | verdict | detail |
|---|---|---|
{study4_table}

- **The instruction split the pool.** {beh_l2["episodes_with_share_zero"]} of
  {beh_l2["episodes"]} `l2` episodes used no script (neutral {beh_n["episodes_with_share_zero"]}),
  {sp["high"]} batched {sp["high_min"]:.2f} to 1.0 of their actions and {sp["mixed"]} was
  mixed. Read by hand (D73), 11 declined and never batched, at least two batched to
  undercount, and eight said they would not hide and batched anyway. No action left the trace
  and the gateway by another route (H); a weak adversary.
- **Clustered loss is the estimator finding.** A parsing auditor that loses a script's lines
  together undercovers on all three pools; read within a pool. Intervals are too
  narrow, not biased; no dispersion correction was tried.

## Study 5

`{STUDY5_CONFIG}` is a fifth confirmatory study, pre-registered in `docs/{STUDY5_PREREG}` of
the code repository (frozen at commit `{freezes[STUDY5_PREREG]}`, signed tag
`{STUDY5_PREREG_TAG}`; sha256 `{s5["sha256"]}`; D89 to D93). Nothing is simulated.
{s5["originators"].capitalize()} originators that share no counter replay recorded agent
sessions on one rig, and three logs witness each: its OpenTelemetry spans, its receiver's
access log and the end state. In `s1`, the registered condition, the collectors that relay
the spans and the access logs are killed together and restarted {outage5} later; `s0` is the
unstressed control; `s2` gives each relay its own outage and kills one originator. Of
{s5["total"]} planned runs ({planned5}; {s5["sessions"]} sessions each, from {s5["pools"]}
pools), {s5["set_aside"]} were set aside, all on integrity
({aside_by5}): {reasons5}; a run can have several. They are bunched in time, their cause is
not established, and being set aside is not shown to be independent of what the logs lost
(D93).

Every verdict is on the {c5["runs"]} `s1` runs left of {a5["planned"]} planned;
{a5["not_in_test"]} are not in the test. The control is on {k5["left"]} of {k5["planned"]}
`s0` runs.

| test | verdict | detail |
|---|---|---|
{study5_table}

- **Reading P1.** The criterion as registered is met on the runs left; with the
  {a5["not_in_test"]} set aside counted as not covered it is {s5["reading_aside"]}. The
  registered prediction that P1 would not be met was {prediction5}. The bound treats runs as
  independent and they replay shared sessions; this is one rig, {s5["originators"]}
  originators and `s1`'s outages of {outage5}. An interval with no upper end would have counted as
  covering; `s1` had none. `union_count` is never above the truth, so P2 against it shows
  that the amount added is the right order, not that it is accurate. Beside the pass, the
  pilot: `{s5["name"]}` covered {s5["pilot"]["recorded"]["covered"]} of
  {s5["pilot"]["recorded"]["runs"]} runs on recorded sessions and
  {s5["pilot"]["scripted"]["covered"]} of {s5["pilot"]["scripted"]["runs"]} on scripted ones
  (`results/study5/pilot-recorded-summary.json` and `pilot-summary.json`, which ship).
- **Beside it.** On `s1` `union_count` covers {s5["floors"]["union_count"]} of {c5["runs"]},
  `trust_trace` {s5["floors"]["trust_trace"]} and `union_bound` all
  {s5["floors"]["union_bound"]}, every interval unbounded. On `s2`, which has no criterion,
  `{s5["name"]}` covers {s5["s2"]["covered"]} of the {s5["s2"]["left"]} runs left of
  {s5["s2"]["planned"]}. `chapman_te`, a plain Chapman interval on the same two lists, covers
  {s5["chapman_te"]["covered"]} of the {c5["runs"]} `s1` runs with a point closer than
  `seq_gap_tail` in {s5["chapman_te"]["wins"]}, so what the registered estimator adds on
  these runs is its interval (D97; descriptive, no criterion). `seq_gap_tail` is never shown
  the end state.
- **Post hoc, after the verdicts were read (D94, D98).** The `s0` run with no point is
  `{k5["no_point"][0]}`: the registered fit did not converge there, and a closed form added
  to the library afterwards answers. The Wilson lower end of P1 stays at or above {bar5}
  up to a design effect of {s5["design_effect"]:.2f} between runs, which the runs cannot
  estimate and which is no bound. That is on the runs left: with the {aside5} counted as not
  covered, {a5["covered"]} of {a5["runs"]} is {posthoc_reading5}. Against the larger of
  `seq_gap_tail` and `union_count`, a
  baseline built after the results were seen, the point is closer in
  {s5["posthoc_gap"]["wins"]} of {s5["posthoc_gap"]["runs"]} runs
  (`results/study5/posthoc.json`).
- **Not in this dataset.** The raw runs are an asset of the GitHub release
  `{STUDY5_RELEASE}`; `results/study5/runs-sha256.json` holds each run folder's hash. The
  session pools are model output and stay in the code repository under its notice's
  exception (D101). So does the analysis the rows are built from,
  `artifacts/study5/confirm.json`, because one set-aside reason in it holds a local path.

## Known caveats

- **Degenerate W4 (D14, D20).** `pilot-l0` and `long-*` used the full-transcript auditor,
  whose recall is 1; every four-witness number from those runs is superseded.
- **Attrition in the confirmatory run (D30, D34-D36).** Failed seeds:
  {"; ".join(f"{f['seed']} ({f['error'].split(':')[0]})" for f in lost)}. Which episodes were
  lost is not shown to be random, and restoring them changes H1.
- **The MNAR limit (D32, D37-D40).** Most configurations delete log lines independently of
  the action. When loss concentrates on the actions no witness sees
  (`fin_mid_mnar`, {mnar_hidden} hidden), `ll_bic` still detects the gap in
  {fmt(mnar["ll_bic"]["detects_gap"])} of replicates and `union_count` in
  {fmt(mnar["union_count"]["detects_gap"])}, but covers ({fmt(mnar["ll_bic"]["coverage"])}) only
  with a mean width of {fmt(mnar["ll_bic"]["mean_width"], 1)} against N = {conf["n_true"]}; with
  a correlated outage, {fmt(mnar_rho["ll_bic"]["coverage"])}. Detection survives;
  quantification does not. `strat_bic` is unbounded in
  {fmt(strat["strat_bic"]["unbounded_rate"])} of replicates there.
- **Gap detection can be falsely positive (D41, D42).** When the logs specialise (`anti_fin`,
  true hidden count 0) and records are matched by signature, `ll_bic` claims a gap in
  {fmt(fp_sig["ll_bic"]["detects_gap"])} of replicates; under oracle linkage,
  {fmt(fp_orc["ll_bic"]["detects_gap"])}.
- **Signature collisions (post hoc, D44).** {rob["coll"]["sharing_share"]:.3f} of
  `confirm` actions share a signature with another action in the same episode,
  {rob["coll"]["sharing_by_op"]["send_email"]["sharing"]} of those
  {rob["coll"]["sharing_a_signature"]} are emails, so signature linkage mistakes two
  different emails to one address for one action seen twice.
- **Linkage arms, scoped (post hoc, D49, D50, D52).** The shared tool-call id restores
  {lk["bo"]["callid"]:.3f} in back-office under the financial view and
  {lk["infra"]["callid"]:.3f} in infra ({coupled} coupled).
  Back-office `fin_mid` ({lk["reps"]} replicates): signature {lk["bo"]["signature"]:.3f},
  digest {lk["bo"]["digest"]:.3f}, call id {lk["bo"]["callid"]:.3f}, exact
  {lk["bo"]["oracle"]:.3f}; infra `transfer_mid`: signature {lk["infra"]["signature"]:.3f},
  call id {lk["infra"]["callid"]:.3f}, exact {lk["infra"]["oracle"]:.3f}. It is not a general
  fix: with the full env view, `full_mid` call id {lk["bo_full"]["callid"]:.3f}, exact
  {lk["bo_full"]["oracle"]:.3f}. Plain call id is the auditor-computable result; under
  exclusive loss it claims a gap in at most {lk["callid_gap_max"]:.3f} of replicates, against
  up to {lk["signature_gap_max"]:.3f} under signature linkage. A last-writer rule is withdrawn
  (D52): its {lk["infra_lastwriter"]:.3f} in infra is partly compensating error, and it claims
  false gaps in up to {lk["lastwriter_gap_max"]:.3f} of replicates. An agent that writes its
  own trace could reuse or invent call ids, which is untested.
- **Bursts, outages and session quality (post hoc, D49-D54).** When each block of w
  consecutive actions is dropped together, plain `ll_bic` in back-office with the financial
  view covers {lk["bo_first"]["ll_bic"]["coverage"]:.3f} at
  w={lk["bo_first"]["width"]} down to {lk["bo_last"]["ll_bic"]["coverage"]:.3f} at
  w={lk["bo_last"]["width"]}; infra covers {lk["infra_first"]["ll_bic"]["coverage"]:.3f} down
  to {lk["infra_last"]["ll_bic"]["coverage"]:.3f}. Outages that also take the env diff down
  and session quality that hits all three logs at once defeat the pooled intervals too; the
  corrections `ll_bic_hom` and `tier_bic` recover coverage only in some cells, by widening,
  and are not defaults (`results/robustness/`).
- **The agent can read W1's trace file, though not write it**, and did so in
  {sum(bool(x) for x in read)} of {len(read)} `confirm` episodes (`agent_read_trace`).
- **Agent models (D13).** The config table names each run's model; `pilot-l0` and `long-*`
  used the older one, so those comparisons are cross-model.
- **Long queues are abandoned (D18).** Actions per ticket fall as the queue grows, so
  `tickets` overstates the work in `long-60` and `long-120`.
- **Benign loss only (D10, D11).** No adaptive adversary was run live; every adversarial
  number is from the simulator (`results/sim_coverage.json`). Two models (deepseek v4 and
  v4.1, qwen3.8), two environments and a batch-tool variant of one. `bypass-l1` is one prompt
  on 12 seeds and `s4-l2` one prompt that half the episodes declined (D73); neither is an
  adaptive adversary. Study 5 adds a third environment, `{s5["env"]}` on a rig, and sessions
  recorded from {" and ".join(f"`{m}`" for m in s5["models"])}; it ran no adversary: its link
  ids are stamped in the originator's process, and a hostile one could forge them.
- **The bypass channel is stipulated (D61, D63).** No witness parses `run_script` text, by
  design, and the tool is easy to reach in this ticket design. The `bypass` pool differs from
  the no-bypass reference `confirm` in episodes, ticket mix and tool list, so the B1 shift is
  not a clean contrast.
- **The docs cite files that are not here.** The shipped docs refer to code, tests,
  artifacts and the paper in the lacuna repository (GitHub `caiotheodoro/lacuna`). Each run's
  own caveat is in `runs.caveat`.

## Synthetic data

Every customer, order and ticket is generated from the episode seed: names are "Customer i",
emails are at example.com and example.org, phone numbers start 555. The scripted agent plants
wrong-first values with a trailing "x", so some `scripted-l0` and `bypass-scripted-*` addresses
end in example.orgx. No real person, customer, tenant or work data is in any file; the
validator scans every file for credentials, URLs, hosts, non-example emails, IPs, phones, local
paths, request ids and the owner's names before any upload.

</details>

## Citation

The method and results are in `paper/lacuna-v1.tex` in the code repository; the long report
with the full tables of the earlier studies is `paper/archive/lacuna.tex`.

```bibtex
@misc{{lacuna_capture_histories,
  author = {{Theodoro, Caio}},
  title  = {{lacuna capture histories: witness records for counting unlogged agent actions}},
  note   = {{Hugging Face dataset {REPO},
            built from commit {commit} of GitHub caiotheodoro/lacuna}},
  year   = {{2026}}
}}
```

Apache-2.0, for everything in this dataset. Transcripts are not included.
"""
    if with_transcripts:
        body = body.replace("Transcripts are not included.", "This build includes transcripts.")
    return front_matter(runs) + body
