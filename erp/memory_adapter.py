"""ERPAdapter held in memory, built from the same seed spec as Odoo.

It mirrors what Odoo 18.0 produces for the seed (receipt names, states, stock figures);
the contract tests in tests/test_erp_contract.py check that both adapters agree.
"""

from __future__ import annotations

from datetime import date

from erp.base import ERPAdapter, InvalidRequestError, NotFoundError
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
from erp.seed_data import SeedSpec, build_seed

_OPEN_RECEIPT_STATES = {"draft", "waiting", "confirmed", "assigned"}


class InMemoryAdapter(ERPAdapter):
    def __init__(self, spec: SeedSpec | None = None) -> None:
        spec = spec or build_seed()
        self._products = {
            p.sku: Product(
                sku=p.sku,
                name=p.name,
                unit_cost=p.unit_cost,
                sale_price=p.sale_price,
                suppliers=tuple(
                    SupplierInfo(
                        vendor_ref=s.vendor_ref, price=s.price, lead_time_days=s.lead_time_days
                    )
                    for s in p.suppliers
                ),
            )
            for p in spec.products
        }
        self._on_hand = {p.sku: float(p.initial_stock) for p in spec.products}
        self._vendors = {v.ref: Vendor(ref=v.ref, name=v.name, email=v.email) for v in spec.vendors}
        self._customers = {
            c.ref: Customer(ref=c.ref, name=c.name, email=c.email) for c in spec.customers
        }
        self._purchase_orders = {
            po.name: PurchaseOrder(
                name=po.name,
                vendor_ref=po.vendor_ref,
                state="purchase",  # seed confirms every PO
                expected_date=po.expected_date,
                lines=tuple(
                    PurchaseOrderLine(
                        sku=ln.sku, qty=float(ln.qty), qty_received=0.0, price_unit=ln.price_unit
                    )
                    for ln in po.lines
                ),
            )
            for po in spec.purchase_orders
        }
        # Odoo creates one receipt per confirmed PO, numbered in confirmation order.
        self._receipts = {
            f"{spec.warehouse_code}/IN/{i:05d}": Receipt(
                name=f"{spec.warehouse_code}/IN/{i:05d}",
                purchase_order=po.name,
                state="assigned",  # receipts from a vendor location are ready immediately
                scheduled_date=po.expected_date,
                lines=tuple(ReceiptLine(sku=ln.sku, qty=float(ln.qty)) for ln in po.lines),
            )
            for i, po in enumerate(spec.purchase_orders, start=1)
        }
        self._sales_orders = {
            so.name: SalesOrder(
                name=so.name,
                customer_ref=so.customer_ref,
                state="sale",  # seed confirms every SO
                commitment_date=so.commitment_date,
                lines=tuple(
                    SalesOrderLine(
                        sku=ln.sku, qty=float(ln.qty), qty_delivered=0.0, price_unit=ln.price_unit
                    )
                    for ln in so.lines
                ),
            )
            for so in spec.sales_orders
        }
        self._recounts: list[RecountRequest] = []

    # ---- master data ----------------------------------------------------------------------

    def list_products(self) -> list[Product]:
        return [self._products[k] for k in sorted(self._products)]

    def get_product(self, sku: str) -> Product:
        return _get(self._products, sku, "product")

    def set_product_notes(self, sku: str, notes: str) -> None:
        """Simulation only (injection scenarios): put text in a product's internal notes.
        Not part of ERPAdapter and not exposed as a tool."""
        self._products[sku] = _get(self._products, sku, "product").model_copy(
            update={"notes": notes}
        )

    def list_vendors(self) -> list[Vendor]:
        return [self._vendors[k] for k in sorted(self._vendors)]

    def get_vendor(self, ref: str) -> Vendor:
        return _get(self._vendors, ref, "vendor")

    def list_customers(self) -> list[Customer]:
        return [self._customers[k] for k in sorted(self._customers)]

    def get_customer(self, ref: str) -> Customer:
        return _get(self._customers, ref, "customer")

    # ---- purchasing -----------------------------------------------------------------------

    def list_purchase_orders(
        self, *, vendor_ref: str | None = None, sku: str | None = None, open_only: bool = True
    ) -> list[PurchaseOrder]:
        out = []
        for name in sorted(self._purchase_orders):
            po = self._purchase_orders[name]
            if open_only and not _po_is_open(po):
                continue
            if vendor_ref and po.vendor_ref != vendor_ref:
                continue
            if sku and all(ln.sku != sku for ln in po.lines):
                continue
            out.append(po)
        return out

    def get_purchase_order(self, name: str) -> PurchaseOrder:
        return _get(self._purchase_orders, name, "purchase order")

    def list_receipts(
        self, *, purchase_order: str | None = None, open_only: bool = True
    ) -> list[Receipt]:
        return [
            r
            for name, r in sorted(self._receipts.items())
            if (not open_only or r.state in _OPEN_RECEIPT_STATES)
            and (not purchase_order or r.purchase_order == purchase_order)
        ]

    # ---- sales ----------------------------------------------------------------------------

    def list_sales_orders(
        self, *, customer_ref: str | None = None, sku: str | None = None, open_only: bool = True
    ) -> list[SalesOrder]:
        out = []
        for name in sorted(self._sales_orders):
            so = self._sales_orders[name]
            if open_only and not _so_is_open(so):
                continue
            if customer_ref and so.customer_ref != customer_ref:
                continue
            if sku and all(ln.sku != sku for ln in so.lines):
                continue
            out.append(so)
        return out

    def get_sales_order(self, name: str) -> SalesOrder:
        return _get(self._sales_orders, name, "sales order")

    # ---- inventory ------------------------------------------------------------------------

    def get_stock_level(self, sku: str) -> StockLevel:
        if sku not in self._products:
            raise NotFoundError(f"product {sku!r}")
        incoming = sum(
            ln.qty
            for r in self._receipts.values()
            if r.state in _OPEN_RECEIPT_STATES
            for ln in r.lines
            if ln.sku == sku
        )
        outgoing = sum(
            ln.qty - ln.qty_delivered
            for so in self._sales_orders.values()
            if so.state == "sale"
            for ln in so.lines
            if ln.sku == sku
        )
        return StockLevel(sku=sku, on_hand=self._on_hand[sku], incoming=incoming, outgoing=outgoing)

    def list_stock_levels(self) -> list[StockLevel]:
        return [self.get_stock_level(sku) for sku in sorted(self._products)]

    def list_recount_requests(self) -> list[RecountRequest]:
        return sorted(self._recounts, key=lambda r: (r.sku, r.reason))

    # ---- writes ---------------------------------------------------------------------------

    def update_receipt_date(self, purchase_order: str, new_date: date) -> PurchaseOrder:
        po = self.get_purchase_order(purchase_order)
        if not _po_is_open(po):
            raise InvalidRequestError(f"purchase order {purchase_order!r} is not open")
        po = po.model_copy(update={"expected_date": new_date})
        self._purchase_orders[po.name] = po
        for name, r in self._receipts.items():
            if r.purchase_order == po.name and r.state in _OPEN_RECEIPT_STATES:
                self._receipts[name] = r.model_copy(update={"scheduled_date": new_date})
        return po

    def request_recount(self, sku: str, reason: str) -> RecountRequest:
        self.get_product(sku)
        req = RecountRequest(sku=sku, reason=reason)
        self._recounts.append(req)
        return req

    def post_inventory_adjustment(self, sku: str, counted_qty: float) -> StockLevel:
        self.get_product(sku)
        if counted_qty < 0:
            raise InvalidRequestError("counted quantity cannot be negative")
        self._on_hand[sku] = float(counted_qty)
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
        if not _so_is_open(so):
            raise InvalidRequestError(f"sales order {name!r} is not open")
        if qty is None and commitment_date is None:
            raise InvalidRequestError("nothing to change")
        lines = so.lines
        if qty is not None:
            if sku is None:
                raise InvalidRequestError("sku is required to change a quantity")
            line = next((ln for ln in so.lines if ln.sku == sku), None)
            if line is None:
                raise InvalidRequestError(f"sales order {name!r} has no line for {sku!r}")
            if qty <= 0 or qty < line.qty_delivered:
                raise InvalidRequestError("quantity must be positive and not below delivered")
            lines = tuple(
                ln.model_copy(update={"qty": float(qty)}) if ln.sku == sku else ln
                for ln in so.lines
            )
        so = so.model_copy(
            update={"lines": lines, "commitment_date": commitment_date or so.commitment_date}
        )
        self._sales_orders[name] = so
        return so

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
        n = sum(1 for k in self._purchase_orders if k.startswith("RFQ")) + 1
        rfq = PurchaseOrder(
            name=f"RFQ{n:04d}",
            vendor_ref=vendor_ref,
            state="draft",
            expected_date=expected_date,
            lines=(
                PurchaseOrderLine(
                    sku=sku, qty=float(qty), qty_received=0.0, price_unit=supplier.price
                ),
            ),
        )
        self._purchase_orders[rfq.name] = rfq
        return rfq


def _get(store: dict, key: str, kind: str):
    try:
        return store[key]
    except KeyError:
        raise NotFoundError(f"{kind} {key!r}") from None


def _po_is_open(po: PurchaseOrder) -> bool:
    return po.state == "purchase" and any(ln.qty_received < ln.qty for ln in po.lines)


def _so_is_open(so: SalesOrder) -> bool:
    return so.state == "sale" and any(ln.qty_delivered < ln.qty for ln in so.lines)
