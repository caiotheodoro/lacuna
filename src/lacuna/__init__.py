"""lacuna: how many actions did the agent take that no log line shows?"""

from importlib.metadata import PackageNotFoundError, version

# The small downstream-facing API. `lacuna.public` is the module of record; these names
# are re-exported so the recipe is `import lacuna` rather than a search through internals.
from lacuna.public import (
    API_VERSION,
    ClusterBootstrap,
    Estimate,
    cluster_bootstrap_point,
    count_table,
    estimate_table,
    load_fixture,
    numerical_report,
    stable_point,
)

try:
    __version__ = version("lacuna-mse")
except PackageNotFoundError:  # a source tree that was never installed
    __version__ = "0+unknown"

# The wheel PyPI serves as 1.0.0 was built before this code and behaves differently
# (`artifacts/release/pypi-diff.json`, docs/RELEASE.md, D151). The version number could
# not be raised here, so this says what the number alone does not.
NOT_THE_PYPI_WHEEL = (
    "this is the repository's code, later than the 1.0.0 wheel on PyPI and not the same; "
    "see docs/RELEASE.md"
)

__all__ = [
    "API_VERSION",
    "ClusterBootstrap",
    "Estimate",
    "NOT_THE_PYPI_WHEEL",
    "__version__",
    "cluster_bootstrap_point",
    "count_table",
    "estimate_table",
    "load_fixture",
    "numerical_report",
    "stable_point",
]
