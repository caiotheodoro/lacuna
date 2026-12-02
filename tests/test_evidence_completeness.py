"""What the records at a holder are complete for, said claim by claim (D216).

`scripts/evidence_completeness.py` reads what `scripts/release_evidence.py status` reads
and says apart what its one yes holds together: whether the runs saw the whole content
(`exact`) or all but the records and their registration (`evidence-only`, with the test
files among them named), whether a clone ran the `dataset` step and what stands in for it
when none did, whether a hosted run is of the same content, and whether a kind has more
than one record. These tests make the order of D202 on a toy repository, as
`tests/test_release_evidence.py` does, and then read this repository at the tip the
order was first walked to. Nothing here clones, starts docker, runs a dataset test or
reads the network.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import evidence_completeness as ec  # noqa: E402
import fresh_clone_repro as fc  # noqa: E402
import release_evidence as ev  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")

MANIFEST, REHEARSAL = "artifacts/release/manifest.json", "artifacts/release/rehearsal.json"
FRESH = "tests/fixtures/repro/fresh_clone_lanes_{}.json"
RIG = "tests/fixtures/repro/rig_smoke_{}.json"
PROFILE = "artifacts/dataset_tests/profile.json"
OBSERVED = "artifacts/release/observations/{}/{}.json"
MAKEFILE = (
    "test: ## all\n\tuv run pytest -q\n\n"
    "dataset: ## build and dry-run\n"
    "\tuv run --group dataset pytest -q tests/test_dataset_shards.py\n"
    "\tuv run --group dataset python scripts/build_dataset.py\n"
    "\tuv run --group dataset python scripts/publish_dataset.py --dry-run\n\n"
    "other:\n\ttrue\n"
)
WORK = {
    "src/a.py": "a = 1\n",
    "uv.lock": "lock\n",
    "rig/compose.yaml": "services: {}\n",
    "scripts/rig_run.py": "run = 1\n",
    "scripts/build_dataset.py": "build = 1\n",
    "docs/REPRODUCE.md": "runs\n",
    "docs/DECISIONS.md": "log\n",
    "tests/test_repro_record.py": "NAMES = ()\n",
    "Makefile": MAKEFILE,
    MANIFEST: "{}\n",
    REHEARSAL: "{}\n",
    PROFILE: "{}\n",
}
MACHINE = {"system": "Linux", "machine": "x86_64"}


def _git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)
    return r.stdout.strip()


def _commit(repo: Path, files: dict[str, str], message: str = "c") -> str:
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


def _dry(would_upload: bool = True) -> dict:
    return {
        "command": "scripts/build_dataset.py && scripts/publish_dataset.py --dry-run, in a "
        "clean worktree of the commit",
        "exit_code": 0,
        "would_upload": would_upload,
        "tests": "TESTS: PASS (2 passed, 0 skipped, all 2 collected, in 1 shares)",
        "validation": [
            "[PASS]  file allowlist",
            ("[PASS]" if would_upload else "[FAIL]") + "  datasets loads every config",
        ],
    }


def _holder(repo: Path, of: str, dry: dict | None = None) -> str:
    rehearsal = {"commit": of} | ({"dry_run": dry} if dry else {})
    files = {MANIFEST: f'{{"commit": "{of}"}}\n', REHEARSAL: json.dumps(rehearsal) + "\n"}
    return _commit(repo, files)


def _fresh(commit: str, dataset: bool = False) -> str:
    steps = ["install", "test"] + (["dataset"] if dataset else [])
    body = {
        "commit": commit,
        "verdict": "reproduced",
        "exit_status": 0,
        "source_worktree_dirty": False,
        "scope": steps,
        "not_requested": [] if dataset else ["dataset"],
        "steps": [{"step": s, "status": "passed"} for s in steps],
        "machine": MACHINE,
        "environment": {"python": "3.15.2"},
    }
    return json.dumps(body) + "\n"


def _rig(commit: str) -> str:
    body = {"commit": commit, "integrity": {"ok": True, "problems": []}, "machine": MACHINE}
    return json.dumps(body | {"agent_exit_codes": {"a": 0}, "source_worktree_dirty": False}) + "\n"


def _profile(repo: Path, commit: str) -> str:
    rel = "scripts/build_dataset.py"
    body = {
        "commit": commit[:7],
        "commit_at_start": commit[:7],
        "inputs": {rel: hashlib.sha256((repo / rel).read_bytes()).hexdigest()},
        "validator": {"failed": []},
        "runs": {"memo": {"ok": True}, "no_memo": None},
        "comparison": None,
        "machine": {"system": "Linux", "arch": "x86_64", "cpus": 8},
        "python": "3.15.2",
    }
    return json.dumps(body) + "\n"


def _records(repo: Path, of: str, dataset: bool = False) -> dict[str, str]:
    return {
        FRESH.format(of[:7]): _fresh(of, dataset),
        RIG.format(of[:7]): _rig(of),
        PROFILE: _profile(repo, of),
        "docs/REPRODUCE.md": f"runs\nof {of[:7]}\n",
        "tests/test_repro_record.py": f'NAMES = ("{of[:7]}",)\n',
    }


def _observed(repo: Path, release: str, run: int, of: str, conclusion: str = "success") -> str:
    body = {"release_commit": release, "holder": of, "sequence": 1, "previous": None}
    body["observed"] = {"run": {"id": run, "commit": of, "conclusion": conclusion}}
    return _commit(repo, {OBSERVED.format(release, run): json.dumps(body) + "\n"})


@pytest.fixture
def repo(tmp_path, monkeypatch):
    for name in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{name}_NAME", "t")
        monkeypatch.setenv(f"GIT_{name}_EMAIL", "t@example.invalid")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)
    path = tmp_path / "toy"
    path.mkdir()
    _git(path, "init", "-q", "-b", "main")
    _commit(path, {"README.md": "first\n"})
    return path


def _order(repo: Path, dataset: bool = False, extra: dict | None = None, dry=True) -> dict:
    c = _commit(repo, WORK, "work")
    h1 = _holder(repo, c)
    e = _commit(repo, _records(repo, h1, dataset) | (extra(h1) if extra else {}), "evidence")
    h2 = _holder(repo, e, _dry() if dry is True else dry)
    return {"repo": repo, "C": c, "H1": h1, "E": e, "H2": h2}


@pytest.fixture
def order(repo):
    return _order(repo)


def _claims(r: dict) -> dict[str, bool]:
    return {name: c["true"] for name, c in r["claims"].items()}


# The claims on the order of D202 ---------------------------------------------------------


def test_the_second_holder_is_held_and_is_not_exact_and_the_report_says_which(order):
    r = ec.report(order["repo"], order["H2"])
    assert r["is_holder"] and r["read_at"] == order["H2"] and r["releases"] == order["E"]
    assert _claims(r) == {
        "held": True,
        "exact": False,
        "clone-dataset-step": False,
        "dataset-dry-run": True,
        "hosted-at-holder": False,
        "repeated": False,
    }
    for kind in ev.RUNNABLE:
        k = r["kinds"][kind]
        assert k["strongest_class"] == "evidence-only", kind
        assert k["attempts_in_strongest_class"] == 1 and k["counting"] == 1
    # Every claim that is not true has the step that makes it so, and no other has one.
    assert set(r["next"]) == {n for n, t in _claims(r).items() if not t}


def test_what_an_evidence_only_run_did_not_see_is_told_apart_as_records_documents_and_code(
    order,
):
    """A test file that registers a record changed after the run and was not run by it."""
    u = ec.report(order["repo"], order["H2"])["kinds"]["repro-fresh"]["unseen"]
    h1 = order["H1"][:7]
    assert u["records"] == sorted([PROFILE, FRESH.format(h1), RIG.format(h1)])
    assert u["documents"] == ["docs/REPRODUCE.md"]
    assert u["code"] == ["tests/test_repro_record.py"]
    assert u["other_paths"] == 0
    said = "\n".join(ec.lines(ec.report(order["repo"], order["H2"])))
    assert "1 file(s) of code (tests/test_repro_record.py)" in said


def test_no_record_in_the_tree_of_the_last_holder_is_of_its_whole_content(order):
    """A record is a file of the commit after the one it names: `exact` is not to be had
    in the tree, at any commit of the order, and the step for it is outside the tree."""
    repo = order["repo"]
    for name in ("C", "H1", "E", "H2"):
        assert not ec.report(repo, order[name])["claims"]["exact"]["true"], name
    assert "Out of the tree" in ec.NEXT["exact"]
    # At the commit of evidence the same records are read and it is no holder.
    at_e = ec.report(repo, order["E"])
    assert not at_e["is_holder"] and at_e["claims"]["held"]["why"] == "not a holder"


def test_before_the_runs_nothing_is_held_and_the_kinds_missing_are_named(order):
    r = ec.report(order["repo"], order["H1"])
    assert r["is_holder"] and not r["claims"]["held"]["true"]
    assert "repro-fresh" in r["claims"]["held"]["why"]
    assert all(k["strongest_class"] is None and k["unseen"] is None for k in r["kinds"].values())
    assert "repro-fresh: no record that holds and passed" in "\n".join(ec.lines(r))


# The dataset step ------------------------------------------------------------------------


def test_a_report_without_the_dataset_step_names_its_commands_and_what_else_ran_each(order):
    d = ec.report(order["repo"], order["H2"])["dataset_step"]
    assert not d["ran_in_a_clone"] and d["reports_with_it"] == []
    assert d["commands"] == ec.recipe(MAKEFILE, "dataset") and len(d["commands"]) == 3
    shards, build, publish = (p["also_run_by"] for p in d["parts"])
    assert len(shards) == 1 and "`test` step of the same report" in shards[0]
    assert len(build) == 1 and "the commit the holder releases" in build[0]
    assert order["E"][:12] in build[0]
    assert len(publish) == 2 and "dataset tests timed" in publish[1]
    # What stands in is not the step: what no record shows is said, in the script's words.
    assert d["not_shown"] == list(ec.DATASET_NOT_SHOWN)
    assert "a worktree of the commit" in d["not_shown"][0]


def test_a_report_that_ran_the_dataset_step_makes_the_claim_true_and_leaves_nothing_unsaid(
    repo,
):
    o = _order(repo, dataset=True)
    r = ec.report(repo, o["H2"])
    assert r["claims"]["clone-dataset-step"]["true"]
    assert r["dataset_step"]["not_shown"] == [] and "clone-dataset-step" not in r["next"]
    assert r["dataset_step"]["reports_with_it"] == [FRESH.format(o["H1"][:7])]
    assert "ran in a clone and passed" in "\n".join(ec.lines(r))


def test_a_dataset_step_that_was_asked_for_and_did_not_pass_is_not_the_claim(repo):
    c = _commit(repo, WORK, "work")
    h1 = _holder(repo, c)
    body = json.loads(_fresh(h1, dataset=True))
    body["steps"][-1]["status"] = "failed"  # the report itself still says `reproduced`
    e = _commit(repo, _records(repo, h1) | {FRESH.format(h1[:7]): json.dumps(body) + "\n"})
    r = ec.report(repo, _holder(repo, e, _dry()))
    assert not r["claims"]["clone-dataset-step"]["true"]


@pytest.mark.parametrize("why", ["no dry run", "a check failed", "of another commit"])
def test_the_rehearsal_stands_in_only_with_a_dry_run_that_would_upload_of_the_commit_released(
    repo, why
):
    o = _order(repo, dry=None if why == "no dry run" else _dry(why != "a check failed"))
    at = o["H2"]
    if why == "of another commit":
        files = {REHEARSAL: json.dumps({"commit": o["C"], "dry_run": _dry()}) + "\n"}
        at = _commit(repo, files)  # still a holder: the two release records alone moved
    r = ec.report(repo, at)
    assert r["is_holder"] and r["claims"]["held"]["true"]
    assert not r["claims"]["dataset-dry-run"]["true"]
    build = r["dataset_step"]["parts"][1]["also_run_by"]
    if why == "of another commit":
        assert len(build) == 1 and build[0].endswith(", another")
    else:
        assert build == []
        assert "nothing on file" in "\n".join(ec.lines(r))


def test_the_recipe_is_read_from_the_makefile_of_the_commit_and_stops_at_the_next_target():
    assert ec.recipe(MAKEFILE, "test") == ["uv run pytest -q"]
    assert ec.recipe(MAKEFILE, "other") == ["true"]
    assert ec.recipe(MAKEFILE, "absent") == []


# Hosted runs, observations, attempts and machines ----------------------------------------


def test_an_observation_on_top_of_the_holder_is_walked_over_and_is_a_hosted_run_of_it(order):
    repo = order["repo"]
    top = _observed(repo, order["E"], 7, order["H2"])
    r = ec.report(repo, top)
    assert r["ref"] == top and r["read_at"] == order["H2"]
    assert r["observation_commits_walked_over"] == [top] and r["is_holder"]
    assert r["claims"]["held"]["true"] and r["claims"]["hosted-at-holder"]["true"]
    assert r["hosted_of_this_content"] == [OBSERVED.format(order["E"], 7)]
    assert "read at the holder" in ec.lines(r)[1]
    # What the records are worth is what it was at the holder under it.
    under = ec.report(repo, order["H2"])
    assert r["kinds"] == under["kinds"] and not under["claims"]["hosted-at-holder"]["true"]


@pytest.mark.parametrize("case", ["failed", "of the first holder"])
def test_a_hosted_run_that_failed_or_is_of_other_content_is_not_one_of_the_holder(order, case):
    repo = order["repo"]
    of = order["H2"] if case == "failed" else order["H1"]
    top = _observed(repo, order["E"], 8, of, "failure" if case == "failed" else "success")
    r = ec.report(repo, top)
    assert len(r["hosted"]) == 1 and not r["claims"]["hosted-at-holder"]["true"]
    assert r["hosted"][0]["class"] == ("exact" if case == "failed" else "evidence-only")


def test_a_second_report_of_the_same_holder_is_a_second_record_of_that_kind_alone(repo):
    def second(h1: str) -> dict[str, str]:
        return {f"tests/fixtures/repro/fresh_clone_again_{h1[:7]}.json": _fresh(h1)}

    o = _order(repo, extra=second)
    r = ec.report(repo, o["H2"])
    assert r["kinds"]["repro-fresh"]["attempts_in_strongest_class"] == 2
    assert not r["claims"]["repeated"]["true"]
    assert r["claims"]["repeated"]["why"].endswith("rig-smoke, dataset-profile")
    # The file name the step for `repeated` gives is one the script reads as a record.
    assert "fresh_clone_<name>_<short>.json" in ec.NEXT["repeated"]
    assert ev.path_class("tests/fixtures/repro/fresh_clone_name_abc1234.json") == "record"


def test_a_record_holds_a_system_and_no_name_of_a_machine(order):
    r = ec.report(order["repo"], order["H2"])
    for kind in ev.RUNNABLE:
        (e,) = r["kinds"][kind]["environments"]
        assert set(e) == {"system", "arch", "python"} and e["arch"] == "x86_64", kind
    assert "not told by the records" in r["machines"]


# The run with the dataset step -----------------------------------------------------------


def _runner(repo: Path, wrote: list, partial: bool = False):
    def run(cmd: list[str], cwd: Path) -> int:
        wrote.append(cmd)
        out = Path(cmd[cmd.index("--report") + 1])
        if partial and "--resume" not in cmd:
            out.with_name(out.name + ".partial").write_text("{}\n")
            return 3
        out.with_name(out.name + ".partial").unlink(missing_ok=True)
        out.write_text(_fresh(_git(repo, "rev-parse", "HEAD"), "--steps" in cmd))
        return 0

    return run


@pytest.fixture
def at_holder(repo):
    return {"repo": repo, "H1": _holder(repo, _commit(repo, WORK, "work"))}


def test_with_dataset_asks_the_clone_for_every_step_it_has(at_holder):
    repo, wrote = at_holder["repo"], []
    assert ev.run(repo, "repro-fresh", runner=_runner(repo, wrote), say=lambda _: None) == 0
    assert "--steps" not in wrote[0]
    args = dict(runner=_runner(repo, wrote), say=lambda _: None)
    assert ev.run(repo, "repro-fresh", again=True, with_dataset=True, **args) == 0
    steps = wrote[1][wrote[1].index("--steps") + 1]
    # Every step the clone has, in its own order: nothing is left under `not_requested`.
    assert [s.name for s in fc.select(steps, None)] == list(fc.NAMES)
    assert "dataset" in fc.NAMES and "dataset" not in fc.DEFAULT
    first, second = json.loads(ev.ledger_path(repo).read_text())["kinds"]["repro-fresh"]["attempts"]
    assert first["with_dataset"] is False and second["with_dataset"] is True


def test_with_dataset_is_refused_for_a_kind_that_is_not_the_clone(at_holder):
    repo, said, wrote = at_holder["repo"], [], []
    args = dict(runner=_runner(repo, wrote), say=said.append, with_dataset=True)
    assert ev.run(repo, "rig-smoke", **args) == 2
    assert wrote == [] and "repro-fresh alone" in said[-1]
    assert not ev.ledger_path(repo).exists()


@pytest.mark.parametrize("started_with", [True, False])
def test_a_run_taken_up_keeps_the_steps_it_was_started_with(at_holder, started_with):
    repo, wrote, said = at_holder["repo"], [], []
    stopped = _runner(repo, wrote, partial=True)
    args = dict(runner=stopped, say=said.append)
    assert ev.run(repo, "repro-fresh", with_dataset=started_with, **args) == 3
    assert ev.run(repo, "repro-fresh", with_dataset=not started_with, **args) == 0
    assert ("--steps" in wrote[0]) == ("--steps" in wrote[1]) == started_with
    assert "--resume" in wrote[1]
    assert any("is taken up so" in line for line in said)


def test_a_dry_run_prints_the_steps_and_leaves_no_note(at_holder):
    repo, said = at_holder["repo"], []
    assert ev.run(repo, "repro-fresh", dry_run=True, with_dataset=True, say=said.append) == 0
    assert f"--steps {','.join(fc.NAMES)}" in said[-1]
    assert not ev.ledger_path(repo).exists()


# This repository -------------------------------------------------------------------------


def test_every_command_of_this_trees_dataset_target_is_one_the_script_knows():
    """A command added to `make dataset` that nothing here speaks of would be listed as
    run by `nothing on file` without a word in DATASET_NOT_SHOWN on it."""
    commands = ec.recipe((ROOT / "Makefile").read_text(), "dataset")
    known = ("tests/test_dataset_shards.py", "build_dataset.py", "publish_dataset.py")
    assert len(commands) == 3
    for command, token in zip(commands, known, strict=True):
        assert token in command and "--group dataset" in command
    # `make test` is the whole of tests/, and the sharding tests need no dataset package.
    assert ec.recipe((ROOT / "Makefile").read_text(), "test")[0] == "uv run pytest -q"
    assert "importorskip" not in (ROOT / "tests" / "test_dataset_shards.py").read_text()


def test_the_steps_named_for_the_integration_are_commands_of_this_tree():
    make = (ROOT / "Makefile").read_text()
    assert set(ec.NEXT) == set(ec.CLAIMS)
    for target in ("release-evidence-plan", "release-evidence-run", "post-holder-record"):
        assert f"\n{target}:" in make and target in " ".join(ec.NEXT.values())
    assert "RELEASE_EVIDENCE_ARGS=--with-dataset" in ec.NEXT["clone-dataset-step"]
    assert "run $(KIND) $(RELEASE_EVIDENCE_ARGS)" in make
    assert '"--with-dataset"' in (ROOT / "scripts" / "release_evidence.py").read_text()
    source = (ROOT / "scripts" / "fresh_clone_repro.py").read_text()
    for flag in ("--ref", "--lanes", "--report", "--steps"):
        assert f'"{flag}"' in source
    assert "--no-dry-run" in (ROOT / "scripts" / "release_rehearsal.py").read_text()
    for target in ("evidence-completeness", "evidence-completeness-doc"):
        assert f"\n{target}:" in make
    assert ec.DECISION in (ROOT / "docs" / "DECISIONS.md").read_text()


def _doc_ref() -> str:
    if ev._try(ROOT, "rev-parse", "--is-shallow-repository") != "false\n":
        pytest.skip("no git history here: a record's commit cannot be compared")
    if ev.resolve(ROOT, ec.DOC_REF) is None:
        pytest.skip("the tip of the first walk of the order is not in this clone")
    return ec.DOC_REF


def test_the_tip_of_the_first_walk_is_held_evidence_only_once_and_without_the_dataset_step():
    """What the independent reading of that tip said of it, from the records."""
    r = ec.report(ROOT, _doc_ref())
    assert r["is_holder"] and r["read_at"] != r["ref"]
    assert len(r["observation_commits_walked_over"]) == 1
    assert _claims(r) == {
        "held": True,
        "exact": False,
        "clone-dataset-step": False,
        "dataset-dry-run": True,
        "hosted-at-holder": True,
        "repeated": False,
    }
    for kind in ev.RUNNABLE:
        k = r["kinds"][kind]
        assert k["strongest_class"] == "evidence-only", kind
        assert k["attempts_in_strongest_class"] == 1, kind
        assert k["unseen"]["code"] == ["tests/test_repro_record.py", "tests/test_repro_runs.py"]
    (scope,) = r["kinds"]["repro-fresh"]["reports"].values()
    assert scope["not_requested"] == ["dataset"] and not scope["dataset_passed"]
    assert scope["headline_outcome"] == "envelope"
    assert r["rehearsal_dry_run"]["loads_with_datasets"]
    assert r["rehearsal_dry_run"]["checks_passed"] == r["rehearsal_dry_run"]["checks"]
    # No record there holds a name of a machine.
    for kind in ev.RUNNABLE:
        for body in ev.records_at(ROOT, r["read_at"], kind).values():
            assert not {"node", "hostname", "host"} & set(body.get("machine") or {}), kind


def test_the_block_of_the_document_is_what_the_script_writes_for_that_tip():
    ref = _doc_ref()
    text = ec.DOC.read_text()
    assert ec.doc_block(text) == ec.block(ec.report(ROOT, ref))
    assert ref[:12] in text and ec.DECISION in text
    for claim in ec.CLAIMS:
        assert f"`{claim}`" in text, claim
    for what in ec.DATASET_NOT_SHOWN:
        assert what in ec.doc_block(text)


def test_the_command_exits_on_what_is_asked_for(capsys):
    ref = _doc_ref()
    assert ec.main(["--ref", ref]) == 0
    assert ec.main(["--ref", ref, "--require", "held,hosted-at-holder,dataset-dry-run"]) == 0
    assert ec.main(["--ref", ref, "--require", "held,clone-dataset-step"]) == 1
    assert "asked for and not true: clone-dataset-step" in capsys.readouterr().out
    assert ec.main(["--ref", ref, "--require", "complete"]) == 2
    assert ec.main(["--ref", "no-such-ref"]) == 2
    assert ec.main(["--ref", ref, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["schema"] == ec.SCHEMA
