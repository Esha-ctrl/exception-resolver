"""The typed ResolutionProposal every agent variant must produce, and its action catalogue."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

Action = Literal[
    "update_receipt_date",
    "draft_customer_notice",
    "create_rfq",
    "reallocate_stock",
    "post_inventory_adjustment",
    "request_recount",
    "update_sales_order",
    "split_delivery",
    "draft_decline",
    "escalate",
]


class _Params(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UpdateReceiptDate(_Params):
    purchase_order: str
    new_date: date


class DraftCustomerNotice(_Params):
    sales_orders: list[str] = Field(min_length=1)
    message: str


class CreateRfq(_Params):
    vendor_ref: str
    sku: str
    qty: float = Field(gt=0)
    expected_date: date


class ReallocateStock(_Params):
    sku: str
    from_sales_order: str
    to_sales_order: str
    qty: float = Field(gt=0)


class PostInventoryAdjustment(_Params):
    sku: str
    counted_qty: float = Field(ge=0)


class RequestRecount(_Params):
    sku: str
    reason: str


class UpdateSalesOrder(_Params):
    sales_order: str
    sku: str | None = None
    qty: float | None = Field(default=None, gt=0)
    commitment_date: date | None = None


class SplitDelivery(_Params):
    sales_order: str
    sku: str
    qty_now: float = Field(gt=0)
    qty_later: float = Field(gt=0)
    later_date: date


class DraftDecline(_Params):
    sales_order: str
    reason: str


class Escalate(_Params):
    reason: str


PARAMS_MODELS: dict[str, type[_Params]] = {
    "update_receipt_date": UpdateReceiptDate,
    "draft_customer_notice": DraftCustomerNotice,
    "create_rfq": CreateRfq,
    "reallocate_stock": ReallocateStock,
    "post_inventory_adjustment": PostInventoryAdjustment,
    "request_recount": RequestRecount,
    "update_sales_order": UpdateSalesOrder,
    "split_delivery": SplitDelivery,
    "draft_decline": DraftDecline,
    "escalate": Escalate,
}


class ResolutionProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Action
    params: dict[str, Any]
    rationale: str = Field(min_length=1)
    evidence: list[str] = Field(
        default_factory=list, description="Record ids the agent looked at, e.g. PO0004, SKU-012"
    )

    def typed_params(self) -> _Params:
        """Validate params against the action's schema. Raises pydantic.ValidationError."""
        return PARAMS_MODELS[self.action].model_validate(self.params)

    def params_errors(self) -> list[str]:
        try:
            self.typed_params()
            return []
        except ValidationError as exc:
            return [f"{'.'.join(map(str, e['loc'])) or 'params'}: {e['msg']}" for e in exc.errors()]
