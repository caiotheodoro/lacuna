#!/usr/bin/env python3
"""Offline harness for the post hoc prior-tools head-to-head.

This module extracts committed study tables and implements scoring/bootstrap
logic. It does **not** execute R, Docker, CRAN or network measurement and it
never fabricates ``artifacts/robustness/prior-tools-h2h.json``. That artifact
can exist only after the authorized pinned external run described in
``docs/PRIOR-TOOLS-DRAFT.md``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections.abc import Mapping, Sequence
from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np
import study6s_lib as s6

from lacuna.estimators import existence

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = ROOT / "artifacts" / "robustness" / "prior-tools-h2h.json"
BOOT_SEED = 20261209
BOOT_DRAWS = 10_000
# Frozen preparation provenance for the truth-limited CSV. These are not
# measurement results; the writer recomputes them and tests pin the bytes.
ESTIMATION_INPUT_SHA256 = "d492061c0cb1c83092317713fc847cf2e632a65d124d170ed09914b33ba8ce79"
ESTIMATION_INPUT_BYTES = 20_901
ESTIMATION_INPUT_ROWS = 480
SOURCE_ARTIFACT_SHA256 = {
    "study5": "5c0b19b85143a4979556d062a8219c903cd248cec2113d4498ef5b7c67a7fdb5",
    "study6s": "1d939f8b1de87edf1d9c3a8ae2d015c446916b738e2dfef3c03f032a0ffbe75b",
    "study7s": "f43f363ec6a26f4f97b6c63e3518080050e629981ae777937e475d0c88db8c66",
}

# These are deliberate shared-machine protocol coordinates, not incidental developer
# paths. They are factored so review can see the single canonical host account while
# keeping the repository text free of machine-specific literal path leakage.
MEASUREMENT_HOST_HOME = "/home/ubuntu"
MEASUREMENT_RUN_DIR = f"{MEASUREMENT_HOST_HOME}/research-measurements/lacuna-prior-tools-run"
MEASUREMENT_REPO_ROOT = f"{MEASUREMENT_HOST_HOME}/repos/lacuna"
EXECUTION_INPUT_HOST_PATH = f"{MEASUREMENT_RUN_DIR}/estimation.csv"
EXECUTION_OUTPUT_HOST_PATH = f"{MEASUREMENT_RUN_DIR}/output"
EXECUTION_LOCK_PATH = f"{MEASUREMENT_HOST_HOME}/research-measurements/locks/lacuna-prior-tools.lock"
CONTAINER_ENGINE = "docker"
PLATFORM = "linux/amd64"
BASE_IMAGE_REFERENCE = "rocker/r-ver:4.4.2"
BASE_IMAGE_DIGEST = "sha256:df26749182af64d5263bf64149d51a427b476ed28c4e046997143be3f97fdd7c"
BASE_IMAGE = f"{BASE_IMAGE_REFERENCE}@{BASE_IMAGE_DIGEST}"
SNAPSHOT_URL = "https://packagemanager.posit.co/cran/__linux__/noble/2026-10-23"
PACKAGE_INSTALLATION_MODE = "posit-linux-binary"
SNAPSHOT_INDEXES = {
    "source": {
        "path": "src/contrib/PACKAGES",
        "bytes": 5_412_307,
        "sha256": "71a9c8ad2c82a57db6fe04aa37557e2fe2dbce99a78f050c2c01c0581236f86e",
    },
    "binary": {
        "path": "bin/linux/4.4-noble/contrib/4.4/PACKAGES",
        "bytes": 6_075_011,
        "sha256": "02e61e3626ec33521b98b22280e4b5494cac0a7dd692fa5e7f33bf8c3903c696",
    },
}
APT_PACKAGE_VERSIONS = {
    "libgsl-dev": "2.7.1+dfsg-6ubuntu2",
    "libgsl27": "2.7.1+dfsg-6ubuntu2",
    "libgslcblas0": "2.7.1+dfsg-6ubuntu2",
}
UBUNTU_SNAPSHOT_ID = "20261023T000000Z"
UBUNTU_GSL_POOL = f"https://snapshot.ubuntu.com/ubuntu/{UBUNTU_SNAPSHOT_ID}/pool/universe/g/gsl"
APT_DEBS = {
    "libgslcblas0": {
        "url": f"{UBUNTU_GSL_POOL}/libgslcblas0_2.7.1+dfsg-6ubuntu2_amd64.deb",
        "sha256": "34ba0c31dd59224734a8cfba704ac381a11bcdb2ba91ff09888e8eda173617d4",
    },
    "libgsl27": {
        "url": f"{UBUNTU_GSL_POOL}/libgsl27_2.7.1+dfsg-6ubuntu2_amd64.deb",
        "sha256": "a633774cf0eb1e5cd9fa7671da18ce503ef4d31585d52e27c56de7effcdb321e",
    },
    "libgsl-dev": {
        "url": f"{UBUNTU_GSL_POOL}/libgsl-dev_2.7.1+dfsg-6ubuntu2_amd64.deb",
        "sha256": "a93350a23826d58dff49bcd6fdcbcd669c9571ff5d9b3f10ac0bdb337503d581",
    },
}

# CRAN upstream spelling. In particular, Rcapture's archive/version spelling is
# 1.4-4 even though R's packageVersion() runtime string canonicalises it to 1.4.4.
VERSIONS = {
    "MultipleSystemsEstimation": "1.3.2",
    "LCMCR": "0.4.14",
    "Rcapture": "1.4-4",
    "dga": "2.0.2",
    "jsonlite": "2.0.0",
}
RUNTIME_PACKAGE_VERSIONS = {
    **VERSIONS,
    "Rcapture": "1.4.4",
}
TRANSITIVE_PACKAGE_VERSIONS = {
    "lpSolve": "5.6.23",
    "MCMCpack": "1.7-1",
    "coda": "0.19-4.1",
    "mcmc": "0.9-8",
    "quantreg": "6.1",
    "SparseM": "1.84-2",
    "MatrixModels": "0.5-4",
    "chron": "2.3-63",
    "Rcpp": "1.1.2",
    "RcppArmadillo": "15.6.2-1",
}
BASE_ADJACENT_SNAPSHOT_VERSIONS = {
    "Matrix": "1.7-6",
    "MASS": "7.3-66",
    "lattice": "0.23-1",
    "survival": "3.8-12",
}

FROZEN_ENVIRONMENT_VARIABLES = {
    "OMP_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "BLIS_NUM_THREADS": "1",
    "VECLIB_MAXIMUM_THREADS": "1",
    "NUMEXPR_NUM_THREADS": "1",
    "RCPP_PARALLEL_NUM_THREADS": "1",
}
SHA256_INPUT_MECHANISM = (
    "byte-exact temporary file plus /usr/bin/sha256sum with exact exit/stdout/stderr validation"
)
EXISTENCE_SEMANTICS = (
    "status bit 1 is Fienberg-Rinaldo nonexistence; status bit 2 is rank/identifiability failure; "
    "unseen history 000 omitted from zdat and reconstructed as zero by ingest_data"
)
TIMEOUT_KILL_AFTER = "30s"

BIT_ORDER_CONTROLS = [
    {"table_index": 1, "history": [1, 0, 0], "dga_cell": "x100"},
    {"table_index": 2, "history": [0, 1, 0], "dga_cell": "x010"},
    {"table_index": 4, "history": [0, 0, 1], "dga_cell": "x001"},
    {"table_index": 7, "history": [1, 1, 1], "dga_cell": "x111"},
]

TOOLS = ("mse", "lcmcr", "rcapture", "dga")
INFERENCE_LABEL = "post hoc, nonconfirmatory, truth-limited descriptive"
NOMINAL_INFERENCE_NOTE = (
    "nominal dependence-ignoring sensitivity summary, not a confirmatory uncertainty interval"
)
TOOL_ARGUMENTS = {
    "mse": {
        "function": "estimate_population_bic",
        "call_arguments": {
            "zdat": (
                "four-column positive-frequency capture-history/count matrix in lacuna "
                "table-index order 1..7: three binary list columns then frequency; bit 0 is "
                "witness 1; zero-frequency nonzero histories are omitted and "
                "are reconstructed as zeros with the 000 history by package ingestion; "
                "column names are w1, w2, w3, count"
            ),
            "nboot": 1000,
            "iseed": 1234,
            "alpha": [0.025, 0.975],
            "maxorder": 2,
            "ntopmodels": None,
            "return_details": True,
            "maxmodel": 100000,
        },
        "point": "estimate['total']",
        "interval": "uncertainty['total', '0.025'] and uncertainty['total', '0.975']",
        "existence_function": "check_extended_MLE",
        "existence_arguments": {
            "data": "same zdat capture-history/count matrix",
            "model": "one hierarchical model name per identifiable pairwise model",
        },
        "existence_semantics": EXISTENCE_SEMANTICS,
        "existence_comparison_note": (
            "statuses 0 and 2 are existence-positive for MSE's boundary-adjusted "
            "extended fit and status 2 separately records rank deficiency; lacuna's bit "
            "is finite conditional-MLE existence with no boundary cells. The bits are "
            "related but not the same estimand, so disagreement is descriptive evidence "
            "rather than automatic proof of a bug"
        ),
    },
    "lcmcr": {
        "constructor": "lcmCR",
        "constructor_arguments": {
            "captures": (
                "capture-history rows expanded deterministically in lacuna table-index order "
                "1..7, repeating each history frequency times as two-level factors labelled "
                "0/1; bit 0 is witness 1; "
                "columns are w1, w2, w3"
            ),
            "tabular": False,
            "in_list_label": "1",
            "not_in_list_label": "0",
            "K": 5,
            "a_alpha": 0.25,
            "b_alpha": 0.25,
            "buffer_size": 10000,
            "thinning": 10,
            "seed": "derived per row",
            "verbose": False,
        },
        "seed_derivation": (
            "nonnegative 31-bit integer: the low little-endian 31 bits of the first "
            "four bytes of sha256('lcmcr|' + study + '|' + run + '|' + table_index)"
        ),
        "sampler": "lcmCR_PostSampl",
        "sampler_arguments": {
            "burnin": 10000,
            "samples": 1000,
            "thinning": 100,
            "clear_buffer": True,
            "output": False,
        },
        "quantiles": [0.025, 0.5, 0.975],
        "quantile_type": 7,
        "point": "posterior total-N quantile at probability 0.5",
        "interval": "posterior total-N quantiles at probabilities 0.025 and 0.975",
        "stationarity": "no convergence validation; disclosed absence, never repaired post hoc",
    },
    "rcapture": {
        "selection_function": "closedpMS.t",
        "selection_arguments": {
            "X": "three binary capture-history columns plus frequency; bit 0 is witness 1",
            "dfreq": True,
            "h": None,
            "h.control": {},
            "maxorder": 2,
            "forced": [1, 2, 3],
            "stopiflong": True,
        },
        "selection": "minimum BIC; ties keep the first row in closedpMS.t output order",
        "interval_function": "closedpCI.t",
        "interval_arguments": {
            "X": "same capture-history matrix as selection",
            "dfreq": True,
            "mX": "selected hierarchical model name from the minimum-BIC row",
            "mname": "the same selected hierarchical model name",
            "h": None,
            "h.control": {},
            "alpha": 0.05,
            "fmaxSupCL": 3,
        },
        "maxorder_reason": "the three-way interaction is unidentified for three witnesses",
        "point": "CI table abundance column",
        "interval": "CI table infCL and supCL columns",
        "diagnostics": (
            "results infoFit, CI infoCI, CI.err, fit.warn and CI.warn are carried as detail"
        ),
        "censored_upper_endpoint_rule": (
            "an upper endpoint marked with '>' is only a lower bound on the interval endpoint; "
            "it is malformed/nonfinite output and becomes an unbounded row without "
            "increasing fmaxSupCL"
        ),
    },
    "dga": {
        "function": "bma.cr",
        "call_arguments": {
            "Y": (
                "2x2x2 array filled first-index-fastest from lacuna history order "
                "c(x000,x100,x010,x110,x001,x101,x011,x111); bit 0 is witness 1 "
                "and the first array dimension"
            ),
            "Nmissing": "integers 1 through FMAX times the observed cell total, inclusive",
            "delta": 0.125,
            "graphs": "graphs3 after data(graphs3)",
            "logprior": "flat truncated prior: rep(0, length(Nmissing))",
            "log.prior.model.weights": None,
        },
        "FMAX": 20,
        "posterior": "column sums over models; total N is observed count plus missing count",
        "quantile_rule": "smallest grid value whose cumulative posterior probability is at least q",
        "quantiles": [0.025, 0.5, 0.975],
        "point": "posterior total-N grid quantile at probability 0.5",
        "interval": "posterior total-N grid quantiles at probabilities 0.025 and 0.975",
        "cap_rule": (
            "retain posterior mass at the upper grid endpoint as cap_posterior_mass "
            "and mark cap_quantile when a quantile selects that endpoint; never extend "
            "or tune the grid after output"
        ),
    },
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def model_name(pairs: tuple[tuple[int, int], ...], k: int = 3) -> str:
    """The hierarchical model label used by the R cross-check: ``((0, 1),)`` is ``[12,3]``."""
    terms = [f"{a + 1}{b + 1}" for a, b in pairs]
    covered = {w for pair in pairs for w in pair}
    terms += [str(w + 1) for w in range(k) if w not in covered]
    return "[" + ",".join(terms) + "]"


def model_labels() -> list[str]:
    """The eight identifiable three-witness models in ``model_space`` order."""
    return [model_name(m) for m in s6.loglinear.model_space(3)]


def table_existence(table: Sequence[int]) -> dict[str, bool]:
    """Lacuna's exact MLE-existence answers for every identifiable model."""
    counts = np.asarray(table)
    return {
        model_name(model): bool(existence.mle_exists(counts, model))
        for model in s6.loglinear.model_space(3)
    }


def _copy_row(row: Mapping[str, Any]) -> dict[str, Any]:
    """JSON-normalise a committed estimator row without changing its values."""
    return json.loads(json.dumps(dict(row), sort_keys=True))


def extract_committed_tables(root: Path = ROOT) -> list[dict[str, Any]]:
    """Extract the committed analysed ``s1`` rows, copying ``ll_sa_hom`` rows.

    Study 5's rows are in ``artifacts/study5/confirm.json``; study 6S/7S rows
    are their committed per-run record arrays. Cell zero is set to zero by
    ``study6s_lib.pooled``, exactly as the registered analyses do. ``table_index``
    is the pooled physical row index in committed-study order, not a per-study
    restart, because the frozen runner validates the global sequence ``0..479``.
    """
    out: list[dict[str, Any]] = []
    inputs: dict[str, str] = {}

    study5_path = root / "artifacts" / "study5" / "confirm.json"
    study5 = json.loads(study5_path.read_text())
    inputs["study5"] = sha256_file(study5_path)
    for record in (r for r in study5["runs"] if r["condition"] == "s1"):
        table = [int(v) for v in s6.pooled(record)]
        out.append(
            {
                "study": "study5",
                "run": record["run"],
                # Pooled physical row index across the committed-study order.
                "table_index": len(out),
                "planned": int(study5["planned_by_condition"]["s1"]),
                "table": table,
                "truth": int(record["actions"]),
                "ll_sa_hom": _copy_row(record["estimates"]["ll_sa_hom"]),
                "union_count": int(record["union_count"]),
            }
        )

    for study, relpath, planned in (
        ("study6s", "artifacts/study6s/records.json", 150),
        ("study7s", "artifacts/study7s/records.json", 60),
    ):
        path = root / relpath
        inputs[study] = sha256_file(path)
        records = json.loads(path.read_text())
        for record in (r for r in records if r["condition"] == "s1"):
            out.append(
                {
                    "study": study,
                    "run": record["run"],
                    # Pooled physical row index across the committed-study order.
                    "table_index": len(out),
                    "planned": planned,
                    "table": [int(v) for v in s6.pooled(record)],
                    "truth": int(record["actions"]),
                    "ll_sa_hom": _copy_row(record["estimates"]["ll_sa_hom"]),
                    "union_count": int(record["union_count"]),
                }
            )
    # Attach input hashes in a side-channel attribute-free way: callers needing
    # provenance call input_hashes(). Keeping rows scalar-only avoids accidents.
    return out


def input_hashes(root: Path = ROOT) -> dict[str, str]:
    return {
        "study5": sha256_file(root / "artifacts" / "study5" / "confirm.json"),
        "study6s": sha256_file(root / "artifacts" / "study6s" / "records.json"),
        "study7s": sha256_file(root / "artifacts" / "study7s" / "records.json"),
    }


ESTIMATION_INPUT_HEADER = "study,run,table_index,c0,c1,c2,c3,c4,c5,c6,c7"


def estimation_input_csv(rows: Sequence[Mapping[str, Any]]) -> bytes:
    """Truth-limited estimation input as deterministic LF-terminated ASCII bytes.

    The future runner receives this CSV without the repository, so omitting
    truth/scoring columns is a process control rather than cryptographic
    blinding. The first table cell is copied exactly in its structurally-zero
    form; runner-side transformations are outside this handoff.
    """
    lines = [ESTIMATION_INPUT_HEADER]
    for physical_index, row in enumerate(rows):
        study = str(row["study"])
        run = str(row["run"])
        table_index = int(row["table_index"])
        if table_index != physical_index:
            raise ValueError(
                "estimation input table_index must equal the physical zero-based row sequence"
            )
        table = [int(v) for v in row["table"]]
        if len(table) != 8:
            raise ValueError("estimation input requires exactly eight table cells")
        fields = [study, run, str(table_index), *(str(v) for v in table)]
        if any(any(c in field for c in ',\r\n"') for field in fields):
            raise ValueError("estimation input fields must be plain comma-free ASCII values")
        line = ",".join(fields)
        if not line.isascii():
            raise ValueError("estimation input fields must be ASCII")
        lines.append(line)
    return ("\n".join(lines) + "\n").encode("ascii")


def write_estimation_input(path: Path, rows: Sequence[Mapping[str, Any]]) -> tuple[str, int]:
    """Write the estimation CSV without overwriting an existing path."""
    payload = estimation_input_csv(rows)
    try:
        with path.open("xb") as handle:
            handle.write(payload)
    except OSError:
        raise
    return hashlib.sha256(payload).hexdigest(), len(rows)


def estimation_input_metadata(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Digest, byte length and row count of the exact truth-limited CSV bytes."""
    payload = estimation_input_csv(rows)
    return {
        "sha256": hashlib.sha256(payload).hexdigest(),
        "bytes": len(payload),
        "rows": len(rows),
    }


def derived_seed(tool: str, row: Mapping[str, Any]) -> int:
    """The frozen deterministic per-row seed derivation used for row-local RNGs.

    The value is deliberately a nonnegative signed-R-integer-compatible 31-bit
    integer rather than a full uint32, so no row depends on numeric-to-integer
    coercion inside the R package.
    """
    material = f"{tool}|{row['study']}|{row['run']}|{int(row['table_index'])}".encode("ascii")
    return (
        int.from_bytes(hashlib.sha256(material).digest()[:4], "little", signed=False) & 0x7FFFFFFF
    )


def unbounded_row(
    n_true: int,
    error: str,
    category: str = "tool_error",
    detail: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """The fail-closed row for every tool error or nonfinite/malformed output.

    The interval is never clamped to a finite width. The detail is evidence about
    the failure, not a substitute method or a repaired estimate.
    """
    row = s6.interval_row(math.inf, 0.0, math.inf, n_true)
    status_by_category = {
        "tool_error": "error",
        "raw_row_missing": "missing",
        "raw_tool_missing": "missing",
    }
    row["detail"] = {
        "tool_error": str(error),
        "error_category": str(category),
        "raw_status": status_by_category.get(str(category), "malformed"),
    }
    if detail:
        row["detail"].update(json.loads(json.dumps(dict(detail), sort_keys=True)))
    return row


def precise_interval_row(point: float, lo: float, hi: float, n_true: int) -> dict[str, Any]:
    """An interval row preserving the runner's finite JSON precision.

    Committed lacuna rows are copied byte-for-byte through JSON; external-tool
    rows are not rounded to lacuna's display precision before scoring. Rounding
    here would be a post-outcome numerical edit, however small.
    """
    finite = math.isfinite(point) and math.isfinite(hi)
    return {
        "point": float(point) if math.isfinite(point) else "inf",
        "lo": float(lo),
        "hi": float(hi) if math.isfinite(hi) else "inf",
        "covers": bool(lo <= n_true <= hi),
        "bounded": bool(finite),
        "abs_error": abs(float(point) - n_true) if math.isfinite(point) else "inf",
        "error": float(point) - n_true if math.isfinite(point) else None,
        "detail": {},
    }


class AssemblyError(ValueError):
    """A structural raw-output failure that cannot become a valid table row."""


def runner_package_evidence() -> dict[str, dict[str, str]]:
    """Expected upstream and R-runtime spellings for the complete pinned closure."""
    upstream = {
        **VERSIONS,
        **TRANSITIVE_PACKAGE_VERSIONS,
        **BASE_ADJACENT_SNAPSHOT_VERSIONS,
    }
    runtime = {package: version.replace("-", ".") for package, version in upstream.items()}
    return {"upstream_version": upstream, "runtime_version": runtime}


def _assembly_exact_keys(value: Mapping[str, Any], keys: set[str], path: str) -> None:
    actual = set(value)
    missing = sorted(keys - actual)
    extra = sorted(actual - keys)
    if missing or extra:
        pieces = []
        if missing:
            pieces.append("missing " + ",".join(missing))
        if extra:
            pieces.append("unexpected " + ",".join(extra))
        raise AssemblyError(f"{path} has wrong object keys ({'; '.join(pieces)})")


def _assembly_nonempty_string(value: Any, path: str) -> str:
    if type(value) is not str or not value:
        raise AssemblyError(f"{path} must be a nonempty string")
    return value


def _assembly_string_list(value: Any, path: str) -> list[str]:
    if not isinstance(value, list) or not all(type(item) is str for item in value):
        raise AssemblyError(f"{path} must be a list of strings")
    return list(value)


def validate_raw_runner_payload(raw_output: Any) -> list[Mapping[str, Any]]:
    """Validate the runner's top-level input/environment/control evidence.

    This is deliberately fail-closed before any score is computed. A correct rows
    array is not enough: the isolated runner must also prove that it hashed the
    frozen input with the pinned-base mechanism, loaded the exact package closure,
    linked the exact GSL runtime, used the exact thread environment, and passed
    every structural control.
    """
    if not isinstance(raw_output, Mapping):
        raise AssemblyError("raw output payload must be an object")
    _assembly_exact_keys(
        raw_output, {"schema", "input", "environment", "controls", "rows"}, "raw output"
    )
    if raw_output.get("schema") != "lacuna-prior-tools-raw-v1":
        raise AssemblyError("raw output schema is not lacuna-prior-tools-raw-v1")

    raw_input = raw_output.get("input")
    if not isinstance(raw_input, Mapping):
        raise AssemblyError("raw output input evidence must be an object")
    _assembly_exact_keys(raw_input, {"path", "sha256", "bytes", "rows"}, "raw output input")
    expected_input = {
        "path": "/input/estimation.csv",
        "sha256": ESTIMATION_INPUT_SHA256,
        "bytes": ESTIMATION_INPUT_BYTES,
        "rows": ESTIMATION_INPUT_ROWS,
    }
    for key, wanted in expected_input.items():
        if raw_input.get(key) != wanted:
            raise AssemblyError(f"raw output input evidence has wrong {key}")

    environment = raw_output.get("environment")
    if not isinstance(environment, Mapping):
        raise AssemblyError("raw output environment evidence must be an object")
    _assembly_exact_keys(
        environment,
        {
            "r_version",
            "platform",
            "os_type",
            "packages",
            "gsl",
            "numerical_thread_environment",
            "sha256sum",
        },
        "raw output environment",
    )
    r_version = environment.get("r_version")
    if type(r_version) is not str or not r_version.startswith("R version 4.4.2"):
        raise AssemblyError("raw output environment has wrong R version evidence")
    if environment.get("platform") != "x86_64-pc-linux-gnu":
        raise AssemblyError("raw output environment has wrong R platform evidence")
    if environment.get("os_type") != "unix":
        raise AssemblyError("raw output environment has wrong OS type evidence")

    packages = environment.get("packages")
    if not isinstance(packages, Mapping):
        raise AssemblyError("raw output package evidence must be an object")
    _assembly_exact_keys(
        packages,
        {"upstream_version", "runtime_version", "actual_runtime_version"},
        "raw output packages",
    )
    expected_packages = runner_package_evidence()
    upstream = packages.get("upstream_version")
    runtime = packages.get("runtime_version")
    actual = packages.get("actual_runtime_version")
    if not all(isinstance(value, Mapping) for value in (upstream, runtime, actual)):
        raise AssemblyError("raw output package-version evidence maps must be objects")
    if upstream != expected_packages["upstream_version"]:
        raise AssemblyError(
            "raw output package upstream-version evidence does not match the frozen lock"
        )
    if runtime != expected_packages["runtime_version"]:
        raise AssemblyError(
            "raw output package runtime-version evidence does not match the frozen lock"
        )
    if actual != expected_packages["runtime_version"]:
        raise AssemblyError("raw output actual package versions contradict the frozen runtime lock")

    gsl = environment.get("gsl")
    if not isinstance(gsl, Mapping):
        raise AssemblyError("raw output GSL evidence must be an object")
    _assembly_exact_keys(
        gsl,
        {"dpkg_query", "parsed_versions", "lcmcr_shared_object", "ldd_lcmcr"},
        "raw output GSL evidence",
    )
    if gsl.get("parsed_versions") != APT_PACKAGE_VERSIONS:
        raise AssemblyError("raw output GSL package versions do not match the exact noble pins")
    dpkg_lines = _assembly_string_list(gsl.get("dpkg_query"), "raw output GSL dpkg_query")
    if len(dpkg_lines) != 3:
        raise AssemblyError("raw output GSL dpkg evidence must contain exactly three package lines")
    for package, version in APT_PACKAGE_VERSIONS.items():
        if not any(line.startswith(package) and line.endswith(version) for line in dpkg_lines):
            raise AssemblyError(f"raw output GSL dpkg evidence lacks exact {package} {version}")
    shared_object = environment.get("gsl", {}).get("lcmcr_shared_object")
    if type(shared_object) is not str or not shared_object.endswith("LCMCR.so"):
        raise AssemblyError("raw output LCMCR shared-object evidence is malformed")
    linkage = _assembly_string_list(gsl.get("ldd_lcmcr"), "raw output GSL ldd_lcmcr")
    linkage_text = "\n".join(linkage)
    if "libgsl.so.27" not in linkage_text or "libgslcblas.so.0" not in linkage_text:
        raise AssemblyError("raw output LCMCR linkage evidence lacks the pinned GSL libraries")

    if environment.get("numerical_thread_environment") != FROZEN_ENVIRONMENT_VARIABLES:
        raise AssemblyError(
            "raw output numerical-thread environment does not match the frozen exact set"
        )

    sha256sum = environment.get("sha256sum")
    if not isinstance(sha256sum, Mapping):
        raise AssemblyError("raw output sha256sum evidence must be an object")
    _assembly_exact_keys(
        sha256sum,
        {"path", "version", "input_bytes_mechanism"},
        "raw output sha256sum evidence",
    )
    if sha256sum.get("path") != "/usr/bin/sha256sum":
        raise AssemblyError("raw output sha256sum evidence has the wrong executable path")
    version = sha256sum.get("version")
    if type(version) is not str or not version.startswith("sha256sum (GNU coreutils) "):
        raise AssemblyError("raw output sha256sum version evidence is absent or malformed")
    if sha256sum.get("input_bytes_mechanism") != SHA256_INPUT_MECHANISM:
        raise AssemblyError(
            "raw output input-hash mechanism evidence does not match the frozen mechanism"
        )

    controls = raw_output.get("controls")
    if not isinstance(controls, Mapping):
        raise AssemblyError("raw output controls evidence must be an object")
    control_keys = {
        "input_digest",
        "pinned_base_sha256sum",
        "input_rows",
        "structural_zero",
        "bit_order",
        "package_versions",
        "gsl_linkage",
        "api_shape_smoke",
    }
    _assembly_exact_keys(controls, control_keys, "raw output controls")
    false_controls = sorted(key for key in control_keys if controls.get(key) is not True)
    if false_controls:
        raise AssemblyError(
            "raw output structural controls absent or false: " + ",".join(false_controls)
        )

    rows = raw_output.get("rows")
    if not isinstance(rows, list):
        raise AssemblyError("raw output rows must be a list")
    return rows


def validate_runner_metadata_agreement(
    raw_output: Mapping[str, Any], metadata: Mapping[str, Any]
) -> None:
    """Reject externally supplied environment metadata contradicted by runner evidence."""
    environment = metadata.get("environment") if isinstance(metadata, Mapping) else None
    if not isinstance(environment, Mapping):
        raise AssemblyError("sealed metadata lacks an environment object")
    raw_environment = raw_output["environment"]
    if environment.get("r_version") != "4.4.2" or not str(raw_environment["r_version"]).startswith(
        "R version " + str(environment.get("r_version"))
    ):
        raise AssemblyError("metadata R version contradicts runner environment evidence")
    if (
        environment.get("platform") != PLATFORM
        or raw_environment.get("platform") != "x86_64-pc-linux-gnu"
    ):
        raise AssemblyError("metadata platform contradicts runner environment evidence")
    if environment.get("environment_variables") != raw_environment.get(
        "numerical_thread_environment"
    ):
        raise AssemblyError("metadata thread environment contradicts runner environment evidence")
    if environment.get("apt_package_versions") != raw_environment.get("gsl", {}).get(
        "parsed_versions"
    ):
        raise AssemblyError("metadata GSL package versions contradict runner environment evidence")
    gsl = environment.get("gsl")
    if not isinstance(gsl, Mapping) or gsl.get("linked") is not True:
        raise AssemblyError("metadata GSL linkage evidence is absent or false")
    linkage_text = "\n".join(raw_environment.get("gsl", {}).get("ldd_lcmcr", []))
    if gsl.get("version") != "2.7.1" or "libgsl.so.27" not in linkage_text:
        raise AssemblyError("metadata GSL version/linkage contradicts runner evidence")


def validate_existence_payload(existence_raw: Any, path: str) -> dict[str, Any]:
    """Validate and preserve the exact richer existence object emitted by runner.R."""
    if not isinstance(existence_raw, Mapping):
        raise AssemblyError(f"{path} has malformed existence output")
    _assembly_exact_keys(existence_raw, {"mse", "detail", "semantics"}, f"{path} existence")
    if existence_raw.get("semantics") != EXISTENCE_SEMANTICS:
        raise AssemblyError(f"{path} existence semantics do not match the frozen mapping")
    mse_existence = existence_raw.get("mse")
    if not isinstance(mse_existence, Mapping) or set(mse_existence) != set(model_labels()):
        raise AssemblyError(f"{path} omitted or added existence models")
    if any(type(v) is not int or v not in (0, 1, 2, 3) for v in mse_existence.values()):
        raise AssemblyError(f"{path} has a malformed existence status")
    detail = existence_raw.get("detail")
    if not isinstance(detail, Mapping) or set(detail) != set(model_labels()):
        raise AssemblyError(f"{path} existence detail omitted or added models")
    clean_detail: dict[str, Any] = {}
    for model in model_labels():
        item = detail.get(model)
        if not isinstance(item, Mapping):
            raise AssemblyError(f"{path} existence detail for {model} is malformed")
        _assembly_exact_keys(item, {"error", "warnings"}, f"{path} existence detail {model}")
        error = item.get("error")
        if type(error) is not str and not (
            isinstance(error, list) and all(type(part) is str for part in error)
        ):
            raise AssemblyError(f"{path} existence detail error for {model} is malformed")
        warnings = _assembly_string_list(
            item.get("warnings"), f"{path} existence detail warnings for {model}"
        )
        clean_detail[model] = {"error": error, "warnings": warnings}
    return {
        "mse": dict(mse_existence),
        "detail": clean_detail,
        "semantics": EXISTENCE_SEMANTICS,
    }


def _raw_key(value: Mapping[str, Any]) -> str:
    study = value.get("study")
    run = value.get("run")
    if type(study) is not str or type(run) is not str or not study or not run:
        raise AssemblyError("raw output row lacks nonempty string study/run labels")
    return f"{study}:{run}"


def _json_safe_detail(value: Any) -> Any:
    try:
        return json.loads(json.dumps(value, sort_keys=True, allow_nan=False))
    except (TypeError, ValueError):
        return repr(value)


def _warnings(value: Any) -> list[str]:
    if value is None:
        return []
    if type(value) is str:
        return [value]
    if isinstance(value, list) and all(type(v) is str for v in value):
        return list(value)
    return [repr(value)]


def tool_interval_from_raw(raw: Any, truth: int, tool: str | None = None) -> dict[str, Any]:
    """Convert one runner tool record without ever repairing or clamping it.

    Runner records are JSON objects with ``status``, finite nonnegative numeric
    ``point``/``lo``/``hi`` fields when status is ``ok``, optional string warnings
    and optional detail. Anything else becomes the explicitly unbounded row. This
    function is deliberately small and total: table-level tool failure is evidence;
    malformed output is never silently dropped or replaced.
    """
    if not isinstance(raw, Mapping):
        return unbounded_row(
            truth,
            f"tool record is {type(raw).__name__}, not an object",
            "malformed_numeric_output",
            {"raw_type": type(raw).__name__},
        )
    if set(raw) != {"status", "point", "lo", "hi", "detail"}:
        return unbounded_row(
            truth,
            "tool record keys are not exactly status/point/lo/hi/detail",
            "malformed_numeric_output",
            {"raw_keys": sorted(str(key) for key in raw)},
        )
    warnings = _warnings(raw.get("warnings"))
    raw_detail = raw.get("detail")
    if not isinstance(raw_detail, Mapping):
        return unbounded_row(
            truth,
            "tool detail is not an object in the exact runner record shape",
            "malformed_numeric_output",
            {"raw_detail_type": type(raw_detail).__name__},
        )
    if not warnings and "warnings" in raw_detail:
        warnings = _warnings(raw_detail.get("warnings"))
    detail: dict[str, Any] = {"warnings": warnings} if warnings else {}
    detail["tool_detail"] = _json_safe_detail(raw_detail)
    status = raw.get("status")
    if status != "ok":
        error = raw.get("error")
        if error is None and isinstance(raw_detail, Mapping):
            error = raw_detail.get("tool_error")
        return unbounded_row(
            truth,
            str(error if error is not None else f"runner status was {status!r}"),
            "tool_error",
            detail,
        )

    numbers: dict[str, float] = {}
    malformed: list[str] = []
    for key in ("point", "lo", "hi"):
        value = raw.get(key)
        if type(value) not in (int, float) or not math.isfinite(float(value)):
            malformed.append(key)
        elif float(value) < 0:
            malformed.append(key)
        else:
            numbers[key] = float(value)
    if malformed:
        return unbounded_row(
            truth,
            "missing, negative or nonfinite numeric output for " + ",".join(malformed),
            "nonfinite_numeric_output",
            detail,
        )
    if numbers["lo"] > numbers["hi"]:
        return unbounded_row(
            truth,
            "malformed interval with lo greater than hi",
            "malformed_numeric_output",
            detail,
        )
    if tool == "dga":
        raw_detail = raw.get("detail")
        cap_mass = raw_detail.get("cap_posterior_mass") if isinstance(raw_detail, Mapping) else None
        cap_quantile = raw_detail.get("cap_quantile") if isinstance(raw_detail, Mapping) else None
        if (
            type(cap_mass) not in (int, float)
            or not 0.0 <= float(cap_mass) <= 1.0
            or type(cap_quantile) is not bool
        ):
            return unbounded_row(
                truth,
                "missing or malformed dga cap_posterior_mass/cap_quantile diagnostics",
                "malformed_numeric_output",
                detail,
            )
        detail = {
            **detail,
            "cap_posterior_mass": float(cap_mass),
            "cap_quantile": cap_quantile,
        }
    row = precise_interval_row(numbers["point"], numbers["lo"], numbers["hi"], truth)
    row["detail"] = {"raw_status": "ok", **detail}
    return row


def assemble_tables(
    raw_rows: Any, committed_rows: Sequence[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """Join isolated raw rows to committed truth outside the container.

    Missing tool rows become unbounded rows so no tool row is silently omitted.
    Missing whole table rows, duplicate rows and unidentifiable rows are structural
    failures: choosing or fabricating existence output would be post-outcome repair,
    so assembly raises instead.
    """
    if not isinstance(raw_rows, list):
        raise AssemblyError("raw output rows must be a list")
    by_key: dict[str, Mapping[str, Any]] = {}
    for i, raw in enumerate(raw_rows):
        if not isinstance(raw, Mapping):
            raise AssemblyError(f"raw output row {i} is not an object")
        _assembly_exact_keys(
            raw,
            {"study", "run", "table_index", "observed_count", "tools", "existence"},
            f"raw output row {i}",
        )
        key = _raw_key(raw)
        if key in by_key:
            raise AssemblyError(f"duplicate raw output row for {key}")
        by_key[key] = raw

    expected_keys = {f"{row['study']}:{row['run']}" for row in committed_rows}
    unexpected = sorted(set(by_key) - expected_keys)
    if unexpected:
        raise AssemblyError("raw output adds or substitutes table rows: " + ",".join(unexpected))

    tables: list[dict[str, Any]] = []
    for row in committed_rows:
        key = f"{row['study']}:{row['run']}"
        raw = by_key.get(key)
        truth = int(row["truth"])
        table_row = {
            k: row[k]
            for k in (
                "study",
                "run",
                "table_index",
                "planned",
                "table",
                "truth",
                "ll_sa_hom",
                "union_count",
            )
        }
        tools: dict[str, Any] = {}
        if raw is None:
            raise AssemblyError(f"raw output omitted committed row {key}")
        raw_table_index = raw.get("table_index")
        if type(raw_table_index) is not int or raw_table_index != int(row["table_index"]):
            raise AssemblyError(f"raw output row {key} has missing or wrong table_index")
        if raw.get("observed_count") != sum(int(v) for v in row["table"]):
            raise AssemblyError(f"raw output row {key} has missing or wrong observed_count")
        raw_tools = raw.get("tools")
        if not isinstance(raw_tools, Mapping):
            raise AssemblyError(f"raw output row {key} has no tools object")
        unknown = sorted(set(raw_tools) - set(TOOLS))
        if unknown:
            raise AssemblyError(
                f"raw output row {key} substitutes or adds tools: {','.join(unknown)}"
            )
        for tool in TOOLS:
            if tool not in raw_tools:
                tools[tool] = unbounded_row(
                    truth,
                    "raw output omitted this tool row",
                    "raw_tool_missing",
                    {"raw_status": "missing"},
                )
            else:
                tools[tool] = tool_interval_from_raw(raw_tools[tool], truth, tool)
        existence_clean = validate_existence_payload(raw.get("existence"), f"raw output row {key}")
        table_row["tools"] = tools
        table_row["existence"] = existence_clean
        tables.append(table_row)
    return tables


def file_digest_object(path: Path, recorded_path: str | None = None) -> dict[str, Any]:
    """SHA-256/byte provenance for an existing evidence file; writes nothing."""
    payload = path.read_bytes()
    return {
        "sha256": hashlib.sha256(payload).hexdigest(),
        "bytes": len(payload),
        "path": recorded_path if recorded_path is not None else str(path),
    }


def canonical_json_bytes(value: Any) -> bytes:
    """Canonical strict JSON bytes used when hashing machine-generated structures."""
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return (text + "\n").encode("utf-8")


def assemble_artifact(
    raw_output: Mapping[str, Any], metadata: Mapping[str, Any], root: Path = ROOT
) -> dict[str, Any]:
    """Assemble a future real artifact in memory; this function writes nothing.

    ``metadata`` is the sealed execution metadata produced outside the isolated
    container: commit, environment, build, command and digest objects for raw
    output/stdout/stderr. This assembler performs no R execution and never
    invents those values.
    """
    rows = extract_committed_tables(root)
    raw_rows = validate_raw_runner_payload(raw_output)
    validate_runner_metadata_agreement(raw_output, metadata)
    tables = assemble_tables(raw_rows, rows)
    artifact: dict[str, Any] = {
        "post_hoc": True,
        "inference_status": INFERENCE_LABEL,
        "commit": metadata["commit"],
        "environment": metadata["environment"],
        "build": metadata["build"],
        "command": metadata["command"],
        "package_versions": dict(VERSIONS),
        "runtime_package_versions": dict(RUNTIME_PACKAGE_VERSIONS),
        "transitive_package_versions": dict(TRANSITIVE_PACKAGE_VERSIONS),
        "tool_arguments": json.loads(json.dumps(TOOL_ARGUMENTS)),
        "input_sha256": input_hashes(root),
        "estimation_input": estimation_input_metadata(rows),
        "raw_output": metadata["raw_output"],
        "stdout": metadata["stdout"],
        "stderr": metadata["stderr"],
        "tables": tables,
        "readings": expected_readings(tables),
        "existence_agreement": existence_agreement_rows(tables),
    }
    return artifact


def paired_differences(
    rows: Sequence[Mapping[str, Any]], tool_rows: Mapping[str, Mapping[str, Any]]
) -> list[float]:
    """Interval-score differences tool − ll_sa_hom, one per analysed row."""
    differences: list[float] = []
    for row in rows:
        key = f"{row['study']}:{row['run']}"
        if key not in tool_rows:
            raise KeyError(f"missing tool row for {key}")
        truth = int(row["truth"])
        primary = s6.interval_score(row["ll_sa_hom"], truth)
        tool = s6.interval_score(tool_rows[key], truth)
        if math.isinf(primary) and math.isinf(tool):
            diff = 0.0
        elif math.isinf(tool):
            diff = math.inf
        elif math.isinf(primary):
            diff = -math.inf
        else:
            diff = tool - primary
        differences.append(float(diff))
    return differences


def extended_linear_quantile(sorted_values: Sequence[float], q: float) -> float:
    """One linear-interpolated percentile of sorted values, exact where finite.

    This is the repository's percentile convention (numpy's default linear
    interpolation), with the interpolation weight and finite endpoints converted
    to rational arithmetic as in ``lacuna.uncertainty``. The extended-real cases
    are explicit because this head-to-head deliberately does not cap an infinite
    interval-score penalty: interpolating toward ``+inf`` is ``+inf`` and toward
    ``-inf`` is ``-inf``; interpolation between opposite infinities is undefined.
    """
    values = list(sorted_values)
    if not values:
        raise ValueError("no values")
    if not 0.0 <= q <= 1.0:
        raise ValueError("q must be in [0, 1]")
    if len(values) == 1:
        return float(values[0])
    position = Fraction(float(q)) * (len(values) - 1)
    lower = position.numerator // position.denominator
    weight = position - lower
    a = float(values[lower])
    if weight == 0:
        return a
    b = float(values[lower + 1])
    if math.isnan(a) or math.isnan(b):
        return math.nan
    if a == b:
        return a
    if math.isinf(a) or math.isinf(b):
        if a == -math.inf and b == math.inf:
            return math.nan
        return -math.inf if a == -math.inf else math.inf
    exact = (1 - weight) * Fraction(a) + weight * Fraction(b)
    return float(exact)


def _extended_mean(values: np.ndarray) -> float:
    """Mean on the extended reals, undefined when both infinite signs occur."""
    positive = bool(np.any(values == math.inf))
    negative = bool(np.any(values == -math.inf))
    if positive and negative:
        return math.nan
    if positive:
        return math.inf
    if negative:
        return -math.inf
    return float(np.mean(values))


def paired_bootstrap(
    differences: Sequence[float], draws: int = BOOT_DRAWS, seed: int = BOOT_SEED
) -> dict[str, Any]:
    """Percentile paired bootstrap over runs, with uncapped infinite penalties.

    A resample containing only positive infinite differences has mean ``+inf``;
    only negative infinite differences give ``-inf``. One containing both signs
    is undefined rather than being decided by iteration order. Any undefined
    bootstrap draw closes the interval as undefined, matching the repository's
    fail-closed treatment of non-finite bootstrap mass.
    """
    if not differences:
        raise ValueError("no paired differences")
    if draws < 1:
        raise ValueError("draws must be positive")
    arr = np.asarray(differences, dtype=float)
    finite = arr[np.isfinite(arr)]
    mean = _extended_mean(arr)
    rng = np.random.default_rng(seed)
    # One vectorized draw consumes the generator in the same row-major order as
    # the original explicit per-draw loop, while keeping deterministic offline
    # validation cheap enough to run in the normal test suite.
    sample = rng.choice(arr, size=(draws, len(arr)), replace=True)
    positive = np.any(sample == math.inf, axis=1)
    negative = np.any(sample == -math.inf, axis=1)
    nan = np.any(np.isnan(sample), axis=1)
    stats = np.empty(draws, dtype=float)
    stats[positive & negative] = math.nan
    stats[positive & ~negative] = math.inf
    stats[negative & ~positive] = -math.inf
    finite_rows = ~(positive | negative | nan)
    stats[finite_rows] = np.mean(sample[finite_rows], axis=1)
    stats[nan] = math.nan

    if any(math.isnan(v) for v in stats):
        lo = hi = math.nan
    else:
        lo, hi = (
            extended_linear_quantile(sorted(stats), 0.025),
            extended_linear_quantile(sorted(stats), 0.975),
        )
    if math.isnan(lo) or math.isnan(hi):
        reading = "undefined"
    elif lo > 0:
        reading = "ll_sa_hom lower interval score"
    elif hi < 0:
        reading = "tool lower interval score"
    else:
        reading = "not separated"
    return {
        "runs": len(arr),
        "draws": draws,
        "seed": seed,
        "mean": encode_extended(mean, allow_undefined=True),
        "finite_differences": len(finite),
        "infinite_positive": int(np.sum(arr == math.inf)),
        "infinite_negative": int(np.sum(arr == -math.inf)),
        "ci95": [
            encode_extended(lo, allow_undefined=True),
            encode_extended(hi, allow_undefined=True),
        ],
        "reading": reading,
        "interpretation": NOMINAL_INFERENCE_NOTE,
    }


def sign_summary(
    rows: Sequence[Mapping[str, Any]], tool_rows: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    wins = losses = ties = 0
    for row in rows:
        key = f"{row['study']}:{row['run']}"
        truth = int(row["truth"])
        a = s6.interval_score(row["ll_sa_hom"], truth)
        b = s6.interval_score(tool_rows[key], truth)
        wins += a < b
        losses += a > b
        ties += a == b
    return {
        "ll_sa_hom_wins": wins,
        "tool_wins": losses,
        "ties": ties,
        "nominal_sign_p_dependence_ignoring": s6.binom_two_sided(wins, wins + losses),
        "interpretation": (
            "paired counts only; the exact sign calculation is nominal and dependence-ignoring"
        ),
    }


def encode_extended(value: float, allow_undefined: bool = False) -> float | str:
    """The artifact's strict-JSON encoding of an extended-real scalar."""
    if math.isnan(value):
        if allow_undefined:
            return "undefined"
        raise ValueError("NaN has no artifact encoding")
    if value == math.inf:
        return "inf"
    if value == -math.inf:
        return "-inf"
    return float(value)


def coverage_summary(
    rows: Sequence[Mapping[str, Any]], tool_rows: Mapping[str, Mapping[str, Any]] | None = None
) -> dict[str, Any]:
    """Coverage with every planned run in the denominator.

    A row absent from the analysed tables is not covered. The conditional
    analysed-run coverage and the unbounded share among analysed rows are
    carried beside it, with names that say which denominator they use.
    """
    studies: dict[str, dict[str, int]] = {}
    for row in rows:
        study = str(row["study"])
        item = studies.setdefault(
            study, {"planned": int(row["planned"]), "analysed": 0, "covered": 0, "unbounded": 0}
        )
        if item["planned"] != int(row["planned"]):
            raise ValueError(f"inconsistent planned count for {study}")
        estimate = (
            row["ll_sa_hom"] if tool_rows is None else tool_rows[f"{row['study']}:{row['run']}"]
        )
        item["analysed"] += 1
        item["covered"] += int(bool(estimate["covers"]))
        item["unbounded"] += int(not bool(estimate["bounded"]))

    def finish(counts: Mapping[str, int]) -> dict[str, Any]:
        analysed = counts["analysed"]
        planned = counts["planned"]
        return {
            "planned": planned,
            "analysed": analysed,
            "not_analysed": planned - analysed,
            "covered": counts["covered"],
            "unbounded": counts["unbounded"],
            "itt_coverage": counts["covered"] / planned if planned else math.nan,
            "analysed_coverage": counts["covered"] / analysed if analysed else math.nan,
            "unbounded_share_analysed": counts["unbounded"] / analysed if analysed else math.nan,
        }

    by_study = {study: finish(counts) for study, counts in sorted(studies.items())}
    total = {
        "planned": sum(c["planned"] for c in studies.values()),
        "analysed": sum(c["analysed"] for c in studies.values()),
        "covered": sum(c["covered"] for c in studies.values()),
        "unbounded": sum(c["unbounded"] for c in studies.values()),
    }
    out = finish(total)
    out["by_study"] = by_study
    return out


def reading_summary(
    rows: Sequence[Mapping[str, Any]], tool_rows: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    """Every deterministic comparative reading for one external tool."""
    differences = paired_differences(rows, tool_rows)
    return {
        "paired_differences": [encode_extended(v) for v in differences],
        "paired_bootstrap": paired_bootstrap(differences),
        "sign_summary": sign_summary(rows, tool_rows),
        "coverage": coverage_summary(rows, tool_rows),
        "ll_sa_hom_coverage": coverage_summary(rows),
    }


def expected_readings(tables: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Recompute the four tool readings from artifact per-table rows."""
    out: dict[str, Any] = {}
    for tool in TOOLS:
        tool_rows = {f"{row['study']}:{row['run']}": row["tools"][tool] for row in tables}
        out[tool] = reading_summary(tables, tool_rows)
    return out


def existence_agreement_rows(tables: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Per-table, per-model agreement of MSE's and lacuna's MLE-existence bits.

    ``check_extended_MLE`` returns status bits: 1 marks failure of the
    Fienberg--Rinaldo existence condition and 2 marks failure of the separate
    rank/identifiability condition. The comparison uses only MSE's existence bit,
    so statuses 0 and 2 are existence-positive for its boundary-adjusted extended
    fit. Lacuna's bit is finite conditional-MLE existence with no boundary cells.
    These are related but distinct estimands: disagreement is descriptive, not
    automatic proof of a bug. The raw status remains in every row so the
    identifiability bit is not erased.
    """
    rows: list[dict[str, Any]] = []
    for row in tables:
        lacuna = table_existence(row["table"])
        mse = row["existence"]["mse"]
        for model in model_labels():
            status = mse[model]
            mse_exists = status in (0, 2)
            rows.append(
                {
                    "study": row["study"],
                    "run": row["run"],
                    "model": model,
                    "lacuna_exists": lacuna[model],
                    "mse_status": status,
                    "mse_exists": mse_exists,
                    "agree": lacuna[model] == mse_exists,
                }
            )
    return rows


def _plain_int(value: Any) -> bool:
    return type(value) is int


def _finite_number(value: Any) -> bool:
    return type(value) in (int, float) and math.isfinite(float(value))


def _hex64(value: Any) -> bool:
    return type(value) is str and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _exact_keys(value: Mapping[str, Any], keys: set[str], path: str, errors: list[str]) -> None:
    missing = sorted(keys - set(value))
    extra = sorted(set(value) - keys)
    errors.extend(f"missing {path}.{key}" for key in missing)
    errors.extend(f"unexpected {path}.{key}" for key in extra)


def _extended_json_number(value: Any, signed: bool = False) -> bool:
    if _finite_number(value):
        return True
    return value == "inf" or (signed and value == "-inf")


def _validate_interval_row(value: Any, path: str, errors: list[str]) -> None:
    keys = {"point", "lo", "hi", "covers", "bounded", "abs_error", "error", "detail"}
    if not isinstance(value, Mapping):
        errors.append(f"{path} must be an object")
        return
    _exact_keys(value, keys, path, errors)
    point = value.get("point")
    lo = value.get("lo")
    hi = value.get("hi")
    if not _extended_json_number(point):
        errors.append(f"{path}.point must be a finite number or 'inf'")
    if not _finite_number(lo):
        errors.append(f"{path}.lo must be a finite number")
    if not _extended_json_number(hi):
        errors.append(f"{path}.hi must be a finite number or 'inf'")
    if type(value.get("covers")) is not bool:
        errors.append(f"{path}.covers must be boolean")
    if type(value.get("bounded")) is not bool:
        errors.append(f"{path}.bounded must be boolean")
    if not _extended_json_number(value.get("abs_error")):
        errors.append(f"{path}.abs_error must be a finite number or 'inf'")
    if value.get("error") is not None and not _finite_number(value.get("error")):
        errors.append(f"{path}.error must be a finite number or null")
    if not isinstance(value.get("detail"), Mapping):
        errors.append(f"{path}.detail must be an object")
    if _finite_number(lo) and _finite_number(hi) and float(lo) > float(hi):
        errors.append(f"{path}.lo must not exceed hi")
    if hi == "inf" and value.get("bounded") is True:
        errors.append(f"{path}.bounded must be false when hi is infinite")
    if type(value.get("bounded")) is bool:
        expected_bounded = _finite_number(point) and _finite_number(hi)
        if value["bounded"] != expected_bounded:
            errors.append(f"{path}.bounded contradicts the finiteness of point and hi")
    if point == "inf" and value.get("error") is not None:
        errors.append(f"{path}.error must be null when point is infinite")
    if _finite_number(point) and value.get("error") is None:
        errors.append(f"{path}.error must be numeric when point is finite")
    for key in ("point", "lo", "hi", "abs_error"):
        v = value.get(key)
        if _finite_number(v) and float(v) < 0:
            errors.append(f"{path}.{key} must be nonnegative")


def _validate_tool_interval_row(
    value: Any, path: str, errors: list[str], tool: str | None = None
) -> None:
    """Interval validation plus the runner-failure provenance required for tools."""
    _validate_interval_row(value, path, errors)
    if not isinstance(value, Mapping) or not isinstance(value.get("detail"), Mapping):
        return
    detail = value["detail"]
    raw_status = detail.get("raw_status")
    if raw_status not in {"ok", "error", "missing", "malformed"}:
        errors.append(f"{path}.detail.raw_status must be ok, error, missing or malformed")
    warnings = detail.get("warnings")
    if warnings is not None and (
        not isinstance(warnings, list) or not all(type(v) is str for v in warnings)
    ):
        errors.append(f"{path}.detail.warnings must be a list of strings")
    finite = bool(value.get("bounded"))
    if finite:
        if raw_status != "ok":
            errors.append(f"{path}: a finite tool row must come from raw status ok")
        if "tool_error" in detail or "error_category" in detail:
            errors.append(f"{path}: a finite tool row must not carry failure fields")
        if tool == "dga":
            cap_mass = detail.get("cap_posterior_mass")
            if not _finite_number(cap_mass) or not 0.0 <= float(cap_mass) <= 1.0:
                errors.append(f"{path}.detail.cap_posterior_mass must be in [0, 1]")
            if type(detail.get("cap_quantile")) is not bool:
                errors.append(f"{path}.detail.cap_quantile must be boolean")
    else:
        category = detail.get("error_category")
        if category not in {
            "tool_error",
            "nonfinite_numeric_output",
            "malformed_numeric_output",
            "raw_row_missing",
            "raw_tool_missing",
        }:
            errors.append(f"{path}.detail.error_category is missing or invalid")
        if type(detail.get("tool_error")) is not str or not detail.get("tool_error"):
            errors.append(f"{path}.detail.tool_error must be a nonempty string")


def _validate_coverage_counts(value: Any, path: str, errors: list[str]) -> None:
    keys = {
        "planned",
        "analysed",
        "not_analysed",
        "covered",
        "unbounded",
        "itt_coverage",
        "analysed_coverage",
        "unbounded_share_analysed",
    }
    if not isinstance(value, Mapping):
        errors.append(f"{path} must be an object")
        return
    _exact_keys(value, keys, path, errors)
    for key in ("planned", "analysed", "not_analysed", "covered", "unbounded"):
        if not _plain_int(value.get(key)) or value.get(key, -1) < 0:
            errors.append(f"{path}.{key} must be a nonnegative integer")
    for key in ("itt_coverage", "analysed_coverage", "unbounded_share_analysed"):
        v = value.get(key)
        if not _finite_number(v) or not 0.0 <= float(v) <= 1.0:
            errors.append(f"{path}.{key} must be a number in [0, 1]")
    if all(_plain_int(value.get(k)) for k in ("planned", "analysed", "not_analysed")):
        if value["analysed"] + value["not_analysed"] != value["planned"]:
            errors.append(f"{path}: analysed plus not_analysed must equal planned")
    if all(_plain_int(value.get(k)) for k in ("analysed", "covered", "unbounded")):
        if value["covered"] > value["analysed"] or value["unbounded"] > value["analysed"]:
            errors.append(f"{path}: covered and unbounded cannot exceed analysed")


def _validate_coverage(value: Any, path: str, errors: list[str]) -> None:
    if not isinstance(value, Mapping):
        errors.append(f"{path} must be an object")
        return
    keys = {
        "planned",
        "analysed",
        "not_analysed",
        "covered",
        "unbounded",
        "itt_coverage",
        "analysed_coverage",
        "unbounded_share_analysed",
        "by_study",
    }
    _exact_keys(value, keys, path, errors)
    without_studies = {k: v for k, v in value.items() if k != "by_study"}
    _validate_coverage_counts(without_studies, path, errors)
    studies = value.get("by_study")
    if not isinstance(studies, Mapping):
        errors.append(f"{path}.by_study must be an object")
        return
    _exact_keys(studies, {"study5", "study6s", "study7s"}, f"{path}.by_study", errors)
    for study in ("study5", "study6s", "study7s"):
        if study in studies:
            _validate_coverage_counts(studies[study], f"{path}.by_study.{study}", errors)


def _validate_reading(value: Any, path: str, tables_len: int, errors: list[str]) -> None:
    keys = {
        "paired_differences",
        "paired_bootstrap",
        "sign_summary",
        "coverage",
        "ll_sa_hom_coverage",
    }
    if not isinstance(value, Mapping):
        errors.append(f"{path} must be an object")
        return
    _exact_keys(value, keys, path, errors)
    differences = value.get("paired_differences")
    if not isinstance(differences, list) or len(differences) != tables_len:
        errors.append(f"{path}.paired_differences must be one row per table")
    elif not all(_extended_json_number(v, signed=True) for v in differences):
        errors.append(f"{path}.paired_differences entries must be finite numbers, 'inf' or '-inf'")

    boot = value.get("paired_bootstrap")
    boot_keys = {
        "runs",
        "draws",
        "seed",
        "mean",
        "finite_differences",
        "infinite_positive",
        "infinite_negative",
        "ci95",
        "reading",
        "interpretation",
    }
    if not isinstance(boot, Mapping):
        errors.append(f"{path}.paired_bootstrap must be an object")
    else:
        _exact_keys(boot, boot_keys, f"{path}.paired_bootstrap", errors)
        for key in (
            "runs",
            "draws",
            "seed",
            "finite_differences",
            "infinite_positive",
            "infinite_negative",
        ):
            if not _plain_int(boot.get(key)) or boot.get(key, -1) < 0:
                errors.append(f"{path}.paired_bootstrap.{key} must be a nonnegative integer")
        if boot.get("runs") != tables_len:
            errors.append(f"{path}.paired_bootstrap.runs must equal the number of tables")
        if boot.get("mean") != "undefined" and not _extended_json_number(
            boot.get("mean"), signed=True
        ):
            errors.append(
                f"{path}.paired_bootstrap.mean must be finite, 'inf', '-inf' or 'undefined'"
            )
        ci = boot.get("ci95")
        if (
            not isinstance(ci, list)
            or len(ci) != 2
            or not all(v == "undefined" or _extended_json_number(v, signed=True) for v in ci)
        ):
            errors.append(f"{path}.paired_bootstrap.ci95 must be two extended-real values")
        if boot.get("reading") not in {
            "ll_sa_hom lower interval score",
            "tool lower interval score",
            "not separated",
            "undefined",
        }:
            errors.append(f"{path}.paired_bootstrap.reading is invalid")
        if boot.get("interpretation") != NOMINAL_INFERENCE_NOTE:
            errors.append(f"{path}.paired_bootstrap.interpretation must be the nominal-use warning")

    sign = value.get("sign_summary")
    sign_keys = {
        "ll_sa_hom_wins",
        "tool_wins",
        "ties",
        "nominal_sign_p_dependence_ignoring",
        "interpretation",
    }
    if not isinstance(sign, Mapping):
        errors.append(f"{path}.sign_summary must be an object")
    else:
        _exact_keys(sign, sign_keys, f"{path}.sign_summary", errors)
        for key in ("ll_sa_hom_wins", "tool_wins", "ties"):
            if not _plain_int(sign.get(key)) or sign.get(key, -1) < 0:
                errors.append(f"{path}.sign_summary.{key} must be a nonnegative integer")
        pkey = "nominal_sign_p_dependence_ignoring"
        if not _finite_number(sign.get(pkey)) or not 0.0 <= float(sign.get(pkey, math.nan)) <= 1.0:
            errors.append(f"{path}.sign_summary.{pkey} must be in [0, 1]")
        if type(sign.get("interpretation")) is not str or "dependence-ignoring" not in sign.get(
            "interpretation", ""
        ):
            errors.append(f"{path}.sign_summary.interpretation must disclose dependence ignoring")
        if all(_plain_int(sign.get(k)) for k in ("ll_sa_hom_wins", "tool_wins", "ties")):
            if sign["ll_sa_hom_wins"] + sign["tool_wins"] + sign["ties"] != tables_len:
                errors.append(f"{path}.sign_summary counts must sum to the number of tables")

    _validate_coverage(value.get("coverage"), f"{path}.coverage", errors)
    _validate_coverage(value.get("ll_sa_hom_coverage"), f"{path}.ll_sa_hom_coverage", errors)


def _validate_table_row(value: Any, path: str, errors: list[str]) -> None:
    keys = {
        "study",
        "run",
        "table_index",
        "planned",
        "table",
        "truth",
        "ll_sa_hom",
        "union_count",
        "tools",
        "existence",
    }
    if not isinstance(value, Mapping):
        errors.append(f"{path} must be an object")
        return
    _exact_keys(value, keys, path, errors)
    if value.get("study") not in {"study5", "study6s", "study7s"}:
        errors.append(f"{path}.study is invalid")
    if type(value.get("run")) is not str or not value.get("run"):
        errors.append(f"{path}.run must be a nonempty string")
    for key in ("table_index", "planned", "truth", "union_count"):
        if not _plain_int(value.get(key)) or value.get(key, -1) < 0:
            errors.append(f"{path}.{key} must be a nonnegative integer")
    if _plain_int(value.get("planned")) and value.get("planned") <= 0:
        errors.append(f"{path}.planned must be positive")
    table = value.get("table")
    if (
        not isinstance(table, list)
        or len(table) != 8
        or not all(_plain_int(v) and v >= 0 for v in table)
    ):
        errors.append(f"{path}.table must be eight nonnegative integer counts")
    elif table[0] != 0:
        errors.append(f"{path}.table[0] must be zero")
    if _plain_int(value.get("truth")) and _plain_int(value.get("union_count")):
        if value["union_count"] > value["truth"]:
            errors.append(f"{path}.union_count cannot exceed truth")

    _validate_interval_row(value.get("ll_sa_hom"), f"{path}.ll_sa_hom", errors)
    tools = value.get("tools")
    if not isinstance(tools, Mapping):
        errors.append(f"{path}.tools must be an object")
    else:
        _exact_keys(tools, set(TOOLS), f"{path}.tools", errors)
        for tool in TOOLS:
            if tool in tools:
                _validate_tool_interval_row(tools[tool], f"{path}.tools.{tool}", errors, tool)

    if _plain_int(value.get("truth")):
        truth = int(value["truth"])
        estimates = {"ll_sa_hom": value.get("ll_sa_hom")}
        if isinstance(tools, Mapping):
            estimates.update({f"tools.{tool}": tools.get(tool) for tool in TOOLS})
        for name, estimate in estimates.items():
            if isinstance(estimate, Mapping) and type(estimate.get("covers")) is bool:
                hi = math.inf if estimate.get("hi") == "inf" else estimate.get("hi")
                lo = estimate.get("lo")
                if _finite_number(lo) and (isinstance(hi, float) or _finite_number(hi)):
                    expected = float(lo) <= truth <= float(hi)
                    if estimate["covers"] != expected:
                        errors.append(f"{path}.{name}.covers contradicts lo, hi and truth")

    exist = value.get("existence")
    if not isinstance(exist, Mapping):
        errors.append(f"{path}.existence must be an object")
    else:
        _exact_keys(exist, {"mse", "detail", "semantics"}, f"{path}.existence", errors)
        if exist.get("semantics") != EXISTENCE_SEMANTICS:
            errors.append(f"{path}.existence.semantics must exactly equal the frozen mapping")
        mse = exist.get("mse")
        detail = exist.get("detail")
        if not isinstance(mse, Mapping):
            errors.append(f"{path}.existence.mse must be an object")
        else:
            _exact_keys(mse, set(model_labels()), f"{path}.existence.mse", errors)
            for model in model_labels():
                if not _plain_int(mse.get(model)) or mse.get(model) not in (0, 1, 2, 3):
                    errors.append(f"{path}.existence.mse.{model} must be an integer in 0..3")
        if not isinstance(detail, Mapping):
            errors.append(f"{path}.existence.detail must be an object")
        else:
            _exact_keys(detail, set(model_labels()), f"{path}.existence.detail", errors)
            for model in model_labels():
                item = detail.get(model)
                ipath = f"{path}.existence.detail.{model}"
                if not isinstance(item, Mapping):
                    errors.append(f"{ipath} must be an object")
                    continue
                _exact_keys(item, {"error", "warnings"}, ipath, errors)
                error = item.get("error")
                if type(error) is not str and not (
                    isinstance(error, list) and all(type(part) is str for part in error)
                ):
                    errors.append(f"{ipath}.error must be a string or list of strings")
                warnings = item.get("warnings")
                if not isinstance(warnings, list) or not all(
                    type(part) is str for part in warnings
                ):
                    errors.append(f"{ipath}.warnings must be a list of strings")


def _validate_digest_object(value: Any, path: str, errors: list[str], allow_empty: bool) -> None:
    keys = {"sha256", "bytes", "path"}
    if not isinstance(value, Mapping):
        errors.append(f"{path} must be an object")
        return
    _exact_keys(value, keys, path, errors)
    if not _hex64(value.get("sha256")):
        errors.append(f"{path}.sha256 must be lowercase 64 hex")
    if not _plain_int(value.get("bytes")) or value.get("bytes", -1) < 0:
        errors.append(f"{path}.bytes must be a nonnegative integer")
    if not allow_empty and value.get("bytes") == 0:
        errors.append(f"{path}.bytes must be positive")
    if type(value.get("path")) is not str or not value.get("path"):
        errors.append(f"{path}.path must be a nonempty string")


def _validate_estimation_input(value: Any, errors: list[str]) -> None:
    keys = {"sha256", "bytes", "rows"}
    path = "artifact.estimation_input"
    if not isinstance(value, Mapping):
        errors.append(f"{path} must be an object")
        return
    _exact_keys(value, keys, path, errors)
    expected = {
        "sha256": ESTIMATION_INPUT_SHA256,
        "bytes": ESTIMATION_INPUT_BYTES,
        "rows": ESTIMATION_INPUT_ROWS,
    }
    for key, wanted in expected.items():
        if value.get(key) != wanted:
            errors.append(f"{path}.{key} does not match the frozen truth-limited CSV")


def _validate_environment(value: Any, errors: list[str]) -> None:
    path = "artifact.environment"
    keys = {
        "platform",
        "r_version",
        "base_image",
        "image_digest",
        "snapshot",
        "package_installation_mode",
        "package_lock_sha256",
        "apt_lock_sha256",
        "apt_package_versions",
        "base_adjacent_package_versions",
        "gsl",
        "environment_variables",
    }
    if not isinstance(value, Mapping):
        errors.append(f"{path} must be an object")
        return
    _exact_keys(value, keys, path, errors)
    if value.get("platform") != PLATFORM:
        errors.append(f"{path}.platform must be {PLATFORM}")
    if value.get("r_version") != "4.4.2":
        errors.append(f"{path}.r_version must be 4.4.2")
    base = value.get("base_image")
    if not isinstance(base, Mapping):
        errors.append(f"{path}.base_image must be an object")
    else:
        _exact_keys(base, {"reference", "digest"}, f"{path}.base_image", errors)
        if base.get("reference") != BASE_IMAGE_REFERENCE:
            errors.append(f"{path}.base_image.reference does not match the frozen base")
        if base.get("digest") != BASE_IMAGE_DIGEST:
            errors.append(f"{path}.base_image.digest does not match the frozen base digest")
    digest = value.get("image_digest")
    if (
        type(digest) is not str
        or not digest.startswith("sha256:")
        or not _hex64(digest.removeprefix("sha256:"))
    ):
        errors.append(f"{path}.image_digest must be 'sha256:' plus lowercase 64 hex")
    snapshot = value.get("snapshot")
    if not isinstance(snapshot, Mapping):
        errors.append(f"{path}.snapshot must be an object")
    else:
        _exact_keys(snapshot, {"url", "indexes"}, f"{path}.snapshot", errors)
        if snapshot.get("url") != SNAPSHOT_URL:
            errors.append(f"{path}.snapshot.url does not match the frozen noble snapshot")
        indexes = snapshot.get("indexes")
        if not isinstance(indexes, Mapping):
            errors.append(f"{path}.snapshot.indexes must be an object")
        else:
            _exact_keys(indexes, {"source", "binary"}, f"{path}.snapshot.indexes", errors)
            for name in ("source", "binary"):
                expected = SNAPSHOT_INDEXES[name]
                actual = indexes.get(name)
                ipath = f"{path}.snapshot.indexes.{name}"
                if not isinstance(actual, Mapping):
                    errors.append(f"{ipath} must be an object")
                    continue
                _exact_keys(actual, {"path", "bytes", "sha256"}, ipath, errors)
                for key, wanted in expected.items():
                    if actual.get(key) != wanted:
                        errors.append(f"{ipath}.{key} does not match the frozen package index")
    if value.get("package_installation_mode") != PACKAGE_INSTALLATION_MODE:
        errors.append(f"{path}.package_installation_mode must be {PACKAGE_INSTALLATION_MODE}")
    for key in ("package_lock_sha256", "apt_lock_sha256"):
        if not _hex64(value.get(key)):
            errors.append(f"{path}.{key} must be lowercase 64 hex")
    if value.get("apt_package_versions") != APT_PACKAGE_VERSIONS:
        errors.append(f"{path}.apt_package_versions must exactly equal the frozen noble GSL pins")
    base_versions = value.get("base_adjacent_package_versions")
    if not isinstance(base_versions, Mapping):
        errors.append(f"{path}.base_adjacent_package_versions must be an object")
    else:
        _exact_keys(
            base_versions,
            set(BASE_ADJACENT_SNAPSHOT_VERSIONS),
            f"{path}.base_adjacent_package_versions",
            errors,
        )
        for package in BASE_ADJACENT_SNAPSHOT_VERSIONS:
            if type(base_versions.get(package)) is not str or not base_versions.get(package):
                errors.append(
                    f"{path}.base_adjacent_package_versions.{package} must record a version string"
                )
    gsl = value.get("gsl")
    if not isinstance(gsl, Mapping):
        errors.append(f"{path}.gsl must be an object")
    else:
        _exact_keys(gsl, {"version", "linked"}, f"{path}.gsl", errors)
        if gsl.get("version") != "2.7.1":
            errors.append(f"{path}.gsl.version must be 2.7.1")
        if gsl.get("linked") is not True:
            errors.append(f"{path}.gsl.linked must be true")
    if value.get("environment_variables") != FROZEN_ENVIRONMENT_VARIABLES:
        errors.append(
            f"{path}.environment_variables must exactly equal the frozen single-thread set"
        )


def _validate_build(value: Any, errors: list[str]) -> None:
    path = "artifact.build"
    keys = {
        "dockerfile_sha256",
        "runner_sha256",
        "context_sha256",
        "command_sha256",
        "image_id",
        "input_mounted",
        "argv",
        "lock_path",
    }
    if not isinstance(value, Mapping):
        errors.append(f"{path} must be an object")
        return
    _exact_keys(value, keys, path, errors)
    for key in ("dockerfile_sha256", "runner_sha256", "context_sha256", "command_sha256"):
        if not _hex64(value.get(key)):
            errors.append(f"{path}.{key} must be lowercase 64 hex")
    image_id = value.get("image_id")
    if (
        type(image_id) is not str
        or not image_id.startswith("sha256:")
        or not _hex64(image_id.removeprefix("sha256:"))
    ):
        errors.append(f"{path}.image_id must be 'sha256:' plus lowercase 64 hex")
    if value.get("input_mounted") is not False:
        errors.append(f"{path}.input_mounted must be false: build is infrastructure only")
    argv = value.get("argv")
    if not isinstance(argv, list) or not argv or not all(type(v) is str and v for v in argv):
        errors.append(f"{path}.argv must be a nonempty list of nonempty strings")
    elif argv[:3] != ["flock", EXECUTION_LOCK_PATH, CONTAINER_ENGINE]:
        errors.append(f"{path}.argv must start with the serialized flock docker invocation")
    elif "build" not in argv or "--platform=linux/amd64" not in argv:
        errors.append(f"{path}.argv must be the pinned linux/amd64 docker build command")
    else:
        expected = command_manifest("sha256:" + "0" * 64, 1)["build"]["argv"]
        if argv != expected:
            errors.append(f"{path}.argv must exactly equal the frozen build command")
    if value.get("lock_path") != EXECUTION_LOCK_PATH:
        errors.append(f"{path}.lock_path must be the frozen serialization lock path")


def _validate_command(value: Any, errors: list[str]) -> None:
    path = "artifact.command"
    keys = {
        "manifest_sha256",
        "argv",
        "input_path",
        "output_path",
        "network",
        "read_only",
        "cap_drop_all",
        "no_new_privileges",
        "cpus",
        "memory",
        "attempts",
        "exit_status",
        "exit_status_path",
        "stdout_path",
        "stderr_path",
        "image_id",
        "timeout_seconds",
        "tmpfs",
        "input_mount",
        "output_mount",
        "lock_path",
    }
    if not isinstance(value, Mapping):
        errors.append(f"{path} must be an object")
        return
    _exact_keys(value, keys, path, errors)
    if not _hex64(value.get("manifest_sha256")):
        errors.append(f"{path}.manifest_sha256 must be lowercase 64 hex")
    argv = value.get("argv")
    if not isinstance(argv, list) or not argv or not all(type(v) is str and v for v in argv):
        errors.append(f"{path}.argv must be a nonempty list of nonempty strings")
    elif argv[:3] != ["flock", EXECUTION_LOCK_PATH, CONTAINER_ENGINE]:
        errors.append(f"{path}.argv must start with the serialized flock docker invocation")
    for key in ("input_path", "output_path", "stdout_path", "stderr_path", "exit_status_path"):
        if type(value.get(key)) is not str or not value.get(key):
            errors.append(f"{path}.{key} must be a nonempty string")
    run_dir = EXECUTION_OUTPUT_HOST_PATH.rsplit("/", 1)[0]
    exact_paths = {
        "input_path": "/input/estimation.csv",
        "output_path": "/output",
        "stdout_path": f"{run_dir}/stdout.txt",
        "stderr_path": f"{run_dir}/stderr.txt",
        "exit_status_path": f"{run_dir}/exit-status.txt",
    }
    for key, wanted in exact_paths.items():
        if type(value.get(key)) is str and value.get(key) != wanted:
            errors.append(f"{path}.{key} must be the frozen path {wanted}")
    if value.get("network") != "none":
        errors.append(f"{path}.network must be none")
    for key in ("read_only", "cap_drop_all", "no_new_privileges"):
        if value.get(key) is not True:
            errors.append(f"{path}.{key} must be true")
    if value.get("cpus") != 2:
        errors.append(f"{path}.cpus must be 2")
    if value.get("memory") != "4g":
        errors.append(f"{path}.memory must be 4g")
    if value.get("attempts") != 1:
        errors.append(f"{path}.attempts must be exactly 1")
    if not _plain_int(value.get("exit_status")):
        errors.append(f"{path}.exit_status must be an integer")
    image_id = value.get("image_id")
    if (
        type(image_id) is not str
        or not image_id.startswith("sha256:")
        or not _hex64(image_id.removeprefix("sha256:"))
    ):
        errors.append(f"{path}.image_id must be 'sha256:' plus lowercase 64 hex")
    if not _plain_int(value.get("timeout_seconds")) or value.get("timeout_seconds", 0) <= 0:
        errors.append(f"{path}.timeout_seconds must be a positive integer")
    if value.get("tmpfs") != "/tmp:rw,noexec,nosuid,size=128m":
        errors.append(f"{path}.tmpfs does not match the frozen tmpfs policy")
    input_mount = value.get("input_mount")
    if not isinstance(input_mount, Mapping):
        errors.append(f"{path}.input_mount must be an object")
    else:
        _exact_keys(input_mount, {"src", "dst", "readonly"}, f"{path}.input_mount", errors)
        if input_mount.get("src") != EXECUTION_INPUT_HOST_PATH:
            errors.append(f"{path}.input_mount.src must be the frozen estimation CSV path")
        if input_mount.get("dst") != "/input/estimation.csv":
            errors.append(f"{path}.input_mount.dst must be /input/estimation.csv")
        if input_mount.get("readonly") is not True:
            errors.append(f"{path}.input_mount.readonly must be true")
    output_mount = value.get("output_mount")
    if not isinstance(output_mount, Mapping):
        errors.append(f"{path}.output_mount must be an object")
    else:
        _exact_keys(
            output_mount,
            {"src", "dst", "readonly", "empty_before_run"},
            f"{path}.output_mount",
            errors,
        )
        if output_mount.get("src") != EXECUTION_OUTPUT_HOST_PATH:
            errors.append(f"{path}.output_mount.src must be the frozen empty output directory")
        if output_mount.get("dst") != "/output":
            errors.append(f"{path}.output_mount.dst must be /output")
        if output_mount.get("readonly") is not False:
            errors.append(f"{path}.output_mount.readonly must be false")
        if output_mount.get("empty_before_run") is not True:
            errors.append(f"{path}.output_mount.empty_before_run must be true")
    if value.get("lock_path") != EXECUTION_LOCK_PATH:
        errors.append(f"{path}.lock_path must be the frozen serialization lock path")
    if isinstance(argv, list) and len(argv) >= 7:
        if argv[-7:] != [
            "/usr/bin/timeout",
            f"--kill-after={TIMEOUT_KILL_AFTER}",
            str(value.get("timeout_seconds")),
            "Rscript",
            "/opt/prior-tools/runner.R",
            "/input/estimation.csv",
            "/output",
        ]:
            errors.append(
                f"{path}.argv must end with the frozen in-container timeout runner invocation"
            )
        elif (
            type(image_id) is str
            and image_id.startswith("sha256:")
            and _hex64(image_id.removeprefix("sha256:"))
            and _plain_int(value.get("timeout_seconds"))
            and value.get("timeout_seconds", 0) > 0
        ):
            expected = command_manifest(image_id, value["timeout_seconds"])["measurement"]["argv"]
            if argv != expected:
                errors.append(f"{path}.argv must exactly equal the frozen measurement command")


def validate_artifact_schema(value: Mapping[str, Any]) -> list[str]:
    """Return deep schema violations in a future real artifact; never fabricate one."""
    keys = {
        "post_hoc",
        "inference_status",
        "commit",
        "environment",
        "build",
        "command",
        "package_versions",
        "runtime_package_versions",
        "transitive_package_versions",
        "tool_arguments",
        "input_sha256",
        "estimation_input",
        "raw_output",
        "stdout",
        "stderr",
        "tables",
        "readings",
        "existence_agreement",
    }
    if not isinstance(value, Mapping):
        return ["artifact must be an object"]
    errors: list[str] = []
    _exact_keys(value, keys, "artifact", errors)
    if value.get("post_hoc") is not True:
        errors.append("artifact.post_hoc must be true")
    if value.get("inference_status") != INFERENCE_LABEL:
        errors.append(
            "artifact.inference_status must exactly state the post hoc descriptive status"
        )
    commit = value.get("commit")
    if (
        type(commit) is not str
        or len(commit) != 40
        or not all(c in "0123456789abcdef" for c in commit)
    ):
        errors.append("artifact.commit must be a lowercase 40-hex commit")
    _validate_environment(value.get("environment"), errors)
    _validate_build(value.get("build"), errors)
    _validate_command(value.get("command"), errors)
    environment = value.get("environment")
    build = value.get("build")
    command = value.get("command")
    if isinstance(environment, Mapping) and isinstance(build, Mapping):
        if environment.get("image_digest") != build.get("image_id"):
            errors.append("artifact.environment.image_digest must equal artifact.build.image_id")
    if isinstance(build, Mapping) and isinstance(command, Mapping):
        if build.get("image_id") != command.get("image_id"):
            errors.append("artifact.build.image_id must equal artifact.command.image_id")
    raw_output = value.get("raw_output")
    stdout = value.get("stdout")
    stderr = value.get("stderr")
    if isinstance(command, Mapping) and isinstance(stdout, Mapping):
        if command.get("stdout_path") != stdout.get("path"):
            errors.append("artifact.stdout.path must equal artifact.command.stdout_path")
    if isinstance(command, Mapping) and isinstance(stderr, Mapping):
        if command.get("stderr_path") != stderr.get("path"):
            errors.append("artifact.stderr.path must equal artifact.command.stderr_path")
    if isinstance(raw_output, Mapping) and type(raw_output.get("path")) is str:
        prefix = EXECUTION_OUTPUT_HOST_PATH.rstrip("/") + "/"
        if not raw_output["path"].startswith(prefix):
            errors.append("artifact.raw_output.path must be inside the frozen output mount")
    if value.get("package_versions") != VERSIONS:
        errors.append("artifact.package_versions must exactly equal the pinned upstream versions")
    if value.get("runtime_package_versions") != RUNTIME_PACKAGE_VERSIONS:
        errors.append(
            "artifact.runtime_package_versions must exactly equal pinned R runtime spellings"
        )
    if value.get("transitive_package_versions") != TRANSITIVE_PACKAGE_VERSIONS:
        errors.append("artifact.transitive_package_versions must exactly equal the pinned closure")
    if value.get("tool_arguments") != TOOL_ARGUMENTS:
        errors.append("artifact.tool_arguments must exactly equal the pinned arguments")
    hashes = value.get("input_sha256")
    if not isinstance(hashes, Mapping):
        errors.append("artifact.input_sha256 must be an object")
    else:
        _exact_keys(hashes, {"study5", "study6s", "study7s"}, "artifact.input_sha256", errors)
        for study in ("study5", "study6s", "study7s"):
            if not _hex64(hashes.get(study)):
                errors.append(f"artifact.input_sha256.{study} must be lowercase 64 hex")
            elif hashes.get(study) != SOURCE_ARTIFACT_SHA256[study]:
                errors.append(
                    f"artifact.input_sha256.{study} does not match the frozen source artifact"
                )
    _validate_estimation_input(value.get("estimation_input"), errors)
    _validate_digest_object(value.get("raw_output"), "artifact.raw_output", errors, False)
    _validate_digest_object(value.get("stdout"), "artifact.stdout", errors, True)
    _validate_digest_object(value.get("stderr"), "artifact.stderr", errors, True)

    tables = value.get("tables")
    if not isinstance(tables, list) or not tables:
        errors.append("artifact.tables must be a nonempty list")
        tables_len = 0
    else:
        tables_len = len(tables)
        if tables_len != ESTIMATION_INPUT_ROWS:
            errors.append(
                f"artifact.tables must contain exactly {ESTIMATION_INPUT_ROWS} rows; "
                "omission or extra-table substitution is invalid"
            )
        seen: set[tuple[str, str]] = set()
        planned: dict[str, int] = {}
        for i, row in enumerate(tables):
            _validate_table_row(row, f"artifact.tables[{i}]", errors)
            if (
                isinstance(row, Mapping)
                and type(row.get("study")) is str
                and type(row.get("run")) is str
            ):
                key = (row["study"], row["run"])
                if key in seen:
                    errors.append(f"artifact.tables[{i}] duplicates {key[0]}:{key[1]}")
                seen.add(key)
                if _plain_int(row.get("planned")):
                    old = planned.setdefault(row["study"], row["planned"])
                    if old != row["planned"]:
                        errors.append(
                            f"artifact.tables[{i}].planned is inconsistent within {row['study']}"
                        )

    readings = value.get("readings")
    if not isinstance(readings, Mapping):
        errors.append("artifact.readings must be an object")
    else:
        _exact_keys(readings, set(TOOLS), "artifact.readings", errors)
        for tool in TOOLS:
            if tool in readings:
                _validate_reading(readings[tool], f"artifact.readings.{tool}", tables_len, errors)

    agreement = value.get("existence_agreement")
    agreement_keys = {"study", "run", "model", "lacuna_exists", "mse_status", "mse_exists", "agree"}
    if not isinstance(agreement, list):
        errors.append("artifact.existence_agreement must be a list")
    else:
        if tables_len and len(agreement) != tables_len * len(model_labels()):
            errors.append(
                "artifact.existence_agreement must contain one row per table and identifiable model"
            )
        for i, row in enumerate(agreement):
            path = f"artifact.existence_agreement[{i}]"
            if not isinstance(row, Mapping):
                errors.append(f"{path} must be an object")
                continue
            _exact_keys(row, agreement_keys, path, errors)
            if row.get("study") not in {"study5", "study6s", "study7s"}:
                errors.append(f"{path}.study is invalid")
            if type(row.get("run")) is not str or not row.get("run"):
                errors.append(f"{path}.run must be a nonempty string")
            if row.get("model") not in set(model_labels()):
                errors.append(f"{path}.model is not an identifiable three-witness model")
            if not _plain_int(row.get("mse_status")) or row.get("mse_status") not in (0, 1, 2, 3):
                errors.append(f"{path}.mse_status must be an integer in 0..3")
            for key in ("lacuna_exists", "mse_exists", "agree"):
                if type(row.get(key)) is not bool:
                    errors.append(f"{path}.{key} must be boolean")
            if _plain_int(row.get("mse_status")) and row.get("mse_status") in (0, 1, 2, 3):
                expected_exists = row["mse_status"] in (0, 2)
                if type(row.get("mse_exists")) is bool and row["mse_exists"] != expected_exists:
                    errors.append(f"{path}.mse_exists contradicts mse_status")
                if type(row.get("lacuna_exists")) is bool and type(row.get("mse_exists")) is bool:
                    if row.get("agree") != (row["lacuna_exists"] == row["mse_exists"]):
                        errors.append(f"{path}.agree contradicts lacuna_exists and mse_exists")
    return errors


def compare_json(expected: Any, actual: Any, path: str, errors: list[str]) -> None:
    """Compare deterministic JSON exactly, allowing JSON's int/float spelling equivalence."""
    if type(expected) is bool or type(actual) is bool or expected is None or actual is None:
        if expected != actual or type(expected) is not type(actual):
            errors.append(f"{path}: expected {expected!r}, found {actual!r}")
        return
    if type(expected) is int:
        if type(actual) is not int or expected != actual:
            errors.append(f"{path}: expected {expected!r}, found {actual!r}")
        return
    if type(expected) is float:
        if not _finite_number(actual) or float(actual) != expected:
            errors.append(f"{path}: expected {expected!r}, found {actual!r}")
        return
    if type(expected) is not type(actual):
        errors.append(
            f"{path}: expected type {type(expected).__name__}, found {type(actual).__name__}"
        )
        return
    if isinstance(expected, str):
        if expected != actual:
            errors.append(f"{path}: expected {expected!r}, found {actual!r}")
        return
    if isinstance(expected, list):
        if len(expected) != len(actual):
            errors.append(f"{path}: expected length {len(expected)}, found {len(actual)}")
            return
        for i, (e, a) in enumerate(zip(expected, actual, strict=True)):
            compare_json(e, a, f"{path}[{i}]", errors)
        return
    if isinstance(expected, Mapping):
        if set(expected) != set(actual):
            errors.append(f"{path}: object keys differ")
            return
        for key in sorted(expected):
            compare_json(expected[key], actual[key], f"{path}.{key}", errors)
        return
    if expected != actual:
        errors.append(f"{path}: expected {expected!r}, found {actual!r}")


def verify_artifact(value: Mapping[str, Any], root: Path = ROOT) -> list[str]:
    """Validate and deterministically recompute every offline-checkable claim.

    The R-generated per-table tool rows are inputs to this check. Everything
    derived from them offline is recomputed here: paired score differences,
    their seeded bootstrap interval, sign summaries, coverage rows and the
    exact MLE-existence agreement rows. Committed study inputs and their hashes
    are also compared so a well-formed artifact cannot silently score another
    table set.
    """
    errors = validate_artifact_schema(value)
    if errors:
        return errors

    expected_hashes = input_hashes(root)
    compare_json(expected_hashes, value["input_sha256"], "artifact.input_sha256", errors)

    rows = extract_committed_tables(root)
    compare_json(
        estimation_input_metadata(rows),
        value["estimation_input"],
        "artifact.estimation_input",
        errors,
    )
    tables = value["tables"]
    if len(tables) != len(rows):
        errors.append(f"artifact.tables: expected {len(rows)} committed rows, found {len(tables)}")
        return errors
    committed_keys = (
        "study",
        "run",
        "table_index",
        "planned",
        "table",
        "truth",
        "ll_sa_hom",
        "union_count",
    )
    for i, (expected, actual) in enumerate(zip(rows, tables, strict=True)):
        compare_json(
            {key: expected[key] for key in committed_keys},
            {key: actual[key] for key in committed_keys},
            f"artifact.tables[{i}]",
            errors,
        )

    compare_json(expected_readings(tables), value["readings"], "artifact.readings", errors)
    compare_json(
        existence_agreement_rows(tables),
        value["existence_agreement"],
        "artifact.existence_agreement",
        errors,
    )
    return errors


def dockerfile(snapshot_url: str = SNAPSHOT_URL, base_image: str = BASE_IMAGE) -> str:
    """Return the byte-pinned runtime Dockerfile text; rendering is not pulling or execution.

    The runtime lane owns the canonical file. The harness keeps this read-only
    accessor so cross-contract tests compare the same bytes rather than a second,
    diverging renderer. Non-default arguments are rejected because there is no
    floating recipe to render.
    """
    if snapshot_url != SNAPSHOT_URL or base_image != BASE_IMAGE:
        raise ValueError("the prior-tools Dockerfile is byte-pinned; no floating render arguments")
    return (ROOT / "containers" / "prior-tools" / "Dockerfile").read_text()


def runtime_isolation_requirements() -> dict[str, Any]:
    """The enforceable container-isolation shape the command manifest must record."""
    return {
        "network": "none",
        "read_only": True,
        "cap_drop_all": True,
        "no_new_privileges": True,
        "cpus": 2,
        "memory": "4g",
        "tmpfs": "/tmp:rw,noexec,nosuid,size=128m",
        "input_mount": {"dst": "/input/estimation.csv", "readonly": True},
        "output_mount": {"dst": "/output", "empty_before_run": True},
        "forbidden_mounts": [
            "repository",
            "home directory",
            "docker socket",
            "environment secrets",
            "truth files",
            "estimator artifacts",
        ],
        "timeout": {
            "mechanism": "in-container /usr/bin/timeout",
            "kill_after": TIMEOUT_KILL_AFTER,
        },
        "environment_variables": dict(FROZEN_ENVIRONMENT_VARIABLES),
        "attempts": 1,
    }


def command_manifest(image_id: str, timeout_seconds: int) -> dict[str, Any]:
    """Render the two-command pre-outcome manifest shape without executing it.

    The build command is infrastructure before measurement freeze; the measurement
    command is the single authorized container invocation after measurement freeze.
    Redirections are represented as paths because they are shell operators rather
    than argv entries. The caller supplies the already built local image id and the
    frozen timeout; this function fills neither from outcome information.
    """
    if not image_id.startswith("sha256:") or len(image_id) != 71:
        raise ValueError("image_id must be sha256: plus lowercase 64 hex")
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be positive")
    image_hex = image_id.removeprefix("sha256:")
    if not _hex64(image_hex):
        raise ValueError("image_id must be sha256: plus lowercase 64 hex")
    run_dir = MEASUREMENT_RUN_DIR
    build_argv = [
        "flock",
        EXECUTION_LOCK_PATH,
        CONTAINER_ENGINE,
        "build",
        "--platform=linux/amd64",
        f"--iidfile={run_dir}/image.id",
        "-t",
        "lacuna-prior-tools:preoutcome",
        f"{MEASUREMENT_REPO_ROOT}/containers/prior-tools",
    ]
    measurement_argv = [
        "flock",
        EXECUTION_LOCK_PATH,
        CONTAINER_ENGINE,
        "run",
        "--rm",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--cpus=2",
        "--memory=4g",
        *(
            entry
            for name in sorted(FROZEN_ENVIRONMENT_VARIABLES)
            for entry in ("--env", f"{name}={FROZEN_ENVIRONMENT_VARIABLES[name]}")
        ),
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=128m",
        "--mount",
        f"type=bind,src={EXECUTION_INPUT_HOST_PATH},dst=/input/estimation.csv,readonly",
        "--mount",
        f"type=bind,src={EXECUTION_OUTPUT_HOST_PATH},dst=/output",
        image_id,
        "/usr/bin/timeout",
        f"--kill-after={TIMEOUT_KILL_AFTER}",
        str(timeout_seconds),
        "Rscript",
        "/opt/prior-tools/runner.R",
        "/input/estimation.csv",
        "/output",
    ]
    return {
        "schema_version": 1,
        "lock_path": EXECUTION_LOCK_PATH,
        "build": {
            "stage": "infrastructure before measurement freeze",
            "argv": build_argv,
            "input_mounted": False,
        },
        "measurement": {
            "stage": "exactly one invocation after measurement freeze",
            "argv": measurement_argv,
            "input_mount": {
                "src": EXECUTION_INPUT_HOST_PATH,
                "dst": "/input/estimation.csv",
                "readonly": True,
            },
            "output_mount": {
                "src": EXECUTION_OUTPUT_HOST_PATH,
                "dst": "/output",
                "readonly": False,
                "empty_before_run": True,
            },
            "stdout_path": f"{run_dir}/stdout.txt",
            "stderr_path": f"{run_dir}/stderr.txt",
            "exit_status_path": f"{run_dir}/exit-status.txt",
            "timeout_seconds": timeout_seconds,
            "attempts": 1,
        },
    }


def argument_manifest(snapshot_url: str | None = SNAPSHOT_URL) -> dict[str, Any]:
    """Pinned argument/environment manifest for the future run; no execution is asserted."""
    rows = extract_committed_tables()
    return {
        "inference_status": INFERENCE_LABEL,
        "platform": PLATFORM,
        "base_image": {"reference": BASE_IMAGE_REFERENCE, "digest": BASE_IMAGE_DIGEST},
        "snapshot_url": snapshot_url,
        "snapshot_status": (
            "pinned coordinates; no snapshot, image or package has been fetched by this harness"
        ),
        "snapshot_indexes": json.loads(json.dumps(SNAPSHOT_INDEXES)),
        "package_installation_mode": PACKAGE_INSTALLATION_MODE,
        "versions": dict(VERSIONS),
        "runtime_package_versions": dict(RUNTIME_PACKAGE_VERSIONS),
        "transitive_package_versions": dict(TRANSITIVE_PACKAGE_VERSIONS),
        "base_adjacent_snapshot_versions": dict(BASE_ADJACENT_SNAPSHOT_VERSIONS),
        "apt_package_versions": dict(APT_PACKAGE_VERSIONS),
        "ubuntu_snapshot": UBUNTU_SNAPSHOT_ID,
        "apt_debs": json.loads(json.dumps(APT_DEBS)),
        "environment_variables": dict(FROZEN_ENVIRONMENT_VARIABLES),
        "estimation_input": estimation_input_metadata(rows),
        "input_validation": {
            "requires_exact_sha256": True,
            "requires_exact_bytes_and_rows": True,
            "requires_structural_zero_in_c0": True,
            "bit_order_controls": json.loads(json.dumps(BIT_ORDER_CONTROLS)),
        },
        "tool_arguments": json.loads(json.dumps(TOOL_ARGUMENTS)),
        "runtime_isolation": runtime_isolation_requirements(),
        "runner_static_requirements": {
            "no_network_access": True,
            "no_repository_paths": True,
            "no_truth_score_or_estimator_join": True,
            "no_retry_loop": True,
            "abort_before_study_rows_on_control_failure": True,
        },
        "error_policy": {
            "tool_error": "unbounded row with detail",
            "nonfinite_or_malformed_numeric_output": "unbounded row with detail",
            "warning": "retained as text; never alone a success or failure",
            "missing_tool_row": "unbounded row; no omission or substitution",
            "missing_table_row": "structural assembly failure; the run cannot be scored",
            "infrastructure_crash_after_measurement_start": "invalid run, not a table outcome",
        },
        "paired_bootstrap": {
            "seed": BOOT_SEED,
            "draws": BOOT_DRAWS,
            "resampling_unit": "run",
            "quantile": "exact linear percentile interpolation",
            "interpretation": NOMINAL_INFERENCE_NOTE,
        },
    }


def check_artifact() -> int:
    if not ARTIFACT.exists():
        print(
            f"missing {ARTIFACT.relative_to(ROOT)}: no authorized external R run has produced it",
            file=sys.stderr,
        )
        return 2
    try:
        artifact = json.loads(ARTIFACT.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        print(f"cannot parse {ARTIFACT.relative_to(ROOT)}: {exc}", file=sys.stderr)
        return 1
    errors = verify_artifact(artifact)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(
        "prior-tools artifact verified: schema, committed inputs, paired differences, "
        "bootstrap intervals, sign summaries, coverage and existence agreement recomputed"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="check a real artifact once it exists")
    parser.add_argument(
        "--extract-only",
        action="store_true",
        help="print extraction counts without writing anything",
    )
    parser.add_argument(
        "--write-estimation-input",
        type=Path,
        metavar="PATH",
        help="write the truth-limited estimation CSV to a new PATH",
    )
    args = parser.parse_args(argv)
    if args.check:
        return check_artifact()
    rows = extract_committed_tables()
    if args.write_estimation_input is not None:
        try:
            digest, count = write_estimation_input(args.write_estimation_input, rows)
        except (OSError, ValueError) as exc:
            print(f"cannot write truth-limited estimation input: {exc}", file=sys.stderr)
            return 1
        print(
            json.dumps(
                {
                    "path": str(args.write_estimation_input),
                    "rows": count,
                    "sha256": digest,
                },
                sort_keys=True,
            )
        )
        return 0
    if args.extract_only:
        counts: dict[str, int] = {}
        for row in rows:
            counts[row["study"]] = counts.get(row["study"], 0) + 1
        print(json.dumps({"tables": len(rows), "by_study": counts}, sort_keys=True))
        return 0
    print(
        "offline harness only; external R measurement is blocked and no artifact was written",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
