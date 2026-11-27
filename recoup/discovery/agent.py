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
from typing import List, Dict, Any, Optional
from recoup.db import DBManager, GuardedSQLError
from recoup.schemas import Finding, EvidenceRow
from recoup.discovery.profiler import profile_database
from recoup.discovery.prompts import build_hypothesis_prompt
from recoup.discovery.llm_client import LLMClient, DEFAULT_GROQ_MODEL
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
    except Exception as e:
        logger.debug(f"Cache dir {p} not writable ({e}); using /tmp fallback")
        fallback = Path("/tmp/recoup_agent_cache")
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback

def compute_cache_key(model: str, prompt: str) -> str:
    """Computes cache key based on sha256(model + prompt)."""
    return hashlib.sha256((model.strip() + prompt.strip()).encode("utf-8")).hexdigest()

class DiscoveryAgent:
    def __init__(self, db: DBManager, client: Any = None):
        self.db = db
        self.client = client
        self.api_key = os.getenv("GROQ_API_KEY", "").strip()
        self.model_name = os.getenv("GROQ_MODEL", DEFAULT_GROQ_MODEL).strip()
        self.status = "unavailable"
        self.rejected_hypotheses: List[Dict[str, Any]] = []
        self.errors: List[str] = []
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

    def _parse_llm_json(self, raw_data: Any) -> List[Dict[str, Any]]:
        """Parses LLM response which may be a dict, string, or list."""
        if isinstance(raw_data, str):
            text = raw_data.strip()
            if "```" in text:
                match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text)
                if match:
                    text = match.group(1).strip()
            data = json.loads(text)
        elif isinstance(raw_data, (dict, list)):
            data = raw_data
        else:
            raise ValueError(f"Unexpected response type: {type(raw_data)}")

        if isinstance(data, dict):
            if "hypotheses" in data and isinstance(data["hypotheses"], list):
                return data["hypotheses"]
            # If dict itself has hypothesis keys
            if "sql" in data:
                return [data]
            raise ValueError("Expected JSON object with 'hypotheses' array.")
        elif isinstance(data, list):
            return data
        else:
            raise ValueError("Expected JSON array or object of hypotheses.")

    def run_discovery_loop(
        self,
        covered_leak_types: List[str],
        detector_findings: Optional[List[Finding]] = None,
        max_rounds: int = 3
    ) -> List[Finding]:
        detector_findings = detector_findings or []
        accepted_findings: List[Finding] = []
        self.rejected_hypotheses = []
        self.errors = []

        # Gather existing detector evidence IDs for collision detection
        detector_evidence_keys = {
            f"{ev.table}:{ev.primary_key}:{ev.primary_key_value}"
            for f in detector_findings
            for ev in f.evidence
        }

        db_profile = profile_database(self.db, covered_leak_types)

        for round_num in range(1, max_rounds + 1):
            prompt = build_hypothesis_prompt(db_profile, self.rejected_hypotheses)
            cache_key = compute_cache_key(self.model_name, prompt)
            cache_file = self.cache_dir / f"{cache_key}.json"

            # Check legacy cache key fallback if model+prompt cache doesn't exist
            if not cache_file.exists():
                legacy_key = hashlib.sha256(prompt.strip().encode("utf-8")).hexdigest()
                legacy_file = self.cache_dir / f"{legacy_key}.json"
                if legacy_file.exists():
                    cache_file = legacy_file

            response_data = None

            is_live_requested = os.getenv("AGENT_LIVE", "0").strip().lower() in ("1", "true", "yes")
            should_call_live = (self.client is not None) or (
                is_live_requested and bool(self.api_key and self.api_key != "your_groq_api_key_here")
            )

            # 1. Live execution
            if should_call_live:
                try:
                    if self.client is None:
                        self.client = LLMClient(api_key=self.api_key, model=self.model_name)

                    response_data = self.client.complete_json(prompt)
                    self.status = "live"

                    # Save to cache
                    try:
                        with open(self.cache_dir / f"{cache_key}.json", "w") as f:
                            json.dump({
                                "model": self.model_name,
                                "cache_key": cache_key,
                                "prompt": prompt,
                                "response": response_data
                            }, f, indent=2)
                    except Exception as e:
                        logger.warning(f"Could not persist agent cache to {cache_file}: {e}")

                except Exception as e:
                    err_msg = f"Groq API error in round {round_num}: {e}"
                    logger.error(err_msg)
                    self.errors.append(err_msg)

                    # If live call failed, check if cached fallback exists
                    if cache_file.exists():
                        try:
                            with open(cache_file, "r") as f:
                                cached_json = json.load(f)
                            response_data = cached_json.get("response") or cached_json.get("response_text")
                            self.status = "replayed"
                        except Exception as e_cache:
                            logger.error(f"Error reading cache fallback: {e_cache}")
                            self.status = "unavailable"
                            break
                    else:
                        self.status = "unavailable"
                        break

            # 2. Replay from cache
            elif cache_file.exists():
                try:
                    with open(cache_file, "r") as f:
                        cached_json = json.load(f)
                    response_data = cached_json.get("response") or cached_json.get("response_text")
                    self.status = "replayed"
                except Exception as e:
                    logger.error(f"Error reading cache file {cache_file}: {e}")
                    self.status = "unavailable"
                    break
            else:
                self.status = "unavailable"
                break

            if response_data is None:
                break

            # 3. Parse JSON defensively
            try:
                hypotheses = self._parse_llm_json(response_data)
            except Exception as e:
                self.rejected_hypotheses.append({
                    "title": f"Malformed LLM Response (Round {round_num})",
                    "reason": f"Malformed JSON from model: {str(e)}",
                    "sql": ""
                })
                continue

            # 4. Verify each hypothesis through SQL execution & validation
            for hyp in hypotheses:
                title = hyp.get("title", f"Hypothesis_{round_num}")
                rationale = hyp.get("rationale", "")
                sql = hyp.get("sql", "").strip()

                if not sql:
                    self.rejected_hypotheses.append({
                        "title": title, "reason": "No SQL query provided in hypothesis", "sql": ""
                    })
                    continue

                # Step 4a: SQL Guard execution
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

                # Step 4b: Validate returned column names
                col_map = {c.lower(): idx for idx, c in enumerate(cols)}
                if not ({"entity_id", "table_name", "amount_paise"} <= set(col_map.keys())):
                    self.rejected_hypotheses.append({
                        "title": title,
                        "reason": f"Query must return columns (entity_id, table_name, amount_paise), got {cols}",
                        "sql": sql
                    })
                    continue

                # Step 4c: Validate row count and plausibility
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

                # Step 4d: Validate amounts are integer paise > 0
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

                # Step 4e: Verify entity_ids actually exist in the named table
                pk_col = PRIMARY_KEYS.get(table_name, "id")
                entities_exist = True
                missing_id = None
                for r in rows[:10]:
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

                # Step 4f: Check Jaccard overlap with detector findings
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
