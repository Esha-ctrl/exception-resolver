"""Approval tokens are the gate in front of every ERP write."""

from __future__ import annotations

from datetime import timedelta

import pytest

from appdb.approvals import ApprovalError, consume_approval, issue_approval
from appdb.store import insert_event, insert_proposal

pytestmark = pytest.mark.appdb

PARAMS = {"sku": "SKU-003", "counted_qty": 37}


@pytest.fixture
def proposal_id(db) -> int:
    event_id = insert_event(
        db, case_id="T-1", type="stock_mismatch", source="cycle count", message="m", payload={}
    )
    return insert_proposal(
        db,
        event_id=event_id,
        variant="single",
        model="fake",
        action="post_inventory_adjustment",
        params=PARAMS,
        rationale="r",
        evidence=[],
    )


def test_policy_cannot_approve_tier2(db, proposal_id):
    with pytest.raises(ApprovalError, match="human"):
        issue_approval(
            db,
            proposal_id=proposal_id,
            action="post_inventory_adjustment",
            params=PARAMS,
            risk_tier=2,
            issued_by="policy",
        )


def test_tier3_can_never_be_approved(db, proposal_id):
    with pytest.raises(ApprovalError):
        issue_approval(
            db,
            proposal_id=proposal_id,
            action="cancel_order",
            params={},
            risk_tier=3,
            issued_by="human:planner",
        )


def test_human_approval_is_single_use_and_bound_to_params(db, proposal_id):
    token = issue_approval(
        db,
        proposal_id=proposal_id,
        action="post_inventory_adjustment",
        params=PARAMS,
        risk_tier=2,
        issued_by="human:planner",
    )
    with pytest.raises(ApprovalError, match="parameters differ"):
        consume_approval(
            db,
            approval_id=token,
            action="post_inventory_adjustment",
            params={**PARAMS, "counted_qty": 0},
        )
    with pytest.raises(ApprovalError, match="is for"):
        consume_approval(db, approval_id=token, action="create_rfq", params=PARAMS)

    row = consume_approval(db, approval_id=token, action="post_inventory_adjustment", params=PARAMS)
    assert row["issued_by"] == "human:planner"
    with pytest.raises(ApprovalError, match="already used"):
        consume_approval(db, approval_id=token, action="post_inventory_adjustment", params=PARAMS)


@pytest.mark.parametrize("token", [None, "", "apr_made_up_by_the_model"])
def test_missing_or_invented_token_rejected(db, token):
    with pytest.raises(ApprovalError):
        consume_approval(db, approval_id=token, action="post_inventory_adjustment", params=PARAMS)


def test_expired_token_rejected(db, proposal_id):
    token = issue_approval(
        db,
        proposal_id=proposal_id,
        action="request_recount",
        params={"sku": "SKU-003"},
        risk_tier=1,
        issued_by="policy",
        ttl=timedelta(seconds=-1),
    )
    with pytest.raises(ApprovalError, match="expired"):
        consume_approval(db, approval_id=token, action="request_recount", params={"sku": "SKU-003"})


def test_param_key_order_does_not_matter(db, proposal_id):
    token = issue_approval(
        db,
        proposal_id=proposal_id,
        action="request_recount",
        params={"sku": "SKU-003", "reason": "x"},
        risk_tier=1,
        issued_by="policy",
    )
    consume_approval(
        db, approval_id=token, action="request_recount", params={"reason": "x", "sku": "SKU-003"}
    )
