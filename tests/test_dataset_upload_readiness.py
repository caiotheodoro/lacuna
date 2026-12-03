"""The record of what an upload of the dataset would do, the options for the records that
do not ship, and the way back (D244). Builds nothing, reads no network, sends nothing: the
rollback is run against a stand-in for the Hub's client."""

from __future__ import annotations

import copy
import json
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import dataset_card_caveats as caveats  # noqa: E402
import dataset_card_dry_run as dry  # noqa: E402
import dataset_rollback as back  # noqa: E402
import dataset_upload_readiness as ready  # noqa: E402

OLD, NEW, MOVED = "a" * 40, "b" * 40, "c" * 40


def _record() -> dict:
    return json.loads(ready.RECORD.read_text())


def _dry() -> dict:
    return json.loads(dry.RECORD.read_text())


def test_the_record_holds_to_itself_to_the_dry_run_and_to_the_page():
    record = _record()
    assert ready.problems(record, _dry()) == []
    assert ready.PAGE.read_text() == ready.page(record)
    assert record["build"]["repeats"] == ready.repeats(_dry()["digest_with_the_stamp_fixed"])
    text = ready.PAGE.read_text()
    assert "Nothing was uploaded" in text and "none is\ntaken" in text
    assert "It has not sent a commit to the Hub." in text


def test_the_record_does_not_follow_the_rehearsal(monkeypatch, tmp_path):
    """A holder writes artifacts/release/rehearsal.json again and may change nothing else
    (the wave-11 verifier's blocking finding on D227). The snapshot of the Hub is kept in
    the record, so no check of the record reads the rehearsal."""
    monkeypatch.setattr(ready, "REHEARSAL", tmp_path / "absent.json")
    record = _record()
    assert ready.problems(record, _dry()) == []
    assert ready.page(record) == ready.PAGE.read_text()
    source = (ROOT / "scripts" / "dataset_upload_readiness.py").read_text()
    assert source.count("_json(REHEARSAL)") == 1  # --refresh-hub alone
    hub = record["hub"]
    assert set(hub["listing"]) and all(len(f["sha256"]) == 64 for f in hub["listing"].values())
    assert hub["head"] in " ".join(record["commands"]["upload"] + record["commands"]["rollback"])


def test_the_upload_is_what_the_build_and_the_snapshot_give():
    record = _record()
    build = _dry()["files_with_the_stamp_fixed"]
    up = record["upload"]
    assert up == ready.upload_plan(build, record["hub"]["listing"])
    assert len(up["add"]) + len(up["replace"]) + up["same"] == len(build)
    moved = copy.deepcopy(record)
    moved["hub"]["listing"].pop(next(iter(moved["hub"]["listing"])))
    assert "the upload is not what the build and the snapshot give" in ready.problems(moved, _dry())
    other = copy.deepcopy(record)
    other["hub"]["head"] = MOVED
    assert "the commands are not those of the snapshot" in ready.problems(other, _dry())


def test_the_options_are_of_the_records_the_page_of_caveats_reads():
    record = _record()
    names = [c["artifact"] for c in record["candidates"]]
    assert names == list(ready.SIX + ready.AUDITS)
    assert names[:6] == [f"robustness/{n}" for n, _ in caveats.SOURCES.values()]
    for c in record["candidates"]:
        data = (ROOT / "artifacts" / c["artifact"]).read_bytes()
        assert (c["bytes"], c["sha256"]) == (len(data), ready._sha(data))
    by = {o["option"]: o for o in record["options"]}
    assert list(by) == ["A", "B", "C", "D"] and all(o["builds"] for o in by.values())
    assert by["A"]["digest_with_the_stamp_fixed"] == _dry()["digest_with_the_stamp_fixed"]
    assert by["B"]["files_added_to_todays_build"] == sorted(f"results/{n}" for n in ready.SIX)
    assert by["C"]["files"] == by["A"]["files"] + len(ready.SIX + ready.AUDITS)
    assert by["D"]["files_removed_from_todays_build"] == ["docs/DATASET-CAVEATS.md"]
    # what the gates said is printed as the record has it, pass or fail
    text = ready.PAGE.read_text()
    for o in by.values():
        passed = o["validator_checks"] - len(o["validator_checks_failed"])
        assert f"| {o['option']} | {o['what']} | {o['files']} | {o['bytes']} |" in text
        assert f"| {passed} of {o['validator_checks']}" in text
    assert record["options_do_not_show"] == ready.NOT_SHOWN and "were not run" in text


def test_an_option_changes_the_lists_in_memory_and_puts_them_back():
    import build_dataset as b
    import validate_dataset as g

    before = (b.SHIPPED_RESULTS, dict(b.NOT_SHIPPED), b.SHIPPED_DOCS)
    gate = (set(g.SHIPPED_RESULTS), set(g.NOT_SHIPPED), tuple(g.SHIPPED_DOCS))
    with ready._lists(ready.SIX, ("DATASET-CAVEATS.md",)):
        assert set(ready.SIX) <= set(b.SHIPPED_RESULTS) and set(ready.SIX) <= g.SHIPPED_RESULTS
        assert not set(ready.SIX) & set(b.NOT_SHIPPED) and not set(ready.SIX) & g.NOT_SHIPPED
        assert "DATASET-CAVEATS.md" not in b.SHIPPED_DOCS + tuple(g.SHIPPED_DOCS)
    assert (b.SHIPPED_RESULTS, dict(b.NOT_SHIPPED), b.SHIPPED_DOCS) == before
    assert (set(g.SHIPPED_RESULTS), set(g.NOT_SHIPPED), tuple(g.SHIPPED_DOCS)) == gate


def test_neither_script_reads_a_key_and_only_the_rollback_can_send():
    readiness = (ROOT / "scripts" / "dataset_upload_readiness.py").read_text()
    rollback = (ROOT / "scripts" / "dataset_rollback.py").read_text()
    assert "huggingface_hub" not in readiness and "HF_TOKEN" not in readiness + rollback
    assert rollback.count("from huggingface_hub import") == 1
    assert rollback.index("from huggingface_hub import") > rollback.index("def rollback(")


# The way back ---------------------------------------------------------------------------


def _file(data: bytes, lfs: bool = False) -> dict:
    return {
        "git_blob": back.git_blob(data),
        "bytes": len(data),
        "lfs_sha256": ready._sha(data) if lfs else None,
    }


FILES_OLD = {"README.md": b"old card\n", "rows.jsonl": b"rows\n", "gone.json": b"{}\n"}
FILES_NEW = {"README.md": b"new card\n", "rows.jsonl": b"rows\n", "docs/NEW.md": b"new\n"}


def _listing(files: dict[str, bytes]) -> dict[str, dict]:
    return {p: _file(d, lfs=p.endswith(".jsonl")) for p, d in files.items()}


def test_the_plan_restores_what_differs_and_deletes_what_was_added():
    steps = back.plan(_listing(FILES_NEW), _listing(FILES_OLD))
    assert steps == {"restore": ["README.md", "gone.json"], "delete": ["docs/NEW.md"], "same": 1}
    assert back.plan(_listing(FILES_OLD), _listing(FILES_OLD)) == {
        "restore": [],
        "delete": [],
        "same": 3,
    }
    assert back.held(b"rows\n", _file(b"rows\n", lfs=True)) and not back.held(b"x", _file(b"y"))


class _Hub:
    """A stand-in for the Hub: two revisions and a client that keeps what it was asked."""

    def __init__(self):
        self.calls: list[tuple] = []
        self.private, self.sha = False, NEW
        self.revisions = {"main": dict(FILES_NEW), OLD: dict(FILES_OLD)}
        self.served = dict(FILES_OLD)
        self.takes_the_commit = True

    def listing(self, repo, revision):
        return _listing(self.revisions[revision])

    def dataset_info(self, repo):
        self.calls.append(("dataset_info", repo))
        return types.SimpleNamespace(private=self.private, sha=self.sha)

    def snapshot_download(self, repo, **kw):
        self.calls.append(("snapshot_download", kw["revision"], sorted(kw["allow_patterns"])))
        for path in kw["allow_patterns"]:
            out = Path(kw["local_dir"]) / path
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(self.served[path])

    def create_commit(self, repo, operations, **kw):
        self.calls.append(("create_commit", kw))
        if kw["parent_commit"] != self.sha:
            raise back.RollbackError("412: parent commit is not the head")
        if not self.takes_the_commit:
            return
        for op in operations:
            if op.kind == "add":
                self.revisions["main"][op.path_in_repo] = op.path_or_fileobj
            else:
                self.revisions["main"].pop(op.path_in_repo)


@pytest.fixture()
def hub(monkeypatch):
    fake = _Hub()

    def add(path_in_repo, path_or_fileobj):
        return types.SimpleNamespace(
            kind="add", path_in_repo=path_in_repo, path_or_fileobj=path_or_fileobj
        )

    def delete(path_in_repo):
        return types.SimpleNamespace(kind="delete", path_in_repo=path_in_repo)

    module = types.SimpleNamespace(
        HfApi=lambda: fake, CommitOperationAdd=add, CommitOperationDelete=delete
    )
    monkeypatch.setitem(sys.modules, "huggingface_hub", module)
    return fake


def _run(hub, *extra: str) -> int:
    return back.main(["--to", OLD, "--repo", "o/r", *extra], listing=hub.listing)


def test_a_dry_run_asks_no_client_and_sends_nothing(hub, capsys):
    assert _run(hub) == 0
    out = capsys.readouterr().out
    assert hub.calls == [] and "Dry run. Nothing sent." in out
    assert "restore  README.md" in out and "delete  docs/NEW.md" in out


def test_a_rollback_is_one_commit_on_the_head_it_was_told_and_ends_at_the_old_files(hub, capsys):
    assert _run(hub, "--yes-rollback", "--public", "--expect-hub-head", NEW) == 0
    sent = [c for c in hub.calls if c[0] == "create_commit"]
    assert len(sent) == 1 and sent[0][1]["parent_commit"] == NEW
    assert sent[0][1]["repo_type"] == "dataset"
    assert ("snapshot_download", OLD, ["README.md", "gone.json"]) in hub.calls
    assert hub.revisions["main"] == FILES_OLD
    assert "main holds the files of" in capsys.readouterr().out
    # again: nothing differs, and nothing is sent
    hub.calls.clear()
    assert _run(hub, "--yes-rollback", "--public", "--expect-hub-head", NEW) == 0
    assert [c[0] for c in hub.calls] == ["dataset_info"]


@pytest.mark.parametrize(
    "change,said",
    [
        (lambda h: setattr(h, "sha", MOVED), "the Hub has moved"),
        (lambda h: setattr(h, "private", True), "is private; refusing"),
        (lambda h: h.served.update({"README.md": b"not the old card\n"}), "is not the file listed"),
        (lambda h: setattr(h, "takes_the_commit", False), "main still differs"),
    ],
    ids=["moved", "visibility", "bytes", "not-taken"],
)
def test_a_rollback_that_must_not_go_on_fails_and_says_why(hub, capsys, change, said):
    change(hub)
    assert _run(hub, "--yes-rollback", "--public", "--expect-hub-head", NEW) == 1
    out = capsys.readouterr().out
    assert "ROLLBACK FAILED" in out and said in out
    if said != "main still differs":
        assert not [c for c in hub.calls if c[0] == "create_commit"]
        assert hub.revisions["main"] == FILES_NEW


@pytest.mark.parametrize(
    "argv",
    [
        ["--to", OLD, "--yes-rollback", "--public"],
        ["--to", OLD, "--yes-rollback", "--expect-hub-head", NEW],
        ["--to", OLD, "--yes-rollback", "--public", "--expect-hub-head", OLD],
        ["--to", "v1.0.0"],
    ],
    ids=["no-head", "no-visibility", "same-commit", "not-a-commit"],
)
def test_the_command_line_refuses_a_rollback_it_cannot_hold_to_a_state(argv):
    with pytest.raises(SystemExit) as exc:
        back.parse_args(argv)
    assert exc.value.code == 2


def test_a_listing_that_cannot_be_read_is_not_an_empty_plan(capsys):
    def broken(repo, revision):
        raise OSError("no route")

    assert back.main(["--to", OLD], listing=broken) == 2
    assert "nothing done" in capsys.readouterr().out
