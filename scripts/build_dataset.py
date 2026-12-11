#!/usr/bin/env python3
"""Thin entry point: the code is in scripts/lacuna_dataset/ (issue #13). Importing or
running this module is unchanged; every re-exported name is listed explicitly."""
# ruff: noqa: F401 E402

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lacuna_dataset.build.build import build
from lacuna_dataset.build.card import card
from lacuna_dataset.build.cli import main
from lacuna_dataset.build.constants import (
    _POST_REVISION,
    ARTIFACTS,
    BYPASS_PHASE,
    DIAGNOSTIC_RUNS,
    ENVS,
    LOSS_SIM_SNIPPET,
    NOT_SHIPPED,
    NOT_SHIPPED_DOCS,
    PHASES,
    PREREG_TAGS,
    PREREGISTRATIONS,
    REPO,
    RUNS,
    SHIPPED_AS,
    SHIPPED_DOCS,
    SHIPPED_RESULTS,
    STUDY5_PHASE,
    STUDY5_POOLS,
    STUDY5_PREREG_TAG,
    SUPPLEMENT,
    SUPPLEMENT_PHASE,
    BuildError,
    UnknownRun,
)
from lacuna_dataset.build.episodes import (
    build_run,
    bypassed_ids,
    fmt_usd,
    freeze_commit,
    git_commit,
    helper_unseen,
    plan_run,
    receipt_spend,
    redact,
    reference_unseen,
    resolve,
    run_meta,
    run_snippet,
    ship_name,
    spend_summary,
)
from lacuna_dataset.build.results import (
    LOCAL_ONLY_DIRS,
    check_local_only_untracked,
    check_results_accounted,
    is_local_only,
    result_artifacts,
    tracked_artifacts,
)
from lacuna_dataset.build.sections import _bypass, _linkage, _robustness, _study5, _transfer
from lacuna_dataset.build.study5 import S5_SET_ASIDE, finite_or_none, set_aside_kinds, study5_rows

if __name__ == "__main__":
    main()
