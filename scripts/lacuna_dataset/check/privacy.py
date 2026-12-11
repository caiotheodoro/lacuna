"""Privacy and reasoning-text checks, moved verbatim out of the flat scripts/validate_dataset.py."""

from __future__ import annotations

import re
from pathlib import Path

from lacuna_dataset.check.constants import (
    _ESCAPES,
    ALLOWED_DOMAINS,
    ALLOWED_LITERALS,
    EMAIL,
    KEY_SHAPES,
    RAW_SHAPES,
    WITNESS_LABELS,
    Check,
)


def _allowed_host(host: str) -> bool:
    h = host.lower().rstrip(".")
    return any(h == d or h.endswith("." + d) for d in ALLOWED_DOMAINS)


def email_domain_status(domain: str) -> str:
    """'ok' for a reserved example domain, 'redo' for the scripted agent's x-suffix,
    'nodomain' for user@host, else 'bad'.

    `ScriptedAgent` gets a customer field wrong first by appending 'x' to the
    value, so a redone email update reads ...@example.orgx: the reserved
    domain plus one character, not a real address.
    """
    d = domain.lower()
    if "." not in d:
        # Result labels name an estimator and a witness set, as in
        # ll_bic@trace+proxy+env; any other user@host is flagged.
        return "label" if d in WITNESS_LABELS else "nodomain"
    for allowed in ALLOWED_DOMAINS:
        if d == allowed or d.endswith("." + allowed):
            return "ok"
        if d == allowed + "x":
            return "redo"
    return "bad"


def privacy_findings(text: str, where: str) -> tuple[list[str], int]:
    """Every privacy violation in `text`, and the count of tolerated redo addresses."""
    raw = text
    for literal in ALLOWED_LITERALS:
        raw = raw.replace(literal, " ")
    norm = _ESCAPES.sub(" ", raw)
    found = []
    for label, rx in KEY_SHAPES.items():
        hits = max(len(rx.findall(raw)), len(rx.findall(norm)))
        if hits:
            found.append(f"{where}: {label} x{hits}")
    redo = 0
    for m in EMAIL.finditer(norm):
        status = email_domain_status(m.group(1))
        if status == "bad":
            found.append(f"{where}: email outside the example domains ({m.group(1)})")
        elif status == "nodomain":
            found.append(f"{where}: email without a domain ({m.group(0)})")
        elif status == "redo":
            redo += 1
    for label, rx in RAW_SHAPES.items():
        hits = sorted({m.group(0) for m in rx.finditer(raw)})
        if label == "hostname":
            hits = [h for h in hits if not _allowed_host(h)]
        if hits:
            found.append(f"{where}: {label} {hits[:3]}")
    return found, redo


def check_privacy(dataset_dir: Path) -> Check:
    files = sorted(p for p in dataset_dir.rglob("*") if p.is_file())
    if not files:
        return ("privacy gate", False, "no files to scan, which is never a pass")
    found, redo = [], 0
    for p in files:
        f, r = privacy_findings(p.read_text(errors="replace"), str(p.relative_to(dataset_dir)))
        found += f
        redo += r
    if found:
        shown = "; ".join(found[:5]) + (f"; +{len(found) - 5} more" if len(found) > 5 else "")
        return ("privacy gate", False, shown)
    return (
        "privacy gate",
        True,
        f"{len(files)} files clean; {redo} scripted redo addresses (example.*x) tolerated",
    )


# ---------------------------------------------------------------------------
# release content, files and types
# ---------------------------------------------------------------------------

REASONING = "reasoning_content"


def reasoning_findings(text: str) -> list[int]:
    """Offsets of every `reasoning_content` that is not a bare mention of the key's name.

    Allowed: the name in backticks, as prose about the provider's 400 writes it
    (`reasoning_content`), and the name as a quoted string that is not a JSON
    key, as in code (reply.get("reasoning_content")) or a list of key names in
    transfer-behaviour.json. Anything else, a JSON key with a value or the
    name followed by text, may carry reasoning and fails.
    """
    norm = re.sub(r'\\+"', '"', text)
    bad = []
    for m in re.finditer(REASONING, norm):
        before = norm[m.start() - 1] if m.start() else ""
        after = norm[m.end()] if m.end() < len(norm) else ""
        if before == after == "`":
            continue
        if before == after == '"' and not norm[m.end() + 1 :].lstrip().startswith(":"):
            continue
        bad.append(m.start())
    return bad
