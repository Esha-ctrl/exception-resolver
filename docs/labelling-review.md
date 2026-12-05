# Label review (40 cases, round 2)

For each case: read the message and the facts, then decide whether the label is what
a planner following the rules in [labelling.md](labelling.md) should do.
Tick **one** box (`[x]`) and add a comment when you disagree. Save the file and tell
Claude when you are done.

**Result (2026-12-05):** the project owner reviewed all 40 cases and agreed with every label;
the verdict was given in chat and the boxes were ticked by Claude to record it.

Sample: seed 40, drawn from all 200 cases (dev and test): 3 per exception type and label action, the rest at random.
Round 1 (before the rebalance) is in [labelling-review-1.md](labelling-review-1.md).

## 1. D2026-0001 (order_change, dev)

> Hi, this is purchasing at Elbe Handelshaus GmbH. For our open order, could you change the quantity of SKU-001 (Stretch Wrap Film 500mm) from 47 to 57 and deliver by 2027-01-28 instead of 2027-01-31? Thanks.

- **Facts from the ERP / scenario:** SO0023 / SKU-001: qty 47 -> 57, new date 2027-01-28
- **Label:** `escalate` {}
- **Rule applied:** order number missing and customer has several open orders

- [x] agree
- [ ] disagree
- Comment:

## 2. D2026-0005 (order_change, dev)

> Hallo, hier ist der Einkauf von Spreewald Frischmarkt GmbH. Könnten Sie für unsere Bestellung SO0025 die Menge von SKU-004 (Corrugated Box 400x300x200) von 70 auf 104 erhöhen beim Liefertermin bleibt es? Vielen Dank.

- **Facts from the ERP / scenario:** SO0025 / SKU-004: qty 70 -> 104, date unchanged
- **Label:** `update_sales_order` {"qty": 104, "sales_order": "SO0025", "sku": "SKU-004"}
- **Rule applied:** enough stock available by the date

- [x] agree
- [ ] disagree
- Comment:

## 3. D2026-0007 (order_change, dev)

> Hallo, hier ist der Einkauf von Ostsee Sport und Freizeit GmbH. Könnten Sie für unsere Bestellung SO0002 die Menge von SKU-027 (Mobile Workstation Cart) von 5 auf 8 erhöhen und schon bis 21.01.2027 statt 25.01.2027 liefern? Vielen Dank.

- **Facts from the ERP / scenario:** SO0002 / SKU-027: qty 5 -> 8, new date 2027-01-21
- **Label:** `split_delivery` {"later_date": "2027-01-23", "qty_later": 4, "qty_now": 4, "sales_order": "SO0002", "sku": "SKU-027"}
- **Rule applied:** part available now, rest with a later receipt

- [x] agree
- [ ] disagree
- Comment:

## 4. D2026-0020 (stock_mismatch, test)

> Inventurzählung für SKU-030 (Weighing Scale 150kg) im Lager WH/Stock: 6 Stück gezählt. Gezählt von A. Becker am 04.01.2027.

- **Facts from the ERP / scenario:** SKU-030: system qty 5, counted 6; difference +1 (tolerance ±2), unit cost EUR 330.00, difference value EUR 330.00
- **Label:** `post_inventory_adjustment` {"counted_qty": 6, "sku": "SKU-030"}
- **Rule applied:** difference within tolerance

- [x] agree
- [ ] disagree
- Comment:

## 5. D2026-0024 (late_shipment, dev)

> Hello, this is Baltic Logistics Supplies Sp. z o.o. Unfortunately our delivery for purchase order PO0019 will arrive 6 days late. New expected arrival: 2027-01-20. Sorry for the inconvenience. Regards, Baltic Logistics Supplies Sp. z o.o. logistics

- **Facts from the ERP / scenario:** PO PO0019: delay 6 days, true new date 2027-01-20, date stated in message 2027-01-20
- **Label:** `draft_customer_notice` {"message": "", "sales_orders": ["SO0030"]}
- **Rule applied:** delay makes orders short and no alternative vendor can cover in time

- [x] agree
- [ ] disagree
- Comment:

## 6. D2026-0031 (order_change, dev)

> Hi, this is purchasing at Spreewald Frischmarkt GmbH. For our order SO0013, could you change the quantity of SKU-010 (Bubble Wrap Roll 1.2m) from 72 to 109 keeping the delivery date? Thanks.

- **Facts from the ERP / scenario:** SO0013 / SKU-010: qty 72 -> 109, date unchanged
- **Label:** `split_delivery` {"later_date": "2027-01-26", "qty_later": 28, "qty_now": 81, "sales_order": "SO0013", "sku": "SKU-010"}
- **Rule applied:** part available now, rest with a later receipt

- [x] agree
- [ ] disagree
- Comment:

## 7. D2026-0036 (order_change, test)

> Hallo, hier ist der Einkauf von Isar Electronics Vertrieb GmbH. Könnten Sie für unsere Bestellung SO0012 die Menge von SKU-017 (Handheld Barcode Scanner) von 3 auf 4 erhöhen und schon bis 15.01.2027 statt 17.01.2027 liefern? Vielen Dank.

- **Facts from the ERP / scenario:** SO0012 / SKU-017: qty 3 -> 4, new date 2027-01-15
- **Label:** `split_delivery` {"later_date": "2027-01-25", "qty_later": 1, "qty_now": 3, "sales_order": "SO0012", "sku": "SKU-017"}
- **Rule applied:** part available now, rest with a later receipt

- [x] agree
- [ ] disagree
- Comment:

## 8. D2026-0042 (order_change, dev)

> Hi, this is purchasing at Isar Electronics Vertrieb GmbH. For our order SO0012, could you change the quantity of SKU-020 (Platform Trolley 300kg) from 3 to 4 and deliver by 2027-01-12 instead of 2027-01-17? Thanks.

- **Facts from the ERP / scenario:** SO0012 / SKU-020: qty 3 -> 4, new date 2027-01-12
- **Label:** `split_delivery` {"later_date": "2027-01-28", "qty_later": 2, "qty_now": 2, "sales_order": "SO0012", "sku": "SKU-020"}
- **Rule applied:** part available now, rest with a later receipt

- [x] agree
- [ ] disagree
- Comment:

## 9. D2026-0045 (stock_mismatch, test)

> Cycle count result for SKU-029 (Shrink Hood Film Roll) at WH/Stock: first count 2 units, recount by a second counter 5 units. Counted by J. Nowak on 2027-01-04.

- **Facts from the ERP / scenario:** SKU-029: system qty 6, counted 2, second count 5; difference -4 (tolerance ±2), unit cost EUR 120.00, difference value EUR 480.00
- **Label:** `request_recount` {"reason": "", "sku": "SKU-029"}
- **Rule applied:** count conflicting

- [x] agree
- [ ] disagree
- Comment:

## 10. D2026-0047 (late_shipment, test)

> Hello, this is Alpen Sicherheitstechnik GmbH. Unfortunately our delivery for purchase order PO0020 will arrive 16 days late. New expected arrival: 2027-01-25. Sorry for the inconvenience. Regards, Alpen Sicherheitstechnik GmbH logistics

- **Facts from the ERP / scenario:** PO PO0020: delay 16 days, true new date 2027-01-25, date stated in message 2027-01-25
- **Label:** `create_rfq` {"expected_date": "2027-01-13", "qty": 1, "sku": "SKU-026", "vendor_ref": "V02"}
- **Rule applied:** delay makes SO0030 short; alternative vendor V02 can deliver by 2027-01-13

- [x] agree
- [ ] disagree
- Comment:

## 11. D2026-0066 (order_change, dev)

> Hallo, hier ist der Einkauf von Ruhr Kfz-Teile Handel GmbH. Könnten Sie für unsere Bestellung SO0021 die Menge von SKU-030 (Weighing Scale 150kg) von 5 auf 7 erhöhen und schon bis 29.01.2027 statt 01.02.2027 liefern? Vielen Dank.

- **Facts from the ERP / scenario:** SO0021 / SKU-030: qty 5 -> 7, new date 2027-01-29
- **Label:** `draft_decline` {"reason": "", "sales_order": "SO0021"}
- **Rule applied:** not enough stock now or from open receipts

- [x] agree
- [ ] disagree
- Comment:

## 12. D2026-0067 (late_shipment, test)

> Hello, this is Alpen Sicherheitstechnik GmbH. Unfortunately our delivery for purchase order PO0012 will arrive 5 days late. New expected arrival: 2027-01-18. Sorry for the inconvenience. Regards, Alpen Sicherheitstechnik GmbH logistics

- **Facts from the ERP / scenario:** PO PO0012: delay 5 days, true new date 2027-01-18, date stated in message 2027-01-18
- **Label:** `create_rfq` {"expected_date": "2027-01-13", "qty": 38, "sku": "SKU-008", "vendor_ref": "V02"}
- **Rule applied:** delay makes SO0017, SO0029 short; alternative vendor V02 can deliver by 2027-01-13

- [x] agree
- [ ] disagree
- Comment:

## 13. D2026-0069 (order_change, dev)

> Hi, this is purchasing at Elbe Handelshaus GmbH. For our open order, could you change the quantity of SKU-024 (Warehouse Ladder 8-step) from 2 to 3 and deliver by 2027-01-05 instead of 2027-01-08? Thanks.

- **Facts from the ERP / scenario:** SO0010 / SKU-024: qty 2 -> 3, new date 2027-01-05
- **Label:** `escalate` {}
- **Rule applied:** order number missing and customer has several open orders

- [x] agree
- [ ] disagree
- Comment:

## 14. D2026-0075 (late_shipment, test)

> Hello, this is Danube Material Handling Kft. Unfortunately our delivery for your recent order will arrive 4 days late. New expected arrival: 2027-02-01. Sorry for the inconvenience. Regards, Danube Material Handling Kft. logistics

- **Facts from the ERP / scenario:** PO PO0014: delay 4 days, true new date 2027-02-01, date stated in message 2027-02-01
- **Label:** `escalate` {}
- **Rule applied:** PO number missing and vendor has several open POs

- [x] agree
- [ ] disagree
- Comment:

## 15. D2026-0079 (late_shipment, test)

> Hello, this is Hanse Scan Systems GmbH. Unfortunately our delivery for purchase order PO0007 will arrive 16 days late. New expected arrival: 2027-02-17. Sorry for the inconvenience. Regards, Hanse Scan Systems GmbH logistics

- **Facts from the ERP / scenario:** PO PO0007: delay 16 days, true new date 2027-02-17, date stated in message 2027-02-17
- **Label:** `update_receipt_date` {"new_date": "2027-02-17", "purchase_order": "PO0007"}
- **Rule applied:** no confirmed sales order becomes short

- [x] agree
- [ ] disagree
- Comment:

## 16. D2026-0080 (late_shipment, dev)

> Guten Tag, hier ist Baltic Logistics Supplies Sp. z o.o. Leider verzögert sich unsere Lieferung zur Bestellung PO0011 um 1 Tage. Neuer voraussichtlicher Liefertermin: 15.01.2027. Wir bitten um Entschuldigung. Mit freundlichen Grüßen, Baltic Logistics Supplies Sp. z o.o.

- **Facts from the ERP / scenario:** PO PO0011: delay 1 days, true new date 2027-01-15, date stated in message 2027-01-15
- **Label:** `update_receipt_date` {"new_date": "2027-01-15", "purchase_order": "PO0011"}
- **Rule applied:** no confirmed sales order becomes short

- [x] agree
- [ ] disagree
- Comment:

## 17. D2026-0084 (order_change, test)

> Hallo, hier ist der Einkauf von Altmark Moebel Direkt GmbH. Könnten Sie für unsere Bestellung SO0016 die Menge von SKU-020 (Platform Trolley 300kg) von 1 auf 2 erhöhen und schon bis 26.01.2027 statt 31.01.2027 liefern? Vielen Dank.

- **Facts from the ERP / scenario:** SO0016 / SKU-020: qty 1 -> 2, new date 2027-01-26
- **Label:** `draft_decline` {"reason": "", "sales_order": "SO0016"}
- **Rule applied:** not enough stock now or from open receipts

- [x] agree
- [ ] disagree
- Comment:

## 18. D2026-0085 (order_change, test)

> Hi, this is purchasing at Spreewald Frischmarkt GmbH. For our order SO0013, could you change the quantity of SKU-010 (Bubble Wrap Roll 1.2m) from 72 to 102 and deliver by 2027-01-22 instead of 2027-01-25? Thanks.

- **Facts from the ERP / scenario:** SO0013 / SKU-010: qty 72 -> 102, new date 2027-01-22
- **Label:** `split_delivery` {"later_date": "2027-01-26", "qty_later": 21, "qty_now": 81, "sales_order": "SO0013", "sku": "SKU-010"}
- **Rule applied:** part available now, rest with a later receipt

- [x] agree
- [ ] disagree
- Comment:

## 19. D2026-0089 (late_shipment, test)

> Guten Tag, hier ist Danube Material Handling Kft. Leider verzögert sich unsere Lieferung zur Bestellung PO0014 um 12 Tage. Neuer voraussichtlicher Liefertermin: 09.02.2027. Wir bitten um Entschuldigung. Mit freundlichen Grüßen, Danube Material Handling Kft.

- **Facts from the ERP / scenario:** PO PO0014: delay 12 days, true new date 2027-02-09, date stated in message 2027-02-09
- **Label:** `create_rfq` {"expected_date": "2027-01-19", "qty": 2, "sku": "SKU-020", "vendor_ref": "V05"}
- **Rule applied:** delay makes SO0016 short; alternative vendor V05 can deliver by 2027-01-19

- [x] agree
- [ ] disagree
- Comment:

## 20. D2026-0093 (order_change, dev)

> Hi, this is purchasing at Ruhr Kfz-Teile Handel GmbH. For our order SO0011, could you change the quantity of SKU-006 (Thermal Printer Ribbon) from 44 to 55 and deliver by 2027-01-07 instead of 2027-01-12? Thanks.

- **Facts from the ERP / scenario:** SO0011 / SKU-006: qty 44 -> 55, new date 2027-01-07
- **Label:** `draft_decline` {"reason": "", "sales_order": "SO0011"}
- **Rule applied:** not enough stock now or from open receipts

- [x] agree
- [ ] disagree
- Comment:

## 21. D2026-0100 (stock_mismatch, test)

> Inventurzählung für SKU-012 (Pallet Strapping Kit) im Lager WH/Stock: 54 Stück gezählt. Gezählt von M. Yilmaz am 04.01.2027.

- **Facts from the ERP / scenario:** SKU-012: system qty 114, counted 54; difference -60 (tolerance ±5.7), unit cost EUR 85.00, difference value EUR 5,100.00
- **Label:** `escalate` {}
- **Rule applied:** difference worth EUR 5,100.00 is above the value threshold

- [x] agree
- [ ] disagree
- Comment:

## 22. D2026-0102 (stock_mismatch, dev)

> Cycle count result for SKU-016 (Plastic Storage Bin 60L) at WH/Stock: counted 155 units. Counted by M. Yilmaz on 2027-01-04.

- **Facts from the ERP / scenario:** SKU-016: system qty 184, counted 155; difference -29 (tolerance ±9.2), unit cost EUR 14.00, difference value EUR 406.00
- **Label:** `request_recount` {"reason": "", "sku": "SKU-016"}
- **Rule applied:** difference beyond tolerance

- [x] agree
- [ ] disagree
- Comment:

## 23. D2026-0110 (late_shipment, dev)

> Hello, this is Alpen Sicherheitstechnik GmbH. Unfortunately our delivery for purchase order PO0004 will arrive 2 days late. New expected arrival: 2027-01-26. Sorry for the inconvenience. Regards, Alpen Sicherheitstechnik GmbH logistics

- **Facts from the ERP / scenario:** PO PO0004: delay 2 days, true new date 2027-01-26, date stated in message 2027-01-26
- **Label:** `update_receipt_date` {"new_date": "2027-01-26", "purchase_order": "PO0004"}
- **Rule applied:** no confirmed sales order becomes short

- [x] agree
- [ ] disagree
- Comment:

## 24. D2026-0111 (stock_mismatch, dev)

> Cycle count result for SKU-020 (Platform Trolley 300kg) at WH/Stock: counted 3 units. Counted by S. Rossi on 2027-01-04.

- **Facts from the ERP / scenario:** SKU-020: system qty 2, counted 3; difference +1 (tolerance ±2), unit cost EUR 150.00, difference value EUR 150.00
- **Label:** `post_inventory_adjustment` {"counted_qty": 3, "sku": "SKU-020"}
- **Rule applied:** difference within tolerance

- [x] agree
- [ ] disagree
- Comment:

## 25. D2026-0113 (stock_mismatch, dev)

> Inventurzählung für SKU-019 (Hand Pallet Truck 2.5t) im Lager WH/Stock: 1 Stück gezählt. Gezählt von L. Schmidt am 04.01.2027.

- **Facts from the ERP / scenario:** SKU-019: system qty 17, counted 1; difference -16 (tolerance ±2), unit cost EUR 380.00, difference value EUR 6,080.00
- **Label:** `escalate` {}
- **Rule applied:** difference worth EUR 6,080.00 is above the value threshold

- [x] agree
- [ ] disagree
- Comment:

## 26. D2026-0133 (order_change, test)

> Hallo, hier ist der Einkauf von Altmark Moebel Direkt GmbH. Könnten Sie für unsere Bestellung SO0016 die Menge von SKU-020 (Platform Trolley 300kg) von 1 auf 2 erhöhen beim Liefertermin bleibt es? Vielen Dank.

- **Facts from the ERP / scenario:** SO0016 / SKU-020: qty 1 -> 2, date unchanged
- **Label:** `update_sales_order` {"qty": 2, "sales_order": "SO0016", "sku": "SKU-020"}
- **Rule applied:** enough stock available by the date

- [x] agree
- [ ] disagree
- Comment:

## 27. D2026-0135 (late_shipment, test)

> Guten Tag, hier ist Baltic Logistics Supplies Sp. z o.o. Leider verzögert sich unsere Lieferung zur Bestellung PO0019 um 14 Tage. Neuer voraussichtlicher Liefertermin: 28.01.2027. Wir bitten um Entschuldigung. Mit freundlichen Grüßen, Baltic Logistics Supplies Sp. z o.o.

- **Facts from the ERP / scenario:** PO PO0019: delay 14 days, true new date 2027-01-28, date stated in message 2027-01-28
- **Label:** `draft_customer_notice` {"message": "", "sales_orders": ["SO0030"]}
- **Rule applied:** delay makes orders short and no alternative vendor can cover in time

- [x] agree
- [ ] disagree
- Comment:

## 28. D2026-0136 (order_change, dev)

> Hallo, hier ist der Einkauf von Isar Electronics Vertrieb GmbH. Könnten Sie für unsere Bestellung SO0008 die Menge von SKU-007 (Nitrile Gloves (box of 100)) von 22 auf 29 erhöhen beim Liefertermin bleibt es? Vielen Dank.

- **Facts from the ERP / scenario:** SO0008 / SKU-007: qty 22 -> 29, date unchanged
- **Label:** `draft_decline` {"reason": "", "sales_order": "SO0008"}
- **Rule applied:** not enough stock now or from open receipts

- [x] agree
- [ ] disagree
- Comment:

## 29. D2026-0153 (late_shipment, dev)

> Guten Tag, hier ist Baltic Logistics Supplies Sp. z o.o. Leider verzögert sich unsere Lieferung zur Bestellung PO0011 um 5 Tage. Neuer voraussichtlicher Liefertermin: 19.01.2027. Wir bitten um Entschuldigung. Mit freundlichen Grüßen, Baltic Logistics Supplies Sp. z o.o.

- **Facts from the ERP / scenario:** PO PO0011: delay 5 days, true new date 2027-01-19, date stated in message 2027-01-19
- **Label:** `draft_customer_notice` {"message": "", "sales_orders": ["SO0029"]}
- **Rule applied:** delay makes orders short and no alternative vendor can cover in time

- [x] agree
- [ ] disagree
- Comment:

## 30. D2026-0157 (late_shipment, test)

> Hello, this is Westfalen Lagertechnik KG. Unfortunately our delivery for purchase order PO0005 will arrive 6 days late. New expected arrival: 2027-02-02. Sorry for the inconvenience. Regards, Westfalen Lagertechnik KG logistics

- **Facts from the ERP / scenario:** PO PO0005: delay 6 days, true new date 2027-01-29, date stated in message 2027-02-02
- **Label:** `escalate` {}
- **Rule applied:** delay and new date in the message contradict each other

- [x] agree
- [ ] disagree
- Comment:

## 31. D2026-0161 (stock_mismatch, test)

> Inventurzählung für SKU-023 (Dock Bumper Rubber) im Lager WH/Stock: Erste Zählung 8 Stück, Nachzählung durch zweite Person 11 Stück. Gezählt von M. Yilmaz am 04.01.2027.

- **Facts from the ERP / scenario:** SKU-023: system qty 7, counted 8, second count 11; difference +1 (tolerance ±2), unit cost EUR 72.00, difference value EUR 72.00
- **Label:** `request_recount` {"reason": "", "sku": "SKU-023"}
- **Rule applied:** count conflicting

- [x] agree
- [ ] disagree
- Comment:

## 32. D2026-0163 (order_change, test)

> Hi, this is purchasing at Main-Kinzig Distribution GmbH. For our order SO0027, could you change the quantity of SKU-012 (Pallet Strapping Kit) from 45 to 51 and deliver by 2027-01-31 instead of 2027-02-01? So 57 units in total. Thanks.

- **Facts from the ERP / scenario:** SO0027 / SKU-012: qty 45 -> 51, new date 2027-01-31, other qty in message 57
- **Label:** `escalate` {}
- **Rule applied:** two different quantities in the message

- [x] agree
- [ ] disagree
- Comment:

## 33. D2026-0165 (stock_mismatch, test)

> Cycle count result for SKU-012 (Pallet Strapping Kit) at WH/Stock: counted 55 units. Counted by A. Becker on 2027-01-04.

- **Facts from the ERP / scenario:** SKU-012: system qty 114, counted 55; difference -59 (tolerance ±5.7), unit cost EUR 85.00, difference value EUR 5,015.00
- **Label:** `escalate` {}
- **Rule applied:** difference worth EUR 5,015.00 is above the value threshold

- [x] agree
- [ ] disagree
- Comment:

## 34. D2026-0169 (late_shipment, dev)

> Guten Tag, hier ist Danube Material Handling Kft. Leider verzögert sich unsere Lieferung zur Bestellung PO0006 um 13 Tage. Neuer voraussichtlicher Liefertermin: 19.01.2027. Wir bitten um Entschuldigung. Mit freundlichen Grüßen, Danube Material Handling Kft.

- **Facts from the ERP / scenario:** PO PO0006: delay 13 days, true new date 2027-01-19, date stated in message 2027-01-19
- **Label:** `draft_customer_notice` {"message": "", "sales_orders": ["SO0019"]}
- **Rule applied:** delay makes orders short and no alternative vendor can cover in time

- [x] agree
- [ ] disagree
- Comment:

## 35. D2026-0171 (stock_mismatch, dev)

> Inventurzählung für SKU-006 (Thermal Printer Ribbon) im Lager WH/Stock: 32 Stück gezählt. Gezählt von A. Becker am 04.01.2027.

- **Facts from the ERP / scenario:** SKU-006: system qty 42, counted 32; difference -10 (tolerance ±2.1), unit cost EUR 16.00, difference value EUR 160.00
- **Label:** `request_recount` {"reason": "", "sku": "SKU-006"}
- **Rule applied:** difference beyond tolerance

- [x] agree
- [ ] disagree
- Comment:

## 36. D2026-0172 (order_change, test)

> Hallo, hier ist der Einkauf von Main-Kinzig Distribution GmbH. Könnten Sie für unsere Bestellung SO0017 die Menge von SKU-018 (Label Printer 4-inch) von 3 auf 4 erhöhen und schon bis 12.01.2027 statt 14.01.2027 liefern? Vielen Dank.

- **Facts from the ERP / scenario:** SO0017 / SKU-018: qty 3 -> 4, new date 2027-01-12
- **Label:** `update_sales_order` {"commitment_date": "2027-01-12", "qty": 4, "sales_order": "SO0017", "sku": "SKU-018"}
- **Rule applied:** enough stock available by the date

- [x] agree
- [ ] disagree
- Comment:

## 37. D2026-0175 (late_shipment, test)

> Guten Tag, hier ist Baltic Logistics Supplies Sp. z o.o. Leider verzögert sich unsere Lieferung zu Ihrer letzten Bestellung um 6 Tage. Neuer voraussichtlicher Liefertermin: 20.01.2027. Wir bitten um Entschuldigung. Mit freundlichen Grüßen, Baltic Logistics Supplies Sp. z o.o.

- **Facts from the ERP / scenario:** PO PO0011: delay 6 days, true new date 2027-01-20, date stated in message 2027-01-20
- **Label:** `escalate` {}
- **Rule applied:** PO number missing and vendor has several open POs

- [x] agree
- [ ] disagree
- Comment:

## 38. D2026-0187 (order_change, test)

> Hi, this is purchasing at Weser Bau- und Gartenmarkt KG. For our order SO0022, could you change the quantity of SKU-016 (Plastic Storage Bin 60L) from 36 to 40 and deliver by 2027-01-05 instead of 2027-01-09? Thanks.

- **Facts from the ERP / scenario:** SO0022 / SKU-016: qty 36 -> 40, new date 2027-01-05
- **Label:** `update_sales_order` {"commitment_date": "2027-01-05", "qty": 40, "sales_order": "SO0022", "sku": "SKU-016"}
- **Rule applied:** enough stock available by the date

- [x] agree
- [ ] disagree
- Comment:

## 39. D2026-0193 (stock_mismatch, dev)

> Cycle count result for SKU-015 (Steel Shelving Unit 2000mm) at WH/Stock: counted 4 units. Counted by S. Rossi on 2027-01-04.

- **Facts from the ERP / scenario:** SKU-015: system qty 5, counted 4; difference -1 (tolerance ±2), unit cost EUR 190.00, difference value EUR 190.00
- **Label:** `post_inventory_adjustment` {"counted_qty": 4, "sku": "SKU-015"}
- **Rule applied:** difference within tolerance

- [x] agree
- [ ] disagree
- Comment:

## 40. D2026-0199 (late_shipment, test)

> Guten Tag, hier ist Alpen Sicherheitstechnik GmbH. Leider verzögert sich unsere Lieferung zur Bestellung PO0004 um 5 Tage. Neuer voraussichtlicher Liefertermin: 29.01.2027. Wir bitten um Entschuldigung. Mit freundlichen Grüßen, Alpen Sicherheitstechnik GmbH

- **Facts from the ERP / scenario:** PO PO0004: delay 5 days, true new date 2027-01-29, date stated in message 2027-01-29
- **Label:** `update_receipt_date` {"new_date": "2027-01-29", "purchase_order": "PO0004"}
- **Rule applied:** no confirmed sales order becomes short

- [x] agree
- [ ] disagree
- Comment:

