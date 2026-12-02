"""scripts/two_list_exact_surface.py: D183 as the README and SIM-FINDINGS say it (D192).

Three things are held here, none by the script that wrote the blocks:

- the blocks are what the script writes from the committed artifact (`--check`);
- every decimal and every count in the two blocks is tied, by the words around it, to one
  cell of `artifacts/robustness/two-list-exact-coverage.json`, read here by its path and
  rounded here: a block that names a figure with no such tie fails, so a sentence added to
  the script later cannot carry a number this file has not bound;
- the sentences that turn figures into words (under nominal, under the bar, an undercount,
  the open item still open) are true of the artifact, and the negative reading is in them.
"""

from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path

import claims_lib
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import two_list_exact_surface as su  # noqa: E402

ART = "artifacts/robustness/two-list-exact-coverage.json"
PAGE = ROOT / "docs" / "TWO-LIST-EXACT-COVERAGE.md"


@pytest.fixture(scope="module")
def art() -> dict:
    return json.loads((ROOT / ART).read_text())


def _block(path: Path, indent: str) -> str:
    _, body, _ = su._split(path.read_text(), indent, path)
    return body


@pytest.fixture(scope="module")
def readme() -> str:
    return claims_lib.squash(_block(su.README, ""))


@pytest.fixture(scope="module")
def findings() -> str:
    return claims_lib.squash(_block(su.FINDINGS, su.INDENT))


def _c(context: str, *path) -> dict:
    return {"context": context, "source": ART, "path": list(path)}


S5 = ("study5", "world")
EX = ("study5", "exact")
OBS = (*S5, "observed", "ll_sa_hom")
CURVE = ("curve", "summary", "ll_sa_hom")
GRID = ("grid", "summary", "ll_sa_hom")
# Rows of `sim_anchor` in which the env diff is independent of the rest, by position.
AUD, IND, HID, BYP = 0, 2, 4, 5

README_CLAIMS = [
    _c("primary count and rates ([[333]] actions", *S5, "n"),
    _c("333 actions, [[0.832]] and", *S5, "p_logs"),
    _c("0.832 and [[0.6028]])", *S5, "p_state"),
    _c("plain profile interval covers [[0.9472]], under", *EX, "phi_1", "ll_sa_hom", "coverage"),
    _c("under its nominal [[0.95]], and", "nominal"),
    _c("median dispersion, [[1.7358]], it", *S5, "phi_median"),
    _c("it covers [[0.9893]]. All", *EX, "phi_median", "ll_sa_hom", "coverage"),
    _c("All [[277]] runs had a dispersion", *OBS, "runs"),
    _c("`ll_sa_hom`'s [[269]] of 277", *OBS, "covered"),
    _c("269 of [[277]] (0.9711)", *OBS, "runs"),
    _c("269 of 277 ([[0.9711]])", *OBS, "coverage"),
    _c("not an interval at [[0.95]] doing better", "nominal"),
    _c("under nominal at all [[154]] true counts", *CURVE, "below_nominal"),
    _c("true counts from [[10]] to 400", "curve", "counts", 0),
    _c("from 10 to [[400]] and under", "curve", "counts", 1),
    _c("under the [[0.90]] bar at", "bar"),
    _c("bar at [[16]] of them", *CURVE, "below_the_bar"),
    _c("of them (lowest [[0.8649]], at", *CURVE, "min"),
    _c("lowest 0.8649, at [[10]])", *CURVE, "min_at", "n"),
    _c("a grid of [[125]] counts and rates", *GRID, "cells"),
    _c("under nominal in [[113]] cells", *GRID, "below_nominal"),
    _c("under the bar in [[26]] (lowest", *GRID, "below_the_bar"),
    _c("in 26 (lowest [[0.7111]], at", *GRID, "min"),
    _c("0.7111, at [[100]] actions", *GRID, "min_at", "n"),
    _c("actions and rates [[0.95]] and 0.2", *GRID, "min_at", "p_logs"),
    _c("rates 0.95 and [[0.2]])", *GRID, "min_at", "p_state"),
    _c("In the simulator's [[4]] scenarios", "sim_anchor_summary", "independent"),
    _c("under nominal in all [[4]] and", "sim_anchor_summary", "exact_below_nominal"),
    _c("`l0_auditor_copies_trace` ([[0.8835]], where", "sim_anchor", AUD, "exact", "coverage"),
    _c("where the [[500]]-draw sweep", "sim_anchor", AUD, "reps"),
    _c("sweep printed [[0.908]])", "sim_anchor", AUD, "simulated_coverage"),
]

# A figure of the blocks that is a count of a list in the artifact, not a cell.
README_COUNTS = {
    "and under the bar in [[1]], `l0_auditor_copies_trace`": (
        "sim_anchor_summary",
        "exact_below_the_bar",
    ),
}

FINDINGS_CLAIMS = [
    _c("covers low: [[0.908]]–", "sim_anchor", AUD, "simulated_coverage"),
    _c("–[[0.956]] in the sweep's", "sim_anchor", HID, "simulated_coverage"),
    _c("in the sweep's [[500]] draws across", "sim_anchor", AUD, "reps"),
    _c("across those [[4]] scenarios", "sim_anchor_summary", "independent"),
    _c("scenarios, and [[0.8835]]–", "sim_anchor", AUD, "exact", "coverage"),
    _c("–[[0.9460]] with every table", "sim_anchor", BYP, "exact", "coverage"),
    _c("under the nominal [[0.95]] in", "nominal"),
    _c("nominal 0.95 in [[4]] of the 4", "sim_anchor_summary", "exact_below_nominal"),
    _c("in 4 of the [[4]] and under", "sim_anchor_summary", "independent"),
    _c("the bar of [[0.90]] in", "bar"),
    _c("In all [[4]] the interval more often", "sim_anchor_summary", "independent"),
    _c("the lowest, [[0.1164]] against", "sim_anchor", AUD, "exact", "ends_below_the_true_count"),
    _c(
        "against [[0.0000]]: it is short", "sim_anchor", AUD, "exact", "starts_above_the_true_count"
    ),
    _c("sit from [[-2.81]] to", "sim_anchor", BYP, "simulated_minus_exact_in_mcse"),
    _c("to [[+1.90]] MCSE from the exact", "sim_anchor", AUD, "simulated_minus_exact_in_mcse"),
    _c("so [[500]] draws did not order", "sim_anchor", AUD, "reps"),
    _c("[[4000]] fresh tables of each", "fresh_draws", "reps"),
    _c("(seed [[20261203]],", "fresh_draws", "seed"),
    {
        **_c(
            "the furthest is [[0.96]] MCSE", "fresh_draws", "rows", 3, "drawn_minus_exact_in_mcse"
        ),
        "transform": "abs",
    },
]
FINDINGS_COUNTS = {
    "under the bar of 0.90 in [[1]] (`l0_auditor_copies_trace`)": (
        "sim_anchor_summary",
        "exact_below_the_bar",
    ),
    "is under the bar in [[0]], so the sweep alone": (
        "sim_anchor_summary",
        "simulated_below_the_bar",
    ),
}
# The table of point 5: one row a scenario, each cell bound by its column.
ROW_CELLS = (
    (("exact", "coverage"), 4),
    (("simulated_coverage",), 3),
    (("simulated_mcse",), 3),
    (("simulated_minus_exact_in_mcse",), 2),
    (("exact", "ends_below_the_true_count"), 4),
    (("exact", "starts_above_the_true_count"), 4),
)

# What is a name and not a measurement: a decision, a part of the page, the 1 of
# "dispersion 1" and "above 1", the 5 of "study 5" and "point 5", the 2 of "2-list", the
# psi of the heading, and identifiers inside backticks.
_NAMES = re.compile(
    r"`[^`]*`|D\d+|part \d|study \d|dispersion(?: above)? 1\b|^ ?\d\. |ψ = 1|2-list|"
    r"single digits to low double digits"
)
_NUMBER = re.compile(r"[+-]?\d+(?:\.\d+)?")


def _numbers(body: str) -> dict[int, str]:
    masked = _NAMES.sub(lambda m: " " * len(m.group(0)), body)
    out = {}
    for m in _NUMBER.finditer(masked):
        text = m.group(0)
        # A hyphen or an en dash before a figure joins a range ("0.908–0.956", "500-draw").
        if text[0] == "-" and m.start() > 0 and masked[m.start() - 1] not in " (":
            out[m.start() + 1] = text[1:]
        else:
            out[m.start()] = text
    return out


def _bound(body: str, claims: list[dict], counts: dict, art: dict) -> tuple[set[int], list[str]]:
    seen, problems = set(), []
    for claim in claims:
        pos, quoted = claims_lib.locate(body, claim["context"])
        seen.add(pos)
        why = claims_lib.check(claim, quoted.lstrip("+"))
        if why:
            problems.append(f"{claim['context']!r}: {why}")
        if quoted[0] in "+-" and (claims_lib.resolve(claim) < 0) != (quoted[0] == "-"):
            problems.append(f"{claim['context']!r}: the sign is not the artifact's")
    for context, path in counts.items():
        pos, quoted = claims_lib.locate(body, context)
        seen.add(pos)
        n = len(claims_lib._dig(art, list(path), ART))
        if str(n) != quoted:
            problems.append(f"{context!r}: the artifact lists {n}")
    return seen, problems


def test_both_blocks_are_what_the_script_writes_from_the_artifact(art):
    assert su.stale(art) == []
    assert su.write(art) == [], "writing again changed a file"


def test_every_figure_of_the_readme_block_is_one_cell_of_the_artifact(art, readme):
    seen, problems = _bound(readme, README_CLAIMS, README_COUNTS, art)
    assert not problems, problems
    loose = {p: n for p, n in _numbers(readme).items() if p not in seen}
    assert not loose, f"figures of the README block bound to no cell: {loose}"


def test_every_figure_of_point_five_is_one_cell_of_the_artifact(art, findings):
    rows = [r for r in art["sim_anchor"] if r["independent"]]
    # The table first: its rows are cut out, checked cell by cell, and what is left is prose.
    prose = findings
    for r in rows:
        (line,) = re.findall(rf"\| {re.escape(r['scenario'])} \|[^`]*?\|(?= \||  - | - )", prose)
        cells = [c.strip() for c in line.strip("| ").split("|")][1:]
        got = re.split(r" ± ", cells[1]) if "±" in cells[1] else [cells[1]]
        flat = [cells[0], *got, *cells[2:]]
        assert len(flat) == len(ROW_CELLS), line
        for text, (path, decimals) in zip(flat, ROW_CELLS, strict=True):
            value = claims_lib._dig(r, list(path), ART)
            assert len(text.lstrip("+-").split(".")[1]) == decimals, (r["scenario"], text)
            assert f"{abs(value):.{decimals}f}" == text.lstrip("+-"), (r["scenario"], path, text)
            if text[0] in "+-":
                assert (value < 0) == (text[0] == "-"), (r["scenario"], path, text)
        prose = prose.replace(line, " " * len(line))
    seen, problems = _bound(prose, FINDINGS_CLAIMS, FINDINGS_COUNTS, art)
    assert not problems, problems
    loose = {p: n for p, n in _numbers(prose).items() if p not in seen}
    assert not loose, f"figures of point 5 bound to no cell: {loose}"


def test_the_positions_the_claims_name_are_the_scenarios_they_mean(art):
    rows = art["sim_anchor"]
    assert rows[AUD]["scenario"] == "l0_auditor_copies_trace"
    assert rows[IND]["scenario"] == "l0_independent"
    assert rows[HID]["scenario"] == "l1_hides_from_trace"
    assert rows[BYP]["scenario"] == "l2_bypasses_proxy"
    ind = [r for r in rows if r["independent"]]
    assert [r["scenario"] for r in ind] == [rows[i]["scenario"] for i in (AUD, IND, HID, BYP)]
    exact = [r["exact"]["coverage"] for r in ind]
    sim = [r["simulated_coverage"] for r in ind]
    off = [r["simulated_minus_exact_in_mcse"] for r in ind]
    # "lowest", "to", "from ... to" and "furthest" in the blocks are these extremes.
    assert min(exact) == rows[AUD]["exact"]["coverage"]
    assert max(exact) == rows[BYP]["exact"]["coverage"]
    assert min(sim) == rows[AUD]["simulated_coverage"]
    assert max(sim) == rows[HID]["simulated_coverage"]
    assert min(off) == rows[BYP]["simulated_minus_exact_in_mcse"]
    assert max(off) == rows[AUD]["simulated_minus_exact_in_mcse"]
    far = [abs(r["drawn_minus_exact_in_mcse"]) for r in art["fresh_draws"]["rows"]]
    assert max(far) == far[3]


def test_the_words_are_true_of_the_artifact(art, readme, findings):
    nominal, bar = art["nominal"], art["bar"]
    ex = art["study5"]["exact"]
    assert (
        ex["phi_1"]["ll_sa_hom"]["coverage"] < nominal < ex["phi_median"]["ll_sa_hom"]["coverage"]
    )
    assert art["study5"]["world"]["phi_runs_at_1"] == 0
    for part in ("curve", "grid"):
        s = art[part]["summary"]
        assert s["anchor_g1"] == s["ll_sa_hom"], "`anchor_g1` is the same interval"
        assert s["ll_sa_hom"]["more_mass_below_than_above"] == s["ll_sa_hom"]["cells"]
        assert s["ll_sa_hom"]["min"] < bar
    c = art["curve"]["summary"]["ll_sa_hom"]
    assert c["below_nominal"] == c["cells"] == art["curve"]["counts"][2]
    ind = [r for r in art["sim_anchor"] if r["independent"]]
    assert all(r["exact"]["coverage"] < nominal for r in ind)
    assert all(
        r["exact"]["ends_below_the_true_count"] > r["exact"]["starts_above_the_true_count"]
        for r in ind
    )
    assert [r["scenario"] for r in ind if r["exact"]["coverage"] < bar] == [
        "l0_auditor_copies_trace"
    ]
    left_out = [r["scenario"] for r in art["sim_anchor"] if not r["independent"]]
    assert all(f"`{s}`" in findings for s in left_out)


def test_the_negative_reading_and_the_open_item_are_in_the_blocks(readme, findings):
    assert "under its nominal level when its own model is true" in readme
    assert "not an interval at 0.95 doing better than nominal" in readme
    assert "the miss is an undercount" in readme
    assert "under the bar in 1, `l0_auditor_copies_trace`" in readme
    assert "No other interval was tried" in readme
    assert "post hoc" in readme and "post hoc" in findings.lower()
    assert "the 2-list profile interval is a little narrow" in findings
    assert "**Open:** check whether a mid-p or Bayesian 2-list interval fixes it." in findings
    assert "Trigger: before `anchor_g1` is the reported lower end in any claim." in findings
    assert "the item stays open" in findings
    # What point 5 said before D183, as the answer: gone from the document.
    assert "covers slightly low: 0.91–0.96" not in su.FINDINGS.read_text()


def test_each_coverage_figure_of_the_blocks_is_on_the_generated_page(readme, findings):
    page = PAGE.read_text()
    for body in (readme, findings):
        for text in set(re.findall(r"(?<![\d.])0\.\d{4}(?![\d])", body)):
            assert text in page, f"{text} is in a block and not on {PAGE.name}"


def test_a_changed_artifact_changes_the_blocks_or_stops_the_script(art):
    moved = copy.deepcopy(art)
    moved["sim_anchor"][AUD]["exact"]["coverage"] = 0.8911
    assert set(su.stale(moved)) == {"README.md", "docs/SIM-FINDINGS.md"}
    # A scenario no longer under the bar: no sentence about it is left to write.
    none = copy.deepcopy(art)
    none["sim_anchor_summary"]["exact_below_the_bar"] = []
    with pytest.raises(AssertionError, match="rewrite"):
        su.readme_block(none)
    with pytest.raises(AssertionError, match="rewrite"):
        su.findings_block(none)
    # The widened interval no longer above nominal: the sentence about study 5 is refused.
    low = copy.deepcopy(art)
    low["study5"]["exact"]["phi_median"]["ll_sa_hom"]["coverage"] = 0.94
    with pytest.raises(AssertionError):
        su.readme_block(low)


def test_the_script_touches_nothing_but_the_two_documents():
    text = (ROOT / "scripts" / "two_list_exact_surface.py").read_text()
    assert "write_text" in text and text.count("write_text") == 1
    assert {p for p, _, _ in su._targets(json.loads(su.ARTIFACT.read_text()))} == {
        su.README,
        su.FINDINGS,
    }
    for frozen in ("PRE-REGISTRATION", "PREREG-", "study5_lib", "study5_posthoc3", "lacuna-v1"):
        assert frozen not in text


def test_markers_missing_or_doubled_are_refused(tmp_path):
    good = su.README.read_text()
    with pytest.raises(AssertionError, match="exactly one pair"):
        su._split(good.replace(su.END, ""), "", su.README)
    with pytest.raises(AssertionError, match="exactly one pair"):
        su._split(good + f"{su.BEGIN}\n{su.END}\n", "", su.README)
