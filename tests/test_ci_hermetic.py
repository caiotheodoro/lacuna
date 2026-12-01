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
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "validate.yml"

CHECKOUT = "actions/checkout@"
# The hosted run of the tree before D163's gate took 16 minutes for the tests alone, and
# the run with the gate was cancelled at 20 (D169): a limit under this is known not to fit.
LEAST_MINUTES = 40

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


def _job() -> dict:
    return yaml.safe_load(WORKFLOW.read_text())["jobs"]["validate"]


def checkout_problems(job: dict) -> list[str]:
    """Why a job's checkout or limit cannot carry `make validate`; empty if it can.

    The dataset validator, which the mutation tests of the gate run on a clean build
    (D163), reads each pre-registration's last commit and its tag from git. A checkout of
    one commit (`actions/checkout`'s default, `fetch-depth: 1`) has neither, and the gate
    fails there. Nothing absent is read as fine: no `with`, no depth and no limit are each
    a problem.
    """
    out = []
    steps = [s for s in job.get("steps", []) if str(s.get("uses", "")).startswith(CHECKOUT)]
    if len(steps) != 1:
        out.append(f"{len(steps)} checkout steps, not one")
    for s in steps:
        w = s.get("with") or {}
        if w.get("fetch-depth") != 0:
            out.append(f"fetch-depth is {w.get('fetch-depth')!r}, not 0: no history to read")
        if w.get("fetch-tags") is False:
            out.append("fetch-tags is false: no tag to hold a registration to")
        if any(k in w for k in ("sparse-checkout", "filter", "ref", "path")):
            out.append(f"the checkout is narrowed or moved: {sorted(w)}")
    limit = job.get("timeout-minutes")
    if not isinstance(limit, int) or isinstance(limit, bool):
        out.append(f"timeout-minutes is {limit!r}: the job needs a stated limit")
    elif limit < LEAST_MINUTES:
        out.append(f"timeout-minutes {limit} is under {LEAST_MINUTES}: the tests ran past 20")
    elif limit > 360:
        out.append(f"timeout-minutes {limit} is past what a hosted runner allows a job")
    return out


def test_the_checkout_has_the_history_and_tags_the_gate_reads_and_a_limit_it_fits():
    job = _job()
    assert checkout_problems(job) == []
    # One job, started by one name: nothing here splits the tests or leaves a share out.
    assert set(yaml.safe_load(WORKFLOW.read_text())["jobs"]) == {"validate"}
    assert not any(k in job for k in ("strategy", "continue-on-error", "if"))
    assert not any("continue-on-error" in s or "if" in s for s in job["steps"])
    # Nothing in the workflow narrows the gate, lets a failure through or picks the
    # arithmetic: a figure that differs between kernels is held by its own test, between
    # ends that do not, and not by choosing the kernel the record was made on (D169).
    text = WORKFLOW.read_text()
    for word in ("pytest", " -k ", "--deselect", "--ignore", "|| true", "OPENBLAS_CORETYPE"):
        assert word not in text, word


def _spoiled(change) -> dict:
    job = _job()
    change(job, next(s for s in job["steps"] if str(s.get("uses", "")).startswith(CHECKOUT)))
    return job


@pytest.mark.parametrize(
    "change",
    [
        lambda job, step: step.pop("with"),
        lambda job, step: step["with"].pop("fetch-depth"),
        lambda job, step: step["with"].update({"fetch-depth": 1}),
        lambda job, step: step["with"].update({"fetch-depth": 50}),
        lambda job, step: step["with"].update({"fetch-depth": "0"}),
        lambda job, step: step["with"].update({"fetch-tags": False}),
        lambda job, step: step["with"].update({"filter": "blob:none"}),
        lambda job, step: job["steps"].remove(step),
        lambda job, step: job.pop("timeout-minutes"),
        lambda job, step: job.update({"timeout-minutes": 20}),
        lambda job, step: job.update({"timeout-minutes": 100000}),
    ],
    ids=[
        "no-with",
        "no-depth",
        "depth-1",
        "depth-50",
        "depth-a-string",
        "no-tags",
        "partial-clone",
        "no-checkout",
        "no-limit",
        "the-old-limit",
        "no-real-limit",
    ],
)
def test_a_checkout_or_a_limit_that_cannot_carry_the_gate_is_refused(change):
    assert checkout_problems(_spoiled(change))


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
