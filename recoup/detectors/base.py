"""
Base Detector Protocol interface.
"""
from typing import List, Protocol
from recoup.db import DBManager
from recoup.schemas import Finding

class BaseDetector(Protocol):
    leak_type: str
    title: str

    def detect(self, db: DBManager) -> List[Finding]:
        ...
