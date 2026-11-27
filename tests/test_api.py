"""
FastAPI TestClient tests for Recoup API endpoints:
- Schema validation
- Pagination
- Tamper resistance on recovery endpoint
- 404 on unknown finding
- Health and summary responses
"""
import pytest
from fastapi.testclient import TestClient
from recoup.api import app, get_state, AppState
from recoup.schemas import Finding, EvidenceRow

@pytest.fixture
def test_findings():
    return [
        Finding(
            finding_id="f_test_1",
            leak_type="FULFILLED_UNPAID",
            title="Fulfilled but Unpaid",
            explanation="Order fulfilled without capture",
            amount_paise=10000,
            confidence=1.0,
            evidence=[EvidenceRow(table="orders", primary_key="order_id", primary_key_value="ord_1", columns={"customer_id": "cust_1"})],
            sql="SELECT 1",
            recovery_action_type="PAYMENT_LINK",
            source="detector"
        ),
        Finding(
            finding_id="f_test_2",
            leak_type="PLAN_PRICE_DRIFT",
            title="Plan Price Drift",
            explanation="Subscription billed below plan",
            amount_paise=25000,
            confidence=0.95,
            evidence=[EvidenceRow(table="invoices", primary_key="invoice_id", primary_key_value="inv_1", columns={"subscription_id": "sub_1"})],
            sql="SELECT 1",
            recovery_action_type="PRICE_DRIFT_CORRECTION",
            source="discovery"
        )
    ]

@pytest.fixture
def client(test_findings):
    mock_state = AppState(
        findings=test_findings,
        rejected=[{"title": "Bad idea", "reason": "0 rows", "sql": "SELECT 1 WHERE 1=0"}],
        agent_status="replayed"
    )
    app.dependency_overrides[get_state] = lambda: mock_state
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()

def test_health_endpoint(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["agent"] in ("live", "replayed", "unavailable")

def test_summary_endpoint(client):
    res = client.get("/api/summary")
    assert res.status_code == 200
    data = res.json()
    assert data["total_recoverable_paise"] == 35000
    assert data["total_recoverable_inr"] == 350.0
    assert data["total_findings"] == 2
    assert data["detector_findings"] == 1
    assert data["agent_findings"] == 1
    assert data["agent_status"] == "replayed"

def test_groups_endpoint(client):
    res = client.get("/api/groups")
    assert res.status_code == 200
    groups = res.json()["groups"]
    assert len(groups) == 2
    # Sorted by total paise descending
    assert groups[0]["leak_type"] == "PLAN_PRICE_DRIFT"
    assert groups[0]["total_paise"] == 25000
    assert groups[1]["leak_type"] == "FULFILLED_UNPAID"

def test_findings_pagination(client):
    # Limit 1, offset 0
    res1 = client.get("/api/findings?limit=1&offset=0")
    assert res1.status_code == 200
    data1 = res1.json()
    assert data1["total"] == 2
    assert len(data1["findings"]) == 1
    assert data1["findings"][0]["finding_id"] == "f_test_1"
    assert "recovery_action" in data1["findings"][0]

    # Limit 1, offset 1
    res2 = client.get("/api/findings?limit=1&offset=1")
    assert res2.status_code == 200
    data2 = res2.json()
    assert len(data2["findings"]) == 1
    assert data2["findings"][0]["finding_id"] == "f_test_2"

def test_recovery_endpoint_ignores_tampered_amount(client):
    # Try sending tampered body with ₹1 instead of finding amount ₹100
    tampered_payload = {"amount_paise": 100, "description": "Hacked amount"}
    res = client.post("/api/recovery/f_test_1", json=tampered_payload)
    assert res.status_code == 200
    data = res.json()
    # Must use strictly finding's amount (10000 paise)
    assert data["amount_paise"] == 10000
    assert data["amount_inr"] == 100.0
    assert data["finding_id"] == "f_test_1"
    assert data["mode"] in ("mocked", "test")

def test_recovery_unknown_finding_returns_404(client):
    res = client.post("/api/recovery/nonexistent_finding_id", json={})
    assert res.status_code == 404
    assert "not found" in res.json()["detail"]

def test_rejected_endpoint(client):
    res = client.get("/api/rejected")
    assert res.status_code == 200
    data = res.json()
    assert len(data["rejected"]) == 1
    assert data["rejected"][0]["title"] == "Bad idea"
    assert data["agent_status"] == "replayed"
