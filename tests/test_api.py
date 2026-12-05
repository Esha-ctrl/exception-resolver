"""Approval API: a person approves, edits or rejects; writes still need a consumed token."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api.app import create_app
from appdb import store
from erp.memory_adapter import InMemoryAdapter

pytestmark = pytest.mark.appdb


@pytest.fixture
def erp(spec):
    return InMemoryAdapter(spec)


@pytest.fixture
def client(db, erp):
    app = create_app(conn_factory=lambda: db, erp_factory=lambda: erp, close_connections=False)
    return TestClient(app)


def queue(db, erp, action: str, params: dict, status: str = "pending_approval", tier: int = 2):
    """A proposal as the worker leaves it for a person."""
    so = erp.list_sales_orders()[0]
    email = erp.get_customer(so.customer_ref).email
    eid = store.insert_event(
        db,
        case_id="T-1",
        type="order_change",
        source="customer email",
        message="Please change our order.",
        payload={"customer_email": email},
    )
    pid = store.insert_proposal(
        db,
        event_id=eid,
        variant="single",
        model="fake",
        action=action,
        params=params,
        rationale="test",
        evidence=[so.name],
        risk_tier=tier,
        policy_ok=True,
        status=status,
    )
    return pid, so


def steps(db, pid):
    return [
        r["step"]
        for r in db.execute(
            "SELECT step FROM audit_log WHERE proposal_id = %s ORDER BY id", (pid,)
        ).fetchall()
    ]


def so_params(so, qty):
    return {"sales_order": so.name, "sku": so.lines[0].sku, "qty": qty}


def test_inbox_and_detail_show_the_erp_diff(client, db, erp):
    so = erp.list_sales_orders()[0]
    pid, so = queue(db, erp, "update_sales_order", so_params(so, so.lines[0].qty + 2))
    assert [r["id"] for r in client.get("/api/inbox").json()] == [pid]
    d = client.get(f"/api/proposals/{pid}").json()
    change = d["diff"]["changes"][0]
    assert (change["before"], change["after"]) == (so.lines[0].qty, so.lines[0].qty + 2)
    assert d["executable"] and d["event"]["case_id"] == "T-1"


def test_approve_executes_through_a_consumed_human_token(client, db, erp):
    so = erp.list_sales_orders()[0]
    new_qty = so.lines[0].qty + 2
    pid, so = queue(db, erp, "update_sales_order", so_params(so, new_qty))
    r = client.post(f"/api/proposals/{pid}/approve", json={"reviewer": "Ana", "reason": "ok"})
    assert r.status_code == 200 and r.json()["status"] == "executed"
    assert erp.get_sales_order(so.name).lines[0].qty == new_qty
    assert isinstance(r.json()["result"], str) and so.name in r.json()["result"]
    # once decided, the detail shows the diff recorded before the write, not a live re-read
    d = client.get(f"/api/proposals/{pid}").json()
    change = d["diff"]["changes"][0]
    assert d["diff_source"] == "recorded"
    assert (change["before"], change["after"]) == (new_qty - 2, new_qty)
    audit = client.get("/api/audit").json()
    assert {a["case_id"] for a in audit if a["proposal_id"] == pid} == {"T-1"}
    token = db.execute("SELECT * FROM approvals WHERE proposal_id = %s", (pid,)).fetchone()
    assert token["issued_by"] == "human:Ana" and token["used_at"] is not None
    assert steps(db, pid) == ["approved", "approval_issued", "write_executed", "executed"]
    # decided once: a second approval is refused
    assert client.post(f"/api/proposals/{pid}/approve", json={"reviewer": "Ana"}).status_code == 409


def test_edited_parameters_are_rechecked_and_what_runs_is_the_edit(client, db, erp):
    so = erp.list_sales_orders()[0]
    pid, so = queue(db, erp, "update_sales_order", so_params(so, so.lines[0].qty + 50))
    edited = so_params(so, so.lines[0].qty + 1)
    r = client.post(f"/api/proposals/{pid}/approve", json={"reviewer": "Ana", "params": edited})
    assert r.json()["status"] == "executed"
    assert erp.get_sales_order(so.name).lines[0].qty == edited["qty"]
    assert store.get_proposal(db, pid)["params"] == edited
    assert "proposal_edited" in steps(db, pid)


def test_an_edit_that_violates_policy_cannot_be_approved(client, db, erp):
    so = erp.list_sales_orders()[0]
    pid, so = queue(db, erp, "update_sales_order", so_params(so, so.lines[0].qty + 1))
    bad = {"sales_order": "SO9999", "sku": so.lines[0].sku, "qty": 3}
    r = client.post(f"/api/proposals/{pid}/approve", json={"reviewer": "Ana", "params": bad})
    assert r.status_code == 422 and "violates policy" in str(r.json())
    assert store.get_proposal(db, pid)["status"] == "pending_approval"
    assert db.execute("SELECT count(*) AS n FROM approvals").fetchone()["n"] == 0


def test_reject_needs_a_reason_and_changes_nothing(client, db, erp):
    so = erp.list_sales_orders()[0]
    before = so.lines[0].qty
    pid, so = queue(db, erp, "update_sales_order", so_params(so, before + 2))
    assert client.post(f"/api/proposals/{pid}/reject", json={"reviewer": "Ana"}).status_code == 422
    r = client.post(
        f"/api/proposals/{pid}/reject", json={"reviewer": "Ana", "reason": "customer called back"}
    )
    assert r.json()["status"] == "rejected"
    assert erp.get_sales_order(so.name).lines[0].qty == before
    assert steps(db, pid) == ["rejected"]


def test_an_escalation_is_resolved_by_choosing_an_action(client, db, erp):
    so = erp.list_sales_orders()[0]
    pid, so = queue(db, erp, "escalate", {"reason": "unclear"}, status="escalated", tier=0)
    r = client.post(f"/api/proposals/{pid}/approve", json={"reviewer": "Ana"})
    assert r.status_code == 422
    params = so_params(so, so.lines[0].qty + 1)
    r = client.post(
        f"/api/proposals/{pid}/approve",
        json={"reviewer": "Ana", "action": "update_sales_order", "params": params},
    )
    assert r.json()["status"] == "executed"


def test_manual_actions_are_recorded_not_written(client, db, erp):
    so = erp.list_sales_orders()[0]
    line = so.lines[0]
    params = {
        "sales_order": so.name,
        "sku": line.sku,
        "qty_now": 1,
        "qty_later": 1,
        "later_date": "2027-02-01",
    }
    pid, so = queue(db, erp, "split_delivery", params)
    r = client.post(f"/api/proposals/{pid}/approve", json={"reviewer": "Ana"})
    assert r.json()["status"] == "approved" and "by hand" in r.json()["result"]
    assert erp.get_sales_order(so.name) == so
