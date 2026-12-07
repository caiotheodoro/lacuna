"""The owner's open choices as packets (docs/DECISIONS.md D258).

`scripts/owner_decision_packets.py` writes a packet for each choice the log leaves to the
owner. These hold the record and the page to the tree, the typed words to the entries they
quote, and the scan for holders to trees made here where the answer is known. No test
makes a choice, and one holds that the script cannot.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "owner_decision_packets", ROOT / "scripts" / "owner_decision_packets.py"
)
odp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(odp)


@pytest.fixture(scope="module")
def record() -> dict:
    return odp.build()


@pytest.fixture(scope="module")
def on_file() -> dict:
    return odp.load((ROOT / odp.RECORD).read_text())


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


@pytest.fixture
def toy(tmp_path: Path) -> Path:
    """A repository with a script, a record that pins it, a record that pins that record,
    a frozen file that pins the script, a test that names it, and a release manifest."""
    root = tmp_path / "toy"
    for d in ("scripts", "tests/fixtures", "artifacts/release", "docs"):
        (root / d).mkdir(parents=True)
    script = b"print('one')\n"
    (root / "scripts/a.py").write_bytes(script)
    sha = hashlib.sha256(script).hexdigest()
    (root / "artifacts/pin.json").write_text(json.dumps({"pins": {"scripts/a.py": sha}}))
    pin_sha = hashlib.sha256((root / "artifacts/pin.json").read_bytes()).hexdigest()
    (root / "artifacts/second.json").write_text(json.dumps({"of": pin_sha}))
    (root / "docs/FROZEN.md").write_text(f"registered driver {sha}\n")
    frozen_sha = hashlib.sha256((root / "docs/FROZEN.md").read_bytes()).hexdigest()
    (root / "artifacts/past-frozen.json").write_text(json.dumps({"of": frozen_sha}))
    (root / "artifacts/blob.json").write_text(json.dumps({"blob": odp._blob_id(script)}))
    (root / "artifacts/release/manifest.json").write_text(json.dumps({"scripts/a.py": sha}))
    (root / "tests/test_a.py").write_text("PATH = 'scripts/a.py'\n")
    (root / "tests/fixtures/frozen-sha256.json").write_text(
        json.dumps({"sha256": {"docs/FROZEN.md": frozen_sha}})
    )
    (root / "untracked.json").write_text(json.dumps({"pins": sha}))
    (root / "Makefile").write_text("again: ## made again\n\ttrue\n")
    (root / "docs/DECISIONS.md").write_text(
        "# Decisions\n\n**D1. A thing (2026-01-01 UTC).** Words.\n\n"
        "- **For the owner.** Whether a.py should print two; whether it should not.\n"
    )
    _git(root, "init", "-q")
    _git(root, "add", "--all", "--", ".", ":!untracked.json")
    return root


def _toy_packet(**over) -> dict:
    p = {
        "id": "D1.1",
        "decision": 1,
        "topic": "a toy",
        "clause": "Whether a.py should print two;",
        "state": None,
        "evidence": ["docs/DECISIONS.md"],
        "options": [
            odp._leave("It prints one.", "Nothing."),
            odp._opt("two", "It prints two.", edits=("scripts/a.py",), remake=("again",)),
        ],
    }
    return p | over


# ----------------------------------------------------------------- the files on record


def test_the_record_and_the_page_are_what_this_tree_gives(record):
    assert (ROOT / odp.RECORD).read_text() == odp.dump(record), "make owner-decision-packets"
    assert (ROOT / odp.PAGE).read_text() == odp.page(record), "make owner-decision-packets"


def test_nothing_is_adopted_and_the_script_cannot_adopt(on_file):
    assert on_file["adopted"] is None and on_file["decided_by"] is None
    source = (ROOT / "scripts" / "owner_decision_packets.py").read_text()
    assert '"adopted": None' in source and '"decided_by": None' in source
    flags = sorted(re.findall(r'add_argument\(\s*"(--[a-z-]+)"', source))
    assert flags == [
        "--check",
        "--list",
        "--operator-packet",
        "--packet",
        "--status",
        "--status-json",
        "--validate-attestation",
    ]
    assert not {"--adopt", "--apply", "--sign"} & set(flags)
    writes = re.findall(r"\.write_(?:text|bytes)\(", source)
    assert len(writes) == 1, "one place writes, and it writes the record and the page"


def test_every_choice_reads_as_open_in_this_tree(on_file):
    assert [p["id"] for p in on_file["packets"] if not p["state"]["open"]] == []
    code, _ = odp.status()
    assert code == 0


def test_the_ledgers_counts_are_the_packets_and_no_named_entry_is_left_out(on_file):
    led = on_file["ledger"]
    assert led["counts_it_gives"], "D247's line for the owner gives counts"
    assert led["counts_it_gives"] == led["packets_of_those"]
    assert led["of_those_with_no_packet"] == []


def test_every_clause_is_in_the_bullet_of_its_entry_that_speaks_to_the_owner(on_file):
    log = odp.entries((ROOT / odp.LOG).read_text())
    for p in on_file["packets"]:
        bullets = [
            odp.flat(b)
            for b in log[p["decision"]].splitlines()
            if "owner" in b and p["clause"] in odp.flat(b)
        ]
        assert bullets, f"{p['id']}: the clause is not in a line that names the owner"


def test_every_packet_begins_with_leave_and_says_what_each_option_means(on_file):
    for p in on_file["packets"]:
        first, rest = p["options"][0], p["options"][1:]
        assert first["name"] == "leave" and first["means"] and not first["edits"], p["id"]
        if not rest:
            assert p["same_as"], f"{p['id']} has no option and points at no other packet"
            assert "See D" in first["means"], p["id"]
            continue
        assert first["for_the_results"], f"{p['id']}: what no change means is not said"
        for o in rest:
            assert o["means"] and o["way_back"] and o["for_the_results"], (p["id"], o["name"])


def test_a_packet_that_only_points_points_at_one_that_has_options(on_file):
    by_id = {p["id"]: p for p in on_file["packets"]}
    for p in on_file["packets"]:
        if len(p["options"]) == 1:
            named = re.findall(r"D[0-9]+\.[0-9]+", p["options"][0]["means"])
            assert named and all(len(by_id[n]["options"]) > 1 for n in named), p["id"]
            assert set(named) <= set(p["same_as"]), p["id"]


def test_the_typed_words_hold_no_figure_but_a_decision_number_or_a_section(on_file):
    for p in on_file["packets"]:
        for o in p["options"]:
            for key in ("means", "way_back", "for_the_results", "outside_the_tree"):
                text = re.sub(r"D[0-9]+(\.[0-9]+)?", "", o[key])
                text = re.sub(r"(section|Section|part|rule|Rule|study) [0-9]+", "", text)
                text = re.sub(r"`[^`]*`", "", text)
                assert not re.search(r"[0-9]", text), (p["id"], o["name"], key, text)


def test_no_option_is_called_better(on_file):
    words = re.compile(r"\b(recommend(ed|s)?|should choose|best|prefer(red|able)?)\b", re.I)
    for p in on_file["packets"]:
        for o in p["options"]:
            for key in ("means", "way_back", "for_the_results", "outside_the_tree"):
                found = words.search(o[key])
                assert not found or "not a recommendation" in o[key], (p["id"], o["name"])
    page = (ROOT / odp.PAGE).read_text()
    assert "**Nothing here is decided, ranked or recommended.**" in page


def test_the_one_option_that_edits_a_frozen_file_says_so(on_file):
    hits = [
        (p["id"], o["name"], o["for_the_results"])
        for p in on_file["packets"]
        for o in p["options"]
        if o["edits_a_frozen_file"]
    ]
    assert [h[:2] for h in hits] == [("D207.1", "A_unseal_and_apply")]
    assert "frozen" in hits[0][2] and "owner's alone" in hits[0][2]


def test_the_driver_is_not_frozen_and_a_frozen_registration_holds_its_hash(on_file):
    p = next(p for p in on_file["packets"] if p["id"] == "D241.2")
    o = p["options"][1]
    assert o["edits"] == ["scripts/rig_run.py"] and o["edits_a_frozen_file"] == []
    assert "docs/PREREG-STUDY5.md" in o["frozen_holders"]
    assert "frozen registration" in o["for_the_results"]
    rigs = sorted(
        f"tests/fixtures/repro/{f.name}"
        for f in (ROOT / "tests/fixtures/repro").glob("rig_smoke*.json")
    )
    assert rigs and set(rigs) <= set(o["holders"]["scripts/rig_run.py"])


def test_the_scan_agrees_with_what_two_other_records_found_by_their_own_code(on_file):
    """D227's record lists the records that carry a hash of the paper's source, and D234's
    the scripts each listing record pins. Neither shares code with this scan."""
    by_id = {p["id"]: p for p in on_file["packets"]}
    theirs = by_id["D218.3"]["package"]["read_from_the_record"][
        "records_that_carry_a_hash_of_an_edited_file"
    ]
    ours = by_id["D218.3"]["options"][1]["holders"]
    for rel, records in theirs.items():
        assert set(records) <= set(ours[rel]), rel
    audit = json.loads((ROOT / "artifacts/robustness/two-list-profile-peak-audit.json").read_text())
    pinned = audit["surfaces"]["scripts_each_record_pins_by_hash"]
    holders = by_id["D234.1"]["options"][1]["holders"]["scripts/two_list_exact_coverage.py"]
    assert sum("scripts/two_list_exact_coverage.py" in v for v in pinned.values()) <= len(holders)


def test_the_page_is_a_compact_ballot_naming_every_packet_in_dependency_order(on_file):
    page = (ROOT / odp.PAGE).read_text()
    order = on_file["order_of_reading"]
    assert sorted(order) == sorted(p["id"] for p in on_file["packets"])
    assert len(page.encode()) <= odp.COMPACT_PAGE_BYTE_CAP
    assert odp.ATTESTATION_VERSION in page
    rows = [line for line in page.splitlines() if re.match(r"^[0-9]+\. D[0-9]", line)]
    assert len(rows) == len(on_file["packets"])
    by_id = {p["id"]: p for p in on_file["packets"]}
    rows_by_id = {}
    for i, (row, pid) in enumerate(zip(rows, order, strict=True), 1):
        p = by_id[pid]
        rows_by_id[pid] = row
        assert row.startswith(f"{i}. {pid} {p['topic']}: {p['clause']} => ")
        assert "/".join(o["name"] for o in p["options"]) in row
        for w in p["waits_for"]:
            assert order.index(w) < order.index(pid), (pid, w)
    assert rows_by_id["D207.1"].endswith("[F]")
    assert "[f same=D229.1]" in rows_by_id["D241.2"]
    assert "[X after=D218.3 same=D222.4,D233.2]" in rows_by_id["D243.2"]
    assert "Holds a hash of" not in page and "###" not in page
    index = on_file["owner_review_index"]
    positions = {pid: i + 1 for i, pid in enumerate(order)}
    for row in index["dependency_ordering"]["rows"]:
        assert row["order_position"] == positions[row["id"]]
        assert all(positions[w] < positions[row["id"]] for w in row["waits_for"])
    for group in {tuple(row["alias_group"]) for row in index["dependency_ordering"]["rows"]}:
        places = sorted(positions[pid] for pid in group)
        assert places == list(range(places[0], places[0] + len(places)))
    assert "`same=` rows are adjacent for de-duplication" in page
    assert "Outside-ballot owner-line index " in page


def test_the_record_copies_nothing_a_release_holder_writes(on_file):
    """The defect D239 corrected in D227's record: a value of `artifacts/release/`.

    The compressed envelope's own payload hashes are metadata about the representation,
    so the invariant is asked of the uncompressed record they losslessly carry (D279).
    """
    text = json.dumps(on_file, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    assert "artifacts/release/" not in text.replace('"artifacts/release/*"', "").replace(
        "artifacts/release/ is written again", ""
    )
    assert not re.search(r"[0-9a-f]{40}", text), "no hash and no commit id is in the record"
    assert not re.search(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}T", text), "no time is in the record"


def test_the_makefile_has_the_targets_and_validate_does_not_need_them():
    make = (ROOT / "Makefile").read_text()
    for t in ("owner-decision-packets", "owner-decision-packets-check", "owner-decision-status"):
        assert re.search(rf"(?m)^{t}: ## ", make), t
        assert re.search(rf"(?m)^\.PHONY:.*\b{t}\b", make), t


def test_the_owner_review_index_copies_every_unpacketed_owner_line_exactly(on_file):
    log = odp.entries((ROOT / odp.LOG).read_text())
    index = on_file["owner_review_index"]
    rows = index["unpacketed_owner_line_entries"]
    expected = odp.later_with_a_line_for_the_owner(log, on_file["packets"])
    assert [row["decision"] for row in rows] == expected
    packet_decisions = {p["decision"] for p in on_file["packets"]}
    for row in rows:
        entry = log[row["decision"]]
        lines = [line.strip() for line in entry.splitlines() if odp._OWNER_BULLET.match(line)]
        assert row["owner_lines"] == lines
        assert row["owner_review"] == odp.owner_review_of(entry)
        assert row["choice_state"] == "not_machine_judged"
        assert row["no_packet_or_options_inferred"] is True
        assert row["citations_are_references_not_dependencies"] is True
        cited = odp.owner_line_citations("\n".join(lines))
        assert row["cites_decisions"] == [f"D{n}" for n in cited]
        assert row["packet_decisions_cited"] == [f"D{n}" for n in cited if n in packet_decisions]
    coverage = index["coverage"]
    with_owner = [n for n in sorted(log) if n > odp.LEDGER + 1 and odp.owner_bullet_lines(log[n])]
    assert coverage["entries_after_D248_scanned"] == len([n for n in log if n > odp.LEDGER + 1])
    assert coverage["entries_with_exact_owner_line"] == len(with_owner)
    assert coverage["entries_with_exact_owner_line_and_no_packet"] == len(rows)
    assert coverage["complete_for_exact_owner_bullet_pattern"] is True


# ----------------------------------------------------------------- governance, as data


def test_owner_review_adoption_and_rollback_are_machine_readable(on_file):
    gov = on_file["governance"]
    review = gov["owner_review"]
    assert review["status"] == "all_packet_entries_explicitly_owner_unread"
    assert review["without_an_exact_unread_mark"] == []
    assert gov["adoption_boundaries"]["authority"] == "the owner alone"
    assert gov["adoption_boundaries"]["no_adoption_mechanism_exists"] is True
    assert gov["attestation_schema"]["shape_valid_is_not_true_or_authorized"] is True
    kinds = set()
    for p in on_file["packets"]:
        assert p["owner_review"]["status"] == "explicitly_owner_unread"
        assert p["owner_review"]["mark"] in odp.OWNER_UNREAD_MARKS
        assert set(p["authorization"]) == {"frozen_edit_owner_alone", "waits"}
        for o in p["options"]:
            assert o["rollback"]["kind"] in {
                "no_change_to_roll_back",
                "not_laid_out",
                "git_revert_plus_named_regeneration",
                "git_revert",
                "recorded_text_only",
            }
            assert "automatic" not in o["rollback"] and "rehearsed" not in o["rollback"]
            kinds.add(o["rollback"]["kind"])
    assert "git_revert_plus_named_regeneration" in kinds and "git_revert" in kinds
    first = next(p for p in on_file["packets"] if p["id"] == "D241.1")
    assert first["options"][1]["rollback"]["kind"] == "git_revert"
    frozen = next(p for p in on_file["packets"] if p["id"] == "D207.1")
    assert frozen["authorization"]["frozen_edit_owner_alone"] is True


def test_status_json_is_machine_readable_and_reports_no_script_adoption():
    status = odp.status_record()
    assert status["schema"] == "lacuna-owner-status/2"
    assert status["machine_readable"] is True and status["writes_nothing"] is True
    assert status["none_adopted"] is True
    assert status["prose_adoption_not_machine_judged"] is True
    assert "entries_after_the_packet_ledger_with_an_owner_line_and_no_packet" in status
    assert all("later_entries_citing_decision" in p for p in status["packets"])
    assert status["owner_review"]["status"] == "all_packet_entries_explicitly_owner_unread"
    assert all(p["open"] is True for p in status["packets"])
    assert all(
        p["authorization"]["frozen_edit_owner_alone"] is False
        for p in status["packets"]
        if p["id"] != "D207.1"
    )
    index = status["owner_review_index"]
    assert index["coverage"]["complete_for_exact_owner_bullet_pattern"] is True
    assert index["no_choice_or_dependency_is_inferred_from_prose"] is True
    assert all(
        row["choice_state"] == "not_machine_judged"
        for row in index["unpacketed_owner_line_entries"]
    )
    assert all(index["dependency_ordering_checks"].values())
    evidence = status["attestation_evidence"]
    assert evidence["schema"] == "lacuna-owner-attestation-evidence/1"
    assert evidence["status_only_not_written_to_the_packet_record"] is True
    assert evidence["adopted"] is False and evidence["signed"] is False


def _shape_vector() -> dict:
    """A synthetic schema vector only: not an attestation, adoption or signature."""
    record = (ROOT / odp.RECORD).read_bytes()
    decision = max(odp.entries((ROOT / odp.LOG).read_text()))
    return {
        "schema": odp.ATTESTATION_VERSION,
        "packet_id": "D241.1",
        "option": "leave",
        "owner": "synthetic owner test vector",
        "statement": odp.ATTESTATION_STATEMENT,
        "decision_entry": f"D{decision}",
        "record_sha256": hashlib.sha256(record).hexdigest(),
        "date_utc": "2026-12-05",
        "rollback_read": True,
        "signature": None,
    }


def test_attestation_shape_check_accepts_only_the_schema_and_never_adopts():
    good = _shape_vector()
    assert odp.validate_attestation(good) == []
    report = odp.attestation_report(good)
    assert report["schema"] == "lacuna-owner-attestation-check/2"
    assert report["shape_valid"] is True
    assert report["shape_valid_means_reviewed_or_authorized"] is False
    assert report["adopted"] is False and report["signed"] is False
    entry = report["entry_evidence"]
    assert entry["schema"] == "lacuna-owner-attestation-entry-evidence/1"
    assert entry["decision_entry_exists"] is True
    assert entry["decision_entry_after_packet_entry"] is True
    assert entry["these_are_evidence_not_shape_requirements"] is True
    assert entry["prose_evidence_is_not_identity_review_or_authorization"] is True
    older = good | {"decision_entry": "D207"}
    older_report = odp.attestation_report(older)
    assert older_report["shape_valid"] is True, "cross-references are not shape rules"
    assert older_report["entry_evidence"]["decision_entry_after_packet_entry"] is False
    assert "not after the packet's entry" in " ".join(older_report["entry_evidence"]["warnings"])
    for key, value in [
        ("statement", "owner-approved"),
        ("option", "not-an-option"),
        ("packet_id", "D999.1"),
        ("record_sha256", "0" * 64),
        ("rollback_read", False),
        ("signature", "signed-by-test"),
    ]:
        bad = good | {key: value}
        assert odp.validate_attestation(bad), key
        assert odp.attestation_report(bad)["adopted"] is False
    assert odp.validate_attestation(good | {"unexpected": True})
    assert odp.validate_attestation([]) == ["the attestation is not a JSON object"]


def test_operator_packet_is_exact_read_only_and_carries_the_stopping_rule(on_file):
    p = next(p for p in on_file["packets"] if p["id"] == "D241.1")
    text = odp.operator_packet_text(p)
    assert f"--operator-packet {p['id']}" in text
    assert "--validate-attestation FILE" in text
    assert "No command of this script applies an option." in text
    assert "A shape-valid attestation alone is not authorization." in text
    assert "owner authorization required: yes" in text
    assert "--adopt" not in text and "--apply" not in text and "--sign" not in text


# ----------------------------------------------------------------- the scan, on a toy


def test_on_a_toy_the_scan_finds_the_pins_and_only_them(toy):
    tree = odp.Tree(toy)
    assert tree.holders("scripts/a.py") == [
        "artifacts/blob.json",
        "artifacts/pin.json",
        "docs/FROZEN.md",
        "untracked.json",
    ], "by SHA-256 and by blob id; not the release manifest; an untracked file git sees"
    assert tree.further(["scripts/a.py"]) == ["artifacts/second.json"], (
        "a holder of a holder is found, and the walk does not pass the frozen file"
    )
    assert tree.readers("scripts/a.py") == ["tests/test_a.py"]


def test_a_compressed_envelope_is_a_holder_by_its_exact_payload(toy):
    sha = hashlib.sha256((toy / "scripts/a.py").read_bytes()).hexdigest()
    rel = "artifacts/packed.json"
    (toy / rel).write_text(odp.egp.dumps_compressed({"pins": {"scripts/a.py": sha}}))
    assert rel in odp.Tree(toy).holders("scripts/a.py")
    packed = odp.egp.load_compressed_json((toy / rel).read_text(), rel)
    assert packed["pins"]["scripts/a.py"] == sha


def test_attestation_evidence_scans_top_level_documents_and_never_adopts(toy):
    obj = {"schema": odp.ATTESTATION_VERSION, "packet_id": "D1.1"}
    (toy / "attestation.json").write_text(json.dumps(obj))
    (toy / "packed-attestation.json").write_text(odp.egp.dumps_compressed(obj))
    (toy / "nested.json").write_text(json.dumps({"nested": obj}))
    evidence = odp.attestation_evidence(toy, odp.Tree(toy))
    rows = {row["file"]: row for row in evidence["files_with_attestation_schema"]}
    assert sorted(rows) == ["attestation.json", "packed-attestation.json"]
    assert evidence["none_found"] is False
    for row in rows.values():
        assert row["shape_valid"] is False, "the toy has no current packet record to pin"
        assert row["counts_as_owner_review_or_authorization"] is False
        assert row["adopted"] is False and row["signed"] is False


def test_attestation_evidence_of_an_empty_tree_is_absence_in_this_tree_only(toy):
    evidence = odp.attestation_evidence(toy, odp.Tree(toy))
    assert evidence["files_with_attestation_schema"] == []
    assert evidence["none_found"] is True
    assert "does not prove" in evidence["none_found_means"]
    assert evidence["adopted"] is False and evidence["signed"] is False


def test_an_ignored_untracked_file_is_not_a_holder_but_a_visible_one_is(toy):
    """D273's registration gap, in small: before `git add`, the record that pins the
    script is in the scan; a file git does not see is not."""
    assert "untracked.json" in odp.Tree(toy).holders("scripts/a.py")
    (toy / ".gitignore").write_text("ignored.json\n")
    sha = hashlib.sha256((toy / "scripts/a.py").read_bytes()).hexdigest()
    (toy / "ignored.json").write_text(json.dumps({"pins": sha}))
    assert "ignored.json" not in odp.Tree(toy).holders("scripts/a.py")


def test_an_untracked_record_is_scanned_before_staging_and_working_copy_bytes_win(toy):
    rel = "tests/fixtures/repro/rig_smoke_untracked.json"
    sha = hashlib.sha256((toy / "scripts/a.py").read_bytes()).hexdigest()
    path = toy / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"of": sha}))
    before = odp.Tree(toy).holders("scripts/a.py")
    assert rel in before
    _git(toy, "add", "--", rel)
    assert odp.Tree(toy).holders("scripts/a.py") == before
    path.write_text(json.dumps({"of": "0" * 64}))
    assert rel not in odp.Tree(toy).holders("scripts/a.py")


def test_on_a_toy_an_edit_moves_the_holders_and_the_packet_follows(toy):
    rec = odp.build(toy, [_toy_packet()])
    o = rec["packets"][0]["options"][1]
    assert o["frozen_holders"] == ["docs/FROZEN.md"]
    assert o["holders"]["scripts/a.py"]
    (toy / "scripts/a.py").write_text("print('two')\n")
    after = odp.build(toy, [_toy_packet()])["packets"][0]["options"][1]
    assert after["holders"]["scripts/a.py"] == [] and after["frozen_holders"] == []


@pytest.mark.parametrize(
    "over, says",
    [
        ({"clause": "Whether a.py should print three;"}, "does not hold the clause"),
        ({"decision": 2, "id": "D2.1"}, "no entry D2"),
        ({"id": "D9.1"}, "is not a packet of D1"),
        ({"evidence": ["docs/GONE.md"]}, "is not in the tree"),
        ({"waits_for": ["D1.7"]}, "which is no other packet"),
        (
            {"options": [odp._opt("two", "It prints two.", edits=("scripts/a.py",))]},
            "the first option is not",
        ),
        (
            {"options": [odp._leave("x"), odp._opt("two", "y", edits=("scripts/b.py",))]},
            "scripts/b.py is not in the tree",
        ),
        (
            {"options": [odp._leave("x"), odp._opt("two", "y", remake=("never",))]},
            "no target never",
        ),
    ],
)
def test_a_packet_the_tree_does_not_bear_out_stops_the_script(toy, over, says):
    with pytest.raises(odp.PacketError, match=says):
        odp.build(toy, [_toy_packet(**over)])


def test_two_packets_that_wait_for_each_other_stop_the_script(toy):
    a = _toy_packet(waits_for=["D1.2"])
    b = _toy_packet(id="D1.2", clause="whether it should not.", waits_for=["D1.1"])
    with pytest.raises(odp.PacketError, match="in a ring"):
        odp.build(toy, [a, b])


def test_alias_rows_are_grouped_without_making_aliases_hard_dependencies():
    target = _toy_packet(same_as=["D1.3"])
    independent = _toy_packet(id="D1.2", clause="whether it should not.")
    pointer = _toy_packet(
        id="D1.3",
        clause="whether a.py should print two;",
        options=[odp._leave("See D1.1.")],
        same_as=["D1.1"],
    )
    order = odp.order_of_reading([target, independent, pointer])
    assert order == ["D1.1", "D1.3", "D1.2"]
    evidence = odp.dependency_ordering([target, independent, pointer], order)
    assert evidence["checks"]["same_as_groups_are_contiguous"] is True
    rows = {row["id"]: row for row in evidence["rows"]}
    assert rows["D1.3"]["pointer_only"] is True
    assert rows["D1.3"]["waits_for"] == []
    assert rows["D1.3"]["display_waits_added_by_alias_grouping"] == []


def test_alias_group_display_waits_are_reported_apart_from_hard_dependencies():
    target = _toy_packet(same_as=["D1.2"], waits_for=["D1.3"])
    pointer = _toy_packet(
        id="D1.2",
        clause="whether a.py should print two;",
        options=[odp._leave("See D1.1.")],
        same_as=["D1.1"],
    )
    dependency = _toy_packet(id="D1.3", clause="whether it should not.")
    packets = [target, pointer, dependency]
    order = odp.order_of_reading(packets)
    assert order == ["D1.3", "D1.1", "D1.2"]
    rows = {row["id"]: row for row in odp.dependency_ordering(packets, order)["rows"]}
    assert rows["D1.2"]["waits_for"] == []
    assert rows["D1.2"]["display_waits_added_by_alias_grouping"] == ["D1.3"]
    assert rows["D1.1"]["display_waits_added_by_alias_grouping"] == []
    assert rows["D1.1"]["transitive_waits_for"] == ["D1.3"]


def test_a_packet_cannot_both_wait_for_and_alias_another_packet():
    a = _toy_packet(same_as=["D1.2"], waits_for=["D1.2"])
    b = _toy_packet(id="D1.2", clause="whether it should not.")
    with pytest.raises(odp.PacketError, match="both waits for and aliases"):
        odp.order_of_reading([a, b])


def test_a_choice_that_is_made_reads_as_not_open(toy):
    (toy / "adoption.json").write_text(json.dumps({"adopted": []}))
    spec = {"file": "adoption.json", "key": "adopted", "open_when": []}
    assert odp.read_state(toy, spec)["open"] is True
    (toy / "adoption.json").write_text(json.dumps({"adopted": ["cite_arxiv"]}))
    assert odp.read_state(toy, spec)["open"] is False
    (toy / "notes.py").write_text('OWNER_CHOICE: str | None = "send-ref"\n')
    const = {"constant": "notes.py", "name": "OWNER_CHOICE", "open_when": "None"}
    assert odp.read_state(toy, const)["open"] is False
    (toy / "notes.py").write_text("OWNER_CHOICE: str | None = None\n")
    assert odp.read_state(toy, const)["open"] is True
    with pytest.raises(odp.PacketError):
        odp.read_state(toy, {"file": "adoption.json", "key": "absent", "open_when": None})


def test_where_git_cannot_list_the_files_nothing_is_reported(tmp_path):
    with pytest.raises(odp.PacketError, match="git could not list"):
        odp.visible(tmp_path)


def test_the_ledgers_line_is_read_with_its_ranges():
    line = (
        "**D5. x.**\n- **For the owner.** The choices they put are theirs: D3 (three), "
        "D4 (two). The choices of D1, D2 and D7 to D9 are still open.\n"
    )
    assert odp.ledger_counts(line) == {3: 3, 4: 2}
    assert odp.ledger_still_open(line) == [1, 2, 7, 8, 9]
    assert odp.owner_line_citations("D249 to D258, and D260") == list(range(249, 259)) + [260]


def test_a_later_entry_with_a_line_for_the_owner_and_no_packet_is_named(on_file):
    """The packets were typed from the log as it stood at the ledger's entry. An entry
    written since that leaves a choice is on no page here, and nothing said so (D270)."""
    after = odp.LEDGER + 2
    log = {
        odp.LEDGER: "**D0. the ledger.**\n- **For the owner.** before the line: not asked\n",
        after: "**D0. one.**\n- **For the owner.** Whether a thing.\n",
        after + 1: "**D0. two.**\n- **Why.** For the owner. In a sentence, not a line.\n",
        after + 2: "**D0. three.**\n- **The owner's part.** To say.\n",
        after + 3: "**D0. four.**\n- **For the owner.** It has a packet.\n",
    }
    packets = [{"decision": after + 3}]
    assert odp.later_with_a_line_for_the_owner(log, packets) == [after, after + 2]
    assert odp.later_with_a_line_for_the_owner(log, [{"decision": n} for n in log]) == []

    here = odp.entries((ROOT / odp.LOG).read_text())
    named = odp.later_with_a_line_for_the_owner(here, on_file["packets"])
    _, lines = odp.status()
    said = [ln for ln in lines if "with a line for the owner and no packet here" in ln]
    assert len(said) == (1 if named else 0)
    for n in named:
        assert re.search(rf"\bD{n}\b", said[0])
    # Naming them is not a verdict on any choice: the exit code is the packets' alone.
    assert odp.status()[0] == 0
    page = odp.page(on_file)
    assert "Outside-ballot owner-line index " in page
    for n in named:
        assert re.search(rf"\bD{n}\b", page)
    assert "no choice or dependency inferred" in page


def test_the_writer_refuses_a_compact_page_above_the_byte_cap(monkeypatch, on_file):
    monkeypatch.setattr(odp, "build", lambda: on_file)
    monkeypatch.setattr(odp, "page", lambda record: "x" * 2)
    monkeypatch.setattr(odp, "COMPACT_PAGE_BYTE_CAP", 1)
    assert odp.main(["--check"]) == 1
