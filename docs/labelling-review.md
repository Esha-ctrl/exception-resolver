# Label review (40 random cases)

For each case: read the message and the facts, then decide whether the label is what
a planner following the rules in [labelling.md](labelling.md) should do.
Tick **one** box (`[x]`) and add a comment when you disagree. Save the file and tell
Claude when you are done.

Sample: seed 40, drawn from all 200 cases (dev and test).

## 1. D2026-0002 (late_shipment, test)

> Hello, this is Alpen Sicherheitstechnik GmbH. Unfortunately our delivery for purchase order PO0020 will arrive 9 days late. New expected arrival: 2027-01-18. Sorry for the inconvenience. Regards, Alpen Sicherheitstechnik GmbH logistics

- **Facts from the ERP / scenario:** PO PO0020: delay 9 days, true new date 2027-01-18, date stated in message 2027-01-18
- **Label:** `create_rfq` {"expected_date": "2027-01-13", "qty": 1, "sku": "SKU-026", "vendor_ref": "V02"}
- **Rule applied:** delay makes SO0030 short; alternative vendor V02 can deliver by 2027-01-13

- [ ] agree
- [ ] disagree
- Comment:

## 2. D2026-0008 (late_shipment, test)

> Hello, this is Danube Material Handling Kft. Unfortunately our delivery for purchase order PO0014 will arrive 18 days late. New expected arrival: 2027-02-15. Sorry for the inconvenience. Regards, Danube Material Handling Kft. logistics

- **Facts from the ERP / scenario:** PO PO0014: delay 18 days, true new date 2027-02-15, date stated in message 2027-02-15
- **Label:** `create_rfq` {"expected_date": "2027-01-19", "qty": 2, "sku": "SKU-020", "vendor_ref": "V05"}
- **Rule applied:** delay makes SO0016 short; alternative vendor V05 can deliver by 2027-01-19

- [ ] agree
- [ ] disagree
- Comment:

## 3. D2026-0011 (stock_mismatch, test)

> Inventurzählung für SKU-019 (Hand Pallet Truck 2.5t) im Lager WH/Stock: 1 Stück gezählt. Gezählt von J. Nowak am 04.01.2027.

- **Facts from the ERP / scenario:** SKU-019: system qty 17, counted 1; difference -16 (tolerance ±2), unit cost EUR 380.00, difference value EUR 6,080.00
- **Label:** `escalate` {}
- **Rule applied:** difference worth EUR 6,080.00 is above the value threshold

- [ ] agree
- [ ] disagree
- Comment:

## 4. D2026-0017 (order_change, test)

> Hallo, hier ist der Einkauf von Ruhr Kfz-Teile Handel GmbH. Könnten Sie für unsere Bestellung SO0011 die Menge von SKU-006 (Thermal Printer Ribbon) von 44 auf 61 erhöhen beim Liefertermin bleibt es? Vielen Dank.

- **Facts from the ERP / scenario:** SO0011 / SKU-006: qty 44 -> 61, date unchanged
- **Label:** `draft_decline` {"reason": "", "sales_order": "SO0011"}
- **Rule applied:** not enough stock now or from open receipts

- [ ] agree
- [ ] disagree
- Comment:

## 5. D2026-0018 (stock_mismatch, dev)

> Inventurzählung für SKU-003 (Corrugated Box 600x400x400) im Lager WH/Stock: 36 Stück gezählt. Gezählt von S. Rossi am 04.01.2027.

- **Facts from the ERP / scenario:** SKU-003: system qty 38, counted 36; difference -2 (tolerance ±2), unit cost EUR 5.00, difference value EUR 10.00
- **Label:** `post_inventory_adjustment` {"counted_qty": 36, "sku": "SKU-003"}
- **Rule applied:** difference within tolerance

- [ ] agree
- [ ] disagree
- Comment:

## 6. D2026-0019 (order_change, dev)

> Hi, this is purchasing at Neckar Pharma Grosshandel GmbH. For our order SO0009, could you change the quantity of SKU-029 (Shrink Hood Film Roll) from 5 to 8 keeping the delivery date? Thanks.

- **Facts from the ERP / scenario:** SO0009 / SKU-029: qty 5 -> 8, date unchanged
- **Label:** `update_sales_order` {"qty": 8, "sales_order": "SO0009", "sku": "SKU-029"}
- **Rule applied:** enough stock available by the date

- [ ] agree
- [ ] disagree
- Comment:

## 7. D2026-0028 (late_shipment, dev)

> Guten Tag, hier ist Alpen Sicherheitstechnik GmbH. Leider verzögert sich unsere Lieferung zur Bestellung PO0012 um 6 Tage. Neuer voraussichtlicher Liefertermin: 22.01.2027. Wir bitten um Entschuldigung. Mit freundlichen Grüßen, Alpen Sicherheitstechnik GmbH

- **Facts from the ERP / scenario:** PO PO0012: delay 6 days, true new date 2027-01-19, date stated in message 2027-01-22
- **Label:** `escalate` {}
- **Rule applied:** delay and new date in the message contradict each other

- [ ] agree
- [ ] disagree
- Comment:

## 8. D2026-0030 (order_change, dev)

> Hi, this is purchasing at Spreewald Frischmarkt GmbH. For our order SO0025, could you change the quantity of SKU-004 (Corrugated Box 400x300x200) from 70 to 83 keeping the delivery date? Thanks.

- **Facts from the ERP / scenario:** SO0025 / SKU-004: qty 70 -> 83, date unchanged
- **Label:** `update_sales_order` {"qty": 83, "sales_order": "SO0025", "sku": "SKU-004"}
- **Rule applied:** enough stock available by the date

- [ ] agree
- [ ] disagree
- Comment:

## 9. D2026-0036 (late_shipment, dev)

> Hello, this is Westfalen Lagertechnik KG. Unfortunately our delivery for purchase order PO0013 will arrive 10 days late. New expected arrival: 2027-01-28. Sorry for the inconvenience. Regards, Westfalen Lagertechnik KG logistics

- **Facts from the ERP / scenario:** PO PO0013: delay 10 days, true new date 2027-01-28, date stated in message 2027-01-28
- **Label:** `update_receipt_date` {"new_date": "2027-01-28", "purchase_order": "PO0013"}
- **Rule applied:** no confirmed sales order becomes short

- [ ] agree
- [ ] disagree
- Comment:

## 10. D2026-0042 (late_shipment, test)

> Hello, this is Baltic Logistics Supplies Sp. z o.o. Unfortunately our delivery for purchase order PO0019 will arrive 4 days late. New expected arrival: 2027-01-18. Sorry for the inconvenience. Regards, Baltic Logistics Supplies Sp. z o.o. logistics

- **Facts from the ERP / scenario:** PO PO0019: delay 4 days, true new date 2027-01-18, date stated in message 2027-01-18
- **Label:** `draft_customer_notice` {"message": "", "sales_orders": ["SO0030"]}
- **Rule applied:** delay makes orders short and no alternative vendor can cover in time

- [ ] agree
- [ ] disagree
- Comment:

## 11. D2026-0055 (late_shipment, test)

> Hello, this is Baltic Logistics Supplies Sp. z o.o. Unfortunately our delivery for your recent order will arrive 14 days late. New expected arrival: 2027-02-01. Sorry for the inconvenience. Regards, Baltic Logistics Supplies Sp. z o.o. logistics

- **Facts from the ERP / scenario:** PO PO0003: delay 14 days, true new date 2027-02-01, date stated in message 2027-02-01
- **Label:** `escalate` {}
- **Rule applied:** PO number missing and vendor has several open POs

- [ ] agree
- [ ] disagree
- Comment:

## 12. D2026-0059 (order_change, dev)

> Hi, this is purchasing at Isar Electronics Vertrieb GmbH. For our order SO0012, could you change the quantity of SKU-020 (Platform Trolley 300kg) from 3 to 5 and deliver by 2027-01-14 instead of 2027-01-17? Thanks.

- **Facts from the ERP / scenario:** SO0012 / SKU-020: qty 3 -> 5, new date 2027-01-14
- **Label:** `split_delivery` {"later_date": "2027-01-28", "qty_later": 3, "qty_now": 2, "sales_order": "SO0012", "sku": "SKU-020"}
- **Rule applied:** part available now, rest with a later receipt

- [ ] agree
- [ ] disagree
- Comment:

## 13. D2026-0065 (order_change, test)

> Hi, this is purchasing at Ruhr Kfz-Teile Handel GmbH. For our order SO0021, could you change the quantity of SKU-030 (Weighing Scale 150kg) from 5 to 6 and deliver by 2027-01-30 instead of 2027-02-01? Thanks.

- **Facts from the ERP / scenario:** SO0021 / SKU-030: qty 5 -> 6, new date 2027-01-30
- **Label:** `draft_decline` {"reason": "", "sales_order": "SO0021"}
- **Rule applied:** not enough stock now or from open receipts

- [ ] agree
- [ ] disagree
- Comment:

## 14. D2026-0069 (late_shipment, dev)

> Guten Tag, hier ist Hanse Scan Systems GmbH. Leider verzögert sich unsere Lieferung zu Ihrer letzten Bestellung um 6 Tage. Neuer voraussichtlicher Liefertermin: 31.01.2027. Wir bitten um Entschuldigung. Mit freundlichen Grüßen, Hanse Scan Systems GmbH

- **Facts from the ERP / scenario:** PO PO0015: delay 6 days, true new date 2027-01-31, date stated in message 2027-01-31
- **Label:** `escalate` {}
- **Rule applied:** PO number missing and vendor has several open POs

- [ ] agree
- [ ] disagree
- Comment:

## 15. D2026-0076 (stock_mismatch, dev)

> Cycle count result for SKU-027 (Mobile Workstation Cart) at WH/Stock: first count 4 units, recount by a second counter 6 units. Counted by M. Yilmaz on 2027-01-04.

- **Facts from the ERP / scenario:** SKU-027: system qty 2, counted 4, second count 6; difference +2 (tolerance ±2), unit cost EUR 560.00, difference value EUR 1,120.00
- **Label:** `request_recount` {"reason": "", "sku": "SKU-027"}
- **Rule applied:** count conflicting

- [ ] agree
- [ ] disagree
- Comment:

## 16. D2026-0083 (late_shipment, dev)

> Hello, this is Westfalen Lagertechnik KG. Unfortunately our delivery for purchase order PO0005 will arrive 6 days late. New expected arrival: 2027-01-29. Sorry for the inconvenience. Regards, Westfalen Lagertechnik KG logistics

- **Facts from the ERP / scenario:** PO PO0005: delay 6 days, true new date 2027-01-29, date stated in message 2027-01-29
- **Label:** `create_rfq` {"expected_date": "2027-01-15", "qty": 1, "sku": "SKU-027", "vendor_ref": "V06"}
- **Rule applied:** delay makes SO0002 short; alternative vendor V06 can deliver by 2027-01-15

- [ ] agree
- [ ] disagree
- Comment:

## 17. D2026-0088 (late_shipment, test)

> Guten Tag, hier ist Rheinland Industriebedarf AG. Leider verzögert sich unsere Lieferung zur Bestellung PO0002 um 13 Tage. Neuer voraussichtlicher Liefertermin: 18.02.2027. Wir bitten um Entschuldigung. Mit freundlichen Grüßen, Rheinland Industriebedarf AG

- **Facts from the ERP / scenario:** PO PO0002: delay 13 days, true new date 2027-02-14, date stated in message 2027-02-18
- **Label:** `escalate` {}
- **Rule applied:** delay and new date in the message contradict each other

- [ ] agree
- [ ] disagree
- Comment:

## 18. D2026-0090 (order_change, test)

> Hi, this is purchasing at Isar Electronics Vertrieb GmbH. For our order SO0018, could you change the quantity of SKU-004 (Corrugated Box 400x300x200) from 15 to 20 and deliver by 2027-01-05 instead of 2027-01-09? Thanks.

- **Facts from the ERP / scenario:** SO0018 / SKU-004: qty 15 -> 20, new date 2027-01-05
- **Label:** `update_sales_order` {"commitment_date": "2027-01-05", "qty": 20, "sales_order": "SO0018", "sku": "SKU-004"}
- **Rule applied:** enough stock available by the date

- [ ] agree
- [ ] disagree
- Comment:

## 19. D2026-0091 (stock_mismatch, test)

> Cycle count result for SKU-017 (Handheld Barcode Scanner) at WH/Stock: counted 1 units. Counted by S. Rossi on 2027-01-04.

- **Facts from the ERP / scenario:** SKU-017: system qty 3, counted 1; difference -2 (tolerance ±2), unit cost EUR 240.00, difference value EUR 480.00
- **Label:** `post_inventory_adjustment` {"counted_qty": 1, "sku": "SKU-017"}
- **Rule applied:** difference within tolerance

- [ ] agree
- [ ] disagree
- Comment:

## 20. D2026-0092 (stock_mismatch, test)

> Inventurzählung für SKU-023 (Dock Bumper Rubber) im Lager WH/Stock: Bestand stimmt nicht mit dem System überein, Zählmenge wurde nicht notiert. Gezählt von A. Becker am 04.01.2027.

- **Facts from the ERP / scenario:** SKU-023: system qty 7, counted 11; difference +4 (tolerance ±2), unit cost EUR 72.00, difference value EUR 288.00
- **Label:** `request_recount` {"reason": "", "sku": "SKU-023"}
- **Rule applied:** count missing

- [ ] agree
- [ ] disagree
- Comment:

## 21. D2026-0095 (late_shipment, dev)

> Hello, this is Alpen Sicherheitstechnik GmbH. Unfortunately our delivery for purchase order PO0012 will arrive 10 days late. New expected arrival: 2027-01-23. Sorry for the inconvenience. Regards, Alpen Sicherheitstechnik GmbH logistics

- **Facts from the ERP / scenario:** PO PO0012: delay 10 days, true new date 2027-01-23, date stated in message 2027-01-23
- **Label:** `create_rfq` {"expected_date": "2027-01-13", "qty": 38, "sku": "SKU-008", "vendor_ref": "V02"}
- **Rule applied:** delay makes SO0017, SO0029 short; alternative vendor V02 can deliver by 2027-01-13

- [ ] agree
- [ ] disagree
- Comment:

## 22. D2026-0099 (order_change, dev)

> Hallo, hier ist der Einkauf von Ruhr Kfz-Teile Handel GmbH. Könnten Sie für unsere Bestellung SO0014 die Menge von SKU-019 (Hand Pallet Truck 2.5t) von 1 auf 2 erhöhen beim Liefertermin bleibt es? Vielen Dank.

- **Facts from the ERP / scenario:** SO0014 / SKU-019: qty 1 -> 2, date unchanged
- **Label:** `update_sales_order` {"qty": 2, "sales_order": "SO0014", "sku": "SKU-019"}
- **Rule applied:** enough stock available by the date

- [ ] agree
- [ ] disagree
- Comment:

## 23. D2026-0114 (order_change, dev)

> Hi, this is purchasing at Elbe Handelshaus GmbH. For our order SO0010, could you change the quantity of SKU-024 (Warehouse Ladder 8-step) from 2 to 3 and deliver by 2027-01-07 instead of 2027-01-08? Thanks.

- **Facts from the ERP / scenario:** SO0010 / SKU-024: qty 2 -> 3, new date 2027-01-07
- **Label:** `update_sales_order` {"commitment_date": "2027-01-07", "qty": 3, "sales_order": "SO0010", "sku": "SKU-024"}
- **Rule applied:** enough stock available by the date

- [ ] agree
- [ ] disagree
- Comment:

## 24. D2026-0116 (stock_mismatch, test)

> Cycle count result for SKU-026 (First Aid Kit DIN 13157) at WH/Stock: first count 0 units, recount by a second counter -2 units. Counted by L. Schmidt on 2027-01-04.

- **Facts from the ERP / scenario:** SKU-026: system qty 1, counted 0, second count -2; difference -1 (tolerance ±2), unit cost EUR 28.00, difference value EUR 28.00
- **Label:** `request_recount` {"reason": "", "sku": "SKU-026"}
- **Rule applied:** count conflicting

- [ ] agree
- [ ] disagree
- Comment:

## 25. D2026-0126 (late_shipment, test)

> Hello, this is Lombardia Imballaggi S.r.l. Unfortunately our delivery for purchase order PO0008 will arrive 2 days late. New expected arrival: 2027-01-14. Sorry for the inconvenience. Regards, Lombardia Imballaggi S.r.l. logistics

- **Facts from the ERP / scenario:** PO PO0008: delay 2 days, true new date 2027-01-14, date stated in message 2027-01-14
- **Label:** `update_receipt_date` {"new_date": "2027-01-14", "purchase_order": "PO0008"}
- **Rule applied:** no confirmed sales order becomes short

- [ ] agree
- [ ] disagree
- Comment:

## 26. D2026-0128 (stock_mismatch, dev)

> Inventurzählung für SKU-013 (Industrial Cleaner 10L) im Lager WH/Stock: Erste Zählung 103 Stück, Nachzählung durch zweite Person 106 Stück. Gezählt von M. Yilmaz am 04.01.2027.

- **Facts from the ERP / scenario:** SKU-013: system qty 79, counted 103, second count 106; difference +24 (tolerance ±3.95), unit cost EUR 38.00, difference value EUR 912.00
- **Label:** `request_recount` {"reason": "", "sku": "SKU-013"}
- **Rule applied:** count conflicting

- [ ] agree
- [ ] disagree
- Comment:

## 27. D2026-0131 (late_shipment, dev)

> Guten Tag, hier ist Lombardia Imballaggi S.r.l. Leider verzögert sich unsere Lieferung zur Bestellung PO0016 um 5 Tage. Neuer voraussichtlicher Liefertermin: 31.01.2027. Wir bitten um Entschuldigung. Mit freundlichen Grüßen, Lombardia Imballaggi S.r.l.

- **Facts from the ERP / scenario:** PO PO0016: delay 5 days, true new date 2027-01-31, date stated in message 2027-01-31
- **Label:** `update_receipt_date` {"new_date": "2027-01-31", "purchase_order": "PO0016"}
- **Rule applied:** no confirmed sales order becomes short

- [ ] agree
- [ ] disagree
- Comment:

## 28. D2026-0133 (order_change, test)

> Hi, this is purchasing at Isar Electronics Vertrieb GmbH. For our order SO0012, could you change the quantity of SKU-017 (Handheld Barcode Scanner) from 3 to 4 and deliver by 2027-01-14 instead of 2027-01-17? Thanks.

- **Facts from the ERP / scenario:** SO0012 / SKU-017: qty 3 -> 4, new date 2027-01-14
- **Label:** `split_delivery` {"later_date": "2027-01-25", "qty_later": 1, "qty_now": 3, "sales_order": "SO0012", "sku": "SKU-017"}
- **Rule applied:** part available now, rest with a later receipt

- [ ] agree
- [ ] disagree
- Comment:

## 29. D2026-0141 (order_change, test)

> Hi, this is purchasing at Main-Kinzig Distribution GmbH. For our order SO0015, could you change the quantity of SKU-014 (LED Shop Light 1500mm) from 2 to 3 and deliver by 2027-01-14 instead of 2027-01-18? Thanks.

- **Facts from the ERP / scenario:** SO0015 / SKU-014: qty 2 -> 3, new date 2027-01-14
- **Label:** `update_sales_order` {"commitment_date": "2027-01-14", "qty": 3, "sales_order": "SO0015", "sku": "SKU-014"}
- **Rule applied:** enough stock available by the date

- [ ] agree
- [ ] disagree
- Comment:

## 30. D2026-0142 (stock_mismatch, test)

> Cycle count result for SKU-012 (Pallet Strapping Kit) at WH/Stock: counted 55 units. Counted by L. Schmidt on 2027-01-04.

- **Facts from the ERP / scenario:** SKU-012: system qty 114, counted 55; difference -59 (tolerance ±5.7), unit cost EUR 85.00, difference value EUR 5,015.00
- **Label:** `escalate` {}
- **Rule applied:** difference worth EUR 5,015.00 is above the value threshold

- [ ] agree
- [ ] disagree
- Comment:

## 31. D2026-0145 (stock_mismatch, dev)

> Inventurzählung für SKU-018 (Label Printer 4-inch) im Lager WH/Stock: 6 Stück gezählt. Gezählt von M. Yilmaz am 04.01.2027.

- **Facts from the ERP / scenario:** SKU-018: system qty 4, counted 6; difference +2 (tolerance ±2), unit cost EUR 420.00, difference value EUR 840.00
- **Label:** `post_inventory_adjustment` {"counted_qty": 6, "sku": "SKU-018"}
- **Rule applied:** difference within tolerance

- [ ] agree
- [ ] disagree
- Comment:

## 32. D2026-0152 (stock_mismatch, test)

> Cycle count result for SKU-029 (Shrink Hood Film Roll) at WH/Stock: count does not match the system, counted quantity was not recorded. Counted by M. Yilmaz on 2027-01-04.

- **Facts from the ERP / scenario:** SKU-029: system qty 6, counted 7; difference +1 (tolerance ±2), unit cost EUR 120.00, difference value EUR 120.00
- **Label:** `request_recount` {"reason": "", "sku": "SKU-029"}
- **Rule applied:** count missing

- [ ] agree
- [ ] disagree
- Comment:

## 33. D2026-0156 (late_shipment, test)

> Guten Tag, hier ist Nordpack Verpackungen GmbH. Leider verzögert sich unsere Lieferung zur Bestellung PO0017 um 23 Tage. Neuer voraussichtlicher Liefertermin: 06.02.2027. Wir bitten um Entschuldigung. Mit freundlichen Grüßen, Nordpack Verpackungen GmbH

- **Facts from the ERP / scenario:** PO PO0017: delay 23 days, true new date 2027-02-06, date stated in message 2027-02-06
- **Label:** `escalate` {}
- **Rule applied:** delay 23d above max_delay_days 21

- [ ] agree
- [ ] disagree
- Comment:

## 34. D2026-0164 (late_shipment, dev)

> Hello, this is Alpen Sicherheitstechnik GmbH. Unfortunately our delivery for purchase order PO0012 will arrive 22 days late. New expected arrival: 2027-02-04. Sorry for the inconvenience. Regards, Alpen Sicherheitstechnik GmbH logistics

- **Facts from the ERP / scenario:** PO PO0012: delay 22 days, true new date 2027-02-04, date stated in message 2027-02-04
- **Label:** `escalate` {}
- **Rule applied:** delay 22d above max_delay_days 21

- [ ] agree
- [ ] disagree
- Comment:

## 35. D2026-0169 (stock_mismatch, dev)

> Inventurzählung für SKU-017 (Handheld Barcode Scanner) im Lager WH/Stock: 6 Stück gezählt. Gezählt von S. Rossi am 04.01.2027.

- **Facts from the ERP / scenario:** SKU-017: system qty 3, counted 6; difference +3 (tolerance ±2), unit cost EUR 240.00, difference value EUR 720.00
- **Label:** `request_recount` {"reason": "", "sku": "SKU-017"}
- **Rule applied:** difference beyond tolerance

- [ ] agree
- [ ] disagree
- Comment:

## 36. D2026-0179 (stock_mismatch, dev)

> Inventurzählung für SKU-010 (Bubble Wrap Roll 1.2m) im Lager WH/Stock: Erste Zählung 34 Stück, Nachzählung durch zweite Person 32 Stück. Gezählt von A. Becker am 04.01.2027.

- **Facts from the ERP / scenario:** SKU-010: system qty 33, counted 34, second count 32; difference +1 (tolerance ±2), unit cost EUR 31.00, difference value EUR 31.00
- **Label:** `request_recount` {"reason": "", "sku": "SKU-010"}
- **Rule applied:** count conflicting

- [ ] agree
- [ ] disagree
- Comment:

## 37. D2026-0182 (order_change, dev)

> Hallo, hier ist der Einkauf von Ruhr Kfz-Teile Handel GmbH. Könnten Sie für unsere Bestellung SO0014 die Menge von SKU-019 (Hand Pallet Truck 2.5t) von 1 auf 2 erhöhen beim Liefertermin bleibt es? Vielen Dank.

- **Facts from the ERP / scenario:** SO0014 / SKU-019: qty 1 -> 2, date unchanged
- **Label:** `update_sales_order` {"qty": 2, "sales_order": "SO0014", "sku": "SKU-019"}
- **Rule applied:** enough stock available by the date

- [ ] agree
- [ ] disagree
- Comment:

## 38. D2026-0189 (order_change, test)

> Hi, this is purchasing at Main-Kinzig Distribution GmbH. For our order SO0015, could you change the quantity of SKU-002 (Packing Tape 50mm (36 rolls)) from 28 to 34 keeping the delivery date? Thanks.

- **Facts from the ERP / scenario:** SO0015 / SKU-002: qty 28 -> 34, date unchanged
- **Label:** `update_sales_order` {"qty": 34, "sales_order": "SO0015", "sku": "SKU-002"}
- **Rule applied:** enough stock available by the date

- [ ] agree
- [ ] disagree
- Comment:

## 39. D2026-0199 (stock_mismatch, test)

> Cycle count result for SKU-023 (Dock Bumper Rubber) at WH/Stock: counted 4 units. Counted by J. Nowak on 2027-01-04.

- **Facts from the ERP / scenario:** SKU-023: system qty 7, counted 4; difference -3 (tolerance ±2), unit cost EUR 72.00, difference value EUR 216.00
- **Label:** `request_recount` {"reason": "", "sku": "SKU-023"}
- **Rule applied:** difference beyond tolerance

- [ ] agree
- [ ] disagree
- Comment:

## 40. D2026-0200 (late_shipment, dev)

> Hello, this is Danube Material Handling Kft. Unfortunately our delivery for purchase order PO0014 will arrive 2 days late. New expected arrival: 2027-02-04. Sorry for the inconvenience. Regards, Danube Material Handling Kft. logistics

- **Facts from the ERP / scenario:** PO PO0014: delay 2 days, true new date 2027-01-30, date stated in message 2027-02-04
- **Label:** `escalate` {}
- **Rule applied:** delay and new date in the message contradict each other

- [ ] agree
- [ ] disagree
- Comment:
