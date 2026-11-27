# Recoup Synthetic Data Generator

This package generates deterministic synthetic merchant ledgers for revenue leakage detection benchmarking.

## Leak Types & Ground Truth Evidence Key Mapping

Each leak planted by `synth/generate.py` contains `entity_ids`, which always includes the primary key of the evidence row reported by the corresponding detector in `recoup/detectors/`.

| Leak Type | Evidence Table | Primary Key | Ground Truth `entity_ids` Keys | Description |
| :--- | :--- | :--- | :--- | :--- |
| `REFUND_EXCEEDS_PAYMENT` | `payments` | `payment_id` | `payment_id`, `refund_id` | Total refunds processed exceed original captured payment amount |
| `DUPLICATE_REFUND` | `refunds` | `refund_id` | `payment_id`, `refund_id`, `refund_ids` | Duplicate refund processed on the same payment with identical amount |
| `FEE_OVERCHARGE` | `payments` | `payment_id` | `payment_id` | Gateway fee (MDR) charged higher than contracted rates |
| `FULFILLED_UNPAID` | `orders` | `order_id` | `order_id`, `payment_id` | Order fulfilled/delivered without a captured payment covering the order |
| `DOUBLE_PAYMENT_SAME_ORDER` | `payments` | `payment_id` (second payment) | `order_id`, `payment_id`, `payment_ids` | Two captured payments for a single order without refund |
| `CAPTURED_NOT_SETTLED` | `payments` | `payment_id` | `payment_id` | Payment captured past settlement window without settlement record |
| `PLAN_PRICE_DRIFT` | `invoices` | `invoice_id` | `invoice_id`, `subscription_id` | Subscription billed less than contracted plan price |
| `BILLING_AFTER_CANCELLATION`| `invoices` | `invoice_id` | `invoice_id`, `subscription_id` | Invoice issued/paid after subscription was cancelled or completed |
| `DISPUTE_LOST_BY_DEFAULT` | `disputes` | `dispute_id` | `dispute_id`, `payment_id` | Chargeback response deadline elapsed without merchant submission |

## Hard Negatives

Both `demo` and `clean` datasets include benign look-alikes recorded in `hard_negatives` in `ground_truth.json`:
1. `FULFILLED_UNPAID`: Order whose initial payment attempt failed, but a subsequent retry was successfully captured.
2. `PLAN_PRICE_DRIFT`: Subscription invoice legitimately lower than plan price due to first-cycle proration or mid-cycle discount.
3. `REFUND_EXCEEDS_PAYMENT`: Multiple legitimate partial refunds summing to strictly less than or equal to the payment amount.
4. `DUPLICATE_REFUND`: Distinct legitimate partial refunds with different amounts on the same payment.
5. `CAPTURED_NOT_SETTLED`: Recently captured payment within normal settlement window (T+2).
6. `FEE_OVERCHARGE`: Payment fee with minor rounding difference (+/- 3 paise) within contract tolerance.
7. `BILLING_AFTER_CANCELLATION`: Cancelled subscription whose invoice was issued and paid prior to the cancellation date.

## CLI Usage

```bash
# Generate standard demo dataset with planted leaks and hard negatives
python synth/generate.py --seed 42 --output data/demo

# Generate clean dataset (0 planted leaks, contains hard negatives)
python synth/generate.py --seed 42 --clean --output data/clean

# Generate noisy demo dataset (30% noise injection)
python synth/generate.py --seed 42 --noise 0.3 --output data/demo_noisy
```
