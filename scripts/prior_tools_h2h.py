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
VERSIONS = {
    "MultipleSystemsEstimation": "1.3.2",
    "LCMCR": "0.4.14",
    "Rcapture": "1.4-4",
    "dga": "2.0.2",
}
TOOLS = ("mse", "lcmcr", "rcapture", "dga")
TOOL_ARGUMENTS = {
    "mse": {
        "function": "estimate_population_bic",
        "nboot": 1000,
        "iseed": 1234,
        "output": "total abundance",
    },
    "lcmcr": {
        "function": "lcmCR+lcmCR_PostSampl",
        "K": 5,
        "seed_base": 20261209,
        "burnin": 10000,
        "samples": 1000,
        "thinning": 100,
        "output": "posterior total N",
    },
    "rcapture": {
        "function": "closedpMS.t+closedpCI.t",
        "maxorder": 2,
        "selection": "BIC",
        "output": "abundance",
    },
    "dga": {
        "function": "bma.cr",
        "delta": 0.125,
        "FMAX": 20,
        "output": "observed n plus posterior missing count",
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
    ``study6s_lib.pooled``, exactly as the registered analyses do.
    """
    out: list[dict[str, Any]] = []
    inputs: dict[str, str] = {}

    study5_path = root / "artifacts" / "study5" / "confirm.json"
    study5 = json.loads(study5_path.read_text())
    inputs["study5"] = sha256_file(study5_path)
    for pos, record in enumerate(r for r in study5["runs"] if r["condition"] == "s1"):
        table = [int(v) for v in s6.pooled(record)]
        out.append(
            {
                "study": "study5",
                "run": record["run"],
                "table_index": pos,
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
        for pos, record in enumerate(r for r in records if r["condition"] == "s1"):
            out.append(
                {
                    "study": study,
                    "run": record["run"],
                    "table_index": pos,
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
    for row in rows:
        study = str(row["study"])
        run = str(row["run"])
        table_index = int(row["table_index"])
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


def unbounded_row(n_true: int, error: str) -> dict[str, Any]:
    row = s6.interval_row(math.inf, 0.0, math.inf, n_true)
    row["detail"] = {"tool_error": error}
    return row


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
    stats = []
    for _ in range(draws):
        sample = rng.choice(arr, size=len(arr), replace=True)
        stats.append(_extended_mean(sample))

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
        reading = "ll_sa_hom better"
    elif hi < 0:
        reading = "tool better"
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
        "sign_p": s6.binom_two_sided(wins, wins + losses),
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
    rank/identifiability condition. The comparison is only the existence bit,
    so statuses 0 and 2 are existence-positive. The raw status remains in every
    row so the identifiability bit is not erased.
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
            "ll_sa_hom better",
            "tool better",
            "not separated",
            "undefined",
        }:
            errors.append(f"{path}.paired_bootstrap.reading is invalid")

    sign = value.get("sign_summary")
    sign_keys = {"ll_sa_hom_wins", "tool_wins", "ties", "sign_p"}
    if not isinstance(sign, Mapping):
        errors.append(f"{path}.sign_summary must be an object")
    else:
        _exact_keys(sign, sign_keys, f"{path}.sign_summary", errors)
        for key in ("ll_sa_hom_wins", "tool_wins", "ties"):
            if not _plain_int(sign.get(key)) or sign.get(key, -1) < 0:
                errors.append(f"{path}.sign_summary.{key} must be a nonnegative integer")
        if (
            not _finite_number(sign.get("sign_p"))
            or not 0.0 <= float(sign.get("sign_p", math.nan)) <= 1.0
        ):
            errors.append(f"{path}.sign_summary.sign_p must be in [0, 1]")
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
                _validate_interval_row(tools[tool], f"{path}.tools.{tool}", errors)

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
        _exact_keys(exist, {"mse"}, f"{path}.existence", errors)
        mse = exist.get("mse")
        if not isinstance(mse, Mapping):
            errors.append(f"{path}.existence.mse must be an object")
        else:
            _exact_keys(mse, set(model_labels()), f"{path}.existence.mse", errors)
            for model in model_labels():
                if not _plain_int(mse.get(model)) or mse.get(model) not in (0, 1, 2, 3):
                    errors.append(f"{path}.existence.mse.{model} must be an integer in 0..3")


def validate_artifact_schema(value: Mapping[str, Any]) -> list[str]:
    """Return deep schema violations in a future real artifact; never fabricate one."""
    keys = {
        "post_hoc",
        "commit",
        "image_digest",
        "package_versions",
        "tool_arguments",
        "input_sha256",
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
    commit = value.get("commit")
    if (
        type(commit) is not str
        or len(commit) != 40
        or not all(c in "0123456789abcdef" for c in commit)
    ):
        errors.append("artifact.commit must be a lowercase 40-hex commit")
    digest = value.get("image_digest")
    if (
        type(digest) is not str
        or not digest.startswith("sha256:")
        or not _hex64(digest.removeprefix("sha256:"))
    ):
        errors.append("artifact.image_digest must be 'sha256:' followed by lowercase 64 hex")
    if value.get("package_versions") != VERSIONS:
        errors.append("artifact.package_versions must exactly equal the pinned versions")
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

    tables = value.get("tables")
    if not isinstance(tables, list) or not tables:
        errors.append("artifact.tables must be a nonempty list")
        tables_len = 0
    else:
        tables_len = len(tables)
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


def dockerfile(snapshot_url: str, base_image: str) -> str:
    """Render the future R image text. Rendering is not pulling or execution."""
    packages = " ".join(f'"{name}"' for name in VERSIONS)
    checks = "; ".join(
        f'stopifnot(as.character(packageVersion("{name}")) == "{version}")'
        for name, version in VERSIONS.items()
    )
    return f"""FROM {base_image}
RUN apt-get update && apt-get install -y --no-install-recommends libgsl-dev \\
 && rm -rf /var/lib/apt/lists/*
RUN Rscript -e 'options(repos = c(CRAN = \"{snapshot_url}\")); install.packages(c({packages}))'
RUN Rscript -e '{checks}'
"""


def argument_manifest(snapshot_url: str | None = None) -> dict[str, Any]:
    """Pinned argument manifest for the future run; no package state is asserted."""
    return {
        "snapshot_url": snapshot_url,
        "snapshot_status": "unresolved until authorized package-manager access",
        "versions": dict(VERSIONS),
        "tool_arguments": json.loads(json.dumps(TOOL_ARGUMENTS)),
        "paired_bootstrap": {
            "seed": BOOT_SEED,
            "draws": BOOT_DRAWS,
            "resampling_unit": "run",
            "quantile": "exact linear percentile interpolation",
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
