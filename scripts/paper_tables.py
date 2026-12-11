#!/usr/bin/env python3
"""Thin entry point: the code is in scripts/lacuna_paper/ (issue #13). Importing
or running this module is unchanged: every name importers used is re-exported."""

from __future__ import annotations

import sys
from pathlib import Path

# Loaded by file path in the tests as often as run as a script, and the package
# beside this file is importable only with scripts/ on the path.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from lacuna_paper.cli import main as main  # noqa: E402
from lacuna_paper.common import OUT as OUT  # noqa: E402
from lacuna_paper.study4 import study4_verdicts as study4_verdicts  # noqa: E402
from lacuna_paper.study5 import (  # noqa: E402
    S5_POOLS as S5_POOLS,
)
from lacuna_paper.study5 import (
    failure_map_rows as failure_map_rows,
)
from lacuna_paper.study5 import (
    study5_host as study5_host,
)
from lacuna_paper.study5 import (
    study5_results_rows as study5_results_rows,
)
from lacuna_paper.study5 import (
    study5_set_aside as study5_set_aside,
)

if __name__ == "__main__":
    main()
