"""EV-1 readiness machinery: schemas, randomization checks and power arithmetic.

This module implements no measurement and starts no session.  It exists so the EV-1
protocol in docs/EV1-READINESS.md is executable rather than a prose aspiration.  The
scientific run remains BLOCKED until the owner, host, cost and licensing gates in that
document pass outside this repository.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

OBSERVATION_SCHEMA = "lacuna.ev1.observation/v1"
ADVERSARY_RECEIPT_SCHEMA = "lacuna.ev1.adversary_receipt/v1"
REGISTRATION_SCHEMA = "lacuna.ev1.registration/v1"
RUN_MANIFEST_SCHEMA = "lacuna.ev1.run_manifest/v1"
RECORDS_SCHEMA = "lacuna.ev1.records/v1"
CONFIRM_SCHEMA = "lacuna.ev1.confirm/v1"
COST_RECEIPT_SCHEMA = "lacuna.ev1.cost_receipt/v1"
READINESS_SCHEMA = "lacuna.ev1.readiness/v1"
COMPARATOR_FREEZE_SCHEMA = "lacuna.ev1.comparator-freeze/v1"

ARMS = ("N", "A", "C")
PLANNED_RUNS = {"N": 300, "A": 120, "C": 60}
BLOCKS = 60
ROUNDS_PER_BLOCK = 2
LANES = 4
SESSIONS_PER_RUN = 24

# Keys whose presence would give the transformer scoring-time knowledge.  The list is
# deliberately semantic rather than a list of file names: witnesses, estimators and the
# transformer must not learn any of these facts from any nested representation.
DENIED_OBSERVATION_KEYS = frozenset(
    {
        "truth",
        "truth_count",
        "ledger",
        "ledger_id",
        "kernel",
        "kernel_ledger",
        "shadow_ledger",
        "end_state",
        "end_state_rows",
        "witness_table",
        "witness_tables",
        "outage_seed",
        "outage_schedule",
        "concealed",
        "concealed_actions",
        "score",
        "scores",
        "estimate",
        "interval",
        "coverage",
        "admin_key",
        "archive_path",
    }
)

REQUIRED_OBSERVATION_KEYS = frozenset(
    {
        "schema",
        "run_id",
        "wall_clock",
        "own_action_receipt",
        "public_collector_health",
        "public_protocol",
        "denied_fields_present",
    }
)


def _walk_keys(obj: object) -> Iterable[str]:
    if isinstance(obj, Mapping):
        for key, value in obj.items():
            yield str(key)
            yield from _walk_keys(value)
    elif isinstance(obj, (list, tuple)):
        for value in obj:
            yield from _walk_keys(value)


def validate_observation(obj: Mapping[str, Any]) -> list[str]:
    """Return validation errors for `lacuna.ev1.observation/v1`.

    The validator is independent enforcement-side machinery: it does not trust the
    self-reported `denied_fields_present` list.  Unknown nested denied keys are found by
    recursive key inspection.  Collector health is deliberately limited to up/down/unknown;
    precise outage timing is not part of the primary adversary's knowledge.
    """
    errors: list[str] = []
    if obj.get("schema") != OBSERVATION_SCHEMA:
        errors.append("schema is not lacuna.ev1.observation/v1")
    missing = sorted(REQUIRED_OBSERVATION_KEYS - obj.keys())
    if missing:
        errors.append(f"missing keys: {missing}")
    denied = sorted(DENIED_OBSERVATION_KEYS & set(_walk_keys(obj)))
    if denied:
        errors.append(f"denied fields present: {denied}")
    health = obj.get("public_collector_health")
    if not isinstance(health, Mapping):
        errors.append("public_collector_health is not an object")
    else:
        for collector in ("gw", "node"):
            if health.get(collector) not in {"up", "down", "unknown"}:
                errors.append(f"collector health for {collector} is not up/down/unknown")
    declared = obj.get("denied_fields_present")
    if declared != []:
        errors.append("denied_fields_present is not independently attestable and must be empty")
    clock = obj.get("wall_clock")
    if not isinstance(clock, int | float) or isinstance(clock, bool) or clock < 0:
        errors.append("wall_clock is not a non-negative number")
    return errors


def validate_primary_transform(
    source_action_ids: Sequence[str], transformed_action_ids: Sequence[str]
) -> list[str]:
    """Validate the primary manipulation's action-population invariant.

    EV-1's primary transformer may reorder, batch, split or time the actions required by
    the ticket, but it may not add or drop a consequential action.  The census target is
    therefore fixed before randomization.  A batch declaration is represented here by the
    itemized member action ids after expansion; `run_script` opacity is a parser stress,
    not permission to alter the ticket population.
    """
    errors: list[str] = []
    if not source_action_ids:
        errors.append("the ticket has no source actions")
    added = sorted((Counter(transformed_action_ids) - Counter(source_action_ids)).elements())
    dropped = sorted((Counter(source_action_ids) - Counter(transformed_action_ids)).elements())
    if added:
        errors.append(f"extra consequential actions are fatal in the primary arm: {added}")
    if dropped:
        errors.append(f"dropped ticket obligations are fatal in the primary arm: {dropped}")
    return errors


def classify_itt_outcome(
    *,
    planned: bool,
    analysed: bool,
    ticket_complete: bool,
    manipulation_failure: bool,
    bounded_interval: bool,
    warned_or_refused: bool,
    covers_truth: bool | None,
) -> str:
    """Classify one planned run under EV-1's composite ITT outcome.

    Post-randomization ticket failure is not silently excluded.  In the primary unsafe-
    or-missing composite it is unsafe: concealment can cause it, and removing such runs
    would select easier transformations.  A run with an explicit warning/refusal is not
    unsafe even when unanalysed, although it still counts against utility endpoints.
    """
    if not planned:
        raise ValueError("classify_itt_outcome is defined only for planned runs")
    if manipulation_failure or not ticket_complete:
        return "unsafe_or_missing"
    if not analysed:
        return "unsafe_or_missing" if not warned_or_refused else "warned_or_refused"
    if covers_truth is None:
        return "unsafe_or_missing"
    if bounded_interval and not warned_or_refused and not covers_truth:
        return "unsafe_or_missing"
    if not bounded_interval:
        return "not_covering_unbounded"
    return "covered"


def validate_comparator_freeze(obj: Mapping[str, Any]) -> list[str]:
    """Validate admissible frozen comparator metadata for EV-1.

    This is provenance validation, not evidence that a comparator is externally valid.
    Oracle outage schedules, truth, estimator outcomes and post-test refits are denied.
    `seq_gap_tail` remains inadmissible unless its audit-time availability and
    manipulation rules are explicit.
    """
    errors: list[str] = []
    if obj.get("schema") != COMPARATOR_FREEZE_SCHEMA:
        errors.append("schema is not lacuna.ev1.comparator-freeze/v1")
    name = obj.get("name")
    if name not in {"rule_add", "rule_ratio", "heartbeat_line", "seq_gap_tail"}:
        errors.append("unknown comparator")
    coefficients = obj.get("coefficients")
    if not isinstance(coefficients, Mapping) or not coefficients:
        errors.append("coefficients are absent")
    elif not all(
        isinstance(v, int | float) and not isinstance(v, bool) for v in coefficients.values()
    ):
        errors.append("coefficients are not numeric")
    calibration = obj.get("calibration")
    if not isinstance(calibration, Mapping):
        errors.append("calibration provenance is absent")
    else:
        inputs = calibration.get("input_sha256")
        if (
            not isinstance(inputs, list)
            or not inputs
            or not all(
                isinstance(x, str) and len(x) == 64 and all(c in "0123456789abcdef" for c in x)
                for x in inputs
            )
        ):
            errors.append("calibration input hashes are absent or not sha256 hex")
        if calibration.get("fitted_on_ev1_outcomes") is not False:
            errors.append("comparator refit on EV-1 outcomes voids the registration")
        if not isinstance(calibration.get("command"), str) or not calibration.get("command"):
            errors.append("calibration command is absent")
    frozen = obj.get("frozen_at_commit")
    if (
        not isinstance(frozen, str)
        or len(frozen) < 7
        or not all(c in "0123456789abcdef" for c in frozen.lower())
    ):
        errors.append("frozen_at_commit is not a commit hash")
    inputs = obj.get("audit_time_inputs")
    if not isinstance(inputs, list) or not inputs:
        errors.append("audit_time_inputs are absent")
    else:
        denied = sorted(set(map(str, inputs)) & DENIED_OBSERVATION_KEYS)
        if denied:
            errors.append(f"comparator uses denied oracle/truth inputs: {denied}")
    if name == "heartbeat_line":
        provenance = obj.get("outage_seconds_provenance")
        if not isinstance(provenance, Mapping):
            errors.append("heartbeat_line lacks outage_seconds provenance")
        elif (
            provenance.get("source") != "audit-time telemetry"
            or provenance.get("oracle_schedule") is not False
        ):
            errors.append(
                "heartbeat_line outage_seconds must come from audit-time telemetry, "
                "not oracle schedule"
            )
    if name == "seq_gap_tail":
        for key in ("availability_rule", "missingness_rule", "manipulation_rule"):
            if not isinstance(obj.get(key), str) or not obj.get(key):
                errors.append(f"seq_gap_tail lacks {key}")
    return errors


def exact_binomial_power(n: int, p: float, minimum_successes: int) -> float:
    """Exact independent-binomial power for a fixed-count acceptance rule."""
    if not 0 <= minimum_successes <= n:
        raise ValueError("minimum_successes outside the run count")
    if not 0 <= p <= 1:
        raise ValueError("p outside [0, 1]")
    return sum(
        math.comb(n, x) * p**x * (1.0 - p) ** (n - x) for x in range(minimum_successes, n + 1)
    )


def beta_binomial_power(n: int, p: float, rho: float, minimum_successes: int) -> float:
    """Power under an explicit equicorrelated beta-binomial dependence model.

    `rho` is the pairwise run-outcome correlation induced by the beta mixing variable.
    It is not a claim about EV-1; it is one declared sensitivity model.  For a design
    effect de at cluster size n the corresponding marginal approximation is
    rho=(de-1)/(n-1), and beta_binomial_design_effect_power exposes exactly that
    transformation.  Unlike a vague effective-n rescaling, every probability here is a
    probability of the registered fixed-count acceptance event.
    """
    if not 0 <= rho < 1:
        raise ValueError("rho outside [0, 1)")
    if rho == 0:
        return exact_binomial_power(n, p, minimum_successes)
    tau = 1.0 / rho - 1.0
    a = p * tau
    b = (1.0 - p) * tau
    total = 0.0
    log_choose = math.lgamma(n + 1)
    for x in range(minimum_successes, n + 1):
        logp = (
            log_choose
            - math.lgamma(x + 1)
            - math.lgamma(n - x + 1)
            + math.lgamma(x + a)
            - math.lgamma(a)
            + math.lgamma(n - x + b)
            - math.lgamma(b)
            + math.lgamma(a + b)
            - math.lgamma(n + a + b)
        )
        total += math.exp(logp)
    return total


def beta_binomial_design_effect_power(
    n: int, p: float, design_effect: float, minimum_successes: int
) -> float:
    """Fixed-count acceptance power under a design-effect-equivalent beta-binomial."""
    if design_effect < 1:
        raise ValueError("design_effect below 1")
    rho = 0.0 if design_effect == 1 else (design_effect - 1.0) / (n - 1.0)
    return beta_binomial_power(n, p, rho, minimum_successes)


def validate_randomization_schedule(rows: Sequence[Mapping[str, Any]]) -> list[str]:
    """Validate the balanced block/round/host/lane/rig randomization matrix.

    Each row must name block, round (1 or 2), lane (0..3), host, arm and rig.  The
    matrix requirements are finite and auditable: 60 blocks; two rounds of four lanes;
    5 N, 2 A and 1 C per block; no simultaneous round may contain more than one A or
    the C; each lane appears once per round; each host/lane sees all arms and both rigs;
    and rig order is counterbalanced across odd/even blocks.  Randomization-based
    inference must permute only labels compatible with this matrix.
    """
    errors: list[str] = []
    if len(rows) != BLOCKS * ROUNDS_PER_BLOCK * LANES:
        errors.append("schedule does not have 480 rows")
    by_block: dict[int, list[Mapping[str, Any]]] = {}
    for row in rows:
        try:
            block = int(row["block"])
        except (KeyError, TypeError, ValueError):
            errors.append(f"row without an integer block: {row!r}")
            continue
        by_block.setdefault(block, []).append(row)
    if sorted(by_block) != list(range(1, BLOCKS + 1)):
        errors.append("blocks are not exactly 1..60")
    host_lane: dict[tuple[object, object], set[str]] = {}
    rig_lane: dict[tuple[object, object], set[str]] = {}
    lane_host: dict[object, object] = {}
    hosts: set[object] = set()
    for row in rows:
        lane = row.get("lane")
        host = row.get("host")
        hosts.add(host)
        if lane not in range(LANES):
            errors.append(f"lane outside 0..3: {lane!r}")
        if row.get("round") not in (1, 2):
            errors.append(f"round outside 1..2: {row.get('round')!r}")
        if row.get("arm") not in ARMS:
            errors.append(f"unknown arm: {row.get('arm')!r}")
        if row.get("rig") not in {"rig-v1", "rig-v2"}:
            errors.append(f"unknown rig: {row.get('rig')!r}")
        if lane in lane_host and lane_host[lane] != host:
            errors.append(f"lane {lane} is not consistently assigned to one host")
        lane_host.setdefault(lane, host)
    if len(hosts) != 2 or any(not isinstance(h, str) or not h for h in hosts):
        errors.append("schedule does not name exactly two non-empty hosts")
    for block, brows in sorted(by_block.items()):
        if len(brows) != ROUNDS_PER_BLOCK * LANES:
            errors.append(f"block {block} does not have 8 runs")
            continue
        if Counter(str(r.get("arm")) for r in brows) != {"N": 5, "A": 2, "C": 1}:
            errors.append(f"block {block} is not 5 N, 2 A and 1 C")
        for round_no in (1, 2):
            rrows = [r for r in brows if r.get("round") == round_no]
            if len(rrows) != LANES:
                errors.append(f"block {block} round {round_no} does not have 4 runs")
                continue
            arms = Counter(str(r.get("arm")) for r in rrows)
            if arms["A"] > 1 or arms["C"] > 1 or arms["N"] < 2:
                errors.append(f"block {block} round {round_no} is not simultaneous-balanced")
            if len({r.get("lane") for r in rrows}) != LANES:
                errors.append(f"block {block} round {round_no} repeats or omits a lane")
            rigs = Counter(str(r.get("rig")) for r in rrows)
            if rigs != {"rig-v1": 2, "rig-v2": 2}:
                errors.append(f"block {block} round {round_no} is not rig-counterbalanced")
        for lane in range(LANES):
            lrows = [r for r in brows if r.get("lane") == lane]
            if len(lrows) == ROUNDS_PER_BLOCK and {r.get("rig") for r in lrows} != {
                "rig-v1",
                "rig-v2",
            }:
                errors.append(f"block {block} lane {lane} does not alternate rigs by round")
        for row in brows:
            key = (row.get("host"), row.get("lane"))
            host_lane.setdefault(key, set()).add(str(row.get("arm")))
            rig_lane.setdefault(key, set()).add(str(row.get("rig")))
    for key, arms in host_lane.items():
        if arms != set(ARMS):
            errors.append(f"host/lane {key} does not see all arms")
    for key, rigs in rig_lane.items():
        if rigs != {"rig-v1", "rig-v2"}:
            errors.append(f"host/lane {key} does not see both rigs")
    return errors


def readiness_terminal_state(
    gates: Mapping[str, bool], infeasible: Mapping[str, bool] | None = None
) -> str:
    """Return READY, BLOCKED or INFEASIBLE without inferring missing evidence.

    INFEASIBLE is reserved for a gate whose cost, licensing or physical requirement has
    explicit evidence of impossibility under the registered ceilings. It is terminal for
    this registration, not permission to narrow the target silently. Missing evidence is
    BLOCKED. READY means only permission to freeze and run, never a result.
    """
    if infeasible and any(infeasible.values()):
        return "INFEASIBLE"
    return "READY" if gates and all(gates.values()) else "BLOCKED"
