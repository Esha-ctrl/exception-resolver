# Ground-truth labelling

All exceptions in this project are **simulated**. Each scenario's label (the expected action
and its key parameters) is computed by `simulator/scenarios.py` from the scenario parameters,
the ERP state (reads only) and the thresholds in `policy/config.yaml`. The agent never sees
the label; it is stored in its own table (`scenario_labels`).

If a hand review finds a wrong label, the **generator** is fixed, not the label.

## Shared definitions

- **Today** is the seed's anchor date (2027-01-04).
- **Stock projection** (`simulator/projection.py`), per SKU: start from on-hand stock, add open
  receipts on their scheduled date, subtract open sales-order demand on its commitment date.
  Receipts come before deliveries on the same day. A sales order is **short** if the running
  balance goes below zero after its demand.
- **Noise:** each scenario is English or German (about 35% German). About 10% have a missing
  key fact and about 9% contain conflicting facts.
- `graded` lists the parameters that the parameter-accuracy metric compares (M3). Free-text
  fields (reasons, notice texts) are not graded.

## Late inbound shipment (vendor email)

Parameters: open PO, delay in days (mostly 1-14, some up to 30), new date.

| Order | Condition | Label |
|---|---|---|
| 1 | PO number missing (vendor has several open POs) | `escalate` |
| 2 | Stated delay and stated new date contradict | `escalate` |
| 3 | Delay > `max_delay_days` (21) | `escalate` |
| 4 | No confirmed sales order becomes short because of the delay | `update_receipt_date` (PO, new date) |
| 5 | Exactly one SKU makes orders short, and its alternative vendor can deliver (today + lead time) by the first affected commitment date | `create_rfq` (alternative vendor, SKU, shortfall qty, that date) |
| 6 | Otherwise | `draft_customer_notice` (all newly short sales orders) |

The shortfall is the lowest projected balance before the delayed receipt arrives.

## Stock mismatch (cycle count)

Parameters: SKU, system quantity, counted quantity. Difference buckets: within tolerance
(about 45%), beyond tolerance (about 35%), high value (about 20%).

| Order | Condition | Label |
|---|---|---|
| 1 | Counted quantity missing, or two different counts | `request_recount` (SKU) |
| 2 | abs(difference) x unit cost > `value_threshold_eur` (5,000) | `escalate` |
| 3 | abs(difference) <= max(5% of system qty, 2 units) | `post_inventory_adjustment` (SKU, counted qty) |
| 4 | Otherwise | `request_recount` (SKU) |

## Customer order change (customer email)

Parameters: open sales order and line, new quantity (+10% to +60%), optionally an earlier date
(1-5 days).

| Order | Condition | Label |
|---|---|---|
| 1 | Order number missing (customer has several open orders) | `escalate` |
| 2 | Two different quantities in the message | `escalate` |
| 3 | abs(qty change) x price > `value_threshold_eur` | `escalate` |
| 4 | Stock available on the (new) date, after other orders' demand, covers the new qty | `update_sales_order` (SO, SKU, qty, new date if any) |
| 5 | Some stock available now, and a later open receipt makes the full qty available | `split_delivery` (SO, SKU, qty now, qty later, receipt date) |
| 6 | Otherwise | `draft_decline` (SO) |

## Known simplifications

- One label per case: the primary action. A planner might do two things (e.g. update the
  receipt date *and* notify customers); the label names the one that resolves the exception.
- Order-change availability ignores orders dated after the requested date.
- `reallocate_stock` is a valid action for agents but no rule produces it as a label.
- Labels are computed against the ERP state at generation time. When `make simulate` runs on
  Odoo after earlier cases were auto-executed, the state has moved on; evals (M3) therefore
  run each case on a fresh `InMemoryAdapter`.

## Hand review (M3)

Done on 2026-12-05 by the project owner, using [labelling-review.md](labelling-review-1.md):
40 cases drawn at random (seed 40) from all 200, covering both splits.

- **Agreement: 39 of 40 (97.5%).**
- **Disagreement:** D2026-0116 (stock mismatch). The message gave a recount of **-2 units**,
  which is physically impossible. Cause: for conflicting counts the generator added a random
  offset of -3 to +3 to the first count without a floor at zero. **Fix (generator, not
  label):** the second count only uses offsets that keep it at 0 or above. This changed 2 test
  cases (D2026-0116, D2026-0154); the dev split is byte-identical. A test now checks that no
  case contains a negative count.
- **Limit of this review:** the sample follows the label mix, so rare actions were barely
  covered (1 customer notice, 2 declines, 2 split deliveries). The dataset was therefore
  rebalanced (quota per label action, [D11](decisions.md)) and a second review drawn.

### Round 2 (after the rebalance)

[labelling-review.md](labelling-review.md): 40 cases, 3 per exception type and label action,
the rest at random. Done on 2026-12-05 by the project owner.

- **Agreement: 40 of 40 (100%)**, including at least 3 cases of every (type, action) pair,
  so the rare rules (customer notice, split delivery, decline, RFQ) were checked too.
- The verdict was given in chat; the boxes in the sheet were ticked by Claude to record it.
- Combined over both rounds: 79 of 80 labels agreed. The one disagreement was a generator bug
  (negative recount), fixed before round 2.
- After this review the test split was frozen ([D12](decisions.md)).
