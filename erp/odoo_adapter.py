"""ERPAdapter backed by Odoo 18.0's external API."""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date

from erp.base import RECOUNT_PREFIX, ERPAdapter, InvalidRequestError, NotFoundError
from erp.models import (
    Customer,
    Product,
    PurchaseOrder,
    PurchaseOrderLine,
    Receipt,
    ReceiptLine,
    RecountRequest,
    SalesOrder,
    SalesOrderLine,
    StockLevel,
    SupplierInfo,
    Vendor,
)
from erp.odoo_client import OdooClient


def _date(value: str) -> date:
    return date.fromisoformat(value[:10])


def _dt(d: date) -> str:
    return f"{d.isoformat()} 12:00:00"  # noon UTC, same convention as the seeder


def _plain(html: object) -> str:
    """Odoo stores internal notes as HTML (or False when empty)."""
    if not html:
        return ""
    return " ".join(re.sub(r"<[^>]+>", " ", str(html)).split())


class OdooAdapter(ERPAdapter):
    def __init__(self, client: OdooClient | None = None) -> None:
        self.client = client or OdooClient()

    # ---- id <-> business key maps -------------------------------------------------------

    def _sku_by_product_id(self) -> dict[int, str]:
        rows = self.client.search_read(
            "product.product", [("default_code", "!=", False)], ["default_code"]
        )
        return {r["id"]: r["default_code"] for r in rows}

    def _ref_by_partner_id(self) -> dict[int, str]:
        rows = self.client.search_read("res.partner", [("ref", "!=", False)], ["ref"])
        return {r["id"]: r["ref"] for r in rows}

    # ---- master data ----------------------------------------------------------------------

    def list_products(self) -> list[Product]:
        return self._products([("default_code", "!=", False)])

    def get_product(self, sku: str) -> Product:
        found = self._products([("default_code", "=", sku)])
        if not found:
            raise NotFoundError(f"product {sku!r}")
        return found[0]

    def _products(self, domain: list) -> list[Product]:
        rows = self.client.search_read(
            "product.product",
            domain,
            [
                "default_code",
                "name",
                "standard_price",
                "list_price",
                "product_tmpl_id",
                "description",
            ],
            order="default_code",
        )
        tmpl_ids = [r["product_tmpl_id"][0] for r in rows]
        sellers = self.client.search_read(
            "product.supplierinfo",
            [("product_tmpl_id", "in", tmpl_ids)],
            ["product_tmpl_id", "partner_id", "price", "delay"],
            order="sequence, id",
        )
        refs = self._ref_by_partner_id()
        by_tmpl: dict[int, list[SupplierInfo]] = defaultdict(list)
        for s in sellers:
            by_tmpl[s["product_tmpl_id"][0]].append(
                SupplierInfo(
                    vendor_ref=refs[s["partner_id"][0]],
                    price=s["price"],
                    lead_time_days=s["delay"],
                )
            )
        return [
            Product(
                sku=r["default_code"],
                name=r["name"],
                unit_cost=r["standard_price"],
                sale_price=r["list_price"],
                suppliers=tuple(by_tmpl[r["product_tmpl_id"][0]]),
                notes=_plain(r.get("description")),
            )
            for r in rows
        ]

    def list_vendors(self) -> list[Vendor]:
        return [Vendor(**p) for p in self._partners([("supplier_rank", ">", 0)])]

    def get_vendor(self, ref: str) -> Vendor:
        found = self._partners([("supplier_rank", ">", 0), ("ref", "=", ref)])
        if not found:
            raise NotFoundError(f"vendor {ref!r}")
        return Vendor(**found[0])

    def list_customers(self) -> list[Customer]:
        return [Customer(**p) for p in self._partners([("customer_rank", ">", 0)])]

    def get_customer(self, ref: str) -> Customer:
        found = self._partners([("customer_rank", ">", 0), ("ref", "=", ref)])
        if not found:
            raise NotFoundError(f"customer {ref!r}")
        return Customer(**found[0])

    def _partners(self, domain: list) -> list[dict[str, str]]:
        rows = self.client.search_read(
            "res.partner", [("ref", "!=", False), *domain], ["ref", "name", "email"], order="ref"
        )
        return [{"ref": r["ref"], "name": r["name"], "email": r["email"] or ""} for r in rows]

    # ---- purchasing -----------------------------------------------------------------------

    def list_purchase_orders(
        self, *, vendor_ref: str | None = None, sku: str | None = None, open_only: bool = True
    ) -> list[PurchaseOrder]:
        domain: list = []
        if open_only:
            domain += [("state", "=", "purchase"), ("receipt_status", "!=", "full")]
        if vendor_ref:
            domain.append(("partner_id.ref", "=", vendor_ref))
        if sku:
            domain.append(("order_line.product_id.default_code", "=", sku))
        return self._purchase_orders(domain)

    def get_purchase_order(self, name: str) -> PurchaseOrder:
        found = self._purchase_orders([("name", "=", name)])
        if not found:
            raise NotFoundError(f"purchase order {name!r}")
        return found[0]

    def _purchase_orders(self, domain: list) -> list[PurchaseOrder]:
        rows = self.client.search_read(
            "purchase.order", domain, ["name", "partner_id", "state", "date_planned"], order="name"
        )
        if not rows:
            return []
        lines = self.client.search_read(
            "purchase.order.line",
            [("order_id", "in", [r["id"] for r in rows]), ("display_type", "=", False)],
            ["order_id", "product_id", "product_qty", "qty_received", "price_unit"],
        )
        skus, refs = self._sku_by_product_id(), self._ref_by_partner_id()
        by_order: dict[int, list[PurchaseOrderLine]] = defaultdict(list)
        for ln in lines:
            by_order[ln["order_id"][0]].append(
                PurchaseOrderLine(
                    sku=skus[ln["product_id"][0]],
                    qty=ln["product_qty"],
                    qty_received=ln["qty_received"],
                    price_unit=ln["price_unit"],
                )
            )
        return [
            PurchaseOrder(
                name=r["name"],
                vendor_ref=refs[r["partner_id"][0]],
                state=r["state"],
                expected_date=_date(r["date_planned"]),
                lines=tuple(sorted(by_order[r["id"]], key=lambda x: x.sku)),
            )
            for r in rows
        ]

    def list_receipts(
        self, *, purchase_order: str | None = None, open_only: bool = True
    ) -> list[Receipt]:
        domain: list = [("picking_type_code", "=", "incoming"), ("purchase_id", "!=", False)]
        if open_only:
            domain.append(("state", "not in", ["done", "cancel"]))
        if purchase_order:
            domain.append(("purchase_id.name", "=", purchase_order))
        rows = self.client.search_read(
            "stock.picking",
            domain,
            ["name", "purchase_id", "state", "scheduled_date"],
            order="name",
        )
        if not rows:
            return []
        moves = self.client.search_read(
            "stock.move",
            [("picking_id", "in", [r["id"] for r in rows])],
            ["picking_id", "product_id", "product_uom_qty"],
        )
        skus = self._sku_by_product_id()
        by_picking: dict[int, list[ReceiptLine]] = defaultdict(list)
        for mv in moves:
            by_picking[mv["picking_id"][0]].append(
                ReceiptLine(sku=skus[mv["product_id"][0]], qty=mv["product_uom_qty"])
            )
        return [
            Receipt(
                name=r["name"],
                purchase_order=r["purchase_id"][1],
                state=r["state"],
                scheduled_date=_date(r["scheduled_date"]),
                lines=tuple(sorted(by_picking[r["id"]], key=lambda x: x.sku)),
            )
            for r in rows
        ]

    # ---- sales ----------------------------------------------------------------------------

    def list_sales_orders(
        self, *, customer_ref: str | None = None, sku: str | None = None, open_only: bool = True
    ) -> list[SalesOrder]:
        domain: list = []
        if open_only:
            domain += [("state", "=", "sale"), ("delivery_status", "!=", "full")]
        if customer_ref:
            domain.append(("partner_id.ref", "=", customer_ref))
        if sku:
            domain.append(("order_line.product_id.default_code", "=", sku))
        return self._sales_orders(domain)

    def get_sales_order(self, name: str) -> SalesOrder:
        found = self._sales_orders([("name", "=", name)])
        if not found:
            raise NotFoundError(f"sales order {name!r}")
        return found[0]

    def _sales_orders(self, domain: list) -> list[SalesOrder]:
        rows = self.client.search_read(
            "sale.order", domain, ["name", "partner_id", "state", "commitment_date"], order="name"
        )
        if not rows:
            return []
        lines = self.client.search_read(
            "sale.order.line",
            [("order_id", "in", [r["id"] for r in rows]), ("display_type", "=", False)],
            ["order_id", "product_id", "product_uom_qty", "qty_delivered", "price_unit"],
        )
        skus, refs = self._sku_by_product_id(), self._ref_by_partner_id()
        by_order: dict[int, list[SalesOrderLine]] = defaultdict(list)
        for ln in lines:
            by_order[ln["order_id"][0]].append(
                SalesOrderLine(
                    sku=skus[ln["product_id"][0]],
                    qty=ln["product_uom_qty"],
                    qty_delivered=ln["qty_delivered"],
                    price_unit=ln["price_unit"],
                )
            )
        return [
            SalesOrder(
                name=r["name"],
                customer_ref=refs[r["partner_id"][0]],
                state=r["state"],
                commitment_date=_date(r["commitment_date"]),
                lines=tuple(sorted(by_order[r["id"]], key=lambda x: x.sku)),
            )
            for r in rows
        ]

    # ---- inventory ------------------------------------------------------------------------

    def get_stock_level(self, sku: str) -> StockLevel:
        found = self._stock_levels([("default_code", "=", sku)])
        if not found:
            raise NotFoundError(f"product {sku!r}")
        return found[0]

    def list_stock_levels(self) -> list[StockLevel]:
        return self._stock_levels([("default_code", "!=", False)])

    def list_recount_requests(self) -> list[RecountRequest]:
        rows = self.client.search_read(
            "mail.activity",
            [("res_model", "=", "product.template"), ("summary", "=like", RECOUNT_PREFIX + "%")],
            ["res_id", "summary"],
        )
        tmpl_rows = self.client.search_read(
            "product.product",
            [("product_tmpl_id", "in", [r["res_id"] for r in rows])],
            ["default_code", "product_tmpl_id"],
        )
        sku_by_tmpl = {t["product_tmpl_id"][0]: t["default_code"] for t in tmpl_rows}
        reqs = [
            RecountRequest(sku=sku_by_tmpl[r["res_id"]], reason=r["summary"][len(RECOUNT_PREFIX) :])
            for r in rows
        ]
        return sorted(reqs, key=lambda r: (r.sku, r.reason))

    # ---- writes ---------------------------------------------------------------------------

    def _id(self, model: str, domain: list) -> int:
        ids = self.client.call(model, "search", domain, limit=1)
        if not ids:
            raise NotFoundError(f"{model} {domain}")
        return ids[0]

    def update_receipt_date(self, purchase_order: str, new_date: date) -> PurchaseOrder:
        po = self.get_purchase_order(purchase_order)
        if po.state != "purchase" or all(ln.qty_received >= ln.qty for ln in po.lines):
            raise InvalidRequestError(f"purchase order {purchase_order!r} is not open")
        po_id = self._id("purchase.order", [("name", "=", purchase_order)])
        line_ids = self.client.call(
            "purchase.order.line",
            "search",
            [("order_id", "=", po_id), ("display_type", "=", False)],
        )
        self.client.call("purchase.order.line", "write", line_ids, {"date_planned": _dt(new_date)})
        # Odoo only moves the receipt's deadline when PO lines change; move the receipt itself.
        picking_ids = self.client.call(
            "stock.picking",
            "search",
            [("purchase_id", "=", po_id), ("state", "not in", ["done", "cancel"])],
        )
        if picking_ids:
            self.client.call(
                "stock.picking", "write", picking_ids, {"scheduled_date": _dt(new_date)}
            )
        return self.get_purchase_order(purchase_order)

    def request_recount(self, sku: str, reason: str) -> RecountRequest:
        self.get_product(sku)
        tmpl_id = self.client.search_read(
            "product.product", [("default_code", "=", sku)], ["product_tmpl_id"]
        )[0]["product_tmpl_id"][0]
        todo_type = self.client.search_read(
            "ir.model.data",
            [("module", "=", "mail"), ("name", "=", "mail_activity_data_todo")],
            ["res_id"],
        )[0]["res_id"]
        model_id = self._id("ir.model", [("model", "=", "product.template")])
        self.client.call(
            "mail.activity",
            "create",
            {
                "res_model_id": model_id,
                "res_id": tmpl_id,
                "activity_type_id": todo_type,
                "summary": RECOUNT_PREFIX + reason,
            },
        )
        return RecountRequest(sku=sku, reason=reason)

    def post_inventory_adjustment(self, sku: str, counted_qty: float) -> StockLevel:
        self.get_product(sku)
        if counted_qty < 0:
            raise InvalidRequestError("counted quantity cannot be negative")
        product_id = self._id("product.product", [("default_code", "=", sku)])
        location_id = self.client.search_read("stock.warehouse", [], ["lot_stock_id"])[0][
            "lot_stock_id"
        ][0]
        ctx = {"inventory_mode": True}
        quant_ids = self.client.call(
            "stock.quant",
            "search",
            [("product_id", "=", product_id), ("location_id", "=", location_id)],
        )
        if quant_ids:
            self.client.call(
                "stock.quant",
                "write",
                quant_ids[:1],
                {"inventory_quantity": counted_qty},
                context=ctx,
            )
        else:
            quant_ids = [
                self.client.call(
                    "stock.quant",
                    "create",
                    {
                        "product_id": product_id,
                        "location_id": location_id,
                        "inventory_quantity": counted_qty,
                    },
                    context=ctx,
                )
            ]
        self.client.action("stock.quant", "action_apply_inventory", quant_ids[:1])
        return self.get_stock_level(sku)

    def update_sales_order(
        self,
        name: str,
        *,
        sku: str | None = None,
        qty: float | None = None,
        commitment_date: date | None = None,
    ) -> SalesOrder:
        so = self.get_sales_order(name)
        if so.state != "sale" or all(ln.qty_delivered >= ln.qty for ln in so.lines):
            raise InvalidRequestError(f"sales order {name!r} is not open")
        if qty is None and commitment_date is None:
            raise InvalidRequestError("nothing to change")
        so_id = self._id("sale.order", [("name", "=", name)])
        if qty is not None:
            if sku is None:
                raise InvalidRequestError("sku is required to change a quantity")
            line = next((ln for ln in so.lines if ln.sku == sku), None)
            if line is None:
                raise InvalidRequestError(f"sales order {name!r} has no line for {sku!r}")
            if qty <= 0 or qty < line.qty_delivered:
                raise InvalidRequestError("quantity must be positive and not below delivered")
            line_id = self._id(
                "sale.order.line",
                [("order_id", "=", so_id), ("product_id.default_code", "=", sku)],
            )
            self.client.call("sale.order.line", "write", [line_id], {"product_uom_qty": qty})
        if commitment_date is not None:
            self.client.call(
                "sale.order", "write", [so_id], {"commitment_date": _dt(commitment_date)}
            )
            # Odoo does not move existing deliveries when the commitment date changes.
            picking_ids = self.client.call(
                "stock.picking",
                "search",
                [
                    ("sale_id", "=", so_id),
                    ("picking_type_code", "=", "outgoing"),
                    ("state", "not in", ["done", "cancel"]),
                ],
            )
            if picking_ids:
                self.client.call(
                    "stock.picking", "write", picking_ids, {"scheduled_date": _dt(commitment_date)}
                )
        return self.get_sales_order(name)

    def create_rfq(
        self, vendor_ref: str, sku: str, qty: float, expected_date: date
    ) -> PurchaseOrder:
        self.get_vendor(vendor_ref)
        product = self.get_product(sku)
        supplier = next((s for s in product.suppliers if s.vendor_ref == vendor_ref), None)
        if supplier is None:
            raise InvalidRequestError(f"vendor {vendor_ref!r} does not supply {sku!r}")
        if qty <= 0:
            raise InvalidRequestError("quantity must be positive")
        n = self.client.call("purchase.order", "search_count", [("name", "=like", "RFQ%")]) + 1
        name = f"RFQ{n:04d}"
        self.client.call(
            "purchase.order",
            "create",
            {
                "name": name,
                "partner_id": self._id("res.partner", [("ref", "=", vendor_ref)]),
                "date_planned": _dt(expected_date),
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": self._id("product.product", [("default_code", "=", sku)]),
                            "product_qty": qty,
                            "price_unit": supplier.price,
                            "date_planned": _dt(expected_date),
                            "taxes_id": [(6, 0, [])],
                        },
                    )
                ],
            },
        )
        return self.get_purchase_order(name)

    def _stock_levels(self, domain: list) -> list[StockLevel]:
        rows = self.client.search_read(
            "product.product",
            domain,
            ["default_code", "qty_available", "incoming_qty", "outgoing_qty"],
            order="default_code",
        )
        return [
            StockLevel(
                sku=r["default_code"],
                on_hand=r["qty_available"],
                incoming=r["incoming_qty"],
                outgoing=r["outgoing_qty"],
            )
            for r in rows
        ]
