"""What a run of the rig reads at a commit, by the byte, and what stops one (D239).

`scripts/rig_run_envelope.py` reads git, the records on file and, for its gate, the
files on disk and a docker that is here a function. The cases are made on a toy
repository whose records carry the hashes `lacuna.rig.manifest` gives the files on
disk, as the driver takes them; the script makes them again from git. Then this
repository's own tree is read. Nothing here starts docker, builds an image or runs the
rig, and no test says the rig was run.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from lacuna.rig.manifest import config_hashes, sha256_file, tree_hash

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import release_evidence as ev  # noqa: E402
import rig_inputs_equal as rie  # noqa: E402
import rig_run_envelope as env  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")

MANIFEST, REHEARSAL = "artifacts/release/manifest.json", "artifacts/release/rehearsal.json"
RIG = "tests/fixtures/repro/rig_smoke_{}.json"
BUILT, OTEL = "sha256:" + "b" * 64, "sha256:" + "c" * 64
IGNORE = (ROOT / ".dockerignore").read_text()
MAKE = (
    "export COPYFILE_DISABLE := 1\n"
    "RIG_RECORD_LOG ?= log\n"
    "rig-smoke: ## help\n\tuv run python scripts/rig_run.py --run smoke --sessions 4 --pace 0.5\n\n"
    "rig-smoke-record: ## help\n\ttime make rig-smoke\n"
)
WORK = {
    "src/a.py": "a = 1\n",
    "src/pkg/b.py": "b = 1\n",
    "src/pkg/stale.pyc": "byte code, committed by mistake\n",
    "uv.lock": "lock\n",
    "rig/Dockerfile": "FROM python@sha256:" + "d" * 64 + "\n"
    "COPY rig/requirements.txt /tmp/requirements.txt\nCOPY src /app/src\n",
    "rig/requirements.txt": "pkg==1\n",
    "rig/compose.yaml": f"x: &o\n  image: otel/col@{OTEL}\n",
    "rig/config/gw.yaml": "gw: 1\n",
    "rig/map.toml": "not read\n",
    "scripts/rig_run.py": "run = 1\n",
    ".dockerignore": IGNORE,
    ".gitignore": "*.egg-info/\n__pycache__/\n._*\n",
    "Makefile": MAKE,
    "pyproject.toml": "[project]\n",
    "docs/REPRODUCE.md": "runs\n",
    MANIFEST: "{}\n",
    REHEARSAL: "{}\n",
}


def _git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)
    return r.stdout.strip()


def _commit(repo: Path, files: dict[str, str]) -> str:
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "c")
    return _git(repo, "rev-parse", "HEAD")


def _holder(repo: Path, of: str) -> str:
    return _commit(repo, {MANIFEST: f'{{"commit": "{of}"}}\n', REHEARSAL: f'{{"of": "{of}"}}\n'})


def _as_the_driver_hashes(repo: Path) -> dict:
    """The four hashes as scripts/rig_run.py takes them, from the files on disk."""
    rig, skip = repo / "rig", {"__pycache__", ".DS_Store"}
    source = [
        f
        for f in (repo / "src").rglob("*")
        if f.is_file() and f.suffix != ".pyc" and not skip & set(f.parts)
    ]
    configs = [rig / "compose.yaml", rig / "Dockerfile", rig / "requirements.txt"]
    return {
        "source_sha256": tree_hash(repo, source),
        "driver_sha256": sha256_file(repo / "scripts" / "rig_run.py"),
        "lock_sha256": sha256_file(repo / "uv.lock"),
        "configs": config_hashes(rig, [*configs, *rig.glob("config/*")]),
    }


def _record(repo: Path, commit: str) -> str:
    body = {
        "commit": commit,
        "source_worktree_dirty": False,
        "docker_server": "29.0.0",
        "integrity": {"ok": True, "problems": []},
        "agent_exit_codes": {"agent-a": 0},
        "images": {"kernel": BUILT, "mcp-a": BUILT, "backend": OTEL},
        "params": {"sessions": 4, "pace": 0.5},
        **_as_the_driver_hashes(repo),
    }
    return json.dumps(body) + "\n"


@pytest.fixture
def released(tmp_path, monkeypatch):
    """C, its holder H1, the commit E of a rig record of H1, and E's holder H2."""
    for name in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{name}_NAME", "t")
        monkeypatch.setenv(f"GIT_{name}_EMAIL", "t@example.invalid")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    h1 = _holder(repo, _commit(repo, WORK))
    e = _commit(repo, {RIG.format(h1[:7]): _record(repo, h1), "docs/REPRODUCE.md": "runs\nrig\n"})
    return {"repo": repo, "H1": h1, "H2": _holder(repo, e)}


def _later(repo: Path, files: dict[str, str]) -> dict:
    _holder(repo, _commit(repo, files))
    report = env.status(repo)
    (row,) = report["records"]
    return {"claims": report["claims"], "row": row, "e": report["envelope"]}


def _docker(calls: list, images: tuple[str, ...] = (f"otel/col@{OTEL}",), up: str = ""):
    def docker(*args: str) -> tuple[int, str]:
        calls.append(args)
        if args[0] == "version":
            return 0, "29.0.0"
        if args[0] == "ps":
            return 0, up
        return (0, "sha256:" + "e" * 64) if args[-1] in images else (1, "")

    return docker


# .dockerignore, as the builder reads it ---------------------------------------------------


@pytest.mark.parametrize(
    ("path", "seen"),
    [
        ("src/lacuna/rig/kernel.py", True),
        ("rig/requirements.txt", True),
        ("rig/Dockerfile", False),
        ("rig/config/gw.yaml", False),
        ("README.md", False),
        ("scripts/rig_run.py", False),
        ("src/lacuna/__pycache__/x.cpython-312.pyc", False),
        ("src/lacuna/__pycache__/note.txt", False),
        ("src/x.pyc", False),
        ("src/lacuna/.DS_Store", False),
        ("src/lacuna/._kernel.py", False),
        ("src/._x", False),
        ("src/lacuna.egg-info/PKG-INFO", True),
    ],
)
def test_this_trees_dockerignore_lets_the_build_see_src_and_one_file_of_rig(path, seen):
    assert env.in_context(path, env.ignore_rules(IGNORE)) is seen


def test_the_last_pattern_that_matches_decides_and_a_folder_above_counts():
    rules = env.ignore_rules("# words\n\n*\n!src\nsrc/secret\n!src/secret/kept.txt\n/docs/\n")
    assert [line for _, _, line in rules] == [
        "*",
        "!src",
        "src/secret",
        "!src/secret/kept.txt",
        "/docs/",
    ]
    assert env.in_context("src/a.py", rules) and not env.in_context("src/secret/x", rules)
    assert env.in_context("src/secret/kept.txt", rules) and not env.in_context("docs/a.md", rules)
    assert env.in_context("anything", []) and not env.in_context("a/b", env.ignore_rules("a"))
    star = env.ignore_rules("src/*.py\n**/tmp?")
    assert not env.in_context("src/a.py", star) and env.in_context("src/pkg/a.py", star)
    assert not env.in_context("x/y/tmp1/f", star) and not env.in_context("tmp1", star)


def test_what_the_matcher_does_not_read_is_refused_not_guessed():
    for text in ("src/[ab].py\n", "!src\\x\n"):
        with pytest.raises(env.EnvelopeError, match="not read"):
            env.ignore_rules(text)
    for line in ("COPY --chown=1 src /app", "COPY a b /app", "COPY src/*.py /app"):
        with pytest.raises(env.EnvelopeError, match="is not `COPY one-path dest`"):
            env.copy_sources(f"FROM x\n{line}\n")
    assert env.copy_sources((ROOT / "rig" / "Dockerfile").read_text()) == [
        "rig/requirements.txt",
        "src",
    ]


def test_a_symbolic_link_among_the_copied_files_is_refused(released):
    repo = released["repo"]
    os.symlink("a.py", repo / "src" / "link.py")
    at = _commit(repo, {})
    with pytest.raises(env.EnvelopeError, match="symbolic link"):
        env.envelope(repo, at)


# The envelope and the claims, on a toy repository -----------------------------------------


def test_a_record_of_this_release_has_its_commits_hashes_and_every_claim(released):
    repo = released["repo"]
    report = env.status(repo)
    assert report["ran_the_rig"] is False and all(report["claims"].values())
    e, (row,) = report["envelope"], report["records"]
    # Made from git, equal to what the driver's own functions give the files on disk.
    assert e["manifest"] == _as_the_driver_hashes(repo)
    assert row["of_its_commit"] and row["differs_from_its_commit"] == []
    # The committed byte code is in neither list: .dockerignore and the driver both skip it.
    assert e["copied_files"] == 3 and e["copy_is_hashed"]
    assert e["copy_sources"] == ["rig/requirements.txt", "src"]
    assert e["make_globals"] == ["export COPYFILE_DISABLE := 1"]
    assert "not said" in "\n".join(env.status_lines(report))
    assert ev.dirty(repo) == []


def test_a_record_made_with_a_file_gitignore_hides_under_src_is_not_of_its_commit(released):
    """`source_worktree_dirty` is `git status`, which is silent on such a file; the
    driver hashes it and the image copies it."""
    repo = released["repo"]
    hidden = repo / "src" / "lacuna.egg-info" / "PKG-INFO"
    hidden.parent.mkdir()
    hidden.write_text("built\n")
    assert ev.dirty(repo) == []  # git status shows nothing
    c = _commit(repo, {"docs/REPRODUCE.md": "more work\n"})
    h = _holder(repo, c)
    _holder(repo, _commit(repo, {RIG.format(h[:7]): _record(repo, h)}))
    report = env.status(repo)
    new = next(r for r in report["records"] if r["record"] == RIG.format(h[:7]))
    assert new["word"] == "evidence-only" and new["counts"]  # D202's word takes it
    assert new["of_its_commit"] is False and new["differs_from_its_commit"] == ["source_sha256"]
    assert report["read"] == new["record"] and not report["claims"]["record-of-its-commit"]
    assert not report["claims"]["run-inputs-equal"]
    assert "NOT its commit's: source_sha256" in "\n".join(env.status_lines(report))


def test_dockerignore_can_move_and_the_files_copied_stay(released):
    """D229 answers `moved` and its claim says no; the set the image takes is the same."""
    repo = released["repo"]
    got = _later(repo, {".dockerignore": IGNORE + "# a comment\n**/*.orig\n"})
    assert got["row"]["word"] == "inputs-equal"
    assert not rie.status(repo)["claims"]["unhashed-equal"]
    assert got["row"]["same"] == {
        "copied_digest": True,
        "recipes_digest": True,
        "pyproject_sha256": True,
        "dockerignore_sha256": False,
    }
    assert got["claims"]["copied-equal"] and got["claims"]["run-inputs-equal"]
    assert not got["claims"]["run-at-this-holder"]


def test_dockerignore_can_let_in_a_file_the_manifest_does_not_hash(released):
    """No hashed path moves, the word holds, and the image is another image."""
    repo = released["repo"]
    got = _later(repo, {".dockerignore": IGNORE.replace("**/*.pyc\n", "")})
    assert got["row"]["word"] == "inputs-equal" and got["row"]["hashed_moved"] == []
    assert got["e"]["copied_not_hashed"] == ["src/pkg/stale.pyc"] and got["e"]["copied_files"] == 4
    claims = got["claims"]
    assert not claims["copy-is-hashed"] and not claims["copied-equal"]
    assert not claims["run-inputs-equal"] and claims["record-of-its-commit"]
    assert "NOT the files the manifest hashes" in "\n".join(env.status_lines(env.status(repo)))


def test_a_mode_is_part_of_what_is_copied_and_of_no_hash_in_the_manifest(released):
    repo, before = released["repo"], env.envelope(released["repo"], released["H2"])
    (repo / "src" / "a.py").chmod(0o755)
    after = env.envelope(repo, _commit(repo, {}))
    assert after["manifest"] == before["manifest"]
    assert after["copied_executable"] == ["src/a.py"] and before["copied_executable"] == []
    assert after["copied_digest"] != before["copied_digest"]
    assert after["fingerprint"] != before["fingerprint"]


def test_a_line_every_recipe_runs_under_is_compared_though_no_recipe_moved(released):
    repo = released["repo"]
    got = _later(repo, {"Makefile": "export DOCKER_BUILDKIT := 0\n" + MAKE})
    assert rie.status(repo)["claims"]["unhashed-equal"]  # the two recipes are the same
    assert not got["claims"]["recipes-equal"] and not got["claims"]["run-inputs-equal"]
    assert got["e"]["make_globals"][0] == "export DOCKER_BUILDKIT := 0"
    # A target of something else, and its variable, change nothing.
    again = _later(
        repo, {"Makefile": "export DOCKER_BUILDKIT := 0\n" + MAKE + "\nX ?= 1\nother:\n\ttrue\n"}
    )
    assert again["e"]["recipes_digest"] == got["e"]["recipes_digest"]


def test_the_project_file_is_part_of_the_fingerprint(released):
    got = _later(released["repo"], {"pyproject.toml": "[project]\nname = 'x'\n"})
    assert got["claims"]["copied-equal"] and got["claims"]["recipes-equal"]
    assert not got["row"]["same"]["pyproject_sha256"] and not got["claims"]["run-inputs-equal"]


def test_no_claim_about_inputs_makes_a_run_at_this_holder(released):
    got = _later(released["repo"], {"README.md": "words no run reads\n"})
    assert got["row"]["word"] == "inputs-equal"
    claims = got["claims"]
    assert all(v for k, v in claims.items() if k != "run-at-this-holder")
    assert claims["run-at-this-holder"] is False


# The gate ---------------------------------------------------------------------------------


@pytest.fixture
def clean(released, tmp_path):
    """The toy repository at a commit with no record of it on file, and a GNU time."""
    repo = released["repo"]
    _commit(repo, {"docs/REPRODUCE.md": "work after the release\n"})
    timer = tmp_path / "time"
    timer.write_text("#!/bin/sh\n")
    timer.chmod(0o755)
    return {"repo": repo, "time": timer}


def test_the_gate_lets_a_clean_checkout_through_and_starts_nothing(clean):
    repo, calls = clean["repo"], []
    body = env.gate(repo, _docker(calls), clean["time"])
    assert body["go"] and body["refusals"] == [] and body["ran_the_rig"] is False
    assert "NOT a record of a run" in body["about"]
    assert calls and all(any(c[: len(ok)] == ok for ok in rie.READ_ONLY) for c in calls)
    never = {"build", "pull", "run", "up", "compose", "create", "start", "exec", "rm", "rmi"}
    assert not never & {word for c in calls for word in c}
    assert ev.dirty(repo) == []  # and it wrote nothing
    assert "HEAD is not a holder" in body["notes"][-1]
    text = "\n".join(env.gate_lines(body))
    assert "It does not mean the run would pass" in text and "REFUSED" not in text


def test_the_gate_refuses_a_file_under_src_that_git_status_does_not_show(clean):
    repo = clean["repo"]
    hidden = repo / "src" / "lacuna.egg-info" / "PKG-INFO"
    hidden.parent.mkdir()
    hidden.write_text("built\n")
    assert ev.run_problems(repo, "rig-smoke") == []  # what stood before the run until now
    body = env.gate(repo, _docker([]), clean["time"])
    (why,) = body["refusals"]
    assert "src/lacuna.egg-info/PKG-INFO" in why and "would be copied into the image" in why
    # Byte code and what macOS leaves are on disk in any used checkout and are not copied.
    shutil.rmtree(hidden.parent)
    (repo / "src" / "__pycache__").mkdir()
    (repo / "src" / "__pycache__" / "a.cpython-312.pyc").write_text("x")
    (repo / "src" / "._a.py").write_text("x")
    assert env.gate(repo, _docker([]), clean["time"])["go"]


def test_the_gate_refuses_each_other_thing_that_stops_a_run(clean):
    repo, timer = clean["repo"], clean["time"]

    def why(**kw) -> str:
        body = env.gate(repo, kw.get("docker", _docker([])), kw.get("time", timer))
        assert not body["go"] and "no go" in env.gate_lines(body)[-1]
        return " | ".join(body["refusals"])

    assert "docker does not answer" in why(docker=lambda *a: (127, ""))
    assert "2 containers of the compose project" in why(docker=_docker([], up="a\nb"))
    assert "GNU time" in why(time=repo / "no-such-time")
    (repo / "src" / "a.py").chmod(0o755)
    assert "another mode on disk" in why()
    (repo / "src" / "a.py").chmod(0o644)
    (repo / ".dockerignore").write_text(IGNORE + "# edited\n")
    assert "the working copy has 1 changes (.dockerignore)" in why()
    _git(repo, "checkout", "--", ".dockerignore")
    short = _git(repo, "rev-parse", "--short=7", "HEAD")
    (repo / RIG.format(short)).write_text("{}\n")
    assert "is on file: a record is not written over" in why()
    (repo / RIG.format(short)).unlink()
    (repo / "src" / "pkg" / "b.py").unlink()
    assert "files the commit copies are not on disk" in why()
    _git(repo, "checkout", "--", "src/pkg/b.py")
    # An absent pinned image is a note: the run pulls it by digest.
    body = env.gate(repo, _docker([], images=()), timer)
    assert body["go"] and "1 pinned images are not on this machine" in body["notes"][0]


def test_the_gate_refuses_a_commit_whose_image_takes_what_the_manifest_does_not_hash(clean):
    repo = clean["repo"]
    _commit(repo, {".dockerignore": IGNORE.replace("**/*.pyc\n", "")})
    (why,) = env.gate(repo, _docker([]), clean["time"])["refusals"]
    assert "copies files the manifest does not hash" in why and "src/pkg/stale.pyc" in why


# The order --------------------------------------------------------------------------------


def test_the_steps_begin_with_the_gate_and_end_with_the_claim_only_a_run_makes_true():
    make = (ROOT / "Makefile").read_text()
    commands = [c for c, _ in env.STEPS]
    assert commands[0] == "make rig-run-gate"
    assert commands[-1].endswith('"--require record-of-its-commit,run-at-this-holder"')
    order = [
        "rig-run-gate",
        "release-evidence-run KIND=rig-smoke",
        "release-evidence-collect RELEASE_EVIDENCE_ARGS=--require-run=rig-smoke",
        "(by hand)",
        "rig-inputs-equal-doc rig-run-envelope-doc",
        "release-evidence-commit",
        "release-holder",
        "rig-run-envelope ",
    ]
    assert len(commands) == len(order)
    for command, want in zip(commands, order, strict=True):
        assert command.removeprefix("make ").startswith(want)
        if command.startswith("make "):
            for word in command.split()[1:]:
                if "=" not in word and not word.startswith(("-", '"')) and "," not in word:
                    assert rie.recipe(make, word) is not None, word


def test_the_steps_say_where_head_stands_and_run_nothing(released):
    repo = released["repo"]
    body = env.steps(repo)
    assert body["ran_the_rig"] is False and body["is_holder"] and body["run_at_this_holder"]
    assert "nothing below is owed" in env.steps_lines(body)[0]
    _holder(repo, _commit(repo, {"README.md": "words no run reads\n"}))
    lines = env.steps_lines(env.steps(repo))
    assert "a record of this release is NOT on file" in lines[0]
    assert "no page says the rig was run at this release" in lines[-1]
    assert ev.dirty(repo) == []


# This repository's tree -------------------------------------------------------------------

RECORDS = rie.working_records(ROOT)


def test_the_image_of_this_tree_copies_exactly_what_the_manifest_hashes():
    """On disk, with the driver's own listing: no git needed."""
    import repro_record

    rules = env.ignore_rules(IGNORE)
    sources = env.copy_sources((ROOT / "rig" / "Dockerfile").read_text())
    tracked = _git(ROOT, "ls-files", "--", *sources).splitlines()
    copied = {p for p in tracked if env.in_context(p, rules)}
    hashed = {p for p in tracked if env.hashed_rule(p)} | {"rig/requirements.txt"}
    assert copied == hashed and len(copied) > 1
    # And the rule here is the driver's: over the tracked files it gives the hash
    # `make rig-status` takes from disk, when nothing else sits under src.
    listed = {
        f.relative_to(ROOT).as_posix()
        for f in (ROOT / "src").rglob("*")
        if f.is_file() and env.hashed_rule(f.relative_to(ROOT).as_posix())
    }
    if listed == hashed - {"rig/requirements.txt"}:
        digests = {p: sha256_file(ROOT / p) for p in listed}
        assert env._tree_hash(digests) == repro_record.rig_tree()["source_sha256"]


@pytest.mark.parametrize("name", sorted(RECORDS))
def test_each_rig_record_on_file_has_the_four_hashes_of_the_commit_it_names(name):
    """Not taken from `source_worktree_dirty`: made again from the commit's blobs."""
    body = RECORDS[name]
    commit = ev.resolve(ROOT, body["commit"])
    if commit is None:
        pytest.skip(f"{body['commit'][:7]} is not in this clone")
    then = env.envelope(ROOT, commit)
    assert {k: body[k] for k in env.MANIFEST_KEYS} == then["manifest"]
    assert then["copy_is_hashed"] and then["copied_executable"] == []


def test_the_status_of_head_agrees_with_d229s_and_claims_a_run_only_if_it_does():
    report, base = env.status(ROOT), rie.status(ROOT)
    assert report["ref"] == base["ref"] and report["read"] == base["read"]
    assert report["claims"]["run-at-this-holder"] == base["claims"]["run-at-this-holder"]
    assert report["claims"]["copy-is-hashed"] and report["ran_the_rig"] is False
    if base["read"]:
        assert report["claims"]["record-of-its-commit"]
    if report["claims"]["run-inputs-equal"]:
        assert base["claims"]["record-holds"]


def test_the_two_pages_of_the_rig_records_can_go_into_a_commit_of_records(tmp_path):
    """A new rig record changes docs/RIG-INPUTS-EQUAL.md, which a test holds to its
    script. Before D239 `commit` refused the page, so the holder after a run of the rig
    would have failed that test."""
    for page in (rie.DOC, env.DOC):
        assert ev.path_class(page.relative_to(ROOT).as_posix()) == "registration"
    folder = tmp_path / rie.FIXTURES
    folder.mkdir(parents=True)
    for name, body in RECORDS.items():
        (folder / name).write_text(json.dumps(body))
    before = rie.doc_text(tmp_path)
    newest = RECORDS["rig_smoke_a729ad9.json"]
    (folder / "rig_smoke_0000000.json").write_text(json.dumps(newest | {"commit": "0" * 40}))
    assert rie.doc_text(tmp_path) != before and "rig_smoke_0000000.json" in rie.doc_text(tmp_path)


def test_the_page_is_what_the_script_writes_and_names_no_run():
    if any(ev.resolve(ROOT, b["commit"]) is None for b in RECORDS.values()):
        pytest.skip("a record's commit is not in this clone")
    text = env.DOC.read_text()
    assert text == env.doc_text()
    assert "No run of the rig was made to write it" in text
    for name in RECORDS:
        assert f"| `{name}` | `{RECORDS[name]['commit'][:7]}` | yes |" in text
    for claim in ("copy-is-hashed",):
        assert claim in text
    assert all(command in text for command, _ in env.STEPS)
    assert "/home/" not in text


def test_the_makefile_has_the_targets_and_validate_runs_none_of_them():
    make = (ROOT / "Makefile").read_text()
    phony = next(ln for ln in make.splitlines() if ln.startswith(".PHONY:")).split()
    for target, command in (
        ("rig-run-envelope", "status $(RIG_RUN_ENVELOPE_ARGS)"),
        ("rig-run-gate", "gate $(RIG_RUN_GATE_ARGS)"),
        ("rig-run-steps", "steps $(RIG_RUN_STEPS_ARGS)"),
        ("rig-run-envelope-doc", "doc $(DOC_ARGS)"),
    ):
        assert target in phony
        assert rie.recipe(make, target) == f"uv run python scripts/rig_run_envelope.py {command}"
    validate = next(ln for ln in make.splitlines() if ln.startswith("validate:"))
    assert "rig-" not in validate
    # The new targets moved neither recipe of a run nor a line every recipe runs under.
    assert env.make_globals(make) == [
        "export PYTHONPATH := $(CURDIR)/src",
        "export COPYFILE_DISABLE := 1",
    ]


def test_the_script_has_no_docker_command_of_its_own():
    text = (ROOT / "scripts" / "rig_run_envelope.py").read_text()
    # One process of its own, `git cat-file`; docker is asked through D229's list alone.
    assert text.count("subprocess.run(") == 1 and "Popen" not in text and "os.system" not in text
    assert '["git", "-C", str(repo), "cat-file", "--batch"]' in text
    assert env.main(["status", "--require", "ran"]) == 2
