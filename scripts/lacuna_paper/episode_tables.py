"""Episode-level tables, moved verbatim out of the flat scripts/paper_tables.py."""

from __future__ import annotations

from pathlib import Path

from lacuna_paper.common import FLOOR, FLOOR_NOTE, cov, load, placeholder, table, tt, wid


def transfer() -> None:
    h = load("transfer_hypotheses.json")
    d = load("robustness/transfer-precision.json")
    if not (h and d):
        return placeholder("transfer", "robustness/transfer-precision.json")
    rows = []
    for cfg in ("transfer_mid", "transfer_mid_rho100"):
        for lk in ("oracle", "signature"):
            c = d["runs"]["transfer"][f"{cfg}/{lk}"]
            b, i = c["ll_bic"], c["ll_independence"]
            lo, hi = c["ll_bic_coverage_seed_range"]
            rows.append(
                [
                    tt(cfg) if lk == "oracle" else "",
                    lk,
                    f"{b['coverage']:.3f} $\\pm$ {b['coverage_mcse']:.3f}",
                    f"{lo:.2f}--{hi:.2f}",
                    f"{b['bias']:+.2f}",
                    wid(b),
                    cov(i),
                ]
            )
    n = (d["seeds"][1] - d["seeds"][0] + 1) * d["reps_per_seed"]
    table(
        "transfer",
        "llrrrrr",
        ["config", "linkage", tt("ll_bic"), "per seed", "bias", "width", tt("ll_independence")],
        rows,
        f"Infra/ops environment, paid run: {h['episodes']} episodes, N={h['n_true']}. "
        f"{n} replicates per cell ({d['seeds'][1] - d['seeds'][0] + 1} fresh loss seeds), both "
        "linkages on the same random numbers. The registered T1 cell (one seed) is 0.300. "
        "Source: \\texttt{artifacts/robustness/transfer-precision.json}.",
        fit=True,
    )


def transfer_mech() -> None:
    d = load("robustness/transfer-mechanism.json")
    if not d:
        return placeholder("transfer_mech", "robustness/transfer-mechanism.json")
    v = d["runs"]["transfer"]["variants"]
    rows = []
    for k, label in (
        ("signature", "signature everywhere"),
        ("exact (oracle)", "exact everywhere"),
        ("exact for all-W3-visible groups", "exact where W3 saw the whole group"),
        ("exact for all-W3-invisible groups", "exact where W3 saw none of the group"),
        ("exact for mixed groups", "exact where W3 saw part of the group"),
        ("exact for all-W3-invisible and mixed groups", "exact wherever W3 missed any"),
        ("exact for undo tickets (deploy-fail, loadtest, debug)", "exact for undo tickets"),
        ("exact for every other ticket", "exact for all other tickets"),
        (
            "signature plus content digest for send_page, write_runbook",
            "signature plus text digests",
        ),
    ):
        m = v[k]
        rows.append([label, cov(m), f"{m['bias']:+.2f}", f"{m['mean_w1w2_overlap']:.1f}"])
    table(
        "transfer_mech",
        "lrrr",
        ["records matched", "coverage", "bias", "W1\\&W2 overlap"],
        rows,
        f"\\texttt{{ll\\_bic}} at {tt(d['config'])}, paid run, "
        f"{v['signature']['reps']} replicates per variant on the same random numbers. A group is "
        "the set of actions sharing one signature in an episode. "
        "Source: \\texttt{artifacts/robustness/transfer-mechanism.json}.",
    )


def transfer_density() -> None:
    d = load("robustness/transfer-density.json")
    if not d:
        return placeholder("transfer_density", "robustness/transfer-density.json")
    rows = []
    for c in d["cells"].values():
        rows.append(
            [
                str(c["services"]),
                str(c["tickets"]),
                f"{c['invisible_sharing_a_signature_share']:.3f}",
                cov(c["signature"]),
                cov(c["oracle"]),
            ]
        )
    table(
        "transfer_density",
        "rrrrr",
        ["services", "tickets", "colliding", "signature", "oracle"],
        rows,
        f"Scripted agent, {d['episodes_per_cell']} episodes per cell, "
        f"{d['reps_per_seed'] * (d['loss_seeds'][1] - d['loss_seeds'][0] + 1)} replicates. "
        "``colliding'' is the share of W3-invisible actions that share a signature with another "
        "action in the episode. The registered setting is 10 services, 30 tickets. "
        "Source: \\texttt{artifacts/robustness/transfer-density.json}.",
    )


def linkage_arms() -> None:
    d = load("robustness/linkage-arms.json")
    if not d:
        return placeholder("linkage_arms", "robustness/linkage-arms.json")
    arms = ("signature", "digest", "callid", "callid_lastwriter", "oracle")
    rows = []
    for run, cfg, label in (
        ("confirm", "fin_mid", "back-office, financial view"),
        ("confirm-plus-supp", "fin_mid", "same, restored pool"),
        ("confirm", "full_mid", "back-office, full view"),
        ("long-30", "full_sampled", "same, exploratory pool, sampled"),
        ("transfer", "transfer_mid", "infra"),
        ("transfer", "transfer_mid_rho100", "infra, coupled"),
    ):
        cells = [cov(d["cells"][f"{run}/{cfg}/{a}"]["ll_bic"]) for a in arms]
        rows.append([label, tt(cfg)] + cells)
    for run, label in (("confirm", "back-office"), ("transfer", "infra")):
        for score in ("false gap", "coverage"):
            cells = []
            for a in arms:
                vals = [
                    c["ll_bic"]["detects_gap" if score == "false gap" else "coverage"]
                    for k, c in d["cells"].items()
                    if k.startswith(f"{run}/anti") and k.endswith(f"/{a}")
                ]
                cells.append(f"{min(vals):.2f}--{max(vals):.2f}")
            rows.append([f"{label}, nothing hidden" if score == "false gap" else "", score] + cells)
    p, q = d["seeds"]["precise"], d["seeds"]["quick"]
    table(
        "linkage_arms",
        "llrrrrr",
        ["setting", "config / score", "signature", "digest", "call id", "last writer", "exact"],
        rows,
        "Coverage of \\texttt{ll\\_bic} under five ways of building the capture table. "
        "``digest'' keeps the content digest the logs already store; ``call id'' links trace "
        "and gateway by the provider's tool-call id and attaches the env diff by signature; "
        "``last writer'' attaches the env diff's end-state row for an overwritten field to the "
        "latest logged call on it; ``exact'' is the ledger id, which no auditor has. "
        f"Held-out cells: {(p[1] - p[0] + 1) * d['reps_per_seed']} replicates, on loss seeds "
        "different from Table~\\ref{tab:precision}. Nothing-hidden rows: ranges over "
        "exclusive-loss rates 0.2--0.5 (both env views in back-office), "
        f"{(q[1] - q[0] + 1) * d['reps_per_seed']} replicates each. Post hoc. "
        "Source: \\texttt{artifacts/robustness/linkage-arms.json}.",
        fit=True,
    )


def bursts() -> None:
    d = load("robustness/burst-loss.json")
    if not d:
        return placeholder("bursts", "robustness/burst-loss.json")
    rows = []
    for key, label in (
        ("confirm/financial/indep", "back-office, financial view"),
        ("confirm/financial/joint", "same, one outage for both logs"),
        ("confirm/full/indep", "back-office, full view"),
        ("long-30/financial/indep", "back-office exploratory pool"),
        ("transfer/full/indep", "infra"),
    ):
        rows.append([label] + [cov(d["cells"][f"{key}/w{w}"]["ll_bic"]) for w in (1, 2, 3, 6, 12)])
    table(
        "bursts",
        "lrrrrr",
        ["loss", "$w=1$", "2", "3", "6", "12"],
        rows,
        "Coverage of \\texttt{ll\\_bic} when each block of $w$ consecutive actions is dropped "
        f"with probability {d['p_drop']}; $w=1$ is per-record loss. Exact matching, "
        f"{(d['seeds'][1] - d['seeds'][0] + 1) * d['reps_per_seed']} replicates per cell. "
        "Exploratory. Source: \\texttt{artifacts/robustness/burst-loss.json}.",
    )


def overdispersion() -> None:
    d = load("robustness/overdispersion.json")
    if not d:
        return placeholder("overdispersion", "robustness/overdispersion.json")
    rows = []
    for key, label in (
        ("heldout/confirm/fin_mid/oracle", "per-record loss, \\texttt{fin\\_mid}"),
        ("heldout/confirm/fin_mid_rho100/oracle", "coupled, \\texttt{fin\\_mid\\_rho100}"),
        ("heldout/transfer/transfer_mid/oracle", "infra, \\texttt{transfer\\_mid}"),
        ("heldout/transfer/transfer_mid_rho100/oracle", "infra, coupled"),
        ("burst/confirm/financial/indep/w3", "bursts, $w = 3$"),
        ("burst/confirm/financial/indep/w12", "bursts, $w = 12$"),
        ("burst/long-30/financial/indep/w12", "bursts, $w = 12$, exploratory pool"),
        ("burst/transfer/full/indep/w12", "bursts, $w = 12$, infra"),
        ("burst/confirm/financial/joint/w12", "joint bursts, $w = 12$"),
        ("mnar/confirm/op_x1.2/oracle", "action-dependent, 1.2$\\times$"),
        ("heldout/confirm/fin_mid/signature", "per-record, signature matching"),
    ):
        c = d["cells"][key]
        cells = [label, f"{c['mean_phi']:.1f}"]
        for e in ("ll_bic", "ll_bic_qp", "ll_independence", "ll_independence_qp"):
            cells.append(f"{cov(c[e])} ({wid(c[e])})")
        rows.append(cells)
    table(
        "overdispersion",
        "lrrrrr",
        [
            "loss",
            "$\\hat\\phi$",
            tt("ll_bic"),
            "quasi",
            tt("ll_independence"),
            "quasi",
        ],
        rows,
        "Coverage (mean width) of the plain profile interval and the quasi-Poisson one, whose "
        "likelihood-ratio cutoff is scaled by the Pearson dispersion $\\hat\\phi$ of the "
        "selected model (for \\texttt{ll\\_bic}) or of the independence model. "
        "$\\hat\\phi$ shown is the selected model's mean. Back-office unless marked; exact "
        f"matching unless marked; {(d['seeds'][1] - d['seeds'][0] + 1) * d['reps_per_seed']} "
        "replicates per row, on loss seeds different from Table~\\ref{tab:bursts}. Post hoc. "
        "Source: \\texttt{artifacts/robustness/overdispersion.json}.",
        fit=True,
    )


def episode_dispersion() -> None:
    d = load("robustness/episode-dispersion.json")
    if not d:
        return placeholder("episode_dispersion", "robustness/episode-dispersion.json")
    rows = []
    for key, label in (
        ("perrecord/confirm/fin_mid/oracle", "per-record, \\texttt{fin\\_mid}"),
        ("perrecord/transfer/transfer_mid/oracle", "per-record, infra"),
        ("coupled/confirm/fin_mid_rho50/oracle", "half coupled"),
        ("coupled/confirm/fin_mid_rho100/oracle", "fully coupled"),
        ("coupled/transfer/transfer_mid_rho100/oracle", "fully coupled, infra"),
        ("burst/confirm/financial/indep/w3", "bursts, $w = 3$"),
        ("burst/confirm/financial/indep/w12", "bursts, $w = 12$"),
        ("burst/long-30/financial/indep/w12", "bursts, $w = 12$, exploratory pool"),
        ("burst/transfer/full/indep/w12", "bursts, $w = 12$, infra"),
        ("burst/confirm/financial/joint/w12", "one outage for both logs, $w = 12$"),
        ("burst/transfer/full/indep/w12/signature", "bursts, infra, signature matching"),
        ("small/confirm/burst_w12/k8", "bursts, 8-episode audit"),
        ("mnar/confirm/op_x1.2/oracle", "action-dependent, 1.2$\\times$"),
        ("perrecord/transfer/transfer_mid/signature", "per-record, infra, signature matching"),
    ):
        c = d["cells"][key]
        cells = [label, f"{c['mean_phi_hom']:.1f}"]
        for e in ("ll_bic", "ll_independence_qp", "ll_qbic_hom"):
            cells.append(f"{cov(c[e])} ({wid(c[e])})")
        cells.append(f"{c['ll_qbic_hom']['detects_gap']:.2f}")
        rows.append(cells)
    table(
        "episode_dispersion",
        "lrrrrr",
        [
            "loss",
            "$\\hat\\phi_{\\mathrm{ep}}$",
            tt("ll_bic"),
            "quasi, indep.",
            "quasi, episodes",
            "gap",
        ],
        rows,
        "Coverage (mean width) of the plain interval; of the quasi-Poisson interval with its "
        "dispersion from the independence fit; and of the interval whose dispersion "
        "$\\hat\\phi_{\\mathrm{ep}}$ comes from variation between episodes, used both to select "
        "the model (QBIC) and to scale the cutoff. ``gap'' is that interval's gap detection. "
        "Back-office unless marked, exact matching unless marked, "
        f"{(d['seeds'][1] - d['seeds'][0] + 1) * d['reps_per_seed']} replicates per row. Post hoc. "
        "Source: \\texttt{artifacts/robustness/episode-dispersion.json}.",
        fit=True,
    )


def interval_comparison() -> None:
    d = load("robustness/interval-comparison.json")
    if not d:
        return placeholder("interval_comparison", "robustness/interval-comparison.json")
    rows = []
    for key, label in (
        ("perrecord/confirm", "per-record"),
        ("perrecord/long-60", "per-record, long-60"),
        ("perrecord/backoffice+infra/full", "per-record, both environments pooled"),
        ("coupled/confirm/rho100", "fully coupled"),
        ("burst/confirm/w12", "bursts, $w = 12$"),
        ("burst/long-60/w12", "bursts, $w = 12$, long-60"),
        ("burst/transfer/w12", "bursts, $w = 12$, infra"),
        ("joint/confirm/w12", "one outage for both logs"),
        ("joint/long-60/w12", "one outage for both logs, long-60"),
        ("burst/confirm/full/w12", "bursts, full view, little hidden"),
        ("session/both/confirm", "session-level rates, both logs"),
        ("session/shared/confirm/full", "session quality shared by all three"),
        ("session/shared/transfer/full", "same, infra"),
    ):
        c = d["cells"][key]
        cells = [label, f"{c['mean_phi_ep']:.1f}"]
        for e in ("ll_bic", "ll_qbic_hom", "ll_bic_hom"):
            cells.append(f"{cov(c[e])} ({wid(c[e])}, {c[e]['detects_gap']:.2f})")
        rows.append(cells)
    table(
        "interval_comparison",
        "lrrrr",
        ["loss", "$\\hat\\phi_{\\mathrm{ep}}$", tt("ll_bic"), tt("ll_qbic_hom"), tt("ll_bic_hom")],
        rows,
        "Coverage (mean width, gap detection). \\texttt{ll\\_qbic\\_hom} selects the model by "
        "QBIC on the between-episode dispersion $\\hat\\phi_{\\mathrm{ep}}$ and scales the "
        "cutoff by it; \\texttt{ll\\_bic\\_hom} keeps \\texttt{ll\\_bic}'s model and only "
        "scales the cutoff, so it never covers less than \\texttt{ll\\_bic}. "
        "Back-office financial view unless marked, exact matching, "
        f"{(d['seeds'][1] - d['seeds'][0] + 1) * d['reps_per_seed']} replicates per row. Post hoc. "
        "Source: \\texttt{artifacts/robustness/interval-comparison.json}.",
        fit=True,
    )


def session_and_phase() -> None:
    d = load("robustness/session-and-phase.json")
    if not d:
        return placeholder("session_and_phase", "robustness/session-and-phase.json")
    rows = []

    def fmt(m):
        return f"{cov(m)} ({wid(m)}, {m['detects_gap']:.2f})"

    for key, label in (
        ("phase/long-60/actual", "bursts, long-60, actual order"),
        ("phase/long-60/shuffled", "same, action order shuffled"),
        ("phase/long-120/actual", "bursts, long-120, actual order"),
        ("phase/long-120/shuffled", "same, action order shuffled"),
        ("outage/confirm/indep", "whole-session outages"),
        ("outage/long-60/indep", "same, long-60"),
        ("outage/transfer/joint", "same, joint, infra"),
    ):
        c = d["cells"][key]
        rows.append(
            [label, f"{c['ll_bic']['hidden']:.1f}", fmt(c["ll_bic"]), fmt(c["ll_bic_hom"]), "", ""]
        )
    for key, label in (
        ("shared/confirm", "session quality shared by all three"),
        ("shared/transfer", "same, infra"),
    ):
        c = d["cells"][key]
        rows.append(
            [
                label,
                f"{c['ll_bic']['hidden']:.1f}",
                fmt(c["ll_bic"]),
                fmt(c["ll_bic_hom"]),
                fmt(c["lc_gated"]),
                fmt(c["tier_bic"]),
            ]
        )
    n = (d["seeds"][1] - d["seeds"][0] + 1) * d["reps_per_seed"]
    n_slow = (d["seeds_slow"][1] - d["seeds_slow"][0] + 1) * d["reps_per_seed"]
    table(
        "session_and_phase",
        "lrrrrr",
        ["loss", "hidden", tt("ll_bic"), tt("ll_bic_hom"), tt("lc_gated"), tt("tier_bic")],
        rows,
        "Coverage (mean width, gap detection). Bursts are blocks of 12; ``shuffled'' permutes "
        "the order of actions inside each episode before the blocks fall. A whole-session "
        "outage drops a log for a whole episode with probability one half. "
        "\\texttt{tier\\_bic} ranks episodes by how many actions the logs saw and stratifies "
        f"on six tiers. Exact matching; {n} replicates per row, {n_slow} for the last two. "
        "Post hoc. Source: \\texttt{artifacts/robustness/session-and-phase.json}.",
        fit=True,
    )


def controls() -> None:
    d = load("robustness/final-controls.json")
    if not d:
        return placeholder("controls", "robustness/final-controls.json")
    rows = []

    def fmt(m):
        return f"{cov(m)} ({m['bias']:+.1f})"

    for run, label in (
        ("confirm", "confirmatory pool"),
        ("long-60", "long-60"),
        ("long-120", "long-120"),
        ("transfer", "infra"),
    ):
        cells = [label]
        for mode in ("actual", "visperm", "shuffle"):
            cells.append(fmt(d["cells"][f"burst/{run}/{mode}"]["ll_bic"]))
        cells.append(cov(d["cells"][f"burst/{run}/actual"]["ll_bic_hom"]))
        rows.append(cells)
    table(
        "controls",
        "lrrrr",
        [
            "bursts, $w = 12$",
            "actual",
            "diff's view permuted",
            "order shuffled",
            tt("ll_bic_hom") + ", actual",
        ],
        rows,
        "Coverage (bias) of \\texttt{ll\\_bic} under blocks of 12 lost actions, with the "
        "episode as recorded; with which actions the env diff sees permuted across the "
        "episode, order kept; and with the order of actions shuffled. Infra has no configured "
        "view, so its permuted column differs from the actual one only by random draws. "
        "Exact matching, "
        f"{(d['seeds'][1] - d['seeds'][0] + 1) * d['reps_per_seed']} replicates per cell, on "
        "loss seeds different from the burst sweep and the interval comparison. "
        "Post hoc. Source: \\texttt{artifacts/robustness/final-controls.json}.",
        fit=True,
    )


def burst_seeds() -> None:
    """One burst cell, ll_bic at w = 12, on every disjoint loss-seed set that ran it."""
    # Whole paths, so scripts/floor_report.py reads this table's sources as these five
    # files and not as every artifact under robustness/.
    sources = (
        "robustness/burst-loss.json",
        "robustness/overdispersion.json",
        "robustness/episode-dispersion.json",
        "robustness/interval-comparison.json",
        "robustness/final-controls.json",
    )
    cols = []  # (name, seeds, reps, confirm, long30, infra)
    for rel in sources:
        name = Path(rel).stem
        d = load(rel)
        if not d:
            return placeholder("burst_seeds", rel)
        c = d["cells"]
        long30 = None
        if name == "burst-loss":
            conf, long30, infra = (
                c["confirm/financial/indep/w12"],
                c["long-30/financial/indep/w12"],
                c["transfer/full/indep/w12"],
            )
        elif name in ("overdispersion", "episode-dispersion"):
            conf = c["burst/confirm/financial/indep/w12"]
            long30 = c["burst/long-30/financial/indep/w12"]
            infra = c["burst/transfer/full/indep/w12"]
        elif name == "interval-comparison":
            conf, infra = c["burst/confirm/w12"], c["burst/transfer/w12"]
        else:
            conf, infra = c["burst/confirm/actual"], c["burst/transfer/actual"]
        lo, hi = d["seeds"]
        cols.append(
            (
                name,
                f"{lo}--{hi}",
                (hi - lo + 1) * d["reps_per_seed"],
                conf["ll_bic"]["coverage"],
                None if long30 is None else long30["ll_bic"]["coverage"],
                infra["ll_bic"]["coverage"],
            )
        )

    def f(x):
        return "--" if x is None else f"{x:.3f}"

    rows = [[tt(n) + "\\texttt{.json}", sd, str(r), f(a), f(b), f(c)] for n, sd, r, a, b, c in cols]

    def span(i):
        v = [c[i] for c in cols if c[i] is not None]
        return f"{min(v):.3f}--{max(v):.3f}"

    rows.append(["range", "", "", span(3), span(4), span(5)])
    table(
        "burst_seeds",
        "llrrrr",
        ["artifact", "loss seeds", "replicates", "back-office", "back-office, long-30", "infra"],
        rows,
        "Coverage of \\texttt{ll\\_bic} at $w = 12$ under blocks of consecutive lost actions, "
        "exact matching, on every disjoint set of loss "
        "seeds that ran the cell. Back-office has the financial view; infra has no "
        "configured view. Only the first three ran \\texttt{long-30}. The first row is "
        "Table~\\ref{tab:bursts}. Post hoc.",
        fit=True,
    )


def outages() -> None:
    d = load("robustness/final-controls.json")
    if not d:
        return placeholder("outages", "robustness/final-controls.json")
    rows = []
    for mode, label in (
        ("gateway_trace", "gateway and trace, independently"),
        ("all_three_independent", "all three, independently"),
        ("gateway_with_diff", "gateway with the diff, trace independent"),
        ("bad_session", "bad sessions hit all three"),
        ("cascade", "cascade, gateway to trace to diff"),
        ("all_three_together", "all three together"),
    ):
        cells = [label]
        for run in ("confirm", "transfer"):
            c = d["cells"][f"outage/{run}/{mode}"]
            cells.append(f"{cov(c['ll_bic'])} / {cov(c['ll_bic_hom'])}")
        rows.append(cells)
    table(
        "outages",
        "lrr",
        ["logs down for a whole session", "back-office", "infra"],
        rows,
        "Coverage of \\texttt{ll\\_bic} / \\texttt{ll\\_bic\\_hom} when logs are down for whole "
        "sessions. Exact matching, "
        f"{(d['seeds'][1] - d['seeds'][0] + 1) * d['reps_per_seed']} replicates per cell. "
        "Post hoc. Source: \\texttt{artifacts/robustness/final-controls.json}.",
    )


def quasi_short() -> None:
    d = load("robustness/interval-comparison.json")
    if not d:
        return placeholder("quasi_short", "robustness/interval-comparison.json")
    rows = []
    for key, label in (
        ("perrecord/confirm", "per-record, back-office"),
        ("perrecord/backoffice+infra/full", "per-record, both pooled"),
        ("burst/confirm/w12", "bursts, back-office"),
        ("burst/long-60/w12", "bursts, long-60"),
        ("burst/transfer/w12", "bursts, infra"),
        ("session/shared/confirm/full", "shared session quality"),
    ):
        c = d["cells"][key]
        row = [label]
        for name in ("ll_bic", "ll_bic_hom", "ll_qbic_hom"):
            e = c[name]
            row.append(f"{e['coverage']:.3f} ({e['mean_width']:.1f})")
        row.append(f"{c['ll_bic_hom']['detects_gap']:.2f}")
        rows.append(row)
    table(
        "quasi_short",
        "lrrrr",
        ["", tt("ll_bic"), "interval only", "selection too", "gap, interval only"],
        rows,
        "Coverage (mean width) of the plain interval and of two quasi-likelihood corrections: "
        "widening BIC's interval, and also using the dispersion to select the model. Last "
        "column: gap detection of the interval-only version. ``both pooled'' fits back-office "
        "and infra together under the full view; under shared session quality each episode "
        "draws one loss rate, uniform on 0.1--0.9, shared by all three logs. Exact matching, "
        "1000 replicates per cell, loss seeds differ from Table~\\ref{tab:controls}. Post hoc. "
        "Source: \\texttt{artifacts/robustness/interval-comparison.json}.",
    )


def linkage_short() -> None:
    d = load("robustness/linkage-arms.json")
    if not d:
        return placeholder("linkage_short", "robustness/linkage-arms.json")
    arms = ("signature", "callid", "oracle")
    rows = []
    for run, cfg, label in (
        ("confirm", "fin_mid", "back-office, registered view"),
        ("confirm", "full_mid", "back-office, full view"),
        ("transfer", "transfer_mid", "infra"),
    ):
        rows.append([label] + [cov(d["cells"][f"{run}/{cfg}/{a}"]["ll_bic"]) for a in arms])
    for run, view, label in (
        ("confirm", "_financial", "back-office, registered view"),
        ("confirm", "_full", "back-office, full view"),
        ("transfer", "", "infra"),
    ):
        cells = []
        for a in arms:
            vals = [
                c["ll_bic"]["detects_gap"]
                for k, c in d["cells"].items()
                if k.startswith(f"{run}/anti") and k.endswith(f"{view}/{a}")
            ]
            cells.append(f"{max(vals):.2f}")
        rows.append([f"false gaps, {label}"] + cells)
    table(
        "linkage_short",
        "lrrr",
        ["", "signature", "shared call id", "exact"],
        rows,
        "Top: coverage of \\texttt{ll\\_bic} under three linkages, per-record loss; the "
        "full-view row is not a held-out configuration. Bottom: the worst share of replicates "
        "claiming a gap when nothing is hidden, over exclusive-loss rates 0.2--0.5. Loss seeds "
        "differ from Table~\\ref{tab:precision}. Post hoc. "
        "Source: \\texttt{artifacts/robustness/linkage-arms.json}.",
    )


def cheaper_checks() -> None:
    d = load("robustness/baselines.json")
    if not d:
        return placeholder("cheaper_checks", "robustness/baselines.json")
    cols = (
        *((k, tt(k)) for k in FLOOR),
        ("ll_bic", tt("ll_bic")),
        ("chapman_w1w3", "Chapman W1$\\times$W3"),
        ("chapman_w1w2", "Chapman W1$\\times$W2"),
        ("seq_gap", "max sequence"),
        ("seq_gap_tail", "sequence, tail-corrected"),
        ("canary_joint@episode_mix", "canaries, $k = 5$"),
    )
    rows = []
    for key, label in (
        ("per_record", "per-record loss"),
        ("coupled_rho100", "trace and gateway fully coupled"),
        ("mnar_op_x1.2", "loss on unseen operations, 1.2 times"),
        ("mnar_op_x1.8", "loss on unseen operations, 1.8 times"),
        ("hidden_key_x1.8", "every third action lost, 1.8 times"),
        ("burst_w12", "bursts, $w = 12$"),
        ("shared_quality_fin", "session quality shared by all three"),
        ("bypass_b0.05/fin_mid", "gateway-only bypass, 5\\% of actions"),
        ("bypass_b0.2/fin_mid", "gateway-only bypass, 20\\% of actions"),
    ):
        cell = d["cells"][key]["linkage"]["oracle"]["estimators"]
        row = [label]
        for est, _ in cols:
            if est == "canary_joint@episode_mix" and key == "hidden_key_x1.8":
                est = "canary_joint@inside_key"
            if est not in cell:
                row.append("--")
                continue
            m = cell[est]
            row.append(f"{cov(m)} ({wid(m)})")
        rows.append(row)
    table(
        "cheaper_checks",
        "lrrrrrrrrr",
        ["loss"] + [c for _, c in cols],
        rows,
        "Coverage (mean width), back-office, exact matching, "
        f"{d['cells']['per_record']['reps']} replicates per row (loss seeds "
        f"{d['seeds'][0]}--{d['seeds'][1]}), the confirmatory episodes resampled with "
        "replacement. Financial env view, except the every-third-action row, which uses "
        "the full view. The sequence number is the action's position in the gateway's "
        "complete log, assumed never lost. Canaries are $k$ known actions per episode with "
        "the real operation mix, thinned by the same loss draw; each has a record for all "
        "three witnesses before loss (inside the loss key in the third-action row). Canaries "
        "were not run with bypass. The bypass rows drop gateway records only, whereas in the "
        "live bypass environment the trace misses those actions too, so they say nothing "
        "about \\texttt{ll\\_bic} under real bypass. Post hoc. "
        + FLOOR_NOTE
        + "Source: \\texttt{artifacts/robustness/baselines.json}.",
        fit=True,
    )


def cheaper_canary() -> None:
    d = load("robustness/baselines.json")
    if not d:
        return placeholder("cheaper_canary", "robustness/baselines.json")
    ref = "ll_bic@canary_world"
    rows = []
    for key, est, label in (
        ("per_record_k1", "canary_joint@episode_mix", "per-record, $k = 1$"),
        ("per_record_k2", "canary_joint@episode_mix", "per-record, $k = 2$"),
        ("per_record", "canary_joint@episode_mix", "per-record, $k = 5$"),
        ("per_record_k10", "canary_joint@episode_mix", "per-record, $k = 10$"),
        ("per_record_k20", "canary_joint@episode_mix", "per-record, $k = 20$"),
        ("mnar_op_x1.8", "canary_joint@episode_mix", "1.8 times, matched mix"),
        ("mnar_op_x1.8", "canary_joint@uniform_mix", "1.8 times, uniform mix"),
        ("hidden_key_x1.8", "canary_joint@inside_key", "third-action loss, canaries in the key"),
        ("hidden_key_x1.8", "canary_joint@outside_key", "third-action loss, canaries outside it"),
    ):
        cell = d["cells"][key]["linkage"]["oracle"]["estimators"]
        row = [label]
        for name in (est, ref):
            m = cell[name]
            row.append(f"{cov(m)} ({wid(m)}, {m['detects_gap']:.2f})")
        rows.append(row)
    table(
        "cheaper_canary",
        "lrr",
        ["canaries", "canary estimate", tt("ll_bic") + ", same draw"],
        rows,
        "Coverage (mean width, gap detection), exact matching, 500 replicates per row, $k$ "
        "canaries per episode. The matched mix draws canaries from the episode's own "
        "operations, the uniform mix draws each operation equally, and canaries outside the "
        "key sit on actions the loss rule does not touch. Post hoc. "
        "Source: \\texttt{artifacts/robustness/baselines.json}.",
    )


NEW_LOSS_ROWS = (
    ("drift/0.4", "loss rate ramps over the episode, slope 0.4", True),
    ("drift/0.8", "loss rate ramps over the episode, slope 0.8", True),
    ("dup/trace/0.05", "5\\% duplicate lines, trace", True),
    ("dup/gateway/0.05", "5\\% duplicate lines, gateway", True),
    ("dup/env/0.05", "5\\% duplicate rows, env diff", True),
    ("dup/all/0.05", "5\\% duplicates, all three", True),
    ("phantom_forged/all/0.02", "2\\% forged phantoms, all three", False),
    ("phantom_forged/all/0.05", "5\\% forged phantoms, all three", False),
    ("phantom_clone/all/0.02", "2\\% cloned phantoms, all three", False),
    ("phantom_clone/all/0.05", "5\\% cloned phantoms, all three", False),
    ("reorder/swap0.5+jitter10", "reordered lines", True),
)


def new_loss() -> None:
    d = load("robustness/new-loss.json")
    if not d:
        return placeholder("new_loss", "robustness/new-loss.json")
    rows = []
    for key, label, exact_ok in NEW_LOSS_ROWS:
        c = d["cells"][f"confirm/fin_mid/{key}"]
        row = [label]
        for arm in ("oracle", "signature", "callid"):
            row.append(cov(c[arm]["ll_bic"]) if (arm != "oracle" or exact_ok) else "--")
        row.append(f"{c['signature']['ll_bic']['bias']:+.0f}")
        rows.append(row)
    table(
        "new_loss",
        "lrrrr",
        ["mechanism", "exact", "signature", "call id", "bias, signature"],
        rows,
        "Coverage of \\texttt{ll\\_bic}, back-office \\texttt{fin\\_mid}, by linkage, "
        "1000 replicates per row. Rates are per line written. Exact matching ignores "
        "records without a ledger id, so it is not an arm for phantoms. In the drift "
        "rows the trace's and the gateway's drop rate runs linearly from (1 - slope) to "
        "(1 + slope) times its mean over the episode, so the average loss is unchanged. "
        "The reordered row is one of five reorder settings; every arm shown is identical "
        "across all five. Post hoc. "
        "Source: \\texttt{artifacts/robustness/new-loss.json}.",
    )
