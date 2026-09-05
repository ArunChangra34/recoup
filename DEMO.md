# Recoup — 3-Minute Hackathon Demo Script

## 0:00 – 0:30: The Problem & Structural Guarantee
"Merchants leak millions through subtle data anomalies: duplicate refunds, captured payments never settled, fee overcharges, and unbilled subscription drifts. Traditional rule engines miss unimagined leaks, while standard LLMs hallucinate numbers. Recoup solves this with a strict architecture: **LLMs propose hypotheses; DuckDB SQL produces the evidence.** Every rupee shown is strictly an executed query result."

## 0:30 – 1:15: Findings Console & Exact Evidence
- Open `http://localhost:5173` (or running demo).
- Highlight header metrics: Total recoverable rupees (₹8,78,554.95), finding counts.
- Expand a `FULFILLED_UNPAID` finding: Show exact DuckDB SQL, primary key evidence row (`orders`, `order_id`), and click **Execute Recovery Action** to generate a live Razorpay test-mode payment link.

## 1:15 – 2:00: LLM Discovery Agent & Rejected Hypotheses
- Switch filter to **Discovered by Agent**. Point out novel leak types discovered beyond the 12 base detectors.
- Click **Rejected Hypotheses** tab. Explain: "Showing what the AI rejected is a stronger trust signal than showing only what it accepted. It proves the agent verifies SQL evidence before surfacing claims."

## 2:00 – 2:45: Honest Evaluation Benchmark
- Click **Eval Benchmark** tab.
- Explain precision (43.23%), 100% Rupee Recall, and degradation testing under 30% noise.
- Emphasize the import boundary test (`pytest tests/test_import_boundary.py`) proving generator code and detector code never cross-import.

## 2:45 – 3:00: Limitations & Conclusion
- Mention limitations (synthetic schema vs edge-case CSV variations).
- Conclude: "Recoup turns payment auditing from a speculative AI exercise into a proven financial recovery engine."
