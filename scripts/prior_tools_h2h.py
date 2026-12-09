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
from pathlib import Path
from typing import Any

import numpy as np
import study6s_lib as s6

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


def paired_bootstrap(
    differences: Sequence[float], draws: int = BOOT_DRAWS, seed: int = BOOT_SEED
) -> dict[str, Any]:
    """Percentile paired bootstrap over runs.

    Infinite differences dominate every resample that contains them. A finite
    quantile is emitted only when it is finite; no arbitrary cap is imposed.
    """
    if not differences:
        raise ValueError("no paired differences")
    arr = np.asarray(differences, dtype=float)
    finite = arr[np.isfinite(arr)]
    mean = (
        math.inf
        if np.any(arr == math.inf)
        else -math.inf
        if np.any(arr == -math.inf)
        else float(np.mean(arr))
    )
    rng = np.random.default_rng(seed)
    stats = []
    for _ in range(draws):
        sample = rng.choice(arr, size=len(arr), replace=True)
        if np.any(sample == math.inf):
            stats.append(math.inf)
        elif np.any(sample == -math.inf):
            stats.append(-math.inf)
        else:
            stats.append(float(np.mean(sample)))

    def quantile(q: float) -> float:
        values = sorted(stats)
        pos = int(math.ceil(q * len(values))) - 1
        return float(values[max(0, min(len(values) - 1, pos))])

    lo, hi = quantile(0.025), quantile(0.975)
    return {
        "runs": len(arr),
        "draws": draws,
        "seed": seed,
        "mean": mean if math.isfinite(mean) else ("inf" if mean > 0 else "-inf"),
        "finite_differences": len(finite),
        "infinite_positive": int(np.sum(arr == math.inf)),
        "infinite_negative": int(np.sum(arr == -math.inf)),
        "ci95": [
            lo if math.isfinite(lo) else ("inf" if lo > 0 else "-inf"),
            hi if math.isfinite(hi) else ("inf" if hi > 0 else "-inf"),
        ],
        "reading": "ll_sa_hom better" if lo > 0 else "tool better" if hi < 0 else "not separated",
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


def validate_artifact_schema(value: Mapping[str, Any]) -> list[str]:
    """Return schema violations in a future real artifact; never fabricate one."""
    errors: list[str] = []
    for key in (
        "post_hoc",
        "commit",
        "image_digest",
        "package_versions",
        "tool_arguments",
        "input_sha256",
        "tables",
        "readings",
        "existence_agreement",
    ):
        if key not in value:
            errors.append(f"missing {key}")
    if value.get("post_hoc") is not True:
        errors.append("post_hoc must be true")
    if "tables" in value and not isinstance(value["tables"], list):
        errors.append("tables must be a list")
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
        "paired_bootstrap": {"seed": BOOT_SEED, "draws": BOOT_DRAWS, "resampling_unit": "run"},
    }


def check_artifact() -> int:
    if not ARTIFACT.exists():
        print(
            f"missing {ARTIFACT.relative_to(ROOT)}: no authorized external R run has produced it",
            file=sys.stderr,
        )
        return 2
    errors = validate_artifact_schema(json.loads(ARTIFACT.read_text()))
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(
        "prior-tools artifact schema present; full numerical recomputation is "
        "implemented by the continuation"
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
    args = parser.parse_args(argv)
    if args.check:
        return check_artifact()
    rows = extract_committed_tables()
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
