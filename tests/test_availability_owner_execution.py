"""scripts/availability_owner_execution.py: D218's options as plans with the hash of
every file before and after, a patch `git apply` takes, an apply that refuses other
bytes, a revert that returns every byte, checks of version and checksum consistency, and
the commands by the service each reaches (D227).

Every plan is made in a copy, never in the tree. No plan is adopted, and nothing here
reaches a service.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import availability_owner_decision as aod  # noqa: E402
import availability_owner_execution as aoe  # noqa: E402

COPIED = (
    *aod.FILES,
    str(aod.RECORD),
    str(aod.PAGE),
    str(aoe.RECORD),
    str(aoe.PAGE),
    str(aoe.ADOPTION),
    aoe.DECISIONS,
    "scripts/release_bundle.py",
    "artifacts/release/manifest.json",
    "artifacts/release/rehearsal.json",
    *aoe.DATASET_SCRIPTS,
)


def _record() -> dict:
    return aoe.load_record(ROOT / aoe.RECORD)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def copy(tmp_path, monkeypatch):
    """The files the script reads and writes, in a folder of their own, with the
    script's ROOT there. The tree is not written to."""
    for name in COPIED:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, tmp_path / name)
    for folder in ("paper", "tests/fixtures/repro/availability_owner_patches", ".github"):
        shutil.copytree(ROOT / folder, tmp_path / folder, dirs_exist_ok=True)
    for folder in ("scripts", "tests"):
        (tmp_path / folder).mkdir(exist_ok=True)
    rehearsal = ROOT / aoe.REHEARSAL
    if rehearsal.exists():
        shutil.copyfile(rehearsal, tmp_path / aoe.REHEARSAL)
    monkeypatch.setattr(aoe, "ROOT", tmp_path)
    monkeypatch.setattr(aod, "ROOT", tmp_path)
    for fn in ("status", "do_apply", "do_revert", "check", "write", "collect", "adoption"):
        defaults = getattr(aoe, fn).__defaults__
        monkeypatch.setattr(getattr(aoe, fn), "__defaults__", (*defaults[:-1], tmp_path))
    monkeypatch.setattr(aod.read, "__defaults__", (tmp_path,))
    return tmp_path


# Held in either state of the tree. Every other test here is of the plans computed on a
# tree where none is applied, and is skipped, not failed, once the owner has applied one:
# the first of these is then the one test that fails, until the owner changes it with
# the decision entry.
IN_EITHER_STATE = (
    "test_no_plan_is_applied_in_the_tree",
    "test_the_record_the_page_and_the_patches_are_what_the_committed_files_give",
    "test_the_script_reads_files_only",
    "test_the_holder_s_records_are_read_in_one_place_and_two_facts_are_taken",
    "test_no_time_of_the_holder_s_records_is_in_the_record_or_the_page",
    "test_a_later_holder_s_times_ids_and_hashes_leave_the_record_as_it_is",
    "test_holder_records_of_the_two_facts_and_nothing_else_give_the_same_record",
    "test_the_defect_as_it_was_a_copied_read_time_differs_at_the_next_holder",
    "test_the_listed_commands_reach_the_tree_and_github_and_no_other_service",
    "test_every_listed_command_names_a_target_or_a_file_of_the_tree",
    "test_the_workflows_said_to_start_on_a_push_are_the_ones_that_do",
    "test_the_makefile_has_the_targets",
    "test_the_documents_send_the_reader_to_the_page",
)


@pytest.fixture(autouse=True)
def _of_a_tree_with_no_plan_applied(request):
    if request.node.originalname in IN_EITHER_STATE:
        return
    taken = json.loads((ROOT / aoe.ADOPTION).read_text())
    if taken["adopted"]:
        pytest.skip(f"{taken['plan']} is applied; this test is of the tree before a plan")


def _args(*argv: str) -> list[str]:
    return list(argv)


# --- the record, the page and the patches are what the files give ---------------------


def test_the_record_the_page_and_the_patches_are_what_the_committed_files_give():
    assert aoe.check() == []
    rec = _record()
    assert rec == aoe.collect()
    assert rec["decision"] == aoe.DECISION and rec["of"] == aod.DECISION
    assert rec["d218_record_sha256"] == _sha(ROOT / aod.RECORD)
    for name, digest in rec["inputs"].items():
        assert _sha(ROOT / name) == digest, name
    assert sorted(rec["inputs"]) == sorted(aod.FILES)


def test_the_record_is_a_lossless_compressed_envelope_and_not_an_adoption():
    text = (ROOT / aoe.RECORD).read_text()
    assert aoe.egp.load_compressed_json(text, str(aoe.RECORD)) == _record()
    assert len(text) < len(aoe.egp.decode_compressed(text, str(aoe.RECORD)))
    assert _record()["adopted"] == [] and _record()["decided_by"] is None


def test_no_plan_is_applied_in_the_tree():
    rec = _record()
    assert rec["adopted"] == [] and rec["decided_by"] is None and rec["adoption_problems"] == []
    assert json.loads((ROOT / aoe.ADOPTION).read_text()) == aoe.EMPTY_ADOPTION
    assert json.loads((ROOT / aod.RECORD).read_text())["adopted"] is None
    assert aoe.status() == (
        0,
        "nothing is adopted and the files are the ones the record was made from",
    )
    assert rec["actions"]["run_by_this_script"] == []
    page = (ROOT / aoe.PAGE).read_text()
    assert "**No plan is applied**" in page
    assert "Nothing was submitted, replaced or withdrawn at arXiv or Zenodo" in page


def test_the_script_reads_files_only():
    source = (ROOT / "scripts" / "availability_owner_execution.py").read_text()
    for word in ("urllib", "subprocess", "socket", "http.client", "requests", "os.system"):
        assert word not in source, word


# --- a release holder leaves the record as it was (D239) ---------------------------------
#
# A holder is a commit that writes artifacts/release/manifest.json and rehearsal.json again
# and changes nothing else (D148), so a record of ordinary work that copies anything a
# holder moves is stale at every holder. This record copied the time the rehearsal read
# GitHub, and `make validate` failed at a holder made from a tree where it passed. The
# tests below put other records where the script reads the holder's, and never write to
# artifacts/release.

A_TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)")
A_HASH = re.compile(r"\b[0-9a-f]{40}\b|\b[0-9a-f]{64}\b")


def _holder_texts() -> dict[str, str]:
    return {n: (ROOT / aoe.HOLDER_DIR / n).read_text() for n in aoe.HOLDER_RECORDS}


def _another_holder(tmp_path, monkeypatch, texts: dict[str, str]) -> None:
    """The script reads the holder's two records from `tmp_path`; the tree's are not
    touched."""
    for name, text in texts.items():
        (tmp_path / name).write_text(text)
    monkeypatch.setattr(aoe, "HOLDER_DIR", tmp_path)


def _as_a_later_holder_writes_them(text: str) -> str:
    """Every time moved to another, and every commit id and SHA-256 to another."""
    text = A_TIME.sub("2099-01-01T00:00:00Z", text)
    return A_HASH.sub(
        lambda m: m[0].translate(str.maketrans("0123456789abcdef", "123456789abcdef0")), text
    )


def test_the_holder_s_records_are_read_in_one_place_and_two_facts_are_taken():
    source = (ROOT / "scripts" / "availability_owner_execution.py").read_text()
    tree = aoe.ast.parse(source)
    readers = set()
    for fn in aoe.ast.walk(tree):
        if isinstance(fn, aoe.ast.FunctionDef):
            names = {n.id for n in aoe.ast.walk(fn) if isinstance(n, aoe.ast.Name)}
            if names & {"HOLDER_DIR", "HOLDER_RECORDS"}:
                readers.add(fn.name)
    assert readers == {"holder_facts"}
    # No other spelling of a read of them: the two names are in the words of the record
    # and the page, and nowhere beside an open or a read.
    for name in aoe.HOLDER_RECORDS:
        for line in source.splitlines():
            if f"artifacts/release/{name}" in line:
                assert "read_text" not in line and "open(" not in line, line
    assert str(aoe.HOLDER_DIR) == "artifacts/release"
    assert sorted(aoe.HOLDER_RECORDS) == ["manifest.json", "rehearsal.json"]
    facts = aoe.holder_facts()
    assert sorted(facts) == ["dataset_listing", "github_default_branch"]
    assert isinstance(facts["github_default_branch"], str)
    assert all(isinstance(x, str) for x in facts["dataset_listing"])
    assert not A_TIME.search(json.dumps(facts)) and not A_HASH.search(json.dumps(facts))


def test_no_time_of_the_holder_s_records_is_in_the_record_or_the_page():
    times = {t for text in _holder_texts().values() for t in A_TIME.findall(text)}
    assert times, "the holder's records carry times; if they stopped, this test holds nothing"
    record = aoe.egp.decode_compressed((ROOT / aoe.RECORD).read_text(), str(aoe.RECORD)).decode()
    page = (ROOT / aoe.PAGE).read_text()
    for t in sorted(times):
        assert t not in record and t not in page, t

    def keys(x):
        if isinstance(x, dict):
            for k, v in x.items():
                yield k
                yield from keys(v)
        elif isinstance(x, list):
            for v in x:
                yield from keys(v)

    assert [k for k in keys(_record()["actions"]) if k.endswith("_utc")] == []
    assert "github.checked_utc" in page  # where the time is, said in words


def test_a_later_holder_s_times_ids_and_hashes_leave_the_record_as_it_is(tmp_path, monkeypatch):
    now = _holder_texts()
    later = {n: _as_a_later_holder_writes_them(t) for n, t in now.items()}
    for n in now:
        assert later[n] != now[n], n
        assert set(A_TIME.findall(later[n])) == {"2099-01-01T00:00:00Z"}, n
    facts = aoe.holder_facts()
    _another_holder(tmp_path, monkeypatch, later)
    assert aoe.holder_facts() == facts
    assert aoe.check() == []
    assert aoe.collect() == _record()
    seen = aoe.rehearsal_state(_record())
    assert aoe.page(_record(), *seen) == (ROOT / aoe.PAGE).read_text()


def test_holder_records_of_the_two_facts_and_nothing_else_give_the_same_record(
    tmp_path, monkeypatch
):
    facts = aoe.holder_facts()
    bare = {
        "manifest.json": json.dumps({"dataset": {"listing": facts["dataset_listing"]}}),
        "rehearsal.json": json.dumps(
            {"github": {"default_branch": facts["github_default_branch"]}}
        ),
    }
    _another_holder(tmp_path, monkeypatch, bare)
    assert aoe.check() == []
    assert aoe.collect() == _record()


def test_the_control_can_fail_a_fact_that_is_taken_moves_the_record(tmp_path, monkeypatch):
    """The two tests above pass because nothing a holder moves is copied, and not because
    the script stopped reading: each fact it does take changes what it gives."""
    now = {n: json.loads(t) for n, t in _holder_texts().items()}
    renamed = json.loads(json.dumps(now))
    renamed["rehearsal.json"]["github"]["default_branch"] += "-renamed"
    _another_holder(tmp_path, monkeypatch, {n: json.dumps(v) for n, v in renamed.items()})
    assert any(str(aoe.RECORD) in p and "actions" in p for p in aoe.check())
    assert aoe.collect()["actions"] != _record()["actions"]

    rec = _record()
    edited = sorted({f for p in rec["plans"].values() for f in p["files"]})
    assert edited
    for p in rec["plans"].values():
        assert p["consequences"]["edited_files_in_the_dataset_listing"] == []
    listed = json.loads(json.dumps(now))
    listing = listed["manifest.json"]["dataset"]["listing"]
    if isinstance(listing, dict):
        listing[edited[0]] = next(iter(listing.values()))
    else:
        listing.append(edited[0])
    _another_holder(tmp_path, monkeypatch, {n: json.dumps(v) for n, v in listed.items()})
    assert any(str(aoe.RECORD) in p and "plans" in p for p in aoe.check())


def test_the_defect_as_it_was_a_copied_read_time_differs_at_the_next_holder():
    """What D227 did, on the tree's own rehearsal: the field it copied is one a later
    holder writes again, so a record that held it was of one holder only."""
    rehearsal = json.loads(_holder_texts()["rehearsal.json"])
    copied = rehearsal["github"]["checked_utc"]
    assert A_TIME.fullmatch(copied)
    later = json.loads(_as_a_later_holder_writes_them(_holder_texts()["rehearsal.json"]))
    assert later["github"]["checked_utc"] != copied
    assert later["github"]["default_branch"] == rehearsal["github"]["default_branch"]
    assert "github_default_branch_read_utc" not in _record()["actions"]


# --- the plans: hashes, patches, both directions ----------------------------------------


@pytest.mark.parametrize("name", list(aoe.PLANS))
def test_a_plan_s_hashes_are_the_hashes_of_its_edits_made_and_taken_back(name):
    p = _record()["plans"][name]
    texts = aod.read()
    after = aod.apply({"edits": p["edits"]}, texts)
    assert sorted(p["files"]) == sorted(n for n in texts if texts[n] != after[n]) != []
    for file, h in p["files"].items():
        assert h["before_sha256"] == _sha(ROOT / file)
        assert h["after_sha256"] == hashlib.sha256(after[file].encode()).hexdigest()
        assert h["before_sha256"] != h["after_sha256"]
    assert aoe.reverse(p["edits"], after) == texts
    assert p["taking_it_back_gives_the_bytes_before"] is True
    # The plan is D218's options and nothing else: the same bytes as its `apply`.
    choices = aod.options(aod.facts(texts, aoe._tree(ROOT)), texts)
    by_option = texts
    for option in p["options"]:
        by_option = aod.apply(choices[option], by_option)
    assert by_option == after
    patch = (ROOT / p["patch"]).read_text()
    assert hashlib.sha256(patch.encode()).hexdigest() == p["patch_sha256"]
    assert aoe.patch(texts, after) == patch


def test_the_two_options_give_the_same_bytes_in_either_order():
    texts = aod.read()
    choices = aod.options(aod.facts(texts, aoe._tree(ROOT)), texts)
    a = aod.apply(choices["day_of_source"], aod.apply(choices["cite_arxiv"], texts))
    b = aod.apply(choices["cite_arxiv"], aod.apply(choices["day_of_source"], texts))
    assert a == b
    assert _record()["the_two_options_edit_apart"] is True
    both = _record()["plans"]["cite_arxiv_and_day_of_source"]["files"]
    for file, h in both.items():
        assert hashlib.sha256(a[file].encode()).hexdigest() == h["after_sha256"]


@pytest.mark.parametrize("name", list(aoe.PLANS))
def test_git_applies_the_patch_and_takes_it_back(name, tmp_path):
    """The patch file is run by git itself, in a folder that is not the tree."""
    if shutil.which("git") is None:
        pytest.skip("no git")
    p = _record()["plans"][name]
    for file in p["files"]:
        (tmp_path / file).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / file, tmp_path / file)
    patch = str(ROOT / p["patch"])

    def git(*args: str) -> int:
        return subprocess.run(["git", "apply", *args, patch], cwd=tmp_path, check=False).returncode

    assert git("--check") == 0
    assert git() == 0
    for file, h in p["files"].items():
        assert _sha(tmp_path / file) == h["after_sha256"], file
    assert git("--check") != 0, "a patch already made does not apply again"
    assert git("-R") == 0
    for file, h in p["files"].items():
        assert _sha(tmp_path / file) == h["before_sha256"], file


# --- apply and revert, in a copy ---------------------------------------------------------


@pytest.mark.parametrize("name", list(aoe.PLANS))
def test_apply_then_revert_in_a_copy_returns_every_byte(name, copy, capsys):
    before = {n: (copy / n).read_bytes() for n in COPIED}
    p = _record()["plans"][name]
    assert (
        aoe.main(_args("--plan", name, "--apply", "--decided-by", "a test", "--decision", "D218"))
        == 0
    )
    for file, h in p["files"].items():
        assert _sha(copy / file) == h["after_sha256"], file
    taken = json.loads((copy / aoe.ADOPTION).read_text())
    assert taken["plan"] == name and taken["adopted"] == p["options_with_an_edit"]
    assert taken["decided_by"] == "a test" and taken["decision"] == "D218"
    code, said = aoe.status()
    assert code == 3 and said == f"{name} is applied ({', '.join(taken['adopted'])})"
    with pytest.raises(SystemExit, match="--revert first"):
        aoe.main(_args("--plan", name, "--apply"))
    # D218's script still runs on the edited files, and says what was adopted.
    made = aod.collect(copy)
    assert made["adopted"] == taken["adopted"] and made["decided_by"] == "a test"
    assert "**Adopted in the tree**" in aod.page(made)
    for option in taken["adopted"]:
        assert made["options"][option]["edits"] == [], f"{option} has an edit left"
    again = aoe.collect(copy)
    assert again["adopted"] == taken["adopted"] and again["adoption_problems"] == []
    assert all(x["holds"] for x in again["checks_now"] if x["required"])
    assert "**Adopted in the tree**" in aoe.page(again)
    assert aoe.main(_args("--revert")) == 0
    assert {n: (copy / n).read_bytes() for n in COPIED} == before
    assert aoe.status()[0] == 0
    with pytest.raises(SystemExit, match="nothing is applied"):
        aoe.main(_args("--revert"))
    capsys.readouterr()


def test_apply_refuses_bytes_the_record_was_not_made_from(copy):
    cff = copy / "CITATION.cff"
    cff.write_text(cff.read_text().replace("Avenza Labs", "Avenza  Labs"))
    held = {n: (copy / n).read_bytes() for n in COPIED}
    with pytest.raises(SystemExit, match="is not the file"):
        aoe.main(_args("--plan", "cite_arxiv", "--apply"))
    assert {n: (copy / n).read_bytes() for n in COPIED} == held
    assert aoe.status()[0] == 1


def test_revert_refuses_a_file_changed_since_the_plan_and_writes_nothing(copy, capsys):
    assert aoe.main(_args("--plan", "day_of_source", "--apply")) == 0
    meta = copy / ".zenodo.json"
    meta.write_text(meta.read_text().replace('"language": "eng"', '"language": "por"'))
    held = {n: (copy / n).read_bytes() for n in COPIED}
    with pytest.raises(SystemExit, match="changed since the plan was applied"):
        aoe.main(_args("--revert"))
    assert {n: (copy / n).read_bytes() for n in COPIED} == held
    assert aoe.status()[0] == 1
    capsys.readouterr()


def test_a_day_of_the_owner_s_choosing_moves_the_four_surfaces_and_comes_back(copy, capsys):
    before = {n: (copy / n).read_bytes() for n in COPIED}
    argv = _args("--plan", "day_of_source", "--day", "2027-01-05", "--apply")
    assert aoe.main([*argv, "--decided-by", "a test", "--decision", "D218"]) == 0
    f = aod.facts(aod.read(copy), aoe._tree(copy))
    days = {v for k, v in f["days"].items() if not k.startswith(("last_", "paper_date_line_f"))}
    assert days == {"2027-01-05"}
    assert json.loads((copy / aoe.ADOPTION).read_text())["day"] == "2027-01-05"
    assert aoe.collect(copy)["adoption_problems"] == []
    assert aoe.main(_args("--revert")) == 0
    assert {n: (copy / n).read_bytes() for n in COPIED} == before
    capsys.readouterr()


# --- an option made without the owner's name is seen -----------------------------------


def test_an_option_made_with_no_one_named_or_no_entry_is_a_problem(copy, capsys):
    assert aoe.main(_args("--plan", "cite_arxiv", "--apply")) == 0
    problems = aoe.collect(copy)["adoption_problems"]
    assert any("no one is named" in p for p in problems)
    assert any("under no decision entry" in p for p in problems)
    assert aoe.main(_args("--revert")) == 0
    assert (
        aoe.main(
            _args("--plan", "cite_arxiv", "--apply", "--decided-by", "x", "--decision", "D99999")
        )
        == 0
    )
    assert any("has no such entry" in p for p in aoe.collect(copy)["adoption_problems"])
    capsys.readouterr()


def test_an_arxiv_record_in_a_citation_file_with_an_empty_adoption_is_a_problem():
    """The edits made by hand, or by D218's own --apply, with no word of who decided."""
    texts = aod.read()
    decisions = (ROOT / aoe.DECISIONS).read_text()
    assert aoe.adoption_problems(texts, aoe.EMPTY_ADOPTION, decisions) == []
    choices = aod.options(aod.facts(texts, aoe._tree(ROOT)), texts)
    made = aod.apply(choices["cite_arxiv"], texts)
    assert any(
        "does not say" in p for p in aoe.adoption_problems(made, aoe.EMPTY_ADOPTION, decisions)
    )
    says = aoe.EMPTY_ADOPTION | {"adopted": ["cite_arxiv"], "decided_by": "x", "decision": "D218"}
    assert any(
        "no citation file names it" in p for p in aoe.adoption_problems(texts, says, decisions)
    )
    assert aoe.adoption_problems(made, says, decisions) == []
    day = says | {"adopted": ["day_of_source"], "day": "2027-01-05"}
    assert any("the surfaces give" in p for p in aoe.adoption_problems(texts, day, decisions))
    # A work the paper cites is not the paper's own record.
    assert "arXiv:2609.30266" in texts[".zenodo.json"]


# --- the checks: each moves when the file it reads moves -------------------------------


def _holds(texts: dict[str, str]) -> dict[str, bool]:
    return {x["id"]: x["holds"] for x in aoe.checks(texts, ROOT)}


def test_the_checks_of_the_tree_and_of_each_plan():
    rec = _record()
    now = {x["id"]: x for x in rec["checks_now"]}
    assert all(x["holds"] for x in now.values() if x["required"]), now
    assert now["build_record_holds_the_hash_of_every_source_of_the_paper"]["holds"] is True
    for name, p in rec["plans"].items():
        c = p["consequences"]
        assert c["every_required_check_holds_after"] is True, name
        after = {x["id"]: x["holds"] for x in c["checks_after"]}
        edits_the_paper = aoe.TEX in p["files"]
        assert c["paper_sources_edited"] == (["lacuna-v1.tex"] if edits_the_paper else [])
        assert after["build_record_holds_the_hash_of_every_source_of_the_paper"] is (
            not edits_the_paper
        ), name


@pytest.mark.parametrize(
    ("file", "old", "new", "check"),
    [
        (".zenodo.json", '"language": "eng",', '"language": "eng"', "citation_files_parse"),
        ("CITATION.cff", "\ndoi: ", "\ndoi_: ", "citation_files_parse"),
        (
            "CITATION.cff",
            "\nversion: paper-v2.3-draft",
            "\nversion: paper-v2.4-draft",
            "one_label_on_every_surface",
        ),
        (
            "CITATION.cff",
            "date-released: 2026-11-30",
            "date-released: 2026-12-01",
            "one_day_on_every_surface",
        ),
        (
            "CITATION.cff",
            "value: 10.5281/zenodo.24484013",
            "value: 10.5281/zenodo.24484014",
            "every_doi_of_citation_cff_is_in_the_lookup_under_the_label_given",
        ),
        (
            "CITATION.cff",
            '"paper-v2.1, the version',
            '"paper-v2.0, the version',
            "every_doi_of_citation_cff_is_in_the_lookup_under_the_label_given",
        ),
        (
            aod.TEX,
            "\\begin{document}",
            "\\begin{document}%",
            "build_record_holds_the_hash_of_every_source_of_the_paper",
        ),
    ],
)
def test_a_check_turns_to_no_when_its_file_says_otherwise(file, old, new, check):
    texts = aod.read()
    if old not in texts[file]:
        pytest.skip("the tree has moved; the parameters are of paper-v2.3-draft, 30 November")
    assert _holds(texts)[check] is True
    texts[file] = texts[file].replace(old, new, 1)
    assert _holds(texts)[check] is False


def test_the_label_and_day_checks_see_a_tree_out_of_step_with_the_deposit():
    texts = aod.read()
    for file in (".zenodo.json", "CITATION.cff", aod.TEX):
        texts[file] = texts[file].replace("paper-v2.3-draft", "paper-v2.5-draft")
    got = _holds(texts)
    assert got["one_label_on_every_surface"] is True
    assert got["tree_label_is_the_draft_after_the_latest_deposited_version"] is False
    early = aod.read()
    choices = aod.options(aod.facts(early, aoe._tree(ROOT)), early, "2026-11-01")
    early = aod.apply(choices["day_of_source"], early)
    got = _holds(early)
    assert got["one_day_on_every_surface"] is True
    assert got["stated_day_is_not_before_the_latest_deposited_version_s"] is False


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("arXiv:2611.41784", "arXiv:2611.99999"),
        ("version v1,", "version v2,"),
        ("names paper-v2.2:", "names paper-v2.1:"),
        ("than paper-v2.3-draft", "than the tree"),
    ],
)
def test_an_arxiv_record_named_wrongly_in_citation_cff_is_seen(old, new):
    texts = aod.read()
    choices = aod.options(aod.facts(texts, aoe._tree(ROOT)), texts)
    made = aod.apply(choices["cite_arxiv"], texts)
    one = "arxiv_records_named_are_the_lookup_s_with_its_version_and_label"
    same = "citation_cff_and_zenodo_json_name_the_same_arxiv_records"
    assert _holds(made)[one] is True and _holds(made)[same] is True
    if old not in made["CITATION.cff"]:
        pytest.skip("the lookup's record has moved; the parameters are of 2611.41784 v1")
    made["CITATION.cff"] = made["CITATION.cff"].replace(old, new)
    assert _holds(made)[one] is False
    # Named in one citation file and not the other.
    half = aod.apply({"edits": choices["cite_arxiv"]["edits"][:1]}, texts)
    assert _holds(half)[same] is False


# --- what a plan moves is found in the tree ---------------------------------------------


def test_the_records_that_carry_a_hash_are_every_file_of_the_tree_that_does():
    """The script looks in three folders and uses no git. Here git is asked for every
    tracked file that holds one of the hashes; the two lists are the same."""
    if shutil.which("git") is None:
        pytest.skip("no git")
    for name, p in _record()["plans"].items():
        for file, h in p["files"].items():
            found = subprocess.run(
                ["git", "grep", "-l", "-e", h["before_sha256"], "-e", h["before_git_blob"]],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            if found.returncode not in (0, 1):
                pytest.skip("not a git working copy")
            tracked = sorted(
                x
                for x in found.stdout.split()
                if not Path(x).name.startswith(aoe.OWN) and x != str(aoe.PAGE)
            )
            got = p["consequences"]["records_that_carry_a_hash_of_an_edited_file"][file]
            assert got == tracked, (name, file)
    day = _record()["plans"]["day_of_source"]["consequences"]
    # the build record, and the audit of the printed claims (D243), which hashes the source
    assert day["records_that_carry_a_hash_of_an_edited_file"][aoe.TEX] == [
        aoe.BUILD,
        "tests/fixtures/repro/statistical_claim_audit.json",
    ]


def test_the_consequences_of_each_plan():
    rec = _record()
    for name, p in rec["plans"].items():
        c = p["consequences"]
        assert c["edited_files_every_release_archive_packs"] == ["CITATION.cff"], name
        assert c["edited_files_in_the_dataset_listing"] == [], name
        assert c["dataset_scripts_that_carry_an_edited_text"] == [], name
        # The card's prose names the paper's source; no dataset script names a citation file.
        assert c["dataset_scripts_that_name_an_edited_file"] == (
            ["scripts/build_dataset.py"] if aoe.TEX in p["files"] else []
        ), name
        for file, tests in c["tests_that_name_an_edited_file"].items():
            assert "tests/test_availability_owner_execution.py" in tests, file
            assert all((ROOT / t).exists() for t in tests)
    cite = rec["plans"]["cite_arxiv"]["consequences"]
    assert cite["d218_findings_that_move"] == {}
    assert cite["checks_that_move"] == {}
    day = rec["plans"]["day_of_source"]["consequences"]
    assert day["d218_findings_that_move"] == {
        "draft_carries_the_day_of_the_latest_deposited_version": {"before": True, "after": False},
        "stated_day_is_the_day_of_the_last_source_change": {"before": False, "after": True},
    }


# --- the commands, by the service each reaches -------------------------------------------

NOT_IN_A_LISTED_COMMAND = (
    "arxiv",
    "zenodo",
    "gh release",
    "git tag",
    "upload",
    "publish",
    "twine",
    "--force",
    "hf ",
    "make availability\n",
    "availability-drift",
    "curl",
)


def test_the_listed_commands_reach_the_tree_and_github_and_no_other_service():
    a = _record()["actions"]
    default = a["github_default_branch"]
    assert (
        default
        == json.loads((ROOT / "artifacts/release/rehearsal.json").read_text())["github"][
            "default_branch"
        ]
    )
    for x in a["listed"]:
        assert set(x["reaches"]) <= {"tree", "github"}, x["id"]
        for command in x["commands"]:
            # Two file names carry the word and are files of the tree, not the service.
            said = command.lower()
            for file in (".zenodo.json", "tests/test_zenodo_and_bib.py"):
                assert (ROOT / file).exists()
                said = said.replace(file, "<a file of the tree>")
            for word in NOT_IN_A_LISTED_COMMAND:
                assert word not in said + "\n", (x["id"], word)
            assert not re.search(rf"push\s+\S+\s+{re.escape(default)}\b", command), x["id"]
            assert "merge" not in command and "tag" not in command.split(), x["id"]
    reach_github = [x["id"] for x in a["listed"] if "github" in x["reaches"]]
    assert reach_github == ["push_a_branch"]
    not_listed = {x["id"]: x for x in a["not_listed"]}
    for name in ("deposit_at_zenodo", "replace_or_withdraw_at_arxiv", "upload_the_dataset"):
        assert "commands" not in not_listed[name], name
    assert not_listed["replace_or_withdraw_at_arxiv"]["reaches"] == ["arxiv"]
    assert "zenodo: not known" in not_listed["tag_or_release_on_github"]["reaches"]


def test_every_listed_command_names_a_target_or_a_file_of_the_tree():
    make = (ROOT / "Makefile").read_text()
    for x in _record()["actions"]["listed"]:
        for command in x["commands"]:
            for target in re.findall(r"\bmake ([a-z-]+)", command):
                assert re.search(rf"(?m)^{target}:", make), target
            for path in re.findall(r"\b((?:scripts|tests)/[\w/.-]+\.(?:py|json|patch))", command):
                assert (ROOT / path).exists() or "<plan>" in command, path


def test_the_workflows_said_to_start_on_a_push_are_the_ones_that_do():
    on_push = _record()["actions"]["workflows_that_start_on_a_push"]
    assert on_push == ["validate.yml"]
    for path in (ROOT / ".github/workflows").glob("*.yml"):
        head = path.read_text().split("\njobs:", 1)[0]
        assert ("\n  push:" in head) is (path.name in on_push), path.name


def test_no_plan_has_a_step_at_a_service():
    """D218's options that need arXiv or Zenodo have no edit and are in no plan."""
    d218 = json.loads((ROOT / aod.RECORD).read_text())["options"]
    in_a_plan = {o for options in aoe.PLANS.values() for o in options}
    for name, option in d218.items():
        if option["needs_outside_the_tree"]:
            assert option["edits"] == [] and name not in in_a_plan, name
    assert in_a_plan == {n for n, o in d218.items() if o["edits"]}


# --- the rehearsal, the targets, the documents -------------------------------------------


def test_the_rehearsal_on_record_is_of_these_plans():
    rec = _record()
    seen, state = aoe.rehearsal_state(rec)
    assert seen is not None, "run scripts/availability_owner_rehearsal.py"
    assert state == "of these plans", "the patches moved: run the rehearsal again"
    assert set(seen["plans"]) >= set(rec["plans"])
    for name, p in seen["plans"].items():
        assert all(isinstance(v, bool) for v in p["held"].values()), name
        assert [s["stage"] for s in p["stages"]], name
    assert seen["left_the_clone"] == []


def test_the_makefile_has_the_targets():
    make = (ROOT / "Makefile").read_text()
    for target, script, flag in (
        ("availability-owner-execution", "availability_owner_execution", ""),
        ("availability-owner-execution-check", "availability_owner_execution", " --check"),
        ("availability-owner-execution-status", "availability_owner_execution", " --status"),
        ("availability-owner-rehearsal", "availability_owner_rehearsal", ""),
    ):
        assert re.search(rf"(?m)^{target}:.*\n\tuv run python scripts/{script}.py{flag}$", make), (
            target
        )
        assert target in make.split(".PHONY:", 1)[1].split("\n", 1)[0]


def test_the_documents_send_the_reader_to_the_page():
    for name in ("README.md", "llms.txt", "docs/REPRODUCE.md", str(aod.PAGE)):
        assert str(aoe.PAGE) in (ROOT / name).read_text(), name
