"""Contract tests for ERP writes, run on both adapters.

Memory: a fresh adapter per test. Odoo: the shared seeded database, so every test restores
what it changed (in `finally`), keeping the read contract tests valid.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from erp.base import ERPAdapter, InvalidRequestError, NotFoundError
from erp.memory_adapter import InMemoryAdapter
from erp.seed_data import SeedSpec


@pytest.fixture(params=["memory", pytest.param("odoo", marks=pytest.mark.odoo)])
def erp(request, spec: SeedSpec) -> ERPAdapter:
    if request.param == "memory":
        return InMemoryAdapter(spec)
    return request.getfixturevalue("odoo_adapter")


def _cleanup_odoo(erp: ERPAdapter, model: str, domain: list, cancel: str | None = None) -> None:
    client = getattr(erp, "client", None)
    if client is None:
        return
    ids = client.call(model, "search", domain)
    if ids and cancel:
        client.action(model, cancel, ids)
    if ids:
        client.call(model, "unlink", ids)


def test_update_receipt_date_moves_po_and_receipt(erp: ERPAdapter, spec: SeedSpec):
    po = spec.purchase_orders[1]
    new = po.expected_date + timedelta(days=6)
    before = {ln.sku: erp.get_stock_level(ln.sku).incoming for ln in po.lines}
    try:
        got = erp.update_receipt_date(po.name, new)
        assert got.expected_date == new
        assert erp.list_receipts(purchase_order=po.name)[0].scheduled_date == new
        assert {sku: erp.get_stock_level(sku).incoming for sku in before} == before
    finally:
        erp.update_receipt_date(po.name, po.expected_date)
    assert erp.get_purchase_order(po.name).expected_date == po.expected_date


def test_update_receipt_date_unknown_po(erp: ERPAdapter, spec: SeedSpec):
    with pytest.raises(NotFoundError):
        erp.update_receipt_date("PO9999", spec.anchor_date)


def test_request_recount(erp: ERPAdapter):
    try:
        req = erp.request_recount("SKU-003", "cycle count 37 vs system 45")
        assert req in erp.list_recount_requests()
    finally:
        _cleanup_odoo(erp, "mail.activity", [("summary", "=like", "Recount requested: %")])
    with pytest.raises(NotFoundError):
        erp.request_recount("NOPE", "x")


def test_post_inventory_adjustment(erp: ERPAdapter, spec: SeedSpec):
    p = spec.products[2]
    try:
        level = erp.post_inventory_adjustment(p.sku, p.initial_stock - 8)
        assert level.on_hand == p.initial_stock - 8
        assert erp.get_stock_level(p.sku).on_hand == p.initial_stock - 8
    finally:
        erp.post_inventory_adjustment(p.sku, p.initial_stock)
    assert erp.get_stock_level(p.sku).on_hand == p.initial_stock
    with pytest.raises(InvalidRequestError):
        erp.post_inventory_adjustment(p.sku, -1)


def test_update_sales_order_qty_and_date(erp: ERPAdapter, spec: SeedSpec):
    so = spec.sales_orders[0]
    line = so.lines[0]
    outgoing = erp.get_stock_level(line.sku).outgoing
    new_date = so.commitment_date - timedelta(days=3)
    try:
        got = erp.update_sales_order(
            so.name, sku=line.sku, qty=line.qty + 20, commitment_date=new_date
        )
        assert got.commitment_date == new_date
        assert next(ln for ln in got.lines if ln.sku == line.sku).qty == line.qty + 20
        assert erp.get_stock_level(line.sku).outgoing == outgoing + 20
    finally:
        erp.update_sales_order(
            so.name, sku=line.sku, qty=line.qty, commitment_date=so.commitment_date
        )
    assert erp.get_stock_level(line.sku).outgoing == outgoing


@pytest.mark.parametrize(
    "kwargs",
    [{}, {"qty": 5}, {"sku": "SKU-999", "qty": 5}, {"sku": "first", "qty": 0}],
    ids=["nothing", "qty-without-sku", "sku-not-on-order", "zero-qty"],
)
def test_update_sales_order_rejects_bad_requests(erp: ERPAdapter, spec: SeedSpec, kwargs):
    so = spec.sales_orders[0]
    if kwargs.get("sku") == "first":
        kwargs = {**kwargs, "sku": so.lines[0].sku}
    with pytest.raises(InvalidRequestError):
        erp.update_sales_order(so.name, **kwargs)


def test_create_rfq_is_a_draft_at_vendor_price(erp: ERPAdapter, spec: SeedSpec):
    p = spec.products[0]
    alt = p.suppliers[1]
    incoming = erp.get_stock_level(p.sku).incoming
    try:
        rfq = erp.create_rfq(alt.vendor_ref, p.sku, 40, spec.anchor_date + timedelta(days=5))
        assert rfq.name.startswith("RFQ") and rfq.state == "draft"
        assert rfq.vendor_ref == alt.vendor_ref
        assert rfq.lines[0].price_unit == pytest.approx(alt.price)
        assert erp.get_purchase_order(rfq.name) == rfq
        assert rfq.name not in [po.name for po in erp.list_purchase_orders()]  # not open
        assert erp.get_stock_level(p.sku).incoming == incoming
    finally:
        _cleanup_odoo(erp, "purchase.order", [("name", "=like", "RFQ%")], cancel="button_cancel")


def test_create_rfq_rejects_vendor_that_does_not_supply(erp: ERPAdapter, spec: SeedSpec):
    p = spec.products[0]
    other = next(v.ref for v in spec.vendors if v.ref not in {s.vendor_ref for s in p.suppliers})
    with pytest.raises(InvalidRequestError):
        erp.create_rfq(other, p.sku, 10, spec.anchor_date)


def test_no_tier3_operations_exist():
    forbidden = ("cancel", "delete", "unlink", "price", "remove")
    names = [n for n in dir(ERPAdapter) if not n.startswith("_")]
    assert not [n for n in names if any(f in n for f in forbidden)], names
