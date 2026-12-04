"""ERPAdapter backed by Odoo 18.0's external API."""

from __future__ import annotations

from collections import defaultdict
from datetime import date

from erp.base import ERPAdapter, NotFoundError
from erp.models import (
    Customer,
    Product,
    PurchaseOrder,
    PurchaseOrderLine,
    Receipt,
    ReceiptLine,
    SalesOrder,
    SalesOrderLine,
    StockLevel,
    SupplierInfo,
    Vendor,
)
from erp.odoo_client import OdooClient


def _date(value: str) -> date:
    return date.fromisoformat(value[:10])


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
            ["default_code", "name", "standard_price", "list_price", "product_tmpl_id"],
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
