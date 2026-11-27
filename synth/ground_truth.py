"""
Ground truth recorder for synthetic leaks and hard negatives.
"""
import json
from pathlib import Path
from typing import List, Dict, Any

class GroundTruthRecorder:
    def __init__(self):
        self.leaks: List[Dict[str, Any]] = []
        self.hard_negatives: List[Dict[str, Any]] = []

    def record_leak(self, leak_type: str, entity_ids: Dict[str, Any], amount_paise: int, description: str = ""):
        self.leaks.append({
            "leak_type": leak_type,
            "entity_ids": entity_ids,
            "amount_paise": int(amount_paise),
            "description": description
        })

    def record_hard_negative(self, leak_type: str, entity_ids: Dict[str, Any], description: str = ""):
        self.hard_negatives.append({
            "leak_type": leak_type,
            "entity_ids": entity_ids,
            "description": description
        })

    def save(self, output_path: Path):
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        summary = {
            "total_leaks": len(self.leaks),
            "total_amount_paise": sum(l["amount_paise"] for l in self.leaks),
            "total_hard_negatives": len(self.hard_negatives),
            "leaks_by_type": {},
            "hard_negatives": self.hard_negatives,
            "leaks": self.leaks
        }
        for l in self.leaks:
            lt = l["leak_type"]
            if lt not in summary["leaks_by_type"]:
                summary["leaks_by_type"][lt] = {"count": 0, "amount_paise": 0}
            summary["leaks_by_type"][lt]["count"] += 1
            summary["leaks_by_type"][lt]["amount_paise"] += l["amount_paise"]
            
        with open(output_path, "w") as f:
            json.dump(summary, f, indent=2)
