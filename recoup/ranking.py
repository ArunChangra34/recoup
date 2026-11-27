"""
Ranking and deduplication module.
"""
from typing import List
from recoup.schemas import Finding

def jaccard_similarity(set_a: set, set_b: set) -> float:
    if not set_a or not set_b:
        return 0.0
    intersection = len(set_a.intersection(set_b))
    union = len(set_a.union(set_b))
    return intersection / union if union > 0 else 0.0

def deduplicate_and_rank_findings(findings: List[Finding], jaccard_threshold: float = 0.5) -> List[Finding]:
    """
    Deduplicates findings based on evidence primary key overlap and ranks by impact (amount_paise * confidence).
    Keeps detector findings over discovery findings in case of collision.
    """
    # Sort findings by source precedence ('detector' first), then impact descending
    sorted_findings = sorted(
        findings,
        key=lambda f: (0 if f.source == "detector" else 1, -(f.amount_paise * f.confidence))
    )

    result: List[Finding] = []
    
    for f in sorted_findings:
        evidence_keys = {f"{e.table}:{e.primary_key}:{e.primary_key_value}" for e in f.evidence}
        
        is_duplicate = False
        for existing in result:
            # Only deduplicate if same leak type or resolving detector vs discovery collision
            if f.leak_type != existing.leak_type and f.source == existing.source:
                continue
            existing_keys = {f"{e.table}:{e.primary_key}:{e.primary_key_value}" for e in existing.evidence}
            sim = jaccard_similarity(evidence_keys, existing_keys)
            if sim >= jaccard_threshold:
                is_duplicate = True
                break
                
        if not is_duplicate:
            result.append(f)
            
    # Final sort by impact score descending
    return sorted(result, key=lambda f: -(f.amount_paise * f.confidence))
