"""One file of this folder is not run in the same process as the others.

`tests/test_dataset_mutations.py` validates a build of the dataset once per mutation and
is the longest file here by far. A run of the folder (`make test`, `make validate`, CI)
leaves it out of its own collection, and `tests/test_mutations_in_validate.py`, which is
in that collection, runs every test of it in pytest processes side by side, by the split
the publisher uses, and fails unless each one was collected, run once and passed (D162).
So the file is run once by the gate, in shares, and not a second time in line.

It is left out only when pytest came to it by walking the folder. Named on the command
line (`pytest tests/test_dataset_mutations.py`, which is how the publisher, each share and
a person at work on it start it) it is collected and run as any file is. Nothing else is
left out here, and `tests/test_mutations_in_validate.py` holds this list to the one file
it runs.
"""

from __future__ import annotations

from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
# Run in shares by tests/test_mutations_in_validate.py, and by no other route in a run of
# the folder.
RUN_IN_SHARES = ("test_dataset_mutations.py",)
# Where the test that ran the shares leaves what they did, for the line at the end.
SHARES_KEY = pytest.StashKey[dict]()


def named_on_the_command_line(path: Path, config) -> bool:
    """True if `path` itself (or a test in it) is an argument, not a folder that holds it."""
    start = Path(config.invocation_params.dir)
    for arg in config.args:
        given = Path(str(arg).split("::", 1)[0])
        if not given.is_absolute():
            given = start / given
        if given.resolve() == path:
            return True
    return False


def pytest_ignore_collect(collection_path, config):
    path = Path(collection_path).resolve()
    if path.parent == HERE and path.name in RUN_IN_SHARES:
        if not named_on_the_command_line(path, config):
            return True
    return None


def pytest_terminal_summary(terminalreporter, config) -> None:
    done = config.stash.get(SHARES_KEY, None)
    if done:
        terminalreporter.write_line(f"dataset mutation tests, run in shares: {done['line']}")
