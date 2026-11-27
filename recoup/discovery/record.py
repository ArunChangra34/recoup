"""
CLI script to record live Groq discovery agent hypotheses to data/agent_cache.
Run once with your GROQ_API_KEY set:
    python -m recoup.discovery.record
"""
import os
import sys
from recoup.db import DBManager
from recoup.ingest import load_dataset_into_db
from recoup.detectors import ALL_DETECTORS
from recoup.discovery.agent import DiscoveryAgent

def record_agent_cache():
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key or api_key == "your_groq_api_key_here":
        print("ERROR: GROQ_API_KEY environment variable is not set.")
        print("Please export GROQ_API_KEY='gsk_...' and rerun:")
        print("    python -m recoup.discovery.record")
        sys.exit(1)

    # Enable live execution mode
    os.environ["AGENT_LIVE"] = "1"

    print("Connecting to DuckDB and ingesting demo dataset...")
    db = DBManager()
    load_dataset_into_db(db, "data/demo")

    covered_leaks = [d.leak_type for d in ALL_DETECTORS]
    print(f"Covered detector leak types: {len(covered_leaks)}")

    agent = DiscoveryAgent(db)
    print(f"Running discovery agent with live Groq model ({agent.model_name})...")
    findings = agent.run_discovery_loop(covered_leak_types=covered_leaks, max_rounds=2)

    print(f"\nAgent Run Status: {agent.status}")
    print(f"Accepted Findings: {len(findings)}")
    for f in findings:
        print(f" - [{f.leak_type}] {f.title}: ₹{f.amount_paise/100:,.2f}")

    print(f"\nRejected Hypotheses: {len(agent.rejected_hypotheses)}")
    for r in agent.rejected_hypotheses:
        print(f" - Rejected: {r.get('title')} -> {r.get('reason')}")

    if agent.errors:
        print(f"\nRecorded Errors ({len(agent.errors)}):")
        for err in agent.errors:
            print(f" - {err}")

    print(f"\nAgent cache committed and ready at {agent.cache_dir}!")

if __name__ == "__main__":
    record_agent_cache()
