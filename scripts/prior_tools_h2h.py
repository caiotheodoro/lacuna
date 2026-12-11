#!/usr/bin/env python3
"""Offline harness for the post hoc prior-tools head-to-head.

This module extracts committed study tables and implements scoring/bootstrap
logic. It does **not** execute R, Docker, CRAN or network measurement and it
never fabricates ``artifacts/robustness/prior-tools-h2h.json``. That artifact
can exist only after the authorized pinned external run described in
``docs/PRIOR-TOOLS-DRAFT.md``.
"""
# ruff: noqa: F401 E402 - explicit compatibility re-exports after the size split

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import study6s_lib as s6

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = ROOT / "artifacts" / "robustness" / "prior-tools-h2h.json"

from prior_tools_h2h_common import (
    APT_DEBS,
    APT_PACKAGE_VERSIONS,
    BASE_ADJACENT_SNAPSHOT_VERSIONS,
    BASE_IMAGE,
    BASE_IMAGE_DIGEST,
    BASE_IMAGE_REFERENCE,
    BIT_ORDER_CONTROLS,
    BOOT_DRAWS,
    BOOT_SEED,
    CONTAINER_ENGINE,
    ESTIMATION_INPUT_BYTES,
    ESTIMATION_INPUT_ROWS,
    ESTIMATION_INPUT_SHA256,
    EXECUTION_INPUT_HOST_PATH,
    EXECUTION_LOCK_PATH,
    EXECUTION_OUTPUT_HOST_PATH,
    EXISTENCE_SEMANTICS,
    FROZEN_ENVIRONMENT_VARIABLES,
    INFERENCE_LABEL,
    MEASUREMENT_HOST_HOME,
    MEASUREMENT_REPO_ROOT,
    MEASUREMENT_RUN_DIR,
    NOMINAL_INFERENCE_NOTE,
    PACKAGE_INSTALLATION_MODE,
    PLATFORM,
    RUNTIME_PACKAGE_VERSIONS,
    SHA256_INPUT_MECHANISM,
    SNAPSHOT_INDEXES,
    SNAPSHOT_URL,
    SOURCE_ARTIFACT_SHA256,
    TIMEOUT_KILL_AFTER,
    TOOL_ARGUMENTS,
    TOOLS,
    TRANSITIVE_PACKAGE_VERSIONS,
    UBUNTU_GSL_POOL,
    UBUNTU_SNAPSHOT_ID,
    VERSIONS,
    model_labels,
    model_name,
    table_existence,
)
from prior_tools_h2h_stats import (
    coverage_summary,
    existence_agreement_rows,
    expected_readings,
    extended_linear_quantile,
    paired_bootstrap,
    paired_differences,
    reading_summary,
    sign_summary,
)
from prior_tools_h2h_validation import (
    _finite_number,
    command_manifest,
    dockerfile,
    runtime_isolation_requirements,
    validate_artifact_schema,
)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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
