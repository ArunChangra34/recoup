# RECOUP — Fix, Redesign and Deploy: Antigravity Prompt Playbook

Repo: `https://github.com/ArunChangra34/recoup`  ·  Goal: make the project honest, correct, minimal-looking, and live on Vercel.

---

## 0. How to use this file

1. Open the cloned repo in Antigravity. Use **Planning mode** and read each plan before approving it.
2. Paste **Prompt 0 (Global context)** once at the start of the session. Start a fresh conversation for each phase, and paste Prompt 0 again at its top.
3. Run phases **in order** (1 → 9). Each phase ends with a **Verify** block. Do not move on until every check passes.
4. Make one git commit per phase on a branch called `fix/honest-eval-and-deploy`.
5. Never paste real API keys into a prompt or a file. Keys go only into Vercel environment variables and a local `.env` that is git-ignored.

| Phase | What it fixes |
| :-- | :-- |
| 1 | Baseline snapshot and repo hygiene |
| 2 | Synthetic data with hard negatives and real noise injection |
| 3 | A real evaluation harness (no fake metrics) |
| 4 | Detector precision (the over-firing detectors) |
| 5 | SQL guard hardening |
| 6 | The LLM discovery agent (real loop, no hardcoded demo) |
| 7 | API refactor (compute once, safe recovery endpoint, Vercel-ready) |
| 8 | Minimal UI (light and dark mode) |
| 9 | Deploy to Vercel, smoke test, final README and demo |

---

## Prompt 0 — Global context (paste at the top of every phase)

````text
You are working on "Recoup", an AI revenue recovery system for payment ledgers (Razorpay hackathon, Track 3).
Stack: Python 3.12, FastAPI, DuckDB, Pydantic, Anthropic SDK; React + Vite + TypeScript UI in /ui; synthetic data generator in /synth; 12 SQL detectors in /recoup/detectors; evaluation in /eval; tests in /tests.

Core principle that must never be broken:
"The LLM proposes hypotheses; SQL produces the evidence." No monetary figure may come from a language model. Every rupee figure is the return value of an executed SQL query, and every finding carries that query and the primary keys of its evidence rows. All money is integer paise internally and formatted to INR only at the display layer.

Hard rules for every phase:
- Work on branch `fix/honest-eval-and-deploy`. One commit per phase with a clear message.
- Never fabricate, hardcode, scale or "estimate" any metric. Every number reported must come from code that actually ran.
- Never let detector code import from /synth, and never let /synth import from detector code (tests/test_import_boundary.py enforces it). Never read ground_truth.json inside a detector. Never tune a detector by special-casing planted IDs.
- Do not commit secrets, __pycache__, .env, node_modules, .cache, or build output.
- After each change, run the relevant tests and show me the real command output. If something fails, fix it rather than weakening the test.
- Before finishing a phase, list which files changed and the exact commands I should run to verify.
Confirm you understand, then wait for the phase prompt.
````

---

## Phase 1 — Baseline snapshot and repo hygiene

### Prompt 1.1 — Baseline

````text
Phase 1: baseline and hygiene.

1. Create the venv, install the project in editable mode with dev extras (`pip install -e ".[dev]"`), and run `pytest tests/` and `python eval/run_eval.py`. Save the CURRENT outputs to `docs/baseline/` as `pytest.txt`, `eval_stdout.txt`, and a copy of `eval/results.json`. This is the "before" record. Do not change any code yet.
2. Write `docs/baseline/FINDINGS.md` summarising what you observe about the current state. In particular, verify (by reading eval/run_eval.py) and report whether each of these is true:
   - precision is computed as planted/detected instead of true positives/detected
   - recall is detected/planted capped at 1.0 without matching findings to planted leaks
   - the "30% noise degradation" block just multiplies results by constants (0.96, 0.94, 0.95)
   - the clean dataset produces about 1000 findings (about 10,000 false positives per 100k rows)
   Quote the exact lines of code as evidence.
````

### Prompt 1.2 — Hygiene

````text
Phase 1 (continued): repository hygiene.

1. Add a proper root `.gitignore` covering: __pycache__/, *.pyc, .venv/, venv/, .env, .env.*, !.env.example, .pytest_cache/, .cache/, recoup.egg-info/, build/, dist/, .vercel/, ui/node_modules/, ui/dist/, .DS_Store.
2. Remove already-committed junk from git tracking (`git rm -r --cached` for every tracked __pycache__ directory and .pyc file). Do not delete real source files.
3. Align Python version: set `requires-python = ">=3.12"` in pyproject.toml and add a `.python-version` file containing `3.12`.
4. Create `requirements.txt` at the repo root containing ONLY runtime dependencies (fastapi, uvicorn, duckdb, pydantic, anthropic, requests, python-dotenv) with sensible minimum versions. pytest and httpx stay in the dev extras only. Vercel will install from this file.
5. Remove the unused `ui` dependency `lucide-react` later in Phase 8, not now.

Verify: `git status` is clean after commit; `git ls-files | grep -E "__pycache__|\.pyc"` prints nothing; `pytest tests/` still behaves exactly as in the baseline.
````

---

## Phase 2 — Synthetic data: hard negatives and real noise injection

Why: precision is only meaningful if the clean data contains benign look-alikes that a sloppy detector would flag.

### Prompt 2

````text
Phase 2: make the synthetic data honest. First read synth/generate.py, synth/ground_truth.py and every detector in recoup/detectors so you know what each leak type looks like.

1. HARD NEGATIVES. Update synth/generate.py so that BOTH the demo dataset and the clean dataset contain realistic benign cases that look like leaks but are NOT leaks. Examples, adapt to the schema:
   - an order whose first payment attempt failed, then a retry payment was captured (must NOT be FULFILLED_UNPAID)
   - a subscription invoice that is lower than plan price for a legitimate reason (first-cycle proration, a valid discount, a mid-cycle plan change) (must NOT be PLAN_PRICE_DRIFT)
   - partial refunds that sum to less than or equal to the payment (must NOT be DUPLICATE_REFUND or REFUND_EXCEEDS_PAYMENT)
   - a payment captured very recently that has not reached its normal settlement window yet (must NOT be CAPTURED_NOT_SETTLED)
   - a fee within the contract tolerance (data/contracts/fee_contract.json) (must NOT be FEE_OVERCHARGE)
   - a cancelled subscription whose last invoice was legitimately issued before the cancellation date
   Record the hard negatives in a separate `hard_negatives` list inside ground_truth.json so evaluation can report how many were wrongly flagged.
2. The clean dataset must contain ZERO planted leaks but the same hard negatives.
3. NOISE INJECTION. Add a `--noise <fraction>` flag (default 0.0). When set (e.g. 0.3) it perturbs that fraction of rows: timestamps jittered by hours, fee amounts drifted by small paise amounts, a few column values blanked, and ID formatting variations that a robust ingest should tolerate. Noise must never change which rows are real leaks in ground truth. Generate to a separate output dir (e.g. data/demo_noisy).
4. Ground truth entries must keep `leak_type`, `entity_ids`, `amount_paise`, `description`. Make `entity_ids` always include the primary key of the evidence row the matching detector will report (document the mapping per leak type in synth/README.md).
5. Make generation deterministic by `--seed`. Add `make generate-data` targets for demo, clean, and noisy (seed 42, noise 0.3), and support multiple seeds (42, 43, 44) for the evaluation in Phase 3.
6. Keep the import boundary intact. Add tests: determinism per seed, clean dataset has 0 leaks, noisy ground truth equals un-noisy ground truth in leak identities, hard negatives exist in both datasets.

Verify: `pytest tests/` passes; `python synth/generate.py --seed 42 --output data/demo` twice produces identical files (compare hashes); the clean ground_truth.json has total_leaks == 0 and a non-empty hard_negatives list.
````

---

## Phase 3 — A real evaluation harness

### Prompt 3

````text
Phase 3: rewrite eval/run_eval.py so every metric is real. Create eval/matching.py for the matching logic.

MATCHING
- A finding is a TRUE POSITIVE if its leak_type equals a ground-truth leak's leak_type AND at least one of its evidence primary_key_value values appears in that ground-truth leak's entity_ids values. Each ground-truth leak can be matched by at most one finding (greedy by highest overlap); extra findings on the same leak are duplicates and count as false positives.
- A finding that matches nothing is a FALSE POSITIVE. A ground-truth leak with no matching finding is a FALSE NEGATIVE.
- A finding that matches a hard negative is reported separately as a "hard-negative hit".
- Build the per-leak-type mapping of which evidence key matches which entity_ids key by reading the detectors and the generator. Put the mapping in one dict in matching.py with a comment per entry.

METRICS (all computed, none constant-scaled)
- precision = TP / (TP + FP); recall = TP / (TP + FN); F1.
- Rupee recall = sum of ground-truth amount for matched leaks / total ground-truth amount.
- Amount accuracy = share of matched findings whose amount_paise equals the ground-truth amount_paise exactly.
- Per-leak-type table: planted, detected, TP, FP, FN, precision, recall, planted paise, correctly detected paise.
- Clean-dataset false positives: run detectors on the clean dataset; report the number of findings, and findings per 100k payment rows (rows = payments table count).
- Noisy run: load data/demo_noisy (REAL noise injected in Phase 2), run the same detectors, and compute the same metrics. Do not scale any numbers.
- Run every metric over seeds 42, 43, 44 and report the mean and the min/max range.

OUTPUT
- Write eval/results.json with all of the above, the seeds used, the git commit hash, and a timestamp.
- Print a readable table to stdout.
- Add `scripts/update_readme_metrics.py` which rewrites the benchmark table in README.md between `<!-- METRICS:START -->` and `<!-- METRICS:END -->` markers using eval/results.json. Add the markers to README.md.
- Delete every code path that hardcodes or multiplies metrics.

TESTS (tests/test_eval_matching.py)
- A tiny hand-built fixture where you know the exact TP/FP/FN, including a duplicate finding and a hard-negative hit, and assert the exact numbers.
- A test that fails if run_eval.py contains the literals `* 0.96`, `* 0.94` or `* 0.95`.

IMPORTANT: At this point the metrics will look bad (low precision on clean data). That is correct and expected. Do not "fix" them by changing the harness. Show me the real numbers.

Verify: `pytest tests/` passes; `make eval` prints per-type tables; results.json contains noisy_run values that differ from the clean run in a non-constant way.
````

---

## Phase 4 — Detector precision

### Prompt 4

````text
Phase 4: fix detector false positives using the real metrics from Phase 3. Read every file in recoup/detectors and eval/results.json first.

Known problem to start from: on the clean dataset the detectors produced ~1000 findings; FULFILLED_UNPAID reports 35 findings vs 15 planted and PLAN_PRICE_DRIFT 17 vs 10.
- FULFILLED_UNPAID currently joins orders to ANY payment with status != 'captured'. An order with a failed first attempt and a later captured retry is wrongly flagged. Correct logic: flag an order only if it was fulfilled and NO captured payment exists for it (NOT EXISTS captured payment, with captured amount covering the order amount). Report the shortfall amount, not necessarily the full order amount, if only part was captured.
- PLAN_PRICE_DRIFT currently flags every invoice lower than plan price x quantity. Exclude legitimate cases (first-cycle proration, discounts, plan changes mid-cycle) using the data actually present in the schema, and report only the recurring under-billing.
- Audit ALL 12 detectors the same way: for each, run on the clean dataset, inspect each false positive's rows, identify the benign pattern, and tighten the SQL. Do this one detector at a time.

Rules:
- Fix the logic in terms of general business rules, not by referencing planted IDs. Never read ground truth from a detector.
- Keep the Finding schema and `sql` + evidence PK fields. Each finding must still carry its exact query.
- Keep amounts as integer paise.
- Add one unit test per detector in tests/test_detectors.py with a tiny in-memory fixture: one true leak (must fire), one hard negative (must NOT fire). Replace the weak clean-data test with a strict one: the clean dataset must produce 0 findings (or a documented, justified, very small bound).
- Fix ranking.py if duplicates still inflate totals (dedupe by evidence overlap is fine, but check it does not merge distinct leaks).

Targets (measured by `make eval`, mean over 3 seeds): precision >= 0.95, recall >= 0.95, rupee recall >= 0.95, amount accuracy >= 0.95, clean-dataset findings per 100k rows <= 50, noisy-run recall >= 0.85. If a target cannot be met honestly, keep the real number and document why in docs/LIMITATIONS.md. Never edit the harness to hit a target.

Verify: `pytest tests/` passes; `make eval` shows the improved real numbers, with a per-detector before/after table saved at docs/detector_audit.md.
````

---

## Phase 5 — SQL guard hardening

### Prompt 5

````text
Phase 5: harden recoup/db.py. The current guard uses regex keyword blocking, an unused `timeout_sec` parameter and a substring LIMIT check.

Implement:
1. Statement validation with DuckDB itself: use `conn.extract_statements(sql)` and require exactly one statement whose type is SELECT. Reject everything else. Remove the naive ';' substring test (it breaks on a semicolon inside a string literal) and the naive word-boundary keyword scan (it false-positives on harmless text like a column named "call_count" or the string 'copy').
2. Lock the engine after ingestion: after datasets load, run `SET enable_external_access=false;` and `SET lock_configuration=true;` so queries cannot read files, attach databases, or change settings. Ingestion must happen before the lock. Add a `finalize()` method and call it after load.
3. Real timeout: run the query in a way that can be cancelled (a threading.Timer calling `conn.interrupt()`), default 5 seconds, raising GuardedSQLError("timeout").
4. Real row cap: wrap the query as `SELECT * FROM (<query>) LIMIT <max_rows>` instead of searching for the word LIMIT.
5. Use a fresh cursor per call so concurrent API requests do not interfere.
6. Block dangerous table functions explicitly (read_csv, read_parquet, read_json, glob, etc.) as defence in depth, in addition to external access being disabled.

Tests (tests/test_guards.py), each as its own test: valid SELECT passes; WITH passes; two statements rejected; INSERT/UPDATE/DELETE/DROP/CREATE/COPY/ATTACH/PRAGMA rejected; `SELECT 'call; drop' AS x` allowed (semicolon inside a string); `read_csv('/etc/passwd')` rejected; a cross join on large generated series times out within the limit; row cap enforced; `SET` statements rejected after lock.

Verify: `pytest tests/test_guards.py -v` all pass, and the whole suite still passes.
````

---

## Phase 6 — The LLM discovery agent

### Prompt 6

````text
Phase 6: replace the stubbed discovery agent in recoup/discovery/agent.py. Today the no-key path returns one hardcoded finding and one hardcoded "rejected hypothesis", and the live path calls the model, then stops at a comment and returns an empty list inside a bare `except: pass`. Remove all of that.

Build a real loop (max 3 rounds):
1. Profile the database (recoup/discovery/profiler.py): table row counts, column types, null rates, numeric ranges, and the list of leak types already covered by the 12 detectors.
2. Ask the model for 3 to 5 NEW hypotheses as strict JSON: [{"title","rationale","sql"}]. The SQL must be one SELECT returning exactly the columns `entity_id`, `table_name`, `amount_paise` (integer paise). The model must never output a rupee figure in prose that is used as an amount. Use temperature 0 and a JSON-only instruction; parse defensively.
3. Execute each SQL through the guarded executor from Phase 5.
4. VERIFY each result before accepting:
   - at least 1 row and a plausible row count (reject results that touch most of the table)
   - amount_paise is an integer and > 0
   - every entity_id actually exists in the named table (query the primary key)
   - the evidence overlaps detector findings by less than the Jaccard threshold
   Accepted hypotheses become Finding objects with source="discovery", the real SQL, evidence rows, and confidence computed from verification outcomes, not copied from the model.
   Rejected hypotheses are stored with the SPECIFIC reason (guard error, zero rows, nonexistent ids, duplicate of detector X, implausibly broad). Feed rejections back into the next round's prompt.
5. Model name from env `ANTHROPIC_MODEL` (no stale hardcoded default; document in .env.example and tell me to check the current model names in Anthropic's docs). API key from `ANTHROPIC_API_KEY`.
6. RECORD AND REPLAY instead of a fake mock: cache each model response to `data/agent_cache/<sha256-of-prompt>.json`. This directory is COMMITTED. With no API key, the agent replays recorded responses through the same verification pipeline so the demo is deterministic and still real (SQL is really executed). If there is no key AND no cache entry, return an empty list and set status "unavailable". Never invent findings.
7. Expose `agent.status` as one of "live", "replayed", "unavailable" and surface it through the API and the UI.
8. Never swallow exceptions silently: log them and record them as rejected-hypothesis reasons or as agent errors.

Tests (tests/test_agent.py) with a fake Anthropic client: a valid hypothesis is accepted; malformed JSON is handled; a hypothesis containing DROP TABLE is rejected by the guard; a hypothesis returning zero rows is rejected with that reason; a hypothesis with nonexistent entity ids is rejected; a duplicate of a detector is rejected; replay works with no key.

Then tell me the exact one-time command I should run locally WITH my API key to record the cache (for example `python -m recoup.discovery.record`), implement that command, and add it to the Makefile as `make record-agent`. Do not run it with a key yourself.

Verify: `pytest tests/` passes; with no key and no cache, GET /api/findings?source=discovery returns an empty list and the agent status is "unavailable".
````

---

## Phase 7 — API refactor (and Vercel-readiness)

### Prompt 7

````text
Phase 7: refactor recoup/api.py. Today every request re-runs all detectors and the agent, there are deprecated `on_event` hooks, the Razorpay call trusts the amount from the browser, and paths are relative to the working directory.

1. Compute once. At startup (use a FastAPI lifespan, not on_event), load the dataset, run detectors, run the discovery agent, rank, and keep the results in an in-memory `AppState`. Endpoints read from this state. Provide a `get_state()` dependency so tests can inject a state.
2. Resolve all data paths from the package location (`Path(__file__).resolve().parents[1]`), not the current directory, so it works on Vercel.
3. Endpoints (all under /api):
   - GET /api/health -> {"status":"ok","agent":"live|replayed|unavailable"}
   - GET /api/summary -> total recoverable paise and INR, finding counts by source, agent status
   - GET /api/groups -> findings grouped by leak_type: {leak_type, title, count, total_paise, source}
   - GET /api/findings?leak_type=&source=&limit=&offset= -> paginated findings with evidence, sql and recovery_action (cap limit at 200)
   - GET /api/rejected -> rejected hypotheses with specific reasons
   - GET /api/eval -> contents of eval/results.json (404 with a helpful message if absent)
   - POST /api/recovery/{finding_id} -> creates the recovery action. The server looks up the finding and takes the amount and description FROM THE FINDING, never from the request body.
4. Razorpay client: add `timeout=10` to requests, validate that amount is a positive integer within a sane maximum, return a clearly labelled `mode: "mocked" | "test"` and never expose live-mode keys. Keep the mocked fallback when no keys are set but make the UI say it is simulated.
5. CORS: allow only the configured origin from env `ALLOWED_ORIGINS` (default: same origin, no wildcard with credentials).
6. Writable paths: the agent cache directory used at runtime must be configurable and default to /tmp when the filesystem is read-only (Vercel's filesystem is read-only except /tmp). The committed replay cache under data/agent_cache is read-only input.
7. Pydantic request/response models for every endpoint; no raw dict payloads.
8. Tests with FastAPI TestClient (tests/test_api.py): each endpoint returns the right shape; pagination works; recovery endpoint ignores a tampered amount in the body; unknown finding_id returns 404; health works with agent unavailable.

Also create `api/index.py` containing only: `from recoup.api import app` (Vercel's Python runtime looks for an `app` object in api/index.py).

Verify: `pytest tests/` passes; `uvicorn recoup.api:app` starts in under 10 seconds and `curl localhost:8000/api/summary` returns real totals that match `make eval`'s detected counts.
````

---

## Phase 8 — Minimal UI (approved design)

Approved design: a single centered column, light by default, optional dark mode, one teal accent used only for money, Inter for text, JetBrains Mono for SQL. No cards, gradients, icons or shadows.

### Design tokens (give these to Antigravity exactly)

| Token | Light | Dark |
| :-- | :-- | :-- |
| `--bg` | `#FAFAF9` | `#111113` |
| `--ink` | `#18181B` | `#F4F4F5` |
| `--muted` | `#71717A` | `#A1A1AA` |
| `--sub` | `#52525B` | `#A1A1AA` |
| `--line` | `#E7E5E4` | `#2E2E33` |
| `--codefg` | `#3F3F46` | `#D4D4D8` |
| `--codebg` | `#F4F4F2` | `#1C1C1F` |
| `--accent` | `#0F766E` | `#2DD4BF` |
| `--onaccent` | `#FFFFFF` | `#042F2E` |

### Prompt 8

````text
Phase 8: rebuild the UI in /ui to match the approved minimal design exactly. Keep React 19 + Vite + TypeScript. Remove `lucide-react` and Tailwind classes; use one plain CSS file with the CSS variables below (Tailwind may stay installed only if you actually use it, otherwise remove it). Remove the old "TRACK 3" badge, indigo/slate styling, and every hardcoded `http://localhost:8000`; call the API with RELATIVE URLs (`/api/...`) and use a Vite dev proxy to localhost:8000 in vite.config.ts.

DESIGN TOKENS (define on :root for light, and on [data-theme="dark"] for dark)
light: --bg #FAFAF9; --ink #18181B; --muted #71717A; --sub #52525B; --line #E7E5E4; --codefg #3F3F46; --codebg #F4F4F2; --accent #0F766E; --onaccent #FFFFFF
dark:  --bg #111113; --ink #F4F4F5; --muted #A1A1AA; --sub #A1A1AA; --line #2E2E33; --codefg #D4D4D8; --codebg #1C1C1F; --accent #2DD4BF; --onaccent #042F2E
Fonts: Inter (400/500/600) for text, JetBrains Mono (400) for SQL, loaded from Google Fonts with display=swap. Base font size 14px, line-height 1.5. Page background var(--bg), text var(--ink).

LAYOUT
- One centered column, max-width 960px, padding 40px 24px 64px, vertical gap 40px between header and content. Fluid; at phone width everything stacks and nothing overflows horizontally.
- HEADER (flex, wrap, space-between, gap 16px):
  - left: wordmark "RECOUP" in ALL CAPS, 18px, weight 600, letter-spacing 0.12em; next to it the muted 13px text "Revenue recovery for payment ledgers".
  - right: a nav of buttons: "Findings", "Evaluation", "Rejected". Each button padding 6px 14px, radius 8px, 13px, weight 500, no border. Active tab: background var(--line), color var(--ink). Inactive: transparent, color var(--muted).
  - then a theme toggle button (margin-left 8px, 1px solid var(--line) border, radius 8px, transparent bg, 13px/500) whose label is "Dark mode" in light theme and "Light mode" in dark theme, with aria-label "Switch between light and dark mode".
- THEME: on first load use the saved choice from localStorage (wrapped in try/catch), otherwise prefers-color-scheme. Set `data-theme` on <html> BEFORE first paint with a tiny inline script in index.html to avoid a flash. Save the choice on toggle.

FINDINGS TAB
- Top block: muted 13px label "Recoverable revenue"; value in 48px, weight 600, letter-spacing -0.03em, color var(--accent) (format with Intl en-IN, INR, from /api/summary); beneath it a muted 13px line: "{N} findings · every figure is the result of an executed SQL query".
- Source filter row: muted label "Source" then three pill buttons "All", "Detectors", "Agent" (13px, padding 4px 12px, radius 999px). Selected pill: background var(--ink), color var(--bg), border var(--ink). Others: transparent, 1px solid var(--line), color var(--sub). Filter calls /api/groups?source=....
- List of leak types (data from /api/groups), top border 1px var(--line); each row has a bottom border 1px var(--line):
  - The row is a full-width <button> (aria-expanded) with: leak-type name (flex 1 1 240px, weight 500), "{count} found" (muted 13px, fixed 80px), amount (fixed 120px, right-aligned, weight 500). Wraps on small screens.
  - When expanded (first row open by default), show beneath it: a code box (JetBrains Mono 12px, line-height 1.7, background var(--codebg), color var(--codefg), radius 8px, padding 16px, horizontally scrollable, whitespace pre) containing the REAL executed SQL of that leak type; then a line "Evidence: {table} · {primary_key} · {value}" in 13px var(--sub) with mono for the identifier and "and N more rows"; a small "Show more rows" control that pages through /api/findings?leak_type=...&limit=5&offset=...; then a primary button "Create recovery action" (padding 8px 16px, background var(--accent), color var(--onaccent), no border, radius 8px, 13px/500).
  - Clicking "Create recovery action" calls POST /api/recovery/{finding_id}. Show the result inline underneath in plain text: the payment-link URL or the memo, and a clear label "Simulated (no Razorpay keys configured)" when mode is "mocked". Show an inline error message on failure.
- Show ALL leak types (no "+ N more" placeholder). Include a small agent status line under the filter row: "Discovery agent: live / replayed from recorded run / unavailable".

EVALUATION TAB
- Title "Evaluation" (24px, weight 600, letter-spacing -0.02em) with a muted 13px caption: "Findings matched to planted leaks by ID. Noise run uses real noise injection."
- A 2-column grid (1px gap showing var(--line) lines, 1px border, radius 12px, overflow hidden) of metric cells, each padding 24px with a muted 13px label and a 32px/600 value: Precision, Recall, Rupee recall, False positives per 100k rows. Values come from /api/eval (mean across seeds). Below it a small plain table of per-leak-type results and a second small block for the noisy-run numbers. Show "—" only if the value is absent.

REJECTED TAB
- Title "Rejected hypotheses" with the caption "Ideas the agent proposed that SQL evidence did not support." Then a list (top border var(--line), each item bordered below, padding 16px 0): hypothesis title in weight 500, then the specific reason in 13px var(--sub). If empty, show a muted line explaining the agent status.

ACCESSIBILITY AND QUALITY
- Real <button> and <a> elements only, visible focus ring (2px, color = currentColor, offset 2px), text contrast >= 4.5:1 in BOTH themes, touch targets >= 36px high on mobile, no emoji, no icons, no shadows, no gradients.
- Loading and error states for every fetch (plain muted text). No console errors. TypeScript strict, `npm run lint` and `npm run build` must pass.
- Split App.tsx into small components (Header, Findings, LeakRow, Evaluation, Rejected) and a tiny api.ts. Keep it simple.

Verify: `cd ui && npm ci && npm run lint && npm run build` pass; run the backend and `npm run dev`, then show me screenshots of all three tabs in light and dark at desktop width (1280px) and phone width (390px). Compare with the design tokens above and fix any mismatch.
````

---

## Phase 9 — Deploy to Vercel

Layout decision: one Vercel project. The Vite build is served as static files and FastAPI runs as a Python Vercel Function under `/api`. Vercel's Python functions currently have a 500 MB unzipped bundle limit, and the filesystem is read-only except `/tmp`. Antigravity should still re-check the current Vercel docs before configuring.

### Prompt 9.1 — Vercel configuration

````text
Phase 9a: prepare the repo for Vercel. First check the CURRENT Vercel documentation for deploying FastAPI / Python Functions alongside a static Vite frontend (Python runtime, `api/index.py`, `vercel.json` rewrites, `includeFiles` / `excludeFiles`, and the newer "Services" option) and tell me which approach you will use and why before you change anything.

Default plan (adjust only if the docs say otherwise):
1. `api/index.py` exists with `from recoup.api import app`. `requirements.txt` at the root lists runtime deps only. `.python-version` is 3.12.
2. Create `vercel.json`:
   - build the UI with `cd ui && npm ci && npm run build` and serve `ui/dist` as the output directory (framework: none / Other)
   - rewrite `/api/(.*)` to the Python function so FastAPI sees the original path; add an SPA fallback for non-/api routes to /index.html
   - function config for `api/index.py`: `includeFiles` must bundle `data/demo/**`, `data/contracts/**`, `data/agent_cache/**` and `eval/results.json`; `excludeFiles` should drop `ui/**`, `tests/**`, `synth/**`, `docs/**`, `data/clean/**`, `data/demo_noisy/**` and node_modules. Make sure excludeFiles does NOT remove anything the API reads at runtime.
   - set `maxDuration` sensibly.
3. Make the app Vercel-safe: no writes outside /tmp, no background threads or processes, startup work (ingest + detectors + agent replay) must finish within the function's startup budget. Measure cold-start time locally and report it.
4. Read configuration from environment variables only: ANTHROPIC_API_KEY, ANTHROPIC_MODEL, RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET, ALLOWED_ORIGINS. Update .env.example with the names (no values). In production the agent must run in replay mode by default (no live model calls per visitor) unless a `AGENT_LIVE=1` variable is set.
5. Test locally with `vercel dev` (or `npx vercel dev`): the UI loads at `/`, `/api/health` works, the three tabs load real data, and the recovery action returns a simulated link.
6. FALLBACK if bundling DuckDB or startup time proves a problem: add `make snapshot`, which runs the full pipeline offline and writes static JSON (summary, groups, findings pages, rejected, eval) to `ui/public/data/`. The UI should then read these JSON files when `/api` is unavailable, and the recovery button should be disabled with the note "Recovery actions need the live API". Only build this fallback if the primary approach fails.

Verify: `vercel build` completes without errors and reports function size well under the limit; `vercel dev` smoke test passes.
````

### Prompt 9.2 — Deploy and smoke test

````text
Phase 9b: deploy. Use the Vercel CLI.
1. Run `npx vercel --version`. Run `npx vercel login` and pause so I can complete the login in my browser. Then `npx vercel link` to create/link a project named "recoup".
2. Pause and tell me exactly which environment variables to add and how: `vercel env add ANTHROPIC_API_KEY production` (and preview), `ANTHROPIC_MODEL`, `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` (TEST-mode keys only), `ALLOWED_ORIGINS`. I will type the secrets myself. Do not read, print or commit any secret.
3. Run a preview deploy with `npx vercel` and smoke test the preview URL with curl: /api/health, /api/summary, /api/groups, /api/eval, and the HTML at /. Report status codes and the first few lines of each response.
4. If everything passes, run `npx vercel --prod`, then repeat the smoke tests on the production URL.
5. Open the production URL and confirm: RECOUP wordmark in capitals, the Dark mode toggle works and persists across reload, all three tabs load, a recovery action returns a labelled simulated (or test-mode) link, no console errors, and the phone layout (390px) has no horizontal scroll.
6. Optional: connect the GitHub repo in the Vercel dashboard so every push to main redeploys. Tell me the clicks needed rather than doing it.
Report the production URL and a short checklist of what passed.
````

### Prompt 9.3 — README, demo script and limitations

````text
Phase 9c: documentation that matches reality.
1. Run `make eval` and then `python scripts/update_readme_metrics.py` so the README table shows the real, current numbers (mean across seeds with min-max range, clean-data false positives per 100k rows, and the real noisy-run results). Remove every old hardcoded number (43.23%, 100%, 878,554.95, 222,589, 94%, 95%).
2. Rewrite README.md: one-paragraph pitch, the core principle, architecture diagram (keep the mermaid), quick start, how evaluation works (matching rules, hard negatives, noise injection, seeds), the discovery agent (live vs replayed vs unavailable, what verification means), deployment on Vercel with the live URL, and an honest Limitations section (synthetic data, matching assumptions, what the agent can and cannot do).
3. Update DEMO.md to a 3-minute script that uses the real numbers and the new UI (RECOUP header, theme toggle, grouped findings with real SQL, Rejected tab, Evaluation tab, recovery action shown as simulated).
4. Write docs/LIMITATIONS.md and docs/detector_audit.md if not already present.

Verify: grep the repo for the old fabricated numbers and the strings `localhost:8000` in /ui/src; both should find nothing.
````

---

## Final acceptance checklist (run this yourself at the end)

- [ ] `pytest tests/` passes (detectors, guard, agent, API, eval matching, import boundary)
- [ ] `make eval` prints real per-type tables; `eval/run_eval.py` contains no constant multipliers
- [ ] Clean dataset findings are near zero; precision and recall are at least 0.95 on the demo dataset, or the gap is documented honestly
- [ ] The noisy run uses injected noise, not scaled numbers
- [ ] Discovery agent: no hardcoded findings; status shows live, replayed or unavailable
- [ ] Recovery endpoint ignores any amount sent by the browser
- [ ] UI matches the approved design in both themes and on a phone
- [ ] Production URL on Vercel loads, `/api/health` is ok, secrets exist only in Vercel env vars
- [ ] README and DEMO.md show only numbers produced by code that ran

## If something goes wrong

- **Metrics got worse after Phase 3**: expected, that is the honest baseline. Continue to Phase 4.
- **Vercel says the function is too large**: ask Antigravity to measure the bundle, tighten `excludeFiles`, and drop unused dependencies. As a last resort use the snapshot fallback in Prompt 9.1.
- **API routes 404 on Vercel**: ask Antigravity to compare the request path seen by FastAPI with the rewrite rule and adjust either the rewrite or a router prefix, then redeploy a preview.
- **Agent shows "unavailable" in production**: run `make record-agent` locally once with your API key, commit `data/agent_cache/`, and redeploy.
