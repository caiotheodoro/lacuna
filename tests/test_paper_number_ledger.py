"""The whole-number ledger of paper/lacuna-v1.tex: no numeral is outside a gate.

`tests/test_paper.py` binds every decimal of the sections on studies 1 to 5 to one
artifact cell, and every number of the introduction. A whole number elsewhere passed if
any artifact held those digits anywhere, and three sections (terms and method, related
work, the disclosures) had no cell-bound gate at all. Here every numeral of the paper's
body, in every section, is one of three things, and a numeral that is none fails:

- bound: a claim of `BODY_CLAIMS` or of `WHOLE` ties it to one artifact cell, one
  derivation, one code constant or one constant of a frozen registration;
- a name: a rule of `NAMES` matches it by its form (study 5, a 95% level, a date, the
  0, 1 and 2 of a formula, an identifier in \\texttt), and the rule is too narrow to
  take a measurement;
- bounded: an entry of `BOUNDED` marks that one occurrence by the words around it and
  says why it is not a measurement.

The second gate is on the digits the number pattern does not see (20n, 95th, P1):
each must be in a wrapper that holds no result or match a rule that says what it is.
"""

from __future__ import annotations

import json
import re

import claims_lib
import pytest
import test_paper as t

ROOT = t.ROOT
V1 = t.V1
NUMBER = t.NUMBER
HEAD = re.compile(r"\\section(\*?)\{([^}]*)\}")
FRONT = "(front matter)"


def sections(tex: str) -> dict[str, str]:
    """Every part of the paper's body by its title, as squashed prose. Unlike
    `test_paper._section` a starred section ends the one before it, so nothing is read
    twice and nothing after \\begin{document} is left out."""
    doc = tex.split("\\begin{document}", 1)[1].split("\\end{document}", 1)[0]
    doc = re.sub(r"\\begin\{tikzpicture\}.*?\\end\{tikzpicture\}", " ", doc, flags=re.S)
    doc = re.sub(r"(?m)(?<!\\)%.*$", "", doc)
    heads = list(HEAD.finditer(doc))
    out = {FRONT: claims_lib.squash(doc[: heads[0].start()])}
    for m, nxt in zip(heads, [*heads[1:], None], strict=True):
        assert m.group(2) not in out, f"two sections titled {m.group(2)!r}"
        end = nxt.start() if nxt else len(doc)
        out[m.group(2)] = claims_lib.squash(doc[m.end() : end].replace("\\appendix", " "))
    return out


# --- names: numerals that are a form, not a measurement -----------------------
def _groups(pattern: str):
    rx = re.compile(pattern)

    def spans(body: str) -> set[int]:
        return {
            m.start(i) for m in rx.finditer(body) for i in range(1, rx.groups + 1) if m.group(i)
        }

    return spans


def _formula(body: str) -> set[int]:
    """The 0, 1 and 2 of a displayed or inline formula: indices, exponents, the value an
    indicator takes. Any other numeral in mathematics needs a claim."""
    out: set[int] = set()
    maths = r"\\begin\{equation\}.*?\\end\{equation\}|(?<!\\)\$[^$]*\$"
    for m in re.finditer(maths, body):
        for n in re.finditer(NUMBER, m.group()):
            if n.group() in {"0", "1", "2"}:
                out.add(m.start() + n.start())
    return out


def _identifier(body: str) -> set[int]:
    """A numeral inside \\texttt{...} whose argument has a letter: the name of a run, a
    release or a condition. \\texttt{0.95} is not a name and is not taken."""
    out: set[int] = set()
    for m in re.finditer(r"\\texttt\{((?:[^{}]|\\[{}_])*)\}", body):
        if re.search(r"[A-Za-z]", m.group(1).replace("\\_", "")):
            out |= {m.start(1) + n.start() for n in re.finditer(NUMBER, m.group(1))}
    return out


NAMES = {
    # "study 5", "studies 1 to 4", plus the 6S/7S replication names;
    # a plain study 6 or 7 is not an identifier.
    "study": _groups(r"\b[Ss]tud(?:y|ies)[ \-]([1-5]|6S|7S)\b(?: (?:to|and) ([1-5]|6S|7S)\b)?"),
    # The nominal level of an interval, which the estimators' code fixes.
    "level": _groups(r"(?<![\w.])(95)\\%"),
    # A calendar date of a publication.
    "date": _groups(r"(?<![\w.])(\d{1,2}) (?:October|November) (2026)(?!\w)"),
    "formula": _formula,
    "identifier": _identifier,
}


# --- claims for the whole numbers the decimal gate left to the coarse one -----
cell, stated, derived, again = t.cell, t.stated, t.derived, t.again
VERDICTS, CONFIRM5, PREREG, PREREG5 = t.VERDICTS, t.CONFIRM5, t.PREREG, t.PREREG5
POST3, POST4 = t.POST3, t.POST4
S_EARLIER, S_DESIGN, S_RESULTS = t.S_EARLIER, t.S_DESIGN, t.S_RESULTS
S_WHEN, S_LIMITS, S_REGISTRATIONS, S_ASIDE = t.S_WHEN, t.S_LIMITS, t.S_REGISTRATIONS, t.S_ASIDE
S_TERMS, S_RELATED = "Terms and method", "Related work"
S_DISCLOSURES = "Disclosures and availability"
STUDY4_TABLE = "paper/tables/study4_verdicts.tex"


def quoted(context: str, source: str, phrase: str) -> dict:
    """A number a text states in these words: `phrase` is in `source` (whitespace
    squashed) exactly as given and holds the number as a whole token. Stricter than
    `stated`, which takes the digits anywhere in the file. The source is a frozen
    registration or a generated table, which its own test holds to the generator."""
    return {"context": context, "source": source, "phrase": phrase}


def claim_problem(claim: dict, number: str) -> str | None:
    if "phrase" not in claim:
        return t._claim_problem(claim, number)
    src = ROOT / claim["source"]
    if not src.exists():
        return f"{claim['source']} does not exist"
    if not re.search(rf"(?<![\w.]){re.escape(number)}(?![\w.]|\.\d)", claim["phrase"]):
        return f"the phrase {claim['phrase']!r} does not hold {number}"
    if claim["phrase"] not in claims_lib.squash(src.read_text()):
        return f"{claim['source']} does not say {claim['phrase']!r}"
    return None


_RESTART = "at a time drawn from 8 to 90 s and restarted together 15 to 45 s later"
_SPREAD = "between 0 and 100 s"
_FULL_20 = "[[20]] of the 23 left a full record"
_NONE_3 = "full record and [[3]] left none"
_LONG = ("runs_set_aside", "beside_the_power_log", "long_means")
_NOT_COVERED = ("exploratory", "not_covered")
_ESTIMATOR = ("runs_set_aside", "estimator")


def _long_means(what: str):
    """The seconds past which the post hoc description calls a run long, as its
    artifact words it."""

    def how(p: dict) -> int:
        (n,) = re.findall(rf"(\d+) s or more {what}", _at(p, _LONG))
        return int(n)

    return how


def _at(obj, path):
    for key in path:
        obj = obj[key]
    return obj


def _largest_gamma(d: dict) -> float:
    return max(float(g) for g in _at(d, t._GAMMA))


def _short_of_the_count(p: dict) -> float:
    """By how much the one uncovered run set aside ends below its true count."""
    (run,) = [r for r in _at(p, (*_ESTIMATOR, "runs")) if not r["covers"]]
    return run["actions"] - run["hi"]


WHOLE: dict[str, list[dict]] = {
    S_TERMS: [stated("sets the bar at [[0.90]] and was frozen", PREREG)],
    S_EARLIER: [
        cell(
            "23 of the [[300]] planned \\texttt{s1} runs were set aside",
            *(CONFIRM5, "planned_by_condition", "s1"),
        ),
        derived(
            "the other [[3]] counted as not covered",
            POST3,
            lambda p: len(_at(p, (*_ESTIMATOR, "with_no_record"))),
        ),
    ],
    S_DESIGN: [
        quoted("session starts spread over [[100]] s", PREREG5, _SPREAD),
        quoted("drawn from [[8]] to 90 s", PREREG5, _RESTART),
        quoted("drawn from 8 to [[90]] s", PREREG5, _RESTART),
        quoted("restarts them [[15]] to 45 s later", PREREG5, _RESTART),
        quoted("restarts them 15 to [[45]] s later", PREREG5, _RESTART),
    ],
    S_RESULTS: [
        quoted("the [[100]] planned runs of a pool", PREREG5, "| 300 | 71000 to 71299 | 100 |"),
        cell("two of its [[20]] runs on recorded", t.PILOT_RECORDED, *t._PILOT_R, "runs"),
        cell("one of its [[24]] on scripted ones", t.PILOT_SCRIPTED, *t._PILOT_S, "runs"),
        # The caption of the figure.
        again("on the [[277]] runs left of the 300 planned, 23", S_RESULTS, t._P1_RUNS),
        again("runs left of the [[300]] planned, 23 set", S_RESULTS, t._PLANNED_300),
        again("of the 300 planned, [[23]] set aside on integrity; on", S_RESULTS, t._ASIDE_23),
        # The post hoc placebo paragraph (D129) restates the same two counts.
        again(
            "those left when [[23]] of the 300 planned were set aside. Coverage",
            S_RESULTS,
            t._ASIDE_23,
        ),
        again(
            "those left when 23 of the [[300]] planned were set aside. Coverage",
            S_RESULTS,
            t._PLANNED_300,
        ),
        again("on all [[300]] with those 23 counted", S_RESULTS, t._ALL_RUNS),
        again("on all 300 with those [[23]] counted", S_RESULTS, t._ASIDE_23),
        again("post hoc, with the [[20]] set aside that left", S_RESULTS, _FULL_20),
        again("in each of the [[277]] runs: a box", S_RESULTS, t._P1_RUNS),
        # The runs set aside.
        again("None of the [[23]] is of the two kinds", S_RESULTS, t._ASIDE_23),
        derived("had a call [[20]] s or more late", POST3, _long_means("late")),
        derived("or a clock [[20]] s or more off", POST3, _long_means("off")),
        again("With those [[20]] scored as they were", S_RESULTS, _FULL_20),
        again("with the [[3]] that left no record", S_RESULTS, _NONE_3),
        again("runs in the test, [[23]] of the 300 planned", S_RESULTS, t._ASIDE_23),
        again("runs in the test, 23 of the [[300]] planned", S_RESULTS, t._PLANNED_300),
        again("runs of the test, [[23]] of the 300 planned", S_RESULTS, t._ASIDE_23),
        again("runs of the test, 23 of the [[300]] planned", S_RESULTS, t._PLANNED_300),
        again("and all describe the [[277]] \\texttt{s1} runs of the test", S_RESULTS, t._P1_RUNS),
        quoted("sessions start spread over [[100]] s, so one outage", PREREG5, _SPREAD),
        # The bounds at a stated dependence.
        derived(
            "6 of the [[8]] runs the registered interval",
            VERDICTS,
            lambda v: len(t._misses(v)),
        ),
        derived("and at [[2]] the same 271", POST4, _largest_gamma),
        derived("from 1.5 to [[2]] only raises", POST4, _largest_gamma),
        derived("and at [[2]] the interval is still", POST4, _largest_gamma),
        # The caption of the table and the paragraphs on P2 and Q3.
        again("With the [[23]] runs set aside counted", S_RESULTS, t._ASIDE_23),
        again("P1's coverage is [[269]] of 300 (", S_RESULTS, t._ALL_COVERED),
        again("P1's coverage is 269 of [[300]] (", S_RESULTS, t._ALL_RUNS),
        again("on the same [[277]] of 300 planned runs. The point", S_RESULTS, t._P1_RUNS),
        again("same 277 of [[300]] planned runs. The point", S_RESULTS, t._PLANNED_300),
        again("on the same [[277]] of 300 planned runs. Its", S_RESULTS, t._P1_RUNS),
        again("same 277 of [[300]] planned runs. Its", S_RESULTS, t._PLANNED_300),
        again("in 25 of the [[51]], which", S_RESULTS, "[[51]] of its 60 runs"),
    ],
    S_WHEN: [quoted("sessions start spread over [[100]] s, which", PREREG5, _SPREAD)],
    S_LIMITS: [quoted("on the [[216]] sessions recorded", PREREG5, "at most 216 sessions")],
    S_REGISTRATIONS: [
        quoted("[[8]] of study 4's 12 predictions", STUDY4_TABLE, "8 of 12 held in full"),
        quoted("8 of study 4's [[12]] predictions", STUDY4_TABLE, "8 of 12 held in full"),
        quoted(
            "``with all [[300]] left, fewer than",
            PREREG5,
            "with all 300 left, fewer than 281 covered",
        ),
        again("and not all [[300]] were left", S_RESULTS, t._PLANNED_300),
        # The pilot's runs the interval missed.
        cell("([[325]] actions, interval", t.PILOT_RECORDED, *_NOT_COVERED, 0, "actions"),
        cell("325 actions, interval [[326]] to 342", t.PILOT_RECORDED, *_NOT_COVERED, 0, "lo"),
        cell("interval 326 to [[342]])", t.PILOT_RECORDED, *_NOT_COVERED, 0, "hi"),
        cell("([[330]], interval", t.PILOT_RECORDED, *_NOT_COVERED, 1, "actions"),
        cell("(330, interval [[326]] to 327", t.PILOT_RECORDED, *_NOT_COVERED, 1, "lo"),
        cell("interval 326 to [[327]])", t.PILOT_RECORDED, *_NOT_COVERED, 1, "hi"),
        cell("([[372]], interval", t.PILOT_SCRIPTED, *_NOT_COVERED, 0, "actions"),
        cell("(372, interval [[367]] to 369", t.PILOT_SCRIPTED, *_NOT_COVERED, 0, "lo"),
        cell("interval 367 to [[369]])", t.PILOT_SCRIPTED, *_NOT_COVERED, 0, "hi"),
    ],
    S_ASIDE: [
        again(
            "after the first [[3]] of the 8 long",
            S_RESULTS,
            "[[3]] were made before the retained log",
        ),
        again("first 3 of the [[8]] long runs", S_RESULTS, "three conditions, [[8]] had a call"),
        again("Scoring the [[20]] runs set aside", S_RESULTS, _FULL_20),
        again("The one of the [[20]] that was not covered", S_RESULTS, _FULL_20),
        derived("interval that ends [[1]] action below", POST3, _short_of_the_count),
        again("of the point over the [[20]] is 4.1", S_RESULTS, _FULL_20),
        again("The [[3]] runs with no record", S_RESULTS, _NONE_3),
    ],
}

# One occurrence each, by the words around it, with why it is not a measurement.
_INDICATOR = "the value an indicator takes in the model's definition"
_PHI = "the definition of the dispersion factor: it is never under one"
_ODDS = "the odds ratio that is independence, by definition"
BOUNDED: dict[str, list[tuple[str, str]]] = {
    S_DESIGN: [
        ("equal to [[1]] when $h$ holds", _INDICATOR),
        ("S, A and E and [[0]] when not", _INDICATOR),
        ("never under [[1]], and 1 when", _PHI),
        ("never under 1, and [[1]] when", _PHI),
        ("(\\ref{eq:point}) is [[0]] and nothing", "a zero denominator, the case the text defines"),
    ],
    S_RESULTS: [
        ("independence is [[1]].", _ODDS),
        ("within a factor of 1.25 of [[1]] and", _ODDS),
        ("to lie between [[1]] and a stated", _ODDS),
        ("an odds ratio of [[1]] or more", _ODDS),
    ],
}


def bound_positions(title: str, body: str) -> tuple[dict[int, str], list[str]]:
    """Position -> what holds it, for every numeral of one section that something holds,
    and what is wrong with the claims and entries themselves."""
    numbers = {m.start(): m.group() for m in re.finditer(NUMBER, body)}
    held: dict[int, str] = {}
    problems: list[str] = []

    def take(pos: int, by: str) -> None:
        if pos in held and not (by.startswith("name") or held[pos].startswith("name")):
            problems.append(f"{numbers.get(pos)} at {pos} is held twice: {held[pos]} and {by}")
        if pos not in held or held[pos].startswith("name"):
            held[pos] = by

    for name, spans in NAMES.items():
        for pos in spans(body):
            if pos in numbers:
                take(pos, f"name:{name}")
    if title == FRONT:
        claims = json.loads(claims_lib.MAP.read_text())["paper_v1_abstract"]["claims"]
    else:
        claims = t.BODY_CLAIMS.get(title, [])
    for kind, group in (("claim", claims), ("whole", WHOLE.get(title, []))):
        for claim in group:
            try:
                pos, quoted = claims_lib.locate(body, claim["context"])
            except AssertionError as e:
                problems.append(str(e))
                continue
            if numbers.get(pos) != quoted:
                problems.append(f"{claim['context']!r} marks {quoted!r}, not a whole numeral")
                continue
            take(pos, f"{kind}:{claim['context']}")
            if kind == "whole":
                why = claim_problem(claim, quoted)
                if why:
                    problems.append(f"{claim['context']!r}: {why}")
    for context, reason in BOUNDED.get(title, []):
        try:
            pos, quoted = claims_lib.locate(body, context)
        except AssertionError as e:
            problems.append(str(e))
            continue
        if numbers.get(pos) != quoted:
            problems.append(f"{context!r} marks {quoted!r}, not a whole numeral")
            continue
        if "." in quoted:
            problems.append(f"{context!r}: a decimal is a measurement and needs a cell")
        if len(reason.split()) < 3:
            problems.append(f"{context!r}: no reason given")
        take(pos, f"bounded:{context}")
    return held, problems


def ledger_problems(title: str, body: str) -> list[str]:
    numbers = {m.start(): m.group() for m in re.finditer(NUMBER, body)}
    held, problems = bound_positions(title, body)
    for pos, n in sorted(numbers.items()):
        if pos not in held:
            near = body[max(0, pos - 50) : pos + len(n) + 25]
            problems.append(f"{n} at ...{near!r} is neither bound, a name, nor bounded")
    return problems


# --- the digits the number pattern does not see -------------------------------
# NUMBER takes a numeral standing alone. Digits against a letter or inside a command's
# argument are not counted by any gate above, so each has to be one of these.
WRAPPERS = re.compile(
    r"\\(?:citep?|ref|label|input|includegraphics(?:\[[^\]]*\])?|url|bibliography\w*)"
    r"\{[^{}]*\}"
    r"|\\href\{[^{}]*\}|\\setlength(?:\\\w+|\{\\\w+\})\{[^{}]*\}"
    r"|\\begin\{(?:table|figure)\*?\}\[[^\]]*\]"
)
SHAPES = {
    # The names of the registered criteria and questions.
    "criterion": r"\b[PQ][1-3]\b",
    "study_suffix": r"\b[Ss]tudy [67]S\b",
    # The cell nobody saw, a coefficient and the chi-square's one degree of freedom.
    "subscript": r"_0\b|\\chi\^2_\{1\}",
    "half": r"\\tfrac12",
    # The search cap, which `test_v1_states_the_cap_and_the_cutoff_the_code_uses` binds.
    "cap": r"\$(?:\\hat N>)?20n\$",
    # What a box plot's whiskers and a null's cutoff are by convention.
    "percentile": r"\b(?:5th and 95th percentiles|95th percentile)\b",
}


def unseen_digits(body: str) -> list[str]:
    """Digit runs of `body` that NUMBER does not take and nothing accounts for."""
    seen = {m.start() for m in re.finditer(NUMBER, body)}
    covered: set[int] = set()
    for m in WRAPPERS.finditer(body):
        covered |= set(range(m.start(), m.end()))
    for m in re.finditer(r"\\texttt\{((?:[^{}]|\\[{}_])*)\}", body):
        if re.search(r"[A-Za-z]", m.group(1).replace("\\_", "")):
            covered |= set(range(m.start(), m.end()))
    for rx in SHAPES.values():
        for m in re.finditer(rx, body):
            covered |= set(range(m.start(), m.end()))
    out = []
    for m in re.finditer(r"\d+(?:\.\d+)?", body):
        if m.start() not in seen and m.start() not in covered:
            out.append(f"{m.group()} at ...{body[max(0, m.start() - 40) : m.end() + 25]!r}")
    return out


SECTIONS = sections(V1.read_text()) if V1.exists() else {}


# --- the gates -----------------------------------------------------------------
pytestmark = pytest.mark.skipif(not V1.exists(), reason="lacuna-v1.tex not written")


@pytest.mark.parametrize("title", SECTIONS)
def test_every_numeral_of_the_paper_is_bound_named_or_bounded(title):
    """No numeral of any section passes on the coarse gate alone. A whole number added
    to the prose needs a claim in WHOLE (or BODY_CLAIMS); only a numeral that measures
    nothing may go in BOUNDED, with its reason."""
    problems = ledger_problems(title, SECTIONS[title])
    assert not problems, f"lacuna-v1.tex, {title!r}:\n" + "\n".join(problems)


@pytest.mark.parametrize("title", SECTIONS)
def test_no_digit_of_the_paper_is_outside_the_number_pattern_unaccounted(title):
    problems = unseen_digits(SECTIONS[title])
    assert not problems, (
        f"lacuna-v1.tex, {title!r}: digits no gate counts (write the number apart from "
        "its unit, or bind it):\n" + "\n".join(problems)
    )


def test_the_sections_are_the_whole_body():
    """The ledger reads everything between \\begin{document} and \\end{document}: the
    numerals of the parts are the numerals of the whole, and every section the paper
    has is one of them, the starred one included."""
    tex = V1.read_text()
    doc = tex.split("\\begin{document}", 1)[1].split("\\end{document}", 1)[0]
    doc = re.sub(r"\\begin\{tikzpicture\}.*?\\end\{tikzpicture\}", " ", doc, flags=re.S)
    doc = re.sub(r"(?m)(?<!\\)%.*$", "", doc)
    whole = re.findall(NUMBER, HEAD.sub(" ", doc))
    parts = [n for body in SECTIONS.values() for n in re.findall(NUMBER, body)]
    assert sorted(whole) == sorted(parts) and len(parts) > 400
    assert set(t.BODY_CLAIMS) | {S_TERMS, S_RELATED, S_DISCLOSURES, FRONT} == set(SECTIONS)
    assert set(WHOLE) | set(BOUNDED) <= set(SECTIONS)
    # Nothing with a number is outside the abstract in the front matter.
    front = SECTIONS[FRONT]
    outside = front.split("\\begin{abstract}", 1)[0] + front.split("\\end{abstract}", 1)[1]
    assert not re.findall(r"\d", WRAPPERS.sub(" ", outside)), "a number before the abstract"


def _tally() -> dict[str, int]:
    out: dict[str, int] = {}
    for title, body in SECTIONS.items():
        held, _ = bound_positions(title, body)
        for by in held.values():
            kind = by.split(":", 2)[1] if by.startswith("name") else by.split(":", 1)[0]
            out[kind] = out.get(kind, 0) + 1
    return out


def test_the_ledger_is_mostly_cells_and_the_exceptions_are_few():
    """A ledger of exceptions would pass anything. Most numerals are bound to a source;
    the entries bounded by hand are few, whole, and each says why."""
    tally = _tally()
    bound = tally["claim"] + tally["whole"]
    entries = [e for es in BOUNDED.values() for e in es]
    assert tally["bounded"] == len(entries) <= 12
    assert bound >= 5 * (sum(tally.values()) - bound - tally["study"])
    assert bound >= 380 and tally["whole"] == sum(len(c) for c in WHOLE.values())
    for context, reason in entries:
        (n,) = claims_lib.MARK.findall(context)
        assert n in {"0", "1"}, f"{context!r} bounds {n}: only a definition's 0 or 1 may be"
        assert len(reason.split()) >= 5
    sources = {c["source"] for cs in WHOLE.values() for c in cs}
    missing = sorted(s for s in sources if not (ROOT / s).exists())
    assert not missing, f"claims name sources that do not exist: {missing}"
    for c in (c for cs in WHOLE.values() for c in cs if "phrase" in c or c.get("constant")):
        assert c["source"].startswith(("docs/PRE", "paper/tables/")), c["source"]


def test_a_quoted_table_is_one_the_generator_writes():
    """`quoted` may read a table of paper/tables only because
    `test_the_tables_are_what_the_generator_writes` holds that file to the artifacts."""
    tables = {c["source"] for cs in WHOLE.values() for c in cs if "phrase" in c}
    tables = {s for s in tables if s.startswith("paper/tables/")}
    assert tables == {STUDY4_TABLE}
    import sys

    sys.path.insert(0, str(ROOT / "scripts"))
    import paper_tables

    assert any(f.__name__ == "study4_verdicts" for f in vars(paper_tables).values() if callable(f))


# --- the gates fire -------------------------------------------------------------
# (section, as written, as changed). Each changed numeral is one
# some artifact holds somewhere, so the coarse gate passes it.
WRONG = (
    # A count of sessions the registration does not state.
    (S_LIMITS, "on the 216 sessions recorded", "on the 277 sessions recorded"),
    # The scripted pilot's runs, swapped for the recorded pilot's.
    (S_RESULTS, "one of its 24 on scripted ones", "one of its 20 on scripted ones"),
    # One pilot run's actions, swapped for the other's.
    (S_REGISTRATIONS, "(325 actions, interval", "(330 actions, interval"),
    # The upper end of the pilot run's interval, moved by one.
    (S_REGISTRATIONS, "interval 326 to 342)", "interval 326 to 341)"),
    # Study 4's predictions held, swapped for those held on the verdict alone.
    (S_REGISTRATIONS, "8 of study 4's 12 predictions", "11 of study 4's 12 predictions"),
    # The restart's window, not the registration's.
    (S_DESIGN, "drawn from 8 to 90 s", "drawn from 8 to 70 s"),
    # The runs planned, swapped for the runs read.
    (
        S_EARLIER,
        "23 of the 300 planned \\texttt{s1} runs",
        "23 of the 420 planned \\texttt{s1} runs",
    ),
    # The runs with no record, swapped for the long runs.
    (S_ASIDE, "The 3 runs with no record", "The 8 runs with no record"),
    # The seconds that make a run long.
    (S_RESULTS, "had a call 20 s or more late", "had a call 24 s or more late"),
    # The largest dependence the bounds were computed at.
    (S_RESULTS, "and at 2 the same 271", "and at 3 the same 271"),
    # The bar, in the section no cell-bound gate read.
    (S_TERMS, "sets the bar at 0.90 and", "sets the bar at 0.95 and"),
)


@pytest.mark.parametrize("title,written,changed", WRONG)
def test_the_ledger_fires_on_a_whole_number_from_the_wrong_place(title, written, changed):
    body = SECTIONS[title]
    assert body.count(written) == 1, f"the paper no longer says {written!r}"
    wrong = set(re.findall(NUMBER, changed)) - set(re.findall(NUMBER, written))
    assert len(wrong) == 1 and wrong <= t._allowed(), f"{wrong} would fail the coarse gate too"
    assert not ledger_problems(title, body)
    problems = ledger_problems(title, body.replace(written, changed))
    assert problems, f"{changed!r} passed"


ADDED = (
    # In sections that had no cell-bound gate, and in ones whose whole numbers had none.
    (S_RELATED, " The interval covered 250 of the 277 runs."),
    (S_TERMS, " A run replays 24 sessions."),
    (S_DISCLOSURES, " The plan was 420 runs."),
    (S_LIMITS, " Only 34 runs were set aside."),
    (S_RESULTS, " In all, 58 runs were read."),
    (FRONT, " It covered 250 runs."),
)


@pytest.mark.parametrize("title,sentence", ADDED)
def test_the_ledger_fires_on_a_whole_number_with_no_claim(title, sentence):
    """What the coarse gate lets through: a count some artifact holds, typed into a
    section with nothing binding it."""
    numbers = set(re.findall(NUMBER, sentence))
    assert numbers <= t._allowed(), "the example is meant to pass the coarse gate"
    problems = ledger_problems(title, SECTIONS[title] + sentence)
    assert len(problems) == len(re.findall(NUMBER, sentence))
    assert all("neither bound" in p for p in problems)


@pytest.mark.parametrize(
    "sentence",
    [
        "In study 7 it failed.",  # the paper has five studies
        "It covered 94\\% of runs.",  # a share, not the nominal level
        "The level was \\texttt{0.95} there.",  # a figure dressed as an identifier
        "With $N=277$ runs.",  # a count inside mathematics
        "Published on 31 October 2025.",  # not a date of these publications
        "In studies 1 to 30 it held.",
    ],
)
def test_a_name_rule_takes_no_measurement(sentence):
    problems = ledger_problems(S_RELATED, sentence)
    assert problems and all("neither bound" in p for p in problems), problems


@pytest.mark.parametrize(
    "sentence",
    [
        "Study 5 and studies 1 to 4, in the study-5 rig.",
        "A 95\\% interval, the Wilson 95\\% lower end.",
        "Published on 31 October 2026 and on 16 November 2026.",
        "With $\\Gamma=1$ and $m<2$, \\begin{equation} x^2_{1}+0 \\end{equation}.",
        "In \\texttt{s5-s0-021} and \\texttt{ptr-ds-restart-6}.",
    ],
)
def test_a_name_rule_takes_the_names(sentence):
    assert not ledger_problems(S_RELATED, sentence)


@pytest.mark.parametrize(
    "sentence",
    [
        "Calls came 0.25s late.",  # a unit against the number
        "It covered 269x of them.",
        "The cap is $30n$.",  # not the cap the code uses
        "The 90th percentile was used.",
        "Criterion P7 passed.",
        "A share of .5 was lost.",
        "It held in 1{,}277 runs.",
        "About 3k actions.",
    ],
)
def test_digits_outside_the_number_pattern_are_reported(sentence):
    seen = len(re.findall(NUMBER, sentence))
    assert unseen_digits(sentence) or seen, sentence
    assert unseen_digits(sentence) or ledger_problems(S_RELATED, sentence)


def test_the_unseen_digit_gate_passes_what_holds_no_result():
    ok = (
        "See~\\citep{fienberg1972,bird2018mse} and \\S\\ref{sec:s5results}, P1 and Q3, "
        "$\\hat z_0$, $\\tfrac12$, $\\chi^2_{1}$, the cap $20n$, \\input{tables/study5_s1} "
        "\\begin{table}[!tb] \\setlength\\itemsep{1pt} \\texttt{v1.0.0rc1} "
        "the 5th and 95th percentiles"
    )
    assert not unseen_digits(ok)


def test_a_bounded_entry_cannot_hold_a_decimal_or_go_without_a_reason(monkeypatch):
    body = "The share was 0.42 and the count 1 there."
    monkeypatch.setitem(BOUNDED, S_RELATED, [("share was [[0.42]] and", "a share we like")])
    assert any("needs a cell" in p for p in ledger_problems(S_RELATED, body))
    monkeypatch.setitem(BOUNDED, S_RELATED, [("the count [[1]] there", "ok")])
    assert any("no reason" in p for p in ledger_problems(S_RELATED, body))


def test_a_quoted_number_has_to_be_in_the_phrase_and_the_phrase_in_the_source():
    assert claim_problem(quoted("x", PREREG5, _RESTART), "90") is None
    assert "does not hold" in claim_problem(quoted("x", PREREG5, _RESTART), "9")
    assert "does not hold" in claim_problem(quoted("x", PREREG5, _RESTART), "70")
    wrong = quoted("x", PREREG5, "at a time drawn from 8 to 70 s and restarted")
    assert "does not say" in claim_problem(wrong, "70")
    assert "does not exist" in claim_problem(quoted("x", "docs/PREREG-NONE.md", "1 s"), "1")
    # A decimal's leading digit is not the whole number.
    assert "does not hold" in claim_problem(quoted("x", PREREG5, "under 0.90 (with"), "0")


def test_a_numeral_held_twice_is_reported(monkeypatch):
    twice = [*WHOLE[S_LIMITS], quoted("the [[216]] sessions", PREREG5, "at most 216 sessions")]
    monkeypatch.setitem(WHOLE, S_LIMITS, twice)
    assert any("held twice" in p for p in ledger_problems(S_LIMITS, SECTIONS[S_LIMITS]))


def test_every_whole_claim_reads_its_number_and_not_the_next():
    """The value check itself, apart from the words: each claim of WHOLE holds the number
    the paper prints and refuses that number plus one."""
    for title, claims in WHOLE.items():
        for claim in claims:
            _, number = claims_lib.locate(SECTIONS[title], claim["context"])
            assert claim_problem(claim, number) is None, claim["context"]
            if claim.get("constant"):
                continue  # `stated` takes any number the frozen text holds
            other = str(int(number) + 1)
            assert claim_problem(claim, other), f"{claim['context']!r} also reads {other}"
