"""Emit every results table of the paper and the archived drafts from the artifacts.

The paper is paper/lacuna-v1.tex. The long report and the earlier short paper are
paper/archive/lacuna.tex and paper/archive/lacuna-workshop.tex since D118; they are no
longer built, and their tables are still written to paper/tables/ (paper/archive/README.md).

The papers \input{} these files. Nothing in a table is typed by hand: four
figures once were, and four were wrong (D26).

Usage: uv run python scripts/paper_tables.py
Tables whose source artifact does not exist yet are written as a one-line
placeholder that fails the paper build check, so a missing result cannot ship
silently.
"""

from __future__ import annotations

import argparse

from lacuna_paper.bypass import (
    bypass_cf_short,
    bypass_counterfactuals,
    bypass_posthoc,
    bypass_short,
    bypass_verdicts,
)
from lacuna_paper.common import MISSING, OUT
from lacuna_paper.episode_tables import (
    burst_seeds,
    bursts,
    cheaper_canary,
    cheaper_checks,
    controls,
    episode_dispersion,
    interval_comparison,
    linkage_arms,
    linkage_short,
    new_loss,
    outages,
    overdispersion,
    quasi_short,
    session_and_phase,
    transfer,
    transfer_density,
    transfer_mech,
)
from lacuna_paper.sim_tables import (
    auditor,
    configs,
    confirm,
    coupling,
    falsegap,
    falsepos,
    hidden_key,
    hypotheses,
    live,
    mnar,
    mnar_dose,
    mnar_strat,
    power,
    precision,
    sim,
    sim_extra,
    supplement,
    worst,
)
from lacuna_paper.study4 import study4_clustered, study4_runs, study4_short, study4_verdicts
from lacuna_paper.study5 import (
    study5_conditions,
    study5_host,
    study5_pools,
    study5_predictions,
    study5_s1,
    study5_set_aside,
    v1_earlier,
)


def main(argv: list[str] | None = None) -> None:
    argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    ).parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    for fn in (
        sim,
        auditor,
        live,
        coupling,
        worst,
        power,
        confirm,
        hypotheses,
        mnar,
        supplement,
        mnar_strat,
        falsepos,
        sim_extra,
        configs,
        precision,
        mnar_dose,
        hidden_key,
        falsegap,
        transfer,
        transfer_mech,
        bypass_verdicts,
        bypass_posthoc,
        bypass_counterfactuals,
        bypass_cf_short,
        bypass_short,
        transfer_density,
        linkage_arms,
        bursts,
        overdispersion,
        episode_dispersion,
        interval_comparison,
        session_and_phase,
        controls,
        burst_seeds,
        outages,
        linkage_short,
        quasi_short,
        cheaper_checks,
        cheaper_canary,
        new_loss,
        study4_verdicts,
        study4_short,
        study4_runs,
        study4_clustered,
        v1_earlier,
        study5_conditions,
        study5_set_aside,
        study5_host,
        study5_pools,
        study5_s1,
        study5_predictions,
    ):
        fn()
    missing = [p.name for p in OUT.glob("*.tex") if MISSING in p.read_text()]
    print(f"wrote {len(list(OUT.glob('*.tex')))} tables; missing: {missing or 'none'}")


if __name__ == "__main__":
    main()
