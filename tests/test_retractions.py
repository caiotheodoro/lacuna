from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import decisions_index  # noqa: E402

SURFACES = ["README.md", "docs/GUIDE.md", "docs/STUDY5.md", "llms.txt", "paper/lacuna-v1.tex"]


def squash(text: str) -> str:
    return " ".join(text.lower().split())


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


def offenders(texts: dict[str, str]) -> list[str]:
    return [
        f"{row['d']}: {surface}"
        for row in rows()
        for surface, text in texts.items()
        if squash(row["withdrawn"].strip("`")) in squash(text)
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
    assert offenders({"README.md": "intro " + row["withdrawn"].strip("`") + " outro"})


def test_every_row_names_an_entry_that_exists():
    entries = decisions_index.parse_entries((ROOT / "docs" / "DECISIONS.md").read_text())
    numbers = {entry.number for entry in entries}
    assert all(int(row["d"].lstrip("D")) in numbers for row in rows())


def test_replacements_are_not_empty():
    assert all(row["replaced_by"] and row["withdrawn"] for row in rows())
