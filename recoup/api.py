"""
FastAPI Backend Application for Recoup.
Precomputes findings at startup, lifespan-managed in-memory state,
safe recovery endpoint, and Pydantic schemas throughout.
"""
import json
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Dict, Any, Optional

from fastapi import FastAPI, HTTPException, Depends, Query, status, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from recoup.db import DBManager
from recoup.ingest import load_dataset_into_db
from recoup.detectors import run_all_detectors, ALL_DETECTORS
from recoup.discovery.agent import DiscoveryAgent
from recoup.ranking import deduplicate_and_rank_findings
from recoup.recovery import generate_recovery_action
from recoup.razorpay_client import RazorpayClient
from recoup.schemas import Finding, EvidenceRow, RecoveryAction

# ----------------- Path Resolution -----------------
# Resolve root directory relative to this file for reliable execution across environments (including Vercel)
ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data" / "demo"
EVAL_RESULTS_FILE = ROOT_DIR / "eval" / "results.json"

# ----------------- Pydantic Response Models -----------------

class HealthResponse(BaseModel):
    status: str = "ok"
    agent: str = Field(..., description="Agent status: 'live', 'replayed', or 'unavailable'")

class SummaryResponse(BaseModel):
    total_recoverable_paise: int
    total_recoverable_inr: float
    total_findings: int
    detector_findings: int
    agent_findings: int
    agent_status: str

class LeakGroup(BaseModel):
    leak_type: str
    title: str
    count: int
    total_paise: int
    source: str

class GroupsResponse(BaseModel):
    groups: List[LeakGroup]

class FindingWithRecovery(BaseModel):
    finding_id: str
    leak_type: str
    title: str
    explanation: str
    amount_paise: int
    confidence: float
    evidence: List[EvidenceRow]
    sql: str
    recovery_action_type: str
    source: str
    recovery_action: RecoveryAction

class FindingsPage(BaseModel):
    total: int
    limit: int
    offset: int
    findings: List[FindingWithRecovery]

class RejectedHypothesis(BaseModel):
    title: str
    reason: str
    sql: Optional[str] = ""

class RejectedResponse(BaseModel):
    rejected: List[RejectedHypothesis]
    agent_status: str

class EvalResponse(BaseModel):
    git_commit: str
    timestamp: str
    seeds: List[int]
    summary: Dict[str, Any]
    precision: float
    recall: float
    f1: float
    rupee_recall: float
    amount_accuracy: float
    false_positives_per_100k_rows: float
    total_planted_leaks: int
    total_detected_leaks: int
    total_planted_amount_inr: float
    total_detected_amount_inr: float
    clean_run: Dict[str, Any]
    noisy_run: Dict[str, Any]
    by_leak_type: Dict[str, Any]
    per_seed_runs: List[Dict[str, Any]]

class RecoveryResponse(BaseModel):
    finding_id: str
    leak_type: str
    amount_paise: int
    amount_inr: float
    description: str
    mode: str
    short_url: Optional[str] = None
    note: str
    status: str = "created"

# ----------------- App State Management -----------------

class AppState:
    def __init__(
        self,
        findings: Optional[List[Finding]] = None,
        rejected: Optional[List[Dict[str, Any]]] = None,
        agent_status: str = "unavailable"
    ):
        self.findings = findings or []
        self.rejected = rejected or []
        self.agent_status = agent_status

def initialize_app_state() -> AppState:
    """Ingests dataset, executes detectors and agent replay, ranks, and returns AppState."""
    db = DBManager()
    if DATA_DIR.exists():
        load_dataset_into_db(db, str(DATA_DIR))
    
    # Run deterministic detectors
    detector_findings = run_all_detectors(db)
    
    # Run discovery agent (will use cache/replay if available)
    covered_types = [d.leak_type for d in ALL_DETECTORS]
    agent = DiscoveryAgent(db)
    agent_findings = agent.run_discovery_loop(
        covered_leak_types=covered_types,
        detector_findings=detector_findings,
        max_rounds=2
    )
    
    all_findings = deduplicate_and_rank_findings(detector_findings + agent_findings)
    
    return AppState(
        findings=all_findings,
        rejected=agent.rejected_hypotheses,
        agent_status=agent.status
    )

# ----------------- Lifespan & FastAPI App -----------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Compute once at startup
    app.state.app_state = initialize_app_state()
    app.state.rzp_client = RazorpayClient()
    yield

app = FastAPI(
    title="Recoup AI Revenue Recovery API",
    version="0.1.0",
    lifespan=lifespan
)

# CORS configuration
allowed_origins_env = os.getenv("ALLOWED_ORIGINS", "")
if allowed_origins_env:
    origins = [orig.strip() for orig in allowed_origins_env.split(",") if orig.strip()]
else:
    origins = ["http://localhost:5173", "http://localhost:3000", "http://localhost:8000"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

@app.middleware("http")
async def ensure_api_prefix(request: Request, call_next):
    # In Vercel serverless rewrites, sometimes /api/(.*) rewrites strip or keep /api
    # If request path doesn't start with /api and isn't docs/openapi, prepend /api
    path = request.url.path
    if not path.startswith("/api") and not path.startswith(("/docs", "/openapi.json")):
        request.scope["path"] = f"/api{path}"
    return await call_next(request)

def get_state() -> AppState:
    """Dependency to retrieve precomputed AppState; can be overridden in tests."""
    return getattr(app.state, "app_state", AppState())

def get_rzp_client() -> RazorpayClient:
    return getattr(app.state, "rzp_client", RazorpayClient())

# ----------------- API Endpoints -----------------

@app.get("/api/health", response_model=HealthResponse)
def health_check(state: AppState = Depends(get_state)):
    return HealthResponse(status="ok", agent=state.agent_status)

@app.get("/api/summary", response_model=SummaryResponse)
def get_summary(state: AppState = Depends(get_state)):
    total_paise = sum(f.amount_paise for f in state.findings)
    det_count = sum(1 for f in state.findings if f.source == "detector")
    agent_count = sum(1 for f in state.findings if f.source == "discovery")
    
    return SummaryResponse(
        total_recoverable_paise=total_paise,
        total_recoverable_inr=round(total_paise / 100.0, 2),
        total_findings=len(state.findings),
        detector_findings=det_count,
        agent_findings=agent_count,
        agent_status=state.agent_status
    )

@app.get("/api/groups", response_model=GroupsResponse)
def get_groups(source: Optional[str] = None, state: AppState = Depends(get_state)):
    filtered = state.findings
    if source and source.lower() in ("detector", "discovery", "agent"):
        src_target = "discovery" if source.lower() == "agent" else source.lower()
        filtered = [f for f in filtered if f.source == src_target]

    groups_dict: Dict[str, Dict[str, Any]] = {}
    for f in filtered:
        lt = f.leak_type
        if lt not in groups_dict:
            groups_dict[lt] = {
                "leak_type": lt,
                "title": f.title,
                "count": 0,
                "total_paise": 0,
                "source": f.source
            }
        groups_dict[lt]["count"] += 1
        groups_dict[lt]["total_paise"] += f.amount_paise

    sorted_groups = sorted(
        [LeakGroup(**g) for g in groups_dict.values()],
        key=lambda g: -g.total_paise
    )
    return GroupsResponse(groups=sorted_groups)

@app.get("/api/findings", response_model=FindingsPage)
def get_findings(
    leak_type: Optional[str] = None,
    source: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    state: AppState = Depends(get_state)
):
    filtered = state.findings
    if leak_type:
        filtered = [f for f in filtered if f.leak_type == leak_type]
    if source and source.lower() in ("detector", "discovery", "agent"):
        src_target = "discovery" if source.lower() == "agent" else source.lower()
        filtered = [f for f in filtered if f.source == src_target]

    total = len(filtered)
    paged = filtered[offset : offset + limit]

    findings_with_recovery = []
    for f in paged:
        rec_action = generate_recovery_action(f)
        findings_with_recovery.append(
            FindingWithRecovery(
                **f.model_dump(),
                recovery_action=rec_action
            )
        )

    return FindingsPage(
        total=total,
        limit=limit,
        offset=offset,
        findings=findings_with_recovery
    )

@app.get("/api/rejected", response_model=RejectedResponse)
def get_rejected(state: AppState = Depends(get_state)):
    rejected_list = [
        RejectedHypothesis(
            title=r.get("title", "Hypothesis"),
            reason=r.get("reason", "Rejected"),
            sql=r.get("sql", "")
        )
        for r in state.rejected
    ]
    return RejectedResponse(rejected=rejected_list, agent_status=state.agent_status)

@app.get("/api/eval", response_model=EvalResponse)
def get_eval():
    if EVAL_RESULTS_FILE.exists():
        with open(EVAL_RESULTS_FILE, "r") as f:
            return json.load(f)
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Evaluation results not found. Please run `make eval` first to generate real evaluation metrics."
    )

@app.post("/api/recovery/{finding_id}", response_model=RecoveryResponse)
def trigger_recovery_for_finding(
    finding_id: str,
    payload: Optional[Dict[str, Any]] = None, # Request body ignored for security
    state: AppState = Depends(get_state),
    rzp: RazorpayClient = Depends(get_rzp_client)
):
    """
    Creates a recovery action strictly derived from the finding on record.
    Any amount or parameters in the request body are ignored to prevent tampering.
    """
    finding = next((f for f in state.findings if f.finding_id == finding_id), None)
    if not finding:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Finding with ID '{finding_id}' not found."
        )

    # Trust ONLY the server finding
    amount_paise = finding.amount_paise
    description = f"Recovery for {finding.title} ({finding.leak_type})"
    cust_id = "cust_recovery"
    if finding.evidence and "customer_id" in finding.evidence[0].columns:
        cust_id = str(finding.evidence[0].columns["customer_id"])

    res = rzp.create_payment_link(amount_paise=amount_paise, description=description, customer_id=cust_id)

    return RecoveryResponse(
        finding_id=finding.finding_id,
        leak_type=finding.leak_type,
        amount_paise=amount_paise,
        amount_inr=round(amount_paise / 100.0, 2),
        description=description,
        mode=res.get("mode", "mocked"),
        short_url=res.get("short_url"),
        note=res.get("note", "Recovery link generated"),
        status=res.get("status", "created")
    )
