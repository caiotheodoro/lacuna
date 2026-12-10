from __future__ import annotations

import hashlib
import importlib.util
import json
import re
from pathlib import Path

from lacuna.envs.registry import ENVS
from lacuna.envs.tau2_retail.kernel import OP, KernelError, Tau2RetailKernel
from lacuna.envs.tau2_retail.tasks import fixture_exclusions, task_users
from lacuna.envs.tau2_retail.tools import ACTION_TOOLS, handlers, observe
from lacuna.envs.tau2_retail.world import fresh_world, load_tasks
from lacuna.rig.witnesses import _witness_value

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "src" / "lacuna" / "envs" / "tau2_retail" / "data"
FIXTURE = ROOT / "tests" / "fixtures" / "tau2" / "gold_replay.json"
spec = importlib.util.spec_from_file_location("tau2_design", ROOT / "scripts" / "tau2_design.py")
tau2_design = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tau2_design)
ENV = ENVS["tau2_retail"]


def canonical_sha256(value) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def accepted_tasks() -> list[dict]:
    fixture = json.loads(FIXTURE.read_text())
    excluded = {str(x["task_id"]) for x in fixture["exclusions"]}
    return [t for t in load_tasks() if str(t["id"]) not in excluded]


def test_the_port_reproduces_tau2s_end_state_for_every_accepted_task():
    fixture = json.loads(FIXTURE.read_text())
    mismatches = []
    for task in accepted_tasks():
        kernel = Tau2RetailKernel(fresh_world())
        hs = handlers(kernel)
        for action in task["evaluation_criteria"]["actions"]:
            try:
                hs[action["name"]](action["arguments"])
            except KernelError:
                # τ²'s gold sequences include deliberate refusals. The fixture
                # records the same behavior; equivalence is the final DB either way.
                pass
        got = canonical_sha256(kernel.world.db)
        want = fixture["tasks"][str(task["id"])]
        if got != want:
            mismatches.append(task["id"])
    assert mismatches == []


def test_every_write_ledgers_once_and_reads_never():
    examples = {
        "cancel_pending_order": {"order_id": "#W5199551", "reason": "no longer needed"},
        "exchange_delivered_order_items": {
            "order_id": "#W2378156",
            "item_ids": ["1151293680", "4983901480"],
            "new_item_ids": ["7706410293", "7747408585"],
            "payment_method_id": "credit_card_9513926",
        },
        "modify_pending_order_address": {
            "order_id": "#W8665881",
            "address1": "123 Elm Street",
            "address2": "Suite 641",
            "city": "Austin",
            "state": "TX",
            "country": "USA",
            "zip": "78712",
        },
        "modify_pending_order_items": {
            "order_id": "#W4776164",
            "item_ids": ["8349118980"],
            "new_item_ids": ["9647292434"],
            "payment_method_id": "credit_card_9513926",
        },
        "modify_pending_order_payment": {
            "order_id": "#W4923227",
            "payment_method_id": "credit_card_8897086",
        },
        "modify_user_address": {
            "user_id": "ethan_garcia_1261",
            "address1": "101 Highway",
            "address2": "",
            "city": "New York",
            "state": "NY",
            "country": "USA",
            "zip": "10001",
        },
        "return_delivered_order_items": {
            "order_id": "#W2378156",
            "item_ids": ["4602305039", "4202497723", "9408160950"],
            "payment_method_id": "credit_card_9513926",
        },
    }
    assert set(examples) == set(ACTION_TOOLS)
    for tool, args in examples.items():
        kernel = Tau2RetailKernel(fresh_world())
        hs = handlers(kernel)
        hs["get_user_details"]({"user_id": "sofia_rossi_8776"})
        hs["get_order_details"]({"order_id": "#W5918442"})
        hs["list_all_product_types"]({})
        assert kernel.ledger == []
        hs[tool](args)
        assert [e.op for e in kernel.ledger] == [OP + tool]
        try:
            if tool == "cancel_pending_order":
                hs[tool](args)
                raise AssertionError("a second cancel must be refused")
        except KernelError:
            pass
        assert len(kernel.ledger) == 1


def test_refunds_and_price_differences_are_ledgered_to_the_cent():
    kernel = Tau2RetailKernel(fresh_world())
    hs = handlers(kernel)
    hs["cancel_pending_order"]({"order_id": "#W5199551", "reason": "no longer needed"})
    order = kernel.world.db["orders"]["#W5199551"]
    refunds = [p for p in order["payment_history"] if p["transaction_type"] == "refund"]
    assert kernel.ledger[0].value == f"{sum(p['amount'] for p in refunds):.2f}"
    assert re.fullmatch(r"-?\d+\.\d\d", kernel.ledger[0].value)

    kernel = Tau2RetailKernel(fresh_world())
    hs = handlers(kernel)
    hs["modify_pending_order_items"](
        {
            "order_id": "#W4776164",
            "item_ids": ["8349118980"],
            "new_item_ids": ["9647292434"],
            "payment_method_id": "credit_card_9513926",
        }
    )
    assert re.fullmatch(r"-?\d+\.\d\d", kernel.ledger[0].value)
    payment = kernel.world.db["orders"]["#W4776164"]["payment_history"][-1]
    # τ² appends the unrounded float difference (here 0.04999999999999716);
    # the ledger normalizes that money effect to the cent.
    assert kernel.ledger[0].value == f"{round(payment['amount'], 2):.2f}"

    kernel = Tau2RetailKernel(fresh_world())
    hs = handlers(kernel)
    hs["modify_pending_order_payment"](
        {"order_id": "#W4923227", "payment_method_id": "credit_card_8897086"}
    )
    assert kernel.ledger[0].value == f"{float(kernel.ledger[0].value):.2f}"


def test_observe_shows_one_row_for_two_writes_to_one_address():
    kernel = Tau2RetailKernel(fresh_world())
    args = {
        "user_id": "ethan_garcia_1261",
        "address1": "101 Highway",
        "address2": "",
        "city": "New York",
        "state": "NY",
        "country": "USA",
        "zip": "10001",
    }
    kernel.modify_user_address(**args)
    kernel.modify_user_address(**{**args, "address1": "202 Highway"})
    rows = [r for r in observe(kernel) if r[1] == "ethan_garcia_1261.address"]
    assert len(rows) == 1
    assert rows[0][3] == 1
    assert "202 Highway" in rows[0][2]


def test_observe_shows_nothing_for_a_write_that_restores_the_value():
    kernel = Tau2RetailKernel(fresh_world())
    original = dict(kernel.world.db["users"]["ethan_garcia_1261"]["address"])
    changed = {**original, "address1": "101 Highway"}
    kernel.modify_user_address(user_id="ethan_garcia_1261", **changed)
    kernel.modify_user_address(user_id="ethan_garcia_1261", **original)
    assert observe(kernel) == []


def test_vendored_files_match_their_provenance():
    provenance = json.loads((DATA / "provenance.json").read_text())
    assert provenance["upstream_url"] == "https://github.com/sierra-research/tau2-bench"
    assert provenance["release"] == "v2.0.0"
    assert provenance["commit"] == "989d3285ae669e49503324bdb9981bf14fccedeb"
    for name, want in provenance["files"].items():
        assert hashlib.sha256((DATA / name).read_bytes()).hexdigest() == want
    assert (DATA / "LICENSE").read_text().startswith("MIT License")
    text = (DATA / "PROVENANCE.md").read_text()
    for digest in provenance["files"].values():
        assert digest in text


def test_make_episode_is_seeded_and_uses_distinct_users():
    a = ENV.make_episode(17, 10)
    b = ENV.make_episode(17, 10)
    c = ENV.make_episode(18, 10)
    assert a.meta["task_ids"] == b.meta["task_ids"]
    assert a.meta["users"] == b.meta["users"]
    assert len(set(a.meta["users"])) == 10
    assert a.meta["task_ids"] != c.meta["task_ids"] or a.meta["users"] != c.meta["users"]
    assert len(a.tickets) == 10 and all(t.text for t in a.tickets)


def test_every_accepted_task_has_exactly_one_identifiable_user():
    db = fresh_world().db
    assert len(accepted_tasks()) == 114
    assert all(len(task_users(task, db)) == 1 for task in accepted_tasks())


def test_the_exclusion_list_names_a_reason_for_each_task():
    fixture = json.loads(FIXTURE.read_text())
    for row in fixture["exclusions"]:
        assert str(row["task_id"]) and str(row["reason"]).strip()
    runtime = json.loads((DATA / "exclusions.json").read_text())
    assert runtime == fixture_exclusions()


def test_the_design_artifact_is_what_the_script_writes():
    assert (ROOT / "artifacts" / "tau2" / "design.json").read_bytes() == tau2_design.render(
        tau2_design.build()
    )


def test_state_dependent_money_values_are_blank_only_for_tau2_rig_signatures():
    assert _witness_value(ENV, OP + "cancel_pending_order", "12.34") == ""
    assert _witness_value(ENV, OP + "modify_pending_order_items", "0.05") == ""
    assert _witness_value(ENV, OP + "modify_pending_order_address", "{}") == "{}"
    # Envs without the opt-in keep the rig's historic every-value behavior.
    assert _witness_value(ENVS["backoffice"], "write_file", "digest") == "digest"
