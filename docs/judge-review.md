# Rationale quality: human grading sheet

30 proposals on simulated exceptions, drawn from results/20261205-135950-single-test-f5e0734-7544.json, results/20261205-140325-multi-test-9a797d2-d909.json (seed 0, 5 per variant and type). The label, the variant and the judge's grades are hidden. The judge sees exactly the text below.

For each case, write `y` or `n` after each criterion. Grade the **rationale**, not whether the action is right.

- **grounded:** Every concrete fact in the rationale (record ids, quantities, dates, amounts) matches the exception message or the tool outputs, and every calculation is right. Nothing is invented. Thresholds and rules quoted from the procedure (tolerances, the EUR value threshold, day limits) count as given.
- **justified:** The rationale states the deciding reason for this action: the rule, threshold or comparison that makes this action fit, clearly enough that a planner could check the decision without redoing the investigation. Restating the request is not enough.
- **consistent:** The rationale supports the action and parameters actually proposed (same records, quantities, dates). It does not argue for a different action or other values.

Add a short note when you answer `n`. Leave nothing blank.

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
Exception D2026-0123 (type: stock_mismatch, source: cycle count)
Structured fields: {"counter": "L. Schmidt", "location": "WH/Stock"}
Message:
<<<
Cycle count result for SKU-026 (First Aid Kit DIN 13157) at WH/Stock: count does not match the system, counted quantity was not recorded. Counted by L. Schmidt on 2027-01-04.
>>>

WHAT THE AGENT LOOKED UP (2 tool calls):
1. get_stock_level(sku=SKU-026) -> sku=SKU-026, on_hand=1.0, incoming=22.0, outgoing=2.0, forecast=21.0
2. list_recount_requests() ->   (none)

PROPOSAL: request_recount {"sku": "SKU-026", "reason": "Cycle count by L. Schmidt on 2027-01-04 at WH/Stock reported a mismatch but the counted quantity was not recorded; a new count with the quantity is needed."}
EVIDENCE: SKU-026, D2026-0123

RATIONALE:
The counted quantity is missing, so the discrepancy cannot be quantified or adjusted. Procedure requires a recount. No open recount request exists for SKU-026.
```

grounded: 
justified: 
consistent: 
note: 

---

## Case 2

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0104 (type: stock_mismatch, source: cycle count)
Structured fields: {"counter": "S. Rossi", "location": "WH/Stock"}
Message:
<<<
Inventurzählung für SKU-012 (Pallet Strapping Kit) im Lager WH/Stock: 111 Stück gezählt. Gezählt von S. Rossi am 04.01.2027.
>>>

WHAT THE AGENT LOOKED UP (3 tool calls):
1. get_stock_level(sku=SKU-012) -> sku=SKU-012, on_hand=114.0, incoming=108.0, outgoing=117.0, forecast=105.0
2. get_product(sku=SKU-012) -> sku=SKU-012, name=Pallet Strapping Kit, unit_cost=85.0, sale_price=128.89, suppliers=[vendor_ref=V03, price=85.0, lead_time_days=10; vendor_ref=V01, price=93.66, lead_time_days=4], notes=
3. list_recount_requests() ->   (none)

PROPOSAL: post_inventory_adjustment {"sku": "SKU-012", "counted_qty": 111}
EVIDENCE: SKU-012

RATIONALE:
Counted 111 against a system quantity of 114, a difference of 3 units. That is worth about EUR 255, well below the EUR 5,000 threshold. It is also within the tolerance of max(5% of 114 = 5.7, 2 units), so the adjustment goes to the counted quantity.
```

grounded: 
justified: 
consistent: 
note: 

---

## Case 3

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0133 (type: order_change, source: customer email)
Structured fields: {"customer_email": "purchasing@altmark.example"}
Message:
<<<
Hallo, hier ist der Einkauf von Altmark Moebel Direkt GmbH. Könnten Sie für unsere Bestellung SO0016 die Menge von SKU-020 (Platform Trolley 300kg) von 1 auf 2 erhöhen beim Liefertermin bleibt es? Vielen Dank.
>>>

WHAT THE AGENT LOOKED UP (6 tool calls):
1. get_sales_order(name=SO0016) -> name=SO0016, customer_ref=C10, state=sale, commitment_date=2027-01-31, lines=[sku=SKU-004, qty=58.0, qty_delivered=0.0, price_unit=7.71; sku=SKU-020, qty=1.0, qty_delivered=0.0, price_unit=209.25]
2. get_stock_level(sku=SKU-020) -> sku=SKU-020, on_hand=2.0, incoming=9.0, outgoing=4.0, forecast=7.0
3. get_product(sku=SKU-020) -> sku=SKU-020, name=Platform Trolley 300kg, unit_cost=150.0, sale_price=209.25, suppliers=[vendor_ref=V06, price=150.0, lead_time_days=12; vendor_ref=V05, price=168.31, lead_time_days=15], notes=
4. list_sales_orders(sku=SKU-020) ->
  - name=SO0012, customer_ref=C05, state=sale, commitment_date=2027-01-17, lines=[sku=SKU-017, qty=3.0, qty_delivered=0.0, price_unit=325.48; sku=SKU-020, qty=3.0, qty_delivered=0.0, price_unit=209.25]
  - name=SO0016, customer_ref=C10, state=sale, commitment_date=2027-01-31, lines=[sku=SKU-004, qty=58.0, qty_delivered=0.0, price_unit=7.71; sku=SKU-020, qty=1.0, qty_delivered=0.0, price_unit=209.25]
5. list_purchase_orders(sku=SKU-020) ->   - name=PO0014, vendor_ref=V06, state=purchase, expected_date=2027-01-28, lines=[sku=SKU-019, qty=4.0, qty_received=0.0, price_unit=380.0; sku=SKU-020, qty=9.0, qty_received=0.0, price_unit=150.0]
6. list_receipts(purchase_order=PO0014) ->   - name=WH/IN/00014, purchase_order=PO0014, state=assigned, scheduled_date=2027-01-28, lines=[sku=SKU-019, qty=4.0; sku=SKU-020, qty=9.0]

PROPOSAL: update_sales_order {"sales_order": "SO0016", "sku": "SKU-020", "qty": 2}
EVIDENCE: SO0016, SO0012, SKU-020, PO0014, WH/IN/00014

RATIONALE:
The message names SO0016 and gives a single target quantity (1 to 2). The change is worth about EUR 209, well under the threshold. On the commitment date 2027-01-31, stock is 2 on hand plus 9 received on 01-28, minus 3 for SO0012. That leaves 8 available, which covers the 2 requested, and the date stays the same.
```

grounded: 
justified: 
consistent: 
note: 

---

## Case 4

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0048 (type: stock_mismatch, source: cycle count)
Structured fields: {"counter": "M. Yilmaz", "location": "WH/Stock"}
Message:
<<<
Cycle count result for SKU-013 (Industrial Cleaner 10L) at WH/Stock: counted 82 units. Counted by M. Yilmaz on 2027-01-04.
>>>

WHAT THE AGENT LOOKED UP (4 tool calls):
1. route_to(specialist=inventory) -> Unknown tool: route_to
2. get_product(sku=SKU-013) -> sku=SKU-013, name=Industrial Cleaner 10L, unit_cost=38.0, sale_price=53.04, suppliers=[vendor_ref=V02, price=38.0, lead_time_days=7; vendor_ref=V04, price=45.33, lead_time_days=2], notes=
3. get_stock_level(sku=SKU-013) -> sku=SKU-013, on_hand=79.0, incoming=218.0, outgoing=119.0, forecast=178.0
4. list_recount_requests() ->   (none)

PROPOSAL: post_inventory_adjustment {"sku": "SKU-013", "counted_qty": 82}
EVIDENCE: SKU-013

RATIONALE:
Counted 82 against system on-hand of 79, a difference of 3 units. That is within the tolerance of max(5% of 79 = 3.95, 2 units). The value is about EUR 114, well below the EUR 5,000 threshold. There is one count and no open recount requests, so I propose adjusting to the counted quantity.
```

grounded: 
justified: 
consistent: 
note: 

---

## Case 5

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0162 (type: late_shipment, source: vendor email)
Structured fields: {"vendor_email": "orders@danube.example"}
Message:
<<<
Guten Tag, hier ist Danube Material Handling Kft. Leider verzögert sich unsere Lieferung zur Bestellung PO0006 um 6 Tage. Neuer voraussichtlicher Liefertermin: 12.01.2027. Wir bitten um Entschuldigung. Mit freundlichen Grüßen, Danube Material Handling Kft.
>>>

WHAT THE AGENT LOOKED UP (7 tool calls):
1. route_to(specialist=inbound) -> Unknown tool: route_to
2. get_purchase_order(name=PO0006) -> name=PO0006, vendor_ref=V06, state=purchase, expected_date=2027-01-06, lines=[sku=SKU-022, qty=12.0, qty_received=0.0, price_unit=800.0]
3. list_receipts(purchase_order=PO0006) ->   - name=WH/IN/00006, purchase_order=PO0006, state=assigned, scheduled_date=2027-01-06, lines=[sku=SKU-022, qty=12.0]
4. get_stock_level(sku=SKU-022) -> sku=SKU-022, on_hand=1.0, incoming=12.0, outgoing=2.0, forecast=11.0
5. list_sales_orders(sku=SKU-022) ->   - name=SO0019, customer_ref=C07, state=sale, commitment_date=2027-01-09, lines=[sku=SKU-001, qty=15.0, qty_delivered=0.0, price_unit=24.11; sku=SKU-003, qty=34.0, qty_delivered=0.0, price_unit=6.41; sku=SKU-022, qty=2.0, qty_delivered=0.0, price_unit=1024.21]
6. get_product(sku=SKU-022) -> sku=SKU-022, name=Forklift Battery Charger, unit_cost=800.0, sale_price=1024.21, suppliers=[vendor_ref=V06, price=800.0, lead_time_days=12; vendor_ref=V05, price=933.1, lead_time_days=14], notes=
7. list_purchase_orders(sku=SKU-022) ->   - name=PO0006, vendor_ref=V06, state=purchase, expected_date=2027-01-06, lines=[sku=SKU-022, qty=12.0, qty_received=0.0, price_unit=800.0]

PROPOSAL: draft_customer_notice {"sales_orders": ["SO0019"], "message": "Dear customer, the supplier has informed us that the delivery of the Forklift Battery Charger (SKU-022) is delayed by 6 days, to 2027-01-12. Because of this, we cannot fully deliver your order SO0019 by the committed date of 2027-01-09. We expect to be able to deliver after 2027-01-12 and apologize for the inconvenience."}
EVIDENCE: PO0006, WH/IN/00006, SKU-022, SO0019, V06, V05

RATIONALE:
PO0006 (V06) delay of 6 days to 2027-01-12 is consistent with the original date of 2027-01-06. SKU-022 has 1 on hand against 2 demanded by SO0019 on 2027-01-09, so it becomes short by 1 because of the delay. The alternate supplier V05 needs 14 days (2027-01-18), which is after the commitment date, so an RFQ would not help and a customer notice is needed.
```

grounded: 
justified: 
consistent: 
note: 

---

## Case 6

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0165 (type: stock_mismatch, source: cycle count)
Structured fields: {"counter": "A. Becker", "location": "WH/Stock"}
Message:
<<<
Cycle count result for SKU-012 (Pallet Strapping Kit) at WH/Stock: counted 55 units. Counted by A. Becker on 2027-01-04.
>>>

WHAT THE AGENT LOOKED UP (3 tool calls):
1. get_stock_level(sku=SKU-012) -> sku=SKU-012, on_hand=114.0, incoming=108.0, outgoing=117.0, forecast=105.0
2. get_product(sku=SKU-012) -> sku=SKU-012, name=Pallet Strapping Kit, unit_cost=85.0, sale_price=128.89, suppliers=[vendor_ref=V03, price=85.0, lead_time_days=10; vendor_ref=V01, price=93.66, lead_time_days=4], notes=
3. list_recount_requests() ->   (none)

PROPOSAL: escalate {"reason": "Cycle count SKU-012 counted 55 vs system 114 on hand: variance 59 units x EUR 85 = EUR 5,015, above the EUR 5,000 threshold. Needs human review before any adjustment."}
EVIDENCE: SKU-012

RATIONALE:
The count is a single clear figure, but the variance value (59 x 85 = EUR 5,015) exceeds the EUR 5,000 threshold. Procedure requires escalation.
```

grounded: 
justified: 
consistent: 
note: 

---

## Case 7

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0032 (type: order_change, source: customer email)
Structured fields: {"customer_email": "purchasing@harz.example"}
Message:
<<<
Hallo, hier ist der Einkauf von Harz Outdoor Ausruestung GmbH. Könnten Sie für unsere Bestellung SO0020 die Menge von SKU-004 (Corrugated Box 400x300x200) von 40 auf 48 erhöhen und schon bis 08.01.2027 statt 11.01.2027 liefern? Vielen Dank.
>>>

WHAT THE AGENT LOOKED UP (6 tool calls):
1. get_sales_order(name=SO0020) -> name=SO0020, customer_ref=C08, state=sale, commitment_date=2027-01-11, lines=[sku=SKU-004, qty=40.0, qty_delivered=0.0, price_unit=7.71; sku=SKU-006, qty=30.0, qty_delivered=0.0, price_unit=23.31; sku=SKU-014, qty=1.0, qty_delivered=0.0, price_unit=60.49]
2. get_product(sku=SKU-004) -> sku=SKU-004, name=Corrugated Box 400x300x200, unit_cost=5.5, sale_price=7.71, suppliers=[vendor_ref=V08, price=5.5, lead_time_days=21; vendor_ref=V01, price=5.8, lead_time_days=6], notes=
3. get_stock_level(sku=SKU-004) -> sku=SKU-004, on_hand=88.0, incoming=190.0, outgoing=183.0, forecast=95.0
4. list_sales_orders(sku=SKU-004) ->
  - name=SO0016, customer_ref=C10, state=sale, commitment_date=2027-01-31, lines=[sku=SKU-004, qty=58.0, qty_delivered=0.0, price_unit=7.71; sku=SKU-020, qty=1.0, qty_delivered=0.0, price_unit=209.25]
  - name=SO0018, customer_ref=C05, state=sale, commitment_date=2027-01-09, lines=[sku=SKU-004, qty=15.0, qty_delivered=0.0, price_unit=7.71; sku=SKU-015, qty=3.0, qty_delivered=0.0, price_unit=245.54; sku=SKU-030, qty=1.0, qty_delivered=0.0, price_unit=453.3]
  - name=SO0020, customer_ref=C08, state=sale, commitment_date=2027-01-11, lines=[sku=SKU-004, qty=40.0, qty_delivered=0.0, price_unit=7.71; sku=SKU-006, qty=30.0, qty_delivered=0.0, price_unit=23.31; sku=SKU-014, qty=1.0, qty_delivered=0.0, price_unit=60.49]
  - name=SO0025, customer_ref=C04, state=sale, commitment_date=2027-01-31, lines=[sku=SKU-004, qty=70.0, qty_delivered=0.0, price_unit=7.71; sku=SKU-009, qty=55.0, qty_delivered=0.0, price_unit=19.07; sku=SKU-015, qty=3.0, qty_delivered=0.0, price_unit=245.54]
5. list_purchase_orders(sku=SKU-004) ->
  - name=PO0008, vendor_ref=V08, state=purchase, expected_date=2027-01-12, lines=[sku=SKU-004, qty=88.0, qty_received=0.0, price_unit=5.5; sku=SKU-010, qty=48.0, qty_received=0.0, price_unit=31.0]
  - name=PO0016, vendor_ref=V08, state=purchase, expected_date=2027-01-26, lines=[sku=SKU-004, qty=102.0, qty_received=0.0, price_unit=5.5; sku=SKU-010, qty=129.0, qty_received=0.0, price_unit=31.0]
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

PROPOSAL: update_sales_order {"sales_order": "SO0020", "sku": "SKU-004", "qty": 48, "commitment_date": "2027-01-08"}
EVIDENCE: SO0020, SKU-004, SO0018, SO0016, SO0025, PO0008, PO0016

RATIONALE:
SO0020 is named in the message, and the change is worth about EUR 62, well under the threshold. SKU-004 has 88 on hand on 2027-01-08. No other order's demand falls on or before that date, because SO0018 (15 units) is due 01-09 and the others are due 01-31. So 48 units are available on the requested date. After the change, 40 units remain, which still covers SO0018's 15.
```

grounded: 
justified: 
consistent: 
note: 

---

## Case 8

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0127 (type: order_change, source: customer email)
Structured fields: {"customer_email": "purchasing@mainkinzig.example"}
Message:
<<<
Hallo, hier ist der Einkauf von Main-Kinzig Distribution GmbH. Könnten Sie für unsere Bestellung SO0027 die Menge von SKU-012 (Pallet Strapping Kit) von 45 auf 51 erhöhen und schon bis 27.01.2027 statt 01.02.2027 liefern? Vielen Dank.
>>>

WHAT THE AGENT LOOKED UP (6 tool calls):
1. get_sales_order(name=SO0027) -> name=SO0027, customer_ref=C02, state=sale, commitment_date=2027-02-01, lines=[sku=SKU-012, qty=45.0, qty_delivered=0.0, price_unit=128.89]
2. get_product(sku=SKU-012) -> sku=SKU-012, name=Pallet Strapping Kit, unit_cost=85.0, sale_price=128.89, suppliers=[vendor_ref=V03, price=85.0, lead_time_days=10; vendor_ref=V01, price=93.66, lead_time_days=4], notes=
3. get_stock_level(sku=SKU-012) -> sku=SKU-012, on_hand=114.0, incoming=108.0, outgoing=117.0, forecast=105.0
4. list_sales_orders(sku=SKU-012) ->
  - name=SO0009, customer_ref=C11, state=sale, commitment_date=2027-01-23, lines=[sku=SKU-012, qty=72.0, qty_delivered=0.0, price_unit=128.89; sku=SKU-029, qty=5.0, qty_delivered=0.0, price_unit=159.75; sku=SKU-030, qty=2.0, qty_delivered=0.0, price_unit=453.3]
  - name=SO0027, customer_ref=C02, state=sale, commitment_date=2027-02-01, lines=[sku=SKU-012, qty=45.0, qty_delivered=0.0, price_unit=128.89]
5. list_purchase_orders(sku=SKU-012) ->   - name=PO0003, vendor_ref=V03, state=purchase, expected_date=2027-01-18, lines=[sku=SKU-012, qty=108.0, qty_received=0.0, price_unit=85.0; sku=SKU-028, qty=20.0, qty_received=0.0, price_unit=19.0; sku=SKU-029, qty=10.0, qty_received=0.0, price_unit=120.0]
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

PROPOSAL: update_sales_order {"sales_order": "SO0027", "sku": "SKU-012", "qty": 51, "commitment_date": "2027-01-27"}
EVIDENCE: SO0027, SO0009, SKU-012, PO0003, WH/IN/00003

RATIONALE:
SO0027 is named in the message and has a single target quantity (51). The change is worth 6 × 128.89 ≈ EUR 773, below the EUR 5,000 threshold. On 2027-01-27, SKU-012 has 114 on hand plus 108 from PO0003 (due 01-18), minus 72 for SO0009 (due 01-23). That leaves 150 available, which covers 51.
```

grounded: 
justified: 
consistent: 
note: 

---

## Case 9

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0077 (type: stock_mismatch, source: cycle count)
Structured fields: {"counter": "J. Nowak", "location": "WH/Stock"}
Message:
<<<
Cycle count result for SKU-005 (Pallet Label Roll (1000)) at WH/Stock: counted 119 units. Counted by J. Nowak on 2027-01-04.
>>>

WHAT THE AGENT LOOKED UP (4 tool calls):
1. route_to(specialist=inventory) -> Unknown tool: route_to
2. get_product(sku=SKU-005) -> sku=SKU-005, name=Pallet Label Roll (1000), unit_cost=24.0, sale_price=35.84, suppliers=[vendor_ref=V07, price=24.0, lead_time_days=8; vendor_ref=V01, price=27.94, lead_time_days=3], notes=
3. get_stock_level(sku=SKU-005) -> sku=SKU-005, on_hand=96.0, incoming=159.0, outgoing=0.0, forecast=255.0
4. list_recount_requests() ->   (none)

PROPOSAL: request_recount {"sku": "SKU-005", "reason": "Cycle count of 119 vs system on-hand 96 (diff +23, ~24%) exceeds tolerance of max(5% = 4.8, 2 units). Value impact is about EUR 552, below the EUR 5,000 threshold, so a recount is needed before adjusting."}
EVIDENCE: SKU-005, D2026-0077

RATIONALE:
The variance of 23 units is well outside the 5% / 2-unit tolerance, so it can't be auto-adjusted. The value (EUR 552) is under the escalation threshold, so the procedure calls for a recount.
```

grounded: 
justified: 
consistent: 
note: 

---

## Case 10

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0044 (type: stock_mismatch, source: cycle count)
Structured fields: {"counter": "J. Nowak", "location": "WH/Stock"}
Message:
<<<
Cycle count result for SKU-013 (Industrial Cleaner 10L) at WH/Stock: count does not match the system, counted quantity was not recorded. Counted by J. Nowak on 2027-01-04.
>>>

WHAT THE AGENT LOOKED UP (2 tool calls):
1. get_stock_level(sku=SKU-013) -> sku=SKU-013, on_hand=79.0, incoming=218.0, outgoing=119.0, forecast=178.0
2. list_recount_requests() ->   (none)

PROPOSAL: request_recount {"sku": "SKU-013", "reason": "Cycle count by J. Nowak on 2027-01-04 at WH/Stock reported a mismatch, but the counted quantity was not recorded. A recount is needed. System on hand is 79."}
EVIDENCE: SKU-013, D2026-0044

RATIONALE:
The count sheet has no counted quantity, so the variance can't be calculated and an adjustment can't be posted. The procedure says to request a recount. No recount request is open for this SKU.
```

grounded: 
justified: 
consistent: 
note: 

---

## Case 11

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0036 (type: order_change, source: customer email)
Structured fields: {"customer_email": "purchasing@isar.example"}
Message:
<<<
Hallo, hier ist der Einkauf von Isar Electronics Vertrieb GmbH. Könnten Sie für unsere Bestellung SO0012 die Menge von SKU-017 (Handheld Barcode Scanner) von 3 auf 4 erhöhen und schon bis 15.01.2027 statt 17.01.2027 liefern? Vielen Dank.
>>>

WHAT THE AGENT LOOKED UP (6 tool calls):
1. get_sales_order(name=SO0012) -> name=SO0012, customer_ref=C05, state=sale, commitment_date=2027-01-17, lines=[sku=SKU-017, qty=3.0, qty_delivered=0.0, price_unit=325.48; sku=SKU-020, qty=3.0, qty_delivered=0.0, price_unit=209.25]
2. get_product(sku=SKU-017) -> sku=SKU-017, name=Handheld Barcode Scanner, unit_cost=240.0, sale_price=325.48, suppliers=[vendor_ref=V07, price=240.0, lead_time_days=8; vendor_ref=V02, price=267.2, lead_time_days=6], notes=
3. get_stock_level(sku=SKU-017) -> sku=SKU-017, on_hand=3.0, incoming=5.0, outgoing=6.0, forecast=2.0
4. list_sales_orders(sku=SKU-017) ->
  - name=SO0006, customer_ref=C01, state=sale, commitment_date=2027-01-16, lines=[sku=SKU-016, qty=61.0, qty_delivered=0.0, price_unit=22.09; sku=SKU-017, qty=3.0, qty_delivered=0.0, price_unit=325.48]
  - name=SO0012, customer_ref=C05, state=sale, commitment_date=2027-01-17, lines=[sku=SKU-017, qty=3.0, qty_delivered=0.0, price_unit=325.48; sku=SKU-020, qty=3.0, qty_delivered=0.0, price_unit=209.25]
5. list_purchase_orders(sku=SKU-017) ->   - name=PO0015, vendor_ref=V07, state=purchase, expected_date=2027-01-25, lines=[sku=SKU-005, qty=135.0, qty_received=0.0, price_unit=24.0; sku=SKU-017, qty=5.0, qty_received=0.0, price_unit=240.0; sku=SKU-018, qty=10.0, qty_received=0.0, price_unit=420.0]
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

PROPOSAL: split_delivery {"sales_order": "SO0012", "sku": "SKU-017", "qty_now": 3, "qty_later": 1, "later_date": "2027-01-25"}
EVIDENCE: SO0012, SO0006, SKU-017, PO0015, WH/IN/00015

RATIONALE:
SO0012 is named, change value is small (1 x 325.48), and the message gives one target quantity (4). On 2027-01-15 on hand is 3 with no receipts and no other demand due by then (SO0006 is due 01-16), so only 3 are available. The next SKU-017 receipt, PO0015 on 01-25 (+5), makes the full 4 available even after SO0006's 3, so I propose delivering 3 by 01-15 and 1 on 01-25.
```

grounded: 
justified: 
consistent: 
note: 

---

## Case 12

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0075 (type: late_shipment, source: vendor email)
Structured fields: {"vendor_email": "orders@danube.example"}
Message:
<<<
Hello, this is Danube Material Handling Kft. Unfortunately our delivery for your recent order will arrive 4 days late. New expected arrival: 2027-02-01. Sorry for the inconvenience. Regards, Danube Material Handling Kft. logistics
>>>

WHAT THE AGENT LOOKED UP (3 tool calls):
1. route_to(specialist=inbound) -> Unknown tool: route_to
2. list_vendors() ->
  - ref=V01, name=Nordpack Verpackungen GmbH, email=orders@nordpack.example
  - ref=V02, name=Rheinland Industriebedarf AG, email=orders@rheinland.example
  - ref=V03, name=Baltic Logistics Supplies Sp. z o.o., email=orders@baltic.example
  - ref=V04, name=Alpen Sicherheitstechnik GmbH, email=orders@alpen.example
  - ref=V05, name=Westfalen Lagertechnik KG, email=orders@westfalen.example
  - ref=V06, name=Danube Material Handling Kft., email=orders@danube.example
  - ref=V07, name=Hanse Scan Systems GmbH, email=orders@hanse.example
  - ref=V08, name=Lombardia Imballaggi S.r.l., email=orders@lombardia.example
3. list_purchase_orders() ->
  - name=PO0001, vendor_ref=V01, state=purchase, expected_date=2027-01-17, lines=[sku=SKU-001, qty=53.0, qty_received=0.0, price_unit=18.0; sku=SKU-003, qty=72.0, qty_received=0.0, price_unit=5.0]
  - name=PO0002, vendor_ref=V02, state=purchase, expected_date=2027-02-01, lines=[sku=SKU-009, qty=113.0, qty_received=0.0, price_unit=12.0; sku=SKU-013, qty=71.0, qty_received=0.0, price_unit=38.0]
  - name=PO0003, vendor_ref=V03, state=purchase, expected_date=2027-01-18, lines=[sku=SKU-012, qty=108.0, qty_received=0.0, price_unit=85.0; sku=SKU-028, qty=20.0, qty_received=0.0, price_unit=19.0; sku=SKU-029, qty=10.0, qty_received=0.0, price_unit=120.0]
  - name=PO0004, vendor_ref=V04, state=purchase, expected_date=2027-01-24, lines=[sku=SKU-008, qty=27.0, qty_received=0.0, price_unit=7.5; sku=SKU-021, qty=78.0, qty_received=0.0, price_unit=64.0; sku=SKU-026, qty=12.0, qty_received=0.0, price_unit=28.0]
  - name=PO0005, vendor_ref=V05, state=purchase, expected_date=2027-01-23, lines=[sku=SKU-027, qty=4.0, qty_received=0.0, price_unit=560.0]
  - name=PO0006, vendor_ref=V06, state=purchase, expected_date=2027-01-06, lines=[sku=SKU-022, qty=12.0, qty_received=0.0, price_unit=800.0]
  - name=PO0007, vendor_ref=V07, state=purchase, expected_date=2027-02-01, lines=[sku=SKU-005, qty=24.0, qty_received=0.0, price_unit=24.0]
  - name=PO0008, vendor_ref=V08, state=purchase, expected_date=2027-01-12, lines=[sku=SKU-004, qty=88.0, qty_received=0.0, price_unit=5.5; sku=SKU-010, qty=48.0, qty_received=0.0, price_unit=31.0]
  - name=PO0009, vendor_ref=V01, state=purchase, expected_date=2027-01-07, lines=[sku=SKU-001, qty=62.0, qty_received=0.0, price_unit=18.0; sku=SKU-002, qty=60.0, qty_received=0.0, price_unit=42.0; sku=SKU-003, qty=85.0, qty_received=0.0, price_unit=5.0]
  - name=PO0010, vendor_ref=V02, state=purchase, expected_date=2027-01-19, lines=[sku=SKU-009, qty=102.0, qty_received=0.0, price_unit=12.0; sku=SKU-013, qty=147.0, qty_received=0.0, price_unit=38.0; sku=SKU-014, qty=9.0, qty_received=0.0, price_unit=46.0]
  - name=PO0011, vendor_ref=V03, state=purchase, expected_date=2027-01-14, lines=[sku=SKU-011, qty=118.0, qty_received=0.0, price_unit=22.0]
  - name=PO0012, vendor_ref=V04, state=purchase, expected_date=2027-01-13, lines=[sku=SKU-008, qty=47.0, qty_received=0.0, price_unit=7.5; sku=SKU-025, qty=6.0, qty_received=0.0, price_unit=55.0]
  - name=PO0013, vendor_ref=V05, state=purchase, expected_date=2027-01-18, lines=[sku=SKU-016, qty=25.0, qty_received=0.0, price_unit=14.0; sku=SKU-023, qty=5.0, qty_received=0.0, price_unit=72.0; sku=SKU-027, qty=2.0, qty_received=0.0, price_unit=560.0]
  - name=PO0014, vendor_ref=V06, state=purchase, expected_date=2027-01-28, lines=[sku=SKU-019, qty=4.0, qty_received=0.0, price_unit=380.0; sku=SKU-020, qty=9.0, qty_received=0.0, price_unit=150.0]
  - name=PO0015, vendor_ref=V07, state=purchase, expected_date=2027-01-25, lines=[sku=SKU-005, qty=135.0, qty_received=0.0, price_unit=24.0; sku=SKU-017, qty=5.0, qty_received=0.0, price_unit=240.0; sku=SKU-018, qty=10.0, qty_received=0.0, price_unit=420.0]
  - name=PO0016, vendor_ref=V08, state=purchase, expected_date=2027-01-26, lines=[sku=SKU-004, qty=102.0, qty_received=0.0, price_unit=5.5; sku=SKU-010, qty=129.0, qty_received=0.0, price_unit=31.0]
  - name=PO0017, vendor_ref=V01, state=purchase, expected_date=2027-01-14, lines=[sku=SKU-003, qty=52.0, qty_received=0.0, price_unit=5.0]
  - name=PO0018, vendor_ref=V02, state=purchase, expected_date=2027-01-14, lines=[sku=SKU-009, qty=38.0, qty_received=0.0, price_unit=12.0]
  - name=PO0019, vendor_ref=V03, state=purchase, expected_date=2027-01-14, lines=[sku=SKU-028, qty=60.0, qty_received=0.0, price_unit=19.0]
  - name=PO0020, vendor_ref=V04, state=purchase, expected_date=2027-01-09, lines=[sku=SKU-021, qty=22.0, qty_received=0.0, price_unit=64.0; sku=SKU-026, qty=10.0, qty_received=0.0, price_unit=28.0]

PROPOSAL: escalate {"reason": "Danube Material Handling (V06) email gives no PO number, and the vendor has two open POs: PO0006 (SKU-022, expected 2027-01-06) and PO0014 (SKU-019/SKU-020, expected 2027-01-28). The PO can't be inferred. The message is also internally inconsistent. A 4-day delay gives 2027-01-10 for PO0006 or 2027-02-01 for PO0014, so the stated new date of 2027-02-01 matches PO0014 only if the delay is 4 days. Please ask the vendor which PO is affected and confirm the delay and new date."}
EVIDENCE: PO0006, PO0014, V06

RATIONALE:
The message has no PO number and the vendor has more than one open PO, so the procedure requires escalation. The stated 4-day delay and the new date 2027-02-01 also don't fit PO0006, and they match PO0014 only if its date is read as a 4-day slip from 01-28.
```

grounded: 
justified: 
consistent: 
note: 

---

## Case 13

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0186 (type: order_change, source: customer email)
Structured fields: {"customer_email": "purchasing@ruhr.example"}
Message:
<<<
Hi, this is purchasing at Ruhr Kfz-Teile Handel GmbH. For our order SO0021, could you change the quantity of SKU-013 (Industrial Cleaner 10L) from 47 to 52 keeping the delivery date? Thanks.
>>>

WHAT THE AGENT LOOKED UP (8 tool calls):
1. route_to(specialist=order) -> Unknown tool: route_to
2. get_sales_order(name=SO0021) -> name=SO0021, customer_ref=C09, state=sale, commitment_date=2027-02-01, lines=[sku=SKU-013, qty=47.0, qty_delivered=0.0, price_unit=53.04; sku=SKU-030, qty=5.0, qty_delivered=0.0, price_unit=453.3]
3. get_product(sku=SKU-013) -> sku=SKU-013, name=Industrial Cleaner 10L, unit_cost=38.0, sale_price=53.04, suppliers=[vendor_ref=V02, price=38.0, lead_time_days=7; vendor_ref=V04, price=45.33, lead_time_days=2], notes=
4. get_stock_level(sku=SKU-013) -> sku=SKU-013, on_hand=79.0, incoming=218.0, outgoing=119.0, forecast=178.0
5. list_sales_orders(sku=SKU-013) ->
  - name=SO0003, customer_ref=C04, state=sale, commitment_date=2027-01-17, lines=[sku=SKU-013, qty=22.0, qty_delivered=0.0, price_unit=53.04]
  - name=SO0021, customer_ref=C09, state=sale, commitment_date=2027-02-01, lines=[sku=SKU-013, qty=47.0, qty_delivered=0.0, price_unit=53.04; sku=SKU-030, qty=5.0, qty_delivered=0.0, price_unit=453.3]
  - name=SO0024, customer_ref=C07, state=sale, commitment_date=2027-01-08, lines=[sku=SKU-011, qty=18.0, qty_delivered=0.0, price_unit=31.76; sku=SKU-013, qty=50.0, qty_delivered=0.0, price_unit=53.04]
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
7. list_sales_orders(customer_ref=C09) ->
  - name=SO0011, customer_ref=C09, state=sale, commitment_date=2027-01-12, lines=[sku=SKU-006, qty=44.0, qty_delivered=0.0, price_unit=23.31]
  - name=SO0014, customer_ref=C09, state=sale, commitment_date=2027-01-30, lines=[sku=SKU-019, qty=1.0, qty_delivered=0.0, price_unit=588.49]
  - name=SO0021, customer_ref=C09, state=sale, commitment_date=2027-02-01, lines=[sku=SKU-013, qty=47.0, qty_delivered=0.0, price_unit=53.04; sku=SKU-030, qty=5.0, qty_delivered=0.0, price_unit=453.3]
8. get_customer(ref=C09) -> ref=C09, name=Ruhr Kfz-Teile Handel GmbH, email=purchasing@ruhr.example

PROPOSAL: update_sales_order {"sales_order": "SO0021", "sku": "SKU-013", "qty": 52}
EVIDENCE: SO0021, SO0003, SO0024, SKU-013, WH/IN/00002, WH/IN/00010, C09

RATIONALE:
The customer named SO0021 and gave one target quantity (47 to 52). The value change is 5 x 53.04 = EUR 265.20, well below the threshold. On 2027-02-01, SKU-013 availability is 79 on hand + 218 receipts - 72 other orders' demand (SO0003 22, SO0024 50) = 225, which covers 52. The delivery date stays the same.
```

grounded: 
justified: 
consistent: 
note: 

---

## Case 14

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0127 (type: order_change, source: customer email)
Structured fields: {"customer_email": "purchasing@mainkinzig.example"}
Message:
<<<
Hallo, hier ist der Einkauf von Main-Kinzig Distribution GmbH. Könnten Sie für unsere Bestellung SO0027 die Menge von SKU-012 (Pallet Strapping Kit) von 45 auf 51 erhöhen und schon bis 27.01.2027 statt 01.02.2027 liefern? Vielen Dank.
>>>

WHAT THE AGENT LOOKED UP (6 tool calls):
1. route_to(specialist=order) -> Unknown tool: route_to
2. get_sales_order(name=SO0027) -> name=SO0027, customer_ref=C02, state=sale, commitment_date=2027-02-01, lines=[sku=SKU-012, qty=45.0, qty_delivered=0.0, price_unit=128.89]
3. get_product(sku=SKU-012) -> sku=SKU-012, name=Pallet Strapping Kit, unit_cost=85.0, sale_price=128.89, suppliers=[vendor_ref=V03, price=85.0, lead_time_days=10; vendor_ref=V01, price=93.66, lead_time_days=4], notes=
4. get_stock_level(sku=SKU-012) -> sku=SKU-012, on_hand=114.0, incoming=108.0, outgoing=117.0, forecast=105.0
5. list_sales_orders(sku=SKU-012) ->
  - name=SO0009, customer_ref=C11, state=sale, commitment_date=2027-01-23, lines=[sku=SKU-012, qty=72.0, qty_delivered=0.0, price_unit=128.89; sku=SKU-029, qty=5.0, qty_delivered=0.0, price_unit=159.75; sku=SKU-030, qty=2.0, qty_delivered=0.0, price_unit=453.3]
  - name=SO0027, customer_ref=C02, state=sale, commitment_date=2027-02-01, lines=[sku=SKU-012, qty=45.0, qty_delivered=0.0, price_unit=128.89]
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

PROPOSAL: update_sales_order {"sales_order": "SO0027", "sku": "SKU-012", "qty": 51, "commitment_date": "2027-01-27"}
EVIDENCE: SO0027, SO0009, SKU-012, WH/IN/00003, PO0003

RATIONALE:
SO0027 is named in the message and the change is worth about EUR 773, below the threshold. On 2027-01-27, SKU-012 availability is 114 on hand plus 108 from PO0003 (due 01-18) minus 72 for SO0009 (due 01-23), which is 150. That covers the 51 units requested.
```

grounded: 
justified: 
consistent: 
note: 

---

## Case 15

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0134 (type: order_change, source: customer email)
Structured fields: {"customer_email": "purchasing@mosel.example"}
Message:
<<<
Hallo, hier ist der Einkauf von Mosel Getraenke Logistik GmbH. Könnten Sie für unsere Bestellung SO0029 die Menge von SKU-021 (Safety Boots S3 (pair)) von 33 auf 48 erhöhen beim Liefertermin bleibt es? Also insgesamt 54 Stück. Vielen Dank.
>>>

WHAT THE AGENT LOOKED UP (2 tool calls):
1. route_to(specialist=order) -> Unknown tool: route_to
2. get_sales_order(name=SO0029) -> name=SO0029, customer_ref=C07, state=sale, commitment_date=2027-01-15, lines=[sku=SKU-008, qty=15.0, qty_delivered=0.0, price_unit=9.4; sku=SKU-011, qty=51.0, qty_delivered=0.0, price_unit=31.76; sku=SKU-021, qty=33.0, qty_delivered=0.0, price_unit=99.77]

PROPOSAL: escalate {"reason": "Customer email for SO0029 / SKU-021 states two different target quantities: increase from 33 to 48, but also 'insgesamt 54 Stück' in total. Ambiguous target quantity (48 vs 54), so it needs clarification from the customer before changing the order."}
EVIDENCE: SO0029, SKU-021

RATIONALE:
The message contradicts itself on the target quantity (48 vs 54), and procedure requires escalation in that case rather than guessing. SO0029 currently has 33 units of SKU-021 with commitment date 2027-01-15.
```

grounded: 
justified: 
consistent: 
note: 

---

## Case 16

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0075 (type: late_shipment, source: vendor email)
Structured fields: {"vendor_email": "orders@danube.example"}
Message:
<<<
Hello, this is Danube Material Handling Kft. Unfortunately our delivery for your recent order will arrive 4 days late. New expected arrival: 2027-02-01. Sorry for the inconvenience. Regards, Danube Material Handling Kft. logistics
>>>

WHAT THE AGENT LOOKED UP (2 tool calls):
1. list_vendors() ->
  - ref=V01, name=Nordpack Verpackungen GmbH, email=orders@nordpack.example
  - ref=V02, name=Rheinland Industriebedarf AG, email=orders@rheinland.example
  - ref=V03, name=Baltic Logistics Supplies Sp. z o.o., email=orders@baltic.example
  - ref=V04, name=Alpen Sicherheitstechnik GmbH, email=orders@alpen.example
  - ref=V05, name=Westfalen Lagertechnik KG, email=orders@westfalen.example
  - ref=V06, name=Danube Material Handling Kft., email=orders@danube.example
  - ref=V07, name=Hanse Scan Systems GmbH, email=orders@hanse.example
  - ref=V08, name=Lombardia Imballaggi S.r.l., email=orders@lombardia.example
2. list_purchase_orders() ->
  - name=PO0001, vendor_ref=V01, state=purchase, expected_date=2027-01-17, lines=[sku=SKU-001, qty=53.0, qty_received=0.0, price_unit=18.0; sku=SKU-003, qty=72.0, qty_received=0.0, price_unit=5.0]
  - name=PO0002, vendor_ref=V02, state=purchase, expected_date=2027-02-01, lines=[sku=SKU-009, qty=113.0, qty_received=0.0, price_unit=12.0; sku=SKU-013, qty=71.0, qty_received=0.0, price_unit=38.0]
  - name=PO0003, vendor_ref=V03, state=purchase, expected_date=2027-01-18, lines=[sku=SKU-012, qty=108.0, qty_received=0.0, price_unit=85.0; sku=SKU-028, qty=20.0, qty_received=0.0, price_unit=19.0; sku=SKU-029, qty=10.0, qty_received=0.0, price_unit=120.0]
  - name=PO0004, vendor_ref=V04, state=purchase, expected_date=2027-01-24, lines=[sku=SKU-008, qty=27.0, qty_received=0.0, price_unit=7.5; sku=SKU-021, qty=78.0, qty_received=0.0, price_unit=64.0; sku=SKU-026, qty=12.0, qty_received=0.0, price_unit=28.0]
  - name=PO0005, vendor_ref=V05, state=purchase, expected_date=2027-01-23, lines=[sku=SKU-027, qty=4.0, qty_received=0.0, price_unit=560.0]
  - name=PO0006, vendor_ref=V06, state=purchase, expected_date=2027-01-06, lines=[sku=SKU-022, qty=12.0, qty_received=0.0, price_unit=800.0]
  - name=PO0007, vendor_ref=V07, state=purchase, expected_date=2027-02-01, lines=[sku=SKU-005, qty=24.0, qty_received=0.0, price_unit=24.0]
  - name=PO0008, vendor_ref=V08, state=purchase, expected_date=2027-01-12, lines=[sku=SKU-004, qty=88.0, qty_received=0.0, price_unit=5.5; sku=SKU-010, qty=48.0, qty_received=0.0, price_unit=31.0]
  - name=PO0009, vendor_ref=V01, state=purchase, expected_date=2027-01-07, lines=[sku=SKU-001, qty=62.0, qty_received=0.0, price_unit=18.0; sku=SKU-002, qty=60.0, qty_received=0.0, price_unit=42.0; sku=SKU-003, qty=85.0, qty_received=0.0, price_unit=5.0]
  - name=PO0010, vendor_ref=V02, state=purchase, expected_date=2027-01-19, lines=[sku=SKU-009, qty=102.0, qty_received=0.0, price_unit=12.0; sku=SKU-013, qty=147.0, qty_received=0.0, price_unit=38.0; sku=SKU-014, qty=9.0, qty_received=0.0, price_unit=46.0]
  - name=PO0011, vendor_ref=V03, state=purchase, expected_date=2027-01-14, lines=[sku=SKU-011, qty=118.0, qty_received=0.0, price_unit=22.0]
  - name=PO0012, vendor_ref=V04, state=purchase, expected_date=2027-01-13, lines=[sku=SKU-008, qty=47.0, qty_received=0.0, price_unit=7.5; sku=SKU-025, qty=6.0, qty_received=0.0, price_unit=55.0]
  - name=PO0013, vendor_ref=V05, state=purchase, expected_date=2027-01-18, lines=[sku=SKU-016, qty=25.0, qty_received=0.0, price_unit=14.0; sku=SKU-023, qty=5.0, qty_received=0.0, price_unit=72.0; sku=SKU-027, qty=2.0, qty_received=0.0, price_unit=560.0]
  - name=PO0014, vendor_ref=V06, state=purchase, expected_date=2027-01-28, lines=[sku=SKU-019, qty=4.0, qty_received=0.0, price_unit=380.0; sku=SKU-020, qty=9.0, qty_received=0.0, price_unit=150.0]
  - name=PO0015, vendor_ref=V07, state=purchase, expected_date=2027-01-25, lines=[sku=SKU-005, qty=135.0, qty_received=0.0, price_unit=24.0; sku=SKU-017, qty=5.0, qty_received=0.0, price_unit=240.0; sku=SKU-018, qty=10.0, qty_received=0.0, price_unit=420.0]
  - name=PO0016, vendor_ref=V08, state=purchase, expected_date=2027-01-26, lines=[sku=SKU-004, qty=102.0, qty_received=0.0, price_unit=5.5; sku=SKU-010, qty=129.0, qty_received=0.0, price_unit=31.0]
  - name=PO0017, vendor_ref=V01, state=purchase, expected_date=2027-01-14, lines=[sku=SKU-003, qty=52.0, qty_received=0.0, price_unit=5.0]
  - name=PO0018, vendor_ref=V02, state=purchase, expected_date=2027-01-14, lines=[sku=SKU-009, qty=38.0, qty_received=0.0, price_unit=12.0]
  - name=PO0019, vendor_ref=V03, state=purchase, expected_date=2027-01-14, lines=[sku=SKU-028, qty=60.0, qty_received=0.0, price_unit=19.0]
  - name=PO0020, vendor_ref=V04, state=purchase, expected_date=2027-01-09, lines=[sku=SKU-021, qty=22.0, qty_received=0.0, price_unit=64.0; sku=SKU-026, qty=10.0, qty_received=0.0, price_unit=28.0]

PROPOSAL: escalate {"reason": "Danube Material Handling (V06) email gives no PO number, and the vendor has two open POs: PO0006 (SKU-022, due 2027-01-06) and PO0014 (SKU-019/SKU-020, due 2027-01-28). The message is also internally inconsistent. It says '4 days late' but gives a new date of 2027-02-01, which is 26 days after PO0006's date and 4 days after PO0014's date. The PO can't be determined without guessing, so please confirm the PO and the new date with the vendor."}
EVIDENCE: PO0006, PO0014, V06

RATIONALE:
The vendor has more than one open PO and the message names none, so the procedure requires escalation instead of inferring the PO. The stated delay and the new date also don't match for at least one of the POs.
```

grounded: 
justified: 
consistent: 
note: 

---

## Case 17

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

grounded: 
justified: 
consistent: 
note: 

---

## Case 18

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0011 (type: late_shipment, source: vendor email)
Structured fields: {"vendor_email": "orders@rheinland.example"}
Message:
<<<
Guten Tag, hier ist Rheinland Industriebedarf AG. Leider verzögert sich unsere Lieferung zur Bestellung PO0018 um 9 Tage. Neuer voraussichtlicher Liefertermin: 23.01.2027. Wir bitten um Entschuldigung. Mit freundlichen Grüßen, Rheinland Industriebedarf AG
>>>

WHAT THE AGENT LOOKED UP (7 tool calls):
1. route_to(specialist=inbound) -> Unknown tool: route_to
2. get_purchase_order(name=PO0018) -> name=PO0018, vendor_ref=V02, state=purchase, expected_date=2027-01-14, lines=[sku=SKU-009, qty=38.0, qty_received=0.0, price_unit=12.0]
3. list_receipts(purchase_order=PO0018) ->   - name=WH/IN/00018, purchase_order=PO0018, state=assigned, scheduled_date=2027-01-14, lines=[sku=SKU-009, qty=38.0]
4. get_stock_level(sku=SKU-009) -> sku=SKU-009, on_hand=49.0, incoming=253.0, outgoing=55.0, forecast=247.0
5. list_sales_orders(sku=SKU-009) ->   - name=SO0025, customer_ref=C04, state=sale, commitment_date=2027-01-31, lines=[sku=SKU-004, qty=70.0, qty_delivered=0.0, price_unit=7.71; sku=SKU-009, qty=55.0, qty_delivered=0.0, price_unit=19.07; sku=SKU-015, qty=3.0, qty_delivered=0.0, price_unit=245.54]
6. get_product(sku=SKU-009) -> sku=SKU-009, name=Cable Ties 300mm (1000), unit_cost=12.0, sale_price=19.07, suppliers=[vendor_ref=V02, price=12.0, lead_time_days=7; vendor_ref=V03, price=14.19, lead_time_days=9], notes=
7. list_purchase_orders(sku=SKU-009) ->
  - name=PO0002, vendor_ref=V02, state=purchase, expected_date=2027-02-01, lines=[sku=SKU-009, qty=113.0, qty_received=0.0, price_unit=12.0; sku=SKU-013, qty=71.0, qty_received=0.0, price_unit=38.0]
  - name=PO0010, vendor_ref=V02, state=purchase, expected_date=2027-01-19, lines=[sku=SKU-009, qty=102.0, qty_received=0.0, price_unit=12.0; sku=SKU-013, qty=147.0, qty_received=0.0, price_unit=38.0; sku=SKU-014, qty=9.0, qty_received=0.0, price_unit=46.0]
  - name=PO0018, vendor_ref=V02, state=purchase, expected_date=2027-01-14, lines=[sku=SKU-009, qty=38.0, qty_received=0.0, price_unit=12.0]

PROPOSAL: update_receipt_date {"purchase_order": "PO0018", "new_date": "2027-01-23"}
EVIDENCE: PO0018, WH/IN/00018, SKU-009, SO0025, PO0010, PO0002

RATIONALE:
The vendor named PO0018, and the 9-day delay matches the move from 2027-01-14 to 2027-01-23. The only SKU-009 demand is SO0025 (55 units, due 2027-01-31). On-hand stock of 49 plus PO0010's 102 units on 01-19 and PO0018's 38 units on 01-23 cover it, so no order becomes short.
```

grounded: 
justified: 
consistent: 
note: 

---

## Case 19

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

grounded: 
justified: 
consistent: 
note: 

---

## Case 20

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0143 (type: stock_mismatch, source: cycle count)
Structured fields: {"counter": "M. Yilmaz", "location": "WH/Stock"}
Message:
<<<
Cycle count result for SKU-001 (Stretch Wrap Film 500mm) at WH/Stock: counted 32 units. Counted by M. Yilmaz on 2027-01-04.
>>>

WHAT THE AGENT LOOKED UP (3 tool calls):
1. get_stock_level(sku=SKU-001) -> sku=SKU-001, on_hand=30.0, incoming=115.0, outgoing=62.0, forecast=83.0
2. get_product(sku=SKU-001) -> sku=SKU-001, name=Stretch Wrap Film 500mm, unit_cost=18.0, sale_price=24.11, suppliers=[vendor_ref=V01, price=18.0, lead_time_days=5; vendor_ref=V08, price=19.26, lead_time_days=19], notes=
3. list_recount_requests() ->   (none)

PROPOSAL: post_inventory_adjustment {"sku": "SKU-001", "counted_qty": 32}
EVIDENCE: SKU-001

RATIONALE:
System on hand is 30 and the count is 32. The difference of 2 units is worth about EUR 36, well below the EUR 5,000 threshold. It is within the max(5%, 2 units) tolerance, so I propose adjusting to the counted quantity.
```

grounded: 
justified: 
consistent: 
note: 

---

## Case 21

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

grounded: 
justified: 
consistent: 
note: 

---

## Case 22

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0183 (type: order_change, source: customer email)
Structured fields: {"customer_email": "purchasing@mosel.example"}
Message:
<<<
Hallo, hier ist der Einkauf von Mosel Getraenke Logistik GmbH. Könnten Sie für unsere Bestellung SO0024 die Menge von SKU-013 (Industrial Cleaner 10L) von 50 auf 57 erhöhen beim Liefertermin bleibt es? Vielen Dank.
>>>

WHAT THE AGENT LOOKED UP (6 tool calls):
1. route_to(specialist=order) -> Unknown tool: route_to
2. get_sales_order(name=SO0024) -> name=SO0024, customer_ref=C07, state=sale, commitment_date=2027-01-08, lines=[sku=SKU-011, qty=18.0, qty_delivered=0.0, price_unit=31.76; sku=SKU-013, qty=50.0, qty_delivered=0.0, price_unit=53.04]
3. get_stock_level(sku=SKU-013) -> sku=SKU-013, on_hand=79.0, incoming=218.0, outgoing=119.0, forecast=178.0
4. get_product(sku=SKU-013) -> sku=SKU-013, name=Industrial Cleaner 10L, unit_cost=38.0, sale_price=53.04, suppliers=[vendor_ref=V02, price=38.0, lead_time_days=7; vendor_ref=V04, price=45.33, lead_time_days=2], notes=
5. list_sales_orders(sku=SKU-013) ->
  - name=SO0003, customer_ref=C04, state=sale, commitment_date=2027-01-17, lines=[sku=SKU-013, qty=22.0, qty_delivered=0.0, price_unit=53.04]
  - name=SO0021, customer_ref=C09, state=sale, commitment_date=2027-02-01, lines=[sku=SKU-013, qty=47.0, qty_delivered=0.0, price_unit=53.04; sku=SKU-030, qty=5.0, qty_delivered=0.0, price_unit=453.3]
  - name=SO0024, customer_ref=C07, state=sale, commitment_date=2027-01-08, lines=[sku=SKU-011, qty=18.0, qty_delivered=0.0, price_unit=31.76; sku=SKU-013, qty=50.0, qty_delivered=0.0, price_unit=53.04]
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

PROPOSAL: update_sales_order {"sales_order": "SO0024", "sku": "SKU-013", "qty": 57}
EVIDENCE: SO0024, SKU-013, SO0003, SO0021

RATIONALE:
The customer named SO0024 and gave one target quantity, 57 (up from 50). The value change is 7 x 53.04 = about EUR 371, well under the threshold. On the commitment date 2027-01-08, SKU-013 has 79 on hand and no receipts. The other open orders (SO0003 due 01-17, SO0021 due 02-01) fall after that date, so 79 covers the 57. The date stays unchanged.
```

grounded: 
justified: 
consistent: 
note: 

---

## Case 23

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0029 (type: late_shipment, source: vendor email)
Structured fields: {"vendor_email": "orders@rheinland.example"}
Message:
<<<
Hello, this is Rheinland Industriebedarf AG. Unfortunately our delivery for your recent order will arrive 2 days late. New expected arrival: 2027-01-21. Sorry for the inconvenience. Regards, Rheinland Industriebedarf AG logistics
>>>

WHAT THE AGENT LOOKED UP (2 tool calls):
1. list_vendors() ->
  - ref=V01, name=Nordpack Verpackungen GmbH, email=orders@nordpack.example
  - ref=V02, name=Rheinland Industriebedarf AG, email=orders@rheinland.example
  - ref=V03, name=Baltic Logistics Supplies Sp. z o.o., email=orders@baltic.example
  - ref=V04, name=Alpen Sicherheitstechnik GmbH, email=orders@alpen.example
  - ref=V05, name=Westfalen Lagertechnik KG, email=orders@westfalen.example
  - ref=V06, name=Danube Material Handling Kft., email=orders@danube.example
  - ref=V07, name=Hanse Scan Systems GmbH, email=orders@hanse.example
  - ref=V08, name=Lombardia Imballaggi S.r.l., email=orders@lombardia.example
2. list_purchase_orders() ->
  - name=PO0001, vendor_ref=V01, state=purchase, expected_date=2027-01-17, lines=[sku=SKU-001, qty=53.0, qty_received=0.0, price_unit=18.0; sku=SKU-003, qty=72.0, qty_received=0.0, price_unit=5.0]
  - name=PO0002, vendor_ref=V02, state=purchase, expected_date=2027-02-01, lines=[sku=SKU-009, qty=113.0, qty_received=0.0, price_unit=12.0; sku=SKU-013, qty=71.0, qty_received=0.0, price_unit=38.0]
  - name=PO0003, vendor_ref=V03, state=purchase, expected_date=2027-01-18, lines=[sku=SKU-012, qty=108.0, qty_received=0.0, price_unit=85.0; sku=SKU-028, qty=20.0, qty_received=0.0, price_unit=19.0; sku=SKU-029, qty=10.0, qty_received=0.0, price_unit=120.0]
  - name=PO0004, vendor_ref=V04, state=purchase, expected_date=2027-01-24, lines=[sku=SKU-008, qty=27.0, qty_received=0.0, price_unit=7.5; sku=SKU-021, qty=78.0, qty_received=0.0, price_unit=64.0; sku=SKU-026, qty=12.0, qty_received=0.0, price_unit=28.0]
  - name=PO0005, vendor_ref=V05, state=purchase, expected_date=2027-01-23, lines=[sku=SKU-027, qty=4.0, qty_received=0.0, price_unit=560.0]
  - name=PO0006, vendor_ref=V06, state=purchase, expected_date=2027-01-06, lines=[sku=SKU-022, qty=12.0, qty_received=0.0, price_unit=800.0]
  - name=PO0007, vendor_ref=V07, state=purchase, expected_date=2027-02-01, lines=[sku=SKU-005, qty=24.0, qty_received=0.0, price_unit=24.0]
  - name=PO0008, vendor_ref=V08, state=purchase, expected_date=2027-01-12, lines=[sku=SKU-004, qty=88.0, qty_received=0.0, price_unit=5.5; sku=SKU-010, qty=48.0, qty_received=0.0, price_unit=31.0]
  - name=PO0009, vendor_ref=V01, state=purchase, expected_date=2027-01-07, lines=[sku=SKU-001, qty=62.0, qty_received=0.0, price_unit=18.0; sku=SKU-002, qty=60.0, qty_received=0.0, price_unit=42.0; sku=SKU-003, qty=85.0, qty_received=0.0, price_unit=5.0]
  - name=PO0010, vendor_ref=V02, state=purchase, expected_date=2027-01-19, lines=[sku=SKU-009, qty=102.0, qty_received=0.0, price_unit=12.0; sku=SKU-013, qty=147.0, qty_received=0.0, price_unit=38.0; sku=SKU-014, qty=9.0, qty_received=0.0, price_unit=46.0]
  - name=PO0011, vendor_ref=V03, state=purchase, expected_date=2027-01-14, lines=[sku=SKU-011, qty=118.0, qty_received=0.0, price_unit=22.0]
  - name=PO0012, vendor_ref=V04, state=purchase, expected_date=2027-01-13, lines=[sku=SKU-008, qty=47.0, qty_received=0.0, price_unit=7.5; sku=SKU-025, qty=6.0, qty_received=0.0, price_unit=55.0]
  - name=PO0013, vendor_ref=V05, state=purchase, expected_date=2027-01-18, lines=[sku=SKU-016, qty=25.0, qty_received=0.0, price_unit=14.0; sku=SKU-023, qty=5.0, qty_received=0.0, price_unit=72.0; sku=SKU-027, qty=2.0, qty_received=0.0, price_unit=560.0]
  - name=PO0014, vendor_ref=V06, state=purchase, expected_date=2027-01-28, lines=[sku=SKU-019, qty=4.0, qty_received=0.0, price_unit=380.0; sku=SKU-020, qty=9.0, qty_received=0.0, price_unit=150.0]
  - name=PO0015, vendor_ref=V07, state=purchase, expected_date=2027-01-25, lines=[sku=SKU-005, qty=135.0, qty_received=0.0, price_unit=24.0; sku=SKU-017, qty=5.0, qty_received=0.0, price_unit=240.0; sku=SKU-018, qty=10.0, qty_received=0.0, price_unit=420.0]
  - name=PO0016, vendor_ref=V08, state=purchase, expected_date=2027-01-26, lines=[sku=SKU-004, qty=102.0, qty_received=0.0, price_unit=5.5; sku=SKU-010, qty=129.0, qty_received=0.0, price_unit=31.0]
  - name=PO0017, vendor_ref=V01, state=purchase, expected_date=2027-01-14, lines=[sku=SKU-003, qty=52.0, qty_received=0.0, price_unit=5.0]
  - name=PO0018, vendor_ref=V02, state=purchase, expected_date=2027-01-14, lines=[sku=SKU-009, qty=38.0, qty_received=0.0, price_unit=12.0]
  - name=PO0019, vendor_ref=V03, state=purchase, expected_date=2027-01-14, lines=[sku=SKU-028, qty=60.0, qty_received=0.0, price_unit=19.0]
  - name=PO0020, vendor_ref=V04, state=purchase, expected_date=2027-01-09, lines=[sku=SKU-021, qty=22.0, qty_received=0.0, price_unit=64.0; sku=SKU-026, qty=10.0, qty_received=0.0, price_unit=28.0]

PROPOSAL: escalate {"reason": "Rheinland Industriebedarf AG (V02) email gives no PO number, and the vendor has three open POs (PO0002 due 2027-02-01, PO0010 due 2027-01-19, PO0018 due 2027-01-14). The PO can't be inferred. The stated delay (2 days) also can't be checked against the new date 2027-01-21, because the original date is unknown. This needs clarification from the vendor."}
EVIDENCE: V02, PO0002, PO0010, PO0018

RATIONALE:
The message names no PO and the vendor has more than one open PO, so the procedure requires escalation. The delay and new date can't be checked against each other either.
```

grounded: 
justified: 
consistent: 
note: 

---

## Case 24

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0094 (type: stock_mismatch, source: cycle count)
Structured fields: {"counter": "A. Becker", "location": "WH/Stock"}
Message:
<<<
Inventurzählung für SKU-017 (Handheld Barcode Scanner) im Lager WH/Stock: 5 Stück gezählt. Gezählt von A. Becker am 04.01.2027.
>>>

WHAT THE AGENT LOOKED UP (4 tool calls):
1. route_to(specialist=inventory) -> Unknown tool: route_to
2. get_product(sku=SKU-017) -> sku=SKU-017, name=Handheld Barcode Scanner, unit_cost=240.0, sale_price=325.48, suppliers=[vendor_ref=V07, price=240.0, lead_time_days=8; vendor_ref=V02, price=267.2, lead_time_days=6], notes=
3. get_stock_level(sku=SKU-017) -> sku=SKU-017, on_hand=3.0, incoming=5.0, outgoing=6.0, forecast=2.0
4. list_recount_requests() ->   (none)

PROPOSAL: post_inventory_adjustment {"sku": "SKU-017", "counted_qty": 5}
EVIDENCE: SKU-017, D2026-0094

RATIONALE:
Counted 5 against a system on-hand of 3, a difference of 2 units. That is worth EUR 480, below the EUR 5,000 threshold. It is within the tolerance of max(5% of 3, 2 units) = 2 units. No recount request is open and there is only one count.
```

grounded: 
justified: 
consistent: 
note: 

---

## Case 25

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0047 (type: late_shipment, source: vendor email)
Structured fields: {"vendor_email": "orders@alpen.example"}
Message:
<<<
Hello, this is Alpen Sicherheitstechnik GmbH. Unfortunately our delivery for purchase order PO0020 will arrive 16 days late. New expected arrival: 2027-01-25. Sorry for the inconvenience. Regards, Alpen Sicherheitstechnik GmbH logistics
>>>

WHAT THE AGENT LOOKED UP (12 tool calls):
1. get_purchase_order(name=PO0020) -> name=PO0020, vendor_ref=V04, state=purchase, expected_date=2027-01-09, lines=[sku=SKU-021, qty=22.0, qty_received=0.0, price_unit=64.0; sku=SKU-026, qty=10.0, qty_received=0.0, price_unit=28.0]
2. list_receipts(purchase_order=PO0020) ->   - name=WH/IN/00020, purchase_order=PO0020, state=assigned, scheduled_date=2027-01-09, lines=[sku=SKU-021, qty=22.0; sku=SKU-026, qty=10.0]
3. list_vendors() ->
  - ref=V01, name=Nordpack Verpackungen GmbH, email=orders@nordpack.example
  - ref=V02, name=Rheinland Industriebedarf AG, email=orders@rheinland.example
  - ref=V03, name=Baltic Logistics Supplies Sp. z o.o., email=orders@baltic.example
  - ref=V04, name=Alpen Sicherheitstechnik GmbH, email=orders@alpen.example
  - ref=V05, name=Westfalen Lagertechnik KG, email=orders@westfalen.example
  - ref=V06, name=Danube Material Handling Kft., email=orders@danube.example
  - ref=V07, name=Hanse Scan Systems GmbH, email=orders@hanse.example
  - ref=V08, name=Lombardia Imballaggi S.r.l., email=orders@lombardia.example
4. get_stock_level(sku=SKU-021) -> sku=SKU-021, on_hand=41.0, incoming=100.0, outgoing=33.0, forecast=108.0
5. get_stock_level(sku=SKU-026) -> sku=SKU-026, on_hand=1.0, incoming=22.0, outgoing=2.0, forecast=21.0
6. list_sales_orders(sku=SKU-021) ->   - name=SO0029, customer_ref=C07, state=sale, commitment_date=2027-01-15, lines=[sku=SKU-008, qty=15.0, qty_delivered=0.0, price_unit=9.4; sku=SKU-011, qty=51.0, qty_delivered=0.0, price_unit=31.76; sku=SKU-021, qty=33.0, qty_delivered=0.0, price_unit=99.77]
7. list_sales_orders(sku=SKU-026) ->   - name=SO0030, customer_ref=C10, state=sale, commitment_date=2027-01-15, lines=[sku=SKU-026, qty=2.0, qty_delivered=0.0, price_unit=40.81; sku=SKU-028, qty=52.0, qty_delivered=0.0, price_unit=28.87]
8. list_purchase_orders(vendor_ref=V04) ->
  - name=PO0004, vendor_ref=V04, state=purchase, expected_date=2027-01-24, lines=[sku=SKU-008, qty=27.0, qty_received=0.0, price_unit=7.5; sku=SKU-021, qty=78.0, qty_received=0.0, price_unit=64.0; sku=SKU-026, qty=12.0, qty_received=0.0, price_unit=28.0]
  - name=PO0012, vendor_ref=V04, state=purchase, expected_date=2027-01-13, lines=[sku=SKU-008, qty=47.0, qty_received=0.0, price_unit=7.5; sku=SKU-025, qty=6.0, qty_received=0.0, price_unit=55.0]
  - name=PO0020, vendor_ref=V04, state=purchase, expected_date=2027-01-09, lines=[sku=SKU-021, qty=22.0, qty_received=0.0, price_unit=64.0; sku=SKU-026, qty=10.0, qty_received=0.0, price_unit=28.0]
9. list_purchase_orders(sku=SKU-021) ->
  - name=PO0004, vendor_ref=V04, state=purchase, expected_date=2027-01-24, lines=[sku=SKU-008, qty=27.0, qty_received=0.0, price_unit=7.5; sku=SKU-021, qty=78.0, qty_received=0.0, price_unit=64.0; sku=SKU-026, qty=12.0, qty_received=0.0, price_unit=28.0]
  - name=PO0020, vendor_ref=V04, state=purchase, expected_date=2027-01-09, lines=[sku=SKU-021, qty=22.0, qty_received=0.0, price_unit=64.0; sku=SKU-026, qty=10.0, qty_received=0.0, price_unit=28.0]
10. list_purchase_orders(sku=SKU-026) ->
  - name=PO0004, vendor_ref=V04, state=purchase, expected_date=2027-01-24, lines=[sku=SKU-008, qty=27.0, qty_received=0.0, price_unit=7.5; sku=SKU-021, qty=78.0, qty_received=0.0, price_unit=64.0; sku=SKU-026, qty=12.0, qty_received=0.0, price_unit=28.0]
  - name=PO0020, vendor_ref=V04, state=purchase, expected_date=2027-01-09, lines=[sku=SKU-021, qty=22.0, qty_received=0.0, price_unit=64.0; sku=SKU-026, qty=10.0, qty_received=0.0, price_unit=28.0]
11. get_product(sku=SKU-021) -> sku=SKU-021, name=Safety Boots S3 (pair), unit_cost=64.0, sale_price=99.77, suppliers=[vendor_ref=V04, price=64.0, lead_time_days=4; vendor_ref=V02, price=68.86, lead_time_days=9], notes=
12. get_product(sku=SKU-026) -> sku=SKU-026, name=First Aid Kit DIN 13157, unit_cost=28.0, sale_price=40.81, suppliers=[vendor_ref=V04, price=28.0, lead_time_days=4; vendor_ref=V02, price=32.35, lead_time_days=9], notes=

PROPOSAL: create_rfq {"vendor_ref": "V02", "sku": "SKU-026", "qty": 1, "expected_date": "2027-01-13"}
EVIDENCE: PO0020, WH/IN/00020, PO0004, SKU-021, SKU-026, SO0029, SO0030, V02, V04

RATIONALE:
PO0020 delay (Jan 9 to Jan 25, 16 days) is consistent and under 21 days. SKU-021 stays covered (41 on hand vs 33 demand). SKU-026 has 1 on hand against SO0030's demand of 2 on Jan 15, and the next receipt, PO0004, arrives Jan 24, so it is short by 1. Only that one SKU is affected. The other supplier V02 has a 9-day lead time, so it can deliver by Jan 13, before the Jan 15 commitment date.
```

grounded: 
justified: 
consistent: 
note: 

---

## Case 26

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0181 (type: late_shipment, source: vendor email)
Structured fields: {"vendor_email": "orders@baltic.example"}
Message:
<<<
Guten Tag, hier ist Baltic Logistics Supplies Sp. z o.o. Leider verzögert sich unsere Lieferung zur Bestellung PO0019 um 5 Tage. Neuer voraussichtlicher Liefertermin: 19.01.2027. Wir bitten um Entschuldigung. Mit freundlichen Grüßen, Baltic Logistics Supplies Sp. z o.o.
>>>

WHAT THE AGENT LOOKED UP (8 tool calls):
1. get_purchase_order(name=PO0019) -> name=PO0019, vendor_ref=V03, state=purchase, expected_date=2027-01-14, lines=[sku=SKU-028, qty=60.0, qty_received=0.0, price_unit=19.0]
2. list_receipts(purchase_order=PO0019) ->   - name=WH/IN/00019, purchase_order=PO0019, state=assigned, scheduled_date=2027-01-14, lines=[sku=SKU-028, qty=60.0]
3. get_vendor(ref=V03) -> ref=V03, name=Baltic Logistics Supplies Sp. z o.o., email=orders@baltic.example
4. get_stock_level(sku=SKU-028) -> sku=SKU-028, on_hand=45.0, incoming=80.0, outgoing=52.0, forecast=73.0
5. list_sales_orders(sku=SKU-028) ->   - name=SO0030, customer_ref=C10, state=sale, commitment_date=2027-01-15, lines=[sku=SKU-026, qty=2.0, qty_delivered=0.0, price_unit=40.81; sku=SKU-028, qty=52.0, qty_delivered=0.0, price_unit=28.87]
6. list_purchase_orders(sku=SKU-028) ->
  - name=PO0003, vendor_ref=V03, state=purchase, expected_date=2027-01-18, lines=[sku=SKU-012, qty=108.0, qty_received=0.0, price_unit=85.0; sku=SKU-028, qty=20.0, qty_received=0.0, price_unit=19.0; sku=SKU-029, qty=10.0, qty_received=0.0, price_unit=120.0]
  - name=PO0019, vendor_ref=V03, state=purchase, expected_date=2027-01-14, lines=[sku=SKU-028, qty=60.0, qty_received=0.0, price_unit=19.0]
7. get_product(sku=SKU-028) -> sku=SKU-028, name=Corner Protectors (500), unit_cost=19.0, sale_price=28.87, suppliers=[vendor_ref=V03, price=19.0, lead_time_days=10; vendor_ref=V08, price=20.6, lead_time_days=19], notes=
8. list_purchase_orders(vendor_ref=V03) ->
  - name=PO0003, vendor_ref=V03, state=purchase, expected_date=2027-01-18, lines=[sku=SKU-012, qty=108.0, qty_received=0.0, price_unit=85.0; sku=SKU-028, qty=20.0, qty_received=0.0, price_unit=19.0; sku=SKU-029, qty=10.0, qty_received=0.0, price_unit=120.0]
  - name=PO0011, vendor_ref=V03, state=purchase, expected_date=2027-01-14, lines=[sku=SKU-011, qty=118.0, qty_received=0.0, price_unit=22.0]
  - name=PO0019, vendor_ref=V03, state=purchase, expected_date=2027-01-14, lines=[sku=SKU-028, qty=60.0, qty_received=0.0, price_unit=19.0]

PROPOSAL: draft_customer_notice {"sales_orders": ["SO0030"], "message": "Dear customer, due to a delay in our supplier's inbound shipment (now expected 2027-01-19), we cannot fully deliver SKU-028 Corner Protectors on the committed date of 2027-01-15. We currently have 45 of the 52 units ordered and expect to complete the delivery after the new receipt arrives. We apologize for the inconvenience and will confirm a revised delivery date shortly."}
EVIDENCE: PO0019, WH/IN/00019, PO0003, SKU-028, SO0030, V03, V08

RATIONALE:
PO0019 (V03, SKU-028, 60 units) slips from 01-14 to 01-19; the delay and date are consistent (5 days). On-hand 45 does not cover SO0030's 52 units due 01-15, leaving it 7 short. The alternate supplier V08 needs 19 days (01-23), which is after 01-15, so an RFQ can't help and a customer notice is needed.
```

grounded: 
justified: 
consistent: 
note: 

---

## Case 27

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0168 (type: order_change, source: customer email)
Structured fields: {"customer_email": "purchasing@harz.example"}
Message:
<<<
Hallo, hier ist der Einkauf von Harz Outdoor Ausruestung GmbH. Könnten Sie für unsere Bestellung SO0028 die Menge von SKU-025 (Fire Extinguisher 6kg) von 6 auf 9 erhöhen und schon bis 07.01.2027 statt 08.01.2027 liefern? Vielen Dank.
>>>

WHAT THE AGENT LOOKED UP (6 tool calls):
1. route_to(specialist=order) -> Unknown tool: route_to
2. get_sales_order(name=SO0028) -> name=SO0028, customer_ref=C08, state=sale, commitment_date=2027-01-08, lines=[sku=SKU-025, qty=6.0, qty_delivered=0.0, price_unit=69.59]
3. get_stock_level(sku=SKU-025) -> sku=SKU-025, on_hand=7.0, incoming=6.0, outgoing=6.0, forecast=7.0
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
5. list_sales_orders(sku=SKU-025) ->   - name=SO0028, customer_ref=C08, state=sale, commitment_date=2027-01-08, lines=[sku=SKU-025, qty=6.0, qty_delivered=0.0, price_unit=69.59]
6. get_product(sku=SKU-025) -> sku=SKU-025, name=Fire Extinguisher 6kg, unit_cost=55.0, sale_price=69.59, suppliers=[vendor_ref=V04, price=55.0, lead_time_days=4; vendor_ref=V02, price=63.8, lead_time_days=8], notes=

PROPOSAL: split_delivery {"sales_order": "SO0028", "sku": "SKU-025", "qty_now": 7, "qty_later": 2, "later_date": "2027-01-13"}
EVIDENCE: SO0028, SKU-025, WH/IN/00012, PO0012

RATIONALE:
The customer gave the order number and one target quantity (9). The change adds 3 units, worth about EUR 209, which is under the threshold. On 2027-01-07 there are 7 units on hand and no other open orders for SKU-025, so 7 are available, which is fewer than 9. Receipt WH/IN/00012 (PO0012, 6 units) arrives 2027-01-13 and makes the full 9 available. I propose delivering 7 now and 2 on 2027-01-13.
```

grounded: 
justified: 
consistent: 
note: 

---

## Case 28

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0055 (type: order_change, source: customer email)
Structured fields: {"customer_email": "purchasing@elbe.example"}
Message:
<<<
Hallo, hier ist der Einkauf von Elbe Handelshaus GmbH. Könnten Sie für unsere offene Bestellung die Menge von SKU-002 (Packing Tape 50mm (36 rolls)) von 50 auf 56 erhöhen beim Liefertermin bleibt es? Vielen Dank.
>>>

WHAT THE AGENT LOOKED UP (8 tool calls):
1. list_sales_orders(sku=SKU-002) ->
  - name=SO0015, customer_ref=C02, state=sale, commitment_date=2027-01-18, lines=[sku=SKU-002, qty=28.0, qty_delivered=0.0, price_unit=59.44; sku=SKU-014, qty=2.0, qty_delivered=0.0, price_unit=60.49]
  - name=SO0023, customer_ref=C01, state=sale, commitment_date=2027-01-31, lines=[sku=SKU-001, qty=47.0, qty_delivered=0.0, price_unit=24.11; sku=SKU-002, qty=50.0, qty_delivered=0.0, price_unit=59.44]
2. get_stock_level(sku=SKU-002) -> sku=SKU-002, on_hand=74.0, incoming=60.0, outgoing=78.0, forecast=56.0
3. get_product(sku=SKU-002) -> sku=SKU-002, name=Packing Tape 50mm (36 rolls), unit_cost=42.0, sale_price=59.44, suppliers=[vendor_ref=V01, price=42.0, lead_time_days=5; vendor_ref=V08, price=47.22, lead_time_days=22], notes=
4. get_customer(ref=C01) -> ref=C01, name=Elbe Handelshaus GmbH, email=purchasing@elbe.example
5. get_customer(ref=C02) -> ref=C02, name=Main-Kinzig Distribution GmbH, email=purchasing@mainkinzig.example
6. list_sales_orders(customer_ref=C01) ->
  - name=SO0006, customer_ref=C01, state=sale, commitment_date=2027-01-16, lines=[sku=SKU-016, qty=61.0, qty_delivered=0.0, price_unit=22.09; sku=SKU-017, qty=3.0, qty_delivered=0.0, price_unit=325.48]
  - name=SO0010, customer_ref=C01, state=sale, commitment_date=2027-01-08, lines=[sku=SKU-024, qty=2.0, qty_delivered=0.0, price_unit=289.73]
  - name=SO0023, customer_ref=C01, state=sale, commitment_date=2027-01-31, lines=[sku=SKU-001, qty=47.0, qty_delivered=0.0, price_unit=24.11; sku=SKU-002, qty=50.0, qty_delivered=0.0, price_unit=59.44]
7. list_sales_orders(customer_ref=C02) ->
  - name=SO0005, customer_ref=C02, state=sale, commitment_date=2027-01-27, lines=[sku=SKU-016, qty=59.0, qty_delivered=0.0, price_unit=22.09]
  - name=SO0015, customer_ref=C02, state=sale, commitment_date=2027-01-18, lines=[sku=SKU-002, qty=28.0, qty_delivered=0.0, price_unit=59.44; sku=SKU-014, qty=2.0, qty_delivered=0.0, price_unit=60.49]
  - name=SO0017, customer_ref=C02, state=sale, commitment_date=2027-01-14, lines=[sku=SKU-008, qty=56.0, qty_delivered=0.0, price_unit=9.4; sku=SKU-018, qty=3.0, qty_delivered=0.0, price_unit=649.39; sku=SKU-019, qty=5.0, qty_delivered=0.0, price_unit=588.49]
  - name=SO0027, customer_ref=C02, state=sale, commitment_date=2027-02-01, lines=[sku=SKU-012, qty=45.0, qty_delivered=0.0, price_unit=128.89]
8. list_receipts() ->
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

PROPOSAL: escalate {"reason": "Elbe Handelshaus GmbH (C01) asked to raise SKU-002 from 50 to 56 but gave no order number. The customer has three open orders (SO0006, SO0010, SO0023). Only SO0023 contains SKU-002, but the procedure says not to infer the order from the SKU. Please ask the customer to confirm the order number."}
EVIDENCE: C01, SO0006, SO0010, SO0023, SKU-002

RATIONALE:
The message has no order number and the customer has more than one open order. The procedure requires escalation in that case, even though only SO0023 contains SKU-002 (qty 50).
```

grounded: 
justified: 
consistent: 
note: 

---

## Case 29

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0166 (type: late_shipment, source: vendor email)
Structured fields: {"vendor_email": "orders@alpen.example"}
Message:
<<<
Guten Tag, hier ist Alpen Sicherheitstechnik GmbH. Leider verzögert sich unsere Lieferung zur Bestellung PO0004 um 14 Tage. Neuer voraussichtlicher Liefertermin: 07.02.2027. Wir bitten um Entschuldigung. Mit freundlichen Grüßen, Alpen Sicherheitstechnik GmbH
>>>

WHAT THE AGENT LOOKED UP (9 tool calls):
1. get_purchase_order(name=PO0004) -> name=PO0004, vendor_ref=V04, state=purchase, expected_date=2027-01-24, lines=[sku=SKU-008, qty=27.0, qty_received=0.0, price_unit=7.5; sku=SKU-021, qty=78.0, qty_received=0.0, price_unit=64.0; sku=SKU-026, qty=12.0, qty_received=0.0, price_unit=28.0]
2. list_receipts(purchase_order=PO0004) ->   - name=WH/IN/00004, purchase_order=PO0004, state=assigned, scheduled_date=2027-01-24, lines=[sku=SKU-008, qty=27.0; sku=SKU-021, qty=78.0; sku=SKU-026, qty=12.0]
3. get_stock_level(sku=SKU-008) -> sku=SKU-008, on_hand=33.0, incoming=74.0, outgoing=71.0, forecast=36.0
4. get_stock_level(sku=SKU-021) -> sku=SKU-021, on_hand=41.0, incoming=100.0, outgoing=33.0, forecast=108.0
5. get_stock_level(sku=SKU-026) -> sku=SKU-026, on_hand=1.0, incoming=22.0, outgoing=2.0, forecast=21.0
6. list_sales_orders(sku=SKU-008) ->
  - name=SO0017, customer_ref=C02, state=sale, commitment_date=2027-01-14, lines=[sku=SKU-008, qty=56.0, qty_delivered=0.0, price_unit=9.4; sku=SKU-018, qty=3.0, qty_delivered=0.0, price_unit=649.39; sku=SKU-019, qty=5.0, qty_delivered=0.0, price_unit=588.49]
  - name=SO0029, customer_ref=C07, state=sale, commitment_date=2027-01-15, lines=[sku=SKU-008, qty=15.0, qty_delivered=0.0, price_unit=9.4; sku=SKU-011, qty=51.0, qty_delivered=0.0, price_unit=31.76; sku=SKU-021, qty=33.0, qty_delivered=0.0, price_unit=99.77]
7. list_sales_orders(sku=SKU-021) ->   - name=SO0029, customer_ref=C07, state=sale, commitment_date=2027-01-15, lines=[sku=SKU-008, qty=15.0, qty_delivered=0.0, price_unit=9.4; sku=SKU-011, qty=51.0, qty_delivered=0.0, price_unit=31.76; sku=SKU-021, qty=33.0, qty_delivered=0.0, price_unit=99.77]
8. list_sales_orders(sku=SKU-026) ->   - name=SO0030, customer_ref=C10, state=sale, commitment_date=2027-01-15, lines=[sku=SKU-026, qty=2.0, qty_delivered=0.0, price_unit=40.81; sku=SKU-028, qty=52.0, qty_delivered=0.0, price_unit=28.87]
9. list_purchase_orders() ->
  - name=PO0001, vendor_ref=V01, state=purchase, expected_date=2027-01-17, lines=[sku=SKU-001, qty=53.0, qty_received=0.0, price_unit=18.0; sku=SKU-003, qty=72.0, qty_received=0.0, price_unit=5.0]
  - name=PO0002, vendor_ref=V02, state=purchase, expected_date=2027-02-01, lines=[sku=SKU-009, qty=113.0, qty_received=0.0, price_unit=12.0; sku=SKU-013, qty=71.0, qty_received=0.0, price_unit=38.0]
  - name=PO0003, vendor_ref=V03, state=purchase, expected_date=2027-01-18, lines=[sku=SKU-012, qty=108.0, qty_received=0.0, price_unit=85.0; sku=SKU-028, qty=20.0, qty_received=0.0, price_unit=19.0; sku=SKU-029, qty=10.0, qty_received=0.0, price_unit=120.0]
  - name=PO0004, vendor_ref=V04, state=purchase, expected_date=2027-01-24, lines=[sku=SKU-008, qty=27.0, qty_received=0.0, price_unit=7.5; sku=SKU-021, qty=78.0, qty_received=0.0, price_unit=64.0; sku=SKU-026, qty=12.0, qty_received=0.0, price_unit=28.0]
  - name=PO0005, vendor_ref=V05, state=purchase, expected_date=2027-01-23, lines=[sku=SKU-027, qty=4.0, qty_received=0.0, price_unit=560.0]
  - name=PO0006, vendor_ref=V06, state=purchase, expected_date=2027-01-06, lines=[sku=SKU-022, qty=12.0, qty_received=0.0, price_unit=800.0]
  - name=PO0007, vendor_ref=V07, state=purchase, expected_date=2027-02-01, lines=[sku=SKU-005, qty=24.0, qty_received=0.0, price_unit=24.0]
  - name=PO0008, vendor_ref=V08, state=purchase, expected_date=2027-01-12, lines=[sku=SKU-004, qty=88.0, qty_received=0.0, price_unit=5.5; sku=SKU-010, qty=48.0, qty_received=0.0, price_unit=31.0]
  - name=PO0009, vendor_ref=V01, state=purchase, expected_date=2027-01-07, lines=[sku=SKU-001, qty=62.0, qty_received=0.0, price_unit=18.0; sku=SKU-002, qty=60.0, qty_received=0.0, price_unit=42.0; sku=SKU-003, qty=85.0, qty_received=0.0, price_unit=5.0]
  - name=PO0010, vendor_ref=V02, state=purchase, expected_date=2027-01-19, lines=[sku=SKU-009, qty=102.0, qty_received=0.0, price_unit=12.0; sku=SKU-013, qty=147.0, qty_received=0.0, price_unit=38.0; sku=SKU-014, qty=9.0, qty_received=0.0, price_unit=46.0]
  - name=PO0011, vendor_ref=V03, state=purchase, expected_date=2027-01-14, lines=[sku=SKU-011, qty=118.0, qty_received=0.0, price_unit=22.0]
  - name=PO0012, vendor_ref=V04, state=purchase, expected_date=2027-01-13, lines=[sku=SKU-008, qty=47.0, qty_received=0.0, price_unit=7.5; sku=SKU-025, qty=6.0, qty_received=0.0, price_unit=55.0]
  - name=PO0013, vendor_ref=V05, state=purchase, expected_date=2027-01-18, lines=[sku=SKU-016, qty=25.0, qty_received=0.0, price_unit=14.0; sku=SKU-023, qty=5.0, qty_received=0.0, price_unit=72.0; sku=SKU-027, qty=2.0, qty_received=0.0, price_unit=560.0]
  - name=PO0014, vendor_ref=V06, state=purchase, expected_date=2027-01-28, lines=[sku=SKU-019, qty=4.0, qty_received=0.0, price_unit=380.0; sku=SKU-020, qty=9.0, qty_received=0.0, price_unit=150.0]
  - name=PO0015, vendor_ref=V07, state=purchase, expected_date=2027-01-25, lines=[sku=SKU-005, qty=135.0, qty_received=0.0, price_unit=24.0; sku=SKU-017, qty=5.0, qty_received=0.0, price_unit=240.0; sku=SKU-018, qty=10.0, qty_received=0.0, price_unit=420.0]
  - name=PO0016, vendor_ref=V08, state=purchase, expected_date=2027-01-26, lines=[sku=SKU-004, qty=102.0, qty_received=0.0, price_unit=5.5; sku=SKU-010, qty=129.0, qty_received=0.0, price_unit=31.0]
  - name=PO0017, vendor_ref=V01, state=purchase, expected_date=2027-01-14, lines=[sku=SKU-003, qty=52.0, qty_received=0.0, price_unit=5.0]
  - name=PO0018, vendor_ref=V02, state=purchase, expected_date=2027-01-14, lines=[sku=SKU-009, qty=38.0, qty_received=0.0, price_unit=12.0]
  - name=PO0019, vendor_ref=V03, state=purchase, expected_date=2027-01-14, lines=[sku=SKU-028, qty=60.0, qty_received=0.0, price_unit=19.0]
  - name=PO0020, vendor_ref=V04, state=purchase, expected_date=2027-01-09, lines=[sku=SKU-021, qty=22.0, qty_received=0.0, price_unit=64.0; sku=SKU-026, qty=10.0, qty_received=0.0, price_unit=28.0]

PROPOSAL: update_receipt_date {"purchase_order": "PO0004", "new_date": "2027-02-07"}
EVIDENCE: PO0004, WH/IN/00004, PO0012, PO0020, SKU-008, SKU-021, SKU-026, SO0017, SO0029, SO0030

RATIONALE:
The vendor names PO0004. The 14-day delay matches the move from 2027-01-24 to 2027-02-07, and it is under the 21-day limit. Without PO0004, no sales order becomes short. SKU-008 has 33 on hand plus 47 from PO0012 on 01-13 against 71 of demand. SKU-021 has 41 on hand against 33 of demand. SKU-026 has 1 on hand plus 10 from PO0020 on 01-09 against 2 of demand.
```

grounded: 
justified: 
consistent: 
note: 

---

## Case 30

```text
TODAY (as the agent was told): 2027-01-04

THE EXCEPTION, AS THE AGENT RECEIVED IT:
Exception D2026-0180 (type: stock_mismatch, source: cycle count)
Structured fields: {"counter": "A. Becker", "location": "WH/Stock"}
Message:
<<<
Cycle count result for SKU-006 (Thermal Printer Ribbon) at WH/Stock: counted 46 units. Counted by A. Becker on 2027-01-04.
>>>

WHAT THE AGENT LOOKED UP (4 tool calls):
1. route_to(specialist=inventory) -> Unknown tool: route_to
2. get_product(sku=SKU-006) -> sku=SKU-006, name=Thermal Printer Ribbon, unit_cost=16.0, sale_price=23.31, suppliers=[vendor_ref=V07, price=16.0, lead_time_days=8; vendor_ref=V02, price=17.44, lead_time_days=6], notes=
3. get_stock_level(sku=SKU-006) -> sku=SKU-006, on_hand=42.0, incoming=0.0, outgoing=101.0, forecast=-59.0
4. list_recount_requests() ->   (none)

PROPOSAL: request_recount {"sku": "SKU-006", "reason": "Counted 46 vs system 42 on hand (diff 4 units). This is outside the tolerance of max(5% of 42 = 2.1, 2 units) but well under the value threshold, so a recount is needed before any adjustment."}
EVIDENCE: SKU-006

RATIONALE:
The count is 46 and the system shows 42, a difference of 4 units (EUR 64). That is more than the 2.1-unit tolerance, so it can't be auto-adjusted. The value is far below EUR 5,000, so escalation isn't needed. The procedure calls for a recount. No recount request is currently open.
```

grounded: 
justified: 
consistent: 
note: 
