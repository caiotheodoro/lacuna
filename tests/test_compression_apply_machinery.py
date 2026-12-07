"""Adversarial tests of owner-gated exact-byte compression apply machinery.

The real tree is never compressed here. Every apply happens in a toy git repository or in
the script's removed rehearsal clone; the gates must fail closed before mutation.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import evidence_growth_policy as egp  # noqa: E402
import tree_size_owner_execution as ts  # noqa: E402

REL = "artifacts/x.json"


def git(root: Path, *args: str) -> str:
    out = subprocess.check_output(
        ["git", "-c", "user.name=r", "-c", "user.email=r@x.invalid", *args],
        cwd=root,
        stderr=subprocess.PIPE,
    )
    return out.decode().strip()


def commit_all(root: Path, message: str) -> str:
    git(root, "add", "-A")
    git(root, "commit", "-qm", message)
    return git(root, "rev-parse", "HEAD")


@pytest.fixture
def toy(tmp_path: Path) -> tuple[Path, bytes]:
    root = tmp_path / "toy"
    (root / "scripts").mkdir(parents=True)
    (root / "docs").mkdir()
    (root / "tests/fixtures").mkdir(parents=True)
    (root / "artifacts").mkdir()
    (root / "scripts/hygiene.py").write_text("MAX_TREE_BYTES = 1_000_000\n")
    (root / "tests/fixtures/frozen-sha256.json").write_text('{"sha256": {}}\n')
    (root / "docs/DECISIONS.md").write_text("")
    raw = (json.dumps({"padding": "x" * 3000, "rows": list(range(50))}, indent=1) + "\n").encode()
    (root / REL).write_bytes(raw)
    git(root, "init", "-q")
    commit_all(root, "start")
    return root, raw


def selected(root: Path) -> list[dict]:
    return ts.compression_rows_selected(root, [REL])


def authorize(root: Path, rows: list[dict], audit_sha256: str | None = None) -> dict:
    audit = ts.compression_reader_audit(root, rows)
    digest = audit_sha256 or audit["audit_sha256"]
    token = ts.compression_selection_token(rows)
    with (root / "docs/DECISIONS.md").open("a") as f:
        f.write(
            "**D9. Toy compression.** The owner decided "
            f"{token} through scripts/tree_size_owner_execution.py; owner tester; "
            f"reader audit {digest}; post-write registration; fixedpoint regeneration; "
            "exact-commit validation.\n"
        )
    commit_all(root, "owner authorization")
    return audit


def test_reader_audit_blocks_plain_readers_and_accepts_structural_envelope_readers(toy):
    root, _ = toy
    rows = selected(root)
    (root / "tests").mkdir(exist_ok=True)
    reader = root / "tests/test_reader.py"
    reader.write_text(
        f"import json\nfrom pathlib import Path\nvalue = json.loads(Path({REL!r}).read_text())\n"
    )
    commit_all(root, "plain reader")
    audit = ts.compression_reader_audit(root, rows)
    assert audit["verdict"] == "blocked"
    assert audit["blocking_reference_count"] == 1
    hit = audit["blocking_executable_references"][0]
    assert hit["classification"] == "plain_or_byte_sensitive_reader"
    assert hit["reference"] == "exact"
    assert audit["audit_sha256"] == ts.compression_reader_audit(root, rows)["audit_sha256"]

    reader.write_text(
        "import sys\nsys.path.insert(0, 'scripts')\nimport evidence_growth_policy as egp\n"
        f"raw = egp.decode_compressed(open({REL!r}).read(), {REL!r})\n"
    )
    commit_all(root, "envelope-aware reader")
    audit = ts.compression_reader_audit(root, rows)
    assert audit["verdict"] == "ready"
    assert audit["blocking_reference_count"] == 0
    assert {x["classification"] for x in audit["hits"]} == {"compression_aware_reader"}


def test_documentation_references_are_visible_but_not_reader_gate_digest_inputs(toy):
    root, _ = toy
    rows = selected(root)
    before = ts.compression_reader_audit(root, rows)
    (root / "README.md").write_text(f"see {REL}\n")
    commit_all(root, "document the artifact")
    after = ts.compression_reader_audit(root, rows)
    assert after["verdict"] == "ready"
    assert after["documentation_reference_count"] == 1
    assert after["references"] == before["references"] + 1
    assert after["audit_sha256"] == before["audit_sha256"]


def test_owner_gates_fail_closed_before_any_mutation_and_exact_terms_authorize(toy):
    root, raw = toy
    rows = selected(root)
    with pytest.raises(ts.Refused, match="preconditions failed"):
        ts.apply_compression(root, [REL], 9, "tester", True)
    assert (root / REL).read_bytes() == raw

    audit = authorize(root, rows, "0" * 64)
    pre = ts.compression_preconditions(root, rows, 9, "tester", True)
    assert not pre["ready"]
    owner_gate = next(x for x in pre["gates"] if x["gate"].startswith("owner_decision"))
    assert not owner_gate["ok"]
    assert (root / REL).read_bytes() == raw

    (root / "docs/DECISIONS.md").write_text("")
    commit_all(root, "reset log")
    authorize(root, rows, audit["audit_sha256"])
    pre = ts.compression_preconditions(root, rows, 9, "tester", True)
    assert pre["ready"], pre
    assert pre["chosen"] is None
    assert {x["gate"] for x in pre["gates"]} == {
        "selection_current_positive_and_round_tripping",
        "frozen_and_sealed_excluded",
        "reader_audit_ready",
        "not_already_registered_as_post_write_compaction",
        "owner_decision_exact_selection_audit_and_aftercare",
        "clean_work_tree",
    }


def test_payload_or_executable_reader_movement_invalidates_the_authorized_selection(toy):
    root, raw = toy
    rows = selected(root)
    authorize(root, rows)
    (root / REL).write_bytes(raw + b" \n")
    pre = ts.compression_preconditions(root, rows, 9, "tester", True)
    assert not pre["ready"]
    assert not pre["gates"][0]["ok"]
    with pytest.raises(ts.Refused, match="preconditions failed"):
        ts.apply_compression(root, [REL], 9, "tester", True)
    git(root, "restore", "--source=HEAD", "--staged", "--worktree", "--", REL)

    (root / "tests").mkdir(exist_ok=True)
    (root / "tests/test_new_reader.py").write_text(f"print({REL!r})\n")
    commit_all(root, "new unclassified executable reference")
    pre = ts.compression_preconditions(root, rows, 9, "tester", True)
    gates = {x["gate"]: x["ok"] for x in pre["gates"]}
    assert not pre["ready"]
    assert gates["reader_audit_ready"] is False
    assert gates["owner_decision_exact_selection_audit_and_aftercare"] is False


def test_apply_is_byte_exact_and_reversible_before_and_after_commit(toy):
    root, raw = toy
    rows = selected(root)
    authorize(root, rows)
    result = ts.apply_compression(root, [REL], 9, "tester", True)
    packed = (root / REL).read_bytes()
    assert result["files"] == [REL]
    assert len(packed) == result["envelope_bytes"] < result["payload_bytes"] == len(raw)
    assert egp.decode_compressed(packed.decode(), REL) == raw
    assert result["pre_commit_rollback"].startswith("git restore --source=HEAD")
    subprocess.run(
        ["git", "restore", "--source=HEAD", "--staged", "--worktree", "--", REL],
        cwd=root,
        check=True,
    )
    assert (root / REL).read_bytes() == raw

    ts.apply_compression(root, [REL], 9, "tester", True)
    migration = commit_all(root, "compress representation")
    spec = {
        REL: {
            "writer": "toy-writer",
            "compaction_decision": "D9",
            "commit": migration,
            "kind": "exact_byte_compression",
        }
    }
    provenance, problems = egp.representation_provenance(root, spec)
    assert problems == []
    assert provenance[0]["byte_provenance"] == "exact_byte_compression_after_write_not_writer_bytes"
    git(root, "revert", "--no-edit", "HEAD")
    assert (root / REL).read_bytes() == raw


def test_a_failed_multi_file_apply_restores_every_file_already_written(toy, monkeypatch):
    root, raw = toy
    other = "artifacts/y.json"
    other_raw = (json.dumps({"padding": "y" * 2500}, indent=1) + "\n").encode()
    (root / other).write_bytes(other_raw)
    commit_all(root, "second compressible artifact")
    paths = [REL, other]
    rows = ts.compression_rows_selected(root, paths)
    authorize(root, rows)
    real_replace = ts.os.replace
    calls = []

    def fail_second(source, target):
        calls.append((source, target))
        if len(calls) == 2:
            raise OSError("rehearsed replace failure")
        return real_replace(source, target)

    monkeypatch.setattr(ts.os, "replace", fail_second)
    with pytest.raises(OSError, match="rehearsed replace failure"):
        ts.apply_compression(root, paths, 9, "tester", True)
    assert (root / REL).read_bytes() == raw
    assert (root / other).read_bytes() == other_raw
    assert not list(root.glob("artifacts/.*.compression-tmp"))


def test_selection_refuses_frozen_sealed_repeated_untracked_and_nonpositive_rows(toy):
    root, _ = toy
    with pytest.raises(ts.Refused, match="repeats"):
        ts.compression_rows_selected(root, [REL, REL])
    with pytest.raises(ts.Refused, match="not a tracked"):
        ts.compression_rows_selected(root, ["artifacts/absent.json"])

    small = "artifacts/small.json"
    (root / small).write_text("{}\n")
    invalid = "artifacts/nonstandard.json"
    (root / invalid).write_text('{"x": NaN}\n')
    sealed = "artifacts/study5/sealed.json"
    (root / "artifacts/study5").mkdir()
    (root / sealed).write_text(json.dumps({"x": "y" * 1000}) + "\n")
    frozen_rel = "artifacts/frozen.json"
    frozen_raw = (json.dumps({"x": "z" * 1000}, indent=1) + "\n").encode()
    (root / frozen_rel).write_bytes(frozen_raw)
    (root / "tests/fixtures/frozen-sha256.json").write_text(
        json.dumps({"sha256": {frozen_rel: ts.sha256(frozen_raw)}}) + "\n"
    )
    commit_all(root, "excluded rows")
    with pytest.raises(ts.Refused, match="frozen or sealed"):
        ts.compression_rows_selected(root, [frozen_rel])
    with pytest.raises(ts.Refused, match="frozen or sealed"):
        ts.compression_rows_selected(root, [sealed])
    with pytest.raises(ts.Refused, match="not byte-positive"):
        ts.compression_rows_selected(root, [small])
    with pytest.raises(ts.Refused, match="refuses the payload"):
        ts.compression_rows_selected(root, [invalid])


def test_reference_matching_names_exact_dynamic_and_directory_uses():
    episode = "artifacts/episodes/confirm/episodes.jsonl"
    assert ts.compression_reference_kind(episode, episode) == "exact"
    assert (
        ts.compression_reference_kind("artifacts/episodes/{name}/episodes.jsonl", episode)
        == "dynamic-prefix"
    )
    assert ts.compression_reference_kind("artifacts/episodes", episode) == "directory"
    assert ts.compression_reference_kind("tests/fixtures", "tests/fixtures/repro/x.json") is None
    assert ts.compression_reference_kind("artifacts/other", episode) is None


def test_rollback_command_is_exact_and_shell_quoted():
    command = ts.compression_rollback_command(["artifacts/a b.json", REL])
    assert command.startswith("git restore --source=HEAD --staged --worktree -- ")
    assert "'artifacts/a b.json'" in command and REL in command
