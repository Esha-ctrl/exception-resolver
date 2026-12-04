"""Write the deterministic seed spec into a fresh Odoo database.

Usage: python -m erp.seed_odoo   (or `make seed`)

Refuses to seed twice: for a clean state run `make reset`, which recreates the database.
"""

from __future__ import annotations

import sys
from datetime import date

from erp.odoo_client import OdooClient
from erp.seed_data import SeedSpec, build_seed


def _dt(d: date) -> str:
    # Noon UTC, so the calendar date is the same in any European timezone.
    return f"{d.isoformat()} 12:00:00"


def is_seeded(client: OdooClient, spec: SeedSpec) -> bool:
    sku = spec.products[0].sku
    return bool(client.call("product.product", "search_count", [("default_code", "=", sku)]))


def seed(client: OdooClient, spec: SeedSpec) -> None:
    # Currency: company in EUR (allowed because no accounting entries exist yet).
    eur = client.call(
        "res.currency", "search", [("name", "=", "EUR")], context={"active_test": False}
    )[0]
    client.call("res.currency", "write", [eur], {"active": True})
    company_id = client.call("res.company", "search", [], limit=1)[0]
    client.call("res.company", "write", [company_id], {"currency_id": eur})

    warehouse = client.search_read(
        "stock.warehouse", [("code", "=", spec.warehouse_code)], ["lot_stock_id"]
    )[0]
    stock_location_id = warehouse["lot_stock_id"][0]

    partner_ids: dict[str, int] = {}
    for v in spec.vendors:
        partner_ids[v.ref] = client.call(
            "res.partner",
            "create",
            {
                "name": v.name,
                "ref": v.ref,
                "email": v.email,
                "is_company": True,
                "supplier_rank": 1,
            },
        )
    for c in spec.customers:
        partner_ids[c.ref] = client.call(
            "res.partner",
            "create",
            {
                "name": c.name,
                "ref": c.ref,
                "email": c.email,
                "is_company": True,
                "customer_rank": 1,
            },
        )

    product_ids: dict[str, int] = {}
    for p in spec.products:
        tmpl_id = client.call(
            "product.template",
            "create",
            {
                "name": p.name,
                "default_code": p.sku,
                "type": "consu",
                "is_storable": True,
                "standard_price": p.unit_cost,
                "list_price": p.sale_price,
                "taxes_id": [(6, 0, [])],
                "supplier_taxes_id": [(6, 0, [])],
                "seller_ids": [
                    (
                        0,
                        0,
                        {
                            "partner_id": partner_ids[s.vendor_ref],
                            "price": s.price,
                            "delay": s.lead_time_days,
                            "sequence": seq,
                        },
                    )
                    for seq, s in enumerate(p.suppliers, start=1)
                ],
            },
        )
        product_ids[p.sku] = client.call(
            "product.product", "search", [("product_tmpl_id", "=", tmpl_id)]
        )[0]

    # Starting stock via an applied inventory count.
    quant_ids = [
        client.call(
            "stock.quant",
            "create",
            {
                "product_id": product_ids[p.sku],
                "location_id": stock_location_id,
                "inventory_quantity": p.initial_stock,
            },
            context={"inventory_mode": True},
        )
        for p in spec.products
    ]
    client.action("stock.quant", "action_apply_inventory", quant_ids)

    for po in spec.purchase_orders:
        po_id = client.call(
            "purchase.order",
            "create",
            {
                "name": po.name,
                "partner_id": partner_ids[po.vendor_ref],
                "date_planned": _dt(po.expected_date),
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": product_ids[ln.sku],
                            "product_qty": ln.qty,
                            "price_unit": ln.price_unit,
                            "date_planned": _dt(po.expected_date),
                            "taxes_id": [(6, 0, [])],
                        },
                    )
                    for ln in po.lines
                ],
            },
        )
        client.action("purchase.order", "button_confirm", [po_id])

    for so in spec.sales_orders:
        so_id = client.call(
            "sale.order",
            "create",
            {
                "name": so.name,
                "partner_id": partner_ids[so.customer_ref],
                "commitment_date": _dt(so.commitment_date),
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": product_ids[ln.sku],
                            "product_uom_qty": ln.qty,
                            "price_unit": ln.price_unit,
                            "tax_id": [(6, 0, [])],
                        },
                    )
                    for ln in so.lines
                ],
            },
        )
        client.action("sale.order", "action_confirm", [so_id])


def main() -> int:
    spec = build_seed()
    client = OdooClient()
    if is_seeded(client, spec):
        print("Odoo is already seeded. For a clean state run: make reset")
        return 0
    seed(client, spec)
    print(
        f"Seeded Odoo db {client.config.db!r}: {len(spec.products)} products, "
        f"{len(spec.vendors)} vendors, {len(spec.customers)} customers, "
        f"{len(spec.purchase_orders)} purchase orders, {len(spec.sales_orders)} sales orders "
        f"(anchor date {spec.anchor_date})."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
