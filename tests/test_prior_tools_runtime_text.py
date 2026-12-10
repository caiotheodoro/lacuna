from __future__ import annotations

import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "containers" / "prior-tools" / "runner.R"
DOCKERFILE = ROOT / "containers" / "prior-tools" / "Dockerfile"
PROTOCOL = ROOT / "docs" / "PRIOR-TOOLS-RUN.md"


def test_implementation_file_hashes_match_the_protocol_byte_pins():
    expected = {
        DOCKERFILE: "46f69809299e4e2f479eb54856d8d4fbfdfc92f7593ab8fce3457ec4473be3ce",
        RUNNER: "3c5f82a76df33867ccb32ebcd7cd10485cdfbdf9e33170b67d8a798ccba89ae5",
    }
    protocol = PROTOCOL.read_text()
    for path, digest in expected.items():
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
        assert digest in protocol


def test_dockerfile_pins_base_snapshot_indexes_packages_and_gsl():
    text = DOCKERFILE.read_text()
    assert (
        "rocker/r-ver:4.4.2@sha256:"
        + "df26749182af64d5263bf64149d51a427b476ed28c4e046997143be3f97fdd7c"
        in text
    )
    assert "packagemanager.posit.co/cran/__linux__/noble/2026-10-23" in text
    assert "jammy" not in text
    assert "2026-10-22" not in text
    assert "5412307L" in text
    assert "71a9c8ad2c82a57db6fe04aa37557e2fe2dbce99a78f050c2c01c0581236f86e" in text
    assert "6075011L" in text
    assert "02e61e3626ec33521b98b22280e4b5494cac0a7dd692fa5e7f33bf8c3903c696" in text
    assert "apt update --snapshot 20261023T000000Z" in text
    assert "libgsl-dev=2.7.1+dfsg-6ubuntu2" in text
    assert "libgsl27=2.7.1+dfsg-6ubuntu2" in text
    assert "libgslcblas0=2.7.1+dfsg-6ubuntu2" in text
    assert "lacuna-rcheck" not in text

    packages = {
        "MultipleSystemsEstimation": ("1.3.2", "55fabd10686975d6e02440655ae2f71f"),
        "lpSolve": ("5.6.23", "e2195950b48b886518474e5fd8e6e3e6"),
        "MCMCpack": ("1.7-1", "726ef096ea5ed39492801b5e585fccc9"),
        "coda": ("0.19-4.1", "20101b12373def6216d2f179962a1711"),
        "mcmc": ("0.9-8", "000d46d464223acc221f9570c6f9d65a"),
        "quantreg": ("6.1", "1228a7bd1e8a52043998735562c2f420"),
        "SparseM": ("1.84-2", "c224a4608becb5f19ecb92990957c303"),
        "MatrixModels": ("0.5-4", "63e5061d26f128e599f940eb3df27044"),
        "LCMCR": ("0.4.14", "791c4f19a101e278f1f6088d1bdda479"),
        "Rcapture": ("1.4-4", "80bcbacdbfe9123599f562eaa7862751"),
        "dga": ("2.0.2", "a0d6dd4ebfca469b7166137b097a0dc2"),
        "chron": ("2.3-63", "28f876ce3e388e7dff69ad61badfbc5d"),
        "Rcpp": ("1.1.2", "9dd48d3196bb0778b55a5dd31f5a39b8"),
        "RcppArmadillo": ("15.6.2-1", "33e6d7b3e366eb6af3ea4b2f3503e3ed"),
        "jsonlite": ("2.0.0", "39dc363107c0db00147a00375ab0b99e"),
        "Matrix": ("1.7-6", "38441ab3923417e0b8da82e877ce3afc"),
        "MASS": ("7.3-66", "bc56bd06259a06f77aaa8793e9a492e4"),
        "lattice": ("0.23-1", "b12b30588a0f572addee24e46faddb2a"),
        "survival": ("3.8-12", "a8ea45ba3607413da8a97c11229ab462"),
    }
    for package, (version, md5) in packages.items():
        assert f'"{package}"' in text
        assert f'"{version}"' in text
        assert f'"{md5}"' in text

    assert "binary artifact hash mismatch" in text
    assert "is not a compiled Posit binary package" in text
    assert "never a version float" in text
    assert "utils::untar(dest, exdir = lib)" in text
    assert "install.packages" not in text


def test_runner_freezes_input_controls_and_contains_no_network_or_join_surface():
    text = RUNNER.read_text()
    expected_input = (
        'EXPECTED_INPUT_SHA256 <- "8b1f083ef0cc29e0518361d43380980b5e58348f75a624320cfcc30f'
        '20d7c096"'
    )
    assert expected_input in text
    assert "EXPECTED_INPUT_BYTES <- 20727L" in text
    assert "EXPECTED_INPUT_ROWS <- 480L" in text
    assert 'EXPECTED_HEADER <- "study,run,table_index,c0,c1,c2,c3,c4,c5,c6,c7"' in text
    assert "tools::sha256sum(bytes = input_raw)" in text
    assert "bit_order_control" in text
    assert "package_versions" in text
    assert "gsl_control" in text
    assert "thread_control" in text
    assert "smoke_controls" in text
    assert "raw-output.json" in text

    forbidden = [
        "download.file",
        "socketConnection",
        "url(",
        "http://",
        "https://",
        "httr::",
        "curl::",
        "RCurl::",
        "/home/ubuntu/repos",
        "ll_sa_hom",
        "union_count",
        "interval_score",
        "coverage_summary",
        "retry",
        "while (",
        "repeat {",
    ]
    for token in forbidden:
        assert token not in text


def test_runner_freezes_exact_tool_calls_and_unbounded_error_semantics():
    text = RUNNER.read_text()
    assert "nboot = 1000L" in text
    assert "iseed = 1234L" in text
    assert "maxorder = 2L" in text
    assert "ntopmodels = NULL" in text
    assert "seed <- 20261209L + row$row_number - 1L" in text
    assert "K = 5L" in text
    assert "a_alpha = 0.25" in text
    assert "b_alpha = 0.25" in text
    assert "buffer_size = 10000L" in text
    assert "burnin = 10000L" in text
    assert "samples = 1000L" in text
    assert "thinning = 100L" in text
    assert "clear_buffer = TRUE" in text
    assert "stats::quantile(draws, probs = c(0.025, 0.975), names = FALSE, type = 7)" in text
    assert "closedpMS.t" in text
    assert "closedpCI.t" in text
    assert "fmaxSupCL = 3" in text
    assert "Nmissing = nmissing" in text
    assert "delta = 0.125" in text
    assert "logprior = rep(0, length(nmissing))" in text
    assert "posterior_mass_at_grid_cap" in text
    assert "malformed or nonfinite numeric tool output" in text
    assert "no clamping was applied" in text
    assert "tools = list(mse = mse, lcmcr = lcmcr, rcapture = rcapture, dga = dga)" in text


def test_runner_bit_order_and_existence_semantics_are_explicit():
    text = RUNNER.read_text()
    model_labels = (
        'MODEL_LABELS <- c("[1,2,3]", "[12,3]", "[13,2]", "[23,1]", '
        '"[12,13]", "[12,23]", "[13,23]", "[12,13,23]")'
    )
    assert model_labels in text
    assert "bitwAnd(cell, 1L)" in text
    assert "bitwAnd(cell, 2L)" in text
    assert "bitwAnd(cell, 4L)" in text
    assert 'colnames(zdat) <- c("w1", "w2", "w3", "count")' in text
    assert "identical(as.integer(recovered), c(1L, 2L, 4L))" in text
    assert "check_extended_MLE(zdat, model)" in text
    assert "status bit 1 is Fienberg-Rinaldo nonexistence" in text
    assert "unseen history 000 omitted" in text


def test_protocol_carries_isolated_command_manifest_and_interpretive_limits():
    text = re.sub(r"\s+", " ", PROTOCOL.read_text())
    assert "post hoc, nonconfirmatory, truth-limited and descriptive" in text
    assert "--network=none" in text
    assert "--read-only" in text
    assert "--cap-drop=ALL" in text
    assert "--security-opt=no-new-privileges" in text
    assert "--cpus=2" in text
    assert "--memory=4g" in text
    assert "--tmpfs /tmp:rw,noexec,nosuid,size=128m" in text
    assert "dst=/input/estimation.csv,readonly" in text
    assert "dst=/output" in text
    assert "Rscript /opt/prior-tools/runner.R /input/estimation.csv /output" in text
    assert "runner.stdout" in text
    assert "runner.stderr" in text
    assert "runner.exit" in text
    assert "Exactly one measurement container invocation" in text
    assert "nominal and dependence-ignoring" in text
    assert "not redistribution" not in text
    assert "not to be redistributed" in text
    assert "structural-control failure" in text.lower()
    assert "no package or argument is substituted" in text


def test_protocol_freeze_text_and_kill_criteria_are_present():
    text = re.sub(r"\s+", " ", PROTOCOL.read_text())
    assert "Asset-freeze entry" in text
    assert "Measurement-freeze entry" in text
    assert "Package installation and image construction are infrastructure, not measurement" in text
    assert "Every tool error or" in text
    assert "nonfinite tool result becomes an unbounded row" in text
    assert "Reversal: remove" in text
    assert "## 10. Kill criteria" in text
    assert "network availability" in text
    assert "partial output" in text
    assert re.search(
        r"sha256:df26749182af64d5263bf64149d51a427b476ed28c4e046997143be3f97fdd7c", text
    )
