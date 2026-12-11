"""Study-5 tables, moved verbatim out of the flat scripts/paper_tables.py."""

from __future__ import annotations

import re
import statistics

from lacuna_paper.common import cell_lines, cov, load, placeholder, stack, table, tt, wid, wrap

# --- The v1 paper: the short map of studies 1 to 4, and study 5 ------------------------
# Study 5's verdicts are read from the verdict artifact and everything else from the
# analysis artifact it was written from. Nothing is recomputed that the frozen scripts
# computed; the one figure made here (a median interval width) is labelled where shown.

S5_VERDICTS = "robustness/study5-verdicts.json"
S5_CONFIRM = "study5/confirm.json"
S5_REGISTERED = "study5/registered.json"
S5_POSTHOC3 = "study5/posthoc3.json"
S5_POOLS = ("ds", "glm", "mix")
S5_SOURCES = (
    "Sources: \\texttt{artifacts/robustness/study5-verdicts.json}, "
    "\\texttt{artifacts/study5/confirm.json}."
)
S5_CONDITIONS = (
    ("s0", "no stress"),
    ("s1", "both relays killed together and restarted together 15 to 45 s later"),
    ("s2", "each relay on its own outage and one originator killed for good"),
)
# Order and role of every method the registration names, floors last (rule 5).
S5_METHODS = (
    ("ll_sa_hom", "primary"),
    ("ll_sa_hom_sig", "primary, no id trusted"),
    ("ll_bic_hom", "beside it"),
    ("ll_average", "beside it"),
    ("strat_bic", "beside it"),
    ("chapman_te", "beside it"),
    ("ll_bic_boot", "beside it"),
    ("ll_bic", "beside it"),
    ("chapman_sa", "no end state (Q3)"),
    ("seq_gap_tail", "baseline"),
    ("seq_gap", "baseline"),
    ("trust_trace", "floor"),
    ("union_count", "floor"),
    ("union_bound", "floor"),
)
# The frozen registration's predicted range for the mean share of actions in no log.
S5_PREDICTED_SHARE = (0.03, 0.09)
# Why a run was set aside, by the words the integrity check writes.
S5_REASONS = (
    ("made a call", "a call made more than {limit} s late"),
    ("was ready", "an originator not ready at the start"),
    ("containers' clock", "the containers' clock off the driver's"),
    ("run driver stopped", "the driver did not finish"),
    ("log relay delivered no line", "a relay delivered no line of its access log"),
)


def _s5_inputs():
    return load(S5_VERDICTS), load(S5_CONFIRM)


def _of(m: dict) -> str:
    return f"{m['covered']} of {m['runs']}"


def _wil(m: dict) -> str:
    return f"{m['wilson_lo']:.3f} to {m['wilson_hi']:.3f}"


def _floor_cov(m: dict | None) -> str:
    """Coverage of a floor; marked when every one of its intervals has no upper end."""
    if m is None:
        return "--"
    return cov(m) + ("$^{\\infty}$" if m["unbounded_rate"] == 1.0 else "")


def _v1_earlier_cells():
    """The cells of the v1 paper's first table, and of its failure map: each study's
    registered cell, then the post hoc loss cells. None if an artifact is missing."""
    src = {
        "s1": load("thinning/confirm.json"),
        "s2": load("thinning/transfer.json"),
        "s3": load("robustness/bypass-analysis-bypass-llm.json"),
        "ref": load("robustness/bypass-analysis-confirm.json"),
        "s4": load("robustness/study4-adversary-s4-qwen-bypass.json"),
        "post": load("robustness/baselines.json"),
    }
    if not all(src.values()):
        return None
    post = src["post"]["cells"]
    cells = [
        (
            "study 1, back-office",
            "signature",
            src["s1"]["configs"]["fin_mid/signature"]["estimators"],
        ),
        (
            "study 2, infra",
            "signature",
            src["s2"]["configs"]["transfer_mid/signature"]["estimators"],
        ),
        ("study 3, batch tool no log itemises", "call id", src["s3"]["cells"]["fin_mid/callid"]),
        (
            "study 3, reference pool, no batch tool",
            "call id",
            src["ref"]["cells"]["fin_mid/callid"],
        ),
        ("study 4, second model, batch tool", "call id", src["s4"]["cells"]["fin_mid/callid"]),
    ]
    cells = [(a, b, c.get("estimators", c)) for a, b, c in cells]
    first_post = len(cells)
    for key, label in (
        ("per_record", "per-record loss"),
        ("mnar_op_x1.2", "loss on unseen operations, 1.2 times"),
        ("burst_w12", "loss in blocks of 12 actions"),
        ("shared_quality_fin", "session quality shared by all three logs"),
        ("bypass_b0.05/fin_mid", "5\\% of actions bypass the gateway"),
    ):
        cells.append((label, "ledger id", post[key]["linkage"]["oracle"]["estimators"]))
    return src, cells, first_post


def failure_map_cells() -> list[dict] | None:
    """What the v1 paper's failure map plots (`scripts/paper_figures.py`): the coverage of
    every cell of its first table, then study 5's two figures. Nothing is computed here but
    the two study-5 shares, each a count over a count that the verdict artifact holds.

    `mcse` is the artifact's Monte Carlo standard error of the coverage (studies 1 to 4);
    `wilson` is the artifact's Wilson 95% interval (study 5). A cell has one or the other.
    """
    earlier = _v1_earlier_cells()
    v = load(S5_VERDICTS)
    if not (earlier and v):
        return None
    _, cells, first_post = earlier
    out = []
    for i, (label, _, e) in enumerate(cells):
        m = e["ll_bic"]
        out.append(
            {
                "label": ("post hoc: " if i >= first_post else "") + label.replace("\\%", "%"),
                "estimator": "ll_bic",
                "post_hoc": i >= first_post,
                "study5": False,
                "coverage": m["coverage"],
                "mcse": m["coverage_mcse"],
                "wilson": None,
            }
        )
    cv, u = v["primary"]["coverage"], v["P1_not_in_test_as_uncovered"]
    assert v["primary"]["primary"] == "ll_sa_hom" and u["covered"] == cv["covered"]
    cond = v["condition"]
    rows = [
        (
            f"study 5, {cond}: the {cv['runs']} runs left",
            cv["covered"],
            cv["runs"],
            [cv["wilson_lo"], cv["wilson_hi"]],
            False,
        ),
        (
            f"study 5, {cond}: all {u['runs']} planned, the {u['not_in_test']} set aside "
            "as not covered",
            u["covered"],
            u["runs"],
            list(u["wilson"]),
            False,
        ),
    ]
    # Post hoc (D112): the runs set aside that left a full record, scored as they were.
    post = load(S5_POSTHOC3)
    if post:
        e = post["runs_set_aside"]["estimator"]
        m = e["with_the_runs_set_aside_as_scored"]["no_record_as_uncovered"]
        assert e["estimator"] == "ll_sa_hom" and m["runs"] == u["runs"]
        rows.append(
            (
                f"post hoc: study 5, {cond}: all {m['runs']} planned, the "
                f"{e['with_a_full_record']} set aside with a record as scored",
                m["covered"],
                m["runs"],
                list(m["wilson"]),
                True,
            )
        )
    for label, covered, runs, wilson, post_hoc in rows:
        out.append(
            {
                "label": label,
                "estimator": "ll_sa_hom",
                "post_hoc": post_hoc,
                "study5": True,
                "coverage": covered / runs,
                "covered": covered,
                "runs": runs,
                "mcse": None,
                "wilson": wilson,
            }
        )
    return out


Z95 = 1.96  # a 95% band from a Monte Carlo standard error, as the dose figure draws it


def failure_map_rows() -> list[dict] | None:
    """The failure map as it is drawn, with no plotting library: for each row its label,
    its value, both ends of its bar and its style class. `registered` is a filled circle,
    `post_hoc` an open circle, `study5` a filled square and `study5_post_hoc` an open
    square. The bar is Z95 times the
    artifact's Monte Carlo standard error either side (studies 1 to 4) or the artifact's
    Wilson interval (study 5)."""
    cells = failure_map_cells()
    if cells is None:
        return None
    rows = []
    for c in cells:
        x = c["coverage"]
        lo, hi = c["wilson"] if c["wilson"] else (x - Z95 * c["mcse"], x + Z95 * c["mcse"])
        style = (
            ("study5_post_hoc" if c["post_hoc"] else "study5")
            if c["study5"]
            else "post_hoc"
            if c["post_hoc"]
            else "registered"
        )
        rows.append({"label": c["label"], "value": x, "lo": lo, "hi": hi, "style": style})
    return rows


# Study 5's results figure (`scripts/paper_figures.py`): the methods it shows beside the
# primary, with the class each is drawn in. Floors last (rule 5), all three of them.
S5_FIGURE_OTHERS = (
    ("chapman_sa", "comparator", "no end state, Q3"),
    ("seq_gap_tail", "comparator", "baseline"),
    ("trust_trace", "floor", "floor"),
    ("union_count", "floor", "floor"),
    ("union_bound", "floor", "floor, no upper end"),
)
# The methods whose error per run the second panel shows. `union_bound` is not one: its
# point is `union_count`'s, and the panel is of points.
S5_FIGURE_ERRORS = ("ll_sa_hom", "seq_gap_tail", "chapman_sa", "union_count", "trust_trace")


S5_POSTHOC5 = "robustness/study5-posthoc5.json"
S5_PLACEBO = "placebo_union_plus_the_run_s_registered_width"


def _s5_placebo_row(cond: str, primary: dict) -> dict | None:
    """The post hoc placebo of `artifacts/robustness/study5-posthoc5.json` (D129) as a row of the
    figure's first panel: an interval of the run's registered width started at the union
    count, scored by the registered coverage rule. It is not an estimator and has no
    point, so it is in no row of the second panel. None if the artifact is not there."""
    post = load(S5_POSTHOC5)
    if not post:
        return None
    by = post["by_condition"][cond]
    m, reg = by[S5_PLACEBO], by["registered_interval"]
    # The placebo is beside the same runs and the same registered interval as the row above.
    assert (m["runs"], reg["runs"], reg["covered"]) == (
        primary["runs"],
        primary["runs"],
        primary["covered"],
    )
    return {
        "label": "post hoc placebo: union_count + that width",
        "estimator": "placebo",
        "covered": m["covered"],
        "runs": m["runs"],
        "value": m["covered"] / m["runs"],
        "lo": m["wilson_lo"],
        "hi": m["wilson_hi"],
        "style": "placebo",
    }


def study5_results_rows() -> dict | None:
    """What study 5's results figure draws, with no plotting library. None if an artifact
    is missing.

    `coverage`: one row a bar. The first rows are the failure map's study-5 rows (the
    primary on the runs left, on all runs planned with those set aside as not covered,
    and, post hoc from `artifacts/study5/posthoc3.json`, with those set aside that left a
    record as scored); then the post hoc placebo of `artifacts/robustness/study5-posthoc5.json`,
    which is an interval of the registered width with no estimate in it; then the methods
    of S5_FIGURE_OTHERS on the runs left. Each has its counts and the artifact's Wilson
    95% interval; nothing is computed but a count over a count. `style` is `study5`,
    `study5_post_hoc`, `placebo`, `comparator` or `floor`.

    `errors`: for each method of S5_FIGURE_ERRORS, the error of its point in every run
    left of the primary condition, as `artifacts/study5/confirm.json` records it per run,
    with the mean and the median absolute error the registered analysis computed. The
    per-run errors are checked here to give that mean and that median.
    """
    v, c = _s5_inputs()
    cells = failure_map_cells()
    if not (v and c and cells):
        return None
    cond = v["condition"]
    est = c["by_condition"][cond]["estimators"]
    primary = v["primary"]["primary"]
    assert v["primary"]["coverage"] == est[primary]
    assert v["Q3_without_env"]["coverage"] == est[v["Q3_without_env"]["primary"]]
    for f, m in v["floors"].items():
        assert m == est[f], f
    assert {f for f, cls, _ in S5_FIGURE_OTHERS if cls == "floor"} == set(v["floors"])

    coverage = []
    for cell in cells:
        if not cell["study5"]:
            continue
        assert cell["estimator"] == primary
        head, _, rest = cell["label"].partition(f"study 5, {cond}: ")
        coverage.append(
            {
                "label": f"{head}{primary}, {rest}",
                "estimator": primary,
                "covered": cell["covered"],
                "runs": cell["runs"],
                "value": cell["coverage"],
                "lo": cell["wilson"][0],
                "hi": cell["wilson"][1],
                "style": "study5_post_hoc" if cell["post_hoc"] else "study5",
            }
        )
    placebo = _s5_placebo_row(cond, est[primary])
    if placebo:
        coverage.append(placebo)
    for name, cls, role in S5_FIGURE_OTHERS:
        m = est[name]
        assert m["runs"] == est[primary]["runs"]
        assert (m["unbounded_rate"] == 1.0) == ("no upper end" in role), name
        coverage.append(
            {
                "label": f"{name} ({role})",
                "estimator": name,
                "covered": m["covered"],
                "runs": m["runs"],
                "value": m["covered"] / m["runs"],
                "lo": m["wilson_lo"],
                "hi": m["wilson_hi"],
                "style": cls,
            }
        )
    for row in coverage:
        assert row["lo"] <= row["value"] <= row["hi"], row

    left = [r for r in c["runs"] if r["condition"] == cond]
    assert len(left) == est[primary]["runs"] and all(r["integrity"]["ok"] for r in left)
    errors = []
    for name in S5_FIGURE_ERRORS:
        m = est[name]
        assert m["runs_with_a_point"] == len(left), name
        per_run = [float(r["estimates"][name]["error"]) for r in left]
        absolute = [float(r["estimates"][name]["abs_error"]) for r in left]
        # The figure shows what the registered analysis summarised, not another sample.
        assert abs(statistics.fmean(per_run) - m["mean_error"]) < 1e-3, name
        assert abs(statistics.median(absolute) - m["median_abs_error"]) < 1e-3, name
        errors.append(
            {
                "estimator": name,
                "errors": per_run,
                "mean_error": m["mean_error"],
                "median_abs_error": m["median_abs_error"],
            }
        )
    return {
        "condition": cond,
        "runs": len(left),
        "coverage": coverage,
        "errors": errors,
        "sources": (S5_VERDICTS, S5_CONFIRM, S5_POSTHOC3),
    }


def v1_earlier() -> None:
    earlier = _v1_earlier_cells()
    if earlier is None:
        return placeholder("v1_earlier", "thinning/confirm.json, robustness/baselines.json")
    src, cells, first_post = earlier
    post = src["post"]["cells"]
    rows = []
    for label, linkage, e in cells:
        seq = e.get("seq_gap_tail")
        rows.append(
            [
                label,
                linkage,
                f"{cov(e['ll_bic'])} ({wid(e['ll_bic'])})",
                f"{cov(seq)} ({wid(seq)})" if seq else "--",
                _floor_cov(e.get("trust_trace")),
                _floor_cov(e.get("union_count")),
                _floor_cov(e.get("union_bound")),
            ]
        )
    s3p, s4p = src["s3"]["params"], src["s4"]["params"]
    assert s3p["replicates"] == s4p["replicates"] == src["ref"]["params"]["replicates"]
    assert src["s1"]["reps"] == src["s2"]["reps"]
    table(
        "v1_earlier",
        "@{}" + wrap("4.35cm") + "lrrrrr@{}",
        [
            "cell",
            "linkage",
            tt("ll_bic"),
            stack("sequence", "counter"),
            tt("trust_trace"),
            tt("union_count"),
            tt("union_bound"),
        ],
        rows,
        "Coverage of the 95\\% interval (mean width in actions); the bar is 0.90. Upper block: "
        f"each study's registered cell, {src['s1']['reps']} replicates at the registered seed "
        f"(studies 1, 2) or {s3p['replicates']} over {s3p['seeds']} loss seeds (3, 4). Lower "
        f"block: post hoc, the study-1 episodes, {post['per_record']['reps']} replicates a row. "
        "The counter numbers an action by its position in the gateway's complete log; only "
        "the records it numbered are lost, and an action that bypasses the gateway takes no "
        "number. --: not in that artifact. $^{\\infty}$: every interval has no upper "
        "end. Sources: \\texttt{artifacts/thinning/\\{confirm,transfer\\}.json}, "
        "\\texttt{artifacts/robustness/bypass-analysis-\\{bypass-llm,confirm\\}.json}, "
        "\\texttt{study4-adversary-s4-qwen-bypass.json}, \\texttt{baselines.json}.",
        compact=True,
        rule_before=(first_post,),
    )


def _s5_aside(c: dict) -> dict[str, list[dict]]:
    by: dict[str, list[dict]] = {cond: [] for cond, _ in S5_CONDITIONS}
    for r in c["runs_set_aside"]:
        by[r["condition"]].append(r)
    return by


def _s5_reasons(r: dict, limits: set[str]) -> set[str]:
    """The reasons one run was set aside for, as keys of S5_REASONS; a reason the check
    gives twice (once an originator) is one. Adds the lateness limits it names to `limits`."""
    assert r["kind"] == "integrity", r
    hit = set()
    for why in r["why"]:
        keys = [key for key, _ in S5_REASONS if key in why]
        assert len(keys) == 1, f"unclassified reason in {r['run']}: {why}"
        hit.add(keys[0])
        limits |= set(re.findall(r"\(limit ([\d.]+) s\)", why))
    return hit


def study5_conditions() -> None:
    v, c = _s5_inputs()
    if not (v and c):
        return placeholder("study5_conditions", S5_CONFIRM)
    aside = _s5_aside(c)
    conds = [cond for cond, _ in S5_CONDITIONS]
    gates = {cond: c["by_condition"][cond]["gates"] for cond in conds}
    counts = {key: dict.fromkeys(conds, 0) for key, _ in S5_REASONS}
    limits = set()
    for cond, runs in aside.items():
        assert c["planned_by_condition"][cond] - gates[cond]["runs_passing_integrity"] == len(runs)
        assert sum(v["runs_set_aside_by"][cond].values()) == len(runs), cond
        for r in runs:
            for key in _s5_reasons(r, limits):  # a run counts once under each reason it has
                counts[key][cond] += 1
    assert len(limits) == 1, limits
    assert v["runs_set_aside"] == len(c["runs_set_aside"])
    assert c["planned_runs"] == sum(c["planned_by_condition"].values())

    def row(label: str, cells: list[str], total: str = "") -> list[str]:
        return [label, *cells, total]

    left = [gates[cond]["runs_passing_integrity"] for cond in conds]
    assert sum(left) == len(c["runs"])
    rows = [
        row(
            "runs planned",
            [str(c["planned_by_condition"][cond]) for cond in conds],
            str(c["planned_runs"]),
        ),
        row(
            "runs set aside on integrity",
            [str(len(aside[cond])) for cond in conds],
            str(v["runs_set_aside"]),
        ),
    ]
    for key, label in S5_REASONS:
        rows.append(
            row(
                "\\quad " + label.format(limit=next(iter(limits))),
                [str(counts[key][cond]) for cond in conds],
                str(sum(counts[key].values())),
            )
        )
    first_left = len(rows)
    rows += [
        row("runs left", [str(n) for n in left], str(sum(left))),
        row(
            "mean share of a run's actions in no log",
            [f"{gates[cond]['mean_union_missed_share']:.3f}" for cond in conds],
        ),
    ]
    for w in ("spans", "access"):
        rows.append(
            row(
                f"mean share of a plane's actions missed by \\texttt{{{w}}}",
                [f"{gates[cond]['mean_telemetry_missed_share'][w]:.3f}" for cond in conds],
            )
        )
    rows.append(
        row(
            "runs left in which the logs together hold every action",
            [str(gates[cond]["runs_with_nothing_in_no_log"]) for cond in conds],
        )
    )
    by_cond = {cond: [r for r in c["runs"] if r["condition"] == cond] for cond in conds}
    assert [len(by_cond[cond]) for cond in conds] == left
    for label, key, fmt in (
        ("actions in a run, least to most", "actions", "{:d}"),
        ("length of a run in s, least to most", "duration_s", "{:.0f}"),
    ):
        spans = [[r[key] for r in by_cond[cond]] for cond in conds]
        rows.append(row(label, [f"{fmt.format(min(x))} to {fmt.format(max(x))}" for x in spans]))
    what = "; ".join(f"\\texttt{{{cond}}}, {text}" for cond, text in S5_CONDITIONS)
    table(
        "study5_conditions",
        "lrrrr",
        ["", *(tt(cond) for cond in conds), "all"],
        rows,
        f"Conditions: {what}. The integrity check is applied before any test. A run is "
        "counted once under each reason it has. The shares are over the runs left; the last "
        "two rows are computed for this table. " + S5_SOURCES,
        rule_before=(first_left,),
    )


# The stretches of the order the runs were made in that the decision log records (D93):
# the first 307 runs, the next 15, the run under way when Docker Desktop quit, the next
# 55, the last 42. Lengths only; what was set aside in each is counted from the artifact.
S5_STRETCHES = (307, 15, 1, 55, 42)
# The runs at the ends of those stretches, by place in the order (from 1), as D93 names
# them. A wrong length above moves a boundary off its run and the table is not written.
S5_STRETCH_ENDS = {
    307: "s5-s1-218",
    308: "s5-s1-219",
    322: "s5-s1-229",
    323: "s5-s1-230",
    324: "s5-s1-231",
    378: "s5-s1-269",
    379: "s5-s1-270",
}
S5_REASON_HEADS = {
    "made a call": "late call",
    "was ready": "not ready",
    "containers' clock": "clock off",
    "run driver stopped": "driver stopped",
    "log relay delivered no line": "no access line",
}


def study5_set_aside() -> None:
    """The runs set aside, by condition and by place in the order the runs were made.

    Counts of runs only. Nothing here is a coverage, an estimate or an error of any
    stretch: the registration draws no conclusion from a subset in time (D93).
    """
    v, c = _s5_inputs()
    reg = load(S5_REGISTERED)
    if not (v and c and reg):
        return placeholder("study5_set_aside", S5_CONFIRM)
    import study5_runs  # the frozen plan; beside this file

    plan = study5_runs.runs()
    order = [r["run"] for r in plan]
    assert len(order) == len(set(order)) == c["planned_runs"] == sum(S5_STRETCHES)
    assert set(order) == set(reg["runs"]), "the plan is not the registered one"
    edges, at = set(), 0
    for n in S5_STRETCHES:
        edges |= {at + 1, at + n}
        at += n
    assert edges - {1, len(order)} == set(S5_STRETCH_ENDS), sorted(edges)
    for place, name in S5_STRETCH_ENDS.items():
        assert order[place - 1] == name, f"run {place} of the plan is {order[place - 1]}"
    for r in plan:
        assert reg["runs"][r["run"]]["condition"] == r["condition"], r
    conds = [cond for cond, _ in S5_CONDITIONS]
    limits: set[str] = set()
    why = {r["run"]: _s5_reasons(r, limits) for r in c["runs_set_aside"]}
    cond_of = {r["run"]: r["condition"] for r in plan}
    assert set(why) <= set(order) and len(why) == v["runs_set_aside"]
    assert all(cond_of[r["run"]] == r["condition"] for r in c["runs_set_aside"])
    assert len(limits) == 1, limits
    primary = v["condition"]

    def row(label: str, names: list[str], in_primary: bool = True) -> list[str]:
        aside = [name for name in names if name in why]
        return [
            label,
            str(len(names)),
            str(len(aside)),
            str(sum(cond_of[name] == primary for name in aside)) if in_primary else "--",
            *(str(sum(key in why[name] for name in aside)) for key, _ in S5_REASONS),
        ]

    rows = [
        row(tt(cond), [name for name in order if cond_of[name] == cond], in_primary=False)
        for cond in conds
    ]
    rows.append(row("all", order))
    first_stretch = len(rows)
    at = 0
    for n in S5_STRETCHES:
        names = order[at : at + n]
        if n == 1:
            # The run the launcher stopped on (D92): its driver did not finish.
            assert "run driver stopped" in why[names[0]], names
            label = f"run {at + 1}"  # the note says which run this is
        else:
            label = f"runs {at + 1} to {at + n}"
        rows.append(row(label, names))
        at += n
    assert sum(int(r[2]) for r in rows[first_stretch:]) == v["runs_set_aside"]
    heads = [S5_REASON_HEADS[key] for key, _ in S5_REASONS]
    glossary = "; ".join(
        f"{S5_REASON_HEADS[key]}, {label.format(limit=next(iter(limits)))}"
        for key, label in S5_REASONS
    )
    table(
        "study5_set_aside",
        "@{}lrrr" + "r" * len(heads) + "@{}",
        [
            "",
            stack("runs", "planned"),
            stack("set", "aside"),
            stack("of them", tt(primary)),
            *heads,
        ],
        rows,
        "Counts of runs. Upper block: by condition. Lower block: by place in the order the "
        "runs were made, which interleaves the three conditions, in the five stretches the "
        f"decision log records; run {S5_STRETCHES[0] + S5_STRETCHES[1] + 1} was under way "
        "when Docker Desktop quit. A run is counted once under each reason it has, so the "
        f"reasons add to more than the runs set aside. Reasons: {glossary}. No coverage, "
        "estimate or error is computed for any stretch. Sources: \\texttt{runs\\_set\\_aside} "
        "in \\texttt{artifacts/study5/confirm.json}, and the order \\texttt{runs()} gives in "
        "\\texttt{scripts/study5\\_runs.py}, checked against "
        "\\texttt{artifacts/study5/registered.json}.",
        compact=True,
        rule_before=(first_stretch,),
    )


def study5_host() -> None:
    """The runs set aside, beside the power log of the machine that made them (D112).

    Counts of runs only, from `artifacts/study5/posthoc3.json`. Post hoc.
    """
    post, c = load(S5_POSTHOC3), load(S5_CONFIRM)
    if not (post and c):
        return placeholder("study5_host", S5_POSTHOC3)
    b = post["runs_set_aside"]["beside_the_power_log"]
    w = b["windows"]
    charge = {r["at"]: r["charge"] for r in b["power_readings"] if r["source"] == "battery"}
    last = charge[b["last_reading_on_battery_before_it"]]
    labels = (
        (
            "before_the_last_battery_reading",
            f"up to the last reading on battery ({last}\\% charge)",
        ),
        ("on_battery_until_external_power", "from then until external power is plugged in"),
        ("after_external_power", "after external power is plugged in"),
    )
    rows = []
    for key, label in labels:
        x = w[key]
        by = x["by_condition"]
        rows.append(
            [
                label,
                str(x["runs"]),
                str(x["set_aside_long"]),
                str(x["set_aside_short"]),
                *(f"{by[c]['set_aside_short']} of {by[c]['runs']}" for c in ("s0", "s1", "s2")),
            ]
        )
    lg, sl, kinds = b["long"], b["sleeps_while_runs_were_made"], b["by_kind"]
    assert sum(int(r[2]) for r in rows) == kinds["long"]
    assert sum(int(r[3]) for r in rows) == kinds["short"]
    # What the note says of the two kinds in neither column. A run with no record has no
    # start time, so it is in no row; a run with no access line started, so it is in `runs`.
    in_rows = sum(x["runs"] for x in w.values())
    assert set(w) == {key for key, _ in labels}
    assert in_rows + kinds["no record"] == c["planned_runs"]
    assert sum(kinds.values()) == len(b["runs"]) == b["set_aside"]
    assert sum(x["set_aside"] for x in w.values()) == b["set_aside"] - kinds["no record"]
    assert (
        sum(x["set_aside"] - x["set_aside_long"] - x["set_aside_short"] for x in w.values())
        == kinds["no access line"]
    )
    table(
        "study5_host",
        "lrrrrrr",
        [
            "when a run started",
            "runs",
            "long",
            "short",
            "short, " + tt("s0"),
            "short, " + tt("s1"),
            "short, " + tt("s2"),
        ],
        rows,
        "Post hoc. Counts of runs, by when a run started against the power log of the "
        "machine that made it; no estimate is read. Long: set aside with "
        f"{b['long_means']} ({kinds['long']} runs). Short: set aside for less than that "
        f"({kinds['short']} runs). Not in the runs column: the {kinds['no record']} runs "
        f"that left no record ({in_rows} + {kinds['no record']} = {c['planned_runs']} "
        f"planned). In the runs column and in neither long nor short: the "
        f"{kinds['no access line']} runs whose relay delivered no line of an access log. "
        f"Of the {lg['runs']} long runs, {lg['before_the_log_begins']} were made "
        f"before the retained log begins and the other {lg['in_the_log']} are each beside a "
        f"sleep of the machine; each of the {sl['sleeps']} sleeps the log records while "
        "runs were made is beside one of them. Sources: "
        "\\texttt{artifacts/study5/posthoc3.json}, "
        "\\texttt{artifacts/study5/host/pmset-2026-11-16.txt}.",
    )


def _s5_width(c: dict, cond: str, name: str) -> str:
    """Median width of the bounded intervals; made here from the per-run records."""
    widths = []
    for r in c["runs"]:
        e = r["estimates"].get(name)
        if r["condition"] == cond and e and e["bounded"]:
            widths.append(float(e["hi"]) - float(e["lo"]))
    return f"{statistics.median(widths):.1f}" if widths else "--"


def study5_s1() -> None:
    v, c = _s5_inputs()
    if not (v and c):
        return placeholder("study5_s1", S5_CONFIRM)
    cond = v["condition"]
    block = c["by_condition"][cond]
    est, paired = block["estimators"], block["paired"]
    assert set(est) == {m for m, _ in S5_METHODS}, sorted(est)
    # The verdict artifact and the analysis it was written from must agree on what is quoted.
    assert v["primary"]["coverage"] == est[v["primary"]["primary"]]
    assert v["Q3_without_env"]["coverage"] == est[v["Q3_without_env"]["primary"]]
    for f, m in v["floors"].items():
        assert m == est[f], f
    others = [k for k, _ in S5_CONDITIONS if k != cond]
    other = {k: c["by_condition"][k]["estimators"] for k in others}
    left = {k: c["by_condition"][k]["gates"]["runs_passing_integrity"] for k in others}
    assert v["control"]["coverage"] == other[v["control"]["condition"]]["ll_sa_hom"]

    def against(name: str, base: str) -> str:
        if name not in paired:
            return "--"
        p = paired[name][base]
        return str(p["wins"]) + (f" ({p['ties']})" if p["ties"] else "")

    # The two longest roles on two lines each: with them on one the table is wider than
    # the page at any size that is read.
    role_lines = {
        "primary, no id trusted": ("primary,", "no id trusted"),
        "no end state (Q3)": ("no end state", "(Q3)"),
    }
    assert set(role_lines) <= {role for _, role in S5_METHODS}
    rows = []
    for name, role in S5_METHODS:
        m = est[name]
        rows.append(
            [
                tt(name),
                cell_lines(*role_lines[role]) if role in role_lines else role,
                str(m["covered"]),
                _wil(m),
                str(m["unbounded"]),
                _s5_width(c, cond, name),
                f"{m['median_abs_error']:.1f}",
                f"{m['mean_error']:+.1f}".replace("-", "$-$").replace("+", "$+$"),
                against(name, "seq_gap_tail"),
                against(name, "union_count"),
                *(str(other[k][name]["covered"]) for k in others),
            ]
        )
    n = est["ll_sa_hom"]["runs"]
    assert all(m["runs"] == n for m in est.values())
    first = {role: i for i, (_, role) in reversed(list(enumerate(S5_METHODS)))}
    table(
        "study5_s1",
        "@{}llrrrrrrrr" + "r" * len(others) + "@{}",
        [
            "method",
            "role",
            "covered",
            "Wilson 95\\%",
            stack("un-", "bounded"),
            "width",
            stack("abs.", "error"),
            "error",
            stack("vs.", tt("seq_gap"), tt("_tail")),
            stack("vs.", tt("union"), tt("_count")),
            *(tt(k) for k in others),
        ],
        rows,
        f"The {n} runs left of {c['planned_by_condition'][cond]} planned. Covered: runs whose "
        "95\\% interval holds the true count; an interval with no upper end (unbounded) counts "
        "unless its lower end is above the truth. Abs.\\ error: median, in actions; error: "
        "mean, signed. Vs.: runs in which the point is strictly closer to the true count "
        "than that baseline's (ties in brackets, counted as losses). Only the primary "
        "estimator and \\texttt{chapman\\_sa} carry a criterion. Width: median width of the "
        "bounded intervals, computed for this table, not by the registered analysis. Last "
        "columns: runs covered of the "
        + " and ".join(f"{left[k]} left in \\texttt{{{k}}}" for k in others)
        + ", neither with a criterion. "
        + S5_SOURCES,
        compact=True,
        rule_before=(first["no end state (Q3)"], first["baseline"], first["floor"]),
    )


def study5_predictions() -> None:
    v, c = _s5_inputs()
    if not (v and c):
        return placeholder("study5_predictions", S5_VERDICTS)
    p, q, ctl = v["primary"], v["Q3_without_env"], v["control"]
    g, cv, qc = p["gates"], p["coverage"], q["coverage"]
    beside = v["P1_not_in_test_as_uncovered"]
    assert beside["wilson"][0] < 0.90 < beside["wilson"][1], "the row says ``not shown''"
    lo, hi = S5_PREDICTED_SHARE

    def mark(right: bool) -> str:
        return "right" if right else "\\textbf{wrong}"

    def closer(base: str) -> str:
        b = p["paired"][base]
        ties = f" with {b['ties']} ties" if b["ties"] else ""
        return (
            f"closer in {b['wins']} of {b['runs']}{ties}; exact lower bound {b['lower_97_5']:.3f}"
        )

    rows = [
        [
            "gate",
            f"\\texttt{{s1}} is exercised: mean share of actions in no log {lo:.2f} to {hi:.2f}",
            f"{g['mean_union_missed_share']:.3f}; neither gate fires",
            mark(
                not g["not_exercised"]
                and not g["underpowered"]
                and lo <= g["mean_union_missed_share"] <= hi
            ),
        ],
        [
            "P1, coverage",
            "not met: Wilson lower end under 0.90",
            f"the clause passes on {cv['runs']} of the {beside['planned']} planned runs, "
            f"{beside['not_in_test']} set aside; ``not shown'' with those counted as not "
            "covered (P1 in the text)",
            mark(p["P1_clauses"]["coverage"] != "pass"),
        ],
        [
            "P1, unbounded",
            "share of unbounded intervals under 0.05",
            f"{cv['unbounded']} of {cv['runs']}",
            mark(p["P1_clauses"]["unbounded"] == "pass"),
        ],
        [
            "P2, " + tt("seq_gap_tail"),
            "pass",
            closer("seq_gap_tail"),
            mark(p["P2_against"]["seq_gap_tail"] == "pass"),
        ],
        [
            "P2, " + tt("union_count"),
            "pass",
            closer("union_count"),
            mark(p["P2_against"]["union_count"] == "pass"),
        ],
        [
            "Q3",
            "``missed'' on P1 for " + tt("chapman_sa"),
            f"{_of(qc)}, Wilson {_wil(qc)}; coverage reads ``{q['P1_clauses']['coverage']}''",
            mark(q["P1_clauses"]["coverage"] == "missed"),
        ],
        [
            "control",
            "no interval above the truth in " + tt("s0"),
            f"{ctl['false_alarms']['interval_above_truth']} of {ctl['false_alarms']['runs']}",
            mark(ctl["false_alarms"]["interval_above_truth"] == 0),
        ],
        ["\\texttt{s2}", "none made", "described only", "--"],
    ]
    assert p["P1_clauses"]["coverage"] == "pass" and cv["wilson_lo"] >= 0.90, "caption says pass"
    u = v["P1_not_in_test_as_uncovered"]
    table(
        "study5_predictions",
        "@{}l" + wrap("4.9cm") + wrap("7.25cm") + "l@{}",
        ["", "registered prediction", "result", ""],
        rows,
        f"Every result is on the runs left: {cv['runs']} of the {u['planned']} planned "
        f"\\texttt{{s1}} runs ({u['not_in_test']} set aside on integrity) and "
        f"{ctl['coverage']['runs']} of the {c['planned_by_condition']['s0']} planned "
        "\\texttt{s0} runs. The "
        "registration marks the P1 prediction wrong if the coverage clause passes. Source: "
        "\\texttt{artifacts/robustness/study5-verdicts.json}.",
        compact=True,
    )


def study5_pools() -> None:
    v, c = _s5_inputs()
    reg = load(S5_REGISTERED)
    pools = {p: load(f"study5/pools/{p}/pool.json") for p in S5_POOLS}
    if not (v and c and reg and all(pools.values())):
        return placeholder("study5_pools", "study5/pools/*/pool.json")
    cond = v["condition"]
    by_pool = c["by_condition"][cond]["by_pool"]
    shown = ("ll_sa_hom", "trust_trace", "union_count", "union_bound")
    planned = set()
    for p in S5_POOLS:
        pj = pools[p]
        assert not pj["failed_sessions"] and not pj["stopped"], p
        planned.add(sum((r["condition"], r["pool"]) == (cond, p) for r in reg["runs"].values()))
        assert len({by_pool[p][name]["runs"] for name in shown}) == 1, p
    assert len(planned) == 1, planned
    # The two columns of model names were the widest of eleven and held two names between
    # them, so the note carries them. Every method's head stays whole: the test of rule 5
    # finds a table of estimates, and its floors, by their names.
    rows = [
        [
            tt(p),
            str(pools[p]["sessions_recorded"]),
            str(pools[p]["actions_recorded"]),
            f"{pools[p]['hidden_share']:.3f}",
            str(by_pool[p][shown[0]]["runs"]),
            *(str(by_pool[p][name]["covered"]) for name in shown),
        ]
        for p in S5_POOLS
    ]

    def models(p: str) -> str:
        m = pools[p]["models"]
        assert set(m) == {"a", "b"}, p
        if m["a"] == m["b"]:
            return f"{tt(p)}, {tt(m['a'])} on both planes"
        return f"{tt(p)}, {tt(m['a'])} on plane A and {tt(m['b'])} on plane B"

    table(
        "study5_pools",
        "@{}l" + "r" * (4 + len(shown)) + "@{}",
        [
            "pool",
            "sessions",
            "actions",
            "hidden",
            "runs left",
            *(tt(name) for name in shown),
        ],
        rows,
        f"Models: {'; '.join(models(p) for p in S5_POOLS)}. "
        "Actions: ledger actions as recorded. Hidden: one minus the rows the end state holds "
        f"over the actions. Runs left: of the {planned.pop()} \\texttt{{{cond}}} runs planned "
        f"on each pool. Last {len(shown)} columns: runs left whose interval holds the true "
        "count, reported as registered with no criterion; a pool is one model pairing on its "
        "own ticket seeds, and no conclusion is drawn by pool. Sources: \\texttt{pool.json}, "
        "\\texttt{registered.json} and \\texttt{confirm.json} under "
        "\\texttt{artifacts/study5}.",
        compact=True,
    )
