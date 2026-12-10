from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import prior_tools_h2h as h2h  # noqa: E402

RUNNER = ROOT / "containers" / "prior-tools" / "runner.R"
DOCKERFILE = ROOT / "containers" / "prior-tools" / "Dockerfile"
PROTOCOL = ROOT / "docs" / "PRIOR-TOOLS-RUN.md"


def test_implementation_file_hashes_match_the_protocol_byte_pins():
    expected = {
        DOCKERFILE: "606811a5db3a0529b135e66f7be39a94147104d694fd8eae06f5304044901655",
        RUNNER: "4806b0220dd11a288b03e2fcd5cbc166154ea0956c3c7f0bc2b25eb19c91cba0",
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
    assert "apt update --snapshot" not in text
    assert "apt-get update" not in text
    assert "snapshot.ubuntu.com/ubuntu/20261023T000000Z/pool/universe/g/gsl/" in text
    assert "libgsl-dev_2.7.1+dfsg-6ubuntu2_amd64.deb" in text
    assert "libgsl27_2.7.1+dfsg-6ubuntu2_amd64.deb" in text
    assert "libgslcblas0_2.7.1+dfsg-6ubuntu2_amd64.deb" in text
    assert "a93350a23826d58dff49bcd6fdcbcd669c9571ff5d9b3f10ac0bdb337503d581" in text
    assert "a633774cf0eb1e5cd9fa7671da18ce503ef4d31585d52e27c56de7effcdb321e" in text
    assert "34ba0c31dd59224734a8cfba704ac381a11bcdb2ba91ff09888e8eda173617d4" in text
    assert "/usr/bin/sha256sum --check --strict" in text
    assert "dpkg -i" in text
    assert "tools::sha256sum" not in text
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
        'EXPECTED_INPUT_SHA256 <- "d492061c0cb1c83092317713fc847cf2e632a65d124d170ed09914b'
        '33ba8ce79"'
    )
    assert expected_input in text
    assert "EXPECTED_INPUT_BYTES <- 20901L" in text
    assert "EXPECTED_INPUT_ROWS <- 480L" in text
    assert 'EXPECTED_HEADER <- "study,run,table_index,c0,c1,c2,c3,c4,c5,c6,c7"' in text
    assert "input_sha256 <- sha256_bytes(input_raw)" in text
    assert "system_sha256sum_file" in text
    assert '"/usr/bin/sha256sum"' in text
    assert "tools::sha256sum" not in text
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
        "/" + "home/ubuntu/repos",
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
    assert "seed <- lcmcr_row_seed(row$study, row$run, row$table_index)" in text
    assert 'material <- sprintf("lcmcr|%s|%s|%d"' in text
    assert "unsigned %% 2147483648" in text
    assert "captures <- expanded_capture_frame(counts)" in text
    assert "tabular = FALSE" in text
    assert "tabular = TRUE" not in text
    assert "K = 5L" in text
    assert "a_alpha = 0.25" in text
    assert "b_alpha = 0.25" in text
    assert "buffer_size = 10000L" in text
    assert "constructor_thinning = 10L" in text
    assert "burnin = 10000L" in text
    assert "samples = 1000L" in text
    assert "thinning = 100L" in text
    assert "clear_buffer = TRUE" in text
    assert "stats::quantile(draws, probs = c(0.025, 0.5, 0.975), names = FALSE, type = 7)" in text
    assert 'point_rule = "posterior median"' in text
    assert "closedpMS.t" in text
    assert "closedpCI.t" in text
    assert "fmaxSupCL = 3" in text
    assert "Nmissing = nmissing" in text
    assert "delta = 0.125" in text
    assert "logprior = rep(0, length(nmissing))" in text
    assert "cap_posterior_mass" in text
    assert "cap_quantile" in text
    assert "posterior_mass_at_grid_cap" not in text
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
    assert "expanded_capture_frame" in text
    assert 'factor(values, levels = c("0", "1"))' in text
    assert 'rep("100", 7L), rep("010", 5L), rep("001", 3L)' in text
    assert "identical(as.integer(recovered), c(1L, 2L, 4L))" in text
    assert "check_extended_MLE(zdat, model)" in text
    assert "status bit 1 is Fienberg-Rinaldo nonexistence" in text
    assert "unseen history 000 omitted" in text


def test_runner_raw_output_shape_matches_the_harness_contract():
    text = RUNNER.read_text()
    for token in (
        'schema = "lacuna-prior-tools-raw-v1"',
        "input = list(",
        "environment = list(",
        "controls = list(",
        "rows = rows",
        'path = "/input/estimation.csv"',
        "upstream_version = as.list(upstream)",
        "runtime_version = as.list",
        "actual_runtime_version = as.list",
        "numerical_thread_environment = threads",
        "pinned_base_sha256sum = TRUE",
        "detail = existence$detail",
        "semantics =",
    ):
        assert token in text
    assert "sha256sum = list(" in text
    assert 'input_bytes_mechanism = "byte-exact temporary file plus /usr/bin/sha256sum' in text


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
    assert "stdout.txt" in text
    assert "stderr.txt" in text
    assert "exit-status.txt" in text
    assert "runner.stdout" not in text
    assert "runner.stderr" not in text
    assert "runner.exit" not in text
    assert "/usr/bin/timeout --kill-after=30s 86400" in text
    assert "--env RCPP_PARALLEL_NUM_THREADS=1" in text
    assert "--env BLIS_NUM_THREADS=1" in text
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


def test_runner_scientific_contract_matches_harness_pins_textually():
    text = RUNNER.read_text()
    lcm = h2h.TOOL_ARGUMENTS["lcmcr"]
    assert lcm["constructor_arguments"]["tabular"] is False
    assert lcm["constructor_arguments"]["thinning"] == 10
    assert lcm["point"] == "posterior total-N quantile at probability 0.5"
    assert "tabular = FALSE" in text
    assert "constructor_thinning = 10L" in text
    assert 'point_rule = "posterior median"' in text
    assert h2h.TOOL_ARGUMENTS["dga"]["point"].endswith("probability 0.5")
    assert "point = totals[median_index]" in text
    assert "cap_posterior_mass" in text
    assert "cap_quantile" in text
    assert set(h2h.FROZEN_ENVIRONMENT_VARIABLES) == {
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "BLIS_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
        "NUMEXPR_NUM_THREADS",
        "RCPP_PARALLEL_NUM_THREADS",
    }
    for name in h2h.FROZEN_ENVIRONMENT_VARIABLES:
        assert f'{name} = "1"' in text or f"{name}=1" in text


def test_protocol_measurement_command_matches_the_harness_manifest_token_sequence():
    image_id = "sha256:" + "7" * 64
    argv = h2h.command_manifest(image_id, 86400)["measurement"]["argv"]
    protocol = PROTOCOL.read_text()
    assert ("/" + "home/") not in protocol
    assert ("/" + "Users/") not in protocol
    section = protocol.split("### Exactly one measurement invocation", 1)[1]
    section = section.split("The 86,400-second", 1)[0]
    position = -1
    for token in argv:
        expected = token
        replacements = (
            (h2h.EXECUTION_LOCK_PATH, "$LOCK_ROOT/lacuna-prior-tools.lock"),
            (h2h.MEASUREMENT_RUN_DIR, "$MEASUREMENT_ROOT"),
            (h2h.MEASUREMENT_REPO_ROOT, "$REPO_ROOT"),
        )
        for literal, replacement in replacements:
            expected = expected.replace(literal, replacement)
        if token == image_id:
            expected = "<expanded-local-image-id>"
        position = section.find(expected, position + 1)
        assert position != -1, f"missing or out-of-order command token {expected}"
    measurement = h2h.command_manifest(image_id, 86400)["measurement"]
    assert measurement["stdout_path"].endswith("/stdout.txt")
    assert measurement["stderr_path"].endswith("/stderr.txt")
    assert measurement["exit_status_path"].endswith("/exit-status.txt")
    assert "/usr/bin/timeout" in argv
    assert f"--kill-after={h2h.TIMEOUT_KILL_AFTER}" in argv
