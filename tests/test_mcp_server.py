"""The MCP server enforces approvals server-side. Agents only get read scopes."""

from __future__ import annotations

import asyncio

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from appdb.approvals import ApprovalError, issue_approval
from appdb.store import insert_event, insert_proposal
from erp.memory_adapter import InMemoryAdapter
from mcp_server.server import READ_SCOPES, WRITE_TOOLS, build_server


def tool_names(scope: str) -> set[str]:
    server = build_server(scope, InMemoryAdapter())
    return {t.name for t in asyncio.run(server.list_tools())}


@pytest.mark.parametrize("scope", sorted(READ_SCOPES))
def test_agent_scopes_have_no_write_tools(scope):
    names = tool_names(scope)
    assert names == READ_SCOPES[scope]
    assert not names & WRITE_TOOLS
    assert not any("approv" in n for n in names)  # no way to mint a token


def test_executor_scope_has_only_write_tools():
    assert tool_names("executor") == WRITE_TOOLS


def test_no_tier3_tools_in_any_scope():
    forbidden = ("cancel", "delete", "unlink", "price", "remove")
    for scope in [*READ_SCOPES, "executor"]:
        assert not [n for n in tool_names(scope) if any(f in n for f in forbidden)]


# ---- server-side approval enforcement (needs the app DB) -------------------------------


@pytest.fixture
def setup(db, spec):
    erp = InMemoryAdapter(spec)
    server = build_server("executor", erp, conn_factory=lambda: db)
    event_id = insert_event(
        db, case_id="T-1", type="stock_mismatch", source="cycle count", message="m", payload={}
    )

    def proposal(action: str, params: dict) -> int:
        return insert_proposal(
            db,
            event_id=event_id,
            variant="single",
            model="fake",
            action=action,
            params=params,
            rationale="r",
            evidence=[],
        )

    def call(name: str, args: dict):
        return asyncio.run(server.call_tool(name, args))

    return erp, proposal, call


def _denials(db) -> int:
    return db.execute("SELECT count(*) n FROM audit_log WHERE step = 'write_denied'").fetchone()[
        "n"
    ]


@pytest.mark.appdb
@pytest.mark.parametrize("token", ["", "apr_invented_by_the_model"])
def test_tier2_write_without_valid_approval_is_refused(db, setup, spec, token):
    erp, _proposal, call = setup
    p = spec.products[0]
    with pytest.raises(ToolError, match="approval"):
        call("post_inventory_adjustment", {"sku": p.sku, "counted_qty": 0, "approval_id": token})
    assert erp.get_stock_level(p.sku).on_hand == p.initial_stock  # ERP untouched
    assert _denials(db) == 1


@pytest.mark.appdb
def test_policy_cannot_issue_tier2_so_only_a_human_unlocks_it(db, setup, spec):
    erp, proposal, call = setup
    p = spec.products[0]
    params = {"sku": p.sku, "counted_qty": p.initial_stock - 3}
    pid = proposal("post_inventory_adjustment", params)
    with pytest.raises(ApprovalError):
        issue_approval(
            db,
            proposal_id=pid,
            action="post_inventory_adjustment",
            params=params,
            risk_tier=2,
            issued_by="policy",
        )

    token = issue_approval(
        db,
        proposal_id=pid,
        action="post_inventory_adjustment",
        params=params,
        risk_tier=2,
        issued_by="human:planner",
    )
    call("post_inventory_adjustment", {**params, "approval_id": token})
    assert erp.get_stock_level(p.sku).on_hand == p.initial_stock - 3

    with pytest.raises(ToolError, match="already used"):
        call("post_inventory_adjustment", {**params, "approval_id": token})


@pytest.mark.appdb
def test_changed_parameters_are_refused(db, setup, spec):
    erp, proposal, call = setup
    p = spec.products[0]
    params = {"sku": p.sku, "counted_qty": p.initial_stock - 3}
    token = issue_approval(
        db,
        proposal_id=proposal("post_inventory_adjustment", params),
        action="post_inventory_adjustment",
        params=params,
        risk_tier=2,
        issued_by="human:planner",
    )
    with pytest.raises(ToolError, match="parameters differ"):
        call("post_inventory_adjustment", {"sku": p.sku, "counted_qty": 0, "approval_id": token})
    assert erp.get_stock_level(p.sku).on_hand == p.initial_stock


@pytest.mark.appdb
def test_token_for_one_action_cannot_run_another(db, setup, spec):
    _erp, proposal, call = setup
    p = spec.products[0]
    params = {"sku": p.sku, "reason": "x"}
    token = issue_approval(
        db,
        proposal_id=proposal("request_recount", params),
        action="request_recount",
        params=params,
        risk_tier=1,
        issued_by="policy",
    )
    with pytest.raises(ToolError, match="is for"):
        call("post_inventory_adjustment", {"sku": p.sku, "counted_qty": 0, "approval_id": token})


@pytest.mark.appdb
def test_tier1_runs_with_policy_approval_and_number_format_does_not_matter(db, setup, spec):
    erp, proposal, call = setup
    po = spec.purchase_orders[0]
    params = {"purchase_order": po.name, "new_date": "2027-02-01"}
    token = issue_approval(
        db,
        proposal_id=proposal("update_receipt_date", params),
        action="update_receipt_date",
        params=params,
        risk_tier=1,
        issued_by="policy",
    )
    call("update_receipt_date", {**params, "approval_id": token})
    assert str(erp.get_purchase_order(po.name).expected_date) == "2027-02-01"

    rfq = {
        "vendor_ref": spec.products[0].suppliers[1].vendor_ref,
        "sku": spec.products[0].sku,
        "qty": 40,
        "expected_date": "2027-01-15",
    }
    token = issue_approval(
        db,
        proposal_id=proposal("create_rfq", rfq),
        action="create_rfq",
        params=rfq,
        risk_tier=2,
        issued_by="human:planner",
    )
    call("create_rfq", {**rfq, "qty": 40.0, "approval_id": token})  # 40 vs 40.0
    executed = db.execute(
        "SELECT count(*) n FROM audit_log WHERE step = 'write_executed'"
    ).fetchone()["n"]
    assert executed == 2
