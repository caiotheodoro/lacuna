"""Fail-closed check that OPENBLAS_CORETYPE reaches the loaded OpenBLAS kernel.

NumPy wheels may use a symbol-prefixed scipy-openblas library.  This script locates the
bundled library, tries the known corename symbols, and exits 2 when dispatch cannot be
proved.  It never reports a skip as a pass.
"""

from __future__ import annotations

import argparse
import ctypes
import glob
import json
import os
import sys
from pathlib import Path


def find_openblas() -> str | None:
    roots = glob.glob(str(Path(sys.prefix) / "lib" / "python*" / "site-packages"))
    patterns = [
        "numpy.libs/libscipy_openblas*.so*",
        "numpy.libs/libopenblas*.so*",
        "scipy.libs/libscipy_openblas*.so*",
        "scipy.libs/libopenblas*.so*",
    ]
    for root in roots:
        for pattern in patterns:
            found = glob.glob(str(Path(root) / pattern))
            if found:
                return sorted(found)[0]
    return None


def corename(path: str) -> str | None:
    try:
        lib = ctypes.CDLL(path)
    except OSError:
        return None
    for name in (
        "scipy_openblas_get_corename64_",
        "scipy_openblas_get_corename_",
        "openblas_get_corename",
        "gotoblas_corename",
    ):
        try:
            fn = getattr(lib, name)
        except AttributeError:
            continue
        fn.restype = ctypes.c_char_p
        value = fn()
        return value.decode("ascii", "replace") if value else None
    return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--require-core", help="override OPENBLAS_CORETYPE for the proof")
    args = parser.parse_args()
    requested = args.require_core or os.environ.get("OPENBLAS_CORETYPE")
    if args.require_core:
        os.environ["OPENBLAS_CORETYPE"] = args.require_core
    path = find_openblas()
    got = corename(path) if path else None
    report = {
        "schema": "lacuna.openblas-dispatch/v1",
        "requested": requested,
        "library": path,
        "observed_corename": got,
        "ok": bool(requested and got and got.lower() == requested.lower()),
    }
    print(json.dumps(report, sort_keys=True))
    if not path or got is None:
        return 2
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
