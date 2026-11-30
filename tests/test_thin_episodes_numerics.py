"""What `scripts/thin_episodes.py` records about the arithmetic a run depended on."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np

from lacuna.estimators import Estimate

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("thin_episodes", ROOT / "scripts/thin_episodes.py")
te = importlib.util.module_from_spec(spec)
spec.loader.exec_module(te)


def test_numerics_names_the_interpreter_numpy_and_kernel():
    n = te.numerics()
    assert set(n) == {"python", "numpy", "machine", "system", "blas_kernel"}
    assert n["numpy"] == np.__version__
    # None where numpy is not on OpenBLAS or /proc is absent; a name otherwise.
    assert n["blas_kernel"] is None or (isinstance(n["blas_kernel"], str) and n["blas_kernel"])


def test_numerics_is_the_same_twice_in_one_process():
    assert te.numerics() == te.numerics()


def test_nonconverged_counts_only_the_replicates_an_estimator_flagged():
    inf = float("inf")
    ok = Estimate("ll_bic", 10, 12.0, 10.0, 15.0, {"pairs": []})
    refused = Estimate("ll_bic", 10, inf, 10.0, inf, {"pairs": [], "nonconverged": True})
    capped = Estimate("ll_bic", 10, inf, 10.0, inf, {"unbounded": True})
    rows = [
        (12, {"ll_bic": ok, "union_count": Estimate("union_count", 10, 10.0, 10.0, 10.0)}),
        (12, {"ll_bic": refused, "union_count": Estimate("union_count", 10, 10.0, 10.0, 10.0)}),
        (12, {"ll_bic": capped, "strat_bic": refused}),
    ]
    assert te.nonconverged(rows) == {"ll_bic": 1, "strat_bic": 1}
    assert te.nonconverged(rows[:1]) == {}
