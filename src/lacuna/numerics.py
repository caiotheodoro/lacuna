"""Numerical-toolchain identification and a small behavioural gate (D154).

The scientific estimators in this repository are floating-point programs. Their exact
boundary classification is not: `existence.py` decides that part in rational arithmetic.
The gate here holds that machine-independent structure to hand-computed answers, and
checks that one well-conditioned floating fit converges and stays finite. It does not
show that two machines produce bitwise-identical intervals. It is a small portability
check, not a validation of the statistical model.

`toolchain_report` identifies the parts that can change floating behaviour: Python,
numpy, machine architecture, numpy's build-time BLAS/LAPACK configuration as numpy
reports it, and `OPENBLAS_CORETYPE` when set. No environment variable value beyond that
one is read.
"""

from __future__ import annotations

import math
import os
import platform
from copy import deepcopy
from functools import lru_cache
from typing import Any

import numpy as np

from lacuna.estimators import existence, loglinear
from lacuna.estimators.stratified import stratum_density

# The table of D121/D145. With the W1:W2 interaction its MLE is on the boundary;
# independence is a finite, well-conditioned fit. These facts were proved by hand in
# tests/test_existence.py and are independent of BLAS.
BOUNDARY_TABLE = np.array([0, 0, 0, 130, 279, 0, 0, 289], dtype=np.int64)
INTERIOR_TABLE = np.array([0, 40, 35, 60, 50, 22, 31, 90], dtype=np.int64)


def _numpy_build() -> dict[str, Any]:
    """numpy's own build configuration, reduced to JSON-safe text/numbers/booleans."""
    try:
        config = np.show_config(mode="dicts")
    except (AttributeError, TypeError):
        return {"available": False}
    if not isinstance(config, dict):
        return {"available": False}

    def clean(v: object) -> object:
        if isinstance(v, dict):
            return {str(k): clean(x) for k, x in v.items()}
        if isinstance(v, (list, tuple)):
            return [clean(x) for x in v]
        if isinstance(v, (str, int, float, bool)) or v is None:
            return v
        return str(v)

    deps = config.get("Build Dependencies", {})
    return {
        "available": True,
        "blas": clean(deps.get("blas", {})) if isinstance(deps, dict) else {},
        "lapack": clean(deps.get("lapack", {})) if isinstance(deps, dict) else {},
        "simd": clean(config.get("SIMD Extensions", {})),
    }


def toolchain_report() -> dict[str, Any]:
    """A JSON-safe description of the numerical toolchain, with no secret material."""
    return {
        "python": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "numpy": np.__version__,
        "openblas_coretype": os.environ.get("OPENBLAS_CORETYPE"),
        "numpy_build": _numpy_build(),
        "portability_scope": (
            "structural boundary decisions are exact; floating-point fits and interval "
            "endpoints are not claimed bitwise-portable across Python, numpy, BLAS or CPU"
        ),
    }


@lru_cache(maxsize=1)
def _validate_numerics_cached() -> dict[str, Any]:
    """Run the behavioural gate once and cache the canonical report.

    Every check is boolean and independently named. `ok` is their conjunction. A failure
    means this installation fails even the small stable core of the numerical path; the
    public API then refuses an estimate rather than printing a plausible one.
    """
    cells = existence.boundary_cells(BOUNDARY_TABLE, ((0, 1),))
    keep, cols, estimable = existence._face(3, ((0, 1),), BOUNDARY_TABLE)
    independent = loglinear.fit_conditional(BOUNDARY_TABLE, ())
    density = stratum_density(INTERIOR_TABLE)
    density_finite = False
    if density is not None:
        offset, pmf, tail = density
        density_finite = bool(
            offset >= int(INTERIOR_TABLE[1:].sum())
            and len(pmf)
            and np.all(np.isfinite(pmf))
            and math.isfinite(tail)
            and abs(float(pmf.sum()) + tail - 1.0) <= 1e-9
        )
    reference = existence.best_bic_extended(BOUNDARY_TABLE)
    reference_close = bool(
        abs(reference.point - 823.5017) <= 1e-4
        and reference.lo == 789.0
        and reference.hi == 862.0
        and reference.detail.get("pairs") == [[0, 1]]
    )
    checks = {
        "boundary_cells_exact": cells == (1, 2, 5, 6),
        "hidden_count_finite_exact": existence.hidden_count_status(BOUNDARY_TABLE, ((0, 1),))
        == "finite",
        "hidden_count_zero_exact": existence.hidden_count_status(BOUNDARY_TABLE, ((0, 2),))
        == "zero",
        "reduced_face_exact": (keep, cols, estimable) == ([3, 4, 7], [0, 1, 3], True),
        "interior_fit_converges": bool(
            independent.converged and np.isfinite(independent.bic) and independent.z0 > 0
        ),
        "stratified_density_finite": density_finite,
        "reference_estimate_within_tolerance": reference_close,
    }
    return {
        "ok": all(checks.values()),
        "checks": checks,
        "reference_estimate": {
            "table": [int(x) for x in BOUNDARY_TABLE],
            "expected": {"point": 823.5017, "lo": 789.0, "hi": 862.0, "tolerance": 1e-4},
            "observed": {"point": float(reference.point), "lo": reference.lo, "hi": reference.hi},
        },
        "toolchain": toolchain_report(),
    }


def validate_numerics() -> dict[str, Any]:
    """A deep copy of the cached behavioural-gate report.

    The expensive checks run once, but no caller receives the canonical mutable
    dictionary. This keeps one result from rewriting later public results or reports.
    """
    return deepcopy(_validate_numerics_cached())
