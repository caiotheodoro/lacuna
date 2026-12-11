#!/usr/bin/env python3
"""Thin entry point: the code is in scripts/lacuna_dataset/ (issue #13). Importing or
running this module is unchanged; every re-exported name is listed explicitly."""
# ruff: noqa: F401 E402

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_dataset import (
    card as card,
)  # the one import the card check parses for  (the one import the card check parses for)
from lacuna_dataset.check.constants import (
    ARTIFACTS,
    BANNER,
    CARD_FRONT_BUDGET,
    CARD_WORD_BUDGET,
    CAVEAT_REFS,
    DATASET,
    DETAILS,
    DIAGNOSTIC_RUNS,
    EXPECTED_ENV,
    EXPECTED_PHASES,
    FREEZES,
    HOLDS_HEADER,
    L2_PARAGRAPH_SHA256,
    LOCAL_ONLY_DIRS,
    MAX_HOLDS_ROWS,
    NOT_SHIPPED,
    NOT_SHIPPED_DOCS,
    NULLABLE,
    POST_REVISION_NOT_SHIPPED,
    PREREG_TAGS,
    PREREGISTRATIONS,
    RUN_PINS,
    S5_ESTIMATORS,
    S5_FEATURES,
    S5_NULLABLE,
    S5_SET_ASIDE_KINDS,
    SHIPPED_AS,
    SHIPPED_DOCS,
    SHIPPED_RESULTS,
    STUDY4_RESULTS,
    STUDY5_FREEZE,
    STUDY5_PHASE,
    STUDY5_POOLS,
    STUDY5_PREREG,
    STUDY5_PREREG_SHA256,
    STUDY5_PREREG_TAG,
    SUPPLEMENT_PHASE,
    source_run,
)
from lacuna_dataset.check.figures import check_study4
from lacuna_dataset.check.privacy import check_privacy, privacy_findings, reasoning_findings
from lacuna_dataset.check.results import check_results, table_rows
from lacuna_dataset.check.runs import bypassed_flags, infer_tickets
from lacuna_dataset.check.study5 import (
    check_study5,
    check_study5_rows,
    finite_or_none,
    largest_design_effect,
    set_aside_kinds,
    study5_expected_rows,
    study5_problems,
    wilson,
)
from lacuna_dataset.check.types import row_type_problems
from lacuna_dataset.check.util import last_commit, tracked_local_only
from lacuna_dataset.check.validate import check_loads, main, report, schema_matches, validate

if __name__ == "__main__":
    sys.exit(main())
