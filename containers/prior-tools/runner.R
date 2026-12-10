#!/usr/bin/env Rscript
# lacuna prior-tools raw-output runner, frozen for a post hoc truth-limited
# descriptive comparison. This program intentionally has no network client,
# repository mount, score input, target column, or repeated-attempt control flow.

EXPECTED_INPUT_SHA256 <- "8b1f083ef0cc29e0518361d43380980b5e58348f75a624320cfcc30f20d7c096"
EXPECTED_INPUT_BYTES <- 20727L
EXPECTED_INPUT_ROWS <- 480L
EXPECTED_HEADER <- "study,run,table_index,c0,c1,c2,c3,c4,c5,c6,c7"
MODEL_LABELS <- c("[1,2,3]", "[12,3]", "[13,2]", "[23,1]", "[12,13]", "[12,23]", "[13,23]", "[12,13,23]")

fail <- function(message) {
  stop(message, call. = FALSE)
}

system_sha256sum_file <- function(path) {
  if (!file.exists("/usr/bin/sha256sum")) {
    fail("pinned-base /usr/bin/sha256sum is absent")
  }
  stdout_file <- tempfile()
  stderr_file <- tempfile()
  status <- tryCatch(
    system2("/usr/bin/sha256sum", shQuote(path), stdout = stdout_file, stderr = stderr_file),
    error = function(e) -1L
  )
  stdout_lines <- if (file.exists(stdout_file)) readLines(stdout_file, warn = FALSE) else character(0)
  stderr_lines <- if (file.exists(stderr_file)) readLines(stderr_file, warn = FALSE) else character(0)
  unlink(c(stdout_file, stderr_file), force = TRUE)
  digest <- ""
  if (length(stdout_lines) == 1L) {
    match <- regmatches(stdout_lines, regexec("^([0-9a-f]{64})  .+$", stdout_lines))[[1L]]
    if (length(match) == 2L) digest <- match[2L]
  }
  if (!identical(as.integer(status), 0L) || length(stderr_lines) != 0L ||
      !grepl("^[0-9a-f]{64}$", digest)) {
    fail("pinned-base sha256sum invocation failed or produced malformed output")
  }
  digest
}

sha256_bytes <- function(bytes) {
  path <- tempfile()
  con <- file(path, open = "wb")
  writeBin(bytes, con)
  close(con)
  if (!identical(as.integer(file.info(path)$size), length(bytes))) {
    unlink(path, force = TRUE)
    fail("temporary byte-exact input hashing write was incomplete")
  }
  digest <- system_sha256sum_file(path)
  unlink(path, force = TRUE)
  digest
}

sha256_text_ascii <- function(text) {
  path <- tempfile()
  con <- file(path, open = "wb")
  writeChar(text, con, eos = NULL, useBytes = TRUE)
  close(con)
  digest <- system_sha256sum_file(path)
  unlink(path, force = TRUE)
  digest
}

sha256sum_version <- function() {
  stdout_file <- tempfile()
  stderr_file <- tempfile()
  status <- tryCatch(
    system2("/usr/bin/sha256sum", "--version", stdout = stdout_file, stderr = stderr_file),
    error = function(e) -1L
  )
  stdout_lines <- if (file.exists(stdout_file)) readLines(stdout_file, warn = FALSE) else character(0)
  stderr_lines <- if (file.exists(stderr_file)) readLines(stderr_file, warn = FALSE) else character(0)
  unlink(c(stdout_file, stderr_file), force = TRUE)
  if (!identical(as.integer(status), 0L) || length(stdout_lines) < 1L || length(stderr_lines) != 0L ||
      !grepl("^sha256sum \(GNU coreutils\) [0-9]", stdout_lines[1L])) {
    fail("pinned-base sha256sum version capture failed or was malformed")
  }
  stdout_lines[1L]
}

scalar_finite <- function(x) {
  is.numeric(x) && length(x) == 1L && is.finite(x)
}

run_captured <- function(fun) {
  warnings <- character(0)
  value <- withCallingHandlers(
    tryCatch(
      list(ok = TRUE, value = fun()),
      error = function(e) list(ok = FALSE, error = conditionMessage(e))
    ),
    warning = function(w) {
      warnings <<- c(warnings, conditionMessage(w))
      invokeRestart("muffleWarning")
    }
  )
  if (isTRUE(value$ok)) {
    list(ok = TRUE, value = value$value, error = NULL, warnings = warnings)
  } else {
    list(ok = FALSE, value = NULL, error = value$error, warnings = warnings)
  }
}

tool_error <- function(message, warnings = character(0), extra = list()) {
  list(
    status = "error",
    point = NA_real_,
    lo = NA_real_,
    hi = NA_real_,
    detail = c(
      list(tool_error = message, warnings = as.list(warnings)),
      extra
    )
  )
}

finalize_tool <- function(captured) {
  if (!isTRUE(captured$ok)) {
    return(tool_error(captured$error, captured$warnings))
  }
  value <- captured$value
  valid <- is.list(value) &&
    scalar_finite(value$point) && scalar_finite(value$lo) && scalar_finite(value$hi) &&
    value$lo <= value$hi
  if (!valid) {
    return(tool_error(
      "malformed or nonfinite numeric tool output",
      captured$warnings,
      list(raw_output_class = paste(class(value), collapse = ","))
    ))
  }
  detail <- c(list(warnings = as.list(captured$warnings)), value$detail)
  list(status = "ok", point = value$point, lo = value$lo, hi = value$hi, detail = detail)
}

parse_input <- function(path) {
  info <- file.info(path)
  if (!isTRUE(file.exists(path)) || is.na(info$size)) {
    fail("input file is absent or unreadable")
  }
  input_size <- as.integer(info$size)
  input_raw <- readBin(path, what = "raw", n = input_size)
  input_sha256 <- sha256_bytes(input_raw)
  if (!identical(input_size, EXPECTED_INPUT_BYTES) ||
      !identical(length(input_raw), EXPECTED_INPUT_BYTES) ||
      !identical(input_sha256, EXPECTED_INPUT_SHA256)) {
    fail("frozen input byte count or SHA-256 mismatch")
  }
  if (any(input_raw == as.raw(13))) {
    fail("frozen input contains a carriage return")
  }
  text <- rawToChar(input_raw)
  pieces <- strsplit(text, "\n", fixed = TRUE)[[1L]]
  if (length(pieces) < 2L || pieces[length(pieces)] != "") {
    fail("frozen input is not exactly LF terminated")
  }
  lines <- pieces[-length(pieces)]
  if (!identical(lines[1L], EXPECTED_HEADER)) {
    fail("frozen input header mismatch")
  }
  data_lines <- lines[-1L]
  if (!identical(length(data_lines), EXPECTED_INPUT_ROWS)) {
    fail("frozen input row-count mismatch")
  }

  rows <- vector("list", length(data_lines))
  for (i in seq_along(data_lines)) {
    fields <- strsplit(data_lines[i], ",", fixed = TRUE)[[1L]]
    if (length(fields) != 11L) {
      fail("frozen input row does not have eleven fields")
    }
    count_fields <- fields[4:11]
    if (any(!grepl("^[0-9]+$", count_fields)) || any(!grepl("^[0-9]+$", fields[3L]))) {
      fail("frozen input count or table_index field is not nonnegative decimal integer text")
    }
    counts <- as.numeric(count_fields)
    table_index <- as.integer(fields[3L])
    if (!identical(table_index, i - 1L)) {
      fail("frozen input table_index sequence mismatch")
    }
    if (counts[1L] != 0 || any(counts < 0) || sum(counts) <= 0) {
      fail("frozen input structural-zero or positive-total validation failed")
    }
    rows[[i]] <- list(
      row_number = i,
      study = fields[1L],
      run = fields[2L],
      table_index = table_index,
      counts = counts
    )
  }
  list(rows = rows, bytes = input_size, sha256 = input_sha256)
}

bits_for_cell <- function(cell) {
  c(
    bitwAnd(cell, 1L) != 0L,
    bitwAnd(cell, 2L) != 0L,
    bitwAnd(cell, 4L) != 0L
  )
}

capture_matrix <- function(counts) {
  cells <- which(counts > 0 & (0:7) != 0L) - 1L
  zdat <- t(vapply(
    cells,
    function(cell) {
      c(as.numeric(bits_for_cell(cell)), counts[cell + 1L])
    },
    numeric(4L)
  ))
  zdat <- matrix(zdat, ncol = 4L)
  colnames(zdat) <- c("w1", "w2", "w3", "count")
  zdat
}

expanded_capture_frame <- function(counts) {
  cells <- which(counts > 0 & (0:7) != 0L) - 1L
  columns <- lapply(c(1L, 2L, 4L), function(bit) {
    values <- unlist(lapply(cells, function(cell) {
      rep(if (bitwAnd(cell, bit) != 0L) "1" else "0", counts[cell + 1L])
    }))
    factor(values, levels = c("0", "1"))
  })
  frame <- data.frame(
    w1 = columns[[1L]],
    w2 = columns[[2L]],
    w3 = columns[[3L]]
  )
  if (!identical(nrow(frame), as.integer(sum(counts)))) {
    fail("expanded capture-frame row count does not equal the observed count")
  }
  frame
}

lcmcr_row_seed <- function(study, run, table_index) {
  material <- sprintf("lcmcr|%s|%s|%d", study, run, as.integer(table_index))
  digest <- sha256_text_ascii(material)
  pieces <- substring(digest, c(1L, 3L, 5L, 7L), c(2L, 4L, 6L, 8L))
  values <- strtoi(pieces, base = 16L)
  if (any(is.na(values))) {
    fail("LCMCR row-seed digest conversion failed")
  }
  unsigned <- values[1L] + values[2L] * 256 + values[3L] * 65536 + values[4L] * 16777216
  as.integer(unsigned %% 2147483648)
}

bit_order_control <- function() {
  counts <- rep(0, 8)
  counts[2] <- 7
  counts[3] <- 5
  counts[5] <- 3
  zdat <- capture_matrix(counts)
  expected <- matrix(
    c(
      1, 0, 0, 7,
      0, 1, 0, 5,
      0, 0, 1, 3
    ),
    nrow = 3,
    byrow = TRUE
  )
  recovered <- apply(zdat[, 1:3, drop = FALSE], 1L, function(z) sum(as.integer(z) * c(1L, 2L, 4L)))
  expanded <- expanded_capture_frame(counts)
  expanded_rows <- apply(as.matrix(as.data.frame(lapply(expanded, as.character))), 1L, paste, collapse = "")
  isTRUE(all.equal(unname(zdat), expected, tolerance = 0)) &&
    identical(as.integer(recovered), c(1L, 2L, 4L)) &&
    identical(colnames(zdat), c("w1", "w2", "w3", "count")) &&
    identical(unname(expanded_rows), c(rep("100", 7L), rep("010", 5L), rep("001", 3L))) &&
    identical(nrow(expanded), 15L)
}

package_versions <- function() {
  upstream <- c(
    MultipleSystemsEstimation = "1.3.2",
    LCMCR = "0.4.14",
    Rcapture = "1.4-4",
    dga = "2.0.2",
    jsonlite = "2.0.0",
    lpSolve = "5.6.23",
    MCMCpack = "1.7-1",
    coda = "0.19-4.1",
    mcmc = "0.9-8",
    quantreg = "6.1",
    SparseM = "1.84-2",
    MatrixModels = "0.5-4",
    chron = "2.3-63",
    Rcpp = "1.1.2",
    RcppArmadillo = "15.6.2-1",
    Matrix = "1.7-6",
    MASS = "7.3-66",
    lattice = "0.23-1",
    survival = "3.8-12"
  )
  expected_runtime <- gsub("-", ".", upstream, fixed = TRUE)
  actual <- vapply(
    names(upstream),
    function(pkg) {
      tryCatch(
        as.character(utils::packageVersion(pkg)),
        error = function(e) NA_character_
      )
    },
    character(1)
  )
  if (any(is.na(actual)) || !identical(unname(actual), unname(expected_runtime))) {
    fail("pinned R package runtime-version control failed")
  }
  list(
    upstream_version = as.list(upstream),
    runtime_version = as.list(stats::setNames(expected_runtime, names(upstream))),
    actual_runtime_version = as.list(stats::setNames(actual, names(upstream)))
  )
}

gsl_control <- function() {
  dpkg <- tryCatch(
    system2("dpkg-query", c("-W", "libgsl-dev", "libgsl27", "libgslcblas0"), stdout = TRUE, stderr = TRUE),
    error = function(e) character(0)
  )
  gsl_packages <- c("libgsl-dev", "libgsl27", "libgslcblas0")
  expected_versions <- rep("2.7.1+dfsg-6ubuntu2", 3L)
  gsl_versions <- vapply(
    gsl_packages,
    function(pkg) {
      line <- grep(paste0("^", pkg, "(:amd64)?[[:space:]]"), dpkg, value = TRUE)
      if (length(line) != 1L) return(NA_character_)
      sub("^\\S+[[:space:]]+", "", line)
    },
    character(1)
  )
  so <- system.file("libs", paste0("LCMCR", .Platform$dynlib.ext), package = "LCMCR")
  if (!file.exists(so)) {
    fail("LCMCR shared-library control file is absent")
  }
  linkage <- tryCatch(
    system2("ldd", shQuote(so), stdout = TRUE, stderr = TRUE),
    error = function(e) character(0)
  )
  linkage_text <- paste(linkage, collapse = "\n")
  if (any(is.na(gsl_versions)) || !identical(unname(gsl_versions), expected_versions) ||
      !grepl("libgsl\\.so\\.27", linkage_text) ||
      !grepl("libgslcblas\\.so\\.0", linkage_text)) {
    fail("pinned noble GSL linkage/version control failed")
  }
  list(
    dpkg_query = as.list(dpkg),
    parsed_versions = as.list(gsl_versions),
    lcmcr_shared_object = so,
    ldd_lcmcr = as.list(linkage)
  )
}

thread_control <- function() {
  expected <- c(
    OMP_NUM_THREADS = "1",
    OPENBLAS_NUM_THREADS = "1",
    MKL_NUM_THREADS = "1",
    BLIS_NUM_THREADS = "1",
    VECLIB_MAXIMUM_THREADS = "1",
    NUMEXPR_NUM_THREADS = "1",
    RCPP_PARALLEL_NUM_THREADS = "1"
  )
  actual <- Sys.getenv(names(expected), unset = NA_character_)
  if (!identical(unname(actual), unname(expected))) {
    fail("single-threaded numerical environment control failed")
  }
  as.list(actual)
}

mse_call <- function(zdat) {
  result <- MultipleSystemsEstimation::estimate_population_bic(
    zdat,
    nboot = 1000L,
    iseed = 1234L,
    alpha = c(0.025, 0.975),
    maxorder = 2L,
    ntopmodels = NULL,
    return_details = TRUE,
    maxmodel = 100000L
  )
  uncertainty <- result$uncertainty
  if (!is.matrix(uncertainty)) {
    stop("MSE uncertainty is not a matrix")
  }
  list(
    point = unname(result$estimate["total"]),
    lo = unname(uncertainty["total", "0.025"]),
    hi = unname(uncertainty["total", "0.975"]),
    detail = list(
      function_call = "estimate_population_bic",
      nboot = 1000L,
      iseed = 1234L,
      alpha = c(0.025, 0.975),
      maxorder = 2L,
      ntopmodels = "NULL_all_available_three_list_models",
      fitted_model = as.character(result$fitted_model),
      bca_endpoint_columns = as.list(colnames(uncertainty))
    )
  )
}

lcmcr_call <- function(captures, seed) {
  object <- LCMCR::lcmCR(
    captures,
    tabular = FALSE,
    in_list_label = "1",
    not_in_list_label = "0",
    K = 5L,
    a_alpha = 0.25,
    b_alpha = 0.25,
    buffer_size = 10000L,
    thinning = 10L,
    seed = seed,
    verbose = FALSE
  )
  draws <- LCMCR::lcmCR_PostSampl(
    object,
    burnin = 10000L,
    samples = 1000L,
    thinning = 100L,
    clear_buffer = TRUE,
    output = FALSE
  )
  if (!is.numeric(draws) || length(draws) != 1000L || any(!is.finite(draws))) {
    stop("LCMCR posterior draw vector is malformed")
  }
  endpoints <- as.numeric(stats::quantile(draws, probs = c(0.025, 0.5, 0.975), names = FALSE, type = 7))
  list(
    point = endpoints[2L],
    lo = endpoints[1L],
    hi = endpoints[3L],
    detail = list(
      function_call = "lcmCR+lcmCR_PostSampl",
      input_representation = "expanded individual rows in lacuna table-index order, frequencies repeated",
      tabular = FALSE,
      K = 5L,
      a_alpha = 0.25,
      b_alpha = 0.25,
      buffer_size = 10000L,
      constructor_thinning = 10L,
      burnin = 10000L,
      samples = 1000L,
      thinning = 100L,
      clear_buffer = TRUE,
      seed = seed,
      seed_derivation = "low little-endian 31 bits of sha256('lcmcr|study|run|table_index')",
      point_rule = "posterior median",
      interval_rule = "equal-tailed posterior quantiles, R type 7",
      stationarity = "no convergence validation; disclosed absence, never repaired post hoc"
    )
  )
}

rcapture_call <- function(zdat) {
  ms <- Rcapture::closedpMS.t(
    zdat,
    dfreq = TRUE,
    h = NULL,
    h.control = list(),
    maxorder = 2L,
    forced = 1:3,
    stopiflong = TRUE
  )
  results <- ms$results
  usable <- is.finite(results[, "abundance"]) &
    is.finite(results[, "BIC"]) &
    is.finite(results[, "infoFit"]) &
    results[, "infoFit"] >= 0
  if (!any(usable)) {
    stop("Rcapture produced no finite error-free BIC model")
  }
  candidates <- which(usable)
  best <- candidates[which.min(results[candidates, "BIC"])]
  model <- rownames(results)[best]
  ci <- Rcapture::closedpCI.t(
    zdat,
    dfreq = TRUE,
    mX = model,
    h = NULL,
    h.control = list(),
    mname = model,
    alpha = 0.05,
    fmaxSupCL = 3
  )
  point <- ci$CI[1, "abundance"]
  lo <- ci$CI[1, "infCL"]
  hi <- ci$CI[1, "supCL"]
  if (is.factor(point)) point <- as.character(point)
  if (is.factor(lo)) lo <- as.character(lo)
  if (is.factor(hi)) hi <- as.character(hi)
  if (!is.numeric(point) || !is.numeric(lo) || !is.numeric(hi)) {
    stop("Rcapture profile interval endpoint is not numeric; no clamping was applied")
  }
  fit_warn <- if (is.null(ms$fit.warn[[model]])) character(0) else as.character(ms$fit.warn[[model]])
  ci_warn <- if (is.null(ci$CI.warn)) character(0) else as.character(ci$CI.warn)
  ci_err <- if (is.null(ci$CI.err)) character(0) else as.character(ci$CI.err)
  list(
    point = unname(as.numeric(point)),
    lo = unname(as.numeric(lo)),
    hi = unname(as.numeric(hi)),
    detail = list(
      function_call = "closedpMS.t+closedpCI.t",
      maxorder = 2L,
      forced = "1:3",
      selection = "first minimum finite BIC among finite abundance rows with nonnegative infoFit",
      selected_model = model,
      alpha = 0.05,
      fmaxSupCL = 3,
      selected_infoFit = unname(as.numeric(results[best, "infoFit"])),
      selected_BIC = unname(as.numeric(results[best, "BIC"])),
      infoCI = unname(as.numeric(ci$CI[1, "infoCI"])),
      model_fit_warnings = as.list(fit_warn),
      ci_warnings = as.list(ci_warn),
      ci_errors = as.list(ci_err)
    )
  )
}

load_graphs3 <- function() {
  env <- new.env(parent = emptyenv())
  utils::data("graphs3", package = "dga", envir = env)
  if (!exists("graphs3", envir = env, inherits = FALSE)) {
    stop("dga graphs3 data object is unavailable")
  }
  env$graphs3
}

dga_call <- function(counts, graphs3) {
  n <- sum(counts)
  ymax <- 20L * n
  nmissing <- seq_len(ymax)
  y <- array(as.numeric(counts), dim = c(2L, 2L, 2L))
  weights <- dga::bma.cr(
    Y = y,
    Nmissing = nmissing,
    delta = 0.125,
    graphs = graphs3,
    logprior = rep(0, length(nmissing)),
    log.prior.model.weights = NULL
  )
  if (!is.matrix(weights) || ncol(weights) != length(nmissing) || any(!is.finite(weights)) || any(weights < 0)) {
    stop("dga posterior weight matrix is malformed")
  }
  missing_mass <- colSums(weights)
  total_mass <- sum(missing_mass)
  if (!is.finite(total_mass) || total_mass <= 0) {
    stop("dga posterior mass is not positive and finite")
  }
  missing_mass <- missing_mass / total_mass
  totals <- n + nmissing
  cdf <- cumsum(missing_mass)
  lo_index <- which(cdf >= 0.025)
  hi_index <- which(cdf >= 0.975)
  if (!length(lo_index) || !length(hi_index)) {
    stop("dga truncated-grid quantile cannot be evaluated")
  }
  median_index <- which(cdf >= 0.5)
  if (!length(median_index)) {
    stop("dga truncated-grid median cannot be evaluated")
  }
  lo_index <- min(lo_index)
  median_index <- min(median_index)
  hi_index <- min(hi_index)
  list(
    point = totals[median_index],
    lo = totals[lo_index],
    hi = totals[hi_index],
    detail = list(
      function_call = "bma.cr",
      delta = 0.125,
      missing_grid = "1:(20*observed_count)",
      observed_count = n,
      grid_max_missing = ymax,
      logprior = "rep(0, length(Nmissing))",
      graphs = "dga graphs3",
      cap_posterior_mass = missing_mass[length(missing_mass)],
      cap_quantile = any(c(lo_index, median_index, hi_index) == length(nmissing)),
      point_rule = "posterior median over the truncated grid",
      interval_rule = "discrete inverse-CDF equal-tailed 95% endpoints over the truncated grid"
    )
  )
}

existence_calls <- function(zdat) {
  captures <- lapply(MODEL_LABELS, function(model) {
    run_captured(function() as.integer(MultipleSystemsEstimation::check_extended_MLE(zdat, model)))
  })
  values <- vector("list", length(MODEL_LABELS))
  detail <- vector("list", length(MODEL_LABELS))
  names(values) <- MODEL_LABELS
  names(detail) <- MODEL_LABELS
  for (i in seq_along(MODEL_LABELS)) {
    cap <- captures[[i]]
    valid <- isTRUE(cap$ok) && length(cap$value) == 1L && is.integer(cap$value) && cap$value %in% 0:3
    values[[i]] <- if (valid) cap$value else NA_integer_
    errors <- if (isTRUE(cap$ok)) {
      if (valid) character(0) else "check_extended_MLE returned a malformed status"
    } else {
      cap$error
    }
    detail[[i]] <- list(error = errors, warnings = as.list(cap$warnings))
  }
  list(status = values, detail = detail)
}

smoke_controls <- function(graphs3) {
  counts <- c(0, 5, 4, 2, 3, 2, 1, 1)
  zdat <- capture_matrix(counts)

  mse <- run_captured(function() {
    fit <- MultipleSystemsEstimation::estimate_population_bic(
      zdat, nboot = 2L, iseed = 1234L, alpha = c(0.025, 0.975),
      maxorder = 2L, ntopmodels = NULL, return_details = FALSE, maxmodel = 100000L
    )
    is.list(fit) && scalar_finite(fit$estimate["total"]) && is.matrix(fit$uncertainty)
  })
  if (!isTRUE(mse$ok) || !isTRUE(mse$value)) fail("MSE API-shape smoke control failed")

  rcap <- run_captured(function() {
    ms <- Rcapture::closedpMS.t(zdat, dfreq = TRUE, h = NULL, maxorder = 2L, forced = 1:3, stopiflong = TRUE)
    is.list(ms) && is.matrix(ms$results) && nrow(ms$results) > 0L
  })
  if (!isTRUE(rcap$ok) || !isTRUE(rcap$value)) fail("Rcapture API-shape smoke control failed")

  lcm <- run_captured(function() {
    captures <- expanded_capture_frame(counts)
    object <- LCMCR::lcmCR(
      captures, tabular = FALSE, in_list_label = "1", not_in_list_label = "0",
      K = 2L, a_alpha = 0.25, b_alpha = 0.25, buffer_size = 100L,
      thinning = 1L, seed = 20261209L, verbose = FALSE
    )
    draws <- LCMCR::lcmCR_PostSampl(
      object, burnin = 2L, samples = 2L, thinning = 1L,
      clear_buffer = TRUE, output = FALSE
    )
    is.numeric(draws) && length(draws) == 2L && all(is.finite(draws))
  })
  if (!isTRUE(lcm$ok) || !isTRUE(lcm$value)) fail("LCMCR API-shape smoke control failed")

  dgasmoke <- run_captured(function() {
    weights <- dga::bma.cr(
      Y = array(as.numeric(counts), dim = c(2L, 2L, 2L)),
      Nmissing = 1:3,
      delta = 0.125,
      graphs = graphs3,
      logprior = rep(0, 3),
      log.prior.model.weights = NULL
    )
    is.matrix(weights) && ncol(weights) == 3L && all(is.finite(weights))
  })
  if (!isTRUE(dgasmoke$ok) || !isTRUE(dgasmoke$value)) fail("dga API-shape smoke control failed")

  TRUE
}

main <- function() {
  args <- commandArgs(trailingOnly = TRUE)
  if (length(args) != 2L) {
    fail("usage: Rscript /opt/prior-tools/runner.R /input/estimation.csv /output")
  }
  input_path <- args[[1L]]
  output_dir <- args[[2L]]
  if (!dir.exists(output_dir)) {
    fail("output directory does not exist")
  }
  existing <- list.files(output_dir, all.files = TRUE, no.. = TRUE)
  if (length(existing) != 0L) {
    fail("output directory is not empty before the single invocation")
  }

  cat("prior-tools structural controls: start\n")
  input <- parse_input(input_path)
  if (!bit_order_control()) {
    fail("capture-history bit-order control failed")
  }
  versions <- package_versions()
  gsl <- gsl_control()
  threads <- thread_control()
  sha256_version <- sha256sum_version()
  graphs3 <- load_graphs3()
  smoke_controls(graphs3)
  cat("prior-tools structural controls: pass\n")

  rows <- vector("list", length(input$rows))
  for (i in seq_along(input$rows)) {
    row <- input$rows[[i]]
    counts <- row$counts
    zdat <- capture_matrix(counts)
    captures <- expanded_capture_frame(counts)
    seed <- lcmcr_row_seed(row$study, row$run, row$table_index)

    mse <- finalize_tool(run_captured(function() mse_call(zdat)))
    lcmcr <- finalize_tool(run_captured(function() lcmcr_call(captures, seed)))
    rcapture <- finalize_tool(run_captured(function() rcapture_call(zdat)))
    dga <- finalize_tool(run_captured(function() dga_call(counts, graphs3)))
    existence <- existence_calls(zdat)

    rows[[i]] <- list(
      study = row$study,
      run = row$run,
      table_index = row$table_index,
      observed_count = sum(counts),
      tools = list(mse = mse, lcmcr = lcmcr, rcapture = rcapture, dga = dga),
      existence = list(
        mse = existence$status,
        detail = existence$detail,
        semantics = "status bit 1 is Fienberg-Rinaldo nonexistence; status bit 2 is rank/identifiability failure; unseen history 000 omitted from zdat and reconstructed as zero by ingest_data"
      )
    )
    if (i %% 25L == 0L || i == length(input$rows)) {
      cat(sprintf("prior-tools rows completed: %d/%d\n", i, length(input$rows)))
    }
  }

  payload <- list(
    schema = "lacuna-prior-tools-raw-v1",
    input = list(
      path = "/input/estimation.csv",
      sha256 = input$sha256,
      bytes = input$bytes,
      rows = length(input$rows)
    ),
    environment = list(
      r_version = R.version.string,
      platform = R.version$platform,
      os_type = .Platform$OS.type,
      packages = versions,
      gsl = gsl,
      numerical_thread_environment = threads,
      sha256sum = list(
        path = "/usr/bin/sha256sum",
        version = sha256_version,
        input_bytes_mechanism = "byte-exact temporary file plus /usr/bin/sha256sum with exact exit/stdout/stderr validation"
      )
    ),
    controls = list(
      input_digest = TRUE,
      pinned_base_sha256sum = TRUE,
      input_rows = TRUE,
      structural_zero = TRUE,
      bit_order = TRUE,
      package_versions = TRUE,
      gsl_linkage = TRUE,
      api_shape_smoke = TRUE
    ),
    rows = rows
  )

  final <- file.path(output_dir, "raw-output.json")
  tmp <- file.path(output_dir, "raw-output.json.tmp")
  text <- jsonlite::toJSON(payload, auto_unbox = TRUE, pretty = TRUE, digits = NA, na = "null", null = "null")
  writeLines(text, tmp, useBytes = TRUE)
  if (!file.rename(tmp, final)) {
    fail("raw output rename failed")
  }
  cat("prior-tools raw output written\n")
}

main()
