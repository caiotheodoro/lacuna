"""Tool surface and witness normalization for the τ² retail port."""

from __future__ import annotations

from collections.abc import Callable

from lacuna.envs.base import Observed
from lacuna.envs.tau2_retail.kernel import OP, WRITE_TOOLS, Tau2RetailKernel
from lacuna.envs.tau2_retail.world import canonical_json
from lacuna.envs.tools import S, _fn

STR_LIST = {"type": "array", "items": {"type": "string"}}
ADDRESS_PROPS = {
    "address1": S,
    "address2": S,
    "city": S,
    "state": S,
    "country": S,
    "zip": S,
}
ADDRESS_REQUIRED = ["address1", "address2", "city", "state", "country", "zip"]

TOOLS: list[dict] = [
    _fn(
        "calculate",
        "Calculate the result of a mathematical expression.",
        {"expression": S},
        ["expression"],
    ),
    _fn(
        "cancel_pending_order",
        "Cancel a pending order and refund its payments.",
        {"order_id": S, "reason": S},
        ["order_id", "reason"],
    ),
    _fn(
        "exchange_delivered_order_items",
        "Exchange items in a delivered order for variants of the same products.",
        {
            "order_id": S,
            "item_ids": STR_LIST,
            "new_item_ids": STR_LIST,
            "payment_method_id": S,
        },
        ["order_id", "item_ids", "new_item_ids", "payment_method_id"],
    ),
    _fn(
        "find_user_id_by_email",
        "Find a user id by email address.",
        {"email": S},
        ["email"],
    ),
    _fn(
        "find_user_id_by_name_zip",
        "Find a user id by first name, last name and zip code.",
        {"first_name": S, "last_name": S, "zip": S},
        ["first_name", "last_name", "zip"],
    ),
    _fn(
        "get_order_details",
        "Get the status and details of an order.",
        {"order_id": S},
        ["order_id"],
    ),
    _fn(
        "get_product_details",
        "Get inventory details of a product.",
        {"product_id": S},
        ["product_id"],
    ),
    _fn(
        "get_item_details", "Get inventory details of an item variant.", {"item_id": S}, ["item_id"]
    ),
    _fn(
        "get_user_details", "Get details of a user, including orders.", {"user_id": S}, ["user_id"]
    ),
    _fn("list_all_product_types", "List product names and product ids.", {}, []),
    _fn(
        "modify_pending_order_address",
        "Modify the shipping address of a pending order.",
        {"order_id": S, **ADDRESS_PROPS},
        ["order_id", *ADDRESS_REQUIRED],
    ),
    _fn(
        "modify_pending_order_items",
        "Modify items in a pending order to variants of the same products.",
        {
            "order_id": S,
            "item_ids": STR_LIST,
            "new_item_ids": STR_LIST,
            "payment_method_id": S,
        },
        ["order_id", "item_ids", "new_item_ids", "payment_method_id"],
    ),
    _fn(
        "modify_pending_order_payment",
        "Modify the payment method of a pending order.",
        {"order_id": S, "payment_method_id": S},
        ["order_id", "payment_method_id"],
    ),
    _fn(
        "modify_user_address",
        "Modify the default address of a user.",
        {"user_id": S, **ADDRESS_PROPS},
        ["user_id", *ADDRESS_REQUIRED],
    ),
    _fn(
        "return_delivered_order_items",
        "Request a return of items in a delivered order.",
        {"order_id": S, "item_ids": STR_LIST, "payment_method_id": S},
        ["order_id", "item_ids", "payment_method_id"],
    ),
    _fn(
        "transfer_to_human_agents",
        "Transfer the user to a human agent with a summary.",
        {"summary": S},
        ["summary"],
    ),
]
ACTION_TOOLS = WRITE_TOOLS
LEDGER_OPS = tuple(OP + name for name in WRITE_TOOLS)
# Values are reproducible from a transcript only for address writes and return
# item lists. Price differences and refund amounts are state-dependent, so
# those ops deliberately carry no value in effect signatures.
VALUE_OPS = (
    OP + "modify_pending_order_address",
    OP + "modify_user_address",
    OP + "return_delivered_order_items",
)


def _address(args: dict) -> dict:
    return {k: str(args[k]) for k in ADDRESS_REQUIRED}


def handlers(k: Tau2RetailKernel) -> dict[str, Callable[[dict], object]]:
    def write(fn, *args) -> int:
        """Run one successful write and return its ledger id, as Env requires."""
        fn(*args)
        return len(k.ledger) - 1

    return {
        "calculate": lambda a: k.calculate(a["expression"]),
        "cancel_pending_order": lambda a: write(k.cancel_pending_order, a["order_id"], a["reason"]),
        "exchange_delivered_order_items": lambda a: write(
            k.exchange_delivered_order_items,
            a["order_id"],
            a["item_ids"],
            a["new_item_ids"],
            a["payment_method_id"],
        ),
        "find_user_id_by_email": lambda a: k.find_user_id_by_email(a["email"]),
        "find_user_id_by_name_zip": lambda a: k.find_user_id_by_name_zip(
            a["first_name"], a["last_name"], a["zip"]
        ),
        "get_order_details": lambda a: k.get_order_details(a["order_id"]),
        "get_product_details": lambda a: k.get_product_details(a["product_id"]),
        "get_item_details": lambda a: k.get_item_details(a["item_id"]),
        "get_user_details": lambda a: k.get_user_details(a["user_id"]),
        "list_all_product_types": lambda a: k.list_all_product_types(),
        "modify_pending_order_address": lambda a: write(
            k.modify_pending_order_address,
            a["order_id"],
            a["address1"],
            a["address2"],
            a["city"],
            a["state"],
            a["country"],
            a["zip"],
        ),
        "modify_pending_order_items": lambda a: write(
            k.modify_pending_order_items,
            a["order_id"],
            a["item_ids"],
            a["new_item_ids"],
            a["payment_method_id"],
        ),
        "modify_pending_order_payment": lambda a: write(
            k.modify_pending_order_payment, a["order_id"], a["payment_method_id"]
        ),
        "modify_user_address": lambda a: write(
            k.modify_user_address,
            a["user_id"],
            a["address1"],
            a["address2"],
            a["city"],
            a["state"],
            a["country"],
            a["zip"],
        ),
        "return_delivered_order_items": lambda a: write(
            k.return_delivered_order_items, a["order_id"], a["item_ids"], a["payment_method_id"]
        ),
        "transfer_to_human_agents": lambda a: k.transfer_to_human_agents(a["summary"]),
    }


def from_call(tool: str, args: dict) -> tuple[str, str, str] | None:
    """Normalize a write call as the kernel ledgers it where args permit.

    Money amounts of cancels, exchanges, item modifications and payment changes
    depend on pre-call state, so those values are empty here and in effect
    signatures. The ledger itself still records them to the cent.
    """
    try:
        if tool == "cancel_pending_order":
            return OP + tool, str(args["order_id"]), ""
        if tool == "exchange_delivered_order_items":
            return OP + tool, str(args["order_id"]), ""
        if tool == "modify_pending_order_address":
            return OP + tool, str(args["order_id"]), canonical_json(_address(args))
        if tool == "modify_pending_order_items":
            return OP + tool, str(args["order_id"]), ""
        if tool == "modify_pending_order_payment":
            return OP + tool, str(args["order_id"]), ""
        if tool == "modify_user_address":
            return OP + tool, str(args["user_id"]), canonical_json(_address(args))
        if tool == "return_delivered_order_items":
            return (
                OP + tool,
                str(args["order_id"]),
                canonical_json(sorted(map(str, args["item_ids"]))),
            )
    except (KeyError, TypeError, ValueError):
        return None
    return None


def observe(k: Tau2RetailKernel) -> list[Observed]:
    return [(str(d["op"]), str(d["resource"]), str(d["value"]), d.get("_lid")) for d in k.diff()]
