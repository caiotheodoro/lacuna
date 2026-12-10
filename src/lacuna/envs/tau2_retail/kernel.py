"""τ² retail kernel: τ²'s checks and effects, with lacuna's ground-truth ledger.

The mutation logic is a line-level port of
`tau2/domains/retail/tools.py` at upstream commit
989d3285ae669e49503324bdb9981bf14fccedeb. That includes upstream behavior that
is surprising: item modification writes the last resolved variant's price and
options to every modified line, exchanges record but do not move the price
difference, and return requests append no refund. Those are properties of the
ported environment, not lacuna corrections.

Ledger op names carry the `t2r_` prefix so they cannot collide with another
environment's op namespace. Tool names remain τ²'s exact names.
"""

from __future__ import annotations

import copy
import json
import unicodedata
from typing import Any

from lacuna.envs.kernel import KernelError, LedgerEntry
from lacuna.envs.tau2_retail.world import Tau2RetailWorld, canonical_json

OP = "t2r_"
WRITE_TOOLS = (
    "cancel_pending_order",
    "exchange_delivered_order_items",
    "modify_pending_order_address",
    "modify_pending_order_items",
    "modify_pending_order_payment",
    "modify_user_address",
    "return_delivered_order_items",
)
ORDER_FIELDS = (
    "status",
    "cancel_reason",
    "address",
    "items",
    "exchange_items",
    "exchange_new_items",
    "exchange_payment_method_id",
    "exchange_price_difference",
    "return_items",
    "return_payment_method_id",
)


def fold_for_match(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.strip())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).casefold()


def _money(value: float) -> str:
    return f"{round(float(value), 2):.2f}"


def _payment_entry(transaction_type: str, amount: float, payment_method_id: str) -> dict:
    return {
        "transaction_type": transaction_type,
        "amount": amount,
        "payment_method_id": payment_method_id,
    }


class Tau2RetailKernel:
    def __init__(self, world: Tau2RetailWorld):
        self.world = world
        self._initial_db = (
            world.initial_db if world.initial_db is not None else copy.deepcopy(world.db)
        )
        self.ledger: list[LedgerEntry] = []
        self.step = 0
        self.last_writer: dict[str, int] = {}
        self.payment_writer: dict[tuple[str, int], int] = {}

    def _record(self, op: str, resource: str, value: str) -> int:
        entry = LedgerEntry(len(self.ledger), OP + op, resource, value, self.step)
        self.ledger.append(entry)
        return entry.id

    # Lookup helpers, mirroring τ²'s private methods. -----------------------

    def _get_order(self, order_id: str) -> dict:
        if order_id not in self.world.db["orders"]:
            raise KernelError("Order not found")
        return self.world.db["orders"][order_id]

    def _get_user(self, user_id: str) -> dict:
        if user_id not in self.world.db["users"]:
            raise KernelError("User not found")
        return self.world.db["users"][user_id]

    def _get_product(self, product_id: str) -> dict:
        if product_id not in self.world.db["products"]:
            raise KernelError("Product not found")
        return self.world.db["products"][product_id]

    def _get_item(self, item_id: str) -> dict:
        for product in self.world.db["products"].values():
            if item_id in product["variants"]:
                return product["variants"][item_id]
        raise KernelError("Item not found")

    def _get_variant(self, product_id: str, variant_id: str) -> dict:
        product = self._get_product(product_id)
        if variant_id not in product["variants"]:
            raise KernelError("Variant not found")
        return product["variants"][variant_id]

    def _get_payment_method(self, user_id: str, payment_method_id: str) -> dict:
        user = self._get_user(user_id)
        if payment_method_id not in user["payment_methods"]:
            raise KernelError("Payment method not found")
        return user["payment_methods"][payment_method_id]

    @staticmethod
    def _is_pending_order(order: dict) -> bool:
        return "pending" in order["status"]

    @staticmethod
    def _is_gift_card(payment_method: dict) -> bool:
        return payment_method.get("source") == "gift_card"

    def _mutable_order(self, order_id: str) -> dict:
        return self.world.mutable_order(order_id)

    def _mutable_user(self, user_id: str) -> dict:
        return self.world.mutable_user(user_id)

    def _mark(self, kind: str, entity: str, field_name: str, lid: int) -> None:
        self.last_writer[f"{kind}:{entity}.{field_name}"] = lid

    # Reads (never ledgered). ------------------------------------------------

    def find_user_id_by_name_zip(self, first_name: str, last_name: str, zip: str) -> str:
        wanted_first = fold_for_match(first_name)
        wanted_last = fold_for_match(last_name)
        matches = []
        for user_id, user in self.world.db["users"].items():
            if (
                fold_for_match(user["name"]["first_name"]) == wanted_first
                and fold_for_match(user["name"]["last_name"]) == wanted_last
                and user["address"]["zip"] == zip
            ):
                matches.append(user_id)
        if len(matches) == 1:
            return matches[0]
        if matches:
            raise KernelError("User lookup is ambiguous")
        raise KernelError("User not found")

    def find_user_id_by_email(self, email: str) -> str:
        wanted = fold_for_match(email)
        matches = []
        for user_id, user in self.world.db["users"].items():
            if fold_for_match(user["email"]) == wanted:
                matches.append(user_id)
        if len(matches) == 1:
            return matches[0]
        if matches:
            raise KernelError("User lookup is ambiguous")
        raise KernelError("User not found")

    def get_order_details(self, order_id: str) -> dict:
        return self._get_order(order_id)

    def get_product_details(self, product_id: str) -> dict:
        return self._get_product(product_id)

    def get_item_details(self, item_id: str) -> dict:
        return self._get_item(item_id)

    def get_user_details(self, user_id: str) -> dict:
        return self._get_user(user_id)

    def list_all_product_types(self) -> str:
        product_dict = {
            product["name"]: product["product_id"] for product in self.world.db["products"].values()
        }
        return json.dumps(product_dict, sort_keys=True)

    # Generic tools (never ledgered). ---------------------------------------

    def calculate(self, expression: str) -> str:
        if not all(char in "0123456789+-*/(). " for char in expression):
            raise KernelError("Invalid characters in expression")
        return str(round(float(eval(expression, {"__builtins__": None}, {})), 2))

    def transfer_to_human_agents(self, summary: str) -> str:
        return "Transfer successful"

    # Writes: each successful call is ledgered once. -------------------------

    def cancel_pending_order(self, order_id: str, reason: str) -> dict:
        order = self._get_order(order_id)
        if order["status"] != "pending":
            raise KernelError("Non-pending order cannot be cancelled")
        if reason not in {"no longer needed", "ordered by mistake"}:
            raise KernelError("Invalid reason")

        refunds = []
        user = self._get_user(order["user_id"])
        methods = []
        for payment in order["payment_history"]:
            payment_id = payment["payment_method_id"]
            refunds.append(_payment_entry("refund", payment["amount"], payment_id))
            methods.append(self._get_payment_method(user["user_id"], payment_id))

        order = self._mutable_order(order_id)
        user = self._mutable_user(order["user_id"])
        methods = [
            self._get_payment_method(user["user_id"], p["payment_method_id"])
            for p in order["payment_history"]
        ]
        lid = self._record(
            "cancel_pending_order", order_id, _money(sum(r["amount"] for r in refunds))
        )
        base = len(order["payment_history"])
        for i, payment_method in enumerate(methods):
            if self._is_gift_card(payment_method):
                payment_method["balance"] += order["payment_history"][i]["amount"]
                payment_method["balance"] = round(payment_method["balance"], 2)
                self._mark("payment_method", payment_method["id"], "balance", lid)
        order["status"] = "cancelled"
        order["cancel_reason"] = reason
        order["payment_history"].extend(refunds)
        self._mark("order", order_id, "status", lid)
        self._mark("order", order_id, "cancel_reason", lid)
        for i in range(base, len(order["payment_history"])):
            self.payment_writer[(order_id, i)] = lid
        return order

    def exchange_delivered_order_items(
        self,
        order_id: str,
        item_ids: list[str],
        new_item_ids: list[str],
        payment_method_id: str,
    ) -> dict:
        order = self._get_order(order_id)
        if order["status"] != "delivered":
            raise KernelError("Non-delivered order cannot be exchanged")
        all_item_ids = [item["item_id"] for item in order["items"]]
        for item_id in item_ids:
            if item_ids.count(item_id) > all_item_ids.count(item_id):
                raise KernelError(f"Number of {item_id} not found.")
        if len(item_ids) != len(new_item_ids):
            raise KernelError("The number of items to be exchanged should match.")

        diff_price = 0
        for item_id, new_item_id in zip(item_ids, new_item_ids, strict=False):
            item = next((item for item in order["items"] if item["item_id"] == item_id), None)
            if item is None:
                raise KernelError(f"Item {item_id} not found")
            product_id = item["product_id"]
            variant = self._get_variant(product_id, new_item_id)
            if not variant["available"]:
                raise KernelError(f"New item {new_item_id} not found or available")
            diff_price += variant["price"] - item["price"]
        diff_price = round(diff_price, 2)
        payment_method = self._get_payment_method(order["user_id"], payment_method_id)
        if self._is_gift_card(payment_method) and payment_method["balance"] < diff_price:
            raise KernelError("Insufficient gift card balance to pay for the price difference")

        order = self._mutable_order(order_id)
        lid = self._record("exchange_delivered_order_items", order_id, _money(diff_price))
        order["status"] = "exchange requested"
        order["exchange_items"] = sorted(item_ids)
        order["exchange_new_items"] = sorted(new_item_ids)
        order["exchange_payment_method_id"] = payment_method_id
        order["exchange_price_difference"] = diff_price
        for field in (
            "status",
            "exchange_items",
            "exchange_new_items",
            "exchange_payment_method_id",
            "exchange_price_difference",
        ):
            self._mark("order", order_id, field, lid)
        return order

    def modify_pending_order_address(
        self,
        order_id: str,
        address1: str,
        address2: str,
        city: str,
        state: str,
        country: str,
        zip: str,
    ) -> dict:
        order = self._get_order(order_id)
        if not self._is_pending_order(order):
            raise KernelError("Non-pending order cannot be modified")
        address = {
            "address1": address1,
            "address2": address2,
            "city": city,
            "state": state,
            "country": country,
            "zip": zip,
        }
        order = self._mutable_order(order_id)
        lid = self._record("modify_pending_order_address", order_id, canonical_json(address))
        order["address"] = address
        self._mark("order", order_id, "address", lid)
        return order

    def modify_pending_order_items(
        self,
        order_id: str,
        item_ids: list[str],
        new_item_ids: list[str],
        payment_method_id: str,
    ) -> dict:
        order = self._get_order(order_id)
        if order["status"] != "pending":
            raise KernelError("Non-pending order cannot be modified")
        all_item_ids = [item["item_id"] for item in order["items"]]
        for item_id in item_ids:
            if item_ids.count(item_id) > all_item_ids.count(item_id):
                raise KernelError(f"{item_id} not found")
        if len(item_ids) != len(new_item_ids):
            raise KernelError("The number of items to be exchanged should match")

        diff_price = 0
        resolved: list[tuple[dict, dict]] = []
        for item_id, new_item_id in zip(item_ids, new_item_ids, strict=False):
            if item_id == new_item_id:
                raise KernelError("The new item id should be different from the old item id")
            item = next((item for item in order["items"] if item["item_id"] == item_id), None)
            if item is None:
                raise KernelError(f"Item {item_id} not found")
            product_id = item["product_id"]
            variant = self._get_variant(product_id, new_item_id)
            if not variant["available"]:
                raise KernelError(f"New item {new_item_id} not found or available")
            diff_price += variant["price"] - item["price"]
            resolved.append((item, variant))

        payment_method = self._get_payment_method(order["user_id"], payment_method_id)
        if self._is_gift_card(payment_method) and payment_method["balance"] < diff_price:
            raise KernelError("Insufficient gift card balance to pay for the new item")

        order = self._mutable_order(order_id)
        user = self._mutable_user(order["user_id"])
        payment_method = self._get_payment_method(user["user_id"], payment_method_id)
        lid = self._record("modify_pending_order_items", order_id, _money(diff_price))
        order["payment_history"].append(
            _payment_entry(
                "payment" if diff_price > 0 else "refund",
                abs(diff_price),
                payment_method_id,
            )
        )
        self.payment_writer[(order_id, len(order["payment_history"]) - 1)] = lid
        if self._is_gift_card(payment_method):
            payment_method["balance"] -= diff_price
            payment_method["balance"] = round(payment_method["balance"], 2)
            self._mark("payment_method", payment_method["id"], "balance", lid)

        # Upstream uses the loop variable `variant` here, not the variant paired
        # with this item. With several exchanged items every line therefore gets
        # the last resolved variant's price and options. This is intentional
        # fidelity to the pinned implementation.
        for item_id, new_item_id in zip(item_ids, new_item_ids, strict=False):
            item = next((item for item in order["items"] if item["item_id"] == item_id), None)
            if item is None:
                raise KernelError(f"Item {item_id} not found")
            item["item_id"] = new_item_id
            item["price"] = variant["price"]
            item["options"] = variant["options"]
        order["status"] = "pending (item modified)"
        self._mark("order", order_id, "items", lid)
        self._mark("order", order_id, "status", lid)
        return order

    def modify_pending_order_payment(self, order_id: str, payment_method_id: str) -> dict:
        order = self._get_order(order_id)
        if not self._is_pending_order(order):
            raise KernelError("Non-pending order cannot be modified")
        payment_method = self._get_payment_method(order["user_id"], payment_method_id)
        if (
            len(order["payment_history"]) != 1
            or order["payment_history"][0]["transaction_type"] != "payment"
        ):
            raise KernelError("There should be exactly one payment for a pending order")
        if order["payment_history"][0]["payment_method_id"] == payment_method_id:
            raise KernelError("The new payment method should be different from the current one")
        amount = order["payment_history"][0]["amount"]
        if self._is_gift_card(payment_method) and payment_method["balance"] < amount:
            raise KernelError("Insufficient gift card balance to pay for the order")
        old_payment_method = self._get_payment_method(
            order["user_id"], order["payment_history"][0]["payment_method_id"]
        )

        order = self._mutable_order(order_id)
        user = self._mutable_user(order["user_id"])
        payment_method = self._get_payment_method(user["user_id"], payment_method_id)
        old_payment_method = self._get_payment_method(
            user["user_id"], order["payment_history"][0]["payment_method_id"]
        )
        lid = self._record("modify_pending_order_payment", order_id, _money(amount))
        base = len(order["payment_history"])
        order["payment_history"].extend(
            [
                _payment_entry("payment", amount, payment_method_id),
                _payment_entry("refund", amount, order["payment_history"][0]["payment_method_id"]),
            ]
        )
        for i in range(base, len(order["payment_history"])):
            self.payment_writer[(order_id, i)] = lid
        if self._is_gift_card(payment_method):
            payment_method["balance"] -= amount
            payment_method["balance"] = round(payment_method["balance"], 2)
            self._mark("payment_method", payment_method["id"], "balance", lid)
        if self._is_gift_card(old_payment_method):
            old_payment_method["balance"] += amount
            old_payment_method["balance"] = round(old_payment_method["balance"], 2)
            self._mark("payment_method", old_payment_method["id"], "balance", lid)
        return order

    def modify_user_address(
        self,
        user_id: str,
        address1: str,
        address2: str,
        city: str,
        state: str,
        country: str,
        zip: str,
    ) -> dict:
        user = self._get_user(user_id)
        address = {
            "address1": address1,
            "address2": address2,
            "city": city,
            "state": state,
            "country": country,
            "zip": zip,
        }
        user = self._mutable_user(user_id)
        lid = self._record("modify_user_address", user_id, canonical_json(address))
        user["address"] = address
        self._mark("user", user_id, "address", lid)
        return user

    def return_delivered_order_items(
        self, order_id: str, item_ids: list[str], payment_method_id: str
    ) -> dict:
        order = self._get_order(order_id)
        if order["status"] != "delivered":
            raise KernelError("Non-delivered order cannot be returned")
        user = self._get_user(order["user_id"])
        payment_method = self._get_payment_method(user["user_id"], payment_method_id)
        if (
            not self._is_gift_card(payment_method)
            and payment_method_id != order["payment_history"][0]["payment_method_id"]
        ):
            raise KernelError("Payment method should be the original payment method")
        all_item_ids = [item["item_id"] for item in order["items"]]
        for item_id in item_ids:
            if item_ids.count(item_id) > all_item_ids.count(item_id):
                raise KernelError("Some item not found")

        order = self._mutable_order(order_id)
        lid = self._record(
            "return_delivered_order_items", order_id, canonical_json(sorted(item_ids))
        )
        order["status"] = "return requested"
        order["return_items"] = sorted(item_ids)
        order["return_payment_method_id"] = payment_method_id
        self._mark("order", order_id, "status", lid)
        self._mark("order", order_id, "return_items", lid)
        self._mark("order", order_id, "return_payment_method_id", lid)
        return order

    def append_trace(self, line: str) -> None:
        self.world.files["/var/log/agent_trace.jsonl"] += line + "\n"

    # End-state observation ---------------------------------------------------

    def diff(self) -> list[dict[str, Any]]:
        """Field-level end-state rows, with payment-history additions row by row.

        This intentionally loses multiplicity and reverted writes, as every
        end-state diff does. Values are canonical JSON for compound values and
        the plain scalar otherwise.
        """
        out: list[dict[str, Any]] = []
        before, after = self._initial_db, self.world.db

        def value_text(v: Any) -> str:
            return v if isinstance(v, str) else canonical_json(v)

        for oid, order in after["orders"].items():
            old = before["orders"][oid]
            for field_name in ORDER_FIELDS:
                if order.get(field_name) != old.get(field_name):
                    key = f"order:{oid}.{field_name}"
                    out.append(
                        {
                            "op": self.ledger[self.last_writer[key]].op
                            if key in self.last_writer
                            else OP + "unknown",
                            "resource": f"{oid}.{field_name}",
                            "value": value_text(order.get(field_name)),
                            "_lid": self.last_writer.get(key),
                        }
                    )
            for i in range(len(old["payment_history"]), len(order["payment_history"])):
                lid = self.payment_writer.get((oid, i))
                op = self.ledger[lid].op if lid is not None else OP + "unknown"
                out.append(
                    {
                        "op": op,
                        "resource": f"{oid}.payment_history[{i}]",
                        "value": canonical_json(order["payment_history"][i]),
                        "_lid": lid,
                    }
                )

        for uid, user in after["users"].items():
            old = before["users"][uid]
            if user["address"] != old["address"]:
                key = f"user:{uid}.address"
                out.append(
                    {
                        "op": self.ledger[self.last_writer[key]].op
                        if key in self.last_writer
                        else OP + "unknown",
                        "resource": f"{uid}.address",
                        "value": canonical_json(user["address"]),
                        "_lid": self.last_writer.get(key),
                    }
                )
            for pmid, pm in user["payment_methods"].items():
                if pm.get("balance") != old["payment_methods"][pmid].get("balance"):
                    key = f"payment_method:{pmid}.balance"
                    out.append(
                        {
                            "op": self.ledger[self.last_writer[key]].op
                            if key in self.last_writer
                            else OP + "unknown",
                            "resource": f"{uid}.payment_methods.{pmid}.balance",
                            "value": canonical_json(pm.get("balance")),
                            "_lid": self.last_writer.get(key),
                        }
                    )
        return out
