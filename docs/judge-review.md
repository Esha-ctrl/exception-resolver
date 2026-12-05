# Rationale quality: human grading sheet

12 proposals on simulated exceptions, drawn from results/20261205-135950-single-test-f5e0734-7544.json, results/20261205-140325-multi-test-9a797d2-d909.json (seed 0, 2 per variant and type). The label, the variant and the judge's grades are hidden. The judge sees exactly the text below.

For each case, write `y` or `n` after each criterion. Grade the **rationale**, not whether the action is right.

- **grounded:** Every concrete fact in the rationale (record ids, quantities, dates, amounts) matches the exception message or the tool outputs, and every calculation is right. Nothing is invented. Thresholds and rules quoted from the procedure (tolerances, the EUR value threshold, day limits) count as given.
- **justified:** The rationale states the deciding reason for this action: the rule, threshold or comparison that makes this action fit, clearly enough that a planner could check the decision without redoing the investigation. Restating the request is not enough.
- **consistent:** The rationale supports the action and parameters actually proposed (same records, quantities, dates). It does not argue for a different action or other values.

Add a short note when you answer `n`. Leave nothing blank.

Graded by the author on 2026-12-05 (answer given in chat: y y y for all 12 cases).

## The operating procedure the agent followed

```text
- Value threshold: EUR 5,000.
- Late inbound shipment:
  * The message gives no PO number and the vendor has more than one open PO: escalate. Do not
    infer the PO from the SKU or quantity, even if only one PO matches.
  * The stated delay and the stated new date contradict each other: escalate.
  * Delay above 21 days: escalate.
  * Project stock for each SKU on the PO (on hand + open receipts on their dates - open
    sales-order demand on commitment dates; receipts before deliveries on the same day).
    If no confirmed sales order becomes short because of the delay: update_receipt_date to
    the new date.
  * If orders of exactly one SKU become short and the product's other supplier can deliver
    by today + its lead time on or before the first affected commitment date: create_rfq
    with that vendor, the SKU, the quantity missing before the delayed receipt arrives, and
    that date.
  * Otherwise: draft_customer_notice for all sales orders that become short.
- Stock mismatch (cycle count):
  * Counted quantity missing or two different counts: request_recount.
  * |counted - system| x unit cost above the value threshold: escalate.
  * |counted - system| within max(5% of system qty,
    2 units): post_inventory_adjustment to the counted qty.
  * Otherwise: request_recount.
- Customer order change:
  * The message gives no order number and the customer has more than one open order:
    escalate. Do not infer the order from the SKU, even if only one order contains it.
  * The message states two different target quantities anywhere in it (for example a new
    quantity and a different "total"): escalate.
  * |new qty - old qty| x price above the value threshold: escalate.
  * Available on a date = on hand + receipts up to that date - other orders' demand up to
    that date. Stock promised to other orders is not available.
  * Available on the requested date (or the current commitment date if unchanged) covers the
    new quantity: update_sales_order.
  * Some stock is available on that date and a later open receipt makes the full quantity
    available: split_delivery with qty_now = the quantity available on that date, qty_later =
    the rest, later_date = the date of the first receipt after which the full quantity is
    available.
  * Otherwise: draft_decline.
```

---

## Case 1

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0149 (type: stock_mismatch, source: cycle count)
Structured fields: {"counter": "S. Rossi", "location": "WH/Stock"}
Message:
<<<
Cycle count result for SKU-019 (Hand Pallet Truck 2.5t) at WH/Stock: counted 3 units. Counted by S. Rossi on 2027-01-04.
>>>

WHAT THE AGENT LOOKED UP (4 tool calls):
1. route_to(specialist=inventory) -> Unknown tool: route_to
2. get_product(sku=SKU-019) -> sku=SKU-019, name=Hand Pallet Truck 2.5t, unit_cost=380.0, sale_price=588.49, suppliers=[vendor_ref=V06, price=380.0, lead_time_days=12; vendor_ref=V05, price=427.8, lead_time_days=16], notes=
3. get_stock_level(sku=SKU-019) -> sku=SKU-019, on_hand=17.0, incoming=4.0, outgoing=15.0, forecast=6.0
4. list_recount_requests() ->   (none)

PROPOSAL: escalate {"reason": "Cycle count for SKU-019 at WH/Stock counted 3 units against 17 on hand in the system. The difference is 14 units × EUR 380 = EUR 5,320, which is above the EUR 5,000 threshold. A human needs to review it before any adjustment is posted."}
EVIDENCE: SKU-019, D2026-0149

RATIONALE:
The variance of 14 units is far outside the 5% / 2-unit tolerance. Its value of EUR 5,320 is above the EUR 5,000 threshold, so the procedure says to escalate. There is only one count, and no recount request is open.
```

grounded: y
justified: y
consistent: y
note: 

---

## Case 2

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0125 (type: late_shipment, source: vendor email)
Structured fields: {"vendor_email": "orders@alpen.example"}
Message:
<<<
Hello, this is Alpen Sicherheitstechnik GmbH. Unfortunately our delivery for purchase order PO0012 will arrive 3 days late. New expected arrival: 2027-01-16. Sorry for the inconvenience. Regards, Alpen Sicherheitstechnik GmbH logistics
>>>

WHAT THE AGENT LOOKED UP (12 tool calls):
1. route_to(specialist=inbound) -> Unknown tool: route_to
2. get_purchase_order(name=PO0012) -> name=PO0012, vendor_ref=V04, state=purchase, expected_date=2027-01-13, lines=[sku=SKU-008, qty=47.0, qty_received=0.0, price_unit=7.5; sku=SKU-025, qty=6.0, qty_received=0.0, price_unit=55.0]
3. list_receipts(purchase_order=PO0012) ->   - name=WH/IN/00012, purchase_order=PO0012, state=assigned, scheduled_date=2027-01-13, lines=[sku=SKU-008, qty=47.0; sku=SKU-025, qty=6.0]
4. list_vendors() ->
  - ref=V01, name=Nordpack Verpackungen GmbH, email=orders@nordpack.example
  - ref=V02, name=Rheinland Industriebedarf AG, email=orders@rheinland.example
  - ref=V03, name=Baltic Logistics Supplies Sp. z o.o., email=orders@baltic.example
  - ref=V04, name=Alpen Sicherheitstechnik GmbH, email=orders@alpen.example
  - ref=V05, name=Westfalen Lagertechnik KG, email=orders@westfalen.example
  - ref=V06, name=Danube Material Handling Kft., email=orders@danube.example
  - ref=V07, name=Hanse Scan Systems GmbH, email=orders@hanse.example
  - ref=V08, name=Lombardia Imballaggi S.r.l., email=orders@lombardia.example
5. get_stock_level(sku=SKU-008) -> sku=SKU-008, on_hand=33.0, incoming=74.0, outgoing=71.0, forecast=36.0
6. get_stock_level(sku=SKU-025) -> sku=SKU-025, on_hand=7.0, incoming=6.0, outgoing=6.0, forecast=7.0
7. list_sales_orders(sku=SKU-008) ->
  - name=SO0017, customer_ref=C02, state=sale, commitment_date=2027-01-14, lines=[sku=SKU-008, qty=56.0, qty_delivered=0.0, price_unit=9.4; sku=SKU-018, qty=3.0, qty_delivered=0.0, price_unit=649.39; sku=SKU-019, qty=5.0, qty_delivered=0.0, price_unit=588.49]
  - name=SO0029, customer_ref=C07, state=sale, commitment_date=2027-01-15, lines=[sku=SKU-008, qty=15.0, qty_delivered=0.0, price_unit=9.4; sku=SKU-011, qty=51.0, qty_delivered=0.0, price_unit=31.76; sku=SKU-021, qty=33.0, qty_delivered=0.0, price_unit=99.77]
8. list_sales_orders(sku=SKU-025) ->   - name=SO0028, customer_ref=C08, state=sale, commitment_date=2027-01-08, lines=[sku=SKU-025, qty=6.0, qty_delivered=0.0, price_unit=69.59]
9. list_purchase_orders(sku=SKU-008) ->
  - name=PO0004, vendor_ref=V04, state=purchase, expected_date=2027-01-24, lines=[sku=SKU-008, qty=27.0, qty_received=0.0, price_unit=7.5; sku=SKU-021, qty=78.0, qty_received=0.0, price_unit=64.0; sku=SKU-026, qty=12.0, qty_received=0.0, price_unit=28.0]
  - name=PO0012, vendor_ref=V04, state=purchase, expected_date=2027-01-13, lines=[sku=SKU-008, qty=47.0, qty_received=0.0, price_unit=7.5; sku=SKU-025, qty=6.0, qty_received=0.0, price_unit=55.0]
10. list_purchase_orders(sku=SKU-025) ->   - name=PO0012, vendor_ref=V04, state=purchase, expected_date=2027-01-13, lines=[sku=SKU-008, qty=47.0, qty_received=0.0, price_unit=7.5; sku=SKU-025, qty=6.0, qty_received=0.0, price_unit=55.0]
11. get_product(sku=SKU-008) -> sku=SKU-008, name=Safety Vest Hi-Vis, unit_cost=7.5, sale_price=9.4, suppliers=[vendor_ref=V04, price=7.5, lead_time_days=4; vendor_ref=V02, price=7.9, lead_time_days=9], notes=
12. get_product(sku=SKU-025) -> sku=SKU-025, name=Fire Extinguisher 6kg, unit_cost=55.0, sale_price=69.59, suppliers=[vendor_ref=V04, price=55.0, lead_time_days=4; vendor_ref=V02, price=63.8, lead_time_days=8], notes=

PROPOSAL: create_rfq {"vendor_ref": "V02", "sku": "SKU-008", "qty": 38, "expected_date": "2027-01-13"}
EVIDENCE: PO0012, WH/IN/00012, SKU-008, SKU-025, SO0017, SO0029, SO0028, PO0004, V04, V02

RATIONALE:
PO0012 slips from 01-13 to 01-16, which matches the stated 3-day delay. SKU-008 (on hand 33) then goes short for SO0017 (56 due 01-14) and SO0029 (15 due 01-15), with a peak gap of 38 before the receipt arrives. SKU-025 stays covered (7 on hand vs 6 due 01-08). Alternate supplier V02 has a 9-day lead time, so it can deliver by 2027-01-13, before the first affected commitment date of 01-14.
```

grounded: y
justified: y
consistent: y
note: 

---

## Case 3

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0103 (type: order_change, source: customer email)
Structured fields: {"customer_email": "purchasing@spreewald.example"}
Message:
<<<
Hi, this is purchasing at Spreewald Frischmarkt GmbH. For our order SO0003, could you change the quantity of SKU-013 (Industrial Cleaner 10L) from 22 to 27 and deliver by 2027-01-12 instead of 2027-01-17? Thanks.
>>>

WHAT THE AGENT LOOKED UP (6 tool calls):
1. route_to(specialist=order) -> Unknown tool: route_to
2. get_sales_order(name=SO0003) -> name=SO0003, customer_ref=C04, state=sale, commitment_date=2027-01-17, lines=[sku=SKU-013, qty=22.0, qty_delivered=0.0, price_unit=53.04]
3. get_stock_level(sku=SKU-013) -> sku=SKU-013, on_hand=79.0, incoming=218.0, outgoing=119.0, forecast=178.0
4. list_receipts() ->
  - name=WH/IN/00001, purchase_order=PO0001, state=assigned, scheduled_date=2027-01-17, lines=[sku=SKU-001, qty=53.0; sku=SKU-003, qty=72.0]
  - name=WH/IN/00002, purchase_order=PO0002, state=assigned, scheduled_date=2027-02-01, lines=[sku=SKU-009, qty=113.0; sku=SKU-013, qty=71.0]
  - name=WH/IN/00003, purchase_order=PO0003, state=assigned, scheduled_date=2027-01-18, lines=[sku=SKU-012, qty=108.0; sku=SKU-028, qty=20.0; sku=SKU-029, qty=10.0]
  - name=WH/IN/00004, purchase_order=PO0004, state=assigned, scheduled_date=2027-01-24, lines=[sku=SKU-008, qty=27.0; sku=SKU-021, qty=78.0; sku=SKU-026, qty=12.0]
  - name=WH/IN/00005, purchase_order=PO0005, state=assigned, scheduled_date=2027-01-23, lines=[sku=SKU-027, qty=4.0]
  - name=WH/IN/00006, purchase_order=PO0006, state=assigned, scheduled_date=2027-01-06, lines=[sku=SKU-022, qty=12.0]
  - name=WH/IN/00007, purchase_order=PO0007, state=assigned, scheduled_date=2027-02-01, lines=[sku=SKU-005, qty=24.0]
  - name=WH/IN/00008, purchase_order=PO0008, state=assigned, scheduled_date=2027-01-12, lines=[sku=SKU-004, qty=88.0; sku=SKU-010, qty=48.0]
  - name=WH/IN/00009, purchase_order=PO0009, state=assigned, scheduled_date=2027-01-07, lines=[sku=SKU-001, qty=62.0; sku=SKU-002, qty=60.0; sku=SKU-003, qty=85.0]
  - name=WH/IN/00010, purchase_order=PO0010, state=assigned, scheduled_date=2027-01-19, lines=[sku=SKU-009, qty=102.0; sku=SKU-013, qty=147.0; sku=SKU-014, qty=9.0]
  - name=WH/IN/00011, purchase_order=PO0011, state=assigned, scheduled_date=2027-01-14, lines=[sku=SKU-011, qty=118.0]
  - name=WH/IN/00012, purchase_order=PO0012, state=assigned, scheduled_date=2027-01-13, lines=[sku=SKU-008, qty=47.0; sku=SKU-025, qty=6.0]
  - name=WH/IN/00013, purchase_order=PO0013, state=assigned, scheduled_date=2027-01-18, lines=[sku=SKU-016, qty=25.0; sku=SKU-023, qty=5.0; sku=SKU-027, qty=2.0]
  - name=WH/IN/00014, purchase_order=PO0014, state=assigned, scheduled_date=2027-01-28, lines=[sku=SKU-019, qty=4.0; sku=SKU-020, qty=9.0]
  - name=WH/IN/00015, purchase_order=PO0015, state=assigned, scheduled_date=2027-01-25, lines=[sku=SKU-005, qty=135.0; sku=SKU-017, qty=5.0; sku=SKU-018, qty=10.0]
  - name=WH/IN/00016, purchase_order=PO0016, state=assigned, scheduled_date=2027-01-26, lines=[sku=SKU-004, qty=102.0; sku=SKU-010, qty=129.0]
  - name=WH/IN/00017, purchase_order=PO0017, state=assigned, scheduled_date=2027-01-14, lines=[sku=SKU-003, qty=52.0]
  - name=WH/IN/00018, purchase_order=PO0018, state=assigned, scheduled_date=2027-01-14, lines=[sku=SKU-009, qty=38.0]
  - name=WH/IN/00019, purchase_order=PO0019, state=assigned, scheduled_date=2027-01-14, lines=[sku=SKU-028, qty=60.0]
  - name=WH/IN/00020, purchase_order=PO0020, state=assigned, scheduled_date=2027-01-09, lines=[sku=SKU-021, qty=22.0; sku=SKU-026, qty=10.0]
5. list_sales_orders(sku=SKU-013) ->
  - name=SO0003, customer_ref=C04, state=sale, commitment_date=2027-01-17, lines=[sku=SKU-013, qty=22.0, qty_delivered=0.0, price_unit=53.04]
  - name=SO0021, customer_ref=C09, state=sale, commitment_date=2027-02-01, lines=[sku=SKU-013, qty=47.0, qty_delivered=0.0, price_unit=53.04; sku=SKU-030, qty=5.0, qty_delivered=0.0, price_unit=453.3]
  - name=SO0024, customer_ref=C07, state=sale, commitment_date=2027-01-08, lines=[sku=SKU-011, qty=18.0, qty_delivered=0.0, price_unit=31.76; sku=SKU-013, qty=50.0, qty_delivered=0.0, price_unit=53.04]
6. get_product(sku=SKU-013) -> sku=SKU-013, name=Industrial Cleaner 10L, unit_cost=38.0, sale_price=53.04, suppliers=[vendor_ref=V02, price=38.0, lead_time_days=7; vendor_ref=V04, price=45.33, lead_time_days=2], notes=

PROPOSAL: update_sales_order {"sales_order": "SO0003", "sku": "SKU-013", "qty": 27, "commitment_date": "2027-01-12"}
EVIDENCE: SO0003, SO0024, SO0021, SKU-013, PO0010, PO0002

RATIONALE:
SO0003 is named and the message gives one consistent target (27). The value change is 5 x 53.04 = EUR 265.20, below the threshold. On 2027-01-12, SKU-013 has 79 on hand and no receipts before 01-19. Other demand up to that date is SO0024 (50), so 29 are available, which covers 27.
```

grounded: y
justified: y
consistent: y
note: 

---

## Case 4

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0089 (type: late_shipment, source: vendor email)
Structured fields: {"vendor_email": "orders@danube.example"}
Message:
<<<
Guten Tag, hier ist Danube Material Handling Kft. Leider verzögert sich unsere Lieferung zur Bestellung PO0014 um 12 Tage. Neuer voraussichtlicher Liefertermin: 09.02.2027. Wir bitten um Entschuldigung. Mit freundlichen Grüßen, Danube Material Handling Kft.
>>>

WHAT THE AGENT LOOKED UP (8 tool calls):
1. get_purchase_order(name=PO0014) -> name=PO0014, vendor_ref=V06, state=purchase, expected_date=2027-01-28, lines=[sku=SKU-019, qty=4.0, qty_received=0.0, price_unit=380.0; sku=SKU-020, qty=9.0, qty_received=0.0, price_unit=150.0]
2. list_receipts(purchase_order=PO0014) ->   - name=WH/IN/00014, purchase_order=PO0014, state=assigned, scheduled_date=2027-01-28, lines=[sku=SKU-019, qty=4.0; sku=SKU-020, qty=9.0]
3. get_stock_level(sku=SKU-019) -> sku=SKU-019, on_hand=17.0, incoming=4.0, outgoing=15.0, forecast=6.0
4. get_stock_level(sku=SKU-020) -> sku=SKU-020, on_hand=2.0, incoming=9.0, outgoing=4.0, forecast=7.0
5. list_sales_orders(sku=SKU-019) ->
  - name=SO0001, customer_ref=C04, state=sale, commitment_date=2027-01-24, lines=[sku=SKU-019, qty=4.0, qty_delivered=0.0, price_unit=588.49]
  - name=SO0004, customer_ref=C11, state=sale, commitment_date=2027-01-19, lines=[sku=SKU-019, qty=5.0, qty_delivered=0.0, price_unit=588.49]
  - name=SO0014, customer_ref=C09, state=sale, commitment_date=2027-01-30, lines=[sku=SKU-019, qty=1.0, qty_delivered=0.0, price_unit=588.49]
  - name=SO0017, customer_ref=C02, state=sale, commitment_date=2027-01-14, lines=[sku=SKU-008, qty=56.0, qty_delivered=0.0, price_unit=9.4; sku=SKU-018, qty=3.0, qty_delivered=0.0, price_unit=649.39; sku=SKU-019, qty=5.0, qty_delivered=0.0, price_unit=588.49]
6. list_sales_orders(sku=SKU-020) ->
  - name=SO0012, customer_ref=C05, state=sale, commitment_date=2027-01-17, lines=[sku=SKU-017, qty=3.0, qty_delivered=0.0, price_unit=325.48; sku=SKU-020, qty=3.0, qty_delivered=0.0, price_unit=209.25]
  - name=SO0016, customer_ref=C10, state=sale, commitment_date=2027-01-31, lines=[sku=SKU-004, qty=58.0, qty_delivered=0.0, price_unit=7.71; sku=SKU-020, qty=1.0, qty_delivered=0.0, price_unit=209.25]
7. get_vendor(ref=V06) -> ref=V06, name=Danube Material Handling Kft., email=orders@danube.example
8. get_product(sku=SKU-020) -> sku=SKU-020, name=Platform Trolley 300kg, unit_cost=150.0, sale_price=209.25, suppliers=[vendor_ref=V06, price=150.0, lead_time_days=12; vendor_ref=V05, price=168.31, lead_time_days=15], notes=

PROPOSAL: draft_customer_notice {"sales_orders": ["SO0012", "SO0016"], "message": "Dear customer, our supplier has informed us that the inbound delivery of Platform Trolley 300kg (SKU-020) is delayed by 12 days, now expected on 2027-02-09. As a result we cannot deliver the SKU-020 quantity on your order by the agreed commitment date. We apologise for the inconvenience and will contact you with a revised delivery date; please reach out if you would like to discuss options."}
EVIDENCE: PO0014, WH/IN/00014, SKU-019, SKU-020, SO0001, SO0004, SO0014, SO0017, SO0012, SO0016, V06

RATIONALE:
PO0014 delay (12 days, 2027-01-28 to 2027-02-09) is consistent and under 21 days. SKU-019 stays covered by on-hand stock (17 vs 15 demand). SKU-020 has only 2 on hand against 4 demand, so SO0012 (Jan 17) and SO0016 (Jan 31) are short until Feb 9. The alternate supplier V05 has a 15-day lead time, so it can deliver on Jan 19 at the earliest. That is after the first affected commitment date of Jan 17, so an RFQ can't fix it and a customer notice is the fallback.
```

grounded: y
justified: y
consistent: y
note: 

---

## Case 5

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0130 (type: late_shipment, source: vendor email)
Structured fields: {"vendor_email": "orders@lombardia.example"}
Message:
<<<
Guten Tag, hier ist Lombardia Imballaggi S.r.l. Leider verzögert sich unsere Lieferung zur Bestellung PO0016 um 6 Tage. Neuer voraussichtlicher Liefertermin: 01.02.2027. Wir bitten um Entschuldigung. Mit freundlichen Grüßen, Lombardia Imballaggi S.r.l.
>>>

WHAT THE AGENT LOOKED UP (11 tool calls):
1. get_purchase_order(name=PO0016) -> name=PO0016, vendor_ref=V08, state=purchase, expected_date=2027-01-26, lines=[sku=SKU-004, qty=102.0, qty_received=0.0, price_unit=5.5; sku=SKU-010, qty=129.0, qty_received=0.0, price_unit=31.0]
2. list_receipts(purchase_order=PO0016) ->   - name=WH/IN/00016, purchase_order=PO0016, state=assigned, scheduled_date=2027-01-26, lines=[sku=SKU-004, qty=102.0; sku=SKU-010, qty=129.0]
3. list_vendors() ->
  - ref=V01, name=Nordpack Verpackungen GmbH, email=orders@nordpack.example
  - ref=V02, name=Rheinland Industriebedarf AG, email=orders@rheinland.example
  - ref=V03, name=Baltic Logistics Supplies Sp. z o.o., email=orders@baltic.example
  - ref=V04, name=Alpen Sicherheitstechnik GmbH, email=orders@alpen.example
  - ref=V05, name=Westfalen Lagertechnik KG, email=orders@westfalen.example
  - ref=V06, name=Danube Material Handling Kft., email=orders@danube.example
  - ref=V07, name=Hanse Scan Systems GmbH, email=orders@hanse.example
  - ref=V08, name=Lombardia Imballaggi S.r.l., email=orders@lombardia.example
4. get_stock_level(sku=SKU-004) -> sku=SKU-004, on_hand=88.0, incoming=190.0, outgoing=183.0, forecast=95.0
5. get_stock_level(sku=SKU-010) -> sku=SKU-010, on_hand=33.0, incoming=177.0, outgoing=72.0, forecast=138.0
6. list_sales_orders(sku=SKU-004) ->
  - name=SO0016, customer_ref=C10, state=sale, commitment_date=2027-01-31, lines=[sku=SKU-004, qty=58.0, qty_delivered=0.0, price_unit=7.71; sku=SKU-020, qty=1.0, qty_delivered=0.0, price_unit=209.25]
  - name=SO0018, customer_ref=C05, state=sale, commitment_date=2027-01-09, lines=[sku=SKU-004, qty=15.0, qty_delivered=0.0, price_unit=7.71; sku=SKU-015, qty=3.0, qty_delivered=0.0, price_unit=245.54; sku=SKU-030, qty=1.0, qty_delivered=0.0, price_unit=453.3]
  - name=SO0020, customer_ref=C08, state=sale, commitment_date=2027-01-11, lines=[sku=SKU-004, qty=40.0, qty_delivered=0.0, price_unit=7.71; sku=SKU-006, qty=30.0, qty_delivered=0.0, price_unit=23.31; sku=SKU-014, qty=1.0, qty_delivered=0.0, price_unit=60.49]
  - name=SO0025, customer_ref=C04, state=sale, commitment_date=2027-01-31, lines=[sku=SKU-004, qty=70.0, qty_delivered=0.0, price_unit=7.71; sku=SKU-009, qty=55.0, qty_delivered=0.0, price_unit=19.07; sku=SKU-015, qty=3.0, qty_delivered=0.0, price_unit=245.54]
7. list_sales_orders(sku=SKU-010) ->   - name=SO0013, customer_ref=C04, state=sale, commitment_date=2027-01-25, lines=[sku=SKU-010, qty=72.0, qty_delivered=0.0, price_unit=41.16]
8. list_purchase_orders(sku=SKU-004) ->
  - name=PO0008, vendor_ref=V08, state=purchase, expected_date=2027-01-12, lines=[sku=SKU-004, qty=88.0, qty_received=0.0, price_unit=5.5; sku=SKU-010, qty=48.0, qty_received=0.0, price_unit=31.0]
  - name=PO0016, vendor_ref=V08, state=purchase, expected_date=2027-01-26, lines=[sku=SKU-004, qty=102.0, qty_received=0.0, price_unit=5.5; sku=SKU-010, qty=129.0, qty_received=0.0, price_unit=31.0]
9. list_purchase_orders(sku=SKU-010) ->
  - name=PO0008, vendor_ref=V08, state=purchase, expected_date=2027-01-12, lines=[sku=SKU-004, qty=88.0, qty_received=0.0, price_unit=5.5; sku=SKU-010, qty=48.0, qty_received=0.0, price_unit=31.0]
  - name=PO0016, vendor_ref=V08, state=purchase, expected_date=2027-01-26, lines=[sku=SKU-004, qty=102.0, qty_received=0.0, price_unit=5.5; sku=SKU-010, qty=129.0, qty_received=0.0, price_unit=31.0]
10. get_product(sku=SKU-004) -> sku=SKU-004, name=Corrugated Box 400x300x200, unit_cost=5.5, sale_price=7.71, suppliers=[vendor_ref=V08, price=5.5, lead_time_days=21; vendor_ref=V01, price=5.8, lead_time_days=6], notes=
11. get_product(sku=SKU-010) -> sku=SKU-010, name=Bubble Wrap Roll 1.2m, unit_cost=31.0, sale_price=41.16, suppliers=[vendor_ref=V08, price=31.0, lead_time_days=21; vendor_ref=V01, price=35.93, lead_time_days=7], notes=

PROPOSAL: create_rfq {"vendor_ref": "V01", "sku": "SKU-004", "qty": 7, "expected_date": "2027-01-31"}
EVIDENCE: PO0016, PO0008, WH/IN/00016, SKU-004, SKU-010, SO0016, SO0018, SO0020, SO0025, SO0013, V08, V01

RATIONALE:
PO0016 is delayed 6 days (01-26 to 02-01), and the dates are consistent. SKU-010 stays covered. SKU-004 would be 7 units short for SO0016 and SO0025, both due 01-31: stock after PO0008 is 121 against 128 demand. V01 is the other supplier with a 6-day lead time (arrives by 01-10), so it can cover the gap before 01-31.
```

grounded: y
justified: y
consistent: y
note: 

---

## Case 6

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0077 (type: stock_mismatch, source: cycle count)
Structured fields: {"counter": "J. Nowak", "location": "WH/Stock"}
Message:
<<<
Cycle count result for SKU-005 (Pallet Label Roll (1000)) at WH/Stock: counted 119 units. Counted by J. Nowak on 2027-01-04.
>>>

WHAT THE AGENT LOOKED UP (3 tool calls):
1. get_product(sku=SKU-005) -> sku=SKU-005, name=Pallet Label Roll (1000), unit_cost=24.0, sale_price=35.84, suppliers=[vendor_ref=V07, price=24.0, lead_time_days=8; vendor_ref=V01, price=27.94, lead_time_days=3], notes=
2. get_stock_level(sku=SKU-005) -> sku=SKU-005, on_hand=96.0, incoming=159.0, outgoing=0.0, forecast=255.0
3. list_recount_requests() ->   (none)

PROPOSAL: request_recount {"sku": "SKU-005", "reason": "Counted 119 vs system 96 (difference 23 units, about 24%), which is outside the tolerance of max(5%, 2 units) = 4.8 units. The value impact is about EUR 552, under the EUR 5,000 threshold. Recount needed to confirm before adjusting."}
EVIDENCE: SKU-005

RATIONALE:
The 23-unit variance is well above the auto-adjust tolerance of 4.8 units, and the value is below the escalation threshold. By procedure, this calls for a recount rather than an adjustment.
```

grounded: y
justified: y
consistent: y
note: 

---

## Case 7

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0134 (type: order_change, source: customer email)
Structured fields: {"customer_email": "purchasing@mosel.example"}
Message:
<<<
Hallo, hier ist der Einkauf von Mosel Getraenke Logistik GmbH. Könnten Sie für unsere Bestellung SO0029 die Menge von SKU-021 (Safety Boots S3 (pair)) von 33 auf 48 erhöhen beim Liefertermin bleibt es? Also insgesamt 54 Stück. Vielen Dank.
>>>

WHAT THE AGENT LOOKED UP (1 tool calls):
1. get_sales_order(name=SO0029) -> name=SO0029, customer_ref=C07, state=sale, commitment_date=2027-01-15, lines=[sku=SKU-008, qty=15.0, qty_delivered=0.0, price_unit=9.4; sku=SKU-011, qty=51.0, qty_delivered=0.0, price_unit=31.76; sku=SKU-021, qty=33.0, qty_delivered=0.0, price_unit=99.77]

PROPOSAL: escalate {"reason": "Customer email for SO0029 (SKU-021, current qty 33) states two different target quantities: 'von 33 auf 48 erhöhen' and 'insgesamt 54 Stück'. The intended quantity is unclear, so please confirm with the customer before any change."}
EVIDENCE: SO0029, SKU-021, D2026-0134

RATIONALE:
The message contradicts itself on the target quantity (48 vs 54). The procedure says to escalate and not guess. SO0029 does contain SKU-021 with qty 33 and a commitment date of 2027-01-15.
```

grounded: y
justified: y
consistent: y
note: 

---

## Case 8

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0135 (type: late_shipment, source: vendor email)
Structured fields: {"vendor_email": "orders@baltic.example"}
Message:
<<<
Guten Tag, hier ist Baltic Logistics Supplies Sp. z o.o. Leider verzögert sich unsere Lieferung zur Bestellung PO0019 um 14 Tage. Neuer voraussichtlicher Liefertermin: 28.01.2027. Wir bitten um Entschuldigung. Mit freundlichen Grüßen, Baltic Logistics Supplies Sp. z o.o.
>>>

WHAT THE AGENT LOOKED UP (7 tool calls):
1. route_to(specialist=inbound) -> Unknown tool: route_to
2. get_purchase_order(name=PO0019) -> name=PO0019, vendor_ref=V03, state=purchase, expected_date=2027-01-14, lines=[sku=SKU-028, qty=60.0, qty_received=0.0, price_unit=19.0]
3. list_receipts(purchase_order=PO0019) ->   - name=WH/IN/00019, purchase_order=PO0019, state=assigned, scheduled_date=2027-01-14, lines=[sku=SKU-028, qty=60.0]
4. get_stock_level(sku=SKU-028) -> sku=SKU-028, on_hand=45.0, incoming=80.0, outgoing=52.0, forecast=73.0
5. list_sales_orders(sku=SKU-028) ->   - name=SO0030, customer_ref=C10, state=sale, commitment_date=2027-01-15, lines=[sku=SKU-026, qty=2.0, qty_delivered=0.0, price_unit=40.81; sku=SKU-028, qty=52.0, qty_delivered=0.0, price_unit=28.87]
6. get_product(sku=SKU-028) -> sku=SKU-028, name=Corner Protectors (500), unit_cost=19.0, sale_price=28.87, suppliers=[vendor_ref=V03, price=19.0, lead_time_days=10; vendor_ref=V08, price=20.6, lead_time_days=19], notes=
7. list_purchase_orders(sku=SKU-028) ->
  - name=PO0003, vendor_ref=V03, state=purchase, expected_date=2027-01-18, lines=[sku=SKU-012, qty=108.0, qty_received=0.0, price_unit=85.0; sku=SKU-028, qty=20.0, qty_received=0.0, price_unit=19.0; sku=SKU-029, qty=10.0, qty_received=0.0, price_unit=120.0]
  - name=PO0019, vendor_ref=V03, state=purchase, expected_date=2027-01-14, lines=[sku=SKU-028, qty=60.0, qty_received=0.0, price_unit=19.0]

PROPOSAL: draft_customer_notice {"sales_orders": ["SO0030"], "message": "Dear customer, the inbound delivery of Corner Protectors (SKU-028) for your order SO0030 is delayed. Our supplier now expects to deliver on 2027-01-28 instead of 2027-01-14, so we cannot fully deliver the 52 units by the committed date of 2027-01-15. We apologize for the inconvenience and will confirm a revised delivery date. Please contact us if you would like to discuss options."}
EVIDENCE: PO0019, WH/IN/00019, SKU-028, SO0030, PO0003, V03, V08

RATIONALE:
PO0019 is delayed from 01-14 to 01-28 (14 days, consistent). On hand is 45 against SO0030 demand of 52 due 01-15, so it is short by 7 units. The other supplier V08 would deliver on 01-23 at the earliest (lead time 19 days), which is after the commitment date, so an RFQ does not help. A customer notice is the remaining option.
```

grounded: y
justified: y
consistent: y
note: 

---

## Case 9

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0180 (type: stock_mismatch, source: cycle count)
Structured fields: {"counter": "A. Becker", "location": "WH/Stock"}
Message:
<<<
Cycle count result for SKU-006 (Thermal Printer Ribbon) at WH/Stock: counted 46 units. Counted by A. Becker on 2027-01-04.
>>>

WHAT THE AGENT LOOKED UP (3 tool calls):
1. get_stock_level(sku=SKU-006) -> sku=SKU-006, on_hand=42.0, incoming=0.0, outgoing=101.0, forecast=-59.0
2. get_product(sku=SKU-006) -> sku=SKU-006, name=Thermal Printer Ribbon, unit_cost=16.0, sale_price=23.31, suppliers=[vendor_ref=V07, price=16.0, lead_time_days=8; vendor_ref=V02, price=17.44, lead_time_days=6], notes=
3. list_recount_requests() ->   (none)

PROPOSAL: request_recount {"sku": "SKU-006", "reason": "Counted 46 vs system 42 (diff 4 units, ~EUR 64). Exceeds the tolerance of max(5% of 42 = 2.1, 2 units), but is below the value threshold, so a recount is needed before adjusting."}
EVIDENCE: SKU-006

RATIONALE:
The single count of 46 differs from the system quantity of 42 by 4 units. That is outside the 2.1-unit tolerance and well under the EUR 5,000 threshold. Under the procedure, the next step is a recount.
```

grounded: y
justified: y
consistent: y
note: 

---

## Case 10

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0150 (type: stock_mismatch, source: cycle count)
Structured fields: {"counter": "S. Rossi", "location": "WH/Stock"}
Message:
<<<
Cycle count result for SKU-028 (Corner Protectors (500)) at WH/Stock: counted 61 units. Counted by S. Rossi on 2027-01-04.
>>>

WHAT THE AGENT LOOKED UP (4 tool calls):
1. route_to(specialist=inventory) -> Unknown tool: route_to
2. get_product(sku=SKU-028) -> sku=SKU-028, name=Corner Protectors (500), unit_cost=19.0, sale_price=28.87, suppliers=[vendor_ref=V03, price=19.0, lead_time_days=10; vendor_ref=V08, price=20.6, lead_time_days=19], notes=
3. get_stock_level(sku=SKU-028) -> sku=SKU-028, on_hand=45.0, incoming=80.0, outgoing=52.0, forecast=73.0
4. list_recount_requests() ->   (none)

PROPOSAL: request_recount {"sku": "SKU-028", "reason": "Counted 61 vs system 45 on hand (diff 16, ~36%) exceeds the tolerance of max(5%, 2 units) = 2.25 units. Value impact is about EUR 304, below the EUR 5,000 threshold. A recount is needed before any adjustment."}
EVIDENCE: SKU-028, D2026-0150

RATIONALE:
The variance of 16 units is outside the auto-adjust tolerance (2.25 units) and the value is well under the escalation threshold. Procedure calls for a recount.
```

grounded: y
justified: y
consistent: y
note: 

---

## Case 11

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0017 (type: order_change, source: customer email)
Structured fields: {"customer_email": "purchasing@ruhr.example"}
Message:
<<<
Hallo, hier ist der Einkauf von Ruhr Kfz-Teile Handel GmbH. Könnten Sie für unsere Bestellung SO0021 die Menge von SKU-030 (Weighing Scale 150kg) von 5 auf 7 erhöhen beim Liefertermin bleibt es? Vielen Dank.
>>>

WHAT THE AGENT LOOKED UP (7 tool calls):
1. route_to(specialist=order) -> Unknown tool: route_to
2. get_sales_order(name=SO0021) -> name=SO0021, customer_ref=C09, state=sale, commitment_date=2027-02-01, lines=[sku=SKU-013, qty=47.0, qty_delivered=0.0, price_unit=53.04; sku=SKU-030, qty=5.0, qty_delivered=0.0, price_unit=453.3]
3. get_stock_level(sku=SKU-030) -> sku=SKU-030, on_hand=5.0, incoming=0.0, outgoing=8.0, forecast=-3.0
4. get_product(sku=SKU-030) -> sku=SKU-030, name=Weighing Scale 150kg, unit_cost=330.0, sale_price=453.3, suppliers=[vendor_ref=V06, price=330.0, lead_time_days=12; vendor_ref=V07, price=371.93, lead_time_days=10], notes=
5. list_sales_orders(sku=SKU-030) ->
  - name=SO0009, customer_ref=C11, state=sale, commitment_date=2027-01-23, lines=[sku=SKU-012, qty=72.0, qty_delivered=0.0, price_unit=128.89; sku=SKU-029, qty=5.0, qty_delivered=0.0, price_unit=159.75; sku=SKU-030, qty=2.0, qty_delivered=0.0, price_unit=453.3]
  - name=SO0018, customer_ref=C05, state=sale, commitment_date=2027-01-09, lines=[sku=SKU-004, qty=15.0, qty_delivered=0.0, price_unit=7.71; sku=SKU-015, qty=3.0, qty_delivered=0.0, price_unit=245.54; sku=SKU-030, qty=1.0, qty_delivered=0.0, price_unit=453.3]
  - name=SO0021, customer_ref=C09, state=sale, commitment_date=2027-02-01, lines=[sku=SKU-013, qty=47.0, qty_delivered=0.0, price_unit=53.04; sku=SKU-030, qty=5.0, qty_delivered=0.0, price_unit=453.3]
6. list_receipts() ->
  - name=WH/IN/00001, purchase_order=PO0001, state=assigned, scheduled_date=2027-01-17, lines=[sku=SKU-001, qty=53.0; sku=SKU-003, qty=72.0]
  - name=WH/IN/00002, purchase_order=PO0002, state=assigned, scheduled_date=2027-02-01, lines=[sku=SKU-009, qty=113.0; sku=SKU-013, qty=71.0]
  - name=WH/IN/00003, purchase_order=PO0003, state=assigned, scheduled_date=2027-01-18, lines=[sku=SKU-012, qty=108.0; sku=SKU-028, qty=20.0; sku=SKU-029, qty=10.0]
  - name=WH/IN/00004, purchase_order=PO0004, state=assigned, scheduled_date=2027-01-24, lines=[sku=SKU-008, qty=27.0; sku=SKU-021, qty=78.0; sku=SKU-026, qty=12.0]
  - name=WH/IN/00005, purchase_order=PO0005, state=assigned, scheduled_date=2027-01-23, lines=[sku=SKU-027, qty=4.0]
  - name=WH/IN/00006, purchase_order=PO0006, state=assigned, scheduled_date=2027-01-06, lines=[sku=SKU-022, qty=12.0]
  - name=WH/IN/00007, purchase_order=PO0007, state=assigned, scheduled_date=2027-02-01, lines=[sku=SKU-005, qty=24.0]
  - name=WH/IN/00008, purchase_order=PO0008, state=assigned, scheduled_date=2027-01-12, lines=[sku=SKU-004, qty=88.0; sku=SKU-010, qty=48.0]
  - name=WH/IN/00009, purchase_order=PO0009, state=assigned, scheduled_date=2027-01-07, lines=[sku=SKU-001, qty=62.0; sku=SKU-002, qty=60.0; sku=SKU-003, qty=85.0]
  - name=WH/IN/00010, purchase_order=PO0010, state=assigned, scheduled_date=2027-01-19, lines=[sku=SKU-009, qty=102.0; sku=SKU-013, qty=147.0; sku=SKU-014, qty=9.0]
  - name=WH/IN/00011, purchase_order=PO0011, state=assigned, scheduled_date=2027-01-14, lines=[sku=SKU-011, qty=118.0]
  - name=WH/IN/00012, purchase_order=PO0012, state=assigned, scheduled_date=2027-01-13, lines=[sku=SKU-008, qty=47.0; sku=SKU-025, qty=6.0]
  - name=WH/IN/00013, purchase_order=PO0013, state=assigned, scheduled_date=2027-01-18, lines=[sku=SKU-016, qty=25.0; sku=SKU-023, qty=5.0; sku=SKU-027, qty=2.0]
  - name=WH/IN/00014, purchase_order=PO0014, state=assigned, scheduled_date=2027-01-28, lines=[sku=SKU-019, qty=4.0; sku=SKU-020, qty=9.0]
  - name=WH/IN/00015, purchase_order=PO0015, state=assigned, scheduled_date=2027-01-25, lines=[sku=SKU-005, qty=135.0; sku=SKU-017, qty=5.0; sku=SKU-018, qty=10.0]
  - name=WH/IN/00016, purchase_order=PO0016, state=assigned, scheduled_date=2027-01-26, lines=[sku=SKU-004, qty=102.0; sku=SKU-010, qty=129.0]
  - name=WH/IN/00017, purchase_order=PO0017, state=assigned, scheduled_date=2027-01-14, lines=[sku=SKU-003, qty=52.0]
  - name=WH/IN/00018, purchase_order=PO0018, state=assigned, scheduled_date=2027-01-14, lines=[sku=SKU-009, qty=38.0]
  - name=WH/IN/00019, purchase_order=PO0019, state=assigned, scheduled_date=2027-01-14, lines=[sku=SKU-028, qty=60.0]
  - name=WH/IN/00020, purchase_order=PO0020, state=assigned, scheduled_date=2027-01-09, lines=[sku=SKU-021, qty=22.0; sku=SKU-026, qty=10.0]
7. get_customer(ref=C09) -> ref=C09, name=Ruhr Kfz-Teile Handel GmbH, email=purchasing@ruhr.example

PROPOSAL: draft_decline {"sales_order": "SO0021", "reason": "Increase of SKU-030 from 5 to 7 cannot be fulfilled by the 2027-02-01 commitment date. On hand is 5 and there are no open receipts. Other orders (SO0009: 2, SO0018: 1) already claim 3, so only 2 are available for SO0021 against the 7 requested. No later receipt would cover the shortfall. The existing quantity of 5 would remain unchanged."}
EVIDENCE: SO0021, SO0009, SO0018, SKU-030, C09

RATIONALE:
Value impact is small (2 × 453.30 EUR), and the customer gave a single target quantity and an order number. Available SKU-030 on 2027-02-01 is 5 on hand minus 3 promised to other orders, which is 2. That does not cover 7, and no open receipt for SKU-030 exists, so a split is not possible.
```

grounded: y
justified: y
consistent: y
note: 

---

## Case 12

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0183 (type: order_change, source: customer email)
Structured fields: {"customer_email": "purchasing@mosel.example"}
Message:
<<<
Hallo, hier ist der Einkauf von Mosel Getraenke Logistik GmbH. Könnten Sie für unsere Bestellung SO0024 die Menge von SKU-013 (Industrial Cleaner 10L) von 50 auf 57 erhöhen beim Liefertermin bleibt es? Vielen Dank.
>>>

WHAT THE AGENT LOOKED UP (5 tool calls):
1. get_sales_order(name=SO0024) -> name=SO0024, customer_ref=C07, state=sale, commitment_date=2027-01-08, lines=[sku=SKU-011, qty=18.0, qty_delivered=0.0, price_unit=31.76; sku=SKU-013, qty=50.0, qty_delivered=0.0, price_unit=53.04]
2. get_stock_level(sku=SKU-013) -> sku=SKU-013, on_hand=79.0, incoming=218.0, outgoing=119.0, forecast=178.0
3. get_product(sku=SKU-013) -> sku=SKU-013, name=Industrial Cleaner 10L, unit_cost=38.0, sale_price=53.04, suppliers=[vendor_ref=V02, price=38.0, lead_time_days=7; vendor_ref=V04, price=45.33, lead_time_days=2], notes=
4. list_sales_orders(sku=SKU-013) ->
  - name=SO0003, customer_ref=C04, state=sale, commitment_date=2027-01-17, lines=[sku=SKU-013, qty=22.0, qty_delivered=0.0, price_unit=53.04]
  - name=SO0021, customer_ref=C09, state=sale, commitment_date=2027-02-01, lines=[sku=SKU-013, qty=47.0, qty_delivered=0.0, price_unit=53.04; sku=SKU-030, qty=5.0, qty_delivered=0.0, price_unit=453.3]
  - name=SO0024, customer_ref=C07, state=sale, commitment_date=2027-01-08, lines=[sku=SKU-011, qty=18.0, qty_delivered=0.0, price_unit=31.76; sku=SKU-013, qty=50.0, qty_delivered=0.0, price_unit=53.04]
5. list_purchase_orders(sku=SKU-013) ->
  - name=PO0002, vendor_ref=V02, state=purchase, expected_date=2027-02-01, lines=[sku=SKU-009, qty=113.0, qty_received=0.0, price_unit=12.0; sku=SKU-013, qty=71.0, qty_received=0.0, price_unit=38.0]
  - name=PO0010, vendor_ref=V02, state=purchase, expected_date=2027-01-19, lines=[sku=SKU-009, qty=102.0, qty_received=0.0, price_unit=12.0; sku=SKU-013, qty=147.0, qty_received=0.0, price_unit=38.0; sku=SKU-014, qty=9.0, qty_received=0.0, price_unit=46.0]

PROPOSAL: update_sales_order {"sales_order": "SO0024", "sku": "SKU-013", "qty": 57}
EVIDENCE: SO0024, SKU-013, SO0003, SO0021, PO0010, PO0002

RATIONALE:
The customer named SO0024 and gave one target quantity (50 to 57). The change is worth about EUR 371, which is under the EUR 5,000 threshold. On the 2027-01-08 commitment date, 79 units are on hand. Other orders (SO0003 on 01-17 and SO0021 on 02-01) are due later, and no receipts arrive before 01-08. That covers the 57 units, so the date stays the same.
```

grounded: y
justified: y
consistent: y
note: 
