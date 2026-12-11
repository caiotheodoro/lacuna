"""Artifact schema validation and pinned command manifests for the prior-tools harness.

Moved verbatim out of scripts/prior_tools_h2h.py; validation semantics are unchanged.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from prior_tools_h2h_common import (
    APT_PACKAGE_VERSIONS,
    BASE_ADJACENT_SNAPSHOT_VERSIONS,
    BASE_IMAGE,
    BASE_IMAGE_DIGEST,
    BASE_IMAGE_REFERENCE,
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
    MEASUREMENT_REPO_ROOT,
    MEASUREMENT_RUN_DIR,
    NOMINAL_INFERENCE_NOTE,
    PACKAGE_INSTALLATION_MODE,
    PLATFORM,
    RUNTIME_PACKAGE_VERSIONS,
    SNAPSHOT_INDEXES,
    SNAPSHOT_URL,
    SOURCE_ARTIFACT_SHA256,
    TIMEOUT_KILL_AFTER,
    TOOL_ARGUMENTS,
    TOOLS,
    TRANSITIVE_PACKAGE_VERSIONS,
    VERSIONS,
    model_labels,
)

ROOT = Path(__file__).resolve().parents[1]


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
