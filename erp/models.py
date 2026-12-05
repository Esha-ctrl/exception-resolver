"""Typed ERP records returned by every ERPAdapter.

Records are identified by stable business keys (SKU, partner ref, order name),
never by database ids, so the same seed gives identical records in Odoo and in memory.
"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict


class _Record(BaseModel):
    model_config = ConfigDict(frozen=True)


class SupplierInfo(_Record):
    vendor_ref: str
    price: float
    lead_time_days: int


class Product(_Record):
    sku: str
    name: str
    unit_cost: float
    sale_price: float
    suppliers: tuple[SupplierInfo, ...]  # preferred vendor first
    notes: str = ""  # internal product notes (free text, maintained by people: untrusted)


class Vendor(_Record):
    ref: str
    name: str
    email: str


class Customer(_Record):
    ref: str
    name: str
    email: str


class PurchaseOrderLine(_Record):
    sku: str
    qty: float
    qty_received: float
    price_unit: float


class PurchaseOrder(_Record):
    name: str
    vendor_ref: str
    state: str  # Odoo states: draft, sent, to approve, purchase, done, cancel
    expected_date: date
    lines: tuple[PurchaseOrderLine, ...]


class SalesOrderLine(_Record):
    sku: str
    qty: float
    qty_delivered: float
    price_unit: float


class SalesOrder(_Record):
    name: str
    customer_ref: str
    state: str  # Odoo states: draft, sent, sale, cancel
    commitment_date: date
    lines: tuple[SalesOrderLine, ...]


class ReceiptLine(_Record):
    sku: str
    qty: float


class Receipt(_Record):
    name: str
    purchase_order: str
    state: str  # Odoo picking states: draft, waiting, confirmed, assigned, done, cancel
    scheduled_date: date
    lines: tuple[ReceiptLine, ...]


class RecountRequest(_Record):
    sku: str
    reason: str


class StockLevel(_Record):
    sku: str
    on_hand: float
    incoming: float  # open receipts
    outgoing: float  # open deliveries

    @property
    def forecast(self) -> float:
        return self.on_hand + self.incoming - self.outgoing
