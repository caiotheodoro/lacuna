# syntax=docker/dockerfile:1
# Frozen asset-build context for the post hoc truth-limited prior-tools run.
# Network access is required only while building this image. The measurement
# invocation is network-disabled and mounts no repository or score input.
FROM --platform=linux/amd64 rocker/r-ver:4.4.2@sha256:df26749182af64d5263bf64149d51a427b476ed28c4e046997143be3f97fdd7c

ENV DEBIAN_FRONTEND=noninteractive \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    BLIS_NUM_THREADS=1 \
    VECLIB_MAXIMUM_THREADS=1 \
    NUMEXPR_NUM_THREADS=1 \
    RCPP_PARALLEL_NUM_THREADS=1 \
    HOME=/tmp

# Ubuntu noble GSL is pinned to immutable exact deb URLs and SHA-256 digests
# at the frozen Ubuntu snapshot. The pinned base supplies coreutils but no curl
# executable; R's libcurl capability is the pinned download mechanism and its
# evidence is captured for provenance. Hash, download, install or version
# failure stops the build before measurement rather than floating.
RUN set -eux; \
    install -d -m 0755 /opt/prior-tools /tmp/gsl-debs; \
    /usr/bin/sha256sum --version | sed -n '1p' > /opt/prior-tools/sha256sum-version.txt; \
    Rscript -e 'if (!isTRUE(capabilities("libcurl"))) stop("R libcurl capability is required"); cat(R.version.string, "\n", sep = ""); cat("capabilities(libcurl)=TRUE\n")' \
      > /opt/prior-tools/r-download-evidence.txt; \
    cd /tmp/gsl-debs; \
    Rscript -e 'get <- function(url, dest) { status <- utils::download.file(url, dest, mode = "wb", quiet = TRUE, method = "libcurl"); if (!identical(as.integer(status), 0L)) stop("pinned Ubuntu deb download failed") }; get("https://snapshot.ubuntu.com/ubuntu/20261023T000000Z/pool/universe/g/gsl/libgslcblas0_2.7.1+dfsg-6ubuntu2_amd64.deb", "libgslcblas0_2.7.1+dfsg-6ubuntu2_amd64.deb"); get("https://snapshot.ubuntu.com/ubuntu/20261023T000000Z/pool/universe/g/gsl/libgsl27_2.7.1+dfsg-6ubuntu2_amd64.deb", "libgsl27_2.7.1+dfsg-6ubuntu2_amd64.deb"); get("https://snapshot.ubuntu.com/ubuntu/20261023T000000Z/pool/universe/g/gsl/libgsl-dev_2.7.1+dfsg-6ubuntu2_amd64.deb", "libgsl-dev_2.7.1+dfsg-6ubuntu2_amd64.deb")'; \
    printf '%s  %s\n' \
      '34ba0c31dd59224734a8cfba704ac381a11bcdb2ba91ff09888e8eda173617d4' 'libgslcblas0_2.7.1+dfsg-6ubuntu2_amd64.deb' \
      'a633774cf0eb1e5cd9fa7671da18ce503ef4d31585d52e27c56de7effcdb321e' 'libgsl27_2.7.1+dfsg-6ubuntu2_amd64.deb' \
      'a93350a23826d58dff49bcd6fdcbcd669c9571ff5d9b3f10ac0bdb337503d581' 'libgsl-dev_2.7.1+dfsg-6ubuntu2_amd64.deb' \
      | /usr/bin/sha256sum --check --strict -; \
    dpkg -i \
      ./libgslcblas0_2.7.1+dfsg-6ubuntu2_amd64.deb \
      ./libgsl27_2.7.1+dfsg-6ubuntu2_amd64.deb \
      ./libgsl-dev_2.7.1+dfsg-6ubuntu2_amd64.deb; \
    test "$(dpkg-query -W libgsl-dev | cut -f2)" = '2.7.1+dfsg-6ubuntu2'; \
    test "$(dpkg-query -W libgsl27 | cut -f2)" = '2.7.1+dfsg-6ubuntu2'; \
    test "$(dpkg-query -W libgslcblas0 | cut -f2)" = '2.7.1+dfsg-6ubuntu2'; \
    rm -rf /tmp/gsl-debs /var/lib/apt/lists/*

# R package lock. The Posit snapshot and both package-index hashes are frozen.
# Each artifact is retrieved through the noble/R-4.4 binary content path,
# verified against the binary index's package Hash field, inspected as a binary
# installed-package tarball, and unpacked without falling back to source
# compilation. A mismatch is a build failure, never a version float.
RUN <<'OUTER_EOF'
set -eux
mkdir -p /tmp/prior-tool-packages
cat > /tmp/install-prior-tools.R <<'EOF'
snapshot <- "https://packagemanager.posit.co/cran/__linux__/noble/2026-10-23"
src_index_bytes <- 5412307L
src_index_sha256 <- "71a9c8ad2c82a57db6fe04aa37557e2fe2dbce99a78f050c2c01c0581236f86e"
bin_index_bytes <- 6075011L
bin_index_sha256 <- "02e61e3626ec33521b98b22280e4b5494cac0a7dd692fa5e7f33bf8c3903c696"
user_agent <- "R/4.4.2 R (4.4.2 x86_64-pc-linux-gnu x86_64 linux-gnu)"
options(HTTPUserAgent = user_agent, timeout = 120)

system_sha256sum <- function(path) {
  if (!file.exists("/usr/bin/sha256sum")) {
    stop("pinned-base /usr/bin/sha256sum is absent", call. = FALSE)
  }
  stdout_file <- tempfile()
  stderr_file <- tempfile()
  status <- system2("/usr/bin/sha256sum", shQuote(path), stdout = stdout_file, stderr = stderr_file)
  stdout_lines <- if (file.exists(stdout_file)) readLines(stdout_file, warn = FALSE) else character(0)
  stderr_lines <- if (file.exists(stderr_file)) readLines(stderr_file, warn = FALSE) else character(0)
  unlink(c(stdout_file, stderr_file), force = TRUE)
  digest <- if (length(stdout_lines) == 1L) sub("  .*$", "", stdout_lines) else ""
  if (!identical(as.integer(status), 0L) || length(stderr_lines) != 0L ||
      !grepl("^[0-9a-f]{64}$", digest)) {
    stop("pinned-base sha256sum invocation failed or produced malformed output", call. = FALSE)
  }
  digest
}

verify_index <- function(path, expected_bytes, expected_sha256) {
  dest <- tempfile(fileext = ".PACKAGES")
  download.file(paste0(snapshot, path), dest, mode = "wb", quiet = TRUE, method = "libcurl")
  actual_bytes <- file.info(dest)$size
  actual_sha256 <- system_sha256sum(dest)
  if (!identical(as.integer(actual_bytes), as.integer(expected_bytes)) ||
      !identical(actual_sha256, expected_sha256)) {
    stop("Posit package-index hash mismatch; build is killed before measurement", call. = FALSE)
  }
  invisible(TRUE)
}
verify_index("/src/contrib/PACKAGES", src_index_bytes, src_index_sha256)
verify_index("/bin/linux/4.4-noble/contrib/4.4/PACKAGES", bin_index_bytes, bin_index_sha256)

lock <- data.frame(
  package = c(
    "Matrix", "lattice", "MASS", "survival", "MatrixModels", "SparseM",
    "quantreg", "mcmc", "coda", "MCMCpack", "lpSolve",
    "MultipleSystemsEstimation", "chron", "Rcpp", "RcppArmadillo", "dga",
    "LCMCR", "Rcapture", "jsonlite"
  ),
  upstream_version = c(
    "1.7-6", "0.23-1", "7.3-66", "3.8-12", "0.5-4", "1.84-2",
    "6.1", "0.9-8", "0.19-4.1", "1.7-1", "5.6.23",
    "1.3.2", "2.3-63", "1.1.2", "15.6.2-1", "2.0.2",
    "0.4.14", "1.4-4", "2.0.0"
  ),
  binary_md5 = c(
    "38441ab3923417e0b8da82e877ce3afc",
    "b12b30588a0f572addee24e46faddb2a",
    "bc56bd06259a06f77aaa8793e9a492e4",
    "a8ea45ba3607413da8a97c11229ab462",
    "63e5061d26f128e599f940eb3df27044",
    "c224a4608becb5f19ecb92990957c303",
    "1228a7bd1e8a52043998735562c2f420",
    "000d46d464223acc221f9570c6f9d65a",
    "20101b12373def6216d2f179962a1711",
    "726ef096ea5ed39492801b5e585fccc9",
    "e2195950b48b886518474e5fd8e6e3e6",
    "55fabd10686975d6e02440655ae2f71f",
    "28f876ce3e388e7dff69ad61badfbc5d",
    "9dd48d3196bb0778b55a5dd31f5a39b8",
    "33e6d7b3e366eb6af3ea4b2f3503e3ed",
    "a0d6dd4ebfca469b7166137b097a0dc2",
    "791c4f19a101e278f1f6088d1bdda479",
    "80bcbacdbfe9123599f562eaa7862751",
    "39dc363107c0db00147a00375ab0b99e"
  ),
  needs_compilation = c(
    TRUE, TRUE, TRUE, TRUE, FALSE, TRUE,
    TRUE, TRUE, FALSE, TRUE, TRUE,
    FALSE, TRUE, TRUE, TRUE, TRUE,
    TRUE, FALSE, TRUE
  ),
  stringsAsFactors = FALSE
)

lib <- .libPaths()[1L]
if (!dir.exists(lib) || file.access(lib, 2L) != 0L) {
  stop("the first R library is not writable during the pinned build", call. = FALSE)
}

for (i in seq_len(nrow(lock))) {
  pkg <- lock$package[i]
  upstream <- lock$upstream_version[i]
  filename <- paste0(pkg, "_", upstream, ".tar.gz")
  url <- paste0(snapshot, "/src/contrib/", filename)
  dest <- file.path("/tmp/prior-tool-packages", filename)
  download.file(url, dest, mode = "wb", quiet = TRUE, method = "libcurl")
  actual_md5 <- unname(tools::md5sum(dest))
  if (!identical(actual_md5, lock$binary_md5[i])) {
    stop(paste0("binary artifact hash mismatch for ", pkg, "; build is killed before measurement"), call. = FALSE)
  }
  entries <- utils::untar(dest, list = TRUE)
  clean_entries <- sub("^\\./", "", entries)
  top <- unique(sub("/.*$", "", clean_entries))
  package_prefix <- paste0(pkg, "/")
  in_tree <- clean_entries == pkg | clean_entries == package_prefix | startsWith(clean_entries, package_prefix)
  if (!identical(top, pkg) || any(!in_tree)) {
    stop(paste0("binary artifact for ", pkg, " does not contain exactly its package tree"), call. = FALSE)
  }
  if (!any(clean_entries == paste0(pkg, "/DESCRIPTION")) ||
      !any(clean_entries == paste0(pkg, "/Meta/package.rds"))) {
    stop(paste0("binary artifact for ", pkg, " lacks installed-package metadata"), call. = FALSE)
  }
  if (isTRUE(lock$needs_compilation[i]) && !any(startsWith(clean_entries, paste0(pkg, "/libs/")))) {
    stop(paste0("artifact for ", pkg, " is not a compiled Posit binary package"), call. = FALSE)
  }
  target <- file.path(lib, pkg)
  if (dir.exists(target)) {
    unlink(target, recursive = TRUE, force = TRUE)
  }
  utils::untar(dest, exdir = lib)
}

runtime_expected <- gsub("-", ".", lock$upstream_version, fixed = TRUE)
names(runtime_expected) <- lock$package
runtime_actual <- vapply(
  lock$package,
  function(pkg) as.character(utils::packageVersion(pkg)),
  character(1)
)
if (!identical(unname(runtime_actual), unname(runtime_expected))) {
  print(data.frame(package = lock$package, expected = runtime_expected, actual = runtime_actual))
  stop("pinned package runtime-version mismatch; build is killed before measurement", call. = FALSE)
}

package_lock <- list(
  schema = "lacuna-prior-tools-package-lock-v1",
  platform = "linux/amd64",
  base_image = "rocker/r-ver:4.4.2@sha256:df26749182af64d5263bf64149d51a427b476ed28c4e046997143be3f97fdd7c",
  posit_snapshot = snapshot,
  posit_source_index = list(bytes = src_index_bytes, sha256 = src_index_sha256),
  posit_binary_index = list(
    path = "bin/linux/4.4-noble/contrib/4.4/PACKAGES",
    bytes = bin_index_bytes,
    sha256 = bin_index_sha256
  ),
  posit_binary_user_agent = user_agent,
  ubuntu_snapshot = "20261023T000000Z",
  apt_packages = list(
    `libgsl-dev` = "2.7.1+dfsg-6ubuntu2",
    libgsl27 = "2.7.1+dfsg-6ubuntu2",
    libgslcblas0 = "2.7.1+dfsg-6ubuntu2"
  ),
  apt_deb_urls = list(
    `libgsl-dev` = "https://snapshot.ubuntu.com/ubuntu/20261023T000000Z/pool/universe/g/gsl/libgsl-dev_2.7.1+dfsg-6ubuntu2_amd64.deb",
    libgsl27 = "https://snapshot.ubuntu.com/ubuntu/20261023T000000Z/pool/universe/g/gsl/libgsl27_2.7.1+dfsg-6ubuntu2_amd64.deb",
    libgslcblas0 = "https://snapshot.ubuntu.com/ubuntu/20261023T000000Z/pool/universe/g/gsl/libgslcblas0_2.7.1+dfsg-6ubuntu2_amd64.deb"
  ),
  apt_deb_sha256 = list(
    `libgsl-dev` = "a93350a23826d58dff49bcd6fdcbcd669c9571ff5d9b3f10ac0bdb337503d581",
    libgsl27 = "a633774cf0eb1e5cd9fa7671da18ce503ef4d31585d52e27c56de7effcdb321e",
    libgslcblas0 = "34ba0c31dd59224734a8cfba704ac381a11bcdb2ba91ff09888e8eda173617d4"
  ),
  system_tool_versions = list(
    sha256sum = readLines("/opt/prior-tools/sha256sum-version.txt", n = 1L, warn = FALSE),
    r_download = paste(readLines("/opt/prior-tools/r-download-evidence.txt", warn = FALSE), collapse = " | ")
  ),
  r_packages = stats::setNames(lapply(seq_len(nrow(lock)), function(i) {
    list(
      upstream_version = lock$upstream_version[i],
      runtime_version = runtime_expected[i],
      binary_md5 = lock$binary_md5[i],
      binary_url = paste0(snapshot, "/src/contrib/", lock$package[i], "_", lock$upstream_version[i], ".tar.gz"),
      posit_binary_artifact_required = TRUE,
      needs_compilation_upstream = lock$needs_compilation[i]
    )
  }), lock$package)
)
writeLines(
  jsonlite::toJSON(package_lock, auto_unbox = TRUE, pretty = TRUE, digits = NA, na = "null", null = "null"),
  "/opt/prior-tools/package-lock.json",
  useBytes = TRUE
)
EOF
mkdir -p /opt/prior-tools
Rscript /tmp/install-prior-tools.R
rm -rf /tmp/prior-tool-packages /tmp/install-prior-tools.R
OUTER_EOF

COPY runner.R /opt/prior-tools/runner.R
RUN chmod 0555 /opt/prior-tools/runner.R && chmod 0444 /opt/prior-tools/package-lock.json

USER 1000:1000
WORKDIR /opt/prior-tools
