"""Deterministic seed spec: the single source of truth for both OdooAdapter and InMemoryAdapter.

Same SEED + ANCHOR_DATE -> byte-identical spec. All dates are relative to ANCHOR_DATE,
which plays the role of "today" for the simulator. All companies and people are fictional.
"""

from __future__ import annotations

import random
from datetime import date, timedelta

from pydantic import BaseModel, ConfigDict

SEED = 1
ANCHOR_DATE = date(2027, 1, 4)  # a Monday; see docs/decisions.md (D3)
WAREHOUSE_CODE = "WH"


class _Spec(BaseModel):
    model_config = ConfigDict(frozen=True)


class SupplierSpec(_Spec):
    vendor_ref: str
    price: float
    lead_time_days: int


class ProductSpec(_Spec):
    sku: str
    name: str
    unit_cost: float
    sale_price: float
    velocity: str  # "fast" | "slow"
    initial_stock: int
    suppliers: tuple[SupplierSpec, ...]  # preferred first


class PartnerSpec(_Spec):
    ref: str
    name: str
    email: str


class VendorSpec(PartnerSpec):
    base_lead_time_days: int


class LineSpec(_Spec):
    sku: str
    qty: int
    price_unit: float


class PurchaseOrderSpec(_Spec):
    name: str
    vendor_ref: str
    expected_date: date
    lines: tuple[LineSpec, ...]


class SalesOrderSpec(_Spec):
    name: str
    customer_ref: str
    commitment_date: date
    lines: tuple[LineSpec, ...]


class SeedSpec(_Spec):
    anchor_date: date
    warehouse_code: str
    products: tuple[ProductSpec, ...]
    vendors: tuple[VendorSpec, ...]
    customers: tuple[PartnerSpec, ...]
    purchase_orders: tuple[PurchaseOrderSpec, ...]
    sales_orders: tuple[SalesOrderSpec, ...]


# (name, unit cost EUR, velocity, preferred vendor, alternative vendor)
_PRODUCTS = [
    ("Stretch Wrap Film 500mm", 18.0, "fast", "V01", "V08"),
    ("Packing Tape 50mm (36 rolls)", 42.0, "fast", "V01", "V08"),
    ("Corrugated Box 600x400x400", 5.0, "fast", "V01", "V08"),
    ("Corrugated Box 400x300x200", 5.5, "fast", "V08", "V01"),
    ("Pallet Label Roll (1000)", 24.0, "fast", "V07", "V01"),
    ("Thermal Printer Ribbon", 16.0, "fast", "V07", "V02"),
    ("Nitrile Gloves (box of 100)", 9.0, "fast", "V04", "V02"),
    ("Safety Vest Hi-Vis", 7.5, "fast", "V04", "V02"),
    ("Cable Ties 300mm (1000)", 12.0, "fast", "V02", "V03"),
    ("Bubble Wrap Roll 1.2m", 31.0, "fast", "V08", "V01"),
    ("Euro Pallet EPAL 1200x800", 22.0, "fast", "V03", "V06"),
    ("Pallet Strapping Kit", 85.0, "fast", "V03", "V01"),
    ("Industrial Cleaner 10L", 38.0, "fast", "V02", "V04"),
    ("LED Shop Light 1500mm", 46.0, "slow", "V02", "V05"),
    ("Steel Shelving Unit 2000mm", 190.0, "slow", "V05", "V06"),
    ("Plastic Storage Bin 60L", 14.0, "fast", "V05", "V02"),
    ("Handheld Barcode Scanner", 240.0, "slow", "V07", "V02"),
    ("Label Printer 4-inch", 420.0, "slow", "V07", "V02"),
    ("Hand Pallet Truck 2.5t", 380.0, "slow", "V06", "V05"),
    ("Platform Trolley 300kg", 150.0, "slow", "V06", "V05"),
    ("Safety Boots S3 (pair)", 64.0, "fast", "V04", "V02"),
    ("Forklift Battery Charger", 800.0, "slow", "V06", "V05"),
    ("Dock Bumper Rubber", 72.0, "slow", "V05", "V06"),
    ("Warehouse Ladder 8-step", 210.0, "slow", "V05", "V06"),
    ("Fire Extinguisher 6kg", 55.0, "slow", "V04", "V02"),
    ("First Aid Kit DIN 13157", 28.0, "slow", "V04", "V02"),
    ("Mobile Workstation Cart", 560.0, "slow", "V05", "V06"),
    ("Corner Protectors (500)", 19.0, "fast", "V03", "V08"),
    ("Shrink Hood Film Roll", 120.0, "slow", "V03", "V08"),
    ("Weighing Scale 150kg", 330.0, "slow", "V06", "V07"),
]

# (name, base lead time days)
_VENDORS = [
    ("Nordpack Verpackungen GmbH", 5),
    ("Rheinland Industriebedarf AG", 7),
    ("Baltic Logistics Supplies Sp. z o.o.", 10),
    ("Alpen Sicherheitstechnik GmbH", 4),
    ("Westfalen Lagertechnik KG", 14),
    ("Danube Material Handling Kft.", 12),
    ("Hanse Scan Systems GmbH", 8),
    ("Lombardia Imballaggi S.r.l.", 21),
]

_CUSTOMERS = [
    "Elbe Handelshaus GmbH",
    "Main-Kinzig Distribution GmbH",
    "Bodensee Retail AG",
    "Spreewald Frischmarkt GmbH",
    "Isar Electronics Vertrieb GmbH",
    "Weser Bau- und Gartenmarkt KG",
    "Mosel Getraenke Logistik GmbH",
    "Harz Outdoor Ausruestung GmbH",
    "Ruhr Kfz-Teile Handel GmbH",
    "Altmark Moebel Direkt GmbH",
    "Neckar Pharma Grosshandel GmbH",
    "Ostsee Sport und Freizeit GmbH",
]

N_PURCHASE_ORDERS = 20
N_SALES_ORDERS = 30
HORIZON_DAYS = 28
STOCK_COVER_MIN = 0.4  # starting stock = demand over the horizon x uniform(min, max)
STOCK_COVER_MAX = 1.3


def _slug(name: str) -> str:
    return "".join(ch for ch in name.lower().split()[0] if ch.isalnum())


def build_seed(seed: int = SEED, anchor: date = ANCHOR_DATE) -> SeedSpec:
    rng = random.Random(seed)

    vendors = tuple(
        VendorSpec(
            ref=f"V{i:02d}",
            name=name,
            email=f"orders@{_slug(name)}.example",
            base_lead_time_days=lead,
        )
        for i, (name, lead) in enumerate(_VENDORS, start=1)
    )
    customers = tuple(
        PartnerSpec(ref=f"C{i:02d}", name=name, email=f"purchasing@{_slug(name)}.example")
        for i, name in enumerate(_CUSTOMERS, start=1)
    )

    vendor_by_ref = {v.ref: v for v in vendors}
    products = []
    for i, (name, cost, velocity, pref_ref, alt_ref) in enumerate(_PRODUCTS, start=1):
        preferred, alternative = vendor_by_ref[pref_ref], vendor_by_ref[alt_ref]
        suppliers = (
            SupplierSpec(
                vendor_ref=preferred.ref,
                price=cost,
                lead_time_days=preferred.base_lead_time_days,
            ),
            SupplierSpec(
                vendor_ref=alternative.ref,
                price=round(cost * rng.uniform(1.05, 1.20), 2),
                lead_time_days=max(2, alternative.base_lead_time_days + rng.randint(-2, 2)),
            ),
        )
        stock = 0  # set below, relative to each product's demand
        products.append(
            ProductSpec(
                sku=f"SKU-{i:03d}",
                name=name,
                unit_cost=cost,
                sale_price=round(cost * rng.uniform(1.25, 1.60), 2),
                velocity=velocity,
                initial_stock=stock,
                suppliers=suppliers,
            )
        )

    def _qty(p: ProductSpec) -> int:
        return rng.randint(20, 150) if p.velocity == "fast" else rng.randint(2, 12)

    preferred_by_vendor = {
        v.ref: [p for p in products if p.suppliers[0].vendor_ref == v.ref] for v in vendors
    }

    purchase_orders = []
    for i in range(1, N_PURCHASE_ORDERS + 1):
        vendor = vendors[(i - 1) % len(vendors)]
        pool = preferred_by_vendor[vendor.ref]
        chosen = rng.sample(pool, k=min(len(pool), rng.randint(1, 3)))
        chosen.sort(key=lambda p: p.sku)
        purchase_orders.append(
            PurchaseOrderSpec(
                name=f"PO{i:04d}",
                vendor_ref=vendor.ref,
                expected_date=anchor + timedelta(days=rng.randint(1, HORIZON_DAYS)),
                lines=tuple(
                    LineSpec(sku=p.sku, qty=_qty(p), price_unit=p.suppliers[0].price)
                    for p in chosen
                ),
            )
        )

    sales_orders = []
    for i in range(1, N_SALES_ORDERS + 1):
        chosen = rng.sample(products, k=rng.randint(1, 3))
        chosen.sort(key=lambda p: p.sku)
        sales_orders.append(
            SalesOrderSpec(
                name=f"SO{i:04d}",
                customer_ref=rng.choice(customers).ref,
                commitment_date=anchor + timedelta(days=rng.randint(2, HORIZON_DAYS)),
                lines=tuple(
                    LineSpec(sku=p.sku, qty=max(1, _qty(p) // 2), price_unit=p.sale_price)
                    for p in chosen
                ),
            )
        )

    # Starting stock relative to demand over the horizon, so some products run tight (and a
    # late receipt can leave orders short) while others have comfortable cover.
    demand: dict[str, int] = {}
    for so in sales_orders:
        for ln in so.lines:
            demand[ln.sku] = demand.get(ln.sku, 0) + ln.qty
    stocked = []
    for p in products:
        if p.sku in demand:
            stock = max(1, round(demand[p.sku] * rng.uniform(STOCK_COVER_MIN, STOCK_COVER_MAX)))
        else:
            stock = rng.randint(40, 200) if p.velocity == "fast" else rng.randint(3, 20)
        stocked.append(p.model_copy(update={"initial_stock": stock}))
    products = stocked

    return SeedSpec(
        anchor_date=anchor,
        warehouse_code=WAREHOUSE_CODE,
        products=tuple(products),
        vendors=vendors,
        customers=customers,
        purchase_orders=tuple(purchase_orders),
        sales_orders=tuple(sales_orders),
    )
