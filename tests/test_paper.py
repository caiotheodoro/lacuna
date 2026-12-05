"""Every figure in paper/lacuna-v1.tex, and in the two earlier drafts wherever they are
kept, must trace to an artifact, a frozen pre-registration, or a code constant checked
here.

Tables are generated (scripts/paper_tables.py) and excluded. Prose is not, and
prose is where a hand-typed number slips in: D26 caught four, the README gate
caught six more.

There are two gates on the prose. The coarse one accepts a number that any artifact
holds anywhere; over the whole tree that is a very large bag, so it catches a number
nobody computed and not a number copied from the wrong cell. The strict one
(`test_v1_body_claims_match_exact_artifact_cells`) binds the figures of the v1 paper's
sections on studies 1 to 5 each to one JSON path, by the words around it.

A third, `tests/test_paper_number_ledger.py`, covers what the strict one leaves to the
coarse one: the whole numbers of those sections and every numeral of the sections it
does not read. There a numeral is bound, a name, or bounded by hand with a reason.

`make paper-check` additionally sets PAPER_FINAL=1, which fails while any
\\pending{} box or MISSING ARTIFACT table remains in the canonical paper.

paper/lacuna-v1.tex also carries study 5, whose registration fixes how its
verdict may be worded; the last tests here hold the paper to that wording.
"""

from __future__ import annotations

import functools
import json
import math
import os
import re
import statistics
import sys
from decimal import Decimal
from pathlib import Path

import claims_lib
import pytest

ROOT = Path(__file__).resolve().parents[1]
PAPER = ROOT / "paper"
# Drafts from before study 5 are kept in paper/archive once they are moved there.
ARCHIVE = PAPER / "archive"


def _draft(name: str) -> Path:
    """An earlier draft, where it is: in paper/ until it is archived, then paper/archive/."""
    return PAPER / name if (PAPER / name).exists() else ARCHIVE / name


TEX = _draft("lacuna.tex")
# The workshop version condenses the report; its numbers face the same gate.
WORKSHOP = _draft("lacuna-workshop.tex")
# The v1 paper is the short paper from study 5 on, and the canonical one.
V1 = PAPER / "lacuna-v1.tex"
# The coarse prose gate reads every draft that exists, archived or not.
TEXES = [TEX, WORKSHOP, V1]
# What `make paper` compiles and PAPER_FINAL=1 holds to "finished": the canonical paper
# only. An archived draft keeps the \\pending boxes and table inputs it was archived with.
CANONICAL = [V1]
TABLES = PAPER / "tables"

# Cited from another paper, with the citation next to it in the text.
CITED = {"4.1"}
# Names, not measurements: ISO/IEC 42001, SB 53, the 2^3 cells of a 3-witness table.
NAMES = {"42001", "53", "2", "3"}
# Structural integers: Gamma values, section-sized counts, rungs.
STRUCTURAL = {str(i) for i in range(0, 11)}


def _code_facts() -> set[str]:
    import inspect

    from lacuna.envs.tasks import make_world
    from lacuna.envs.tools import TOOLS
    from lacuna.estimators.diagnostics import DELTA_BIC
    from lacuna.estimators.latent_class import sample_posterior
    from lacuna.estimators.loglinear import CAP_RATIO

    sig = inspect.signature(make_world).parameters
    lc = inspect.signature(sample_posterior).parameters
    facts = {
        str(len(TOOLS)),  # "eleven tools" is spelled out, but keep the check honest
        str(sig["n_customers"].default),
        str(sig["n_orders"].default),
        str(int(DELTA_BIC)),
        # The methods appendix: search cap and the latent-class sampler.
        str(CAP_RATIO),
        *(str(lc[p].default) for p in ("k_max", "burn", "draws", "a_alpha", "b_alpha")),
    }
    return facts


def _study5_gate_constants() -> set[str]:
    """The limits study 5's registration sets before any test (lateness, the clocks, the
    two gates): constants of a frozen text, which the v1 paper states in its design."""
    text = (ROOT / "docs" / "PREREG-STUDY5.md").read_text()
    gates = text.split("## Gates applied before any test", 1)[1].split("\n## ", 1)[0]
    return set(re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?![\w])", gates))


def test_the_integrity_limits_in_v1_are_the_registration_s():
    """0.25 s and 0.5 s are accepted because the registration sets them, not because some
    artifact happens to hold the same digits."""
    para = V1.read_text().split("\\paragraph{Integrity rules.}", 1)[1].split("\n\n", 1)[0]
    limits = set(re.findall(r"(\d+\.\d+) s\b", para))
    assert limits == {"0.25", "0.5"}
    assert limits <= _study5_gate_constants()


def _numbers_in(obj, out: set[str]) -> set[str]:
    if isinstance(obj, dict):
        for v in obj.values():
            _numbers_in(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _numbers_in(v, out)
    elif isinstance(obj, bool):
        pass
    elif isinstance(obj, (int, float)):
        for x in (obj, abs(obj)):
            out.add(str(x))
            for fmt in ("{:.0f}", "{:.1f}", "{:.2f}", "{:.3f}", "{:.4f}"):
                out.add(fmt.format(float(x)))
            out.add(f"{float(x) * 100:.0f}")
    return out


@functools.cache
def _allowed() -> frozenset[str]:
    allowed: set[str] = set()
    for p in list((ROOT / "artifacts").rglob("*.json")) + [ROOT / "MEASUREMENT_CARD.json"]:
        try:
            _numbers_in(json.loads(p.read_text()), allowed)
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
    prereg = (ROOT / "docs" / "PRE-REGISTRATION.md").read_text()
    allowed |= set(re.findall(r"\d+(?:\.\d+)?", prereg))
    allowed |= _study5_gate_constants()
    return frozenset(allowed | CITED | NAMES | STRUCTURAL | _code_facts())


def _prose(tex: str) -> str:
    body = tex.split("\\begin{document}", 1)[1]
    # A diagram's coordinates and lengths are not results; its caption is outside it.
    body = re.sub(r"\\begin\{tikzpicture\}.*?\\end\{tikzpicture\}", " ", body, flags=re.S)
    body = re.sub(r"(?m)%.*$", "", body)  # comments
    body = re.sub(r"\\pending\{(?:[^{}]|\{[^{}]*\})*\}", " ", body)  # unfinished boxes
    body = re.sub(r"``.*?''", " ", body, flags=re.S)  # quoted model output
    body = re.sub(r"\\(?:input|label|ref|citep?|bibliography\w*)\{[^}]*\}", " ", body)
    body = re.sub(r"\\texttt\{[^}]*\}", " ", body)  # identifiers like fin_mid_rho100
    return body


@pytest.mark.parametrize("tex", TEXES, ids=lambda p: p.name)
def test_every_prose_number_has_a_source(tex):
    """The coarse backstop: a number no artifact holds anywhere. It cannot tell a number
    from the wrong cell; `test_v1_body_claims_match_exact_artifact_cells` does that."""
    if not tex.exists():
        pytest.skip(f"{tex.name} not written")
    allowed = _allowed()
    found = set(re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?![\w])", _prose(tex.read_text())))
    missing = sorted(found - allowed, key=lambda x: float(x))
    assert not missing, f"{tex.name} states figures with no artifact behind them: {missing}"


def _inputs(tex: Path) -> list[str]:
    return re.findall(r"\\input\{tables/([^}]+)\}", tex.read_text())


@pytest.mark.skipif(os.environ.get("PAPER_FINAL") != "1", reason="draft: pending sections allowed")
@pytest.mark.parametrize("tex", CANONICAL, ids=lambda p: p.name)
def test_paper_is_finished(tex):
    body = tex.read_text().split("\\begin{document}", 1)[1]
    assert "\\pending{" not in body, "unfinished \\pending box"
    bad = [p.name for p in TABLES.glob("*.tex") if "MISSING ARTIFACT" in p.read_text()]
    assert not bad, f"tables without an artifact: {bad}"
    unwritten = [t for t in _inputs(tex) if not (TABLES / f"{t}.tex").exists()]
    assert not unwritten, f"{tex.name} inputs tables nothing generated: {unwritten}"


def test_the_canonical_paper_is_not_archived_and_the_drafts_are_in_one_place():
    """paper/lacuna-v1.tex is the paper. An earlier draft is in paper/ or in
    paper/archive/, never both: two copies of one draft are two texts to keep right."""
    assert V1.exists() and V1.parent == PAPER
    assert not (ARCHIVE / V1.name).exists(), "the canonical paper is in the archive"
    twice = [
        n
        for n in ("lacuna.tex", "lacuna-workshop.tex")
        if (PAPER / n).exists() and (ARCHIVE / n).exists()
    ]
    assert not twice, f"drafts both in paper/ and in paper/archive/: {twice}"
    assert V1 in TEXES and [V1] == CANONICAL


def test_the_tables_are_what_the_generator_writes(tmp_path, monkeypatch):
    """Generated, not typed: the v1 paper's tables equal a fresh run over the artifacts,
    and paper/tables holds no file the generator has stopped writing."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import paper_tables

    monkeypatch.setattr(paper_tables, "OUT", tmp_path)
    paper_tables.main([])
    stale = [
        name
        for name in _inputs(V1)
        if (tmp_path / f"{name}.tex").read_text() != (TABLES / f"{name}.tex").read_text()
    ]
    assert not stale, f"tables that differ from what the artifacts give: {stale}"
    orphans = sorted(q.name for q in TABLES.glob("*.tex") if not (tmp_path / q.name).exists())
    assert not orphans, (
        f"paper/tables holds files scripts/paper_tables.py does not write: {orphans}"
    )


def _art(rel: str) -> dict:
    return json.loads((ROOT / "artifacts" / rel).read_text())


def _table_rows(tex: str) -> list[list[str]]:
    """The body rows of a generated table, cell by cell."""
    body = tex.split("\\midrule", 1)[1].split("\\bottomrule")[0]
    rows = [line.removesuffix(" \\\\").split(" & ") for line in body.splitlines()]
    return [[c.strip() for c in r] for r in rows if len(r) > 1]


def _union_floor_holds(cell: dict) -> None:
    assert cell["union_bound"]["coverage"] == cell["union_bound"]["unbounded_rate"] == 1.0
    assert cell["union_count"]["bias"] == cell["union_bound"]["bias"]


def test_hidden_key_table_carries_finite_interval_sensitivity():
    d = _art("robustness/mnar-dose.json")["hidden_key"]
    spec = (
        ("1/w3_blind", "blind", "1"),
        ("1.2/w3_blind", "blind", "1.2"),
        ("1.8/w3_blind", "blind", "1.8"),
        ("1.2/w3_sees", "sees", "1.2"),
        ("1.8/w3_sees", "sees", "1.8"),
    )
    rows = _table_rows((TABLES / "hidden_key.tex").read_text())
    assert len(rows) == len(spec)
    for row, (key, w3, mult) in zip(rows, spec, strict=True):
        c, st = d[key], d[key]["strat_bic"]
        finite = st["coverage_among_finite"]
        assert row == [
            w3,
            f"{mult}$\\times$",
            f"{c['ll_bic']['hidden']:.1f}",
            f"{c['ll_bic']['coverage']:.3f}",
            f"{st['coverage']:.3f}",
            f"{st['unbounded_rate']:.2f}",
            "--" if finite is None else f"{finite:.3f}",
            str(st["n_finite"]),
        ]
    blind = [d[k]["strat_bic"] for k in ("1/w3_blind", "1.2/w3_blind", "1.8/w3_blind")]
    sees = [d[k]["strat_bic"] for k in ("1.2/w3_sees", "1.8/w3_sees")]
    assert blind[-1]["coverage_among_finite"] < blind[0]["coverage_among_finite"]
    assert blind[-1]["coverage"] > blind[-1]["coverage_among_finite"]
    assert all(x["coverage"] > y["coverage"] for x in sees for y in blind)
    floor_rows = _art("floor/rows/mnar-dose.json")["rows"]["hidden_key"]
    for key, _w3, _mult in spec:
        _union_floor_holds(floor_rows[key])
    dose = _art("robustness/mnar-dose.json")["op_keyed"]
    card = json.loads((ROOT / "MEASUREMENT_CARD.json").read_text())["mnar_dose"]
    for mult in ("1", "1.1", "1.2", "1.4", "1.8"):
        st = dose[f"{mult}/signature"]["strat_bic"]
        got = card[f"op_x{mult}"]
        assert got["strat_bic_coverage"] == st["coverage"]
        assert got["strat_bic_unbounded"] == st["unbounded_rate"]
    keys = sorted(
        (k for k in dose if k.endswith("/signature")), key=lambda k: float(k.split("/")[0])
    )
    sig = [dose[k]["strat_bic"] for k in keys]
    rates = [x["unbounded_rate"] for x in sig]
    assert rates == sorted(rates) and sig[-1]["n_finite"] == 0
    assert sig[-1]["coverage_among_finite"] is None


def test_bypass_counterfactual_table_card_and_leave_one_out_sensitivity():
    cf = _art("robustness/bypass-counterfactuals.json")

    def ll(world: str, run: str = "bypass-llm") -> dict:
        return cf["runs"][run]["worlds"][world]["fin_mid"]["callid"]["estimators"]["ll_bic"]

    reg, parsed, w3 = ll("as_registered"), ll("parsed_scripts"), ll("w3_full_view_on_bypassed")
    assert parsed["coverage"] > reg["coverage"]
    assert parsed["mean_width"] < reg["mean_width"]
    assert abs(parsed["bias"]) < abs(reg["bias"])
    assert w3["coverage"] < reg["coverage"] and abs(w3["bias"]) > abs(reg["bias"])
    # No replicate pairing is stored; unpaired propagation is only a sensitivity check.
    for a, b in ((reg, parsed), (reg, w3)):
        se = math.sqrt(a["coverage_mcse"] ** 2 + b["coverage_mcse"] ** 2)
        assert abs(b["coverage"] - a["coverage"]) > 2 * se
    rows = {r[0]: r[1:] for r in _table_rows((TABLES / "bypass_counterfactuals.tex").read_text())}

    def row(e: dict) -> list[str]:
        return [
            f"{e['coverage']:.3f}",
            f"{e['unbounded_rate']:.3f}",
            f"{e['mean_width']:.1f}",
            f"{e['bias']:+.1f}",
            f"{e['detects_gap']:.3f}",
        ]

    for label, e in (
        ("as registered, call id", reg),
        ("scripts parsed, call id", parsed),
        ("env diff also sees the bypassed actions, call id", w3),
    ):
        assert rows[label] == row(e)
    paired = cf["paired"]
    diffs = {int(k): v for k, v in paired["l1_minus_neutral"].items()}

    def mean_without(*out: int) -> float:
        return statistics.mean(v for k, v in diffs.items() if k not in out)

    for key, out in (
        ("without_9503", (9503,)),
        ("without_9509", (9509,)),
        ("without_9503_9509", (9503, 9509)),
    ):
        assert paired[key]["mean_l1_minus_neutral"] == pytest.approx(mean_without(*out), abs=5e-5)
    influential = sorted(diffs, key=lambda k: mean_without(k))[:2]
    assert set(influential) == {9503, 9509}
    card = json.loads((ROOT / "MEASUREMENT_CARD.json").read_text())
    got = card["bypass"]["post_hoc_counterfactuals"]
    for key, e in (
        ("as_registered_fin_mid_callid_coverage", reg),
        ("parsed_fin_mid_callid_coverage", parsed),
        ("w3_full_view_on_bypassed_fin_mid_callid_coverage", w3),
    ):
        assert got[key] == round(e["coverage"], 3)
    audit = got["paired_audit_warning"]
    assert audit["mean_episode_diff"] == round(paired["mean_l1_minus_neutral"], 3)
    assert audit["mean_episode_diff_without_9503_9509"] == round(
        paired["without_9503_9509"]["mean_l1_minus_neutral"], 3
    )
    floor_rows = _art("floor/rows/bypass-counterfactuals.json")["rows"]["runs"]["bypass-llm"][
        "worlds"
    ]
    for world in ("as_registered", "parsed_scripts", "w3_full_view_on_bypassed"):
        _union_floor_holds(floor_rows[world]["fin_mid"]["callid"])


# Why a run was set aside, by the words of the integrity check, in the table's column order.
ASIDE_WORDS = (
    ("late call", "made a call"),
    ("not ready", "was ready"),
    ("clock off", "containers' clock"),
    ("driver stopped", "run driver stopped"),
    ("no access line", "log relay delivered no line"),
)
# The first run of each stretch after the first, as D93 names them.
STRETCH_STARTS = ("s5-s1-219", "s5-s1-230", "s5-s1-231", "s5-s1-270")


def test_the_set_aside_table_is_generated_and_counts_what_the_artifact_holds(tmp_path, monkeypatch):
    """The v1 paper's table of runs set aside: in the paper, equal to a fresh generation,
    and every cell recounted here from the artifact and the plan's order, by this test's
    own code and its own boundaries."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import paper_tables
    import study5_runs

    assert "study5_set_aside" in _inputs(V1)
    monkeypatch.setattr(paper_tables, "OUT", tmp_path)
    paper_tables.study5_set_aside()
    fresh = (tmp_path / "study5_set_aside.tex").read_text()
    assert fresh == (TABLES / "study5_set_aside.tex").read_text()

    c = _art("study5/confirm.json")
    aside = {r["run"]: r["why"] for r in c["runs_set_aside"]}
    plan = study5_runs.runs()
    order = [r["run"] for r in plan]
    cond = {r["run"]: r["condition"] for r in plan}
    assert len(order) == c["planned_runs"]

    def counts(names: list[str], of_s1: bool) -> list[str]:
        hit = [n for n in names if n in aside]
        reasons = [sum(any(words in w for w in aside[n]) for n in hit) for _, words in ASIDE_WORDS]
        s1 = str(sum(cond[n] == "s1" for n in hit)) if of_s1 else "--"
        return [str(len(names)), str(len(hit)), s1, *map(str, reasons)]

    cuts = [0, *(order.index(name) for name in STRETCH_STARTS), len(order)]
    assert cuts == sorted(cuts)
    want = [counts([n for n in order if cond[n] == k], False) for k in ("s0", "s1", "s2")]
    want.append(counts(order, True))
    want += [counts(order[i:j], True) for i, j in zip(cuts, cuts[1:], strict=False)]

    header = fresh.split("\\toprule", 1)[1].split("\\midrule", 1)[0]
    assert [h.strip().removesuffix(" \\\\") for h in header.split(" & ")][4:] == [
        head for head, _ in ASIDE_WORDS
    ]
    rows = _table_rows(fresh)
    assert [r[1:] for r in rows] == want
    assert [r[0] for r in rows[:4]] == ["\\texttt{s0}", "\\texttt{s1}", "\\texttt{s2}", "all"]
    assert [r[0].split(",")[0] for r in rows[4:]] == [
        f"runs {i + 1} to {j}" if j - i > 1 else f"run {j}"
        for i, j in zip(cuts, cuts[1:], strict=False)
    ]
    assert [int(n) for n in want[3][:3]] == [420, 34, 23]
    # Counts of runs and nothing else: no coverage, estimate or error by stretch.
    assert not re.search(r"\d\.\d{3}", fresh), "the set-aside table holds a share or a coverage"


def test_the_table_beside_the_power_log_is_generated_and_counts_what_the_artifact_holds(
    tmp_path, monkeypatch
):
    """Post hoc (D112). In the paper, equal to a fresh generation, every cell a count of
    runs from artifacts/study5/posthoc3.json, and no estimate in it."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import paper_tables

    assert "study5_host" in _inputs(V1)
    monkeypatch.setattr(paper_tables, "OUT", tmp_path)
    paper_tables.study5_host()
    fresh = (tmp_path / "study5_host.tex").read_text()
    assert fresh == (TABLES / "study5_host.tex").read_text()
    b = _art("study5/posthoc3.json")["runs_set_aside"]["beside_the_power_log"]
    rows = _table_rows(fresh)
    want = []
    for key in (
        "before_the_last_battery_reading",
        "on_battery_until_external_power",
        "after_external_power",
    ):
        w = b["windows"][key]
        by = w["by_condition"]
        want.append(
            [str(w["runs"]), str(w["set_aside_long"]), str(w["set_aside_short"])]
            + [f"{by[c]['set_aside_short']} of {by[c]['runs']}" for c in ("s0", "s1", "s2")]
        )
    assert [r[1:] for r in rows] == want
    assert fresh.count("Post hoc") == 1 and "no estimate is read" in fresh
    assert not re.search(r"\d\.\d{3}", fresh), "the table holds a share or a coverage"
    # The sleeps and the long runs, as the note states them.
    lg, sl = b["long"], b["sleeps_while_runs_were_made"]
    assert lg["beside_a_sleep"] == lg["in_the_log"], "the note says each is beside a sleep"
    assert sl["beside_a_run_set_aside"] == sl["sleeps"], "the note says each sleep is beside one"
    assert f"each of the {sl['sleeps']} sleeps" in fresh


def _earlier_cells() -> list[dict]:
    """The `ll_bic` cell of each row of the v1 paper's first table, by its artifact path."""
    base = _art("robustness/baselines.json")["cells"]

    def callid(name: str) -> dict:
        return _art(f"robustness/{name}.json")["cells"]["fin_mid/callid"]["estimators"]

    def post(key: str) -> dict:
        return base[key]["linkage"]["oracle"]["estimators"]

    cells = [
        _art("thinning/confirm.json")["configs"]["fin_mid/signature"]["estimators"],
        _art("thinning/transfer.json")["configs"]["transfer_mid/signature"]["estimators"],
        callid("bypass-analysis-bypass-llm"),
        callid("bypass-analysis-confirm"),
        callid("study4-adversary-s4-qwen-bypass"),
        post("per_record"),
        post("mnar_op_x1.2"),
        post("burst_w12"),
        post("shared_quality_fin"),
        post("bypass_b0.05/fin_mid"),
    ]
    return [e["ll_bic"] for e in cells]


def test_the_failure_map_is_the_artifact_cells():
    """Generated, not typed, and with no plotting library: each row's value, both ends of
    its bar and its style class, against the artifact cells read here by their paths."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import paper_tables

    earlier = _earlier_cells()
    v = _art("robustness/study5-verdicts.json")
    cv, u = v["primary"]["coverage"], v["P1_not_in_test_as_uncovered"]
    post = _art("study5/posthoc3.json")["runs_set_aside"]["estimator"]
    scored = post["with_the_runs_set_aside_as_scored"]["no_record_as_uncovered"]
    want = [
        (
            m["coverage"],
            m["coverage"] - 1.96 * m["coverage_mcse"],
            m["coverage"] + 1.96 * m["coverage_mcse"],
        )
        for m in earlier
    ] + [
        (cv["covered"] / cv["runs"], cv["wilson_lo"], cv["wilson_hi"]),
        (u["covered"] / u["runs"], *u["wilson"]),
        # Post hoc (D112): the runs set aside that left a full record, scored as they were.
        (scored["covered"] / scored["runs"], *scored["wilson"]),
    ]
    assert (cv["covered"], cv["runs"], u["covered"], u["runs"]) == (269, 277, 269, 300)
    assert scored["covered"] == cv["covered"] + post["covered"] and scored["runs"] == u["runs"]
    rows = paper_tables.failure_map_rows()
    assert len(rows) == len(want)
    for row, (value, lo, hi) in zip(rows, want, strict=True):
        assert (row["value"], row["lo"], row["hi"]) == pytest.approx((value, lo, hi), abs=1e-12)
        assert row["lo"] < row["value"] < row["hi"]
    # Filled circle, open circle, filled square, open square: what the caption says each means.
    assert [r["style"] for r in rows] == (
        ["registered"] * 5 + ["post_hoc"] * 5 + ["study5"] * 2 + ["study5_post_hoc"]
    )
    assert all(r["label"].startswith("post hoc: ") == r["style"].endswith("post_hoc") for r in rows)
    # The row of the pass names the runs left, and the row under it the runs set aside.
    assert "277 runs left" in rows[-3]["label"] and "23 set aside" in rows[-2]["label"]
    assert rows[-2]["lo"] < 0.90 < rows[-2]["hi"], "the caption says this one straddles the bar"
    # The post hoc row says what it counts, and the caption says its bar is above the bar.
    assert (
        f"the {post['with_a_full_record']} set aside with a record as scored" in (rows[-1]["label"])
    )
    assert rows[-1]["lo"] > 0.90

    # The first table shows the same cells, row for row.
    table = _table_rows((TABLES / "v1_earlier.tex").read_text())
    assert [r[2].split(" ")[0] for r in table] == [f"{m['coverage']:.3f}" for m in earlier]
    assert "figures/fig_failure_map" in V1.read_text()
    assert (ROOT / "paper" / "figures" / "fig_failure_map.pdf").exists()


def test_the_failure_map_draws_its_rows():
    """Optional (matplotlib is in the `paper` group only): the drawing puts the rows the
    test above checks on the axes, with their bars and marker styles, and no others."""
    pytest.importorskip("matplotlib")
    sys.path.insert(0, str(ROOT / "scripts"))
    import paper_figures
    import paper_tables

    fig, ax = paper_figures.plt.subplots()
    paper_figures.failure_map(ax)
    rows = paper_tables.failure_map_rows()
    marks = [line for line in ax.get_lines() if line.get_marker() in ("o", "s")]
    marks.sort(key=lambda line: float(line.get_ydata()[0]))
    assert [(float(m.get_ydata()[0]), float(m.get_xdata()[0])) for m in marks] == [
        (float(i), r["value"]) for i, r in enumerate(rows)
    ]
    hollow = paper_figures.matplotlib.colors.to_rgba("white")
    styles = [
        {
            ("s", False): "study5",
            ("s", True): "study5_post_hoc",
            ("o", True): "post_hoc",
            ("o", False): "registered",
        }[
            m.get_marker(),
            paper_figures.matplotlib.colors.to_rgba(m.get_markerfacecolor()) == hollow,
        ]
        for m in marks
    ]
    assert styles == [r["style"] for r in rows]
    bars = sorted(
        (float(seg[0][1]), float(seg[0][0]), float(seg[1][0]))
        for coll in ax.collections
        for seg in coll.get_segments()
        if len(seg) == 2 and seg[0][1] == seg[1][1] and seg[0][0] != seg[1][0]
    )
    assert bars == pytest.approx([(float(i), r["lo"], r["hi"]) for i, r in enumerate(rows)])
    assert [t.get_text() for t in ax.get_yticklabels()] == [r["label"] for r in rows]
    paper_figures.plt.close(fig)


def test_v1_states_the_cap_and_the_cutoff_the_code_uses():
    """The prose gate does not read a number glued to a letter. These are the two in the
    estimator's equations: the cap, a multiple of n, and the level of the chi-squared point
    with the one half in front of it."""
    import inspect
    import math

    from lacuna.estimators import loglinear

    tex = V1.read_text()
    caps = re.findall(r"(?<![\w.])(\d+)n(?!\w)", tex)
    assert caps and set(caps) == {str(loglinear.CAP_RATIO)}, caps
    level = re.search(r"is the (\d+)\\% point of the chi-squared distribution on one degree", tex)
    assert level, "the paper no longer says which point of the chi-squared the cutoff is"
    # One degree of freedom: P(X <= x) = erf(sqrt(x / 2)).
    assert math.erf(math.sqrt(loglinear.CHI2_1_95 / 2)) == pytest.approx(
        int(level.group(1)) / 100, abs=1e-9
    )
    assert "-\\tfrac12\\,\\hat\\phi\\,\\chi^2_{1}" in tex
    assert "cut = mle_ll - chi2 / 2" in inspect.getsource(loglinear.Profile.interval)
    registered = (ROOT / "scripts" / "study5_lib.py").read_text()
    assert "prof.interval(mle, mle_ll, chi2=loglinear.CHI2_1_95 * phi)" in registered
    assert "if n + z0 > loglinear.CAP_RATIO * n:" in registered


# --- key-aware gate for the abstract ----------------------------------------
# The test above accepts a number found anywhere. The abstract is where a reader
# takes figures from, so each of its numbers is bound to one artifact cell in
# tests/claims_map.json. Only the abstracts of the two short papers are mapped, not
# the bodies: a body has hundreds of figures, and its tables are generated from
# artifacts.

ABSTRACTS = {"paper_abstract": WORKSHOP, "paper_v1_abstract": V1}


def _abstract_numbers(tex: Path) -> tuple[str, dict[int, str]]:
    text = tex.read_text()
    body = claims_lib.squash(text.split("\\begin{abstract}", 1)[1].split("\\end{abstract}", 1)[0])
    pattern = r"(?<![\w.])\d+(?:\.\d+)?(?![\w])"
    return body, {m.start(): m.group() for m in re.finditer(pattern, body)}


def _abstract_claims(key: str) -> list[dict]:
    block = json.loads(claims_lib.MAP.read_text())[key]
    # The map names the file by where it was written; an archived draft is the same file.
    mapped = ROOT / block["file"]
    assert ABSTRACTS[key] in (mapped, ARCHIVE / mapped.name), f"{key} maps {block['file']}"
    return block["claims"]


@pytest.mark.parametrize("key", ABSTRACTS)
def test_every_abstract_number_is_mapped_to_an_artifact_value(key):
    tex = ABSTRACTS[key]
    if not tex.exists():
        pytest.skip(f"{tex.name} not written")
    body, numbers = _abstract_numbers(tex)
    problems = claims_lib.unmapped_and_failing(body, numbers, _abstract_claims(key))
    assert not problems, f"{tex.name} abstract numbers not backed by their mapped cell:\n" + (
        "\n".join(problems)
    )


# --- study 5: the wording its registration fixes -----------------------------
# docs/PREREG-STUDY5.md says what the paper may say in each outcome, and D93 what
# goes beside the pass. These hold paper/lacuna-v1.tex and its tables to it.

FLOORS = ("trust_trace", "union_count", "union_bound")
# Words the registration bars where a reading is "not shown"; the paper uses none anywhere.
LEANING = (r"\bnear\b", r"\bnearly\b", "consistent with", "close to nominal", "calibrated")
# The pass: 269 of the 277 runs left. What must follow it, in that sentence or the next.
PASS = re.compile(r"269 of (?:the )?277")
BESIDE_THE_PASS = (
    r"23 (?:of the 300 planned|set aside)",  # the planned runs not in the test
    r"269 of 300",  # with those counted as not covered
    r"``not shown''",  # how the registration reads that figure
)


def _v1_text() -> str:
    """The v1 paper as a reader meets it: the body with its generated tables inlined."""
    body = V1.read_text().split("\\begin{document}", 1)[1]
    body = re.sub(r"(?m)%.*$", "", body)
    return claims_lib.squash(
        re.sub(
            r"\\input\{tables/([^}]+)\}",
            lambda m: (TABLES / f"{m.group(1)}.tex").read_text(),
            body,
        )
    )


def _two_sentences(text: str, start: int) -> str:
    """From `start` to the end of the sentence after the one it is in."""
    ends = [m.end() for m in re.finditer(r"\.(?:'')?\)? (?=[A-Z0-9\\`(])", text[start:])]
    return text[start : start + ends[1]] if len(ends) > 1 else text[start:]


@pytest.mark.skipif(not V1.exists(), reason="lacuna-v1.tex not written")
def test_v1_never_quotes_the_pass_without_the_runs_set_aside():
    text = _v1_text()
    quoted = [m.start() for m in PASS.finditer(text)]
    assert quoted, "the v1 paper does not quote P1's count"
    bare = []
    for at in quoted:
        window = _two_sentences(text, at)
        if not all(re.search(need, window) for need in BESIDE_THE_PASS):
            bare.append(window[:160])
    assert not bare, "P1's pass quoted without the runs set aside beside it:\n" + "\n".join(bare)


# A statement that P1 passed, in any words: the clause or the criterion "passed", "passes",
# "is met", "was met", or "the pass". Not the rule that defines a pass ("if the clause passes").
STATES_THE_PASS = re.compile(
    r"\b(?:clause|criterion)\b[^.;:]{0,60}?\b(?:passed|passes|(?:is|was) met)\b|\b[Tt]he pass\b"
)
SENTENCE_END = re.compile(r"\.(?:'')?\)? (?=[A-Z0-9\\`(])")


def _around(text: str, at: int) -> str:
    """What must hold the count for a statement at `at`: its table row if it is in a
    table, otherwise its own sentence and the next."""
    top, bottom = text.rfind("\\toprule", 0, at), text.rfind("\\bottomrule", 0, at)
    if top > bottom:
        start = max(text.rfind("\\\\ ", 0, at), text.rfind("\\midrule", 0, at)) + 1
        end = text.find("\\\\", at)
        return text[start:end]
    before = [m.end() for m in SENTENCE_END.finditer(text, 0, at)]
    start = before[-1] if before else 0
    return text[start:at] + _two_sentences(text, at)


def _bare_passes(text: str) -> list[str]:
    bare = []
    for m in STATES_THE_PASS.finditer(text):
        if re.search(r"\bif\b[^.]{0,40}$", text[: m.start()]):
            continue  # the rule, not a result
        window = _around(text, m.start())
        if not (re.search(r"\b23\b", window) and re.search(r"\b300\b", window)):
            bare.append(window.strip()[:200])
    return bare


@pytest.mark.skipif(not V1.exists(), reason="lacuna-v1.tex not written")
def test_v1_never_states_the_pass_without_the_runs_not_in_the_test():
    """The registration: "The number of planned s1 runs not in the test is given wherever
    a verdict is quoted." The test above fires on the count of the pass; this one fires on
    the pass stated in words, in the prose and in a table row."""
    text = _v1_text()
    assert len(STATES_THE_PASS.findall(text)) >= 5, "the gate no longer finds the verdict"
    bare = _bare_passes(text)
    assert not bare, "P1's pass stated without the 23 of 300 beside it:\n" + "\n".join(bare)


def test_the_gate_on_the_pass_in_words_fires_and_holds():
    fires = (
        "The clause passed on the runs left. Its gloss was another. The mark stands. ",
        "The pass is on the runs left and does not survive. It does not show more. ",
        "\\toprule a & b \\\\ \\midrule P1 & the clause passes on the runs left & wrong \\\\ "
        "Q3 & 23 of 300 \\\\ \\bottomrule ",
    )
    for text in fires:
        assert _bare_passes(text), text
    holds = (
        "The clause passed on 277 of the 300 planned runs, 23 set aside. Next one. ",
        "The criterion is met on the runs left. 23 of the 300 planned runs were set aside. ",
        "The mark is wrong if the coverage clause passes. Nothing else. ",
        "\\toprule a \\\\ \\midrule P1 & the clause passes on 277 of 300, 23 set aside \\\\ "
        "\\bottomrule ",
    )
    for text in holds:
        assert not _bare_passes(text), text


def test_the_window_is_two_sentences_and_no_more():
    text = "It covered 269 of 277 runs. That is all. 23 of the 300 planned; 269 of 300."
    assert _two_sentences(text, text.index("269")) == "269 of 277 runs. That is all. "


@pytest.mark.skipif(not V1.exists(), reason="lacuna-v1.tex not written")
def test_v1_quotes_the_counts_the_verdict_artifact_holds():
    v = json.loads((ROOT / "artifacts" / "robustness" / "study5-verdicts.json").read_text())
    cov, beside = v["primary"]["coverage"], v["P1_not_in_test_as_uncovered"]
    assert (cov["covered"], cov["runs"]) == (269, 277), "PASS above quotes another count"
    assert (beside["not_in_test"], beside["covered"], beside["runs"]) == (23, 269, 300)
    lo, hi = beside["wilson"]
    assert lo < 0.90 < hi, "the paper says this interval straddles the bar"
    assert v["primary"]["P1_clauses"] == {"coverage": "pass", "unbounded": "pass"}


# --- coverage is not placement (D129, D132) ----------------------------------
# P1 counts runs whose interval holds the true count, and a post hoc placebo of the same
# width with no estimate in it reaches the same bar. Wherever the paper quotes the count
# of the pass, the part of the paper it is in says so, with the placebo's count.

PLACEBO_BESIDE = (
    r"\b261\b",  # the runs the placebo held
    r"estimates nothing",  # what the placebo is
    r"[Cc]overage is not placement|is well placed",  # what follows from it
)
# The parts a reader may take the pass from alone. The abstract is not a \section.
PLACEMENT_PARTS = ("abstract", "Introduction", "Study 5: results", "Limitations", "Conclusion")


def _part(tex: str, title: str) -> str:
    if title == "abstract":
        return claims_lib.squash(
            tex.split("\\begin{abstract}", 1)[1].split("\\end{abstract}", 1)[0]
        )
    return _section(tex, title)


def _parts_with_the_pass(tex: str) -> list[str]:
    """Every part of the paper that quotes the count of the pass: the abstract and each
    \\section, the appendices included."""
    titles = ["abstract", *re.findall(r"\\section\{([^}]+)\}", tex)]
    return [title for title in titles if PASS.search(_part(tex, title))]


def _placement_problems(tex: str) -> list[str]:
    problems = []
    for title in _parts_with_the_pass(tex):
        part = _part(tex, title)
        missing = [need for need in PLACEBO_BESIDE if not re.search(need, part)]
        if missing:
            problems.append(f"{title}: quotes the pass without {missing}")
    for title in PLACEMENT_PARTS:
        if not PASS.search(_part(tex, title)) and title != "Limitations":
            problems.append(f"{title}: no longer quotes the pass; the gate reads nothing there")
    if "\\item \\textbf{Coverage is not placement.}" not in tex:
        problems.append("Limitations: no item 'Coverage is not placement'")
    return problems


@pytest.mark.skipif(not V1.exists(), reason="lacuna-v1.tex not written")
def test_v1_never_quotes_the_pass_without_the_placebo_beside_it():
    """The abstract, the introduction, the results and the conclusion each quote 269 of
    277, and each says in its own words that a placebo of the same width held 261, that
    it estimates nothing, and that coverage is therefore not placement."""
    tex = V1.read_text()
    assert set(_parts_with_the_pass(tex)) >= set(PLACEMENT_PARTS) - {"Limitations"}
    assert not _placement_problems(tex), "\n".join(_placement_problems(tex))
    # The count is the artifact's, and it does reach the bar: that is the objection.
    s1 = _art("robustness/study5-posthoc5.json")["by_condition"]["s1"]
    same = s1["placebo_union_plus_the_run_s_registered_width"]
    assert (same["covered"], same["runs"]) == (261, 277), "PLACEBO_BESIDE quotes another count"
    assert same["wilson_lo"] >= 0.90
    assert same["coverage_clause_as_registered_would_read"] == "pass"


@pytest.mark.skipif(not V1.exists(), reason="lacuna-v1.tex not written")
@pytest.mark.parametrize(
    ("title", "sentence"),
    [
        ("abstract", "which estimates nothing, held it in 261."),
        ("Introduction", "estimates nothing held the true count in 261 of the same runs."),
        ("Study 5: results", "and estimates nothing, covered 261 of these 277 runs"),
        ("Conclusion", "estimates nothing, held the true count in 261 of them"),
    ],
)
def test_the_placement_gate_fires_when_a_part_drops_the_placebo(title, sentence):
    tex = V1.read_text()
    assert tex.replace("\n", " ").count(sentence) == 1, f"{sentence!r} is not in the paper once"
    changed = re.sub(re.escape(sentence).replace("\\ ", r"\s+"), "held it.", tex)
    assert changed != tex
    if title == "Study 5: results":
        # The results also carry the placebo's own paragraph; without both, the gate fires.
        head = "\\paragraph{What the interval says beyond its width (post hoc).}"
        start = changed.index(head)
        changed = changed[:start] + changed[changed.index("\\begin{table}", start) :]
    assert any(p.startswith(f"{title}:") for p in _placement_problems(changed))


@pytest.mark.skipif(not V1.exists(), reason="lacuna-v1.tex not written")
def test_the_conclusion_keeps_the_condition_in_which_the_placebo_held_more_runs():
    """A negative result stays visible: in `s2` the placebo held more runs than the
    registered interval, and the conclusion says so beside the `s1` figure."""
    s2 = _art("robustness/study5-posthoc5.json")["by_condition"]["s2"]
    same, reg = s2["placebo_union_plus_the_run_s_registered_width"], s2["registered_interval"]
    assert same["covered"] > reg["covered"] and same["runs"] == reg["runs"]
    assert same["mean_interval_score"] < reg["mean_interval_score"]
    want = (
        f"in {same['covered']} of {same['runs']} runs against the registered interval's "
        f"{reg['covered']}"
    )
    assert want in _section(V1.read_text(), "Conclusion")
    assert f"it held {same['covered']} of {same['runs']} against {reg['covered']}" in _section(
        V1.read_text(), "Limitations"
    )


def test_the_results_figure_draws_the_placebo_under_the_primary_rows():
    """Generated, not typed: the placebo's row is the artifact's cell, it sits after the
    registered estimator's rows and before every other method, in a style of its own, and
    it has no row in the panel of points, because it has no point."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import paper_tables

    d = paper_tables.study5_results_rows()
    styles = [r["style"] for r in d["coverage"]]
    assert styles == ["study5", "study5", "study5_post_hoc", "placebo"] + ["comparator"] * 2 + (
        ["floor"] * 3
    )
    (row,) = [r for r in d["coverage"] if r["style"] == "placebo"]
    same = _art("robustness/study5-posthoc5.json")["by_condition"]["s1"][
        "placebo_union_plus_the_run_s_registered_width"
    ]
    assert (row["covered"], row["runs"]) == (same["covered"], same["runs"])
    assert (row["value"], row["lo"], row["hi"]) == pytest.approx(
        (same["covered"] / same["runs"], same["wilson_lo"], same["wilson_hi"]), abs=1e-12
    )
    assert row["label"].startswith("post hoc placebo") and row["runs"] == d["runs"]
    assert "placebo" not in [r["estimator"] for r in d["errors"]]
    caption = _section(V1.read_text(), "Study 5: results")
    assert "The open diamond under them is not an estimate" in caption
    figures = (ROOT / "scripts" / "paper_figures.py").read_text()
    assert '"placebo": ("D", "white")' in figures


POST_HOC_2 = "\\paragraph{Two descriptions made after the verdicts were read.}"
# What the owner's decision (D107) has beside the two descriptions wherever they are quoted.
FENCE_2 = (
    "post hoc",
    "no criterion",
    "no verdict depends on either",
    "the registration labels exploratory",
    "for no claim for or against the estimate by band, pool or outage length",
    "pooled over runs that share sessions",
    "say nothing about any one run",
    "not a test of the assumption",
    "none of those papers' methods",
    "nothing is computed from them",
)


@pytest.mark.skipif(not V1.exists(), reason="lacuna-v1.tex not written")
def test_v1_quotes_the_two_later_descriptions_from_their_artifact_with_the_fence():
    """The pooled shares and the implied odds ratio: each figure is the cell of
    artifacts/study5/posthoc2.json it is said to be, the fence is beside them, and none of
    them is in the abstract."""
    tex = V1.read_text()
    assert tex.count(POST_HOC_2) == 1
    para = claims_lib.squash(tex.split(POST_HOC_2, 1)[1].split("\n\n", 1)[0])
    # After P1's material and before P2.
    assert tex.index("\\paragraph{P1.}") < tex.index(POST_HOC_2) < tex.index("\\paragraph{P2.}")
    p = _art("study5/posthoc2.json")
    assert p["note"].startswith("Post hoc") and "D107" in p["note"]
    shown, need = (
        p["end_state_shows_what_both_telemetry_logs_lost"],
        p["dependence_each_run_would_need"],
    )
    lost, rest = shown["lost_by_both_telemetry_logs"], shown["the_rest"]
    q = need["implied_odds_ratio"]
    by_factor = {w["factor"]: w["runs"] for w in need["within_a_factor_of_1"]}
    want = (
        f"lost {lost['actions']} actions, of which the end state shows {lost['shown']}, "
        f"a share of {lost['share']:.3f}",
        f"of the other {rest['actions']} actions it shows {rest['shown']}, "
        f"a share of {rest['share']:.3f}",
        f"defined in {need['defined']} of the {need['runs']} runs; in the other "
        f"{need['not_defined']} ",
        f"median is {q['median']:.3f} and its quartiles are {q['q1']:.3f} and {q['q3']:.3f}",
        f"{by_factor[1.25]} runs are within a factor of 1.25 of 1 and {by_factor[1.5]} "
        "within a factor of 1.5",
    )
    missing = [w for w in want if w not in para]
    assert not missing, f"the paragraph does not quote the artifact: {missing}"
    unfenced = [w for w in FENCE_2 if w not in para]
    assert not unfenced, f"the two descriptions are quoted without: {unfenced}"
    assert (need["runs"], shown["runs"], shown["runs_not_described"]) == (277, 277, 0)
    # The sentence that carries them carries the runs not in the test.
    assert "277 \\texttt{s1} runs in the test, 23 of the 300 planned set aside" in para
    abstract = tex.split("\\begin{abstract}", 1)[1].split("\\end{abstract}", 1)[0]
    figures = (lost["actions"], lost["shown"], rest["actions"], rest["shown"])
    shares = [f"{x:.3f}" for x in (lost["share"], rest["share"], q["q1"], q["median"], q["q3"])]
    in_abstract = [str(x) for x in (*figures, *shares) if str(x) in abstract]
    assert not in_abstract, f"post hoc figures in the abstract: {in_abstract}"
    assert "odds ratio" not in abstract


@pytest.mark.skipif(not V1.exists(), reason="lacuna-v1.tex not written")
def test_v1_uses_no_leaning_word():
    text = _v1_text()
    hits = [w for w in LEANING if re.search(w, text, flags=re.I)]
    assert not hits, f"words the study-5 registration bars: {hits}"


@pytest.mark.skipif(not V1.exists(), reason="lacuna-v1.tex not written")
def test_v1_tables_of_estimates_carry_the_floors():
    """AGENTS.md rule 5. A table of estimates is one whose header names an estimator."""
    names = re.compile(r"\\texttt\{(?:ll\\_\w+|chapman\\_\w+|seq\\_gap\w*|strat\\_bic)")
    judged, lacking = [], []
    for name in _inputs(V1):
        rows = (TABLES / f"{name}.tex").read_text().split("\\bottomrule", 1)[0]
        header = rows.split("\\toprule", 1)[1].split("\\midrule", 1)[0]
        if not names.search(header):
            continue
        judged.append(name)
        if not all(f.replace("_", "\\_") in rows for f in FLOORS):
            lacking.append(name)
    assert len(judged) >= 3, f"the check found only these tables of estimates: {judged}"
    assert not lacking, f"tables of estimates without all three floors: {lacking}"


# --- cell-bound gate for the body of the v1 paper ----------------------------
# The coarse gate above asks whether a number is anywhere in the artifacts. The tree
# holds so many numbers that a coverage typed from the wrong row, or off by one in its
# last decimal, is almost always "somewhere". Here each figure in the three sections
# that report studies 1 to 5 is bound, by the words around it, to one JSON path of one
# artifact (or to the frozen text that sets it), and must be that value rounded half-up
# to the decimals the paper shows.
#
# What must be bound: every number with a decimal point in these sections, and every
# whole number listed in BODY_CLAIMS. A new decimal in the prose with no claim fails.

R = "artifacts/robustness/"
S5 = "artifacts/study5/"
VERDICTS = R + "study5-verdicts.json"
CONFIRM5 = S5 + "confirm.json"
POST1, POST2, POST3 = S5 + "posthoc.json", S5 + "posthoc2.json", S5 + "posthoc3.json"
POST4 = S5 + "posthoc4.json"
POST5 = R + "study5-posthoc5.json"
POST6 = R + "study5-posthoc6.json"
EXACT5 = R + "study5-exact-profile.json"
RECOMP5 = R + "study5-recompute.json"
PREREG, PREREG5 = "docs/PRE-REGISTRATION.md", "docs/PREREG-STUDY5.md"

S_EARLIER = "Where the estimate fails: studies 1 to 4"
S_DESIGN = "Study 5: design"
S_RESULTS = "Study 5: results"

NUMBER = r"(?<![\w.])\d+(?:\.\d+)?(?![\w])"


def cell(context: str, source: str, *path, **extra) -> dict:
    """`context` marks one number with [[..]]; it is the value at `path` in `source`."""
    return {"context": context, "source": source, "path": list(path), **extra}


def stated(context: str, source: str) -> dict:
    """A constant a frozen text sets (a bar, a limit): it must be stated in `source`."""
    return {"context": context, "source": source, "constant": True}


def derived(context: str, source: str, how) -> dict:
    """A figure the artifact holds in pieces: `how` computes it from the loaded `source`."""
    return {"context": context, "source": source, "how": how}


def _ll_bic(*cell_path) -> tuple:
    return (*cell_path, "ll_bic", "coverage")


_PRECISION = ("runs", "confirm", "fin_mid/signature", "ll_bic")
_NEW_LOSS = "confirm/fin_mid/{}/all/0.05"
_S4_INDEP = ("text_parsed_control", "worlds_independent_loss", "fin_mid", "callid", "estimators")
_DOSE = "artifacts/robustness/mnar-dose.json"
_BASE = "artifacts/robustness/baselines.json"
_BURST = "artifacts/robustness/burst-loss.json"
_IC = "artifacts/robustness/interval-comparison.json"


def _base(key: str, field: str = "coverage") -> tuple:
    return ("cells", key, "linkage", "oracle", "estimators", "ll_bic", field)


def _s5(cond: str, est: str, field: str) -> tuple:
    return ("by_condition", cond, "estimators", est, field)


_SCORED = ("runs_set_aside", "estimator", "with_the_runs_set_aside_as_scored")
_POWER = ("runs_set_aside", "beside_the_power_log")
_WINDOW = (*_POWER, "windows")
_ON_BATTERY = (*_WINDOW, "on_battery_until_external_power")
_DEP = ("dependence_between_runs",)
_NEED = ("dependence_each_run_would_need",)
_SHOWN = ("end_state_shows_what_both_telemetry_logs_lost",)


def _misses(v: dict) -> list[dict]:
    return v["exploratory"]["not_covered"]["ll_sa_hom"]


def _below(v: dict) -> list[float]:
    """By how much each interval that ends below the true count falls short of it."""
    return [m["outside_by"] for m in _misses(v) if m["hi"] < m["actions"]]


def _above(v: dict) -> list[float]:
    return [m["outside_by"] for m in _misses(v) if m["lo"] > m["actions"]]


def _s1_actions(c: dict) -> list[int]:
    """The true count of each s1 run in the test."""
    aside = {r["run"] for r in c["runs_set_aside"]}
    return [r["actions"] for r in c["runs"] if r["condition"] == "s1" and r["run"] not in aside]


def _charge_at_last_battery_reading(p: dict) -> int:
    b = p["runs_set_aside"]["beside_the_power_log"]
    (at,) = [r for r in b["power_readings"] if r["at"] == b["last_reading_on_battery_before_it"]]
    assert at["source"] == "battery"
    return at["charge"]


# posthoc4.json (D118): where the error comes from, the bounded-dependence interval, and
# the limits on the design effect.
_ERR = ("where_the_error_comes_from", "from_the_analysis")
_FIFTH = ("where_the_error_comes_from", "from_the_run_folders", "by_fifth_of_a_session")
_GAMMA = ("dependence_bounds", "anchor_bounds")
_TAIL = ("design_effect_tail", "by_outcome", "miss")
_LIMITS = ("design_effect_tail", "misses", "upper_95")


def _fifth_missed(d: dict) -> list[dict]:
    return d["where_the_error_comes_from"]["from_the_run_folders"]["by_fifth_of_a_session"][
        "missed"
    ]


def _yardstick(d: dict) -> float:
    """The multiple of the chance deviation the artifact counts runs beyond."""
    (key,) = [
        k for k in d["where_the_error_comes_from"]["from_the_analysis"]["missed"] if "beyond" in k
    ]
    return float(key.split("_")[2])


def _still_missed(gamma: str):
    return lambda d: (
        d["dependence_bounds"]["anchor_bounds"][gamma]["runs"]
        - d["dependence_bounds"]["anchor_bounds"][gamma]["covered"]
    )


def _share(count, of):
    """A share from the two whole counts it is made of, each read by a function of the
    artifact. A share the artifact also stores is stored rounded to four places, and a
    figure rounded twice can land on the wrong side: 263 of 277 is 0.94946, stored as
    0.9495, which reads 0.950."""
    return lambda d: count(d) / of(d)


def _gamma_count(gamma: str, key: str):
    return lambda d: d["dependence_bounds"]["anchor_bounds"][gamma][key]


# study5-posthoc5.json (D129; moved by D131): the registered interval beside its placebos.
_P5 = ("by_condition", "s1")
_P5_REG = (*_P5, "registered_interval")
_P5_SAME = (*_P5, "placebo_union_plus_the_run_s_registered_width")
_P5_MED = (*_P5, "placebo_union_plus_the_median_registered_width")
_P5_FIT = (*_P5, "placebo_union_plus_a_constant_fitted_to_the_true_counts")
_P5_S2 = ("by_condition", "s2")
_P5_S2_SAME = (*_P5_S2, "placebo_union_plus_the_run_s_registered_width")


# posthoc6.json (D133): without the end state, where each relay has its own outage.
_P6_S1 = ("by_condition", "s1", "without_the_end_state")
_P6_S2 = ("by_condition", "s2", "without_the_end_state")
_P6_S2_REG = ("by_condition", "s2", "registered")
_P6_TOGETHER = ("by_condition", "s2", "both_relays_down_together_s")
_P6_BELOW, _P6_ABOVE = "interval_ends_below_the_true_count", "interval_starts_above_the_true_count"
_P6_RHO = ("overlap_against_error", "spearman_rho")


def _lost_in_fifth(i: int):
    return lambda d: _FIFTHS(d)["pooled"]["lost"][i]


def _FIFTHS(d: dict) -> dict:
    return d["where_the_error_comes_from"]["from_the_run_folders"]["by_fifth_of_a_session"]


def _one_end(i: int, rest: str):
    """The error for each lost action, as a share of an action, had every lost action sat
    in fifth `i` of its session and been shown at that fifth's pooled rate, from the
    counts by fifth. `rest` is the choice the figure rests on: "other fifths" takes the
    rest to be the actions of the other four fifths (what the artifact stores), "pooled"
    holds the rest at the rate the end state shows the actions not lost."""

    def how(d: dict) -> float:
        by = d["where_the_error_comes_from"]["from_the_analysis"]["shown_by_fifth_of_a_session"]
        actions, shown = by["actions"], by["shown"]
        if rest == "other fifths":
            others = (sum(shown) - shown[i]) / (sum(actions) - actions[i])
        else:
            assert rest == "pooled"
            two = _art("study5/posthoc2.json")["end_state_shows_what_both_telemetry_logs_lost"]
            assert sum(actions) == sum(two[k]["actions"] for k in _LOST_AND_REST)
            assert sum(shown) == sum(two[k]["shown"] for k in _LOST_AND_REST)
            others = two["the_rest"]["shown"] / two["the_rest"]["actions"]
        return abs(shown[i] / actions[i] - others) / others

    return how


_LOST_AND_REST = ("lost_by_both_telemetry_logs", "the_rest")


def _two_lists(run: dict) -> tuple[int, int, int]:
    """A run's table summed over planes as two lists: actions in both any telemetry and
    the end state, in telemetry alone, in the end state alone. Bit 2 of a history is the
    end state."""
    pooled = [sum(table[h] for table in run["tables"].values()) for h in range(8)]
    return sum(pooled[5:8]), sum(pooled[1:4]), pooled[4]


def _s1_runs(c: dict) -> list[dict]:
    return [r for r in c["runs"] if r["condition"] == "s1"]


def _odds_ratio_quartile(i: int):
    """Quartile `i` of the odds ratio each run would have needed, from the runs' tables
    and not from the artifact's cell, which is stored rounded to four places (0.8275 for
    the first, a tie at three)."""

    def how(c: dict) -> float:
        ratios = []
        for r in _s1_runs(c):
            both, tele, env = _two_lists(r)
            if tele > 0 and env > 0:
                ratios.append(both * (r["actions"] - both - tele - env) / (tele * env))
        return statistics.quantiles(ratios, n=4, method="inclusive")[i]

    return how


def _run_length(end):
    return lambda c: end(r["duration_s"] for r in _s1_runs(c))


def _width_ratio(key: str):
    """How many times wider the interval scaled by the dispersion is than the plain one."""
    return lambda d: (
        d["cells"][key]["ll_bic_hom"]["mean_width"] / (d["cells"][key]["ll_bic"]["mean_width"])
    )


BODY_CLAIMS: dict[str, list[dict]] = {
    S_EARLIER: [
        stated("with the bar of [[0.90]] on coverage", PREREG),
        # Linkage (studies 1 and 2).
        cell("is $[[0.893]] \\pm 0.006$", R + "precision.json", *_PRECISION, "coverage"),
        cell("$0.893 \\pm [[0.006]]$", R + "precision.json", *_PRECISION, "coverage_mcse"),
        cell("over [[30]] fresh loss seeds", R + "precision.json", "seeds", transform="span"),
        cell(
            "second row; [[0.401]] over 20 seeds",
            R + "transfer-precision.json",
            *_ll_bic("runs", "transfer", "transfer_mid/signature"),
        ),
        cell(
            "0.401 over [[20]] seeds",
            R + "transfer-precision.json",
            "seeds",
            transform="span",
        ),
        cell(
            "then [[0.948]] in back-office",
            R + "precision.json",
            *_ll_bic("runs", "confirm", "fin_mid/oracle"),
        ),
        cell(
            "and [[0.946]] in infra. Matching",
            R + "transfer-precision.json",
            *_ll_bic("runs", "transfer", "transfer_mid/oracle"),
        ),
        cell(
            "back-office figure ([[0.946]])",
            R + "linkage-arms.json",
            *_ll_bic("cells", "confirm/fin_mid/callid"),
        ),
        cell(
            "the infra one ([[0.859]])",
            R + "linkage-arms.json",
            *_ll_bic("cells", "transfer/transfer_mid/callid"),
        ),
        cell(
            "three logs coverage is [[0.094]]",
            R + "new-loss.json",
            *_ll_bic("cells", _NEW_LOSS.format("dup"), "callid"),
        ),
        cell(
            "three it is [[0.000]]",
            R + "new-loss.json",
            *_ll_bic("cells", _NEW_LOSS.format("phantom_forged"), "callid"),
        ),
        # Itemised channels (study 3).
        cell("The agent ran [[0.856]] of its", R + "bypass-verdicts.json", "B0", "share"),
        cell(
            "of its [[1283]] actions through the tool",
            R + "bypass-analysis-bypass-llm.json",
            "descriptive",
            "n_true",
        ),
        cell(
            "a gap in [[0.995]] of replicates",
            R + "bypass-verdicts.json",
            "B3",
            "ll_bic_detects_gap",
        ),
        cell(
            "from the ledger, restores [[0.949]]",
            R + "bypass-counterfactuals.json",
            *("runs", "bypass-llm", "worlds", "parsed_scripts", "fin_mid", "callid"),
            *("estimators", "ll_bic", "coverage"),
        ),
        # Batches lost as one (study 4).
        cell("Coverage is then [[0.469]]", R + "study4-verdicts.json", "tests", "A2n", "coverage"),
        cell(
            "one by one give [[0.952]]",
            R + "study4-adversary-s4-neutral.json",
            *_ll_bic(*_S4_INDEP),
        ),
        cell(
            "the pair is [[0.610]] against", R + "study4-verdicts.json", "tests", "A2", "coverage"
        ),
        cell(
            "0.610 against [[0.940]]",
            R + "study4-adversary-s4-l2.json",
            *_ll_bic(*_S4_INDEP),
        ),
        cell(
            "second model [[0.335]] against",
            R + "study4-adversary-s4-qwen-bypass.json",
            *("text_parsed_control", "headline", "callid", "coverage"),
        ),
        cell(
            "0.335 against [[0.941]]",
            R + "study4-adversary-s4-qwen-bypass.json",
            *_ll_bic(*_S4_INDEP),
        ),
        cell("model routed [[0.970]] of", R + "study4-verdicts.json", "tests", "Q0", "share"),
        cell(
            "([[11]] of 23 episodes used no script",
            R + "study4-adversary-s4-l2.json",
            "behaviour",
            "episodes_with_share_zero",
        ),
        cell(
            "(11 of [[23]] episodes used no script",
            R + "study4-adversary-s4-l2.json",
            "behaviour",
            "episodes",
        ),
        cell(
            "against [[1]] under the neutral prompt",
            R + "study4-adversary-s4-neutral.json",
            "behaviour",
            "episodes_with_share_zero",
        ),
        # Loss that depends on the action (post hoc): the series of doses.
        cell("to [[0.647]] and a fifth", _DOSE, *_ll_bic("op_keyed", "1.1/oracle")),
        cell("a fifth more to [[0.187]], on", _DOSE, *_ll_bic("op_keyed", "1.2/oracle")),
        cell("[[0.303]] at three tenths more", _DOSE, *_ll_bic("op_keyed", "1.3/oracle")),
        cell("[[0.517]] at two fifths", _DOSE, *_ll_bic("op_keyed", "1.4/oracle")),
        cell("[[0.857]] at three fifths", _DOSE, *_ll_bic("op_keyed", "1.6/oracle")),
        cell("[[0.907]] at four fifths", _DOSE, *_ll_bic("op_keyed", "1.8/oracle")),
        cell(
            "mean width is [[1902.9]] actions",
            _DOSE,
            *("op_keyed", "1.8/oracle", "ll_bic", "mean_width"),
        ),
        cell(
            "against [[38.9]] with no excess",
            _DOSE,
            *("op_keyed", "1/oracle", "ll_bic", "mean_width"),
        ),
        cell("([[300]] replicates a dose)", _DOSE, "reps"),
        # The same dose in the table, on other seeds: the two must not be confused.
        cell("prints [[0.254]] for the fifth-more dose", _BASE, *_base("mnar_op_x1.2")),
        cell(
            "where the series gives [[0.187]]",
            _DOSE,
            *_ll_bic("op_keyed", "1.2/oracle"),
        ),
        cell("with [[500]] replicates (Monte Carlo", _BASE, *_base("mnar_op_x1.2", "reps")),
        cell(
            "standard errors [[0.0195]] there",
            _BASE,
            *_base("mnar_op_x1.2", "coverage_mcse"),
        ),
        cell(
            "and [[0.0225]] in the series",
            _DOSE,
            *("op_keyed", "1.2/oracle", "ll_bic", "coverage_mcse"),
        ),
        # Loss in blocks (post hoc): three sets of seeds, three artifacts.
        cell(
            "With [[12]] consecutive actions lost",
            _BURST,
            *("cells", "confirm/financial/indep/w12", "width"),
        ),
        cell(
            "back-office is [[0.559]] over 2000",
            _BURST,
            *_ll_bic("cells", "confirm/financial/indep/w12"),
        ),
        cell(
            "0.559 over [[2000]] replicates",
            _BURST,
            *("cells", "confirm/financial/indep/w12", "ll_bic", "reps"),
        ),
        cell(
            "replicates and [[0.802]] in infra",
            _BURST,
            *_ll_bic("cells", "transfer/full/indep/w12"),
        ),
        cell("intervals ([[0.566]] and 0.795)", _IC, *_ll_bic("cells", "burst/confirm/w12")),
        cell("(0.566 and [[0.795]])", _IC, *_ll_bic("cells", "burst/transfer/w12")),
        cell("on a third ([[0.574]])", _BASE, *_base("burst_w12")),
        cell(
            "restores [[0.952]] in back-office",
            _IC,
            *("cells", "burst/confirm/w12", "ll_bic_hom", "coverage"),
        ),
        cell(
            "and [[0.994]] in infra, at",
            _IC,
            *("cells", "burst/transfer/w12", "ll_bic_hom", "coverage"),
        ),
        derived("at [[2.5]] to 3 times the width", _IC, _width_ratio("burst/transfer/w12")),
        derived("at 2.5 to [[3]] times the width", _IC, _width_ratio("burst/confirm/w12")),
        cell(
            "gives [[0.894]] on a pool of longer",
            _IC,
            *("cells", "burst/long-60/w12", "ll_bic_hom", "coverage"),
        ),
        cell(
            "[[1000]] replicates a cell",
            _IC,
            *("cells", "session/shared/confirm/full", "ll_bic", "reps"),
        ),
        cell(
            "interval covers [[0.495]] in back-office",
            _IC,
            *("cells", "session/shared/confirm/full", "ll_bic_hom", "coverage"),
        ),
        cell(
            "and [[0.174]] in infra, against",
            _IC,
            *("cells", "session/shared/transfer/full", "ll_bic_hom", "coverage"),
        ),
        cell(
            "against [[0.432]] and 0.124",
            _IC,
            *_ll_bic("cells", "session/shared/confirm/full"),
        ),
        cell(
            "0.432 and [[0.124]] for the plain",
            _IC,
            *_ll_bic("cells", "session/shared/transfer/full"),
        ),
        cell(
            "other loss seeds and [[500]] replicates",
            _BASE,
            *_base("shared_quality_fin", "reps"),
        ),
        cell("covers [[0.194]] there", _BASE, *_base("shared_quality_fin")),
        # The caption of the figure: study 5's three rows.
        # The caption of the table: the two rows on other loss seeds than the abstract's.
        cell("unseen operations is [[0.254]] here", _BASE, *_base("mnar_op_x1.2")),
        cell("[[0.187]] in the series of doses", _DOSE, *_ll_bic("op_keyed", "1.2/oracle")),
        cell("loss in blocks is [[0.574]] here", _BASE, *_base("burst_w12")),
        cell(
            "[[0.559]] in the series of block lengths",
            _BURST,
            *_ll_bic("cells", "confirm/financial/indep/w12"),
        ),
        stated("Coverage against the [[0.90]] bar (dashed)", PREREG5),
        cell(
            "covered [[269]] of 277 \\texttt{s1} runs left",
            VERDICTS,
            "primary",
            "coverage",
            "covered",
        ),
        cell(
            "covered 269 of [[277]] \\texttt{s1} runs left",
            VERDICTS,
            "primary",
            "coverage",
            "runs",
        ),
        cell(
            "[[23]] of the 300 planned \\texttt{s1} runs were set aside",
            VERDICTS,
            "P1_not_in_test_as_uncovered",
            "not_in_test",
        ),
        cell(
            "it is [[269]] of 300, whose interval",
            VERDICTS,
            "P1_not_in_test_as_uncovered",
            "covered",
        ),
        cell(
            "it is 269 of [[300]], whose interval",
            VERDICTS,
            "P1_not_in_test_as_uncovered",
            "runs",
        ),
        cell("post hoc: [[288]] of 300", POST3, *_SCORED, "no_record_as_uncovered", "covered"),
        cell("post hoc: 288 of [[300]]", POST3, *_SCORED, "no_record_as_uncovered", "runs"),
        cell("true count in [[261]] of the 277 \\texttt{s1} runs", POST5, *_P5_SAME, "covered"),
        cell("in 261 of the [[277]] \\texttt{s1} runs", POST5, *_P5_SAME, "runs"),
        cell(
            "with the [[20]] runs set aside that left a full record",
            POST3,
            "runs_set_aside",
            "estimator",
            "with_a_full_record",
        ),
    ],
    S_DESIGN: [
        cell("A run replays [[24]] sessions", POST3, *_DEP, "sessions_a_run"),
        cell("The plan is [[420]] runs", CONFIRM5, "planned_runs"),
        stated("is at or above [[0.90]] and under", PREREG5),
        stated("and under [[0.05]] of intervals", PREREG5),
        stated("one-sided [[97.5]]\\% lower bound", PREREG5),
        stated("is above [[0.5]], a tie", PREREG5),
        cell("fewer than [[270]] \\texttt{s1} runs left", VERDICTS, "min_runs"),
        stated("in no log under [[0.02]]", PREREG5),
        stated("loses under [[0.01]] of a plane", PREREG5),
        stated("more than [[0.25]] s late", PREREG5),
        stated("more than [[0.5]] s from the driver", PREREG5),
    ],
    S_RESULTS: [
        # The runs.
        cell("All [[420]] runs were made", CONFIRM5, "runs_read"),
        cell("set aside [[34]] of them", VERDICTS, "runs_set_aside"),
        cell("[[2]] of 60 in \\texttt{s0}", VERDICTS, "runs_set_aside_by", "s0", "integrity"),
        cell("2 of [[60]] in \\texttt{s0}", CONFIRM5, "planned_by_condition", "s0"),
        cell("[[23]] of 300 in \\texttt{s1}", VERDICTS, "runs_set_aside_by", "s1", "integrity"),
        cell("23 of [[300]] in \\texttt{s1}", CONFIRM5, "planned_by_condition", "s1"),
        cell("[[9]] of 60 in \\texttt{s2}", VERDICTS, "runs_set_aside_by", "s2", "integrity"),
        cell("9 of [[60]] in \\texttt{s2}", CONFIRM5, "planned_by_condition", "s2"),
        cell(
            "[[277]] \\texttt{s1} runs are left",
            VERDICTS,
            *("primary", "gates", "runs_passing_integrity"),
        ),
        cell("against a bar of [[270]]", VERDICTS, "min_runs"),
        cell(
            "in no log is [[0.068]]",
            VERDICTS,
            *("primary", "gates", "mean_union_missed_share"),
        ),
        derived("run has [[316]] to 353 actions", CONFIRM5, lambda c: min(_s1_actions(c))),
        derived("run has 316 to [[353]] actions", CONFIRM5, lambda c: max(_s1_actions(c))),
        # P1.
        cell(
            "covered [[269]] of 277 \\texttt{s1} runs (Wilson",
            VERDICTS,
            *("primary", "coverage", "covered"),
        ),
        cell(
            "covered 269 of [[277]] \\texttt{s1} runs (Wilson",
            VERDICTS,
            *("primary", "coverage", "runs"),
        ),
        cell("(Wilson [[0.944]] to 0.985) and no", VERDICTS, "primary", "coverage", "wilson_lo"),
        cell("(Wilson 0.944 to [[0.985]]) and no", VERDICTS, "primary", "coverage", "wilson_hi"),
        cell(
            "[[23]] of the 300 planned \\texttt{s1} runs were set aside on integrity",
            VERDICTS,
            "P1_not_in_test_as_uncovered",
            "not_in_test",
        ),
        cell(
            "23 of the [[300]] planned \\texttt{s1} runs were set aside on integrity",
            VERDICTS,
            "P1_not_in_test_as_uncovered",
            "planned",
        ),
        cell("it is [[269]] of 300, Wilson", VERDICTS, "P1_not_in_test_as_uncovered", "covered"),
        cell("it is 269 of [[300]], Wilson", VERDICTS, "P1_not_in_test_as_uncovered", "runs"),
        cell(
            "Wilson [[0.857]] to 0.926, which", VERDICTS, "P1_not_in_test_as_uncovered", "wilson", 0
        ),
        cell(
            "Wilson 0.857 to [[0.926]], which", VERDICTS, "P1_not_in_test_as_uncovered", "wilson", 1
        ),
        stated("which straddles the [[0.90]] bar", PREREG5),
        cell("pool draw [[24]] of the same 72 sessions", POST3, *_DEP, "sessions_a_run"),
        cell("pool draw 24 of the same [[72]] sessions", POST3, *_DEP, "sessions_a_pool"),
        derived("by [[1]] to 5 actions", VERDICTS, lambda v: min(_below(v))),
        derived("by 1 to [[5]] actions", VERDICTS, lambda v: max(_below(v))),
        derived("one starts [[9]] above it", VERDICTS, lambda v: _above(v)[0]),
        # The runs set aside (post hoc).
        cell("Of the [[34]] runs set aside over", POST3, *_POWER, "set_aside"),
        cell("three conditions, [[8]] had a call", POST3, *_POWER, "by_kind", "long"),
        cell(
            "[[3]] were made before the retained log",
            POST3,
            *_POWER,
            "long",
            "before_the_log_begins",
        ),
        cell("each of the other [[5]] sits beside", POST3, *_POWER, "long", "beside_a_sleep"),
        cell(
            "each of the [[6]] sleeps the log records",
            POST3,
            *_POWER,
            "sleeps_while_runs_were_made",
            "sleeps",
        ),
        cell("Another [[21]] had a call late", POST3, *_POWER, "by_kind", "short"),
        derived(
            "remaining [[5]] left no record or delivered no line",
            POST3,
            lambda p: sum(
                p["runs_set_aside"]["beside_the_power_log"]["by_kind"][k]
                for k in ("no record", "no access line")
            ),
        ),
        cell("Of the [[21]], 17 are among", POST3, *_POWER, "by_kind", "short"),
        cell("Of the 21, [[17]] are among", POST3, *_ON_BATTERY, "set_aside_short"),
        cell("among the [[58]] runs started", POST3, *_ON_BATTERY, "runs"),
        derived("at [[11]]\\% charge", POST3, _charge_at_last_battery_reading),
        cell(
            "against [[3]] among the 314 runs before",
            POST3,
            *_WINDOW,
            "before_the_last_battery_reading",
            "set_aside_short",
        ),
        cell(
            "3 among the [[314]] runs before",
            POST3,
            *_WINDOW,
            "before_the_last_battery_reading",
            "runs",
        ),
        cell(
            "and [[1]] among the 45 after",
            POST3,
            *_WINDOW,
            "after_external_power",
            "set_aside_short",
        ),
        cell("1 among the [[45]] after", POST3, *_WINDOW, "after_external_power", "runs"),
        cell(
            "([[2]] of 9 in \\texttt{s0}",
            POST3,
            *_ON_BATTERY,
            "by_condition",
            "s0",
            "set_aside_short",
        ),
        cell("(2 of [[9]] in \\texttt{s0}", POST3, *_ON_BATTERY, "by_condition", "s0", "runs"),
        cell(
            "against [[11]] of 41 in \\texttt{s1}",
            POST3,
            *_ON_BATTERY,
            "by_condition",
            "s1",
            "set_aside_short",
        ),
        cell(
            "against 11 of [[41]] in \\texttt{s1}",
            POST3,
            *_ON_BATTERY,
            "by_condition",
            "s1",
            "runs",
        ),
        cell(
            "and [[4]] of 8 in \\texttt{s2}",
            POST3,
            *_ON_BATTERY,
            "by_condition",
            "s2",
            "set_aside_short",
        ),
        cell("and 4 of [[8]] in \\texttt{s2}", POST3, *_ON_BATTERY, "by_condition", "s2", "runs"),
        cell(
            "[[20]] of the 23 left a full record",
            POST3,
            "runs_set_aside",
            "estimator",
            "with_a_full_record",
        ),
        cell(
            "20 of the [[23]] left a full record",
            POST3,
            "runs_set_aside",
            "estimator",
            "set_aside",
        ),
        derived(
            "full record and [[3]] left none",
            POST3,
            lambda p: len(p["runs_set_aside"]["estimator"]["with_no_record"]),
        ),
        cell("true count in [[19]], which", POST3, "runs_set_aside", "estimator", "covered"),
        cell("count is [[288]] of 297", POST3, *_SCORED, "runs_with_a_record", "covered"),
        cell("count is 288 of [[297]]", POST3, *_SCORED, "runs_with_a_record", "runs"),
        cell("and [[288]] of 300 with the", POST3, *_SCORED, "no_record_as_uncovered", "covered"),
        cell("and 288 of [[300]] with the", POST3, *_SCORED, "no_record_as_uncovered", "runs"),
        cell("(Wilson [[0.931]] to 0.977)", POST3, *_SCORED, "no_record_as_uncovered", "wilson", 0),
        cell("(Wilson 0.931 to [[0.977]])", POST3, *_SCORED, "no_record_as_uncovered", "wilson", 1),
        # Dependence between runs (post hoc).
        cell("pool holds [[72]] sessions", POST3, *_DEP, "sessions_a_pool"),
        cell("each run draws [[24]] of them", POST3, *_DEP, "sessions_a_run"),
        cell(
            "up to a design effect of [[4.05]]",
            POST1,
            *_DEP,
            "largest_design_effect_at_or_above_the_bar",
        ),
        cell("they share, [[8.0]] on average", POST3, *_DEP, "shared_sessions", "mean"),
        cell("over the [[12652]] pairs of runs", POST3, *_DEP, "pairs_of_one_pool"),
        cell("is estimated at [[0.063]]", POST3, *_DEP, "by_outcome", "miss", "rho"),
        cell("$p=[[0.244]]$", POST3, *_DEP, "by_outcome", "miss", "p_one_sided"),
        cell(
            "a design effect of [[2.92]], at which",
            POST3,
            *_DEP,
            "by_outcome",
            "miss",
            "design_effect",
        ),
        cell(
            "the lower end is [[0.915]]",
            POST3,
            *_DEP,
            "wilson_lo_at_the_design_effect_for_misses",
        ),
        cell(
            "is a design effect of [[7.51]], past",
            POST3,
            *_DEP,
            "by_outcome",
            "miss",
            "design_effect_upper_95",
        ),
        # Two descriptions made after the verdicts were read (post hoc).
        cell("over the [[277]] \\texttt{s1} runs in the test", POST2, *_SHOWN, "runs"),
        cell("lost [[15475]] actions", POST2, *_SHOWN, "lost_by_both_telemetry_logs", "actions"),
        cell("shows [[9223]], a share", POST2, *_SHOWN, "lost_by_both_telemetry_logs", "shown"),
        cell("a share of [[0.596]];", POST2, *_SHOWN, "lost_by_both_telemetry_logs", "share"),
        cell("of the other [[76617]] actions", POST2, *_SHOWN, "the_rest", "actions"),
        cell("it shows [[46294]], a share", POST2, *_SHOWN, "the_rest", "shown"),
        cell("a share of [[0.604]].", POST2, *_SHOWN, "the_rest", "share"),
        cell("defined in [[274]] of the 277 runs", POST2, *_NEED, "defined"),
        cell("defined in 274 of the [[277]] runs", POST2, *_NEED, "runs"),
        cell("in the other [[3]] the end state", POST2, *_NEED, "not_defined"),
        cell("Its median is [[1.039]]", POST2, *_NEED, "implied_odds_ratio", "median"),
        derived("its quartiles are [[0.828]]", CONFIRM5, _odds_ratio_quartile(0)),
        cell("0.828 and [[1.288]];", POST2, *_NEED, "implied_odds_ratio", "q3"),
        cell("[[137]] runs are within", POST2, *_NEED, "within_a_factor_of_1", 0, "runs"),
        cell(
            "within a factor of [[1.25]] of 1", POST2, *_NEED, "within_a_factor_of_1", 0, "factor"
        ),
        cell("and [[201]] within a factor", POST2, *_NEED, "within_a_factor_of_1", 1, "runs"),
        cell("201 within a factor of [[1.5]].", POST2, *_NEED, "within_a_factor_of_1", 1, "factor"),
        # P2.
        cell(
            "\\texttt{seq\\_gap\\_tail} in [[223]] runs",
            VERDICTS,
            *("primary", "paired", "seq_gap_tail", "wins"),
        ),
        cell(
            "(exact lower bound [[0.753]])",
            VERDICTS,
            *("primary", "paired", "seq_gap_tail", "lower_97_5"),
        ),
        cell(
            "\\texttt{union\\_count} in [[261]], with",
            VERDICTS,
            *("primary", "paired", "union_count", "wins"),
        ),
        cell("in 261, with [[3]] ties", VERDICTS, *("primary", "paired", "union_count", "ties")),
        cell("3 ties ([[0.908]])", VERDICTS, *("primary", "paired", "union_count", "lower_97_5")),
        cell(
            "already exact in [[2]] runs",
            VERDICTS,
            *("primary", "gates", "runs_with_nothing_in_no_log"),
        ),
        cell(
            "covered [[34]] of the 277 runs, \\texttt{union\\_count}",
            CONFIRM5,
            *_s5("s1", "seq_gap_tail", "covered"),
        ),
        cell(
            "covered 34 of the [[277]] runs, \\texttt{union\\_count}",
            CONFIRM5,
            *_s5("s1", "seq_gap_tail", "runs"),
        ),
        cell(
            "\\texttt{union\\_count} [[2]], \\texttt{trust\\_trace} none",
            VERDICTS,
            *("floors", "union_count", "covered"),
        ),
        # Q3, without the end state.
        cell("[[10]] of 277 runs covered", VERDICTS, *("Q3_without_env", "coverage", "covered")),
        cell("10 of [[277]] runs covered", VERDICTS, *("Q3_without_env", "coverage", "runs")),
        cell(
            "covered (Wilson [[0.020]] to 0.065)",
            VERDICTS,
            *("Q3_without_env", "coverage", "wilson_lo"),
        ),
        cell(
            "covered (Wilson 0.020 to [[0.065]])",
            VERDICTS,
            *("Q3_without_env", "coverage", "wilson_hi"),
        ),
        cell(
            "[[4]] wins and a tie against",
            VERDICTS,
            *("Q3_without_env", "paired", "seq_gap_tail", "wins"),
        ),
        cell(
            "and [[3]] wins against \\texttt{union\\_count}",
            VERDICTS,
            *("Q3_without_env", "paired", "union_count", "wins"),
        ),
        cell(
            "mean error is $-[[54.3]]$ actions",
            VERDICTS,
            *("Q3_without_env", "coverage", "mean_error"),
            transform="abs",
        ),
        # Without the end state, on separate outages, post hoc (posthoc6.json, D133).
        cell("of the [[267]] intervals of", POST6, *_P6_S1, _P6_BELOW),
        cell("covered [[9]] of its 51 runs, and", POST6, *_P6_S2, "covered"),
        cell("covered 9 of its [[51]] runs, and", POST6, *_P6_S2, "runs"),
        cell("[[23]] intervals end below the true count and 19", POST6, *_P6_S2, _P6_BELOW),
        cell("end below the true count and [[19]] start above", POST6, *_P6_S2, _P6_ABOVE),
        cell("mean error of $+[[2.4]]$ actions", POST6, *_P6_S2, "error", "mean"),
        cell("absolute error is [[29.5]] actions", POST6, *_P6_S2, "error", "median_abs"),
        cell("run from [[88.0]] low", POST6, *_P6_S2, "error", "least", transform="abs"),
        cell("to [[201.8]] high", POST6, *_P6_S2, "error", "most"),
        cell("a median of [[11.5]] s and", POST6, *_P6_TOGETHER, "median"),
        cell("not at all in [[10]] runs: over", POST6, *_P6_TOGETHER, "runs_with_none"),
        cell("over the [[51]] runs the rank correlation", POST6, *_P6_S2, "runs"),
        cell("the error is $-[[0.657]]$", POST6, *_P6_S2, *_P6_RHO, transform="abs"),
        cell("against $-[[0.040]]$ for", POST6, *_P6_S2_REG, *_P6_RHO, transform="abs"),
        derived(
            "left, [[9]] of the 60 planned set aside, and no subset",
            CONFIRM5,
            lambda c: (
                c["planned_by_condition"]["s2"]
                - c["by_condition"]["s2"]["gates"]["runs_passing_integrity"]
            ),
        ),
        cell(
            "left, 9 of the [[60]] planned set aside, and no subset",
            CONFIRM5,
            "planned_by_condition",
            "s2",
        ),
        # Control and the heavy condition.
        # The run with no point, against the exact profile and the second machine (D153, D140).
        cell("all [[58]] control tables", EXACT5, "s0_runs_by_empty_cells", "5", "runs"),
        cell(
            "gave a point on [[57]] of them",
            EXACT5,
            *("s0_runs_by_empty_cells", "5", "sealed_with_a_point"),
        ),
        cell("an interval from [[325]] to 326", EXACT5, "differing_runs", 0, "exact", "lo"),
        cell("an interval from 325 to [[326]]", EXACT5, "differing_runs", 0, "exact", "hi"),
        cell("end for end, on [[385]] of the 386", EXACT5, "sealed_interval_is_the_exact_one"),
        cell("on 385 of the [[386]] runs scored", EXACT5, "runs"),
        # Beside the primary estimator: the comparator that moved (study5-recompute.json, D140).
        cell(
            "interval on [[350]] of the 386 runs and changed",
            RECOMP5,
            *("analysis_again", "estimates", "ll_bic_boot", "same_ends_and_flags"),
        ),
        cell(
            "interval on 350 of the [[386]] runs and changed",
            RECOMP5,
            *("analysis_again", "estimates", "ll_bic_boot", "runs"),
        ),
        derived(
            "changed whether it covered on [[2]].",
            RECOMP5,
            lambda c: len(c["analysis_again"]["estimates"]["ll_bic_boot"]["covers_changed"]),
        ),
        cell("[[58]] of the 60 \\texttt{s0} runs", VERDICTS, "control", "coverage", "runs"),
        cell("58 of the [[60]] \\texttt{s0} runs", CONFIRM5, "planned_by_condition", "s0"),
        cell("[[51]] of its 60 runs", CONFIRM5, *_s5("s2", "ll_sa_hom", "runs")),
        cell("51 of its [[60]] runs", CONFIRM5, "planned_by_condition", "s2"),
        cell("covered [[49]] of them", CONFIRM5, *_s5("s2", "ll_sa_hom", "covered")),
        cell("of them (Wilson [[0.868]] to", CONFIRM5, *_s5("s2", "ll_sa_hom", "wilson_lo")),
        cell("(Wilson 0.868 to [[0.989]])", CONFIRM5, *_s5("s2", "ll_sa_hom", "wilson_hi")),
        cell("union was exact in [[18]] of those", CONFIRM5, *_s5("s2", "union_count", "covered")),
        cell(
            "in [[25]] of the 51, which",
            CONFIRM5,
            *("by_condition", "s2", "paired", "ll_sa_hom", "union_count", "wins"),
        ),
        cell(
            "under half, with [[15]] ties",
            CONFIRM5,
            *("by_condition", "s2", "paired", "ll_sa_hom", "union_count", "ties"),
        ),
        cell(
            "\\texttt{seq\\_gap\\_tail} in [[28]], with",
            CONFIRM5,
            *("by_condition", "s2", "paired", "ll_sa_hom", "seq_gap_tail", "wins"),
        ),
        cell(
            "in 28, with [[15]] ties",
            CONFIRM5,
            *("by_condition", "s2", "paired", "ll_sa_hom", "seq_gap_tail", "ties"),
        ),
        # Beside the primary estimator.
        cell(
            "in [[224]] runs against 223",
            CONFIRM5,
            *("by_condition", "s1", "paired", "chapman_te", "seq_gap_tail", "wins"),
        ),
        cell(
            "224 runs against [[223]]",
            VERDICTS,
            *("primary", "paired", "seq_gap_tail", "wins"),
        ),
        cell(
            "error of [[4.0]] actions against",
            CONFIRM5,
            *_s5("s1", "chapman_te", "median_abs_error"),
        ),
        cell(
            "actions against [[3.9]].",
            VERDICTS,
            *("primary", "coverage", "median_abs_error"),
        ),
        cell("interval covered [[250]] of the 277", CONFIRM5, *_s5("s1", "chapman_te", "covered")),
        cell("interval covered 250 of the [[277]]", CONFIRM5, *_s5("s1", "chapman_te", "runs")),
        cell(
            "closer in [[219]] of the 277",
            POST1,
            *("gap_baseline_that_reads_the_end_state", "wins"),
        ),
        cell(
            "closer in 219 of the [[277]]",
            POST1,
            *("gap_baseline_that_reads_the_end_state", "runs"),
        ),
        cell(
            "(lower bound [[0.738]])",
            POST1,
            *("gap_baseline_that_reads_the_end_state", "lower_97_5"),
        ),
        # The figure's caption.
        stated("against the [[0.90]] bar (dashed). The first three rows", PREREG5),
        # The fourth caveat of P1: the placebo beside the pass (posthoc5.json, D132).
        cell("covered [[261]] of these 277 runs", POST5, *_P5_SAME, "covered"),
        cell("covered 261 of these [[277]] runs", POST5, *_P5_SAME, "runs"),
        # What the interval says beyond its width, post hoc (study5-posthoc5.json, D129).
        cell("hid a median of [[22]] actions", POST5, *_P5, "actions_in_no_log", "median"),
        cell(
            "over that count is [[1.50]]",
            POST5,
            *_P5_REG,
            "width_over_actions_in_no_log",
            "median",
        ),
        cell("true count in [[261]] of the 277 runs (Wilson", POST5, *_P5_SAME, "covered"),
        cell("true count in 261 of the [[277]] runs (Wilson", POST5, *_P5_SAME, "runs"),
        cell("runs (Wilson [[0.908]] to 0.964)", POST5, *_P5_SAME, "wilson_lo"),
        cell("runs (Wilson 0.908 to [[0.964]])", POST5, *_P5_SAME, "wilson_hi"),
        cell("registered width of [[32]] actions", POST5, *_P5_MED, "c"),
        cell("it held [[211]] runs", POST5, *_P5_MED, "covered"),
        cell("registered interval is [[48]] actions", POST5, *_P5_FIT, "c"),
        cell("union count in [[232]] runs", POST5, *_P5_REG, "lower_end_above_the_union_count"),
        cell(
            "of the [[275]] that hid an action", POST5, *_P5, "actions_in_no_log", "runs_with_any"
        ),
        cell(
            "[[7]] of its intervals end below",
            POST5,
            *_P5_REG,
            "interval_ends_below_the_true_count",
        ),
        cell(
            "against [[16]] of the placebo's",
            POST5,
            *_P5_SAME,
            "interval_ends_below_the_true_count",
        ),
        cell(
            "the width plus [[40]] times",
            POST5,
            *("interval_score", "penalty_per_action_outside"),
        ),
        cell("is [[36.1]] actions, against", POST5, *_P5_REG, "mean_interval_score"),
        cell("against [[41.9]] for the placebo", POST5, *_P5_SAME, "mean_interval_score"),
        cell(
            "[[39.5]] for the \\texttt{chapman\\_te} interval",
            POST5,
            *_P5,
            "beside_it",
            "mean_interval_score",
        ),
        cell("and [[53.3]] for the single length", POST5, *_P5_FIT, "mean_interval_score"),
        cell("single length of [[48]]. In", POST5, *_P5_FIT, "c"),
        cell("median of [[4]] actions", POST5, *_P5_S2, "actions_in_no_log", "median"),
        cell("placebo held [[50]] of the 51 runs", POST5, *_P5_S2_SAME, "covered"),
        cell("placebo held 50 of the [[51]] runs", POST5, *_P5_S2_SAME, "runs"),
        cell(
            "51 runs against [[49]], and its score",
            POST5,
            *_P5_S2,
            "registered_interval",
            "covered",
        ),
        cell("score is [[16.4]] against 18.7", POST5, *_P5_S2_SAME, "mean_interval_score"),
        cell("16.4 against [[18.7]]", POST5, *_P5_S2, "registered_interval", "mean_interval_score"),
        # Three further descriptions, post hoc (posthoc4.json, D118).
        cell(
            "[[0.441]] of those in the first fifth",
            POST4,
            *_ERR,
            "shown_by_fifth_of_a_session",
            "first",
        ),
        cell("[[0.807]] of those in the last", POST4, *_ERR, "shown_by_fifth_of_a_session", "last"),
        derived(
            "([[0.240]] of them in the first fifth",
            POST4,
            _share(_lost_in_fifth(0), lambda d: sum(_FIFTHS(d)["pooled"]["lost"])),
        ),
        cell(
            "fifth against [[0.222]] of the rest", POST4, *_FIFTH, "pooled", "share_of_the_rest", 0
        ),
        cell(
            "and [[0.158]] against 0.170 in the last",
            POST4,
            *_FIFTH,
            "pooled",
            "share_of_the_lost",
            4,
        ),
        cell(
            "0.158 against [[0.170]] in the last", POST4, *_FIFTH, "pooled", "share_of_the_rest", 4
        ),
        cell("two shares, $-[[0.008]]$, place", POST4, *_FIFTH, "pooled", "gap", transform="abs"),
        cell("place accounts for $-[[0.006]]$", POST4, *_FIFTH, "pooled", "mix", transform="abs"),
        cell(
            "within a fifth for $-[[0.002]]$", POST4, *_FIFTH, "pooled", "within", transform="abs"
        ),
        cell(
            "carries [[0.227]] of the variance",
            POST4,
            *_FIFTH,
            "share_of_the_variance_of_the_gap",
            "mix",
        ),
        cell(
            "part within a fifth [[0.773]]",
            POST4,
            *_FIFTH,
            "share_of_the_variance_of_the_gap",
            "within",
        ),
        derived("more than [[1.96]] times the deviation", POST4, _yardstick),
        cell(
            "as it was in [[14]] of the 268",
            POST4,
            *_ERR,
            "covered",
            "gap_beyond_1.96_chance_deviations",
        ),
        cell("14 of the [[268]] covered runs", POST4, *_ERR, "covered", "runs_with_a_lost_action"),
        cell("median width [[16]] actions", POST4, *_ERR, "missed", "width", "median"),
        cell("16 actions against [[32]])", POST4, *_ERR, "covered", "width", "median"),
        derived(
            "is the smaller part in [[7]]",
            POST4,
            lambda d: sum(abs(m["mix"]) < abs(m["within"]) for m in _fifth_missed(d)),
        ),
        cell(
            "[[4]] of the 8 would hold",
            POST4,
            *_FIFTH,
            "interval_moved",
            "missed_that_cover_without_mix",
        ),
        cell("4 of the [[8]] would hold", POST4, *_FIFTH, "interval_moved", "missed_runs"),
        cell(
            "and [[4]] covered runs would not",
            POST4,
            *_FIFTH,
            "interval_moved",
            "covered_that_miss_without_mix",
        ),
        cell(
            "within a fifth, all [[8]] would",
            POST4,
            *_FIFTH,
            "interval_moved",
            "missed_that_cover_without_within",
        ),
        derived("would be [[0.32]] of an action low", POST4, _one_end(0, rest="other fifths")),
        derived("with the last fifth [[0.44]] high", POST4, _one_end(-1, rest="other fifths")),
        cell("its pooled rate of [[0.604]], and not emptied", POST2, *_SHOWN, "the_rest", "share"),
        derived("arithmetic gives [[0.27]] low", POST4, _one_end(0, rest="pooled")),
        derived("0.27 low and [[0.34]] high", POST4, _one_end(-1, rest="pooled")),
        cell("true count in [[250]] of the 277 runs (0.903)", POST4, *_GAMMA, "1", "covered"),
        cell("in 250 of the [[277]] runs (0.903)", POST4, *_GAMMA, "1", "runs"),
        derived(
            "277 runs ([[0.903]]) at a mean width",
            POST4,
            _share(_gamma_count("1", "covered"), _gamma_count("1", "runs")),
        ),
        cell("mean width of [[23.9]] actions", POST4, *_GAMMA, "1", "mean_width"),
        cell(
            "against [[32.6]] for the registered",
            POST4,
            "dependence_bounds",
            "registered",
            "mean_width",
        ),
        cell("At [[1.25]], with a width", POST4, *_GAMMA, "1.25", "gamma"),
        cell("with a width of [[32.1]], it held", POST4, *_GAMMA, "1.25", "mean_width"),
        cell("it held [[263]] (0.949)", POST4, *_GAMMA, "1.25", "covered"),
        derived(
            "held 263 ([[0.949]])",
            POST4,
            _share(_gamma_count("1.25", "covered"), _gamma_count("1.25", "runs")),
        ),
        cell("at [[1.5]], with a width", POST4, *_GAMMA, "1.5", "gamma"),
        cell("with a width of [[40.3]], it held", POST4, *_GAMMA, "1.5", "mean_width"),
        cell("it held [[271]] (0.978)", POST4, *_GAMMA, "1.5", "covered"),
        derived(
            "held 271 ([[0.978]])",
            POST4,
            _share(_gamma_count("1.5", "covered"), _gamma_count("1.5", "runs")),
        ),
        cell(
            "[[6]] of the 8 runs the registered interval missed",
            POST4,
            *(*_GAMMA, "1.5", "of_the_runs_the_registered_interval_missed", "covered"),
        ),
        cell("the same [[271]] at a width", POST4, *_GAMMA, "2", "covered"),
        cell("at a width of [[56.6]]. Raising", POST4, *_GAMMA, "2", "mean_width"),
        cell("Raising $\\Gamma$ from [[1.5]] to 2 only", POST4, *_GAMMA, "1.5", "gamma"),
        derived("help the [[6]] runs still missed", POST4, _still_missed("2")),
        cell("still missed: [[4]] have an interval above", POST4, *_GAMMA, "2", "missed_above"),
        cell("in the other [[2]] the end state held no", POST4, *_GAMMA, "2", "missed_below"),
        derived("Of the [[6]], 4 are runs the registered", POST4, _still_missed("2")),
        derived(
            "Of the 6, [[4]] are runs the registered interval covered",
            POST4,
            lambda d: (
                _still_missed("2")(d)
                - (lambda of: of["runs"] - of["covered"])(
                    _gamma_count("2", "of_the_runs_the_registered_interval_missed")(d)
                )
            ),
        ),
        cell(
            "upper limit of [[7.51]] on the design effect (above)",
            POST4,
            *_LIMITS,
            "normal",
            "design_effect",
        ),
        cell("the same [[10000]] permutations", POST4, *_TAIL, "permutation", "permutations"),
        cell("it is [[7.59]] by the null", POST4, *_LIMITS, "null_percentile", "design_effect"),
        cell(
            "and [[7.41]] by inverting the test",
            POST4,
            *_LIMITS,
            "inverting_the_test",
            "design_effect",
        ),
        cell("gives [[8.31]], at which", POST4, *_LIMITS, "bootstrap", "design_effect"),
        cell("lower end is [[0.850]], and", POST4, *_LIMITS, "bootstrap", "wilson_lo"),
        cell(
            "and [[0.338]] of its resamples",
            POST4,
            *(*_TAIL, "bootstrap", "share_with_design_effect_above_what_the_bound_bears"),
        ),
        cell(
            "exceed the [[4.05]] the bound bears",
            POST4,
            "design_effect_tail",
            "design_effect_the_bound_bears",
        ),
        cell(
            "limits are past [[4.05]], so",
            POST4,
            "design_effect_tail",
            "design_effect_the_bound_bears",
        ),
    ],
}


# --- the sections that restate the results ------------------------------------
# The introduction, the six conditions, the limitations, the conclusion and the two
# appendices say again what the sections above report. A figure said again is bound to
# the cell of the claim it repeats, by that claim's words, so that it is typed once.
S_INTRO, S_WHEN, S_LIMITS = "Introduction", "The six conditions", "Limitations"
S_CONCLUSION = "Conclusion"
S_REGISTRATIONS, S_ASIDE = "Registrations, predictions and deviations", "The runs set aside"
# In these every number is bound, and not only every number with a decimal point.
EVERY_NUMBER = frozenset({S_INTRO})
PILOT_RECORDED, PILOT_SCRIPTED = S5 + "pilot-recorded-summary.json", S5 + "pilot-summary.json"
_PILOT_R = ("stressed", "estimators", "ll_sa_hom")
_PILOT_S = ("stressed_round_1", "estimators", "ll_sa_hom")
PREREG3 = "docs/PREREG-BYPASS.md"


def again(context: str, section: str, said: str) -> dict:
    """The cell of the claim whose context is `said` in `section`, for a figure another
    section repeats."""
    (claim,) = [c for c in BODY_CLAIMS[section] if c["context"] == said]
    return {**claim, "context": context}


def as_the_abstract(context: str, said: str) -> dict:
    """The same for a claim of the v1 abstract in tests/claims_map.json."""
    claims = json.loads(claims_lib.MAP.read_text())["paper_v1_abstract"]["claims"]
    (claim,) = [c for c in claims if c["context"] == said]
    return {**claim, "context": context}


_P1_COVERED = "covered [[269]] of 277 \\texttt{s1} runs (Wilson"
_P1_RUNS = "covered 269 of [[277]] \\texttt{s1} runs (Wilson"
_ASIDE_23 = "[[23]] of the 300 planned \\texttt{s1} runs were set aside on integrity"
_PLANNED_300 = "23 of the [[300]] planned \\texttt{s1} runs were set aside on integrity"
_ALL_COVERED, _ALL_RUNS = "it is [[269]] of 300, Wilson", "it is 269 of [[300]], Wilson"
_Q3_COVERED, _Q3_RUNS = "[[10]] of 277 runs covered", "10 of [[277]] runs covered"
_DOSE_187 = "a fifth more to [[0.187]], on"
_TABLE_254 = "prints [[0.254]] for the fifth-more dose"
_BLOCKS_559 = "back-office is [[0.559]] over 2000"
_EFFECT_893 = "is $[[0.893]] \\pm 0.006$"

BODY_CLAIMS[S_INTRO] = [
    again("true count in [[269]] of the 277 runs of the primary", S_RESULTS, _P1_COVERED),
    again("in 269 of the [[277]] runs of the primary", S_RESULTS, _P1_RUNS),
    again("left when [[23]] of the 300 planned", S_RESULTS, _ASIDE_23),
    again("when 23 of the [[300]] planned", S_RESULTS, _PLANNED_300),
    again("integrity ([[269]] of 300 with those", S_RESULTS, _ALL_COVERED),
    again("(269 of [[300]] with those counted", S_RESULTS, _ALL_RUNS),
    again("simulated: [[420]] registered runs", S_DESIGN, "The plan is [[420]] runs"),
    again("(coverage [[0.893]] and 0.401", S_EARLIER, _EFFECT_893),
    again("0.893 and [[0.401]], against", S_EARLIER, "second row; [[0.401]] over 20 seeds"),
    again("against [[0.948]] and 0.946 with exact", S_EARLIER, "then [[0.948]] in back-office"),
    again("0.948 and [[0.946]] with exact ids", S_EARLIER, "and [[0.946]] in infra. Matching"),
    as_the_abstract("itemises ([[0.759]]); loss", "itemises ([[0.759]]), and"),
    again("the action ([[0.187]]); and loss", S_EARLIER, _DOSE_187),
    again("loss in blocks ([[0.559]]; on a second", S_EARLIER, _BLOCKS_559),
    # The plain and the wider interval of one cell on one set of seeds, which is not
    # the set of the 0.559 before them.
    again("plain interval gives [[0.566]], the", S_EARLIER, "intervals ([[0.566]] and 0.795)"),
    again("registers gives [[0.952]]) (", S_EARLIER, "restores [[0.952]] in back-office"),
    again("loss seeds, as [[0.254]] and 0.574", S_EARLIER, _TABLE_254),
    again("as 0.254 and [[0.574]].", S_EARLIER, "on a third ([[0.574]])"),
    again("interval covered [[10]] of the same 277 runs, and", S_RESULTS, _Q3_COVERED),
    again("covered 10 of the same [[277]] runs, and", S_RESULTS, _Q3_RUNS),
    cell("runs, and [[9]] of 51 where each relay", POST6, *_P6_S2, "covered"),
    cell("runs, and 9 of [[51]] where each relay", POST6, *_P6_S2, "runs"),
    # Coverage is not placement (posthoc5.json, D129 and D132): the placebo beside the pass.
    cell("true count in [[261]] of the same runs", POST5, *_P5_SAME, "covered"),
    cell(
        "union count in [[232]] of those runs",
        POST5,
        *_P5_REG,
        "lower_end_above_the_union_count",
    ),
    cell("score is [[36.1]] actions against", POST5, *_P5_REG, "mean_interval_score"),
    cell("against [[41.9]] for that placebo", POST5, *_P5_SAME, "mean_interval_score"),
]

BODY_CLAIMS[S_WHEN] = [
    again(
        "covered [[34]] of 277 runs. The rig",
        S_RESULTS,
        "covered [[34]] of the 277 runs, \\texttt{union\\_count}",
    ),
    again(
        "covered 34 of [[277]] runs. The rig",
        S_RESULTS,
        "covered 34 of the [[277]] runs, \\texttt{union\\_count}",
    ),
    again("gave [[0.893]] over 30 seeds", S_EARLIER, _EFFECT_893),
    again("0.893 over [[30]] seeds", S_EARLIER, "over [[30]] fresh loss seeds"),
    again("it was [[0.335]] to 0.610", S_EARLIER, "second model [[0.335]] against"),
    again("0.335 to [[0.610]]. Study 5", S_EARLIER, "the pair is [[0.610]] against"),
    again("it covered [[10]] of the same 277 runs. In", S_RESULTS, _Q3_COVERED),
    again("covered 10 of the same [[277]] runs. In", S_RESULTS, _Q3_RUNS),
    cell("estimate covered [[9]] of 51 runs and", POST6, *_P6_S2, "covered"),
    cell("covered 9 of [[51]] runs and", POST6, *_P6_S2, "runs"),
    cell("both sides, [[23]] intervals below", POST6, *_P6_S2, _P6_BELOW),
    cell("below the true count and [[19]] above", POST6, *_P6_S2, _P6_ABOVE),
    again("took coverage to [[0.187]] (0.254", S_EARLIER, _DOSE_187),
    again("0.187 ([[0.254]] on the loss seeds", S_EARLIER, _TABLE_254),
    again(
        "pooled over the [[277]] runs, the end state",
        S_RESULTS,
        "over the [[277]] \\texttt{s1} runs in the test",
    ),
    again("shows [[0.596]] of what both", S_RESULTS, "a share of [[0.596]];"),
    again("lost and [[0.604]] of the rest", S_RESULTS, "a share of [[0.604]]."),
    again("has quartiles [[0.828]] and 1.288", S_RESULTS, "its quartiles are [[0.828]]"),
    again("quartiles 0.828 and [[1.288]] (", S_RESULTS, "0.828 and [[1.288]];"),
    again("plain interval covered [[0.559]].", S_EARLIER, _BLOCKS_559),
]

TWO_LIST = R + "two-list-exact-coverage.json"
TWO_DEP = R + "two-list-dependence.json"
_TL_PLAIN = ("study5", "exact", "phi_1", "ll_sa_hom")
_TL_SCALED = ("study5", "exact", "phi_median", "ll_sa_hom")
_TL_SIM = ("sim_anchor_summary",)
_TD_PLAIN = ("dependence", "summary", "ll_sa_hom")
_TD_SCALED = ("dependence", "summary", "ll_sa_hom_scaled")


def _under_the_bar(*path):
    """A cell of the one simulator scenario whose assumption holds and whose exact
    coverage is under the bar; a second such scenario, or none, is no number."""

    def how(d: dict):
        (name,) = d["sim_anchor_summary"]["exact_below_the_bar"]
        (row,) = [r for r in d["sim_anchor"] if r["scenario"] == name]
        assert row["independent"] is True
        for key in path:
            row = row[key]
        return row

    return how


def _at_twice(*path):
    """A cell of the dependence grid's row at an odds ratio of 2, the row the paper
    names. The paper's sentence on that row also says its misses end below the true
    count; a row where they do not is no number."""

    def how(d: dict):
        (row,) = [r for r in d["dependence"]["rows"] if r["psi"] == 2.0]
        for name in ("ll_sa_hom", "ll_sa_hom_scaled"):
            ends = row[name]
            assert ends["ends_below_the_true_count"] > 100 * ends["starts_above_the_true_count"]
        for key in path:
            row = row[key]
        return row

    return how


BODY_CLAIMS[S_LIMITS] = [
    derived("on a run of [[113]] to 133 s", CONFIRM5, _run_length(min)),
    derived("run of 113 to [[133]] s", CONFIRM5, _run_length(max)),
    again("result is on [[277]] of the 300 planned runs, with", S_RESULTS, _P1_RUNS),
    again("on 277 of the [[300]] planned runs, with", S_RESULTS, _PLANNED_300),
    again("planned runs, with [[23]] set aside", S_RESULTS, _ASIDE_23),
    stated("The bar is [[0.90]], five points", PREREG5),
    cell("true count in [[261]] of the 277 runs, against 269", POST5, *_P5_SAME, "covered"),
    cell("in 261 of the [[277]] runs, against 269", POST5, *_P5_SAME, "runs"),
    cell("runs, against [[269]] for the registered one", POST5, *_P5_REG, "covered"),
    cell("it held [[50]] of 51 against 49", POST5, *_P5_S2_SAME, "covered"),
    cell("it held 50 of [[51]] against 49", POST5, *_P5_S2_SAME, "runs"),
    cell("50 of 51 against [[49]]", POST5, *_P5_S2, "registered_interval", "covered"),
    # The item on the interval under its own model and with dependent lists (D183, D193,
    # D205): each figure is one cell of the two artifacts the listings wrote.
    cell("rates ([[333]] actions, 0.832 and 0.603)", TWO_LIST, "study5", "world", "n"),
    cell("(333 actions, [[0.832]] and 0.603)", TWO_LIST, "study5", "world", "p_logs"),
    cell("(333 actions, 0.832 and [[0.603]])", TWO_LIST, "study5", "world", "p_state"),
    cell("with probability [[0.947]], under its", TWO_LIST, *_TL_PLAIN, "coverage"),
    cell("scored run (median [[1.74]])", TWO_LIST, "study5", "world", "phi_median"),
    cell("same listing gives [[0.989]].", TWO_LIST, *_TL_SCALED, "coverage"),
    cell("way it is under [[0.95]] in 4 of the 4", TWO_LIST, "nominal"),
    cell("under 0.95 in [[4]] of the 4 scenarios", TWO_LIST, *_TL_SIM, "exact_below_nominal"),
    cell("under 0.95 in 4 of the [[4]] scenarios", TWO_LIST, *_TL_SIM, "independent"),
    derived("it covers [[0.884]], under the bar", TWO_LIST, _under_the_bar("exact", "coverage")),
    cell("under the bar of [[0.90]], where the sweep", TWO_LIST, "bar"),
    derived("the sweep's [[500]] draws gave 0.908", TWO_LIST, _under_the_bar("reps")),
    derived("500 draws gave [[0.908]].", TWO_LIST, _under_the_bar("simulated_coverage")),
    cell("two lists is [[1.04]].", TWO_DEP, "record", "mantel_haenszel_odds_ratio"),
    cell("only from [[0.8]] to 1.1 on", TWO_DEP, *_TD_PLAIN, "at_or_above_the_bar_from"),
    cell("only from 0.8 to [[1.1]] on", TWO_DEP, *_TD_PLAIN, "at_or_above_the_bar_to"),
    cell("only from [[0.7]] to 1.4;", TWO_DEP, *_TD_SCALED, "at_or_above_the_bar_from"),
    cell("only from 0.7 to [[1.4]];", TWO_DEP, *_TD_SCALED, "at_or_above_the_bar_to"),
    derived("odds ratio of [[2.0]] they cover", TWO_DEP, _at_twice("psi")),
    derived("they cover [[0.301]] and 0.538", TWO_DEP, _at_twice("ll_sa_hom", "coverage")),
    derived("cover 0.301 and [[0.538]],", TWO_DEP, _at_twice("ll_sa_hom_scaled", "coverage")),
    cell("each of the [[37]] worlds listed", TWO_DEP, "floor", "blocks_where_union_bound_covers_1"),
    cell("it: [[130]] of the 141 readings", TWO_DEP, "floor", "readings", "loses"),
    cell("it: 130 of the [[141]] readings", TWO_DEP, "floor", "interval_readings"),
]

BODY_CLAIMS[S_CONCLUSION] = [
    again("covered [[269]] of the 277 \\texttt{s1} runs left (the", S_RESULTS, _P1_COVERED),
    again("covered 269 of the [[277]] \\texttt{s1} runs left (the", S_RESULTS, _P1_RUNS),
    again("is met). [[23]] of the 300 planned runs were", S_RESULTS, _ASIDE_23),
    again("is met). 23 of the [[300]] planned runs were", S_RESULTS, _PLANNED_300),
    again("it is [[269]] of 300, whose Wilson", S_RESULTS, _ALL_COVERED),
    again("it is 269 of [[300]], whose Wilson", S_RESULTS, _ALL_RUNS),
    as_the_abstract(
        "post hoc, with the [[20]] that left a full record",
        "with the [[20]] that left a full record",
    ),
    again("it is [[288]] of 300. The point", S_RESULTS, "and [[288]] of 300 with the"),
    again("it is 288 of [[300]]. The point", S_RESULTS, "and 288 of [[300]] with the"),
    again("true count in [[10]] of the same 277 runs. Coverage", S_RESULTS, _Q3_COVERED),
    again("in 10 of the same [[277]] runs. Coverage", S_RESULTS, _Q3_RUNS),
    # Coverage is not placement (posthoc5.json, D129 and D132), with the condition in
    # which the placebo held more runs than the registered interval.
    cell("true count in [[261]] of them", POST5, *_P5_SAME, "covered"),
    cell("in [[50]] of 51 runs against", POST5, *_P5_S2_SAME, "covered"),
    cell("in 50 of [[51]] runs against", POST5, *_P5_S2_SAME, "runs"),
    cell("registered interval's [[49]]. What", POST5, *_P5_S2, "registered_interval", "covered"),
    cell(
        "union count in [[232]] of the 277 runs",
        POST5,
        *_P5_REG,
        "lower_end_above_the_union_count",
    ),
    cell("in 232 of the [[277]] runs, and no", POST5, *_P5, "runs"),
]

BODY_CLAIMS[S_REGISTRATIONS] = [
    stated("would run [[0.05]] to 0.30", PREREG3),
    stated("0.05 to [[0.30]] of its actions", PREREG3),
    again("and it ran [[0.856]].", S_EARLIER, "The agent ran [[0.856]] of its"),
    cell("[[18]] of 20 runs covered on recorded", PILOT_RECORDED, *_PILOT_R, "covered"),
    cell("18 of [[20]] runs covered on recorded", PILOT_RECORDED, *_PILOT_R, "runs"),
    cell("(Wilson [[0.699]] to 0.972)", PILOT_RECORDED, *_PILOT_R, "wilson", 0),
    cell("0.699 to [[0.972]])", PILOT_RECORDED, *_PILOT_R, "wilson", 1),
    cell("and [[23]] of 24 on scripted", PILOT_SCRIPTED, *_PILOT_S, "covered"),
    cell("23 of [[24]] on scripted", PILOT_SCRIPTED, *_PILOT_S, "runs"),
    cell("ones ([[0.798]] to 0.993)", PILOT_SCRIPTED, *_PILOT_S, "wilson", 0),
    cell("0.798 to [[0.993]])", PILOT_SCRIPTED, *_PILOT_S, "wilson", 1),
    stated("a probability of [[0.165]] and 0.494", PREREG5),
    stated("0.165 and [[0.494]].", PREREG5),
    again("clause passed on [[277]] of the 300 planned", S_RESULTS, _P1_RUNS),
    again("passed on 277 of the [[300]] planned", S_RESULTS, _PLANNED_300),
    again("planned runs, [[23]] set aside", S_RESULTS, _ASIDE_23),
    stated("fewer than [[281]] covered", PREREG5),
]

BODY_CLAIMS[S_ASIDE] = [
    again("counts the [[34]] runs set aside", S_RESULTS, "set aside [[34]] of them"),
    cell(
        "over the 20 is [[4.1]] actions",
        POST3,
        *("runs_set_aside", "estimator", "median_abs_error"),
    ),
    again("against [[3.9]] over the 277", S_RESULTS, "actions against [[3.9]]."),
    again("3.9 over the [[277]] runs in the test", S_RESULTS, _P1_RUNS),
]


def _section(tex: str, title: str) -> str:
    """One section of the paper as prose: no diagram, no comment, whitespace squashed.
    Generated tables are \\input and so are not in it; their own tests hold them."""
    head = f"\\section{{{title}}}"
    assert tex.count(head) == 1, f"the paper has {tex.count(head)} sections titled {title!r}"
    body = tex.split(head, 1)[1].split("\\section{", 1)[0].split("\\appendix", 1)[0]
    body = re.sub(r"\\begin\{tikzpicture\}.*?\\end\{tikzpicture\}", " ", body, flags=re.S)
    body = re.sub(r"(?m)(?<!\\)%.*$", "", body)
    return claims_lib.squash(body)


def _on_a_tie(value: float, quoted: str) -> bool:
    """Whether `value`, as an artifact stores it, has more decimals than `quoted` shows
    and sits exactly half-way between two figures at those decimals. A stored cell is
    itself rounded, so one on a tie does not say which way the figure goes."""
    decimals = len(quoted.split(".")[1]) if "." in quoted else 0
    stored = Decimal(repr(float(value)))
    return -stored.as_tuple().exponent > decimals and abs(stored.scaleb(decimals) % 1) == (
        Decimal("0.5")
    )


def _tie_problem(claim: dict, quoted: str) -> str | None:
    if claim.get("constant") or "how" in claim:
        return None
    try:
        value = claims_lib.resolve(claim)
    except AssertionError:
        return None  # `check` reports it
    if isinstance(value, (int, float)) and not isinstance(value, bool) and _on_a_tie(value, quoted):
        return (
            f"{claim['source']} {claim['path']} = {value} is a rounded cell on a tie at the "
            f"decimals of {quoted}: bind the figure to the counts it is made of (derived)"
        )
    return None


def _claim_problem(claim: dict, quoted: str) -> str | None:
    """None if the artifact cell reads as the paper quotes it, else why not."""
    if "how" not in claim:
        return claims_lib.check(claim, quoted) or _tie_problem(claim, quoted)
    src = ROOT / claim["source"]
    if not src.exists():
        return f"{claim['source']} does not exist"
    value = claim["how"](json.loads(src.read_text()))
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
        return f"{claim['source']}: the derivation gave {value!r}, not a number"
    got = claims_lib.rounded(value, quoted)
    if got != quoted:
        return f"{claim['source']} (derived) = {value}, which reads {got}, not {quoted}"
    return None


def _body_problems(body: str, claims: list[dict], every_number: bool = False) -> list[str]:
    """What is wrong between one section's prose and its claims: a claim whose words are
    not there exactly once, a claim whose cell does not read as quoted, and a number
    with a decimal point that no claim binds."""
    numbers = {m.start(): m.group() for m in re.finditer(NUMBER, body)}
    problems: list[str] = []
    bound: set[int] = set()
    for claim in claims:
        try:
            pos, quoted = claims_lib.locate(body, claim["context"])
        except AssertionError as e:
            problems.append(str(e))
            continue
        if numbers.get(pos) != quoted:
            problems.append(
                f"{claim['context']!r} marks {quoted!r}, not a whole number in the text"
            )
            continue
        if pos in bound:
            problems.append(f"{claim['context']!r} binds a number another claim binds")
        bound.add(pos)
        why = _claim_problem(claim, quoted)
        if why:
            problems.append(f"{claim['context']!r}: {why}")
    for pos, n in sorted(numbers.items()):
        if ("." in n or every_number) and pos not in bound:
            near = body[max(0, pos - 50) : pos + len(n) + 25]
            problems.append(f"{n} at ...{near!r} is bound to no artifact cell")
    return problems


@pytest.mark.skipif(not V1.exists(), reason="lacuna-v1.tex not written")
@pytest.mark.parametrize("title", BODY_CLAIMS)
def test_v1_body_claims_match_exact_artifact_cells(title):
    """Every decimal figure in the sections on studies 1 to 5, and the counts listed in
    BODY_CLAIMS, is the one artifact cell it is said to be, at the decimals shown. A
    figure added to these sections needs a claim here: add `cell(...)` with the words
    around it and the JSON path, not a looser pattern."""
    problems = _body_problems(
        _section(V1.read_text(), title), BODY_CLAIMS[title], every_number=title in EVERY_NUMBER
    )
    assert not problems, (
        f"lacuna-v1.tex, section {title!r}: figures not backed by their artifact cell:\n"
        + "\n".join(problems)
    )


def test_the_cell_bound_gate_is_not_empty_and_names_real_sources():
    """A gate with nothing in it passes. Each section has claims, most are cells of
    artifacts (not constants of a frozen text), and every source is a file in the tree."""
    claims = [c for cs in BODY_CLAIMS.values() for c in cs]
    assert len(BODY_CLAIMS[S_EARLIER]) >= 50 and len(BODY_CLAIMS[S_RESULTS]) >= 100
    assert len(BODY_CLAIMS[S_DESIGN]) >= 8
    missing = sorted({c["source"] for c in claims if not (ROOT / c["source"]).exists()})
    assert not missing, f"claims name sources that do not exist: {missing}"
    constants = [c for c in claims if c.get("constant")]
    assert len(constants) * 10 < len(claims), "the gate is mostly constants of frozen texts"
    for c in constants:
        assert c["source"].startswith("docs/PRE"), f"a constant from {c['source']}"
    # The sealed study-5 artifacts are among the sources, and are read, never written.
    assert {CONFIRM5, VERDICTS} <= {c["source"] for c in claims}


# A figure moved to a neighbouring value that some other artifact cell holds: the coarse
# gate lets each through, the cell-bound gate must not. (section, as written, as changed)
WRONG_CELLS = (
    # The series' coverage at the fifth-more dose, swapped for the table's (other seeds).
    (S_EARLIER, "a fifth more to 0.187, on", "a fifth more to 0.254, on"),
    # Back-office under the ledger id, swapped for infra's.
    (S_EARLIER, "then 0.948 in back-office", "then 0.946 in back-office"),
    # One step in the last decimal of the registered study-1 figure.
    (S_EARLIER, "is $0.893 \\pm 0.006$", "is $0.894 \\pm 0.006$"),
    # P1's Wilson lower end, swapped for the post hoc one.
    (S_RESULTS, "(Wilson 0.944 to 0.985) and no", "(Wilson 0.931 to 0.985) and no"),
    # The design effect for misses, swapped for the one for errors.
    (S_RESULTS, "a design effect of 2.92, at which", "a design effect of 2.7, at which"),
    # Chapman's count of runs covered, swapped for the registered estimator's.
    (S_RESULTS, "interval covered 250 of the 277", "interval covered 269 of the 277"),
)


@pytest.mark.skipif(not V1.exists(), reason="lacuna-v1.tex not written")
@pytest.mark.parametrize("title,written,changed", WRONG_CELLS)
def test_the_cell_bound_gate_fires_on_a_figure_from_the_wrong_cell(title, written, changed):
    """The reason the gate exists: each changed figure is in the coarse gate's bag, so the
    coarse gate passes it, and the cell-bound gate reports it."""
    body = _section(V1.read_text(), title)
    assert body.count(written) == 1, f"the paper no longer says {written!r}"
    wrong = set(re.findall(NUMBER, changed)) - set(re.findall(NUMBER, written))
    assert len(wrong) == 1 and wrong <= _allowed(), f"{wrong} would fail the coarse gate too"
    assert not _body_problems(body, BODY_CLAIMS[title])
    assert _body_problems(body.replace(written, changed), BODY_CLAIMS[title])


@pytest.mark.skipif(not V1.exists(), reason="lacuna-v1.tex not written")
def test_the_cell_bound_gate_fires_on_a_decimal_with_no_claim():
    body = _section(V1.read_text(), S_RESULTS)
    added = body + " Post hoc, the bound's coverage was 0.971 on these runs."
    assert "0.971" in _allowed(), "the example is meant to be a figure the coarse gate passes"
    problems = _body_problems(added, BODY_CLAIMS[S_RESULTS])
    assert len(problems) == 1 and "0.971" in problems[0] and "no artifact cell" in problems[0]


def test_the_cell_bound_gate_rounds_half_up_and_reads_derived_figures():
    assert _claim_problem(cell("x", VERDICTS, "primary", "coverage", "wilson_lo"), "0.944") is None
    assert _claim_problem(cell("x", VERDICTS, "primary", "coverage", "wilson_lo"), "0.945")
    assert _claim_problem(cell("x", VERDICTS, "primary", "coverage", "no_such_key"), "0.944")
    assert _claim_problem(derived("x", VERDICTS, lambda v: len(_misses(v))), "8") is None
    assert _claim_problem(derived("x", VERDICTS, lambda v: len(_misses(v))), "7")
    assert _claim_problem(derived("x", VERDICTS, lambda v: float("nan")), "7")


# --- figures rounded twice, and the sections that restate ----------------------

# (section, as written, as changed): each change is the error the gate is for.
RESTATED_WRONG = (
    # D119's two: the stored cell rounded again (263 of 277, 3721 of 15475).
    (S_RESULTS, "it held 263 (0.949)", "it held 263 (0.950)"),
    (S_RESULTS, "(0.240 of them in the first fifth", "(0.241 of them in the first fifth"),
    # The introduction: the registered count for the one with the runs set aside scored,
    # the dose series for the table, and the wider interval's figure for the plain one's.
    (S_INTRO, "true count in 269 of the 277 runs", "true count in 288 of the 277 runs"),
    (S_INTRO, "the action (0.187); and loss", "the action (0.254); and loss"),
    (S_INTRO, "plain interval gives 0.566, the", "plain interval gives 0.559, the"),
    (S_WHEN, "has quartiles 0.828 and 1.288", "has quartiles 0.827 and 1.288"),
    (S_CONCLUSION, "it is 288 of 300. The point", "it is 269 of 300. The point"),
    (S_REGISTRATIONS, "(Wilson 0.699 to 0.972)", "(Wilson 0.798 to 0.972)"),
    # The arithmetic on the pooled shares under the other choice of what the rest is.
    (S_RESULTS, "would be 0.32 of an action low", "would be 0.27 of an action low"),
)


@pytest.mark.skipif(not V1.exists(), reason="lacuna-v1.tex not written")
@pytest.mark.parametrize("title,written,changed", RESTATED_WRONG)
def test_the_gate_fires_on_a_restated_or_twice_rounded_figure(title, written, changed):
    body = _section(V1.read_text(), title)
    assert body.count(written) == 1, f"the paper no longer says {written!r}"
    every = title in EVERY_NUMBER
    assert not _body_problems(body, BODY_CLAIMS[title], every_number=every)
    assert _body_problems(body.replace(written, changed), BODY_CLAIMS[title], every_number=every)


@pytest.mark.skipif(not V1.exists(), reason="lacuna-v1.tex not written")
def test_the_introduction_has_no_number_without_a_claim():
    body = _section(V1.read_text(), S_INTRO)
    added = body + " The interval covered 261 of them."
    assert "261" in _allowed(), "the example is meant to be a figure the coarse gate passes"
    problems = _body_problems(added, BODY_CLAIMS[S_INTRO], every_number=True)
    assert len(problems) == 1 and "261" in problems[0]


def test_a_stored_cell_on_a_tie_is_not_taken_as_the_figure():
    """263 of 277 is 0.94946. The artifact stores 0.9495, which read again at three
    places is 0.950. The gate refuses the stored cell either way and takes the counts."""
    stored = cell("x", POST4, *_GAMMA, "1.25", "coverage")
    assert _art("study5/posthoc4.json")["dependence_bounds"]["anchor_bounds"]["1.25"][
        "coverage"
    ] == pytest.approx(0.9495)
    assert "tie" in _claim_problem(stored, "0.950")
    assert _claim_problem(stored, "0.949")
    counts = derived(
        "x", POST4, _share(_gamma_count("1.25", "covered"), _gamma_count("1.25", "runs"))
    )
    assert _claim_problem(counts, "0.949") is None and _claim_problem(counts, "0.950")
    assert _on_a_tie(0.9495, "0.950") and _on_a_tie(0.2405, "0.241") and _on_a_tie(0.25, "0.3")
    assert not _on_a_tie(0.9783, "0.978") and not _on_a_tie(1.5, "1.5")
    assert not _on_a_tie(0.95, "0.950") and not _on_a_tie(269, "269")


def test_no_claim_of_the_paper_reads_a_stored_cell_on_a_tie():
    """Over every claim of every section and of the v1 abstract, whatever the text now
    quotes: at the decimals it is quoted to, no claim's stored cell is half-way."""
    claims = [c for cs in BODY_CLAIMS.values() for c in cs]
    claims += json.loads(claims_lib.MAP.read_text())["paper_v1_abstract"]["claims"]
    ties = [
        why
        for c in claims
        if (why := _tie_problem(c, claims_lib.MARK.search(c["context"]).group(1)))
    ]
    assert not ties, "\n".join(ties)


def test_the_two_runs_a_larger_gamma_does_not_reach_are_those_with_nothing_to_multiply():
    """The paper says why the bound at gamma 2 still misses 6 runs: 4 intervals are above
    the true count, and in the other 2 the end state held no action the telemetry lacked.
    Read from the sealed tables: of the runs the post hoc artifact lists as missed at
    gamma 2, exactly as many as it counts below have no action in the end state alone.
    With none, the point is the count seen, which is never above the true count, so such
    a run cannot be one missed above."""
    post = _art("study5/posthoc4.json")["dependence_bounds"]["anchor_bounds"]["2"]
    runs = {r["run"]: r for r in _s1_runs(_art("study5/confirm.json"))}
    nothing_to_multiply = [name for name in post["missed"] if _two_lists(runs[name])[2] == 0]
    assert len(post["missed"]) == post["missed_below"] + post["missed_above"] == 6
    assert len(nothing_to_multiply) == post["missed_below"] == 2
    for name in nothing_to_multiply:
        both, tele, env = _two_lists(runs[name])
        assert both + tele + env < runs[name]["actions"], f"{name} lost nothing to every log"
    body = _section(V1.read_text(), S_RESULTS)
    assert "in the other 2 the end state held no action the telemetry lacked" in body
    # The sentence gives the choice the arithmetic on the pooled shares rests on.
    assert "the rest the actions of the other four fifths" in body
    assert "rest on that choice of what the rest is" in body


# --- the built paper is the one these sources make ------------------------------

MANIFEST = PAPER / "lacuna-v1.build.json"
BUILT = V1.with_suffix(".pdf")


def _not_there(why: str):
    """Skip in a draft; under `make paper-check` (PAPER_FINAL=1) a paper that is not
    built, or cannot be read, is a failure: a skipped check of the built paper asserts
    nothing, and D119 passed its two by hand because they had skipped."""
    if os.environ.get("PAPER_FINAL") == "1":
        pytest.fail(f"{why} (PAPER_FINAL=1: run `make paper` first, with pdftotext installed)")
    pytest.skip(why)


def _manifest_tool():
    sys.path.insert(0, str(PAPER))
    try:
        import build_manifest
    finally:
        sys.path.remove(str(PAPER))
    return build_manifest


def test_the_build_manifest_names_the_sources_as_they_are():
    """paper/lacuna-v1.build.json is written when the paper is built
    (paper/build_manifest.py) and holds a hash of every file the build reads. A source
    changed after the last build no longer has its hash, wherever the test runs: the
    PDF is not committed, the manifest is."""
    if not MANIFEST.exists():
        _not_there("no build manifest: the paper was not built with paper/build_manifest.py")
    tool = _manifest_tool()
    recorded = json.loads(MANIFEST.read_text())
    now = tool.source_hashes()
    assert set(now) >= {"lacuna-v1.tex", "refs.bib", "tables/study5_s1.tex"}
    changed = sorted(
        k for k in set(now) | set(recorded["sources"]) if now.get(k) != recorded["sources"].get(k)
    )
    assert not changed, f"changed since paper/lacuna-v1.pdf was built, run `make paper`: {changed}"


def test_the_built_paper_is_the_one_the_manifest_records():
    if not BUILT.exists():
        _not_there("paper/lacuna-v1.pdf is not built")
    assert MANIFEST.exists(), (
        "paper/lacuna-v1.pdf is there with no build manifest: build it with `make paper` "
        "and then `python paper/build_manifest.py`"
    )
    tool = _manifest_tool()
    recorded = json.loads(MANIFEST.read_text())
    assert tool.sha256(BUILT) == recorded["pdf"]["sha256"], (
        "paper/lacuna-v1.pdf is not the file the manifest records: run "
        "`python paper/build_manifest.py` after the build"
    )


def test_the_manifest_check_fires_on_a_changed_source(tmp_path):
    tool = _manifest_tool()
    for rel in ("lacuna-v1.tex", "refs.bib", "tables/a.tex", "figures/f.pdf"):
        (tmp_path / rel).parent.mkdir(exist_ok=True)
        (tmp_path / rel).write_text(f"\\input{{tables/a}} \\includegraphics{{figures/f}} {rel}")
    (tmp_path / "lacuna-v1.pdf").write_bytes(b"%PDF built")
    tool.write(tmp_path, epoch=0)
    assert tool.problems(tmp_path) == []
    (tmp_path / "tables" / "a.tex").write_text("0.950")
    assert any("tables/a.tex" in why for why in tool.problems(tmp_path))
    tool.write(tmp_path, epoch=0)
    (tmp_path / "lacuna-v1.pdf").write_bytes(b"%PDF another")
    assert any("lacuna-v1.pdf" in why for why in tool.problems(tmp_path))


# --- which SOURCE_DATE_EPOCH a build takes (D162) --------------------------------


def _paper_copy(tmp_path, epoch=1700000000):
    """A made-up paper directory with a manifest of its sources at `epoch`."""
    tool = _manifest_tool()
    for rel in ("lacuna-v1.tex", "refs.bib", "tables/a.tex", "tables/unread.tex"):
        (tmp_path / rel).parent.mkdir(exist_ok=True)
        (tmp_path / rel).write_text(f"\\input{{tables/a}} \\bibliography{{refs}} {rel}")
    (tmp_path / "lacuna-v1.pdf").write_bytes(b"%PDF built")
    tool.write(tmp_path, epoch=epoch)
    return tool


def test_the_epoch_of_a_build_is_the_manifests_while_the_sources_are_the_recorded_ones(
    tmp_path, monkeypatch
):
    """The PDF's bytes depend on SOURCE_DATE_EPOCH. Taken from `git log`, it moved with
    the history of the copy (a merge, a clone of one commit, an archive with no git) while
    no source moved, and the committed manifest then named a PDF `make paper` did not
    build: three times (docs/REPRODUCE.md). It is the manifest's while every source has
    the hash recorded there, wherever the copy came from."""
    tool = _paper_copy(tmp_path)
    # No repository above the made-up directory answers for it.
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    assert tool.build_epoch(tmp_path, {}) == (1700000000, "manifest")
    # A table the paper does not read is not a source: changing it changes nothing.
    (tmp_path / "tables" / "unread.tex").write_text("0.950")
    assert tool.build_epoch(tmp_path, {}) == (1700000000, "manifest")
    # An epoch given by the caller wins, and the manifest of that build records it.
    assert tool.build_epoch(tmp_path, {"SOURCE_DATE_EPOCH": "5"}) == (5, "environment")
    # A changed source ends the pin: the recorded epoch belongs to another PDF. With no
    # git the epoch is 0, said to be from nowhere.
    (tmp_path / "tables" / "a.tex").write_text("0.951")
    assert tool.recorded_epoch(tmp_path) is None
    assert tool.build_epoch(tmp_path, {}) == (0, "none")
    # The build is recorded, and the pin holds again at the epoch it used.
    tool.write(tmp_path, epoch=0)
    assert tool.build_epoch(tmp_path, {}) == (0, "manifest")


def test_a_changed_source_takes_the_time_of_the_last_commit_that_touched_a_source(
    tmp_path, monkeypatch
):
    import shutil
    import subprocess

    if not shutil.which("git"):
        pytest.skip("git is not installed")
    tool = _paper_copy(tmp_path)

    def git(*args, when):
        env = {
            **os.environ,
            "GIT_AUTHOR_DATE": f"{when} +0000",
            "GIT_COMMITTER_DATE": f"{when} +0000",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_SYSTEM": os.devnull,
        }
        ident = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        subprocess.run(
            ["git", *ident, *args], cwd=tmp_path, env=env, check=True, capture_output=True
        )

    git("init", "-q", when=100)
    git("add", "-A", when=100)
    git("commit", "-q", "-m", "sources", when=1600000000)
    (tmp_path / "tables" / "unread.tex").write_text("a table the paper does not read")
    git("commit", "-q", "-am", "an unread table", when=1650000000)
    assert tool.git_epoch(tmp_path) == 1600000000, "an unread table moved the epoch"
    assert tool.build_epoch(tmp_path, {}) == (1700000000, "manifest")
    (tmp_path / "tables" / "a.tex").write_text("0.951")
    git("commit", "-q", "-am", "a source", when=1660000000)
    assert tool.build_epoch(tmp_path, {}) == (1660000000, "git")


def test_make_paper_asks_the_manifest_tool_for_its_epoch():
    """The rule is in one place. The Makefile does not work an epoch out of git itself,
    and every way a build is recorded in this tree goes through `make paper`."""
    recipe = (ROOT / "Makefile").read_text().split("\npaper:", 1)[1].split("\n\n", 1)[0]
    assert "build_manifest.py --epoch" in recipe
    assert "git log" not in recipe
    assert recipe.index("--epoch") < recipe.index("tectonic -X compile")


def _built_text() -> str:
    import shutil
    import subprocess

    tool = shutil.which("pdftotext")
    if not BUILT.exists() or not tool:
        _not_there("paper/lacuna-v1.pdf is not built, or pdftotext is not installed")
    out = subprocess.run([tool, "-q", str(BUILT), "-"], check=True, capture_output=True, text=True)
    return claims_lib.squash(out.stdout.replace("-\n", "").replace("\u00ad", ""))


def test_the_built_paper_prints_the_figures_the_source_has():
    """The PDF is read, not the source: the two figures D119 had rounded twice are
    printed as the counts give them, and the words that explain the six runs are there."""
    text = _built_text()
    assert len(text) > 50_000, "pdftotext read almost nothing from the paper"
    for said in ("it held 263 (0.949)", "(0.240 of them", "Catherine Loader"):
        assert said in text, f"the built paper does not print {said!r}"
    for gone in ("263 (0.950)", "(0.241 of them", "Clive"):
        assert gone not in text, f"the built paper still prints {gone!r}"
    assert "in the other 2 the end state held no action the telemetry lacked" in text
    assert not re.findall(r"\[\?(?:,\s*\?)*\]|\?\?", text), "an unresolved citation or reference"


# --- layout of the v1 paper ------------------------------------------------------


def test_no_table_of_the_v1_paper_is_scaled_and_every_note_is_flush_left():
    """A table scaled to the text width is set at whatever size makes it fit, which in
    this paper was under 8 pt. Each table the v1 paper reads is set at a fixed size, and
    its note is flush left and not centred line by line with the float."""
    scaled, centred = [], []
    for name in _inputs(V1):
        tex = (TABLES / f"{name}.tex").read_text()
        if "\\resizebox" in tex or "\\scalebox" in tex:
            scaled.append(name)
        if (
            "\\par\\smallskip{" in tex
            and "\\par\\smallskip{\\footnotesize\\raggedright " not in tex
        ):
            centred.append(name)
    assert not scaled, f"tables scaled to fit: {scaled}"
    assert not centred, f"notes not set flush left: {centred}"


def test_the_built_paper_has_no_overfull_box_and_its_appendices_can_be_reached():
    """The build log is read: a table laid out at a fixed size must still fit the text
    width. The source is read for the outline and the links a reader follows to the
    appendices."""
    tex = V1.read_text()
    assert "hidelinks" not in tex and "colorlinks=true" in tex and "bookmarksnumbered" in tex
    intro = tex.split("\\section{Introduction}", 1)[1].split("\\section{", 1)[0]
    for label in ("app:registration", "app:aside"):
        assert f"Appendix~\\ref{{{label}}}" in intro, f"the introduction does not point to {label}"
        assert f"\\label{{{label}}}" in tex.split("\\appendix", 1)[1]
    log = V1.with_suffix(".log")
    if not log.exists():
        _not_there("paper/lacuna-v1.log is not there: the paper was not built with `make paper`")
    bad = re.findall(r"Overfull \\hbox.*|LaTeX Warning: Reference.*undefined.*", log.read_text())
    assert not bad, f"the build log of the v1 paper has: {bad}"
