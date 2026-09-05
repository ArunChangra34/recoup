"""
FastAPI Backend Application for Recoup.
"""
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
import json
import uvicorn
import shutil

from recoup.db import DBManager
from recoup.ingest import load_dataset_into_db
from recoup.detectors import run_all_detectors, ALL_DETECTORS
from recoup.discovery.agent import DiscoveryAgent
from recoup.ranking import deduplicate_and_rank_findings
from recoup.recovery import generate_recovery_action
from recoup.razorpay_client import RazorpayClient

app = FastAPI(title="Recoup AI Revenue Recovery API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DATA_DIR = Path("data/demo")
db_manager = DBManager()
load_dataset_into_db(db_manager, str(DATA_DIR))
rzp_client = RazorpayClient()

@app.on_event("startup")
def startup_event():
    pass

@app.get("/api/summary")
def get_summary():
    detector_findings = run_all_detectors(db_manager)
    agent = DiscoveryAgent(db_manager)
    covered_types = [d.leak_type for d in ALL_DETECTORS]
    agent_findings = agent.run_discovery_loop(covered_types)
    
    all_findings = deduplicate_and_rank_findings(detector_findings + agent_findings)
    total_rupees = sum(f.amount_paise for f in all_findings) / 100.0
    det_count = sum(1 for f in all_findings if f.source == "detector")
    disc_count = sum(1 for f in all_findings if f.source == "discovery")

    return {
        "total_recoverable_inr": total_rupees,
        "total_findings_count": len(all_findings),
        "detector_count": det_count,
        "discovered_count": disc_count,
        "currency": "INR"
    }

@app.get("/api/findings")
def get_findings(source: str = "all"):
    detector_findings = run_all_detectors(db_manager)
    agent = DiscoveryAgent(db_manager)
    covered_types = [d.leak_type for d in ALL_DETECTORS]
    agent_findings = agent.run_discovery_loop(covered_types)
    
    all_findings = deduplicate_and_rank_findings(detector_findings + agent_findings)
    
    if source == "detector":
        all_findings = [f for f in all_findings if f.source == "detector"]
    elif source == "discovery":
        all_findings = [f for f in all_findings if f.source == "discovery"]

    results = []
    for f in all_findings:
        rec_action = generate_recovery_action(f)
        item = f.model_dump()
        item["recovery_action"] = rec_action.model_dump()
        results.append(item)

    return results

@app.get("/api/rejected")
def get_rejected():
    agent = DiscoveryAgent(db_manager)
    covered_types = [d.leak_type for d in ALL_DETECTORS]
    agent.run_discovery_loop(covered_types)
    return agent.rejected_hypotheses

@app.get("/api/eval")
def get_eval():
    eval_file = Path("eval/results.json")
    if eval_file.exists():
        with open(eval_file, "r") as f:
            return json.load(f)
    raise HTTPException(status_code=404, detail="Evaluation results not found. Run `make eval` first.")

@app.post("/api/trigger-recovery")
def trigger_recovery(payload: dict):
    amount_paise = payload.get("amount_paise", 0)
    desc = payload.get("description", "Revenue recovery payment link")
    cust_id = payload.get("customer_id", "cust_demo")
    
    res = rzp_client.create_payment_link(amount_paise, desc, cust_id)
    return res

if __name__ == "__main__":
    uvicorn.run("recoup.api:app", host="0.0.0.0", port=8000, reload=True)
