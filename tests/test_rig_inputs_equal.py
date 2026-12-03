"""What a rig record that is `inputs-equal` says of a commit, and what it does not (D229).

`scripts/rig_inputs_equal.py` reads git and the records on file. These tests make its
cases on a toy repository, give `preflight` a docker that is a function, and then read
this repository's own tree. Nothing here starts docker, builds an image or reads the
network; the one preflight on file was written by hand with `make rig-preflight` and is
held here to what it may say.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import release_evidence as ev  # noqa: E402
import repro_record  # noqa: E402
import rig_inputs_equal as rie  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")

MANIFEST, REHEARSAL = "artifacts/release/manifest.json", "artifacts/release/rehearsal.json"
RIG = "tests/fixtures/repro/rig_smoke_{}.json"
BUILT, OTEL = "sha256:" + "b" * 64, "sha256:" + "c" * 64
MAKE = (
    "RIG_RECORD_LOG ?= log\n"
    "rig-smoke: ## help\n\tuv run python scripts/rig_run.py --run smoke --sessions 4 --pace 0.5\n\n"
    "rig-smoke-record: ## help\n\ttime make rig-smoke\n"
)
WORK = {
    "src/a.py": "a = 1\n",
    "uv.lock": "lock\n",
    "rig/compose.yaml": f"x: &o\n  image: otel/col@{OTEL}\n",
    "scripts/rig_run.py": "run = 1\n",
    "scripts/repro_record.py": "rec = 1\n",
    ".dockerignore": "*\n!src\n",
    "Makefile": MAKE,
    "pyproject.toml": "[project]\n",
    "docs/REPRODUCE.md": "runs\n",
    "README.md": "read\n",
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


def _record(commit: str, **more) -> str:
    body = {
        "commit": commit,
        "source_worktree_dirty": False,
        "docker_server": "29.0.0",
        "integrity": {"ok": True, "problems": []},
        "agent_exit_codes": {"agent-a": 0},
        "source_sha256": "s",
        "configs": {"compose.yaml": "c"},
        "images": {"kernel": BUILT, "mcp-a": BUILT, "backend": OTEL},
        "params": {"sessions": 4, "pace": 0.5, "stagger": 0.0},
    }
    return json.dumps(body | more) + "\n"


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
    e = _commit(repo, {RIG.format(h1[:7]): _record(h1), "docs/REPRODUCE.md": "runs\nrig\n"})
    return {"repo": repo, "H1": h1, "H2": _holder(repo, e)}


def _later(repo: Path, files: dict[str, str]) -> dict:
    _holder(repo, _commit(repo, files))
    report = rie.status(repo)
    (row,) = report["records"]
    return {"claims": report["claims"], "row": row, "report": report}


def _unhashed(row: dict) -> dict:
    return {r["path"]: r for r in row["read_not_hashed"]}


# The claims, on a toy repository ---------------------------------------------------------


def test_a_record_of_this_release_is_a_run_at_this_holder(released):
    report = rie.status(released["repo"])
    (row,) = report["records"]
    assert row["word"] == "evidence-only" and row["counts"] and row["run_at_this_holder"]
    assert all(report["claims"].values()), report["claims"]
    assert report["read"] == RIG.format(released["H1"][:7])


def test_a_later_release_that_moves_no_hashed_file_has_no_run_and_says_so(released):
    got = _later(released["repo"], {"README.md": "more\n", "src/../docs/x.md": "x\n"})
    assert got["row"]["word"] == "inputs-equal" and got["row"]["counts"]
    assert got["claims"]["record-holds"] and not got["claims"]["run-at-this-holder"]
    assert got["claims"]["unhashed-equal"] and got["row"]["hashed_moved"] == []
    lines = "\n".join(rie.status_lines(got["report"]))
    assert "It is not of this release: no run of the rig was made at this holder." in lines
    assert "rig: run-at-this-holder: no" in lines and "nothing was run to say this" in lines


def test_the_build_context_can_move_under_the_word_and_the_claim_then_says_no(released):
    """`.dockerignore` decides what `COPY src` sees and no manifest hashes it."""
    got = _later(released["repo"], {".dockerignore": "*\n!src\n!rig\n"})
    assert got["row"]["word"] == "inputs-equal"  # the word does not see it
    assert _unhashed(got["row"])[".dockerignore"]["matters"]
    assert not got["claims"]["unhashed-equal"]
    assert "read, not hashed: .dockerignore (reaches the run): moved" in "\n".join(
        rie.status_lines(got["report"])
    )


def test_the_makefile_is_compared_by_the_two_recipes_not_by_the_file(released):
    repo = released["repo"]
    got = _later(repo, {"Makefile": MAKE.replace("## help", "## other words") + "\nx:\n\ttrue\n"})
    row = _unhashed(got["row"])["Makefile"]
    assert row["moved"] and not row["targets_moved"] and not row["matters"]
    assert got["claims"]["unhashed-equal"] and got["claims"]["target-asks-same"]
    got = _later(repo, {"Makefile": MAKE.replace("--sessions 4", "--sessions 8")})
    assert _unhashed(got["row"])["Makefile"]["targets_moved"]
    assert not got["claims"]["unhashed-equal"] and not got["claims"]["target-asks-same"]
    assert got["row"]["target_params_at_ref"] == {"sessions": 8.0, "pace": 0.5}
    assert "NOT the ones it ran with" in "\n".join(rie.status_lines(got["report"]))


def test_a_variable_of_the_record_target_is_part_of_what_is_compared(released):
    got = _later(released["repo"], {"Makefile": MAKE.replace("?= log", "?= other")})
    assert _unhashed(got["row"])["Makefile"]["targets_moved"]


def test_a_file_that_writes_the_record_moves_without_reaching_the_run(released):
    got = _later(released["repo"], {"scripts/repro_record.py": "rec = 2\n"})
    row = _unhashed(got["row"])["scripts/repro_record.py"]
    assert row["moved"] and row["reaches"] == "record" and not row["matters"]
    assert got["claims"]["unhashed-equal"]


def test_a_pinned_image_that_is_no_longer_pinned_is_seen_only_if_compose_moved(released):
    # compose.yaml is hashed: moving the pin makes the record stale, and nothing holds.
    got = _later(released["repo"], {"rig/compose.yaml": "x: &o\n  image: otel/col@sha256:"
                                    + "d" * 64 + "\n"})  # fmt: skip
    assert got["row"]["word"] == "stale" and not got["row"]["images_pinned_same"]
    assert not any(got["claims"].values())
    assert "no rig-smoke record holds at this commit and passed" in "\n".join(
        rie.status_lines(got["report"])
    )


def test_the_record_read_is_the_one_of_this_release_else_the_nearest(released):
    repo = released["repo"]
    _later(repo, {"README.md": "two\n"})
    h = _git(repo, "rev-parse", "HEAD")
    e = _commit(repo, {RIG.format(h[:7]): _record(h), "docs/REPRODUCE.md": "runs\nrig 2\n"})
    _holder(repo, e)
    report = rie.status(repo)
    assert report["read"] == RIG.format(h[:7]) and report["claims"]["run-at-this-holder"]
    words = {r["record"]: r["word"] for r in report["records"]}
    assert words[RIG.format(released["H1"][:7])] == "inputs-equal"


def test_the_image_history_groups_by_what_goes_into_the_containers():
    recs = {
        "a": json.loads(_record("1" * 40)),
        "b": json.loads(_record("2" * 40, lock_sha256="other")),  # the host's: same group
        "c": json.loads(_record("3" * 40, source_sha256="t", images={"kernel": OTEL})),
    }
    one, two = rie.image_history(recs)
    assert one["records"] == ["a", "b"] and one["built_image_ids"] == [BUILT]
    assert one["pinned_image_ids"] == [OTEL] and two["records"] == ["c"]
    recs["b"]["images"]["kernel"] = "sha256:" + "e" * 64
    assert len(rie.image_history(recs)[0]["built_image_ids"]) == 2  # and it would show


# The preflight starts nothing ------------------------------------------------------------


def _fake_docker(calls: list, answers: dict | None = None, up: str = ""):
    def docker(*args: str) -> tuple[int, str]:
        calls.append(args)
        if args[0] == "version":
            return 0, "29.0.0"
        if args[0] == "ps":
            return 0, up
        return (answers or {}).get(args[-1], (1, ""))

    return docker


def test_preflight_gives_docker_only_commands_that_read_and_says_it_ran_nothing(released):
    repo, calls = released["repo"], []
    here = {f"otel/col@{OTEL}": (0, OTEL), rie.BUILT_TAG: (0, BUILT)}
    body = rie.preflight(repo, docker=_fake_docker(calls, here))
    assert body["ran_the_rig"] is False and body["about"].count("NOT a record of a run") == 1
    assert calls and all(any(c[: len(ok)] == ok for ok in rie.READ_ONLY) for c in calls)
    never = {"build", "pull", "run", "up", "compose", "create", "start", "exec", "rm", "rmi"}
    assert not never & {word for c in calls for word in c}
    assert body["docker"]["pinned_images_here"] == {OTEL: True} and body["ready_to_run"]
    assert body["compared_with_the_record_read"] == {
        "record": RIG.format(released["H1"][:7]),
        "server_is_the_records": True,
        "image_tagged_here_is_the_one_it_ran": True,
    }
    assert ev.dirty(repo) == []  # and it wrote nothing
    text = "\n".join(rie.preflight_lines(body))
    assert "no container started, no image built, nothing pulled" in text
    assert "It does not mean the run would pass" in text


def test_preflight_is_not_ready_without_an_image_with_a_rig_up_or_without_docker(released):
    repo = released["repo"]
    assert not rie.preflight(repo, docker=_fake_docker([]))["ready_to_run"]  # image not here
    here = {f"otel/col@{OTEL}": (0, OTEL)}
    body = rie.preflight(repo, docker=_fake_docker([], here, up="abc\ndef"))
    assert body["docker"]["rig_containers_up"] == 2 and not body["ready_to_run"]
    assert not body["compared_with_the_record_read"]["image_tagged_here_is_the_one_it_ran"]
    calls: list = []
    body = rie.preflight(repo, docker=lambda *a: (calls.append(a), (127, ""))[1])
    assert len(calls) == 1 and not body["docker"]["reachable"] and not body["ready_to_run"]
    assert "docker does not answer" in rie.preflight_lines(body)[-1]


def test_a_preflight_is_never_written_under_the_name_of_a_record(tmp_path, capsys):
    assert rie.main(["preflight", "--out", str(tmp_path / "rig_smoke_abc1234.json")]) == 2
    assert not list(tmp_path.iterdir())
    assert "it is no run" in capsys.readouterr().err
    assert rie.main(["status", "--require", "ran"]) == 2


# This repository's tree ------------------------------------------------------------------

PREFLIGHTS = sorted((ROOT / rie.FIXTURES).glob(rie.PREFLIGHTS))


def test_the_lists_are_of_this_tree_and_do_not_overlap():
    assert tuple(p for p, _, _ in rie.HASHED) == ev.RIG_PATHS
    for path, reaches, _ in rie.READ_NOT_HASHED:
        assert (ROOT / path).is_file() and reaches in ("run", "record"), path
        assert not any(path == h or path.startswith(h + "/") for h in ev.RIG_PATHS), path
    # What the driver hashes is what scripts/repro_record.py compares; no key is of a
    # file of READ_NOT_HASHED.
    driver = (ROOT / "scripts" / "rig_run.py").read_text()
    assert 'sha256_file(ROOT / "uv.lock")' in driver and 'dockerignore")' not in driver
    assert set(repro_record.RIG_INPUTS) == {
        "source_sha256", "configs", "driver_sha256", "lock_sha256"
    }  # fmt: skip
    # The build's context is the root of the tree, so .dockerignore is what filters it.
    assert '"-t", "lacuna-rig:dev", str(ROOT))' in driver
    assert rie.BUILT_TAG in (ROOT / "rig" / "compose.yaml").read_text()
    assert f"name: {rie.COMPOSE_PROJECT}" in (ROOT / "rig" / "compose.yaml").read_text()


def test_nothing_a_run_starts_names_the_files_said_to_be_read_by_none():
    readers = [ROOT / "rig" / "compose.yaml", ROOT / "rig" / "Dockerfile"]
    readers += [ROOT / "scripts" / "rig_run.py", *(ROOT / "src" / "lacuna" / "rig").rglob("*.py")]
    for path in readers:
        text = path.read_text()
        assert "map.toml" not in text and "spikes" not in text, path


def test_the_targets_recipe_asks_what_every_record_on_file_ran_with():
    make = (ROOT / "Makefile").read_text()
    asked = rie.smoke_params(make)
    assert asked == {"sessions": 4.0, "pace": 0.5, "stagger": 1.0}
    assert "release_evidence" not in (rie.recipe(make, "rig-smoke") or "")
    assert "$(MAKE) --no-print-directory rig-smoke" in (rie.recipe(make, "rig-smoke-record") or "")
    newest = json.loads((ROOT / RIG.format("a729ad9")).read_text())
    assert all(float(newest["params"][k]) == v for k, v in asked.items())
    here = rie.pinned((ROOT / "rig" / "compose.yaml").read_text())
    others = {i for i in newest["images"].values() if i != newest["images"]["kernel"]}
    assert others and others <= set(here)


def test_the_records_on_file_with_the_same_container_inputs_ran_one_image():
    """What was seen, held: were a record added that ran another image from the same
    inputs, this fails and the page's sentence has to change with it."""
    groups = rie.image_history(rie.working_records(ROOT))
    assert sum(len(g["records"]) for g in groups) == len(repro_record.rig_records())
    assert all(len(g["built_image_ids"]) == 1 for g in groups)


def test_a_preflight_on_file_is_no_record_of_a_run_and_claims_none():
    assert PREFLIGHTS, "the page names a preflight"
    for path in PREFLIGHTS:
        rel = path.relative_to(ROOT).as_posix()
        assert ev.path_class(rel) is None  # never committed as a record of a run
        assert path.name not in repro_record.rig_records()  # `make rig-status` does not read it
        assert not any(
            Path(rel).match(s["pattern"]) for s in ev.KINDS.values()
        )  # nor `make release-evidence-status`
        body = json.loads(path.read_text())
        assert body["ran_the_rig"] is False and "NOT a record of a run" in body["about"]
        assert body["docker_commands_given"] == [" ".join(c) for c in rie.READ_ONLY]
        assert not {"integrity", "headline", "agent_exit_codes", "timing"} & set(body)
        assert "/home/" not in path.read_text() and "@" not in body["about"]
        assert path.name == f"rig_preflight_{body['status']['ref'][:7]}.json"


@pytest.mark.parametrize("path", PREFLIGHTS, ids=lambda p: p.name)
def test_a_preflight_on_file_says_of_its_commit_what_git_says_now(path):
    body = json.loads(path.read_text())
    ref = body["status"]["ref"]
    if ev.resolve(ROOT, ref) is None:
        pytest.skip(f"{ref[:7]} is not in this clone")
    assert rie.status(ROOT, ref) == body["status"]


def test_the_preflight_of_the_tenth_waves_tip_does_not_say_the_rig_ran_there():
    body = json.loads((ROOT / rie.FIXTURES / "rig_preflight_8f963e5.json").read_text())
    claims = body["status"]["claims"]
    assert claims["record-holds"] and not claims["run-at-this-holder"]
    assert body["status"]["read"] == RIG.format("a729ad9")
    (row,) = [r for r in body["status"]["records"] if r["record"] == body["status"]["read"]]
    assert row["word"] == "inputs-equal" and row["hashed_moved"] == []
    assert row["commit"] != body["status"]["ref"]


def test_the_page_is_what_the_script_writes_and_names_no_run():
    assert rie.DOC.read_text() == rie.doc_text()
    text = rie.DOC.read_text()
    assert "No run of the rig was made to write it." in text and "Ran the rig: no." in text
    assert "Ran the rig: yes" not in text
    for path, _, _ in (*rie.HASHED, *rie.READ_NOT_HASHED):
        assert f"| `{path}` |" in text


def test_the_makefile_has_the_targets_and_validate_runs_none_of_them():
    make = (ROOT / "Makefile").read_text()
    phony = next(ln for ln in make.splitlines() if ln.startswith(".PHONY:")).split()
    for target, command in (
        ("rig-inputs-equal", "status $(RIG_INPUTS_EQUAL_ARGS)"),
        ("rig-preflight", "preflight $(RIG_PREFLIGHT_ARGS)"),
        ("rig-inputs-equal-doc", "doc $(DOC_ARGS)"),
    ):
        assert target in phony
        assert rie.recipe(make, target) == f"uv run python scripts/rig_inputs_equal.py {command}"
    validate = next(ln for ln in make.splitlines() if ln.startswith("validate:"))
    assert "rig-" not in validate
    assert (
        rie.recipe(make, "release-evidence-collect")
        == "uv run python scripts/release_evidence.py collect $(RELEASE_EVIDENCE_ARGS)"
    )
