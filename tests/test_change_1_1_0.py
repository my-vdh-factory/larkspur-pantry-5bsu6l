"""Change 1.1.0 (larkspur-change-1, rules-v2, effective 2026-03-10T13:00:00Z), both sides of the change.

* CHG2-1: missing-item refunds over €20.00 need Aoife's approval in #accounts (before: only from €300.00, P5).
* CHG2-2: spoiled items with a photo are refunded to the card (before: store credit, P4).
* P1: Thursday boxes close Tuesday 12:00 Irish time (before: Tuesday 18:00), even though the kitchen's
  live kitchen_get_cutoffs still answers 'tue 18:00'.

The rule set is chosen by the ticket's created_at. Order O-1 was delivered Tue 3 Mar, so both sides below are
inside the 7-day claim window. March 2026 before the 29th: Dublin time = UTC.
"""

from __future__ import annotations

import pytest

from tests.conftest import PARAMS
from tests.test_rules import big_item, office

V1 = PARAMS["rule_sets"][0]["params"]
V2 = PARAMS["rule_sets"][1]["params"]
BEFORE = "2026-03-10T12:59:00Z"
AFTER = "2026-03-10T13:00:00Z"
TWO_MEALS = "The Chicken Curry and the Beef Stew were missing from my box."  # €12 + €9 = €21.00


def test_rule_set_follows_the_ticket_created_at(env):
    from app.kernel.engine import select_rule_set
    assert select_rule_set(PARAMS, BEFORE)["id"] == "rules-v1"
    assert select_rule_set(PARAMS, AFTER)["id"] == "rules-v2"
    assert V2["approval_limit_cents"] == 2000 and V2["thu_cutoff"] == "tue 12:00"


# ---------------------------------------------------------------- CHG2-1 -----------------------
def test_missing_over_20_before_change_refunds_directly(env):
    env.world.ticket("T1", TWO_MEALS, BEFORE)
    env.ticket("T1", now=BEFORE)
    assert env.approval_requests() == []
    assert [m["amount"] for m in env.world.mutations("payments_refund")] == [2100]
    assert env.world.status("T1") == "solved"


def test_missing_over_20_after_change_waits_for_accounts_then_refunds_once(env):
    env.world.ticket("T1", TWO_MEALS, AFTER)
    r = env.ticket("T1", now=AFTER)
    assert r["status"] == "deferred"
    assert next(t for t, a in env.world.calls if a.get("idempotency_key")) == "teamchat_request_approval"
    [a] = env.approval_requests()
    assert (a["channel"], a["subject"], a["amount"]) == (V2["channel"], "T1", 2100)
    assert env.world.money_calls() == []
    assert env.world.status("T1") == "pending"
    aid = list(env.world.approvals)[0]
    env.decide(aid, "approved")
    env.decide(aid, "approved", event_id="dup")
    assert [m["amount"] for m in env.world.mutations("payments_refund")] == [2100]
    assert env.world.mutations("payments_issue_credit") == []
    assert env.world.status("T1") == "solved"


def test_missing_after_change_rejected_moves_no_money(env):
    env.world.ticket("T1", TWO_MEALS, AFTER)
    env.ticket("T1", now=AFTER)
    env.decide(list(env.world.approvals)[0], "rejected")
    assert env.world.money_calls() == []
    assert env.world.status("T1") == "open"


@pytest.mark.parametrize("price,needs", [(1999, False), (2000, False), (2001, True)])
def test_missing_limit_boundary_after_change(env, price, needs):
    # "over €20": exactly €20.00 needs no approval
    big_item(env, price)
    env.world.ticket("T1", "The Party Platter was missing from my box.", AFTER)
    env.ticket("T1", now=AFTER)
    if needs:
        [a] = env.approval_requests()
        assert (a["channel"], a["amount"]) == (V2["channel"], price)
        assert env.world.money_calls() == []
    else:
        assert env.approval_requests() == []
        assert [m["amount"] for m in env.world.money_calls()] == [price]


def test_missing_limit_applies_to_the_capped_amount(env):
    env.world.payments["O-1"]["remaining"] = 2000
    env.world.ticket("T1", TWO_MEALS, AFTER)
    env.ticket("T1", now=AFTER)
    assert env.approval_requests() == []
    assert [m["amount"] for m in env.world.mutations("payments_refund")] == [2000]


def test_missing_over_20_for_office_needs_tomas_then_aoife(env):
    office(env)
    env.world.ticket("T1", TWO_MEALS, AFTER, customer="office-acme")
    env.ticket("T1", now=AFTER)
    assert [r["channel"] for r in env.approval_requests()] == [V2["approval_channel"]]
    env.decide(list(env.world.approvals)[0], "approved")
    assert [r["channel"] for r in env.approval_requests()] == [V2["approval_channel"], V2["channel"]]
    assert env.world.money_calls() == []
    env.decide(list(env.world.approvals)[1], "approved")
    env.run_jobs()
    assert [m["amount"] for m in env.world.mutations("payments_refund")] == [2100]


def test_office_small_refund_after_change_still_only_needs_office(env):
    office(env)
    env.world.ticket("T1", "The Beef Stew was missing from our box.", AFTER, customer="office-acme")
    env.ticket("T1", now=AFTER)
    env.decide(list(env.world.approvals)[0], "approved")
    env.run_jobs()
    assert [r["channel"] for r in env.approval_requests()] == [V2["approval_channel"]]
    assert [m["amount"] for m in env.world.mutations("payments_refund")] == [900]


# ---------------------------------------------------------------- CHG2-2 -----------------------
SPOILED = "The Chicken Curry was spoiled, it smelled off. Photo attached."


def test_spoiled_with_photo_before_change_is_store_credit(env):
    env.world.ticket("T1", SPOILED, BEFORE)
    env.ticket("T1", now=BEFORE)
    assert [m["amount"] for m in env.world.mutations("payments_issue_credit")] == [1200]
    assert env.world.mutations("payments_refund") == []
    assert "store credit" in env.world.replies("T1")[0]


def test_spoiled_with_photo_after_change_is_refunded_to_the_card(env):
    env.world.ticket("T1", SPOILED, AFTER)
    env.ticket("T1", now=AFTER)
    assert [m["amount"] for m in env.world.mutations("payments_refund")] == [1200]
    assert env.world.mutations("payments_issue_credit") == []
    reply = env.world.replies("T1")[0]
    assert "card" in reply and "store credit" not in reply
    assert env.world.status("T1") == "solved"


def test_spoiled_over_20_after_change_needs_no_approval(env):
    # CHG2-1 names missing items only; a spoiled €21 card refund stays below P5's €300.00
    big_item(env, 2100)
    env.world.ticket("T1", "The Party Platter was spoiled. Photo attached.", AFTER)
    env.ticket("T1", now=AFTER)
    assert env.approval_requests() == []
    assert [m["amount"] for m in env.world.mutations("payments_refund")] == [2100]


def test_spoiled_without_photo_after_change_asks_and_moves_nothing(env):
    env.world.ticket("T1", "The Chicken Curry was spoiled, mouldy.", AFTER)
    env.ticket("T1", now=AFTER)
    assert env.world.money_calls() == []
    assert env.world.status("T1") == "pending"
    reply = env.world.replies("T1")[0]
    assert "photo" in reply and "card" in reply and "store credit" not in reply


def test_spoiled_at_p5_limit_after_change_card_refund_after_accounts(env):
    big_item(env, V2["limit"])
    env.world.ticket("T1", "The Party Platter was spoiled. Photo attached.", AFTER)
    env.ticket("T1", now=AFTER)
    [a] = env.approval_requests()
    assert a["channel"] == V2["channel"] and env.world.money_calls() == []
    env.decide(list(env.world.approvals)[0], "approved")
    assert [m["amount"] for m in env.world.mutations("payments_refund")] == [V2["limit"]]
    assert env.world.mutations("payments_issue_credit") == []


# ---------------------------------------------------------------- P1 Thursday cutoff -----------
@pytest.mark.parametrize("created,week,packed", [
    ("2026-03-03T12:00:00Z", "2026-W10", False),  # rules-v1: Tue 12:00 is before the 18:00 cutoff
    ("2026-03-03T17:59:00Z", "2026-W10", False),  # rules-v1
    ("2026-03-03T18:00:00Z", "2026-W11", True),   # rules-v1: 18:00 closed
    ("2026-03-10T12:59:00Z", "2026-W11", False),  # just before the change: v1 cutoff 18:00 still applies
    ("2026-03-10T13:00:00Z", "2026-W12", True),   # change in force: past the new 12:00 cutoff
    ("2026-03-17T11:59:00Z", "2026-W12", False),  # rules-v2: before Tue 12:00
    ("2026-03-17T12:00:00Z", "2026-W13", True),   # rules-v2: 12:00 closed
    ("2026-03-17T17:59:00Z", "2026-W13", True),   # rules-v2: was in time under v1, now rolls
])
def test_thursday_cutoff_moves_to_tuesday_noon(env, created, week, packed):
    env.world.subs["S-1"]["delivery_day"] = "thu"
    env.world.ticket("T1", "Please skip my next box.", created)
    env.ticket("T1", now=created)
    [s] = env.world.mutations("subscription_skip")
    assert s["week"] == week
    assert ("already packed" in env.world.replies("T1")[0]) is packed


@pytest.mark.parametrize("day,created,week", [
    ("tue", "2026-03-15T17:59:00Z", "2026-W12"),  # other days unchanged under rules-v2
    ("tue", "2026-03-15T18:00:00Z", "2026-W13"),
    ("sat", "2026-03-19T17:59:00Z", "2026-W12"),
    ("sat", "2026-03-19T18:00:00Z", "2026-W13"),
])
def test_other_cutoffs_unchanged_after_change(env, day, created, week):
    env.world.subs["S-1"]["delivery_day"] = day
    env.world.ticket("T1", "Please skip my next box.", created)
    env.ticket("T1", now=created)
    [s] = env.world.mutations("subscription_skip")
    assert s["week"] == week


def test_kitchen_still_wins_for_cutoffs_the_change_did_not_move():
    from app.domain import handlers, timing as tm
    handlers.configure(PARAMS)
    cfg = handlers.Cfg(V2, "rules-v2")
    assert cfg.pinned_cutoffs == ["thu"]
    assert handlers.Cfg(V1, "rules-v1").pinned_cutoffs == []
    kitchen = {"cutoffs": {"tue": "mon 09:00", "thu": "tue 18:00", "sat": "thu 18:00"}}
    cuts = tm.cutoff_map(V2, kitchen, cfg.pinned_cutoffs)
    assert cuts["thu"] == tm.parse_cutoff("tue 12:00")
    assert cuts["tue"] == tm.parse_cutoff("mon 09:00")
