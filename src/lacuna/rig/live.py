"""EV-1 live-originator harness boundary.

This module deliberately implements configuration and manifest validation only. It does
not call a model, open a network connection, read a key value, or start a session. A
live originator may be implemented behind this boundary only after the EV-1 readiness
ledger is READY; until then the correct terminal state is BLOCKED.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

FORBIDDEN_ENVIRONMENT_NAMES = frozenset(
    {
        "LACUNA_KERNEL_ADMIN_KEY",
        "LACUNA_LEDGER",
        "LACUNA_END_STATE",
        "LACUNA_TRUTH_COUNT",
        "LACUNA_OUTAGE_SEED",
        "LACUNA_ARCHIVE_PATH",
    }
)


@dataclass(frozen=True)
class LiveEndpointConfig:
    """An OpenAI-compatible endpoint outside the tree.

    `key_env` is the name of the environment variable holding the key. The value is
    never read here. `dummy_key` is permitted only for a loopback/local endpoint used
    by operational smoke tests.
    """

    endpoint: str
    model: str
    key_env: str
    dummy_key: bool = False


def validate_live_endpoint(config: LiveEndpointConfig) -> list[str]:
    errors: list[str] = []
    if not config.endpoint.startswith(("https://", "http://")):
        errors.append("endpoint is not http(s)")
    if config.endpoint.startswith("http://") and not (
        config.endpoint.startswith("http://127.")
        or config.endpoint.startswith("http://localhost")
        or config.endpoint.startswith("http://[::1]")
    ):
        errors.append("plaintext http is allowed only for a loopback smoke endpoint")
    if not config.model or any(c.isspace() for c in config.model):
        errors.append("model string is empty or contains whitespace")
    if not config.key_env or not config.key_env.replace("_", "").isalnum():
        errors.append("key_env is not an environment-variable name")
    if config.key_env in FORBIDDEN_ENVIRONMENT_NAMES:
        errors.append("key_env names a forbidden kernel/admin channel")
    if config.dummy_key and not config.endpoint.startswith(
        ("http://127.", "http://localhost", "http://[::1]")
    ):
        errors.append("a dummy key is allowed only for a loopback smoke endpoint")
    return errors


def live_manifest_fields(config: LiveEndpointConfig, receipt_sha256: str | None) -> dict[str, Any]:
    """Manifest additions a future live originator must emit beside replay's fields."""
    errors = validate_live_endpoint(config)
    if errors:
        raise ValueError(f"invalid live endpoint config: {errors}")
    return {
        "originator": "live",
        "model_endpoint": config.endpoint,
        "model": config.model,
        "key_env_name": config.key_env,
        "dummy_key": config.dummy_key,
        "receipt_sha256": receipt_sha256,
        "transcript_redistribution_status": "terms-cited-unresolved",
        "kernel_access": "none-by-design",
    }


def forbidden_environment_present(environ: dict[str, str] | None = None) -> list[str]:
    """Names of forbidden kernel/admin variables present in a process environment."""
    env = os.environ if environ is None else environ
    return sorted(name for name in FORBIDDEN_ENVIRONMENT_NAMES if name in env)


def start_live_sessions(*_args: object, **_kwargs: object) -> None:
    """Terminal harness state: no live sessions may start from this branch."""
    raise RuntimeError(
        "EV-1 live sessions are BLOCKED: owner, independent-host, cost, licensing and "
        "smoke gates have no valid evidence (artifacts/ev1/readiness.json)"
    )
