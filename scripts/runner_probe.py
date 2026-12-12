#!/usr/bin/env python3
"""What machine ran this: CPU model and flags, thread settings, numpy dispatch.

Printed beside every hosted reproduction report. D144 records that the early
pinned jobs did not print the CPU; this probe exists so later evidence does not
have that hole.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import platform
import subprocess
import sys

import numpy as np

from lacuna.numerics import toolchain_report

THREAD_VARS = (
    "OPENBLAS_CORETYPE",
    "OPENBLAS_NUM_THREADS",
    "OMP_NUM_THREADS",
    "NPY_DISABLE_CPU_FEATURES",
)
ATTESTATION_BOUNDARY = (
    "Job-reported diagnostics only: CPU model, flags, counts, environment, and "
    "runtime text are not proof of physical hardware, hosted occurrence, custody, "
    "completeness, or hardware diversity."
)


def linux_cpuinfo(text: str) -> dict:
    lines = text.splitlines()
    model = next(
        (line.split(":", 1)[1].strip() for line in lines if line.startswith("model name")), None
    )
    flags = next((line.split(":", 1)[1].split() for line in lines if line.startswith("flags")), [])
    return {
        "model": model,
        "avx2": "avx2" in flags,
        "fma": "fma" in flags,
        "avx512f": "avx512f" in flags,
    }


def cpu() -> dict:
    out = {"machine": platform.machine(), "system": platform.system(), "cpus": os.cpu_count()}
    if sys.platform.startswith("linux"):
        try:
            text = open("/proc/cpuinfo").read()
        except OSError:
            text = ""
        out |= linux_cpuinfo(text)
    elif sys.platform == "darwin":
        proc = subprocess.run(
            ["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True
        )
        out["model"] = proc.stdout.strip() if proc.returncode == 0 else None
    return out


def probe() -> dict:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        np.show_runtime()
    return {
        "cpu": cpu(),
        "env": {key: os.environ.get(key) for key in THREAD_VARS},
        "numpy_runtime": buf.getvalue(),
        "toolchain": toolchain_report(),
    }


def _main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(
        description="Print CPU, thread, numpy, and toolchain provenance."
    ).parse_args(argv)
    print(f"runner-probe: {ATTESTATION_BOUNDARY}", file=sys.stderr)
    print(json.dumps(probe(), indent=1, sort_keys=True))
    return 0


def main(argv: list[str] | None = None) -> int:
    """Fail closed at the command boundary; malformed input or setup exits 2."""
    try:
        return _main(argv)
    except Exception as exc:  # noqa: BLE001 - CLI boundary; no automation exception escapes
        print(f"runner-probe: invalid or incomplete input/setup: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
