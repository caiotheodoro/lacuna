#!/usr/bin/env python3
"""The machine-readable boundary of endpoint-only validation evidence.

The values are negative controls, not positive security evidence: a clean start/finish
binding cannot see a transient edit-and-revert, and this repository neither has nor
claims an external monitor. Exact comparison is deliberate; an altered, missing or
upgraded boundary is malformed evidence metadata.
"""

import json


class DuplicateKeyError(ValueError):
    """One JSON object used the same key twice, so the object is ambiguous."""


def object_without_duplicate_keys(pairs: list[tuple[str, object]]) -> dict:
    """A JSON object hook that refuses duplicate keys instead of keeping the last one."""

    out = {}
    for key, value in pairs:
        if key in out:
            raise DuplicateKeyError(f"duplicate JSON object key {key!r}")
        out[key] = value
    return out


def loads_without_duplicate_keys(text: str | bytes):
    """Parse JSON only when every object key is unique."""

    return json.loads(text, object_pairs_hook=object_without_duplicate_keys)


BOUNDARY_SCHEMA = "lacuna-endpoint-evidence-boundary/1"
ENDPOINT_EVIDENCE = {
    "schema": BOUNDARY_SCHEMA,
    "evidence_ceiling": "endpoint_only",
    "transient_edit_revert": "not excluded",
    "external_monitor": "none claimed",
    "establishes_continuous_integrity": False,
    "establishes_holder_validation": False,
    "establishes_release_evidence": False,
}

STRICT_REPORT_KEYS = frozenset(
    "version shard commit by finished exitstatus collect_only collected selected results".split()
)
STRICT_COMMIT_KEYS = frozenset("head dirty end_head end_dirty".split())
STRICT_SHARD_KEYS = frozenset("index count".split())
STRICT_RESULT_KEYS = frozenset("outcome cpu_s wall_s".split())


def endpoint_evidence() -> dict:
    """A mutable copy of the exact endpoint-only evidence boundary."""

    return dict(ENDPOINT_EVIDENCE)


def endpoint_evidence_sound(value) -> bool:
    """Whether `value` is exactly the boundary, with no missing, added or upgraded field."""

    return value == ENDPOINT_EVIDENCE
