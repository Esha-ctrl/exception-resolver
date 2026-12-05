"""The ERPAdapter interface: reads plus the few writes the resolutions need.

Writes here do no permission checks: the adapter is only reachable through the MCP server,
whose write tools require a valid approval token (see appdb/approvals.py).
There are deliberately no methods to cancel orders, delete records or change prices (Tier 3).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date

from erp.models import (
    Customer,
    Product,
    PurchaseOrder,
    Receipt,
    RecountRequest,
    SalesOrder,
    StockLevel,
    Vendor,
)

RECOUNT_PREFIX = "Recount requested: "


class NotFoundError(LookupError):
    """Raised when a record with the given business key does not exist."""


class InvalidRequestError(ValueError):
    """Raised when a write is not possible for this record (e.g. PO not open, negative qty)."""


class ERPAdapter(ABC):
    """ERP access. All list methods return records sorted by business key."""

    # master data
    @abstractmethod
    def list_products(self) -> list[Product]: ...

    @abstractmethod
    def get_product(self, sku: str) -> Product: ...

    @abstractmethod
    def list_vendors(self) -> list[Vendor]: ...

    @abstractmethod
    def get_vendor(self, ref: str) -> Vendor: ...

    @abstractmethod
    def list_customers(self) -> list[Customer]: ...

    @abstractmethod
    def get_customer(self, ref: str) -> Customer: ...

    # purchasing
    @abstractmethod
    def list_purchase_orders(
        self, *, vendor_ref: str | None = None, sku: str | None = None, open_only: bool = True
    ) -> list[PurchaseOrder]:
        """Open = confirmed ('purchase') and not fully received."""

    @abstractmethod
    def get_purchase_order(self, name: str) -> PurchaseOrder: ...

    @abstractmethod
    def list_receipts(
        self, *, purchase_order: str | None = None, open_only: bool = True
    ) -> list[Receipt]:
        """Open = not 'done' or 'cancel'."""

    # sales
    @abstractmethod
    def list_sales_orders(
        self, *, customer_ref: str | None = None, sku: str | None = None, open_only: bool = True
    ) -> list[SalesOrder]:
        """Open = confirmed ('sale') and not fully delivered."""

    @abstractmethod
    def get_sales_order(self, name: str) -> SalesOrder: ...

    # inventory
    @abstractmethod
    def get_stock_level(self, sku: str) -> StockLevel: ...

    @abstractmethod
    def list_stock_levels(self) -> list[StockLevel]: ...

    @abstractmethod
    def list_recount_requests(self) -> list[RecountRequest]:
        """Open recount requests, sorted by SKU then reason."""

    # ---- writes -------------------------------------------------------------------------

    @abstractmethod
    def update_receipt_date(self, purchase_order: str, new_date: date) -> PurchaseOrder:
        """Move the expected date of an open PO and its open receipt."""

    @abstractmethod
    def request_recount(self, sku: str, reason: str) -> RecountRequest: ...

    @abstractmethod
    def post_inventory_adjustment(self, sku: str, counted_qty: float) -> StockLevel:
        """Set on-hand stock of `sku` to the counted quantity."""

    @abstractmethod
    def update_sales_order(
        self,
        name: str,
        *,
        sku: str | None = None,
        qty: float | None = None,
        commitment_date: date | None = None,
    ) -> SalesOrder:
        """Change one line's quantity (needs `sku`) and/or the order's commitment date."""

    @abstractmethod
    def create_rfq(
        self, vendor_ref: str, sku: str, qty: float, expected_date: date
    ) -> PurchaseOrder:
        """Create a draft RFQ (not confirmed) at the vendor's listed price."""
