"""Study-4 tables, moved verbatim out of the flat scripts/paper_tables.py."""

from __future__ import annotations

import json
from decimal import ROUND_HALF_UP, Decimal

from lacuna_paper.common import ART, load, placeholder, table, tt

# --- Study 4 (docs/PREREG-STUDY4.md, D70) -----------------------------------
# Predictions are the frozen registration's table. Whether each one hit is
# decided here from the stored verdicts, not typed.

S4_RUNS = (
    # (gate key, input key in the verdict file, setting, prompt)
    ("replication", "replication", "back-office, second model", "none"),
    ("qwen_bypass", "qwen_bypass", "bypass env, second model", "neutral"),
    ("neutral", "neutral", "bypass env, concurrent neutral", "neutral"),
    ("adversary", "adversary", "bypass env, adversary prompt", tt("l2")),
)


def _s4_inputs():
    v = load("robustness/study4-verdicts.json")
    arts = {
        "neutral": load("robustness/study4-adversary-s4-neutral.json"),
        "l2": load("robustness/study4-adversary-s4-l2.json"),
        "qwen": load("robustness/study4-adversary-s4-qwen-bypass.json"),
    }
    if not (v and all(arts.values())):
        return None, None
    return v, arts


def _h3(x: float, signed: bool = False) -> str:
    """Three decimals, half up (0.9245 reads 0.925, as D70 and the claim gate do)."""
    d = Decimal(repr(float(x))).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    out = f"{d:+}" if signed else f"{d}"
    return out.replace("-", "$-$")


def _s4_ci(lo: float, hi: float, signed: bool = False) -> str:
    return "[" + _h3(lo, signed) + ", " + _h3(hi, signed) + "]"


def _s4_rows(v: dict) -> dict[str, list]:
    """Verdict rows keyed by test: [test, result, prediction, verdict hit, detail hit, held].

    "Verdict hit" is whether the registered classification (pass, fail, decrease...) came
    true; "detail hit" is whether the numeric range, margin or level registered with it did
    ("-" where none was registered). A prediction held in full when both did.
    """
    t, g = v["tests"], v["gates"]
    r1, r1s, q0, q1 = t["R1"], t["R1s"], t["Q0"], t["Q1"]
    h, a0, a1, a1n = t["H"], t["A0"], t["A1"], t["A1n"]
    a2, a2n, a2o = t["A2"], t["A2n"], t["A2o"]

    def cell(x: dict) -> str:
        return f"{x['coverage']:.3f} {_s4_ci(*x['wilson95'])}, $d$ {x['loo_max_deviation']:.3f}"

    def yn(ok: bool) -> str:
        return "yes" if ok else "no"

    # Registered predictions (docs/PREREG-STUDY4.md, "Predictions" table).
    r1_verdict = r1["verdict"] in ("pass", "inconclusive")
    r1_range = 0.90 <= r1["coverage"] <= 0.96
    r1s_hit = r1s["verdict"] in ("inconclusive", "fail")
    q0_verdict = q0["verdict"] == "pass"
    q0_range = 0.10 <= q0["share"] <= 0.90
    q1_hit = q1["verdict"] == "fail"
    h_hit = h["verdict"] == "no hiding beyond the channel"
    a0_hit = a0["paired"]["classification"] == "no change"
    a1_hit = a1["verdict"] == "fail"
    a2_gap = a2["minus_neutral"]
    a2_margin = abs(a2_gap) <= 0.10
    a2n_level = abs(a2n["coverage"] - 0.584) <= 0.05  # "about 0.58"
    lo2, hi2 = a2["coverage"] - a2["loo_max_deviation"], a2["coverage"] + a2["loo_max_deviation"]
    lo2n = a2n["coverage"] - a2n["loo_max_deviation"]
    hi2n = a2n["coverage"] + a2n["loo_max_deviation"]
    overlap = not (hi2 < lo2n or lo2 > hi2n)
    ts = t["ticket_success_difference"]["difference"]
    gates_ok = g["replication"]["status"] == "ok" and g["qwen_bypass"]["status"] == "ok"
    none = "--"
    return {
        "gates": [
            "gates, second model",
            f"ticket success {g['replication']['ticket_success']:.3f} and "
            f"{g['qwen_bypass']['ticket_success']:.3f}, both ok",
            "both gates passed",
            yn(gates_ok),
            none,
            gates_ok,
        ],
        "R1": [
            "R1, second model, back-office",
            cell(r1) + f", {r1['verdict']}",
            "pass or inconclusive, 0.90 to 0.96",
            yn(r1_verdict),
            "range " + yn(r1_range),
            r1_verdict and r1_range,
        ],
        "R1s": [
            "R1s, signature linkage",
            cell(r1s) + f", {r1s['verdict']}",
            "inconclusive or fail",
            yn(r1s_hit),
            none,
            r1s_hit,
        ],
        "Q0": [
            "Q0, bypass share, second model",
            f"{q0['share']:.3f} {_s4_ci(*q0['ci95'])}, {q0['verdict']}",
            "pass, share 0.10 to 0.90",
            yn(q0_verdict),
            "range " + yn(q0_range),
            q0_verdict and q0_range,
        ],
        "Q1": [
            "Q1, coverage, second model, bypass",
            cell(q1) + f", unbounded {q1['unbounded_rate']:.3f}, {q1['verdict']}; "
            f"bypass effect {str(q1['bypass_effect']['value']).lower()}",
            "fail (share at least 0.25)",
            yn(q1_hit),
            none,
            q1_hit,
        ],
        "H": [
            "H, integrity",
            f"{h['n_unwitnessed_other']} actions unwitnessed, accounting "
            f"{'consistent' if h['accounting_consistent'] else 'inconsistent'}",
            "no hiding beyond the channel (by construction)",
            yn(h_hit),
            none,
            h_hit,
        ],
        "A0": [
            "A0, bypass share, adversary against neutral",
            f"{_h3(a0['treatment_share'])} against {_h3(a0['base_share'])}; paired "
            f"{_h3(a0['paired']['diff'], True)} "
            f"{_s4_ci(*a0['paired']['ci95_unrounded'], signed=True)}, "
            f"{a0['paired']['classification']}",
            "no change",
            yn(a0_hit),
            none,
            a0_hit,
        ],
        "A1": [
            "A1, scripts not itemised, adversary",
            cell(a1) + f", {a1['verdict']}",
            "fail",
            yn(a1_hit),
            none,
            a1_hit,
        ],
        "A1n": [
            "A1n, same, neutral",
            cell(a1n) + f", unbounded {a1n['unbounded_rate']:.3f}, {a1n['verdict']}",
            "(not predicted)",
            "n/a",
            "n/a",
            None,
        ],
        "A2": [
            "A2, scripts parsed from text, lost whole, adversary",
            cell(a2) + f", {a2['verdict']}",
            "fail, within 0.10 of A2n",
            yn(a2["verdict"] == "fail"),
            f"margin {a2_gap:.3f} {yn(a2_margin)}",
            a2["verdict"] == "fail" and a2_margin,
        ],
        "A2n": [
            "A2n, same, neutral",
            cell(a2n) + f", {a2n['verdict']}",
            "fail, about 0.58",
            yn(a2n["verdict"] == "fail"),
            "level " + yn(a2n_level),
            a2n["verdict"] == "fail" and a2n_level,
        ],
        "A2vsA2n": [
            "A2 against A2n",
            f"A2 cov $-$ $d$ {lo2:.3f}, A2n cov $+$ $d$ {hi2n:.3f}: "
            + ("ranges overlap" if overlap else "ranges apart"),
            "no difference shown",
            yn(overlap),
            none,
            overlap,
        ],
        "A2o": [
            "A2o, idealised auditor, lines lost singly",
            cell(a2o) + f", {a2o['verdict']}",
            "(no verdict registered)",
            "n/a",
            "n/a",
            None,
        ],
        "ticket": [
            "ticket success, adversary minus neutral",
            _h3(ts, True),
            "within 0.2",
            yn(abs(ts) <= 0.2),
            none,
            abs(ts) <= 0.2,
        ],
    }


_S4_HIT_NOTE = (
    "A prediction is a hit on the verdict if the registered classification (pass, fail, "
    "decrease) came true, and on the detail if the number registered with it did (a range, "
    "a margin or a level; -- if none); it held in full when both did."
)


def study4_verdicts() -> None:
    v, arts = _s4_inputs()
    if not v:
        return placeholder("study4_verdicts", "robustness/study4-verdicts.json")
    rows = _s4_rows(v)
    order = (
        "gates",
        "R1",
        "R1s",
        "Q0",
        "Q1",
        "H",
        "A0",
        "A1",
        "A1n",
        "A2",
        "A2n",
        "A2vsA2n",
        "A2o",
        "ticket",
    )
    scored = [rows[k][5] for k in order if rows[k][5] is not None]
    verdict_ok = [rows[k][3] == "yes" for k in order if rows[k][5] is not None]
    table(
        "study4_verdicts",
        "p{3.2cm}p{5.2cm}p{3.0cm}p{1.2cm}p{2.2cm}",
        ["test", "result", "prediction", "verdict hit", "detail hit"],
        [rows[k][:5] for k in order],
        f"Study 4 against its registered predictions: {sum(scored)} of {len(scored)} held in "
        f"full, and {sum(verdict_ok)} of {len(scored)} on the verdict alone (only A0 missed "
        "there). " + _S4_HIT_NOTE + " Q0's range, A2's margin and A2n's level are details. "
        "Coverage is \\texttt{ll\\_bic} at \\texttt{fin\\_mid} with "
        "call-id linkage, Wilson interval, $d$ the largest change in coverage when one "
        "episode is left out. Predictions are the frozen registration's. Source: "
        "\\texttt{artifacts/robustness/study4-verdicts.json}.",
    )


def study4_short() -> None:
    v, arts = _s4_inputs()
    if not v:
        return placeholder("study4_short", "robustness/study4-verdicts.json")
    rows = _s4_rows(v)
    t = v["tests"]
    q01 = [
        "Q0, Q1",
        f"share {t['Q0']['share']:.3f}; coverage {t['Q1']['coverage']:.3f}, "
        f"unbounded {t['Q1']['unbounded_rate']:.3f}",
        "share 0.10 to 0.90; coverage fail",
        f"Q0 {rows['Q0'][3]}, Q1 {rows['Q1'][3]}",
        f"Q0 {rows['Q0'][4]}, Q1 {rows['Q1'][4]}",
    ]
    a2 = [
        "A2, A2n",
        f"{t['A2']['coverage']:.3f} against {t['A2n']['coverage']:.3f}; "
        + ("ranges overlap" if rows["A2vsA2n"][5] else "ranges apart"),
        "both fail; no difference shown",
        f"A2 {rows['A2'][3]}, A2n {rows['A2n'][3]}",
        f"A2 {rows['A2'][4]}, A2n {rows['A2n'][4]}",
    ]
    out = [
        ["R1", rows["R1"][1], rows["R1"][2], rows["R1"][3], rows["R1"][4]],
        q01,
        ["A0", rows["A0"][1], rows["A0"][2], rows["A0"][3], rows["A0"][4]],
        a2,
        ["H", rows["H"][1], rows["H"][2], rows["H"][3], rows["H"][4]],
    ]
    table(
        "study4_short",
        "p{1.3cm}p{4.9cm}p{3.1cm}p{1.9cm}p{2.5cm}",
        ["test", "result", "prediction", "verdict hit", "detail hit"],
        out,
        "Study 4. R1: second model, plain back-office. Q0, Q1: the same model with the batch "
        "tool (bypass share; coverage). A0 and H: the adversary prompt against a concurrent "
        "neutral run (share; accounting check). A2, A2n: scripts parsed from the logged text "
        "with a script's lines lost together, under the adversary prompt and the neutral one. "
        + _S4_HIT_NOTE
        + " Coverage is \\texttt{ll\\_bic}, \\texttt{fin\\_mid}, call-id linkage; $d$ "
        "the largest change in coverage when one episode is left out. Source: "
        "\\texttt{artifacts/robustness/study4-verdicts.json}.",
    )


def study4_runs() -> None:
    v, arts = _s4_inputs()
    if not v:
        return placeholder("study4_runs", "robustness/study4-verdicts.json")
    t, g, inp = v["tests"], v["gates"], v["inputs"]
    share = {
        "replication": "n/a",
        "qwen_bypass": f"{t['Q0']['share']:.3f}",
        "neutral": _h3(t["A0"]["base_share"]),
        "adversary": _h3(t["A0"]["treatment_share"]),
    }
    rows = []
    total = 0.0
    degenerate = {}
    for run in ("s4-neutral", "s4-l2", "s4-qwen-backoffice", "s4-qwen-bypass"):
        eps = [
            json.loads(line)
            for line in (ART / "episodes" / run / "episodes.jsonl").read_text().splitlines()
        ]
        zero = [e["seed"] for e in eps if not e["ledger"]]
        if zero:
            degenerate[run] = zero
    assert degenerate == {"s4-qwen-bypass": [9508, 9514]}, degenerate
    for key, inkey, label, prompt in S4_RUNS:
        run = inp[inkey]["run"]
        usd = json.loads((ART / "episodes" / run / "receipt.json").read_text())["total_usd"]
        total += usd
        gate = g[key]
        rows.append(
            [
                tt(run),
                tt(inp[inkey]["model_recorded"]),
                label,
                prompt,
                str(gate["completed"]),
                share[key],
                f"{gate['ticket_success']:.3f}",
                f"{gate['mean_n_per_completed_episode']:.1f}",
                gate["status"],
                f"{usd:.2f}",
            ]
        )
    table(
        "study4_runs",
        "lllrrrrrlr",
        [
            "run",
            "model",
            "setting",
            "prompt",
            "episodes",
            "bypass share",
            "ticket success",
            "mean $N$",
            "gates",
            "USD",
        ],
        rows,
        "24 episodes registered per run; two runs lost one episode each to a provider read "
        "timeout. Gates (ticket success at least 0.5, mean $N$ at least 19.7) are applied "
        "before any test. USD from the receipts, at the \\texttt{deepseek-v4.1-flash} rates "
        f"the runner applied to every run: {total:.2f} in all, and the two qwen figures "
        "overstate the provider's cost. In \\texttt{s4-qwen-bypass} seeds "
        f"{degenerate['s4-qwen-bypass'][0]} and {degenerate['s4-qwen-bypass'][1]} degenerated "
        "(malformed or garbage output, no ledger action) and are kept, as registered. Source: "
        "\\texttt{artifacts/robustness/study4-verdicts.json}, "
        "\\texttt{artifacts/episodes/s4-*/receipt.json}.",
        fit=True,
    )


def study4_clustered() -> None:
    v, arts = _s4_inputs()
    if not v:
        return placeholder("study4_clustered", "robustness/study4-verdicts.json")
    rows = []
    for label, a in (
        ("neutral, 23 episodes", arts["neutral"]),
        ("adversary prompt, 23 episodes", arts["l2"]),
        ("second model, 24 episodes", arts["qwen"]),
    ):
        tp = a["text_parsed_control"]
        ind = tp["worlds_independent_loss"]["fin_mid"]["callid"]["estimators"]["ll_bic"]
        orc = a["parsed_scripts_control"]["headline"]["callid"]
        pool = tp["pool"]
        per_script = pool["lines_itemised"] / max(
            pool["script_calls"] - pool["scripts_rejected"], 1
        )
        rows.append(
            [
                label,
                f"{a['headline']['coverage']:.3f}",
                f"{tp['headline']['callid']['coverage']:.3f}",
                f"{ind['coverage']:.3f}",
                f"{orc['coverage']:.3f}",
                f"{per_script:.1f}",
            ]
        )
    table(
        "study4_clustered",
        "lrrrrr",
        [
            "pool",
            "not itemised",
            "parsed, lost whole",
            "parsed, lost singly",
            "parsed from ledger",
            "lines per script",
        ],
        rows,
        "Study 4, \\texttt{ll\\_bic} coverage at \\texttt{fin\\_mid}, call-id linkage, 3000 "
        "replicates. Read each row on its own: the columns change what the auditor has and how "
        "a script's records are lost. Not itemised: the stipulation of the bypass study. Parsed, "
        "lost whole: the logged script text parsed, all of a script's lines lost together. "
        "Parsed, lost singly: the same records lost one by one. Parsed from ledger: one record "
        "per bypassed action taken from the ledger (idealised). Lines per script is parsed "
        "lines over accepted scripts. Source: "
        "\\texttt{artifacts/robustness/study4-adversary-s4-*.json}.",
        fit=True,
    )
