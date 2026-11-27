# Recoup — System Limitations & Operating Assumptions

Recoup is designed with an uncompromising standard of auditability: **the LLM proposes hypotheses; SQL produces the evidence**. To ensure transparent and honest deployment, this document details the architectural boundaries, assumptions, and limitations of the system.

---

## 1. Synthetic Ledger vs Real-World Merchant Data

- **Canonical Razorpay Schema**: Recoup’s synthetic benchmark models canonical Razorpay export schemas across 9 core tables (`plans`, `subscriptions`, `invoices`, `orders`, `payments`, `refunds`, `settlements`, `settlement_items`, `disputes`). Real-world merchants may have schema variations, missing foreign keys, or bespoke ERP tracking conventions.
- **Multi-Gateway Complexity**: The current detectors and discovery profiler focus on Razorpay payment lifecycle reconciliation. Merchants running split-routing across multiple gateways (e.g. Razorpay + Stripe + Cashfree) require unified ledger ingestion before reconciliation.
- **Timestamp & Timezone Synchronization**: Ingestion normalizes ISO timestamps to UTC. Ledger logs with mismatched timezones (e.g. IST vs UTC without offsets) could affect 7-day settlement window evaluations.

---

## 2. Evaluation & Ground Truth Matching

- **Evidence-Primary-Key Matching**: Evaluation evaluates true positives by matching the primary key values of evidence rows (`payments:payment_id`, `orders:order_id`, etc.) between detected findings and planted leaks.
- **Greedy 1-to-1 Assignment**: A detected finding is matched to at most one planted leak. Any duplicate finding for the same entity is strictly counted as a false positive.
- **Hard Negative Coverage**: Evaluation injects 70 deliberate hard negatives (e.g. high-value orders legitimately pending in 2-day window, valid prorated subscription adjustments, multi-payment successful checkouts). Detectors must distinguish subtle operational states from true leaks.

---

## 3. Discovery Agent Boundaries

- **No Direct Model Math**: The LLM Discovery Agent does not calculate monetary values. It generates candidate SQL queries based on statistical ledger profiles.
- **Strict AST & Configuration Guards**:
  - Only single `SELECT` statements are permitted. Table functions (`read_csv`, `read_parquet`), system commands, file writes, and PRAGMA modifications are blocked at the AST level.
  - Subquery row caps (`LIMIT 1000`) and statement timeouts (`10.0s`) prevent denial-of-service or memory exhaustion.
  - Configuration lock (`lock_configuration=true`) prevents runtime bypass.
- **Sanity & Deduplication Filters**:
  - Hypotheses returning >50% of a table's rows are rejected as broad table dumps.
  - All recovered paise amounts must be positive integers; negative or zero amounts are rejected.
  - Evidence primary keys are verified against live table records to eliminate hallucinated IDs.
  - Candidate findings sharing >80% Jaccard evidence overlap with known detectors are rejected as duplicates.
- **Serverless & Replay Mode**:
  - In production and serverless environments, the agent operates in deterministic replay mode by default using cryptographically hashed prompt fixtures in `data/agent_cache/`.
  - Live model execution requires setting `AGENT_LIVE=1` alongside `ANTHROPIC_API_KEY`.

---

## 4. Recovery Execution

- **Simulated vs Live Razorpay Links**:
  - When `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET` are not configured or test keys are used, recovery action generation returns simulated payment links.
  - The recovery API (`POST /api/recovery/{finding_id}`) derives the amount and description entirely from server-side finding state. Any user-supplied payload amount is rejected.
- **Collection Success**: Recoup identifies recoverable funds and generates compliant API payloads (e.g. payment links for fulfilled unpaid orders). Actual collection relies on customer action or merchant bank authorization.
