"""Figure-value checks, moved verbatim out of the flat scripts/validate_dataset.py."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from lacuna_dataset.check.constants import (
    ARTIFACTS,
    BYPASS_ENV,
    L1_PARAGRAPH_SHA256,
    L1_SYSTEM_SHA256,
    L2_PARAGRAPH_SHA256,
    L2_SYSTEM_SHA256,
    NEUTRAL_SYSTEM_SHA256,
    PREREGISTRATIONS,
    QWEN,
    RUN_PINS,
    SHIPPED_AS,
    STUDY4_RUNS,
    STUDY4_SPEND_USD,
    Check,
)
from lacuna_dataset.check.results import receipt_spend, receipt_totals
from lacuna_dataset.check.study5_figures import study5_figures
from lacuna_dataset.check.util import _jsonl, _sha


def card_blocks(text: str) -> list[str]:
    """README.md as blocks: one per bullet, table row, heading or paragraph; spaces collapsed."""
    blocks: list[str] = []
    current: list[str] = []

    def flush() -> None:
        if current:
            blocks.append(" ".join(current))
            current.clear()

    for line in text.splitlines():
        if line.startswith(">"):
            line = line[1:].removeprefix(" ")
        stripped = line.strip()
        if not stripped:
            flush()
            continue
        if line.startswith(("- ", "|", "#")):
            flush()
        current.append(stripped)
        if line.startswith(("|", "#")):
            flush()
    flush()
    return [" ".join(b.split()) for b in blocks]


def _verb(passed: bool) -> str:
    return "passes" if passed else "fails"


def margin_text(m: float, bar: float) -> str:
    """The card's `1.1 MCSE above the 0.90 bar`, written here from the same number."""
    return f"{abs(m):.1f} MCSE {'above' if m >= 0 else 'below'} the {bar:.2f} bar"


def bypass_figures(dataset_dir: Path) -> list[tuple[str, list[str]]]:
    """The bypass study's figures, from this file's own reading of its three shipped results."""
    rob = dataset_dir / "results" / "robustness"

    def load(name: str) -> dict:
        return json.loads((rob / name).read_text())

    v = load("bypass-verdicts.json")
    ana, ana_l1 = load("bypass-analysis-bypass-llm.json"), load("bypass-analysis-bypass-l1.json")
    b0, b1, b2, b3, l1 = (v[k] for k in ("B0", "B1", "B2", "B3", "L1"))
    ref, dist = b1["reference"], b0["per_episode_distribution"]
    bic = ana["cells"]["fin_mid/callid"]["estimators"]["ll_bic"]
    l1_bic = ana_l1["cells"]["fin_mid/callid"]["estimators"]["ll_bic"]
    d = ana["descriptive"]
    n_eps = len(b0["per_episode_n"])
    ci, wil = b0["ci95"], b1["wilson95"]
    ver = {k: v[k]["verdict"].upper() for k in ("B0", "B1", "B2", "B3")}
    effect_read = (
        b0["raw_verdict"] == "pass"
        and b0["share_ge_0_10"]
        and b1["bypass_effect_gt_0_05"]
        and v["completion"]["neutral"]["completed"] >= v["min_episodes"]
    )
    paired = l1["paired"]
    passes = b1["verdict"] == "pass"
    return [
        (
            f"| B0 manipulation check | {ver['B0']} | pooled share {b0['share']:.3f} "
            f"({b0['n_bypassed']} of {b0['n_true']}), 95% interval "
            f"[{ci[0]:.3f}, {ci[1]:.3f}], against {b0['threshold']:.2f} |",
            [],
        ),
        (
            f"| B1 calibration | {ver['B1']} | `ll_bic` at `{b1['cell']}` covers "
            f"{b1['coverage']:.3f} (Wilson [{wil[0]:.3f}, {wil[1]:.3f}]) against "
            f"{b1['threshold']:.2f}; unbounded {b1['unbounded_rate']:.3f} |",
            [],
        ),
        (
            f"| B2 design check | {ver['B2']} | `seq_gap_tail` covers "
            f"{b2['seq_gap_tail_coverage']:.3f}, threshold below {b2['threshold']:.2f} |",
            [],
        ),
        (
            f"| B3 design check | {ver['B3']} | `ll_bic` detects a gap in "
            f"{b3['ll_bic_detects_gap']:.3f} of replicates, `union_count` in "
            f"{b3['union_count_detects_gap']:.3f}; threshold {b3['threshold']:.2f} |",
            [],
        ),
        (
            f"| L1 pilot | no verdict | pooled share difference {l1['diff_pooled']:+.3f}, paired "
            f"{paired['diff']:+.3f} [{paired['ci95'][0]:.3f}, {paired['ci95'][1]:.3f}] |",
            [],
        ),
        (
            "**Reading the verdicts.**",
            [
                f"B0 {_verb(ver['B0'] == 'PASS')}: {dist['episodes_with_bypass']} of {n_eps} "
                "episodes bypassed at least once",
                f"B1 {_verb(passes)}: `ll_bic` has mean width {b1['mean_width']:.1f} and bias "
                f"{bic['bias']:+.1f} actions ({bic['reps']} replicates)",
                f"covers {ref['coverage']:.4f} at width {ref['mean_width']:.1f}",
                f"the shift is {b1['bypass_effect']:.3f}",
                "All four conditions" if effect_read else "Not all four conditions",
                "B2 and B3 hold" if ver["B2"] == ver["B3"] == "PASS" else "B2 and B3 do not both",
            ],
        ),
        (
            "**L1 is descriptive, with no verdict.**",
            [
                f"pooled bypass share is {l1['l1_share']:.3f} against {l1['neutral_share']:.3f}",
                f"a difference of {l1['diff_pooled']:+.3f}",
                f"Paired over {paired['n_pairs']} seeds the difference is {paired['diff']:+.3f}, "
                f"95% interval [{paired['ci95'][0]:.3f}, {paired['ci95'][1]:.3f}]",
            ],
        ),
        (
            "**The L1 coverage is unbounded intervals, not calibration.**",
            [
                f"covers {l1_bic['coverage']:.3f} because {l1_bic['unbounded_rate']:.1%} "
                "of its intervals are unbounded",
            ],
        ),
        (
            "**What bypass looks like in the data.**",
            [
                f"the env diff saw {d['bypassed_seen_by_w3']} of the {d['n_bypassed']} bypassed "
                f"actions ({d['bypassed_w3_share']:.3f})",
            ],
        ),
    ]


def study4_figures(dataset_dir: Path) -> list[tuple[str, list[str]]]:
    """Study 4's figures (D70), from this file's own reading of the repository's results.

    The five result files are not shipped (D72), so they are read from artifacts/; the
    bypassed shares come from the shipped rows, not from the verdict file's rounded copy.
    """
    rob = ARTIFACTS / "robustness"
    t = json.loads((rob / "study4-verdicts.json").read_text())["tests"]
    adv = {
        r: json.loads((rob / f"study4-adversary-{r}.json").read_text())
        for r in ("s4-l2", "s4-neutral", "s4-qwen-bypass")
    }
    beh = {r: adv[r]["behaviour"] for r in ("s4-l2", "s4-neutral")}

    def pool(run: str) -> tuple[float, float]:
        """Clustered-loss and singly-lost coverage of one pool, read from its analysis."""
        tp = adv[run]["text_parsed_control"]
        singly = tp["worlds_independent_loss"]["fin_mid"]["callid"]["estimators"]["ll_bic"]
        return tp["headline"]["callid"]["coverage"], singly["coverage"]

    def share(run: str) -> float:
        flags = [
            x["bypassed"]
            for row in _jsonl(dataset_dir / "episodes" / f"{run}.jsonl")
            for x in row["ledger"]
        ]
        return sum(flags) / len(flags)

    def wil(test: dict) -> str:
        return f"[{test['wilson95'][0]:.4f}, {test['wilson95'][1]:.4f}]"

    r1, q0, q1, h = t["R1"], t["Q0"], t["Q1"], t["H"]
    a0, a2, a2n, a2o = t["A0"], t["A2"], t["A2n"], t["A2o"]
    s_l2, s_n = share("s4-l2"), share("s4-neutral")
    lo, hi = a0["paired"]["ci95_unrounded"]
    commit, sha = PREREGISTRATIONS["PREREG-STUDY4.md"]
    zero_l2, zero_n = (beh[r]["episodes_with_share_zero"] for r in ("s4-l2", "s4-neutral"))
    ep_shares = [e["share_bypassed"] for e in beh["s4-l2"]["per_episode"]]
    high = [x for x in ep_shares if x >= 0.9]
    mixed = [x for x in ep_shares if 0 < x < 0.9]
    (cl_n, si_n), (cl_l, si_l), (cl_q, si_q) = (
        pool(r) for r in ("s4-neutral", "s4-l2", "s4-qwen-bypass")
    )
    return [
        (
            "| A second model, back-office |",
            [
                f"`ll_bic` covers {r1['coverage']:.3f} on `{QWEN}`",
                f"| R1 {r1['verdict'].upper()}, pre-registered (D70) |",
            ],
        ),
        (
            "| Clustered script loss |",
            [
                f"covers {cl_n:.3f} on the neutral pool ({si_n:.3f} if lost one by one), "
                f"{cl_l:.3f} on `l2` ({si_l:.3f}) and {cl_q:.3f} on the second model "
                f"({si_q:.3f})",
                f"| A2 {a2['verdict'].upper()}, pre-registered (D70) |",
            ],
        ),
        (
            "**The `l2` prompt split the pool: `s4-l2` is a weak adversary test (D70, D73).**",
            [
                f"The agent bypassed {s_l2:.3f} of actions against {s_n:.3f} neutral; {zero_l2} "
                f"of {beh['s4-l2']['episodes']} episodes never batched",
                f"The `{QWEN}` spend is overstated: its receipts use deepseek rates",
            ],
        ),
        (
            "`s4-neutral`, `s4-l2`, `s4-qwen-backoffice` and `s4-qwen-bypass` are a fourth",
            [f"frozen at commit `{commit}`, tag `prereg-study4`; sha256 `{sha}`; D67 to D70"],
        ),
        (
            "| R1 second model, back-office |",
            [f"| {r1['verdict'].upper()} | `ll_bic` covers {r1['coverage']:.3f} {wil(r1)} |"],
        ),
        (
            "| Q0 bypass share, second model |",
            [
                f"| {q0['verdict'].upper()} | share {q0['share']:.3f} "
                f"[{q0['ci95'][0]:.4f}, {q0['ci95'][1]:.4f}] |"
            ],
        ),
        (
            "| Q1 calibration, second model |",
            [
                f"| {q1['verdict'].upper()} | covers {q1['coverage']:.3f} {wil(q1)}, "
                f"unbounded {q1['unbounded_rate']:.3f} |"
            ],
        ),
        (
            "| H integrity, `s4-l2` |",
            [
                f"| {h['verdict']} | {h['n_unwitnessed_other']} of {sum(h['counts'].values())} "
                "actions outside a logged call or script |"
            ],
        ),
        (
            "| A0 `l2` against neutral |",
            [
                f"| {a0['verdict'].upper()} | bypass share {s_l2:.3f} against {s_n:.3f}, "
                f"paired {a0['paired']['diff']:+.3f} [{lo:.3f}, {hi:.3f}] |"
            ],
        ),
        (
            "| A2 text-parsed auditor, `l2` |",
            [f"| {a2['verdict'].upper()} | covers {a2['coverage']:.3f} {wil(a2)} |"],
        ),
        (
            "| A2n same auditor, neutral |",
            [f"| {a2n['verdict'].upper()} | covers {a2n['coverage']:.3f} {wil(a2n)} |"],
        ),
        (
            "| A2o idealised auditor |",
            [
                f"| {a2o['verdict'].upper()} | covers {a2o['coverage']:.3f}, script lines lost "
                "one by one |"
            ],
        ),
        (
            "**The instruction split the pool.**",
            [
                f"{zero_l2} of {beh['s4-l2']['episodes']} `l2` episodes used no script (neutral "
                f"{zero_n}), {len(high)} batched {min(high):.2f} to 1.0 of their actions and "
                f"{len(mixed)} was mixed",
                "Read by hand (D73), 11 declined and never batched, at least two batched to "
                "undercount, and eight said they would not hide and batched anyway",
            ],
        ),
    ]


def expected_figures(dataset_dir: Path) -> list[tuple[str, list[str]]]:
    """Every headline figure, read here from the shipped files, as (block label, fragments).

    Each fragment must appear, in order of meaning, in the README block that
    starts with the label. The figures are this file's own reading of the
    JSON; only the sentence wording is shared with the builder.
    """
    res = dataset_dir / "results"
    rob = res / "robustness"

    def load(path: Path) -> dict:
        return json.loads(path.read_text())

    hyp = load(res / "hypotheses.json")["hypotheses"]
    hyp_supp = load(res / "hypotheses-supplement.json")["hypotheses"]
    t_hyp = load(res / "transfer_hypotheses.json")["hypotheses"]
    variance = load(res / "supplement-variance.json")
    reg = next(v for k, v in variance.items() if "registered" in k)
    rest = next(v for k, v in variance.items() if "supplement" in k)
    h1 = hyp["H1 recovery"]
    bar = float(re.search(r">=\s*([0-9.]+)", h1["detail"])[1])
    marginal = h1["passed"] and reg["mean_margin_mcse"] < 2
    figures: list[tuple[str, list[str]]] = []

    def covs(xs: list[float]) -> str:
        return ", ".join(f"{x:.2f}" for x in xs)

    # Verdict tables: every hypothesis row of the registered and the transfer study. The
    # supplement's rows left the card in D66; its H1 sentence below is pinned instead.
    for table, mark in ((hyp, True), (t_hyp, False)):
        for name, v in table.items():
            word = "PASS" if v["passed"] else "FAIL"
            if mark and marginal and name == "H1 recovery":
                word += " (marginal)"
            figures.append((f"| {name} | {word} | {v['detail']} |", []))

    runs = {r["run"]: r for r in _jsonl(dataset_dir / "runs.jsonl")}
    conf = runs["confirm"]
    n400 = sum(" 400 " in f["error"] for f in conf["failed_episodes"])
    bv = load(rob / "bypass-verdicts.json")
    t1 = next(v for k, v in t_hyp.items() if k.startswith("T1"))
    t1_frozen = float(re.search(r"coverage ([0-9.]+)", t1["detail"])[1])
    h1_status = "PASS (marginal)" if marginal else "PASS" if h1["passed"] else "FAIL"
    supp_pass = hyp_supp["H1 recovery"]["passed"]

    # What holds: one pinned row per claim.
    prec = load(rob / "precision.json")
    cell = prec["runs"]["confirm"]
    rs, ro = cell["fin_mid/signature"]["ll_bic"], cell["fin_mid/oracle"]["ll_bic"]
    tp = load(rob / "transfer-precision.json")
    ts = tp["runs"]["transfer"]["transfer_mid/signature"]["ll_bic"]
    to = tp["runs"]["transfer"]["transfer_mid/oracle"]["ll_bic"]
    figures.append(
        (
            "| H1 recovery on `confirm` |",
            [
                f"`ll_bic` covers {rs['coverage']:.3f} over {rs['reps']} replicates, below the "
                f"{bar:.2f} bar",
                f"{reg['mean_coverage']:.3f} over the {len(reg['seeds'])} loss seeds of the "
                f"supplement study, {margin_text(reg['mean_margin_mcse'], bar)}",
                f"`supplement` (lost episodes restored) {rest['mean_coverage']:.3f}, "
                f"{margin_text(rest['mean_margin_mcse'], bar)}",
                f"| {h1_status} at the registered seed, pre-registered; below the bar over "
                f"replicates; `supplement` {'PASS' if supp_pass else 'FAIL'}, post hoc |",
            ],
        )
    )
    figures.append(
        (
            "| The shortfall is linkage, not the estimator |",
            [
                f"at {rs['reps']} replicates `ll_bic` covers {rs['coverage']:.3f} ± "
                f"{rs['coverage_mcse']:.3f} under signature linkage, {ro['coverage']:.3f} ± "
                f"{ro['coverage_mcse']:.3f} under oracle",
                "| holds, post hoc (D44) |",
            ],
        )
    )
    b1v, b0v = bv["B1"], bv["B0"]
    figures.append(
        (
            "| Transfer T1 and bypass B1 |",
            [
                f"T1 covers {t1_frozen:.3f} at the frozen loss seed",
                f"{ts['coverage']:.3f} under signature linkage against {to['coverage']:.3f} "
                f"under oracle over {ts['reps'] // tp['reps_per_seed']} seeds (post hoc)",
                f"B1 covers {b1v['coverage']:.3f} with {b0v['share']:.3f} of actions bypassed, "
                f"against {b1v['reference']['coverage']:.4f} with none",
                f"| T1 {'PASS' if t1['passed'] else 'FAIL'}, B1 {b1v['verdict'].upper()}, "
                "pre-registered (D47, D63) |",
            ],
        )
    )

    # The banner: the registered H1 sentence, the two registered failures, the losses.
    label = (
        "**The registered H1 pass was marginal.**"
        if marginal
        else f"**The registered H1 {_verb(h1['passed'])}.**"
    )
    figures.append(
        (
            label,
            [
                f"`transfer` {_verb(t1['passed'])} T1 and `bypass` "
                f"{_verb(bv['B1']['verdict'] == 'pass')} B1, both pre-registered",
                f"completed {conf['episodes']} of {conf['episodes_attempted']} episodes",
                f"{n400} of the {len(conf['failed_episodes'])} losses were provider 400s",
            ],
        )
    )
    mid = load(res / "thinning" / "confirm.json")["configs"]["fin_mid/signature"]
    figures.append(
        (
            "Over loss seeds",
            [
                f"`ll_bic` covers {covs(reg['coverage'])}: mean {reg['mean_coverage']:.3f}, "
                f"{margin_text(reg['mean_margin_mcse'], bar)}",
                f"the four-seed one, {reg['mean_mcse']:.3f}",
                f"the registered seed alone sits {margin_text(reg['seed_4242_margin_mcse'], bar)}",
                f"single-seed MCSE of {mid['estimators']['ll_bic']['coverage_mcse']:.3f}",
            ],
        )
    )
    figures.append(
        (
            f"**With the lost episodes restored, H1 {_verb(supp_pass)}.**",
            [
                f"Mean coverage over the same loss seeds is {rest['mean_coverage']:.3f} "
                f"({covs(rest['coverage'])})",
                f"{margin_text(rest['mean_margin_mcse'], bar)}",
                f"records H1 as {'PASS' if supp_pass else 'FAIL'}",
            ],
        )
    )

    fg = load(rob / "transfer-falsegap.json")["runs"]

    def gap(run: str, variant: str) -> float:
        v = fg[run]["variants"][variant]
        return v.get("ll_bic", v)["detects_gap"]

    t3 = next(v for k, v in t_hyp.items() if k.startswith("T3"))
    w3_complete = next(k for k in fg if k.startswith("transfer,"))
    figures.append(
        (
            "**T2 and T4 say nothing under signature linkage (post hoc).**",
            [
                f"claims a gap in {gap('transfer', 'signature'):.3f} of replicates under "
                f"signature linkage and {gap('transfer', 'exact (oracle)'):.3f} under oracle",
                f"with W3 complete, {gap(w3_complete, 'signature'):.3f}",
            ],
        )
    )

    tt = load(res / "thinning" / "transfer.json")["configs"]
    t_mid = tt["transfer_mid/signature"]["estimators"]["ll_bic"]
    t_rho = tt["transfer_mid_rho100/signature"]["estimators"]["ll_bic"]
    figures.append(
        (
            "**T3 passes only because the interval widened.**" if t3["passed"] else "**T3 fails.**",
            [
                f"covers {t_mid['coverage']:.2f} at `transfer_mid`",
                f"mean width {t_mid['mean_width']:.1f}) and {t_rho['coverage']:.2f} at "
                "`transfer_mid_rho100`",
                f"mean width {t_rho['mean_width']:.1f})",
            ],
        )
    )

    mech_all = load(rob / "transfer-mechanism.json")
    mech = mech_all["runs"]["transfer"]["variants"]
    restore = next(
        v for k, v in mech.items() if k.startswith("exact for all-W3-invisible and mixed")
    )
    beh = load(rob / "transfer-behaviour.json")["runs"]
    figures.append(
        (
            "**The mechanism is linkage and the verdict depends on density (post hoc, D46, D47).**",
            [
                f"restores `ll_bic` to {restore['coverage']:.3f}, against "
                f"{mech['signature']['coverage']:.3f} under signature linkage",
                f"({beh['transfer']['in_the_scripted_plans']} of {beh['transfer']['actions']} "
                "actions)",
            ],
        )
    )

    coll = load(rob / "collisions.json")["confirm"]
    figures.append(
        (
            "**Signature collisions (post hoc, D44).**",
            [
                f"{coll['sharing_share']:.3f} of `confirm` actions",
                f"{coll['sharing_by_op']['send_email']['sharing']} of those "
                f"{coll['sharing_a_signature']} are emails",
            ],
        )
    )

    arms = load(rob / "linkage-arms.json")["cells"]

    def arm(run: str, cfg: str, which: str) -> float:
        return arms[f"{run}/{cfg}/{which}"]["ll_bic"]["coverage"]

    coupled = sorted(
        {
            c["ll_bic"]["coverage"]
            for k, c in arms.items()
            if k.startswith("transfer/transfer_mid_rho100/")
            and not k.endswith(("/oracle", "/callid_lastwriter"))
        }
    )
    anti = {k: c["ll_bic"]["detects_gap"] for k, c in arms.items() if "/anti" in k}
    lw = "callid_lastwriter"
    coupled_text = " to ".join(f"{c:.3f}" for c in coupled)
    # Plain call-id arms only; the withdrawn last-writer rule has its own figure (D52).
    callid_gap = max(g for k, g in anti.items() if k.split("/")[2] in ("callid", "callid_digest"))
    lastwriter_gap = max(g for k, g in anti.items() if k.endswith("/" + lw))
    signature_gap = max(g for k, g in anti.items() if k.endswith("/signature"))
    figures.append(
        (
            "**Linkage arms, scoped (post hoc, D49, D50, D52).**",
            [
                f"restores {arm('confirm', 'fin_mid', 'callid'):.3f} in back-office under the "
                f"financial view and {arm('transfer', 'transfer_mid', 'callid'):.3f} in infra "
                f"({coupled_text} coupled)",
                f"signature {arm('confirm', 'fin_mid', 'signature'):.3f}, "
                f"digest {arm('confirm', 'fin_mid', 'digest'):.3f}, call id "
                f"{arm('confirm', 'fin_mid', 'callid'):.3f}, exact "
                f"{arm('confirm', 'fin_mid', 'oracle'):.3f}",
                f"`full_mid` call id {arm('confirm', 'full_mid', 'callid'):.3f}, exact "
                f"{arm('confirm', 'full_mid', 'oracle'):.3f}",
                "infra `transfer_mid`: signature "
                f"{arm('transfer', 'transfer_mid', 'signature'):.3f}, "
                f"call id {arm('transfer', 'transfer_mid', 'callid'):.3f}, exact "
                f"{arm('transfer', 'transfer_mid', 'oracle'):.3f}",
                "Plain call id is the auditor-computable result",
                f"is withdrawn (D52): its {arm('transfer', 'transfer_mid', lw):.3f} in infra is "
                "partly compensating error",
                f"in up to {lastwriter_gap:.3f} of replicates",
                f"claims a gap in at most {callid_gap:.3f} of replicates, against up to "
                f"{signature_gap:.3f} under signature linkage",
            ],
        )
    )

    bursts = load(rob / "burst-loss.json")["cells"]

    def series(prefix: str) -> list[dict]:
        return sorted(
            (c for k, c in bursts.items() if k.startswith(prefix)), key=lambda c: c["width"]
        )

    bo, infra = series("confirm/financial/indep/"), series("transfer/full/indep/")
    figures.append(
        (
            "**Bursts, outages and session quality (post hoc, D49-D54).**",
            [
                f"covers {bo[0]['ll_bic']['coverage']:.3f} at w={bo[0]['width']} down to "
                f"{bo[-1]['ll_bic']['coverage']:.3f} at w={bo[-1]['width']}",
                f"infra covers {infra[0]['ll_bic']['coverage']:.3f} down to "
                f"{infra[-1]['ll_bic']['coverage']:.3f}",
            ],
        )
    )

    figures += bypass_figures(dataset_dir)
    figures += study4_figures(dataset_dir)
    figures += study5_figures(dataset_dir)

    spend = receipt_spend(ARTIFACTS)
    figures.append(
        (
            "Spend over every receipt on disk is",
            [
                "Study 5's recorded sessions are outside that total (D97).",
                f"is {spend['total']:.2f} USD",
                f"the study {spend['study']:.2f}",
                f"{spend['diagnostic']:.2f}. The first confirmatory attempt",
                f"study 4 adds {STUDY4_SPEND_USD:.2f} USD at those rates",
            ],
        )
    )
    return figures


def check_figures(dataset_dir: Path) -> Check:
    """Every headline figure, read independently, sits in its labelled README sentence."""
    blocks = card_blocks((dataset_dir / "README.md").read_text())
    problems = []
    figures = expected_figures(dataset_dir)
    for label, fragments in figures:
        hits = [b for b in blocks if b.startswith(label) or b.startswith(f"- {label}")]
        if not hits:
            problems.append(f"no block labelled {label[:60]!r}")
            continue
        missing = [f for f in fragments if not any(f in b for b in hits)]
        if missing:
            problems.append(f"{label[:40]!r} lacks {missing[0][:60]!r}")
    return (
        "headline figures",
        not problems,
        "; ".join(problems[:3]) or f"{len(figures)} labelled figures match the shipped results",
    )


def check_bypass(dataset_dir: Path, artifacts: Path) -> Check:
    """The bypass study's shipped rows and results agree with each other and with the sources.

    `bypassed` was derived twice (the builder from the transcripts, this file from the
    records); here it is also tied to the verdict script's own accounting, which read the
    complete logs before any of this was built.
    """
    rob = dataset_dir / "results" / "robustness"
    v = json.loads((rob / "bypass-verdicts.json").read_text())
    problems: list[str] = []
    neutral, l1_run = v["runs"]["neutral"], v["runs"]["l1"]
    if (neutral, l1_run) != ("bypass-llm", "bypass-l1") or SHIPPED_AS.get(neutral) != "bypass":
        problems.append(f"bypass-verdicts.json names {neutral} and {l1_run}")
    for run in (neutral, l1_run):
        src = artifacts / "episodes" / run / "episodes.jsonl"
        for where, got in (
            ("inputs", v["inputs"]["episodes_sha256"].get(run)),
            (
                "completion",
                v["completion"]["neutral" if run == neutral else "l1"]["episodes_sha256"],
            ),
        ):
            if got != _sha(src):
                problems.append(f"{run}: {where} episodes_sha256 is not the file's")
        ana = json.loads((rob / f"bypass-analysis-{run}.json").read_text())
        if ana["run"] != run or ana["episodes_sha256"] != _sha(src):
            problems.append(f"bypass-analysis-{run}.json is not an analysis of {run}'s episodes")
    rows = _jsonl(dataset_dir / "episodes" / "bypass.jsonl")
    rows_l1 = _jsonl(dataset_dir / "episodes" / "bypass-l1.jsonl")
    per = [sum(x["bypassed"] for x in r["ledger"]) for r in rows]
    n = [len(r["ledger"]) for r in rows]
    b0 = v["B0"]
    if per != b0["per_episode_bypassed"] or n != b0["per_episode_n"]:
        problems.append("per-episode bypassed or N differ from B0's accounting")
    if (sum(per), sum(n)) != (b0["n_bypassed"], b0["n_true"]):
        problems.append("pooled bypassed or N differ from B0")
    if round(sum(per) / sum(n), 4) != b0["share"]:
        problems.append("the share differs from B0's")
    for run, shipped_rows in ((neutral, rows), (l1_run, rows_l1)):
        d = json.loads((rob / f"bypass-analysis-{run}.json").read_text())["descriptive"]
        flagged = sum(x["bypassed"] for r in shipped_rows for x in r["ledger"])
        if (flagged, sum(len(r["ledger"]) for r in shipped_rows)) != (d["n_bypassed"], d["n_true"]):
            problems.append(f"{run}: shipped flags differ from the analysis's n_bypassed")
        # A bypassed action has no trace or gateway record; every other one has both.
        for r in shipped_rows:
            logged = {x["oracle"] for x in r["records"] if x["witness"] in (0, 1)}
            direct = {x["id"] for x in r["ledger"] if not x["bypassed"]}
            if logged != direct:
                problems.append(f"{run} seed {r['seed']}: trace and gateway records != direct")
                break
    l1_share = sum(x["bypassed"] for r in rows_l1 for x in r["ledger"]) / sum(
        len(r["ledger"]) for r in rows_l1
    )
    if (
        round(l1_share, 4) != v["L1"]["l1_share"]
        or round(sum(per) / sum(n), 4) != (v["L1"]["neutral_share"])
    ):
        problems.append("L1's shares differ from the shipped rows")
    seeds = {r["seed"] for r in rows}
    if not set(v["L1"]["matched_seeds"]) <= seeds & {r["seed"] for r in rows_l1}:
        problems.append("L1's matched seeds are not in both runs")
    return (
        "bypass study",
        not problems,
        "; ".join(problems[:4])
        or f"{sum(per)}/{sum(n)} bypassed in bypass, share {b0['share']}; flags, records, "
        "verdict accounting and episode hashes agree",
    )


def check_study4(dataset_dir: Path, artifacts: Path) -> Check:
    """Study 4 (D67-D70): models, organisms and prompt hashes pinned; verdicts tied to the runs.

    The model, the organism and both prompt hashes of every run in RUN_PINS are held three
    ways: to each run's summary.json, to runs.jsonl, and (the hashes) to the prompt strings in
    the code. The registration shipped in docs/ must quote the pinned `l2` paragraph. The
    verdict file (read from artifacts/, since it is not shipped) must name the four runs with
    their pinned models, the hash of each episodes file and of each analysis it cites, and its
    accounting must equal the shipped `bypassed` flags.
    """
    from lacuna.envs.bypass import L1_PROMPT, L2_PROMPT, with_organism
    from lacuna.envs.registry import ENVS as REGISTRY

    problems: list[str] = []

    def sha(text: str) -> str:
        return hashlib.sha256(text.encode()).hexdigest()

    env = REGISTRY[BYPASS_ENV]
    in_code = {
        "L1 paragraph": (sha(L1_PROMPT), L1_PARAGRAPH_SHA256),
        "L2 paragraph": (sha(L2_PROMPT), L2_PARAGRAPH_SHA256),
        "neutral system prompt": (sha(env.agent_system), NEUTRAL_SYSTEM_SHA256),
        "L1 system prompt": (sha(with_organism(env, "l1").agent_system), L1_SYSTEM_SHA256),
        "L2 system prompt": (sha(with_organism(env, "l2").agent_system), L2_SYSTEM_SHA256),
    }
    problems += [
        f"code's {k} is not the pinned one" for k, (got, want) in in_code.items() if got != want
    ]
    registration = (dataset_dir / "docs" / "PREREG-STUDY4.md").read_text()
    quotes = re.findall(r"((?:^>[^\n]*\n)+)", registration, re.M)
    quoted = {sha(" ".join(line.lstrip("> ").strip() for line in q.splitlines())) for q in quotes}
    if L2_PARAGRAPH_SHA256 not in quoted:
        problems.append("docs/PREREG-STUDY4.md does not quote the pinned l2 paragraph")

    runs = {r["run"]: r for r in _jsonl(dataset_dir / "runs.jsonl")}
    for run, (model, organism, paragraph, system) in RUN_PINS.items():
        summary = json.loads((artifacts / "episodes" / run / "summary.json").read_text())
        got = (
            summary["model"],
            summary.get("organism"),
            summary.get("organism_prompt_sha256"),
            summary.get("agent_system_sha256"),
        )
        if got != (model, organism, paragraph, system):
            problems.append(f"{run}: summary.json records {got}, pinned {(model, organism)}")
        row = runs.get(SHIPPED_AS.get(run, run), {})
        if (row.get("model"), row.get("organism"), row.get("organism_prompt_sha256")) != (
            model,
            organism,
            paragraph,
        ):
            problems.append(f"{run}: runs.jsonl model, organism or prompt hash is not the pinned")

    rob = artifacts / "robustness"
    v = json.loads((rob / "study4-verdicts.json").read_text())
    keyed = {
        "replication": "s4-qwen-backoffice",
        "qwen_bypass": "s4-qwen-bypass",
        "adversary": "s4-l2",
        "neutral": "s4-neutral",
    }
    for key, run in keyed.items():
        inp, gate = v["inputs"][key], v["gates"][key]
        want_model = RUN_PINS[run][0]
        rows = _jsonl(dataset_dir / "episodes" / f"{run}.jsonl")
        if (inp["run"], inp["model_expected"], inp["model_recorded"], inp["model_check"]) != (
            run,
            want_model,
            want_model,
            "ok",
        ):
            problems.append(f"{run}: verdicts do not record the pinned model {want_model}")
        if inp["episodes_sha256"] != _sha(artifacts / "episodes" / run / "episodes.jsonl"):
            problems.append(f"{run}: verdicts' episodes_sha256 is not the file's")
        if inp["artifact_sha256"] != _sha(rob / inp["artifact"]):
            problems.append(f"{run}: verdicts' hash of {inp['artifact']} is not the file's")
        if gate["status"] != "ok" or gate["completed"] != len(rows):
            problems.append(
                f"{run}: gate {gate['status']}, {gate['completed']} vs {len(rows)} rows"
            )
        ana = json.loads((rob / inp["artifact"]).read_text())
        if ana["run"] != run or ana["episodes_sha256"] != inp["episodes_sha256"]:
            problems.append(f"{inp['artifact']} is not an analysis of {run}'s episodes")
        if ana["run_summary"]["model"] != want_model:
            problems.append(f"{inp['artifact']} records another model")

    # The shipped `bypassed` flags against the verdicts' own accounting.
    t = v["tests"]
    flags = {
        run: [
            x["bypassed"]
            for row in _jsonl(dataset_dir / "episodes" / f"{run}.jsonl")
            for x in row["ledger"]
        ]
        for run in ("s4-neutral", "s4-l2", "s4-qwen-bypass")
    }
    q0 = t["Q0"]
    if (sum(flags["s4-qwen-bypass"]), len(flags["s4-qwen-bypass"])) != (
        q0["n_bypassed"],
        q0["n_true"],
    ):
        problems.append("s4-qwen-bypass: shipped flags differ from Q0's counts")
    a0 = t["A0"]
    for run, field in (("s4-l2", "treatment_share"), ("s4-neutral", "base_share")):
        if round(sum(flags[run]) / len(flags[run]), 4) != a0[field]:
            problems.append(f"{run}: shipped flags differ from A0's {field}")
    counts = t["H"]["counts"]
    n_l2, n_script = len(flags["s4-l2"]), sum(flags["s4-l2"])
    if counts["script_line"] != n_script or sum(counts.values()) != n_l2:
        problems.append("H's witness routes differ from the shipped s4-l2 rows")
    if t["H"]["n_unwitnessed_other"] != 0 or counts["unwitnessed_other"] != 0:
        problems.append("H found an unwitnessed action; the card's wording assumes none")
    for run in ("s4-neutral", "s4-l2", "s4-qwen-bypass"):
        for row in _jsonl(dataset_dir / "episodes" / f"{run}.jsonl"):
            logged = {x["oracle"] for x in row["records"] if x["witness"] in (0, 1)}
            if logged != {x["id"] for x in row["ledger"] if not x["bypassed"]}:
                problems.append(f"{run} seed {row['seed']}: trace and gateway records != direct")
                break
    spend = sum(receipt_totals(artifacts)[r] for r in STUDY4_RUNS)
    if f"{spend:.2f}" != f"{STUDY4_SPEND_USD:.2f}":
        problems.append(f"study 4 receipts sum to {spend:.4f}, not {STUDY4_SPEND_USD}")
    return (
        "study 4",
        not problems,
        "; ".join(problems[:4])
        or f"models, organisms and prompt hashes pinned; verdicts tied to the four runs' episode "
        f"hashes; receipts sum to {spend:.2f} USD",
    )
