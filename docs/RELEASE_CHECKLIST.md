# Recoup Release Checklist & Deployment Sign-Off

This checklist must be executed and fully satisfied prior to tagging any production release or merging into `main`.

---

## 1. Automated Verification Gates

Execute all automated gates locally or verify green CI workflow execution on GitHub Actions:

- [ ] **Python Unit & Security Suite**:
  ```bash
  pytest tests/ -q
  ```
  *Requirement: 52+ tests passing with zero failures and zero warnings.*

- [ ] **Import Boundary Verification**:
  ```bash
  pytest tests/test_import_boundary.py -v
  ```
  *Requirement: Strict isolation between `synth/` and `recoup/detectors/`.*

- [ ] **Multi-Seed Benchmark Evaluation**:
  ```bash
  make eval
  ```
  *Requirement: Runs seeds 42, 43, and 44 across clean, demo, and 30% noisy datasets.*

- [ ] **Evaluation Quality Gate Check**:
  ```bash
  python scripts/check_eval_gate.py
  ```
  *Requirement: Exits with code 0. Table confirms:*
  - *Mean Precision >= 95.00%*
  - *Mean Recall >= 95.00%*
  - *Rupee Recall >= 95.00%*
  - *Amount Accuracy >= 95.00%*
  - *Clean FP / 100k Rows <= 50.00*
  - *Noisy Recall (30% noise) >= 85.00%*
  - *Hard Negative Hits == 0*

- [ ] **Frontend Lint and Production Build**:
  ```bash
  cd ui && npm run lint && npm run build
  ```
  *Requirement: TypeScript compilation succeeds; zero ESLint warnings; assets bundled in `ui/dist`.*

- [ ] **Playwright End-to-End Suite (Desktop & Mobile)**:
  ```bash
  cd e2e && npx playwright test
  ```
  *Requirement: All 48 tests pass (30 e2e UI + 18 API) on desktop (1280x800) and mobile (390x844). Retries set to 0.*

- [ ] **Accessibility Audit**:
  *Requirement: Zero serious or critical violations reported by Axe-core across Findings, Evaluation, and Rejected tabs in both Light and Dark themes.*

---

## 2. Environment Configuration Check

- [ ] **LLM Configuration**:
  - `GROQ_API_KEY`: Verified set in Vercel environment variables (production).
  - `GROQ_MODEL`: Set to supported production model (e.g., `openai/gpt-oss-120b`).
  - `AGENT_LIVE`: Defaults to `0` (replayed cache mode) unless live discovery is explicitly approved.
- [ ] **Payment Gateway Configuration**:
  - `RAZORPAY_KEY_ID` & `RAZORPAY_KEY_SECRET`: If configured, verified test mode keys; if absent, verified simulated fallback operates cleanly.
- [ ] **CORS Origins**:
  - `ALLOWED_ORIGINS`: Contains production domain and preview URLs.

---

## 3. Post-Deployment Smoke Check

Immediately following Vercel preview or production deployment:

- [ ] **Execute Post-Deploy Smoke Workflow**:
  Trigger GitHub Action `.github/workflows/post-deploy-smoke.yml` with `base_url`:
  ```bash
  cd e2e && E2E_BASE_URL="https://recoup.vercel.app" npx playwright test --grep @smoke
  ```
  *Requirement: Page loads with zero console errors, zero failed network requests, header displays "RECOUP", and recoverable revenue matches API.*

---

## 4. GO / NO-GO Decision Rule

```
                               ┌─────────────────────────────────┐
                               │ Are ALL Automated Tests Green?  │
                               │ (Unit, E2E, A11y, API)          │
                               └────────────────┬────────────────┘
                                                │
                                    YES         │        NO
                       ┌────────────────────────┴────────────────────────┐
                       ▼                                                 ▼
        ┌───────────────────────────────┐                 ┌─────────────────────────────┐
        │ Did Evaluation Gate Pass All  │                 │                             │
        │ 7 Thresholds (results.json)?  │                 │         NO-GO               │
        └──────────────┬────────────────┘                 │   Block Deployment          │
                       │                                  │   Fix root cause            │
            YES        │        NO                        │   Do not bypass or retry    │
       ┌───────────────┴───────────────┐                  │                             │
       ▼                               ▼                  └─────────────────────────────┘
┌──────────────┐                 ┌─────────────┐                         ▲
│              │                 │             │                         │
│    GO        │                 │   NO-GO     ├─────────────────────────┘
│ Sign-Off     │                 │   Blocked   │
│ Production   │                 └─────────────┘
└──────────────┘
```

> **STRICT RULE**: Under no circumstances should a release proceed if any single test fails or if any evaluation metric falls below its gate threshold. Retries are set to 0. Flaky tests must be diagnosed and fixed before deployment.
