"""`artifacts/release/pypi-diff.json` is true of the tree, and the docs say what it says."""

import importlib.util
import json
import sys
from pathlib import Path

import lacuna

ROOT = Path(__file__).resolve().parents[1]
DIFF = ROOT / "artifacts" / "release" / "pypi-diff.json"


def _load():
    spec = importlib.util.spec_from_file_location("pypi_diff", ROOT / "scripts" / "pypi_diff.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["pypi_diff"] = mod
    spec.loader.exec_module(mod)
    return mod


pypi_diff = _load()


def test_the_committed_comparison_is_true_of_this_tree():
    assert pypi_diff.stale(json.loads(DIFF.read_text())) == []


def test_compare_sorts_every_module_into_one_list():
    got = pypi_diff.compare({"a": "1", "b": "2", "d": "4"}, {"a": "1", "b": "x", "c": "3"})
    assert got == {"same": ["a"], "differ": ["b"], "only_in_tree": ["c"], "only_in_wheel": ["d"]}


def test_while_the_tree_differs_from_the_wheel_the_package_and_the_docs_say_so():
    doc = json.loads(DIFF.read_text())
    if not (doc["differ"] or doc["only_in_tree"] or doc["only_in_wheel"]):
        return
    assert "not the same" in lacuna.NOT_THE_PYPI_WHEEL
    release = (ROOT / "docs" / "RELEASE.md").read_text()
    assert "artifacts/release/pypi-diff.json" in release
    for module in doc["differ"] + doc["only_in_tree"]:
        assert f"`{module}`" in release, module
    assert doc["wheel"]["sha256"] in release


def test_release_notes_do_not_confuse_distribution_metadata_with_module_attributes():
    """Adversarial regression: the live old wheel has no module `__version__`."""
    release = (ROOT / "docs" / "RELEASE.md").read_text()
    assert "`lacuna.__version__` is `1.0.0` for both" not in release
    assert "live old wheel's `lacuna` module has" in release
    assert "no `__version__`, no `NOT_THE_PYPI_WHEEL` and no public API" in release
    assert "both carry metadata version 1.0.0" in release


def test_the_version_is_the_installed_one_and_is_exported():
    from importlib.metadata import version

    assert lacuna.__version__ == version("lacuna-mse")
    assert {"NOT_THE_PYPI_WHEEL", "__version__", "estimate_table", "load_fixture"} <= set(
        lacuna.__all__
    )
