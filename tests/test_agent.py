"""
Unit tests for the LLM Discovery Agent using mocked Groq clients,
verifying verification rules, guard integration, bounded retries on 429, and record/replay caching.
"""
import json
import pytest
from pathlib import Path
from recoup.db import DBManager
from recoup.schemas import Finding, EvidenceRow
from recoup.discovery.agent import DiscoveryAgent, compute_cache_key
from recoup.discovery.llm_client import LLMClient

class FakeLLMClient:
    def __init__(self, response_data):
        self.response_data = response_data
        self.prompts_received = []

    def complete_json(self, prompt: str):
        self.prompts_received.append(prompt)
        if isinstance(self.response_data, Exception):
            raise self.response_data
        if isinstance(self.response_data, str):
            try:
                return json.loads(self.response_data)
            except Exception as e:
                raise ValueError(f"Malformed JSON: {e}")
        return self.response_data

@pytest.fixture
def test_db():
    db = DBManager()
    db.conn.execute("""
    CREATE TABLE payments (payment_id VARCHAR, status VARCHAR, amount_paise BIGINT);
    INSERT INTO payments VALUES 
        ('pay_valid_1', 'captured', 50000),
        ('pay_valid_2', 'captured', 30000),
        ('pay_valid_3', 'failed', 20000);
    """)
    return db

def test_valid_hypothesis_is_accepted(test_db):
    response_data = {
        "hypotheses": [
            {
                "title": "Unsettled Captured High Value Payments",
                "rationale": "High value payments captured without corresponding settlement",
                "sql": "SELECT payment_id AS entity_id, 'payments' AS table_name, amount_paise FROM payments WHERE status = 'captured'"
            }
        ]
    }
    agent = DiscoveryAgent(test_db, client=FakeLLMClient(response_data))
    findings = agent.run_discovery_loop(covered_leak_types=[], max_rounds=1)
    
    assert len(findings) == 1
    assert findings[0].source == "discovery"
    assert findings[0].amount_paise == 80000
    assert len(findings[0].evidence) == 2
    assert agent.status == "live"

def test_malformed_json_is_handled(test_db):
    class MalformedClient:
        def complete_json(self, prompt):
            return "This is not a JSON object"

    agent = DiscoveryAgent(test_db, client=MalformedClient())
    findings = agent.run_discovery_loop(covered_leak_types=[], max_rounds=1)
    
    assert len(findings) == 0
    assert len(agent.rejected_hypotheses) > 0
    assert "Malformed JSON" in agent.rejected_hypotheses[0]["reason"]

def test_drop_table_hypothesis_rejected_by_guard(test_db):
    response_data = {
        "hypotheses": [
            {
                "title": "Malicious Hypothesis",
                "rationale": "Attempting drop table",
                "sql": "DROP TABLE payments"
            }
        ]
    }
    agent = DiscoveryAgent(test_db, client=FakeLLMClient(response_data))
    findings = agent.run_discovery_loop(covered_leak_types=[], max_rounds=1)
    
    assert len(findings) == 0
    assert len(agent.rejected_hypotheses) == 1
    assert "SQL Guard rejected query" in agent.rejected_hypotheses[0]["reason"]

def test_zero_rows_hypothesis_rejected(test_db):
    response_data = {
        "hypotheses": [
            {
                "title": "No Rows Found",
                "rationale": "Looking for missing payments",
                "sql": "SELECT payment_id AS entity_id, 'payments' AS table_name, amount_paise FROM payments WHERE status = 'nonexistent'"
            }
        ]
    }
    agent = DiscoveryAgent(test_db, client=FakeLLMClient(response_data))
    findings = agent.run_discovery_loop(covered_leak_types=[], max_rounds=1)
    
    assert len(findings) == 0
    assert len(agent.rejected_hypotheses) == 1
    assert "0 evidence rows" in agent.rejected_hypotheses[0]["reason"]

def test_nonexistent_entity_ids_rejected(test_db):
    response_data = {
        "hypotheses": [
            {
                "title": "Fabricated IDs",
                "rationale": "Hypothetical leak with fake ID",
                "sql": "SELECT 'pay_ghost_999' AS entity_id, 'payments' AS table_name, 50000 AS amount_paise"
            }
        ]
    }
    agent = DiscoveryAgent(test_db, client=FakeLLMClient(response_data))
    findings = agent.run_discovery_loop(covered_leak_types=[], max_rounds=1)
    
    assert len(findings) == 0
    assert len(agent.rejected_hypotheses) == 1
    assert "does not exist in table" in agent.rejected_hypotheses[0]["reason"]

def test_detector_duplicate_rejected(test_db):
    existing_finding = Finding(
        finding_id="f_det_1", leak_type="EXISTING_LEAK", title="Det", explanation="", amount_paise=50000,
        confidence=1.0,
        evidence=[EvidenceRow(table="payments", primary_key="payment_id", primary_key_value="pay_valid_1", columns={})],
        sql="SELECT 1", recovery_action_type="TEST", source="detector"
    )
    response_data = {
        "hypotheses": [
            {
                "title": "Overlapping Leak",
                "rationale": "Overlaps with detector",
                "sql": "SELECT 'pay_valid_1' AS entity_id, 'payments' AS table_name, 50000 AS amount_paise FROM payments WHERE payment_id = 'pay_valid_1'"
            }
        ]
    }
    agent = DiscoveryAgent(test_db, client=FakeLLMClient(response_data))
    findings = agent.run_discovery_loop(
        covered_leak_types=[],
        detector_findings=[existing_finding],
        max_rounds=1
    )
    
    assert len(findings) == 0
    assert len(agent.rejected_hypotheses) == 1
    assert "Duplicate of existing detector findings" in agent.rejected_hypotheses[0]["reason"]

def test_simulated_429_triggers_bounded_retry_and_recorded_error(test_db, monkeypatch, tmp_path):
    monkeypatch.setenv("AGENT_CACHE_DIR", str(tmp_path))
    # 1. Test LLMClient bounded retry logic with mock groq client
    attempts = 0
    class MockChatCompletions:
        def create(self, **kwargs):
            nonlocal attempts
            attempts += 1
            class MockRateLimitError(Exception):
                status_code = 429
            raise MockRateLimitError("Rate limit reached. 429 Too Many Requests")

    class MockGroq:
        def __init__(self, *args, **kwargs):
            self.chat = type("Chat", (), {"completions": MockChatCompletions()})()

    llm = LLMClient(api_key="mock_key", max_tries=3)
    llm._groq_client = MockGroq()

    with pytest.raises(Exception) as exc_info:
        llm.complete_json("Test prompt")
    assert "Rate limit" in str(exc_info.value)
    assert attempts == 3

    # 2. Test DiscoveryAgent handles failure by recording an error without crashing
    class ErrorClient:
        def complete_json(self, prompt):
            raise Exception("429 Too Many Requests after 3 retries")

    agent = DiscoveryAgent(test_db, client=ErrorClient())
    findings = agent.run_discovery_loop(covered_leak_types=[], max_rounds=1)
    
    assert len(findings) == 0
    assert len(agent.errors) == 1
    assert "429 Too Many Requests" in agent.errors[0]
    assert agent.status == "unavailable"

def test_replay_works_with_no_key(test_db, monkeypatch, tmp_path):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setenv("AGENT_CACHE_DIR", str(tmp_path))
    
    valid_payload = {
        "hypotheses": [
            {
                "title": "Replayed Hypothesis",
                "rationale": "Replaying valid discovery",
                "sql": "SELECT payment_id AS entity_id, 'payments' AS table_name, amount_paise FROM payments WHERE status = 'captured'"
            }
        ]
    }
    
    agent_for_hash = DiscoveryAgent(test_db)
    from recoup.discovery.profiler import profile_database
    from recoup.discovery.prompts import build_hypothesis_prompt
    
    profile = profile_database(test_db, [])
    prompt = build_hypothesis_prompt(profile, [])
    cache_key = compute_cache_key(agent_for_hash.model_name, prompt)
    
    cache_file = tmp_path / f"{cache_key}.json"
    with open(cache_file, "w") as f:
        json.dump({
            "model": agent_for_hash.model_name,
            "cache_key": cache_key,
            "prompt": prompt,
            "response": valid_payload
        }, f)
        
    # Run agent with no client and no API key
    agent = DiscoveryAgent(test_db)
    findings = agent.run_discovery_loop(covered_leak_types=[], max_rounds=1)
    
    assert agent.status == "replayed"
    assert len(findings) == 1
    assert findings[0].title == "Replayed Hypothesis"
