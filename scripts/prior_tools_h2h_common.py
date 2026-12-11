"""Shared pinned constants and exact model-existence primitives for the prior-tools harness.

Moved verbatim out of scripts/prior_tools_h2h.py so no unsealed script exceeds the
1,500-line engineering limit; the entry point re-exports every public name.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import study6s_lib as s6

from lacuna.estimators import existence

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
