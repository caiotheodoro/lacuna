from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import decisions_index  # noqa: E402

SURFACES = ["README.md", "docs/GUIDE.md", "docs/STUDY5.md", "llms.txt", "paper/lacuna-v1.tex"]
INLINE_CODE_RE = re.compile(r"`([^`]*)`")
PUNCTUATION = ",.;:()!?"


def render_inline_markdown(text: str) -> str:
    """Render the inline markup these tables use, leaving punctuation untouched."""
    return INLINE_CODE_RE.sub(r"\1", text)


def squash(text: str) -> str:
    return " ".join(render_inline_markdown(text).lower().split())


def exact_whitespace_normalised(text: str) -> str:
    """Normalise line wrapping only; case and punctuation remain significant."""
    return " ".join(render_inline_markdown(text).split())


def rows() -> list[dict[str, str]]:
    result: list[dict[str, str]] = []
    for line in (ROOT / "docs" / "RETRACTIONS.md").read_text().splitlines():
        if not line.startswith("| D"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != 4:
            raise AssertionError(f"bad retraction row: {line}")
        result.append(
            {"d": cells[0], "said_in": cells[1], "withdrawn": cells[2], "replaced_by": cells[3]}
        )
    return result


def decision_bodies() -> dict[int, str]:
    text = (ROOT / "docs" / "DECISIONS.md").read_text()
    matches = list(decisions_index.ENTRY_RE.finditer(text))
    bodies: dict[int, str] = {}
    for pos, match in enumerate(matches):
        end = matches[pos + 1].start() if pos + 1 < len(matches) else len(text)
        bodies[int(match.group(1))] = text[match.start() : end]
    return bodies


def evidence_entry_numbers(row: dict[str, str]) -> list[int]:
    """Return the withdrawing entry and every decision entry the citation names.

    Historical paper and document surfaces are not necessarily present in the
    current tree.  The durable evidence for their withdrawn wording is the
    dated withdrawing entry, which quotes or attributes that wording.  Where a
    decision entry is named in ``said_in``, the original entry is evidence too.
    """
    numbers = [int(row["d"].lstrip("D"))]
    numbers.extend(int(number) for number in re.findall(r"\bD(\d+)\b", row["said_in"]))
    return sorted(set(numbers))


def rows_missing_exact_evidence(
    table_rows: list[dict[str, str]], bodies: dict[int, str] | None = None
) -> list[str]:
    bodies = decision_bodies() if bodies is None else bodies
    missing: list[str] = []
    for row in table_rows:
        needle = exact_whitespace_normalised(row["withdrawn"])
        haystacks = [
            exact_whitespace_normalised(bodies[number])
            for number in evidence_entry_numbers(row)
            if number in bodies
        ]
        if not haystacks or not any(needle in haystack for haystack in haystacks):
            missing.append(f"{row['d']}: {row['withdrawn']}")
    return missing


def mutate_first_punctuation(text: str) -> str:
    for pos, char in enumerate(text):
        if char in PUNCTUATION:
            replacement = "!" if char != "!" else "?"
            return text[:pos] + replacement + text[pos + 1 :]
    raise AssertionError("retraction probe row has no punctuation to mutate")


def offenders(texts: dict[str, str]) -> list[str]:
    return [
        f"{row['d']}: {surface}"
        for row in rows()
        for surface, text in texts.items()
        if squash(row["withdrawn"]) in squash(text)
    ]


def surface_texts() -> dict[str, str]:
    return {
        surface: (ROOT / surface).read_text() for surface in SURFACES if (ROOT / surface).exists()
    }


def test_rows_exist():
    assert len(rows()) >= 10


def test_no_retracted_sentence_reappears():
    assert not offenders(surface_texts())


def test_the_gate_fires_on_a_retracted_sentence():
    row = rows()[0]
    assert offenders({"README.md": "intro " + render_inline_markdown(row["withdrawn"]) + " outro"})


def test_every_row_names_an_entry_that_exists():
    entries = decisions_index.parse_entries((ROOT / "docs" / "DECISIONS.md").read_text())
    numbers = {entry.number for entry in entries}
    assert all(int(row["d"].lstrip("D")) in numbers for row in rows())


def test_withdrawn_words_occur_exactly_in_the_decision_record():
    assert not rows_missing_exact_evidence(rows())


def test_the_exact_evidence_gate_fires_on_punctuation_drift():
    row = dict(rows()[0])
    row["withdrawn"] = mutate_first_punctuation(row["withdrawn"])
    assert rows_missing_exact_evidence([row])


def test_replacements_are_not_empty():
    assert all(row["replaced_by"] and row["withdrawn"] for row in rows())
