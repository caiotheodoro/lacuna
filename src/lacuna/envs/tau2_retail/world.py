"""The vendored τ² retail database as lacuna's world state.

The DB is kept as plain JSON data, not as τ²'s pydantic models. `load_db`
normalizes the seven optional order fields to explicit nulls because that is
what τ²'s `RetailDB.model_validate(...).model_dump()` produces; the port's
canonical end state is then directly comparable with τ²'s own model dump.
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from lacuna.envs.kernel import TRACE_PATH

DATA_DIR = Path(__file__).resolve().parent / "data"
OPTIONAL_ORDER_FIELDS = (
    "cancel_reason",
    "exchange_items",
    "exchange_new_items",
    "exchange_payment_method_id",
    "exchange_price_difference",
    "return_items",
    "return_payment_method_id",
)


@dataclass
class Tau2RetailWorld:
    """A copy-on-write retail world.

    Product rows are never mutated by the pinned tool implementation. User and
    order rows are shared with the immutable template until a kernel write is
    about to mutate one, at which point only that row is deep-copied. This is
    what makes the registered 1,000-session design measurement cheap without
    changing any observable state.
    """

    db: dict[str, Any]
    files: dict[str, str] = field(default_factory=lambda: {TRACE_PATH: ""})
    initial_db: dict[str, Any] | None = None

    def order(self, order_id: str) -> dict:
        try:
            return self.db["orders"][order_id]
        except KeyError:
            raise KeyError("Order not found") from None

    def user(self, user_id: str) -> dict:
        try:
            return self.db["users"][user_id]
        except KeyError:
            raise KeyError("User not found") from None

    def mutable_order(self, order_id: str) -> dict:
        row = self.order(order_id)
        if self.initial_db is not None and row is self.initial_db["orders"].get(order_id):
            row = copy.deepcopy(row)
            self.db["orders"][order_id] = row
        return row

    def mutable_user(self, user_id: str) -> dict:
        row = self.user(user_id)
        if self.initial_db is not None and row is self.initial_db["users"].get(user_id):
            row = copy.deepcopy(row)
            self.db["users"][user_id] = row
        return row


def normalize_db(raw: dict[str, Any]) -> dict[str, Any]:
    db = copy.deepcopy(raw)
    for order in db["orders"].values():
        for key in OPTIONAL_ORDER_FIELDS:
            order.setdefault(key, None)
    return db


_DB_TEMPLATE: dict[str, Any] | None = None


def db_template() -> dict[str, Any]:
    """The normalized pinned DB template. Treat it as immutable."""
    global _DB_TEMPLATE
    if _DB_TEMPLATE is None:
        _DB_TEMPLATE = normalize_db(json.loads((DATA_DIR / "db.json").read_text()))
    return _DB_TEMPLATE


def load_db() -> dict[str, Any]:
    """A copy-on-write top-level DB whose rows share the immutable template."""
    template = db_template()
    return {
        "products": template["products"],
        "users": dict(template["users"]),
        "orders": dict(template["orders"]),
    }


def load_tasks() -> list[dict[str, Any]]:
    return json.loads((DATA_DIR / "tasks.json").read_text())


def load_policy() -> str:
    return (DATA_DIR / "policy.md").read_text()


def fresh_world() -> Tau2RetailWorld:
    template = db_template()
    return Tau2RetailWorld(load_db(), initial_db=template)


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
