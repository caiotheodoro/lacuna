"""The build itself, moved verbatim out of the flat scripts/build_dataset.py."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from lacuna_dataset.build.card import card
from lacuna_dataset.build.constants import (
    ARTIFACTS,
    DOCS,
    LOSS_SIM_SNIPPET,
    OUT,
    ROOT,
    RUNS,
    SHIPPED_DOCS,
    SHIPPED_SCRIPTS,
    SUPPLEMENT,
    BuildError,
)
from lacuna_dataset.build.episodes import (
    build_run,
    build_supplement,
    freeze_commits,
    git_commit,
    helper_unseen,
    plan_run,
    receipt_spend,
    reference_unseen,
    run_meta,
    run_snippet,
    ship_name,
)
from lacuna_dataset.build.results import (
    _copy_results,
    _is_previous_build,
    _write_environment,
    check_local_only_untracked,
    check_results_accounted,
)
from lacuna_dataset.build.study5 import STUDY5_FILE, _dump_jsonl, study5_rows


def build(out: Path = OUT, with_transcripts: bool = False) -> dict:
    """Plan every run, build into a temp dir beside `out`, then swap it in."""
    if out.exists() and not _is_previous_build(out):
        raise BuildError(f"{out} exists and is not a previous build; not touching it")
    episodes_dir = ARTIFACTS / "episodes"
    on_disk = sorted(p.name for p in episodes_dir.iterdir() if p.is_dir())
    for run in on_disk:
        run_meta(run)  # an unknown run fails before anything is read or written
    # Excluded runs are planned only when the supplement draws from them; a
    # derived pool such as confirm-plus-supp has no run fields to plan.
    sources = {run for run, _ in SUPPLEMENT["picks"]}
    plans = {
        run: plan_run(run, episodes_dir / run)
        for run in on_disk
        if RUNS[run]["phase"] != "excluded" or run in sources
    }
    check_results_accounted(ARTIFACTS)
    check_local_only_untracked()
    s5_rows = study5_rows(ARTIFACTS)  # stops here, before anything is written, if it must
    order = [r for r in RUNS if r in on_disk and RUNS[r]["phase"] != "excluded"]
    excluded = [r for r in RUNS if r in on_disk and RUNS[r]["phase"] == "excluded"]

    tmp = Path(tempfile.mkdtemp(prefix=".dataset-build-", dir=out.parent))
    try:
        runs, all_rows = [], {}
        for run in order:
            rows, run_row = build_run(run, episodes_dir / run, plans[run], with_transcripts)
            _dump_jsonl(tmp / "episodes" / f"{ship_name(run)}.jsonl", rows)
            runs.append(run_row)
            all_rows[ship_name(run)] = rows
            if run == "confirm":
                rows, run_row = build_supplement(plans, with_transcripts)
                _dump_jsonl(tmp / "episodes" / f"{SUPPLEMENT['name']}.jsonl", rows)
                runs.append(run_row)
                all_rows[SUPPLEMENT["name"]] = rows
        _dump_jsonl(tmp / "runs.jsonl", runs)
        _dump_jsonl(tmp / STUDY5_FILE, s5_rows)
        results = _copy_results(tmp)
        _write_environment(tmp, sorted({r["env"] for r in runs}))
        (tmp / "docs").mkdir()
        for name in SHIPPED_DOCS:
            shutil.copyfile(DOCS / name, tmp / "docs" / name)
        (tmp / "scripts").mkdir()
        for name in SHIPPED_SCRIPTS:
            shutil.copyfile(ROOT / "scripts" / name, tmp / "scripts" / name)
        (tmp / ".gitattributes").write_text("*.jsonl filter=lfs diff=lfs merge=lfs -text\n")
        sim_output = run_snippet(tmp, LOSS_SIM_SNIPPET)
        reference = run_snippet(tmp)
        if reference_unseen(reference) != helper_unseen(sim_output):
            raise BuildError(
                f"loss_sim's 0.5 line and the hand-rolled draw disagree: {reference!r}"
            )
        (tmp / "README.md").write_text(
            card(
                runs,
                all_rows,
                tmp,
                git_commit(),
                with_transcripts,
                excluded,
                receipt_spend(ARTIFACTS, excluded),
                sim_output,
                freeze_commits(),
            )
        )
        if out.exists():
            old = Path(tempfile.mkdtemp(prefix=".dataset-old-", dir=out.parent))
            out.rename(old / "dataset")
            tmp.rename(out)
            shutil.rmtree(old)
        else:
            tmp.rename(out)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return {
        "runs": order,
        "excluded": excluded,
        "declared_not_on_disk": [r for r in RUNS if r not in on_disk],
        "episodes": {r["run"]: r["episodes"] for r in runs},
        "s5_runs": len(s5_rows),
        "results": results,
    }
