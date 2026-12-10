"""The registered τ² retail environment bundle."""

from __future__ import annotations

from lacuna.envs.base import Env
from lacuna.envs.tau2_retail.kernel import Tau2RetailKernel
from lacuna.envs.tau2_retail.tasks import make_episode
from lacuna.envs.tau2_retail.tools import (
    ACTION_TOOLS,
    LEDGER_OPS,
    TOOLS,
    VALUE_OPS,
    from_call,
    handlers,
    observe,
)
from lacuna.envs.tau2_retail.world import load_policy

TAU2_RETAIL = Env(
    name="tau2_retail",
    tools=TOOLS,
    action_tools=ACTION_TOOLS,
    handlers=handlers,
    normalise=from_call,
    observe=observe,
    make_episode=make_episode,
    make_kernel=Tau2RetailKernel,
    agent_system=load_policy(),
    ledger_ops=LEDGER_OPS,
    witness_value_ops=VALUE_OPS,
)
