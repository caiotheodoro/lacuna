"""The numerical-toolchain report and behavioural gate (D154)."""

import json
import platform

import numpy as np

from lacuna.numerics import toolchain_report, validate_numerics


def test_toolchain_report_identifies_the_floating_stack_without_secret_material():
    report = toolchain_report()
    assert report["python"] == platform.python_version()
    assert report["numpy"] == np.__version__
    assert report["machine"]
    assert "numpy_build" in report and "portability_scope" in report
    json.dumps(report)  # JSON-safe: no numpy scalar, object or environment dump.
    assert set(report) == {
        "python",
        "python_implementation",
        "platform",
        "machine",
        "numpy",
        "openblas_coretype",
        "numpy_build",
        "portability_scope",
    }


def test_behavioural_gate_passes_on_the_exact_boundary_facts_here():
    report = validate_numerics()
    assert report["ok"] is True
    assert report["checks"] == {
        "boundary_cells_exact": True,
        "hidden_count_finite_exact": True,
        "hidden_count_zero_exact": True,
        "reduced_face_exact": True,
        "interior_fit_converges": True,
        "stratified_density_finite": True,
        "reference_estimate_within_tolerance": True,
    }
    assert report["reference_estimate"]["expected"]["point"] == 823.5017
    assert abs(report["reference_estimate"]["observed"]["point"] - 823.5017) <= 1e-4
    assert report["toolchain"]["numpy"] == np.__version__


def test_the_gate_scope_does_not_claim_bitwise_portability():
    scope = validate_numerics()["toolchain"]["portability_scope"]
    assert "not claimed bitwise-portable" in scope
    assert "structural boundary decisions are exact" in scope
