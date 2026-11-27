"""
LLM Discovery Agent with record & replay cache and multi-round evidence verification loop.
Strictly adheres to: The LLM proposes hypotheses; SQL produces the evidence.
"""
import hashlib
import json
import logging
import os
import re
from pathlib import Path
from typing import List, Dict, Any, Optional, Set
from recoup.db import DBManager, GuardedSQLError
from recoup.schemas import Finding, EvidenceRow
from recoup.discovery.profiler import profile_database
from recoup.discovery.prompts import SYSTEM_PROMPT, build_hypothesis_prompt
from recoup.ranking import jaccard_similarity

logger = logging.getLogger(__name__)

PRIMARY_KEYS = {
    "payments": "payment_id",
    "orders": "order_id",
    "refunds": "refund_id",
    "settlements": "settlement_id",
    "settlement_items": "settlement_id",
    "subscriptions": "subscription_id",
    "plans": "plan_id",
    "invoices": "invoice_id",
    "disputes": "dispute_id"
}

def get_cache_dir() -> Path:
    env_dir = os.getenv("AGENT_CACHE_DIR")
    if env_dir:
        p = Path(env_dir)
    else:
        p = Path(__file__).resolve().parents[2] / "data" / "agent_cache"
        
    try:
        p.mkdir(parents=True, exist_ok=True)
        # Test writability
        test_file = p / ".writable_check"
        test_file.touch()
        test_file.unlink()
        return p
    except Exception:
        fallback = Path("/tmp/recoup_agent_cache")
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback

def compute_prompt_hash(prompt: str) -> str:
    return hashlib.sha256(prompt.strip().encode("utf-8")).hexdigest()

class DiscoveryAgent:
    def __init__(self, db: DBManager, client: Any = None):
        self.db = db
        self.client = client
        self.api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
        self.model_name = os.getenv("ANTHROPIC_MODEL", "claude-3-7-sonnet-20250219")
        self.status = "unavailable"
        self.rejected_hypotheses: List[Dict[str, Any]] = []
        self.cache_dir = get_cache_dir()

    def _get_table_count(self, table_name: str) -> int:
        try:
            _, rows = self.db.execute_read_only(f"SELECT COUNT(*) FROM {table_name}")
            return rows[0][0] if rows else 0
        except Exception:
            return 0

    def _verify_entity_exists(self, table_name: str, pk_col: str, entity_id: str) -> bool:
        try:
            cleaned_id = str(entity_id).replace("'", "''")
            _, rows = self.db.execute_read_only(f"SELECT 1 FROM {table_name} WHERE {pk_col} = '{cleaned_id}' LIMIT 1")
            return len(rows) > 0
        except Exception:
            return False

    def _parse_llm_json(self, raw_text: str) -> List[Dict[str, Any]]:
        text = raw_text.strip()
        if "```" in text:
            # Extract content from code block
            match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text)
            if match:
                text = match.group(1).strip()
        data = json.loads(text)
        if not isinstance(data, list):
            raise ValueError("Expected top-level JSON array of hypotheses.")
        return data

    def run_discovery_loop(
        self,
        covered_leak_types: List[str],
        detector_findings: Optional[List[Finding]] = None,
        max_rounds: int = 3
    ) -> List[Finding]:
        detector_findings = detector_findings or []
        accepted_findings: List[Finding] = []
        self.rejected_hypotheses = []

        # Gather existing detector evidence IDs for collision detection
        detector_evidence_keys = {
            f"{ev.table}:{ev.primary_key}:{ev.primary_key_value}"
            for f in detector_findings
            for ev in f.evidence
        }

        db_profile = profile_database(self.db, covered_leak_types)

        for round_num in range(1, max_rounds + 1):
            prompt = build_hypothesis_prompt(db_profile, self.rejected_hypotheses)
            prompt_hash = compute_prompt_hash(prompt)
            cache_file = self.cache_dir / f"{prompt_hash}.json"

            response_text = None

            is_live_requested = os.getenv("AGENT_LIVE", "0").strip().lower() in ("1", "true", "yes")
            should_call_live = (self.client is not None) or (is_live_requested and bool(self.api_key and self.api_key != "your_anthropic_api_key_here"))

            # 1. Check for live client or active API key when live mode is requested
            if should_call_live:
                try:
                    if self.client is None:
                        import anthropic
                        self.client = anthropic.Anthropic(api_key=self.api_key)

                    resp = self.client.messages.create(
                        model=self.model_name,
                        max_tokens=2000,
                        temperature=0.0,
                        system=SYSTEM_PROMPT,
                        messages=[{"role": "user", "content": prompt}]
                    )
                    response_text = resp.content[0].text
                    self.status = "live"
                    # Cache response
                    try:
                        with open(cache_file, "w") as f:
                            json.dump({
                                "model": self.model_name,
                                "prompt_hash": prompt_hash,
                                "prompt": prompt,
                                "response_text": response_text
                            }, f, indent=2)
                    except Exception:
                        pass
                except Exception as e:
                    logger.error(f"Error calling Anthropic API in round {round_num}: {e}")
                    # If live call failed, check if cached fallback exists
                    if cache_file.exists():
                        with open(cache_file, "r") as f:
                            response_text = json.load(f).get("response_text")
                            self.status = "replayed"
                    else:
                        self.status = "unavailable"
                        break
            elif cache_file.exists():
                # Replay from committed cache
                try:
                    with open(cache_file, "r") as f:
                        cached_data = json.load(f)
                    response_text = cached_data.get("response_text")
                    self.status = "replayed"
                except Exception as e:
                    logger.error(f"Error reading cache file {cache_file}: {e}")
                    self.status = "unavailable"
                    break
            else:
                # No key and no cache
                self.status = "unavailable"
                break

            if not response_text:
                break

            # 2. Parse JSON defensively
            try:
                hypotheses = self._parse_llm_json(response_text)
            except Exception as e:
                self.rejected_hypotheses.append({
                    "title": f"Malformed LLM Response (Round {round_num})",
                    "reason": f"Malformed JSON from model: {str(e)}",
                    "sql": ""
                })
                continue

            # 3. Verify each hypothesis through SQL execution & validation
            for hyp in hypotheses:
                title = hyp.get("title", f"Hypothesis_{round_num}")
                rationale = hyp.get("rationale", "")
                sql = hyp.get("sql", "").strip()

                if not sql:
                    self.rejected_hypotheses.append({
                        "title": title, "reason": "No SQL query provided in hypothesis", "sql": ""
                    })
                    continue

                # Step 3a: SQL Guard execution
                try:
                    cols, rows = self.db.execute_read_only(sql, max_rows=500, timeout_sec=5.0)
                except GuardedSQLError as e:
                    self.rejected_hypotheses.append({
                        "title": title, "reason": f"SQL Guard rejected query: {str(e)}", "sql": sql
                    })
                    continue
                except Exception as e:
                    self.rejected_hypotheses.append({
                        "title": title, "reason": f"Query execution error: {str(e)}", "sql": sql
                    })
                    continue

                # Step 3b: Validate returned column names
                col_map = {c.lower(): idx for idx, c in enumerate(cols)}
                if not ({"entity_id", "table_name", "amount_paise"} <= set(col_map.keys())):
                    self.rejected_hypotheses.append({
                        "title": title,
                        "reason": f"Query must return columns (entity_id, table_name, amount_paise), got {cols}",
                        "sql": sql
                    })
                    continue

                # Step 3c: Validate row count and plausibility
                if len(rows) == 0:
                    self.rejected_hypotheses.append({
                        "title": title, "reason": "Query returned 0 evidence rows", "sql": sql
                    })
                    continue

                table_name = str(rows[0][col_map["table_name"]]).lower()
                table_row_count = self._get_table_count(table_name)
                if table_row_count > 50 and len(rows) > (0.5 * table_row_count):
                    self.rejected_hypotheses.append({
                        "title": title,
                        "reason": f"Implausibly broad finding ({len(rows)} rows matches >50% of table {table_name})",
                        "sql": sql
                    })
                    continue

                # Step 3d: Validate amounts are integer paise > 0
                valid_amounts = True
                total_paise = 0
                for r in rows:
                    amt = r[col_map["amount_paise"]]
                    if not isinstance(amt, int) or amt <= 0:
                        valid_amounts = False
                        break
                    total_paise += amt

                if not valid_amounts or total_paise <= 0:
                    self.rejected_hypotheses.append({
                        "title": title, "reason": "amount_paise must be positive integer paise", "sql": sql
                    })
                    continue

                # Step 3e: Verify entity_ids actually exist in the named table
                pk_col = PRIMARY_KEYS.get(table_name, "id")
                entities_exist = True
                missing_id = None
                for r in rows[:10]: # Check sample of entity IDs
                    ent_id = r[col_map["entity_id"]]
                    if not self._verify_entity_exists(table_name, pk_col, ent_id):
                        entities_exist = False
                        missing_id = ent_id
                        break

                if not entities_exist:
                    self.rejected_hypotheses.append({
                        "title": title,
                        "reason": f"Entity ID '{missing_id}' does not exist in table '{table_name}'",
                        "sql": sql
                    })
                    continue

                # Step 3f: Check Jaccard overlap with detector findings
                hyp_evidence_keys = {
                    f"{table_name}:{pk_col}:{r[col_map['entity_id']]}"
                    for r in rows
                }
                overlap_sim = jaccard_similarity(hyp_evidence_keys, detector_evidence_keys)
                if overlap_sim >= 0.3:
                    self.rejected_hypotheses.append({
                        "title": title,
                        "reason": f"Duplicate of existing detector findings (overlap similarity: {overlap_sim:.2f})",
                        "sql": sql
                    })
                    continue

                # All verification checks passed! Create Finding
                finding_slug = re.sub(r"[^a-zA-Z0-9]+", "_", title.upper()).strip("_")
                evidence_rows = [
                    EvidenceRow(
                        table=table_name,
                        primary_key=pk_col,
                        primary_key_value=r[col_map["entity_id"]],
                        columns={"amount_paise": r[col_map["amount_paise"]]}
                    )
                    for r in rows[:25]
                ]

                finding = Finding(
                    finding_id=f"f_disc_{hashlib.sha256(title.encode()).hexdigest()[:8]}",
                    leak_type=f"DISCOVERY_{finding_slug}",
                    title=title,
                    explanation=rationale,
                    amount_paise=int(total_paise),
                    confidence=0.90,
                    evidence=evidence_rows,
                    sql=sql,
                    recovery_action_type="RECONCILIATION_CLAIM",
                    source="discovery"
                )
                accepted_findings.append(finding)

            if len(accepted_findings) >= 3:
                break

        return accepted_findings
