#!/usr/bin/env python3
"""What `pip install lacuna-mse` gives against what this tree is. Needs the network.

    uv run python scripts/pypi_diff.py            # write artifacts/release/pypi-diff.json
    uv run python scripts/pypi_diff.py --check    # no network: is the file true of the tree?

The tree's `pyproject.toml` says 1.0.0 and so does the wheel on PyPI, and they are not
the same code (D151). This reads PyPI's own JSON for the project, downloads the wheel of
`VERSION`, checks the SHA-256 PyPI gives for it, and compares every package file in the wheel
with `src/lacuna`. The file it writes holds the wheel's hash, each package file's hash in
the wheel, and which files differ, exist only in the tree, or only in the wheel.

`--check` uses no network. It recomputes the tree's side: a package file the file calls the
same must still have the wheel's hash, one it calls different must not, and the tree
must hold exactly the package files the file lists. The JSON key
`wheel_modules_sha256` keeps its first name for compatibility; it now covers data files
too. `tests/test_pypi_diff.py` runs it.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
OUT = ROOT / "artifacts" / "release" / "pypi-diff.json"
PROJECT, VERSION = "lacuna-mse", "1.0.0"
INDEX = f"https://pypi.org/pypi/{PROJECT}/json"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def tree_modules() -> dict[str, str]:
    """Every packaged file, not only Python modules; the name predates data fixtures."""
    return {
        str(f.relative_to(SRC)): sha256(f.read_bytes())
        for f in sorted((SRC / "lacuna").rglob("*"))
        if f.is_file() and "__pycache__" not in f.parts
    }


def compare(wheel: dict[str, str], tree: dict[str, str]) -> dict:
    both = sorted(set(wheel) & set(tree))
    return {
        "same": [f for f in both if wheel[f] == tree[f]],
        "differ": [f for f in both if wheel[f] != tree[f]],
        "only_in_tree": sorted(set(tree) - set(wheel)),
        "only_in_wheel": sorted(set(wheel) - set(tree)),
    }


def fetch() -> dict:
    with urllib.request.urlopen(INDEX, timeout=60) as r:
        index = json.load(r)
    files = [f for f in index["releases"][VERSION] if f["filename"].endswith(".whl")]
    if len(files) != 1:
        raise SystemExit(f"PyPI lists {len(files)} wheels of {VERSION}, not one")
    f = files[0]
    with urllib.request.urlopen(f["url"], timeout=120) as r:
        data = r.read()
    if sha256(data) != f["digests"]["sha256"]:
        raise SystemExit("the wheel is not the one PyPI's index hashes")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        wheel = {n: sha256(z.read(n)) for n in sorted(z.namelist())
                 if n.startswith("lacuna/") and not n.endswith("/")}  # fmt: skip
    return {
        "project": PROJECT,
        "version": VERSION,
        "latest_on_pypi": index["info"]["version"],
        "versions_on_pypi": sorted(index["releases"]),
        "wheel": {
            "filename": f["filename"],
            "sha256": f["digests"]["sha256"],
            "uploaded": f["upload_time_iso_8601"],
            "yanked_when_read": bool(f["yanked"]),
        },
        "wheel_modules_sha256": wheel,
        **compare(wheel, tree_modules()),
    }


def stale(doc: dict) -> list[str]:
    """Why the committed file is not true of this tree. Empty: it is."""
    now = compare(doc["wheel_modules_sha256"], tree_modules())
    return [f"{k}: the file says {doc[k]}, the tree gives {now[k]}"
            for k in now if now[k] != doc[k]]  # fmt: skip


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    if a.check:
        if not OUT.exists():
            print(f"{OUT.relative_to(ROOT)} does not exist")
            return 1
        why = stale(json.loads(OUT.read_text()))
        print("\n".join(why) if why else "pypi-diff: the file is true of the tree")
        return 1 if why else 0
    doc = fetch()
    OUT.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n")
    print(json.dumps({k: doc[k] for k in ("differ", "only_in_tree", "only_in_wheel")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
