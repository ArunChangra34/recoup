"""
Unit tests for the LLM Discovery Agent using mocked Anthropic clients,
verifying verification rules, guard integration, and record/replay caching.
"""
import json
import pytest
from pathlib import Path
from recoup.db import DBManager
from recoup.schemas import Finding, EvidenceRow
from recoup.discovery.agent import DiscoveryAgent

class FakeAnthropicClient:
    def __init__(self, response_text: str):
        class FakeMessageContent:
            def __init__(self, text):
                self.text = text
        class FakeMessageResponse:
            def __init__(self, text):
                self.content = [FakeMessageContent(text)]
        class FakeMessages:
            def __init__(self, text):
                self.text = text
            def create(self, **kwargs):
                return FakeMessageResponse(self.text)
        self.messages = FakeMessages(response_text)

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
    response_json = json.dumps([
        {
            "title": "Unsettled Captured High Value Payments",
            "rationale": "High value payments captured without corresponding settlement",
            "sql": "SELECT payment_id AS entity_id, 'payments' AS table_name, amount_paise FROM payments WHERE status = 'captured'"
        }
    ])
    agent = DiscoveryAgent(test_db, client=FakeAnthropicClient(response_json))
    findings = agent.run_discovery_loop(covered_leak_types=[], max_rounds=1)
    
    assert len(findings) == 1
    assert findings[0].source == "discovery"
    assert findings[0].amount_paise == 80000
    assert len(findings[0].evidence) == 2
    assert agent.status == "live"

def test_malformed_json_is_handled(test_db):
    bad_response = "Here is my hypothesis: {bad json without closing"
    agent = DiscoveryAgent(test_db, client=FakeAnthropicClient(bad_response))
    findings = agent.run_discovery_loop(covered_leak_types=[], max_rounds=1)
    
    assert len(findings) == 0
    assert len(agent.rejected_hypotheses) > 0
    assert "Malformed JSON" in agent.rejected_hypotheses[0]["reason"]

def test_drop_table_hypothesis_rejected_by_guard(test_db):
    response_json = json.dumps([
        {
            "title": "Malicious Hypothesis",
            "rationale": "Attempting drop table",
            "sql": "DROP TABLE payments"
        }
    ])
    agent = DiscoveryAgent(test_db, client=FakeAnthropicClient(response_json))
    findings = agent.run_discovery_loop(covered_leak_types=[], max_rounds=1)
    
    assert len(findings) == 0
    assert len(agent.rejected_hypotheses) == 1
    assert "SQL Guard rejected query" in agent.rejected_hypotheses[0]["reason"]

def test_zero_rows_hypothesis_rejected(test_db):
    response_json = json.dumps([
        {
            "title": "No Rows Found",
            "rationale": "Looking for missing payments",
            "sql": "SELECT payment_id AS entity_id, 'payments' AS table_name, amount_paise FROM payments WHERE status = 'nonexistent'"
        }
    ])
    agent = DiscoveryAgent(test_db, client=FakeAnthropicClient(response_json))
    findings = agent.run_discovery_loop(covered_leak_types=[], max_rounds=1)
    
    assert len(findings) == 0
    assert len(agent.rejected_hypotheses) == 1
    assert "0 evidence rows" in agent.rejected_hypotheses[0]["reason"]

def test_nonexistent_entity_ids_rejected(test_db):
    response_json = json.dumps([
        {
            "title": "Fabricated IDs",
            "rationale": "Hypothetical leak with fake ID",
            "sql": "SELECT 'pay_ghost_999' AS entity_id, 'payments' AS table_name, 50000 AS amount_paise"
        }
    ])
    agent = DiscoveryAgent(test_db, client=FakeAnthropicClient(response_json))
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
    response_json = json.dumps([
        {
            "title": "Overlapping Leak",
            "rationale": "Overlaps with detector",
            "sql": "SELECT 'pay_valid_1' AS entity_id, 'payments' AS table_name, 50000 AS amount_paise FROM payments WHERE payment_id = 'pay_valid_1'"
        }
    ])
    agent = DiscoveryAgent(test_db, client=FakeAnthropicClient(response_json))
    findings = agent.run_discovery_loop(
        covered_leak_types=[],
        detector_findings=[existing_finding],
        max_rounds=1
    )
    
    assert len(findings) == 0
    assert len(agent.rejected_hypotheses) == 1
    assert "Duplicate of existing detector findings" in agent.rejected_hypotheses[0]["reason"]

def test_replay_works_with_no_key(test_db, monkeypatch, tmp_path):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("AGENT_CACHE_DIR", str(tmp_path))
    
    valid_payload = json.dumps([
        {
            "title": "Replayed Hypothesis",
            "rationale": "Replaying valid discovery",
            "sql": "SELECT payment_id AS entity_id, 'payments' AS table_name, amount_paise FROM payments WHERE status = 'captured'"
        }
    ])
    
    # First generate the prompt hash to mock the cached file
    agent_for_hash = DiscoveryAgent(test_db)
    from recoup.discovery.profiler import profile_database
    from recoup.discovery.prompts import build_hypothesis_prompt
    from recoup.discovery.agent import compute_prompt_hash
    
    profile = profile_database(test_db, [])
    prompt = build_hypothesis_prompt(profile, [])
    p_hash = compute_prompt_hash(prompt)
    
    cache_file = tmp_path / f"{p_hash}.json"
    with open(cache_file, "w") as f:
        json.dump({"response_text": valid_payload}, f)
        
    # Run agent with no client and no API key
    agent = DiscoveryAgent(test_db)
    findings = agent.run_discovery_loop(covered_leak_types=[], max_rounds=1)
    
    assert agent.status == "replayed"
    assert len(findings) == 1
    assert findings[0].title == "Replayed Hypothesis"
