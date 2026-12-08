"""`make validate` is the CI gate, so it must run on a bare runner.

The workflow installs and then validates, with the test step dealt to several machines
(D170): each runs `make test-share`, and the last job runs `make validate-shares`, which
is `validate` with `test` replaced by the check that the shares are the whole of it
(`tests/test_ci_shares.py` holds the split and the check). Nothing either target runs may
need the network, a key, `tectonic` (the paper build) or `docker`; a test that wants
one must skip when it is absent, not fail. The first is checked on the commands
`make -n` expands each target to (sub-makes included), the second by reading the tests.
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "validate.yml"

# What the gate may run: its three sub-targets and the tools they call, nothing else.
ALLOWED = re.compile(
    r"^(\S*/)?make (lint|test|tree-cap-integration-check|privacy-gate)$"
    r"|^uv run (ruff|pytest)\b|^files="
)
# Anything that reaches off the machine, builds the paper, runs a script or needs a key.
FORBIDDEN = re.compile(
    r"\b(curl|wget|ssh|scp|rsync|docker|podman|tectonic|latexmk|huggingface-cli|npm|pip|brew|apt)\b"
    r"|https?://|\bgit (push|pull|fetch|clone|remote)\b|\buv (sync|pip|add|publish|build)\b"
    r"|--group|API_KEY|_TOKEN|\bscripts/|\bpython3?\b|LACUNA_DIST_CHECK|LACUNA_RELEASE_CHECK"
    r"|\bmake (paper|dataset|sim|sim-smoke|repro-headline|repro-fresh|card|paper-check|rig-smoke"
    r"|dist-check)\b"
    r"|\bmake release-(bundle|manifest|manifest-check)\b"
)


# The one script the last job of CI runs, in the one strict form it may take there: it reads
# the shares' reports and collects, and starts no test (tests/test_ci_shares.py).
SHARES_CHECK = re.compile(
    r"^uv run python scripts/test_shares\.py --check \S+ --shares \d+ --strict-commit-binding$"
)
TREE_CAP_CHECK = re.compile(
    r"^uv run python scripts/tree_size_owner_execution\.py --integration-check$"
)
# The one script the privacy gate runs, in the one form it may take (D352): the compressed-
# payload scan, which reads the checkout with the standard library alone.
PRIVACY_COMPRESSED = re.compile(
    r'python3 "' + re.escape(str(ROOT)) + r'/scripts/hygiene\.py" --privacy-compressed \|\| exit 1;'
)
ALLOWED_IN_SHARES = re.compile(
    r"^(\S*/)?make (lint|test-shares-check|tree-cap-integration-check|privacy-gate)$"
    r"|^uv run ruff\b|^files="
)


def _probe(command: str) -> str:
    """What FORBIDDEN is read against: the privacy gate less its grep pattern and its one scan."""
    if not command.startswith("files="):
        return command
    # The privacy gate names token prefixes in its grep pattern; those are patterns, not uses.
    probe, scans = PRIVACY_COMPRESSED.subn("", command.split("xargs grep", 1)[0])
    assert scans == 1, f"the privacy gate does not run its one reviewed scan once: {command}"
    return probe


def _expanded_validate(*target: str) -> list[str]:
    """The commands `make validate` would run, sub-makes expanded (`make -n` runs those)."""
    make = shutil.which("make")
    if make is None:
        pytest.skip("no make on this machine")
    r = subprocess.run(
        [make, "-n", "--no-print-directory", *(target or ("validate",))],
        cwd=ROOT,
        capture_output=True,
        text=True,
        env={k: v for k, v in os.environ.items() if k not in ("MAKEFLAGS", "MFLAGS", "MAKELEVEL")},
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    # A recipe line continued with a backslash is one command.
    joined = re.sub(r"\\\n\s*", " ", r.stdout)
    # GNU make echoes sub-make directory changes; they are not commands.
    return [
        c.strip()
        for c in joined.splitlines()
        if c.strip() and not re.match(r"make(\[\d+\])?: (Entering|Leaving) directory", c.strip())
    ]


def test_workflow_installs_then_validates():
    text = WORKFLOW.read_text()
    assert "pull_request" in text and "push" in text
    assert "ubuntu-latest" in text
    assert "astral-sh/setup-uv" in text and '"3.11"' in text
    runs = re.findall(r"(?m)^\s*run:\s*(.+)$", text)
    assert runs == [
        "make install",
        "make test-share SHARE=${{ matrix.share }}",
        "make install",
        "make validate-shares",
        'test "${{ needs.tests.result }}" = success',
    ], runs


def test_validate_target_stays_offline():
    commands = _expanded_validate()
    joined = "\n".join(commands)
    # lint (check, format), byte-cap gate, test, privacy-gate.
    assert "uv run ruff check" in joined and "uv run ruff format --check" in joined, joined
    assert "uv run pytest -q" in joined and "privacy-gate" in joined, joined
    cap = [c for c in commands if TREE_CAP_CHECK.search(c)]
    assert len(cap) == 1, commands
    for c in commands:
        if c in cap:
            continue
        assert ALLOWED.search(c), f"validate runs something not reviewed here: {c}"
        assert not FORBIDDEN.search(_probe(c)), (
            f"validate would reach out, build or run a script: {c}"
        )


def test_validate_in_shares_stays_offline_and_differs_from_validate_in_the_test_step_alone():
    commands = _expanded_validate("validate-shares")
    whole = _expanded_validate()
    check = [c for c in commands if SHARES_CHECK.search(c)]
    assert len(check) == 1, commands
    # The same commands in the same order, but for the test step.
    swap = {"uv run pytest -q": check[0]}
    assert commands == [
        re.sub(r"make test$", "make test-shares-check", swap.get(c, c)) for c in whole
    ]
    cap = [c for c in commands if TREE_CAP_CHECK.search(c)]
    assert len(cap) == 1, commands
    for c in commands:
        if c in check or c in cap:
            continue
        assert ALLOWED_IN_SHARES.search(c), f"validate-shares runs something not reviewed here: {c}"
        assert not FORBIDDEN.search(_probe(c)), f"validate-shares would reach out or build: {c}"


def test_one_share_is_the_test_step_with_the_split_and_nothing_narrowed():
    commands = _expanded_validate("test-share", "SHARE=1", "SHARES=3", "SHARE_REPORTS=.r")
    runs = [c for c in commands if "pytest" in c]
    assert len(runs) == 1, commands
    words = shlex.split(runs[0])
    assignment = f"PYTHONPATH='{ROOT}/src:{ROOT}/scripts'"
    assert runs[0].startswith(assignment + " ")
    assert runs[0].endswith("--shard-report '.r/share-1.json'")
    assert "mkdir -p '.r' && rm -f '.r/share-1.json'" in commands
    # Where the plugin is found, then `make test`'s own command, then the plugin's options.
    assert words[0] == f"PYTHONPATH={ROOT}/src:{ROOT}/scripts"
    assert words[1:5] == ["uv", "run", "pytest", "-q"]
    assert words[5:] == [
        "-p",
        "pytest_shard",
        "--shard",
        "1/3",
        "--shard-by",
        "file",
        "--shard-report",
        ".r/share-1.json",
    ]
    for c in commands:
        assert not FORBIDDEN.search(c.replace(assignment, "")), c


@pytest.mark.parametrize("share", ["", "x", "1/4", "-1", "1 -k test_a"])
def test_a_share_that_is_not_a_whole_number_starts_nothing(share):
    make = shutil.which("make")
    if make is None:
        pytest.skip("no make on this machine")
    env = {k: v for k, v in os.environ.items() if k not in ("MAKEFLAGS", "MFLAGS", "MAKELEVEL")}
    r = subprocess.run(
        [
            make,
            "--no-print-directory",
            "test-share",
            f"SHARE={share}",
            "SHARE_REPORTS=/nonexistent",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )
    assert r.returncode != 0 and "SHARE must be a whole number" in r.stderr, r.stderr


@pytest.mark.parametrize(
    "bad",
    [
        "uv run python scripts/test_shares.py --check .test-shares --shares 4 --summary out.json",
        "uv run python scripts/test_shares.py",
        "uv run python scripts/test_shares.py --check a --shares 4; curl x",
        "uv run python scripts/release_bundle.py --check release",
    ],
)
def test_the_shares_check_is_allowed_in_one_form_only(bad):
    assert not SHARES_CHECK.search(bad)


@pytest.mark.parametrize(
    "bad",
    [
        "curl -s https://example.com/x",
        "uv run python scripts/paper_tables.py",
        "cd paper && tectonic -X compile lacuna.tex",
        "docker run --rm img",
        "docker compose -f rig/compose.yaml up -d",
        "uv run python scripts/rig_run.py --run smoke",
        "make rig-smoke",
        "make rig-smoke-record",
        "make rig-status",
        "make dist-check",
        "make repro-fresh",
        "make release-bundle",
        "make release-manifest",
        "make release-manifest-check",
        "LACUNA_RELEASE_CHECK=1 uv run pytest -q tests/test_release_manifest.py",
        "uv run python scripts/release_bundle.py",
        "uv build --out-dir /tmp/dist",
        "LACUNA_DIST_CHECK=1 uv run pytest -q tests/test_dist.py",
        "make paper",
        "uv sync --group dev",
        "git push origin main",
    ],
)
def test_the_detector_refuses_what_validate_must_not_run(bad):
    assert FORBIDDEN.search(bad) or not ALLOWED.search(bad)


def test_no_test_shells_out_to_tectonic_or_docker():
    hits = []
    for p in sorted((ROOT / "tests").glob("test_*.py")):
        text = p.read_text()
        if p.name == Path(__file__).name or "shutil.which(" in text:
            continue  # a test that probes for the tool is the skip we ask for
        for line in text.splitlines():
            if re.search(r"\b(tectonic|docker)\b", line):
                hits.append(f"{p.name}: {line.strip()}")
    assert not hits, "tests referencing tectonic/docker must skip when absent:\n" + "\n".join(hits)


def test_the_tests_that_build_a_distribution_are_behind_the_dist_check_switch():
    # `make test` collects tests/test_dist.py too. What builds or installs there must
    # skip unless `make dist-check` set the switch.
    text = (ROOT / "tests" / "test_dist.py").read_text()
    assert 'os.environ.get("LACUNA_DIST_CHECK") != "1"' in text
    uses = re.findall(r"(?m)^(@building\n)?def (test_\w+)\((?=[^)]*\b(?:built|venv)\b)", text)
    assert uses and all(mark for mark, _ in uses), uses


def test_the_privacy_gates_one_script_needs_no_installed_package():
    r = subprocess.run(
        ["python3", "-S", "-E", str(ROOT / "scripts" / "hygiene.py"), "--help"],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0 and "--privacy-compressed" in r.stdout, r.stderr
