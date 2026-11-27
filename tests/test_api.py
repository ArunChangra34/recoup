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

def test_findings_limit_above_200_returns_422(client):
    res = client.get("/api/findings?limit=201")
    assert res.status_code == 422
    assert "detail" in res.json()

def test_findings_negative_offset_returns_422(client):
    res = client.get("/api/findings?offset=-1")
    assert res.status_code == 422
    assert "detail" in res.json()

def test_wrong_http_method_returns_405(client):
    res = client.post("/api/summary")
    assert res.status_code == 405

def test_disallowed_origin_gets_no_cors_allow_header(client):
    res = client.get("/api/health", headers={"Origin": "https://malicious-site.example.com"})
    assert res.status_code == 200
    assert res.headers.get("access-control-allow-origin") != "https://malicious-site.example.com"

def test_money_invariants_across_api(client):
    summary = client.get("/api/summary").json()
    groups = client.get("/api/groups").json()
    findings = client.get("/api/findings?limit=200").json()

    # every amount_paise is an integer > 0
    assert summary["total_recoverable_paise"] > 0
    for g in groups["groups"]:
        assert isinstance(g["total_paise"], int)
        assert g["total_paise"] > 0
    for f in findings["findings"]:
        assert isinstance(f["amount_paise"], int)
        assert f["amount_paise"] > 0
        assert f["sql"].strip() != ""
        assert len(f["evidence"]) > 0
        assert f["evidence"][0]["primary_key_value"] is not None

    # sum of /api/groups total_paise equals /api/summary total_paise
    groups_sum = sum(g["total_paise"] for g in groups["groups"])
    assert groups_sum == summary["total_recoverable_paise"]

    # sum over all paginated /api/findings equals the same total
    findings_sum = sum(f["amount_paise"] for f in findings["findings"])
    assert findings_sum == summary["total_recoverable_paise"]

def test_resilience_agent_unavailable_returns_200_on_all_endpoints():
    mock_state = AppState(
        findings=[],
        rejected=[],
        agent_status="unavailable"
    )
    app.dependency_overrides[get_state] = lambda: mock_state
    try:
        with TestClient(app) as c:
            for endpoint in ["/api/health", "/api/summary", "/api/groups", "/api/findings", "/api/rejected"]:
                res = c.get(endpoint)
                assert res.status_code == 200, f"{endpoint} returned {res.status_code}"
            # /api/eval returns 200 if eval file exists
            res_eval = c.get("/api/eval")
            assert res_eval.status_code in (200, 404)
    finally:
        app.dependency_overrides.clear()

