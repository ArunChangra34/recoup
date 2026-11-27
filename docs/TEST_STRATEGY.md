# Recoup Test Strategy

## 1. Overview & Quality Philosophy

Recoup operates as an automated financial revenue recovery engine. Because financial reconciliation dictates real monetary movements (payment links, fee claim memos, plan patches), the system enforces a strict quality standard:
- **Zero Hallucination**: No monetary value is ever authored by an LLM. Every amount is computed by executed DuckDB SQL.
- **Strict Determinism**: Zero fixed sleeps (`waitForTimeout` forbidden), zero flaky retries (`retries: 0` across all runners), fixed pseudorandom seeds (42, 43, 44), and deterministic offline replay fixtures for AI components.
- **Fail-Fast Defense**: Any regression in precision, recall, rupee recovery, schema conformity, or accessibility instantly halts the build.

---

## 2. Testing Layers & Architecture

```
                  ┌──────────────────────────────┐
                  │    Evaluation Gate (3-Seed)  │  Precision >= 95%, Recall >= 95%,
                  │   Clean & Noisy Benchmarks   │  Rupee Recall >= 95%, FP <= 50/100k
                  └──────────────┬───────────────┘
                                 │
                  ┌──────────────┴───────────────┐
                  │   Playwright E2E & A11y UI   │  Desktop & Mobile, Axe-core WCAG AA,
                  │      (e2e/tests/*.ts)        │  Keyboard navigation, Dark mode
                  └──────────────┬───────────────┘
                                 │
                  ┌──────────────┴───────────────┐
                  │    API & OpenAPI Contracts   │  Ajv Schema Validation against /openapi.json,
                  │     (e2e/api-tests/*.ts)     │  Money invariants, Negative cases, CORS
                  └──────────────┬───────────────┘
                                 │
                  ┌──────────────┴───────────────┐
                  │    Pytest Unit & Security    │  Detectors, AST Guard, Replay Cache,
                  │        (tests/*.py)          │  Import Boundaries, Resilience
                  └──────────────────────────────┘
```

### Layer 1: Pytest Unit & Security Suite (`tests/`)
- **What it protects**:
  - Deterministic SQL detector correctness across all 9 supported leak patterns.
  - AST security guard: statement parsing, table access whitelisting, write-operation rejection (`DROP`, `DELETE`, `INSERT`, `ALTER`), comment stripping, filesystem access prevention.
  - LLM discovery agent: hypothesis schema verification, rate-limit bounded retries (HTTP 429), cache hash validation, and deterministic replay mode without API keys.
  - Import boundary isolation: verifies `synth/` (ground truth) and `recoup/detectors/` never import each other.
  - Quality gate CLI unit tests (`tests/test_eval_gate.py`): verifies gate passes on healthy metrics and fails non-zero on any single breach.
- **Execution**: `pytest tests/ -q`

### Layer 2: API Contract & Invariant Suite (`e2e/api-tests/`)
- **What it protects**:
  - Schema conformity: fetches `/openapi.json` from the live FastAPI server and strictly validates all responses (`/api/health`, `/api/summary`, `/api/groups`, `/api/findings`, `/api/rejected`, `/api/eval`) with `ajv`. Rejects any extra or missing fields (`additionalProperties: false`).
  - Money invariants: ensures every `amount_paise` is an integer > 0, sum of groups equals summary total, and paginated findings sum strictly to summary total.
  - Edge & negative handling: unknown finding IDs return 404 JSON, query limits > 200 return 422, negative offsets return 422, wrong HTTP methods return 405, client-tampered recovery amounts are safely ignored.
  - Security headers: verifies disallowed CORS origins receive no `Access-Control-Allow-Origin` headers.
- **Execution**: `cd e2e && npx playwright test api-tests/`

### Layer 3: End-to-End & Accessibility Suite (`e2e/tests/`)
- **What it protects**:
  - Critical user journeys: summary hero display, leak group expansion, SQL code viewing, primary key evidence lines, pagination, and simulated Razorpay recovery actions.
  - Dual responsive form factors: Desktop (`1280x800`) and Mobile (`390x844`).
  - Accessibility: automated WCAG 2.1 AA audits via `@axe-core/playwright` across all tabs in both light and dark themes with zero serious or critical violations.
  - Keyboard navigation: full Tab, Enter, Space traversal with visible focus rings.
  - Theme stability: dark mode toggle persistence across page reloads and flashless first paint under system color-scheme preference.
  - Resilience: simulates slow network APIs and graceful 500 error banners.
- **Execution**: `cd e2e && npx playwright test tests/`

### Layer 4: Multi-Seed Benchmark Evaluation Gate (`eval/`, `scripts/check_eval_gate.py`)
- **What it protects**:
  - Real detector performance against synthetic ground truth across 3 distinct seeds (42, 43, 44).
  - Immunity to noise: evaluates on 30% row perturbation datasets (perturbed fees and timestamps).
  - Hard negative discrimination: tests 70 planted edge cases (partial refunds, retry-paid orders, proration discounts) to ensure zero false alarms.
- **Execution**: `make eval && python scripts/check_eval_gate.py`

---

## 3. What Is NOT Covered

To maintain honest documentation, the following areas are outside current automated coverage:
1. **Live Payment Gateway Settlements**: Real banking clearing house network calls (e.g. live Razorpay capture/settlement webhooks). These are mocked/simulated in test mode.
2. **Multi-Tenant Database Separation**: Current architecture tests single-merchant SQLite/DuckDB ledgers in memory. Multi-tenant database tenancy isolation is not covered.
3. **Multi-Currency Conversions**: Amounts are tested exclusively in Indian Paise (`INR`). Foreign exchange rates for international cards are treated as fixed ledger amounts.
4. **Browser Matrix beyond Chromium**: CI executes on Chromium; Safari (WebKit) and Firefox are verified manually for major releases.

---

## 4. Determinism Guarantee

Flakiness undermines automated quality controls. Determinism is enforced through:
- **No Sleeps**: Never use `setTimeout` or `page.waitForTimeout()`. All assertions rely on Playwright web-first assertions and auto-waiting (`expect(locator).toBeVisible()`).
- **Zero Retries (`retries: 0`)**: Flaky tests are treated as bugs and fixed immediately rather than concealed behind retry counters.
- **Committed Replay Cache**: AI discovery outputs are recorded into `data/agent_cache/` keyed by `sha256(model + prompt)`. CI runs completely offline without network or API token dependency.
- **Isolated Ports & Clean Teardown**: Vite preview and Uvicorn servers bind to localhost (`127.0.0.1`) with dynamic reuse controls.
