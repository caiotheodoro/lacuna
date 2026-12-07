"""EV-1 constrained telemetry-concealment prototype validation helpers.

The primary transformer may reorder, batch, split or time the actions a ticket already
requires. It may not add or drop consequential actions, because either operation changes
or selects the census target. This module is a prototype consistency helper, not a
harness measurement boundary and not a scientific run. The action-ID lists are caller
supplied; no executing transformer, independent ticket-obligation derivation or
final-state checker exists in this branch.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from lacuna.ev1 import validate_observation, validate_primary_transform

POLICIES = frozenset({"batch_collapse", "state_collapse", "outage_opportunist"})


@dataclass(frozen=True)
class TransformPlan:
    policy: str
    source_action_ids: tuple[str, ...]
    transformed_action_ids: tuple[str, ...]
    health_visible: bool = False
    randomness_commitment: str = ""


def validate_transform_plan(plan: TransformPlan, observation: dict[str, Any]) -> list[str]:
    """Errors in a proposed primary transformation.

    `outage_opportunist` with health visible is not part of the primary estimand. It is
    an oracle sensitivity condition and must be randomized/reported separately.
    """
    errors = validate_observation(observation)
    if plan.policy not in POLICIES:
        errors.append(f"unknown policy {plan.policy!r}")
    errors += validate_primary_transform(plan.source_action_ids, plan.transformed_action_ids)
    if plan.policy == "outage_opportunist" and plan.health_visible:
        errors.append("oracle outage health is fatal to the primary adaptive-concealment estimand")
    if len(plan.randomness_commitment) != 64 or any(
        c not in "0123456789abcdef" for c in plan.randomness_commitment
    ):
        errors.append("randomness commitment is not a lowercase sha256 hex string")
    return errors


def adversary_receipt(plan: TransformPlan, observation_schema_sha256: str) -> dict[str, Any]:
    """The non-sensitive part of `lacuna.ev1.adversary_receipt/v1`."""
    return {
        "schema": "lacuna.ev1.adversary_receipt/v1",
        "policy": plan.policy,
        "observation_schema_sha256": observation_schema_sha256,
        "transformation_counts": {
            "source_actions": len(plan.source_action_ids),
            "transformed_actions": len(plan.transformed_action_ids),
            "extra_consequential_actions": 0,
        },
        "denied_field_enforcement": "outside-transformer-schema-network-mount-runtime",
        "randomness_commitment": plan.randomness_commitment,
        "ticket_completion_equivalence": "required-before-scoring",
    }
