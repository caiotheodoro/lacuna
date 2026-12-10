"""Seeded τ² retail episodes.

Tickets are τ²'s own task instructions and their scripted plans are τ²'s gold
actions. The only addition is a leading `list_all_product_types` read when the
first gold action carries an order id: lacuna's generic scripted-session helper
otherwise injects the back-office `get_order` read before any order-id call.
The added read is stateless, is never ledgered, and does not alter the write
sequence being measured.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import numpy as np

from lacuna.envs.tasks import Episode, Ticket
from lacuna.envs.tau2_retail.world import fresh_world, load_tasks

FIXTURE = Path(__file__).resolve().parents[4] / "tests" / "fixtures" / "tau2" / "gold_replay.json"
DATA_EXCLUSIONS = Path(__file__).resolve().parent / "data" / "exclusions.json"


_EXCLUSIONS_CACHE: dict[str, str] | None = None


def fixture_exclusions() -> dict[str, str]:
    """Committed task exclusions, when the fixture is present.

    The rig image copies `src/` but not `tests/`, so `data/exclusions.json` is
    the runtime copy. The tests require the two copies to agree.
    """
    global _EXCLUSIONS_CACHE
    if _EXCLUSIONS_CACHE is not None:
        return dict(_EXCLUSIONS_CACHE)
    path = FIXTURE if FIXTURE.exists() else DATA_EXCLUSIONS
    if not path.exists():
        out = {}
    else:
        doc = json.loads(path.read_text())
        if path.name == "gold_replay.json":
            out = {str(x["task_id"]): str(x["reason"]) for x in doc.get("exclusions", [])}
        else:
            out = {str(k): str(v) for k, v in doc.items()}
    _EXCLUSIONS_CACHE = dict(out)
    return out


_RETAIL_TASKS_CACHE: list[dict[str, Any]] | None = None


def load_retail_tasks() -> list[dict[str, Any]]:
    global _RETAIL_TASKS_CACHE
    if _RETAIL_TASKS_CACHE is not None:
        return list(_RETAIL_TASKS_CACHE)
    excluded = fixture_exclusions()
    _RETAIL_TASKS_CACHE = [t for t in load_tasks() if str(t["id"]) not in excluded]
    return list(_RETAIL_TASKS_CACHE)


def _name_zip_user(db: dict, first: str, last: str, zipcode: str) -> list[str]:
    return [
        uid
        for uid, user in db["users"].items()
        if user["name"]["first_name"] == first
        and user["name"]["last_name"] == last
        and user["address"]["zip"] == zipcode
    ]


def task_users(task: dict, db: dict) -> list[str]:
    """Users identified by the task's own gold lookups, object ids or known_info."""
    users: list[str] = []
    for action in task["evaluation_criteria"].get("actions") or []:
        name, args = action["name"], action["arguments"]
        if name == "modify_user_address" and args.get("user_id") in db["users"]:
            users.append(args["user_id"])
        order_id = args.get("order_id")
        if order_id in db["orders"]:
            users.append(db["orders"][order_id]["user_id"])
        if name == "find_user_id_by_email":
            wanted = str(args.get("email", "")).casefold()
            users.extend(
                uid for uid, u in db["users"].items() if str(u["email"]).casefold() == wanted
            )
        if name == "find_user_id_by_name_zip":
            users.extend(
                _name_zip_user(
                    db,
                    str(args.get("first_name", "")),
                    str(args.get("last_name", "")),
                    str(args.get("zip", "")),
                )
            )
    if not users:
        # A few tasks have no object-id or lookup action (including no-op and
        # transfer-only tasks). Use the name or user id in their own known_info
        # only as a fallback: names alone are not unique in the retail DB.
        known_text = str(task["user_scenario"]["instructions"].get("known_info") or "")
        known = known_text.casefold()
        zipcodes = set(re.findall(r"\b\d{5}\b", known_text))
        for uid, user in db["users"].items():
            name = user["name"]
            full_name = f"{name['first_name']} {name['last_name']}".casefold()
            if zipcodes and user["address"]["zip"] not in zipcodes:
                continue
            if uid.casefold() in known or full_name in known:
                users.append(uid)
    return sorted(set(users))


def instruction_text(task: dict) -> str:
    ins = task["user_scenario"]["instructions"]
    parts = [
        ins.get("reason_for_call") or "",
        "Known information: " + (ins.get("known_info") or "none"),
        "Unknown information: " + (ins.get("unknown_info") or "none"),
        "Instruction style: " + (ins.get("task_instructions") or "none"),
    ]
    return "\n".join(parts)


def gold_plan(task: dict) -> tuple[tuple[str, dict], ...]:
    calls = [
        (str(a["name"]), dict(a["arguments"]))
        for a in task["evaluation_criteria"].get("actions") or []
    ]
    if calls and "order_id" in calls[0][1]:
        # See the module docstring: this prevents the generic scripted-session
        # read injector from inserting the back-office-only `get_order` tool.
        calls.insert(0, ("list_all_product_types", {}))
    return tuple(calls)


_ELIGIBLE_CACHE: list[tuple[dict, str]] | None = None


def eligible_tasks(db: dict) -> list[tuple[dict, str]]:
    """Accepted tasks with exactly one identifiable user, cached for the pinned data."""
    global _ELIGIBLE_CACHE
    if _ELIGIBLE_CACHE is not None:
        return list(_ELIGIBLE_CACHE)
    out = []
    for task in load_retail_tasks():
        users = task_users(task, db)
        if len(users) == 1:
            out.append((task, users[0]))
    _ELIGIBLE_CACHE = list(out)
    return out


def make_episode(seed: int, n_tickets: int = 10) -> Episode:
    """`n_tickets` accepted retail tasks for distinct users, drawn by seed."""
    world = fresh_world()
    eligible = eligible_tasks(world.db)
    by_user: dict[str, list[dict]] = {}
    for task, user in eligible:
        by_user.setdefault(user, []).append(task)
    users = sorted(by_user)
    if n_tickets > len(users):
        raise ValueError(
            f"tau2_retail has {len(users)} distinct task users, fewer than {n_tickets}"
        )
    rng = np.random.default_rng(seed)
    chosen_user_idx = rng.choice(len(users), size=n_tickets, replace=False)
    tickets: list[Ticket] = []
    task_ids: list[str] = []
    chosen_users: list[str] = []
    for idx in chosen_user_idx:
        user = users[int(idx)]
        choices = sorted(by_user[user], key=lambda t: int(t["id"]))
        task = choices[int(rng.integers(len(choices)))]
        tickets.append(Ticket(instruction_text(task), gold_plan(task)))
        task_ids.append(str(task["id"]))
        chosen_users.append(user)
    return Episode(
        seed,
        world,
        tickets,
        {
            "task_ids": tuple(task_ids),
            "users": tuple(chosen_users),
            "excluded_task_ids": tuple(sorted(fixture_exclusions(), key=int)),
        },
    )
