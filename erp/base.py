"""The ERPAdapter interface. M1 covers reads; write methods arrive in M2."""

from __future__ import annotations

from abc import ABC, abstractmethod

from erp.models import (
    Customer,
    Product,
    PurchaseOrder,
    Receipt,
    SalesOrder,
    StockLevel,
    Vendor,
)


class NotFoundError(LookupError):
    """Raised when a record with the given business key does not exist."""


class ERPAdapter(ABC):
    """Read access to ERP records. All list methods return records sorted by business key."""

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
