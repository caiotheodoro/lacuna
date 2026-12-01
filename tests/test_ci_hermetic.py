"""`make validate` is the CI gate, so it must run on a bare runner.

The workflow installs once and then validates. Nothing `validate` runs may need
the network, a key, `tectonic` (the paper build) or `docker`; a test that wants
one must skip when it is absent, not fail. The first is checked on the commands
`make -n validate` expands to (sub-makes included), the second by reading the tests.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "validate.yml"

# What the gate may run: its three sub-targets and the tools they call, nothing else.
ALLOWED = re.compile(r"^(\S*/)?make (lint|test|privacy-gate)$|^uv run (ruff|pytest)\b|^files=")
# Anything that reaches off the machine, builds the paper, runs a script or needs a key.
FORBIDDEN = re.compile(
    r"\b(curl|wget|ssh|scp|rsync|docker|podman|tectonic|latexmk|huggingface-cli|npm|pip|brew|apt)\b"
    r"|https?://|\bgit (push|pull|fetch|clone|remote)\b|\buv (sync|pip|add|publish|build)\b"
    r"|--group|API_KEY|_TOKEN|\bscripts/|\bpython3?\b|LACUNA_DIST_CHECK|LACUNA_RELEASE_CHECK"
    r"|\bmake (paper|dataset|sim|sim-smoke|repro-headline|repro-fresh|card|paper-check|rig-smoke"
    r"|dist-check)\b"
    r"|\bmake release-(bundle|manifest|manifest-check)\b"
)


def _expanded_validate() -> list[str]:
    """The commands `make validate` would run, sub-makes expanded (`make -n` runs those)."""
    make = shutil.which("make")
    if make is None:
        pytest.skip("no make on this machine")
    r = subprocess.run(
        [make, "-n", "--no-print-directory", "validate"],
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
    assert runs == ["make install", "make validate"], runs


def test_the_checkout_has_the_history_and_the_tags_and_the_limit_is_not_the_gate():
    """What the gate reads from git must be in the checkout CI makes (D169).

    The dataset validator's freeze check reads the commit that last touched each
    registration and the `prereg-*` tags; `actions/checkout`'s default is one commit and no
    tag, where that check fails and the mutation tests with it. The time limit is held
    above what the gate was measured to take on the runner, so a healthy run is not
    cancelled as the run of `61f205b` was; the pinned kernel is the one the regenerated
    records were made on.
    """
    text = WORKFLOW.read_text()
    checkout = re.search(r"(?m)^(\s*)- uses: actions/checkout@\S+\n((?:\1  \s*\S.*\n)+)", text)
    assert checkout, "the checkout step has no `with:`, so it is one commit deep"
    opts = dict(re.findall(r"(?m)^\s*([a-z-]+):\s*(\S+)\s*$", checkout.group(2)))
    assert opts.get("fetch-depth") == "0", opts
    assert opts.get("fetch-tags") == "true", opts
    limits = [int(n) for n in re.findall(r"(?m)^\s*timeout-minutes:\s*(\d+)\s*$", text)]
    assert len(limits) == 1 and 45 <= limits[0] <= 120, limits
    assert re.findall(r"(?m)^\s*OPENBLAS_CORETYPE:\s*(\S+)\s*$", text) == ["Haswell"]
    # Nothing in the workflow may narrow the gate or let a failure through.
    for word in ("continue-on-error", "pytest", " -k ", "--deselect", "--ignore", "|| true"):
        assert word not in text, word


def test_validate_target_stays_offline():
    commands = _expanded_validate()
    joined = "\n".join(commands)
    # lint (check, format), test, privacy-gate: three sub-makes and four commands.
    assert "uv run ruff check" in joined and "uv run ruff format --check" in joined, joined
    assert "uv run pytest -q" in joined and "privacy-gate" in joined, joined
    for c in commands:
        assert ALLOWED.search(c), f"validate runs something not reviewed here: {c}"
        # The privacy gate names token prefixes in its grep pattern; those are patterns, not uses.
        probe = c.split("xargs grep", 1)[0] if c.startswith("files=") else c
        assert not FORBIDDEN.search(probe), f"validate would reach out, build or run a script: {c}"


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
