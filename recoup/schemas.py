"""
Core Pydantic schemas for Recoup models.
All monetary amounts are strict integers representing paise.
"""
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field, field_validator

class EvidenceRow(BaseModel):
    table: str
    primary_key: str
    primary_key_value: Any
    columns: Dict[str, Any]

class Finding(BaseModel):
    finding_id: str
    leak_type: str
    title: str
    explanation: str
    amount_paise: int = Field(..., description="Integer paise amount derived strictly from DuckDB SQL query execution")
    confidence: float = Field(..., ge=0.0, le=1.0)
    evidence: List[EvidenceRow]
    sql: str
    recovery_action_type: str
    source: str = Field("detector", description="Source of finding: 'detector' or 'discovery'")

    @field_validator("amount_paise")
    @classmethod
    def validate_amount_paise(cls, v: int) -> int:
        if not isinstance(v, int):
            raise ValueError("amount_paise must be a strict integer (paise)")
        return v

class RecoveryAction(BaseModel):
    finding_id: str
    action_type: str
    title: str
    description: str
    payload: Dict[str, Any]
    status: str = "pending"

class RunResult(BaseModel):
    run_id: str
    timestamp: str
    total_findings: int
    total_amount_paise: int
    detector_findings_count: int
    agent_findings_count: int
    findings: List[Finding]
