"""Contract tests: every ERPAdapter must behave the same on the freshly seeded state.

Each test runs once per adapter (memory, odoo). The odoo run is skipped when Odoo is down.
"""

from __future__ import annotations

from collections import Counter

import pytest

from erp.base import ERPAdapter, NotFoundError
from erp.seed_data import SeedSpec

# ---- master data ------------------------------------------------------------------------


def test_products_match_seed(adapter: ERPAdapter, spec: SeedSpec):
    products = adapter.list_products()
    assert [p.sku for p in products] == sorted(p.sku for p in spec.products)
    for got in products:
        want = next(p for p in spec.products if p.sku == got.sku)
        assert got.name == want.name
        assert got.unit_cost == pytest.approx(want.unit_cost)
        assert got.sale_price == pytest.approx(want.sale_price)
        assert [(s.vendor_ref, s.lead_time_days) for s in got.suppliers] == [
            (s.vendor_ref, s.lead_time_days) for s in want.suppliers
        ]
        assert [s.price for s in got.suppliers] == pytest.approx([s.price for s in want.suppliers])


def test_get_product(adapter: ERPAdapter, spec: SeedSpec):
    sku = spec.products[5].sku
    assert adapter.get_product(sku) == next(p for p in adapter.list_products() if p.sku == sku)


def test_vendors_and_customers_match_seed(adapter: ERPAdapter, spec: SeedSpec):
    assert [(v.ref, v.name, v.email) for v in adapter.list_vendors()] == [
        (v.ref, v.name, v.email) for v in spec.vendors
    ]
    assert [(c.ref, c.name, c.email) for c in adapter.list_customers()] == [
        (c.ref, c.name, c.email) for c in spec.customers
    ]
    assert adapter.get_vendor("V03").name == spec.vendors[2].name
    assert adapter.get_customer("C07").name == spec.customers[6].name


def test_vendor_is_not_a_customer(adapter: ERPAdapter, spec: SeedSpec):
    with pytest.raises(NotFoundError):
        adapter.get_customer(spec.vendors[0].ref)
    with pytest.raises(NotFoundError):
        adapter.get_vendor(spec.customers[0].ref)


@pytest.mark.parametrize(
    "method",
    [
        "get_product",
        "get_vendor",
        "get_customer",
        "get_purchase_order",
        "get_sales_order",
        "get_stock_level",
    ],
)
def test_unknown_key_raises_not_found(adapter: ERPAdapter, method: str):
    with pytest.raises(NotFoundError):
        getattr(adapter, method)("DOES-NOT-EXIST")


# ---- purchasing -------------------------------------------------------------------------


def test_purchase_orders_match_seed(adapter: ERPAdapter, spec: SeedSpec):
    pos = adapter.list_purchase_orders()
    assert [po.name for po in pos] == [po.name for po in spec.purchase_orders]
    for got, want in zip(pos, spec.purchase_orders, strict=True):
        assert got.vendor_ref == want.vendor_ref
        assert got.state == "purchase"
        assert got.expected_date == want.expected_date
        assert [(ln.sku, ln.qty, ln.qty_received) for ln in got.lines] == [
            (ln.sku, ln.qty, 0.0) for ln in want.lines
        ]
        assert [ln.price_unit for ln in got.lines] == pytest.approx(
            [ln.price_unit for ln in want.lines]
        )


def test_purchase_order_filters(adapter: ERPAdapter, spec: SeedSpec):
    by_vendor = adapter.list_purchase_orders(vendor_ref="V02")
    assert by_vendor and all(po.vendor_ref == "V02" for po in by_vendor)
    assert len(by_vendor) == sum(po.vendor_ref == "V02" for po in spec.purchase_orders)

    sku = spec.purchase_orders[0].lines[0].sku
    by_sku = adapter.list_purchase_orders(sku=sku)
    assert by_sku and all(any(ln.sku == sku for ln in po.lines) for po in by_sku)
    assert [po.name for po in by_sku] == [
        po.name for po in spec.purchase_orders if any(ln.sku == sku for ln in po.lines)
    ]
    assert adapter.list_purchase_orders(vendor_ref="NOPE") == []


def test_get_purchase_order(adapter: ERPAdapter, spec: SeedSpec):
    name = spec.purchase_orders[3].name
    assert adapter.get_purchase_order(name) == adapter.list_purchase_orders()[3]


def test_one_open_receipt_per_purchase_order(adapter: ERPAdapter, spec: SeedSpec):
    receipts = adapter.list_receipts()
    assert [r.purchase_order for r in receipts] == [po.name for po in spec.purchase_orders]
    assert [r.name for r in receipts] == [
        f"{spec.warehouse_code}/IN/{i:05d}" for i in range(1, len(spec.purchase_orders) + 1)
    ]
    for r, po in zip(receipts, spec.purchase_orders, strict=True):
        assert r.state == "assigned"
        assert r.scheduled_date == po.expected_date
        assert [(ln.sku, ln.qty) for ln in r.lines] == [(ln.sku, ln.qty) for ln in po.lines]

    one = adapter.list_receipts(purchase_order=spec.purchase_orders[7].name)
    assert len(one) == 1 and one[0].purchase_order == spec.purchase_orders[7].name


# ---- sales ------------------------------------------------------------------------------


def test_sales_orders_match_seed(adapter: ERPAdapter, spec: SeedSpec):
    sos = adapter.list_sales_orders()
    assert [so.name for so in sos] == [so.name for so in spec.sales_orders]
    for got, want in zip(sos, spec.sales_orders, strict=True):
        assert got.customer_ref == want.customer_ref
        assert got.state == "sale"
        assert got.commitment_date == want.commitment_date
        assert [(ln.sku, ln.qty, ln.qty_delivered) for ln in got.lines] == [
            (ln.sku, ln.qty, 0.0) for ln in want.lines
        ]
        assert [ln.price_unit for ln in got.lines] == pytest.approx(
            [ln.price_unit for ln in want.lines]
        )


def test_sales_order_filters(adapter: ERPAdapter, spec: SeedSpec):
    ref = spec.sales_orders[0].customer_ref
    by_customer = adapter.list_sales_orders(customer_ref=ref)
    assert [so.name for so in by_customer] == [
        so.name for so in spec.sales_orders if so.customer_ref == ref
    ]
    sku = spec.sales_orders[0].lines[0].sku
    assert [so.name for so in adapter.list_sales_orders(sku=sku)] == [
        so.name for so in spec.sales_orders if any(ln.sku == sku for ln in so.lines)
    ]
    assert adapter.get_sales_order(spec.sales_orders[2].name).name == spec.sales_orders[2].name


# ---- inventory --------------------------------------------------------------------------


def test_stock_levels_match_seed(adapter: ERPAdapter, spec: SeedSpec):
    incoming: Counter[str] = Counter()
    for po in spec.purchase_orders:
        for ln in po.lines:
            incoming[ln.sku] += ln.qty
    outgoing: Counter[str] = Counter()
    for so in spec.sales_orders:
        for ln in so.lines:
            outgoing[ln.sku] += ln.qty

    levels = adapter.list_stock_levels()
    assert [s.sku for s in levels] == sorted(p.sku for p in spec.products)
    for s in levels:
        p = next(p for p in spec.products if p.sku == s.sku)
        assert (s.on_hand, s.incoming, s.outgoing) == (
            p.initial_stock,
            incoming[s.sku],
            outgoing[s.sku],
        )
        assert s.forecast == p.initial_stock + incoming[s.sku] - outgoing[s.sku]
    assert adapter.get_stock_level(levels[0].sku) == levels[0]


# ---- cross-adapter --------------------------------------------------------------------


@pytest.mark.odoo
def test_odoo_and_memory_return_identical_records(odoo_adapter, memory_adapter):
    for method in [
        "list_products",
        "list_vendors",
        "list_customers",
        "list_purchase_orders",
        "list_receipts",
        "list_sales_orders",
        "list_stock_levels",
    ]:
        assert getattr(odoo_adapter, method)() == getattr(memory_adapter, method)(), method
