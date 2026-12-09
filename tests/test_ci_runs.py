"""Hosted-run records, their generated page, and the prose-citation gate.

The tree check reads no network; fixtures and negative controls hold records internally
consistent and prose to recorded runs."""

from __future__ import annotations

import copy
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ci_runs as cr  # noqa: E402

GREEN = 46649753505
RED = 46640853134

pytestmark = pytest.mark.skipif(
    not cr.RECORDS.is_dir(), reason="this copy of the tree has no record of a CI run"
)


@pytest.fixture(scope="module")
def records() -> dict[int, dict]:
    return cr.load_records()


@pytest.fixture(scope="module")
def known(records) -> dict[int, dict]:
    # What `prose_problems` reads by default: the observations at a holder too (D201).
    return cr.load_legacy() | cr.load_observations() | records


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("the check asked the network")

    monkeypatch.setattr(cr.urllib.request, "build_opener", refuse)
    monkeypatch.setattr(cr.urllib.request, "urlopen", refuse)


# the tree as it is


def test_the_tree_passes_the_check():
    assert cr.check() == []


def test_every_record_agrees_with_itself(records):
    assert records and -1 not in records
    for run_id, record in records.items():
        assert cr.record_problems(run_id, record) == []


def test_the_two_accepted_wave27_lane_reds_are_recorded(records):
    wanted = {
        48136871932: (
            "hillclimb/w27/lacuna-ownerreview-adoption-governance-byteminimal",
            "3f09061dbd21ec85af3be9476818ab42550cd7b2",
        ),
        48145663629: (
            "hillclimb/w27/lacuna-HEAVY_ALLOWED-w26integrated-serial-ordinarygate",
            "fc2777c8bad6b184a8ca1a4b8752853116bec1ec",
        ),
    }
    for run_id, (branch, commit) in wanted.items():
        rec = records[run_id]
        assert rec["run"]["conclusion"] == "failure"
        assert (rec["run"]["branch"], rec["run"]["commit"]) == (branch, commit)
        assert rec["totals"]["failed"] > 0


def test_a_green_run_is_recorded_whole(records):
    rec = records[GREEN]
    t = rec["totals"]
    assert rec["run"]["conclusion"] == "success"
    assert [j["conclusion"] for j in rec["jobs"]] == ["success"] * len(rec["jobs"])
    assert len(rec["shares"]) == 4 and t["failed"] == 0
    assert t["passed"] + t["skipped"] == t["collected"] == t["tests"]
    closing = next(j for j in rec["jobs"] if j["name"] == "validate")["lines"]["test_shares"]
    assert closing == (
        f"TEST SHARES: PASS ({t['passed']} passed, {t['skipped']} skipped, all "
        f"{t['collected']} collected, each run once, in 4 shares)"
    )
    gate = [j["lines"]["mutation_gate"] for j in rec["jobs"] if "mutation_gate" in j["lines"]]
    assert len(gate) == 1 and " 0 skipped, " in gate[0]


def test_every_share_job_of_every_record_names_its_report(records):
    for rec in records.values():
        for share in rec["shares"]:
            assert len(share["report_sha256"]) == 64
            assert share["artifact"]["digest"].startswith("sha256:")


def test_the_page_is_what_the_records_give(records):
    assert cr.PAGE.read_text() == cr.page(records)


def test_the_older_file_agrees_with_the_records_of_its_runs(records):
    legacy = cr.load_legacy()
    both = sorted(set(legacy) & set(records))
    assert both, "no run is in both files"
    for run_id in both:
        assert cr.legacy_problems(run_id, legacy[run_id], records[run_id]) == []
    moved = copy.deepcopy(legacy[both[0]])
    moved["jobs"][0]["wall_s"] += 1
    assert cr.legacy_problems(both[0], moved, records[both[0]])


def test_no_record_holds_a_key_or_a_machine_name(records):
    for path in sorted(cr.RECORDS.glob("*.json")):
        raw = path.read_text()
        text = json.dumps(cr.load_record_text(raw, str(path)), sort_keys=True)
        for word in ("Bearer", "ghp_", "github_pat_", "runner_name", "/home/"):
            assert word not in text, (path.name, word)


def test_record_routing_is_structural_not_substring():
    # A plain record whose log text incidentally names a compressed schema string
    # is plain JSON; only a top-level compressed `schema` routes to decompression.
    plain = json.dumps(
        {"schema": "lacuna-ci-run/1", "note": "log mentions lacuna-compressed-json/1"}
    )
    assert cr.load_record_text(plain, "probe")["schema"] == "lacuna-ci-run/1"
    plain_ordered = json.dumps(
        {"schema": "lacuna-ci-run/1", "note": "mentions lacuna-ordered-compressed-json/1"}
    )
    assert cr.load_record_text(plain_ordered, "probe")["schema"] == "lacuna-ci-run/1"
    compressed = cr.dump_compressed({"schema": "lacuna-ci-run/1", "jobs": []})
    assert cr.load_record_text(compressed, "probe")["schema"] == "lacuna-ci-run/1"


# a record that is wrong


def _wall(rec):
    rec["jobs"][0]["wall_s"] += 1


def _total(rec):
    rec["totals"]["share_job_wall_s_max"] += 1


def _line(rec):
    job = next(j for j in rec["jobs"] if j["name"] == "tests (share 1)")
    job["lines"]["pytest"] = job["lines"]["pytest"].replace("558 passed", "559 passed")


def _pytest_s(rec):
    rec["jobs"][0]["pytest_wall_s"] -= 100


def _failed_test(rec):
    share = rec["shares"][0]
    share["failed"].append("tests/test_x.py::test_y")
    share["passed"] -= 1


def _failed_job(rec):
    rec["jobs"][-1]["conclusion"] = "failure"


def _closing(rec):
    job = next(j for j in rec["jobs"] if j["name"] == "validate")
    job["lines"]["test_shares"] = job["lines"]["test_shares"].replace("1960", "1961")


def _no_closing(rec):
    del next(j for j in rec["jobs"] if j["name"] == "validate")["lines"]


def _second_validate(rec):
    rec["jobs"].append(copy.deepcopy(next(j for j in rec["jobs"] if j["name"] == "validate")))


def _share_gone(rec):
    rec["shares"].pop()
    rec["totals"] = cr.totals(rec)


def _collection(rec):
    rec["shares"][1]["collected_sha256"] = "0" * 64


def _outcomes(rec):
    rec["shares"][2]["passed"] += 1


def _commit(rec):
    rec["run"]["commit"] = rec["run"]["commit"][:7]


def _other_run(rec):
    rec["run"]["id"] += 1


def _exit(rec):
    rec["shares"][3]["exit"] = 1


def _what(rec):
    rec["what"] += " And it was fast."


def _gate_line(rec):
    job = next(j for j in rec["jobs"] if "mutation_gate" in j.get("lines", {}))
    del job["lines"]["mutation_gate"]


def _schema(rec):
    rec["schema"] = "lacuna-ci-run/0"


def _extra_key(rec):
    rec["note"] = "not in the schema"


def _repository(rec):
    rec["repository"] = "someone-else/lacuna"


def _workflow(rec):
    rec["workflow"] = "validate.yml"


def _artifact_time(rec):
    rec["shares"][0]["artifact"]["created"] = "2000-01-01T00:00:00Z"


def _artifact_name(rec):
    rec["shares"][0]["artifact"]["name"] = "test-share-1"


def _artifact_digest(rec):
    rec["shares"][0]["artifact"]["digest"] = rec["shares"][0]["artifact"]["digest"].upper()


def _artifact_bytes(rec):
    rec["shares"][0]["artifact"]["bytes"] = 0


def _artifact_id(rec):
    rec["shares"][1]["artifact"]["id"] = rec["shares"][0]["artifact"]["id"]


WRONG = [
    _wall, _total, _line, _pytest_s, _failed_test, _failed_job, _closing, _no_closing,
    _second_validate, _share_gone, _collection, _outcomes, _commit, _other_run, _exit, _what,
    _gate_line, _schema, _extra_key, _repository, _workflow,
    _artifact_time, _artifact_name, _artifact_digest, _artifact_bytes, _artifact_id,
]  # fmt: skip


@pytest.mark.parametrize("change", WRONG, ids=lambda f: f.__name__.strip("_"))
def test_a_record_that_does_not_agree_with_itself_is_refused(records, change):
    rec = copy.deepcopy(records[GREEN])
    change(rec)
    assert cr.record_problems(GREEN, rec), change.__name__


def test_a_red_run_called_a_success_is_refused(records):
    rec = copy.deepcopy(records[RED])
    assert rec["run"]["conclusion"] == "failure" and rec["totals"]["failed"] > 0
    rec["run"]["conclusion"] = "success"
    assert cr.record_problems(RED, rec)


def test_a_validate_record_without_checkable_closing_composition_is_refused(records):
    """A job called a success over shares must show the line it passed on. A job that
    failed before its share check has no such line, and the record of that red is kept:
    refusing it would make a lint-stage red unrecordable (run 48232680245 is one)."""
    for mutate, want in (
        (lambda v: v["lines"].pop("test_shares"), "no closing test-shares line"),
        (lambda v: v.__setitem__("log", "not read: HTTP 410"), "log was not read"),
    ):
        rec = copy.deepcopy(records[GREEN])
        mutate(next(j for j in rec["jobs"] if j["name"] == "validate"))
        assert any(want in x for x in cr.record_problems(GREEN, rec))

        rec = copy.deepcopy(records[RED])
        mutate(next(j for j in rec["jobs"] if j["name"] == "validate"))
        assert not any(want in x for x in cr.record_problems(RED, rec))

    rec = copy.deepcopy(records[RED])
    validate = next(j for j in rec["jobs"] if j["name"] == "validate")
    validate["lines"]["test_shares"] = "TEST SHARES: FAIL (0 found)"
    assert any("neither the pass nor the fail form" in x for x in cr.record_problems(RED, rec))


# reading the host's files


def test_a_log_is_read_for_its_lines():
    log = "\n".join(
        [
            "\ufeff2026-12-01T12:48:08.9661001Z ##[group]Runner Image",
            "2026-12-01T12:48:08.9661532Z Image: ubuntu-26.04",
            "2026-12-01T12:48:08.9662359Z Version: 20261122.9.1",
            "2026-12-01T12:48:17.2715590Z Using CPython 3.11.18",
            "2026-12-01T12:53:05.1Z dataset mutation tests, run in shares: 499 passed, 0 skipped, "
            "all 499 collected, in 4 shares, 178 s",
            "2026-12-01T12:53:05.6Z \x1b[32m5 passed, 1 skipped, 7 deselected in 2.50s\x1b[0m",
            "2026-12-01T12:53:06.0Z TEST SHARES: FAIL (2 found)",
        ]
    )
    assert cr.read_log(log) == {
        "image": "ubuntu-26.04",
        "image_version": "20261122.9.1",
        "python": "3.11.18",
        "lines": {
            "mutation_gate": "dataset mutation tests, run in shares: 499 passed, 0 skipped, "
            "all 499 collected, in 4 shares, 178 s",
            "pytest": "5 passed, 1 skipped, 7 deselected in 2.50s",
            "test_shares": "TEST SHARES: FAIL (2 found)",
        },
    }


def test_the_closing_line_may_carry_skip_causes():
    line = (
        "TEST SHARES: PASS (10 passed, 2 skipped, all 12 collected, each run once, "
        "in 4 shares; skip causes: package 1, other 1, unknown 0)"
    )
    assert cr._CLOSING.match(line).groups() == ("10", "2", "12", "4")
    assert cr._CLOSING.match(
        "TEST SHARES: PASS (10 passed, 2 skipped, all 12 collected, each run once, in 4 shares)"
    )
    assert cr._CLOSING.match(
        "TEST SHARES: PASS (10 passed, 2 skipped, all 12 collected, each run once, "
        "in 4 shares; commit 278115895304 strict-clean; skip causes: package 1, other 1, unknown 0)"
    )
    assert cr._CLOSING.match(
        "TEST SHARES: PASS (10 passed, 2 skipped, all 12 collected, each run once, "
        "in 4 shares; commit unbound legacy)"
    )
    assert cr._CLOSING.match(
        "TEST SHARES: PASS (10 passed, 2 skipped, all 12 collected, each run once, "
        "in 4 shares; commit 278115895304 strict-endpoint-clean)"
    )


def test_artifact_report_composition_is_exact():
    assert cr.artifact_report_match("test-share-2", "share-2.json", 2)
    for row in [
        ("test-share-1", "share-2.json", 2),
        ("test-share-2", "share-1.json", 2),
        ("test-share-2", "share-2.json", 1),
    ]:
        assert not cr.artifact_report_match(*row)


def test_a_report_is_reduced_to_counts_sums_and_names():
    body = {
        "version": 1,
        "shard": {"index": 1, "count": 2},
        "by": "file",
        "finished": True,
        "exitstatus": 1,
        "collected": ["a::x", "a::y", "b::z", "b::w"],
        "selected": ["b::z", "b::w"],
        "results": {
            "b::z": {"outcome": "failed", "cpu_s": 0.5, "wall_s": 1.25},
            "b::w": {"outcome": "skipped", "cpu_s": 0.0, "wall_s": 0.25},
        },
    }
    raw = (json.dumps(body, indent=1) + "\n").encode()
    got = cr.reduce_report(raw)
    assert (got["index"], got["of"], got["exit"], got["collected"], got["tests"]) == (1, 2, 1, 4, 2)
    assert (got["passed"], got["skipped"], got["failed"]) == (0, ["b::w"], ["b::z"])
    assert (got["wall_s_in_tests"], got["cpu_s_in_tests"]) == (1.5, 0.5)
    assert got["report_bytes"] == len(raw) and "mutation_gate" not in got
    duplicated = raw.replace(b'"finished": true', b'"finished": true, "finished": true', 1)
    with pytest.raises(ValueError, match="duplicate JSON object key 'finished'"):
        cr.reduce_report(duplicated)


def test_the_token_goes_to_the_api_and_not_where_it_redirects(monkeypatch):
    seen = []

    class Opener:
        def open(self, request, timeout):
            seen.append(("api", request.full_url, request.get_header("Authorization")))
            raise cr.urllib.error.HTTPError(
                request.full_url, 302, "Found", {"Location": "https://elsewhere.example/blob"}, None
            )

    class Body:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b"zip"

    def plain(request, timeout):
        seen.append(("blob", request.full_url, request.get_header("Authorization")))
        return Body()

    monkeypatch.setattr(cr.urllib.request, "build_opener", lambda *a: Opener())
    monkeypatch.setattr(cr.urllib.request, "urlopen", plain)
    assert cr._get("https://api.github.com/x", "not-a-real-token") == b"zip"
    assert seen == [
        ("api", "https://api.github.com/x", "Bearer not-a-real-token"),
        ("blob", "https://elsewhere.example/blob", None),
    ]


# the prose


def test_the_runs_a_line_cites_are_found():
    assert cr.cited_runs("Run 46640853134 of the workflow on the host") == [46640853134]
    assert cr.cited_runs("(run `46630516146`, commit `2dfc2ca`)") == [46630516146]
    assert cr.cited_runs("runs 46630516146 and 46635011823 took long") == [
        46630516146,
        46635011823,
    ]
    assert cr.cited_runs("Hosted run 46649753505 at the tip") == [46649753505]
    assert cr.cited_runs("seed 20260914001 and 1500 reps, a run of the sweep") == []
    assert cr.cited_runs("sha 46640853134abc") == []


def test_the_lines_that_cite_runs_today_are_held_and_pass(known):
    cited = {}
    for number, line in enumerate(cr.LOG.read_text().splitlines(), 1):
        if cr.cited_runs(line):
            cited[number] = line
    runs = {r for line in cited.values() for r in cr.cited_runs(line)}
    assert {46630516146, 46635011823, RED, GREEN} <= runs
    assert sum(len(cr._SECONDS.findall(line)) for line in cited.values()) >= 9
    for line in cited.values():
        assert cr.line_problems(line, known) == []


@pytest.mark.parametrize(
    "line, why",
    [
        ("Run 46600000001 of the workflow was green.", "has no record"),
        (f"Run {RED}: the four shares took between 295 s and 471 s.", "471 s is in no record"),
        (f"Run {RED}: the shares took 295, 387, 325 and 470 s.", "325 s is in no record"),
        (f"Run {GREEN} printed `1961 passed, 20 skipped` at its end.", "is no line"),
        (
            f"Run {RED} printed `TEST SHARES: PASS (1960 passed, 20 skipped, all 1980 "
            "collected, each run once, in 4 shares)`.",
            "is no line",
        ),
        (f"Run {GREEN} took 410 s; run {RED} took 496 s.", "496 s is in no record"),
    ],
)
def test_a_line_that_cites_what_no_record_holds_is_refused(known, line, why):
    found = cr.line_problems(line, known)
    assert found and why in found[0], found


@pytest.mark.parametrize(
    "line",
    [
        f"Run {RED}: the four shares took between 295 s and 470 s against a limit of 20 minutes.",
        f"Run {GREEN}: 379, 301, 351 and 321 s; 410 s from the first start to the last end.",
        f"Run {GREEN} ended `TEST SHARES: PASS (1960 passed, 20 skipped, all 1980 collected, "
        "each run once, in 4 shares)`.",
        f"Run {GREEN}: pytest took 286 s to 367 s in the shares, 1277 s of tests together.",
        "The sweep took 1515 s on this machine.",
    ],
)
def test_a_line_that_cites_what_the_records_hold_passes(known, line):
    assert cr.line_problems(line, known, held=True) == []


@pytest.mark.parametrize(
    "line",
    [
        "CI was green at the tip: 1960 passed, 20 skipped.",
        "On GitHub's machines the four shares took under 400 s each.",
        "The workflow run on the host finished in 7 minutes.",
        "A hosted run at this commit: 0 failed.",
    ],
)
def test_from_the_first_held_entry_a_claim_of_the_host_needs_a_run_or_a_record(known, line):
    assert cr.line_problems(line, known, held=False) == []
    found = cr.line_problems(line, known, held=True)
    assert found and "cites no run and no record" in found[0]
    assert cr.line_problems(line + " (`docs/CI-RUNS.md`.)", known, held=True) == []
    with_run = cr.line_problems(line + f" Run {GREEN}.", known, held=True)
    assert not any("cites no run and no record" in why for why in with_run)


def _copy_of_the_tree(tmp_path: Path) -> Path:
    root = tmp_path / "tree"
    (root / "docs").mkdir(parents=True)
    shutil.copytree(cr.FOLDER, root / "tests" / "fixtures" / "ci")
    shutil.copy(cr.PAGE, root / "docs" / "CI-RUNS.md")
    return root


def test_the_check_reads_every_document_and_names_the_line(tmp_path):
    root = _copy_of_the_tree(tmp_path)
    (root / "docs" / "DECISIONS.md").write_text(
        f"**D{cr.FIRST_HELD - 1}. Before.** CI took 300 s on GitHub's machines.\n"
        f"- Run {GREEN} took 410 s.\n"
        f"**D{cr.FIRST_HELD}. After.** Nothing of the host.\n"
        "- CI took 300 s on GitHub's machines.\n"
    )
    (root / "README.md").write_text(f"Run {GREEN} took 411 s.\nRun 46600000001 was green.\n")
    assert cr.check(root) == [
        f"README.md:1: 411 s is in no record of run {GREEN}",
        "README.md:2: cites run 46600000001, which has no record under tests/fixtures/ci/",
        "docs/DECISIONS.md:4: speaks of the host's CI with a duration or a count of tests and "
        "cites no run and no record",
    ]


def test_the_check_refuses_a_page_edited_by_hand_and_a_file_that_is_no_runs(tmp_path):
    root = _copy_of_the_tree(tmp_path)
    assert cr.check(root) == []
    page = root / "docs" / "CI-RUNS.md"
    page.write_text(page.read_text().replace("| success |", "| failure |", 1))
    assert cr.check(root) == ["docs/CI-RUNS.md is not what the records give: run --report"]
    shutil.copy(cr.PAGE, page)
    (root / "tests" / "fixtures" / "ci" / "runs" / "latest.json").write_text("{}\n")
    assert "not named for a run" in cr.check(root)[0]


def test_the_log_s_entry_on_this_check_cites_the_green_run():
    text = cr.LOG.read_text()
    start = text.index(f"**D{cr.FIRST_HELD}. ")
    entry = text[start:].split("\n\n**D", 1)[0]
    assert GREEN in {r for line in entry.splitlines() for r in cr.cited_runs(line)}
