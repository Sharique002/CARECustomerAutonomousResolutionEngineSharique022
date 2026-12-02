# =========================================================
# CARE — Customer Autonomous Resolution Engine
# Module: Customer Tool
# Description: Handles customer lookup and enrichment
# =========================================================

import copy
import json
from pathlib import Path
from typing import Any, Dict, Optional

# Use Path for more robust path handling
DATA_PATH = Path(__file__).parent.parent / "data" / "customers.json"

with open(DATA_PATH, "r", encoding="utf-8") as f:
    customers = json.load(f)


def _enrich_customer(customer: Dict[str, Any]) -> Dict[str, Any]:
    """Return an isolated, enriched copy of a customer record."""
    record = copy.deepcopy(customer)
    tier = (record.get("tier") or "standard").lower()
    notes = (record.get("notes") or "").lower()

    record["priority"] = (
        "high" if tier == "vip"
        else "medium" if tier == "premium"
        else "low"
    )
    record["risk"] = (
        "high" if "chargeback" in notes
        else "low"
    )
    return record


def get_customer(email: str) -> Optional[Dict[str, Any]]:
    """Lookup customer by email (case-insensitive) without mutating shared data."""
    if not email or not isinstance(email, str):
        return None

    target = email.strip().lower()
    if not target:
        return None

    for customer in customers:
        if (customer.get("email") or "").strip().lower() == target:
            return _enrich_customer(customer)

    return None


def get_customer_by_id(customer_id: str) -> Optional[Dict[str, Any]]:
    """Lookup customer by ID without mutating shared data."""
    if not customer_id or not isinstance(customer_id, str):
        return None

    target = customer_id.strip()
    if not target:
        return None

    for customer in customers:
        if customer.get("customer_id") == target or customer.get("id") == target:
            return _enrich_customer(customer)

    return None
