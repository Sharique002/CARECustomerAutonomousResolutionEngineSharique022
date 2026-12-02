# =========================================================
# CARE — Customer Autonomous Resolution Engine
# Module: Product Tool
# Description: Handles product lookup and policy retrieval
# =========================================================

import copy
import json
from pathlib import Path
from typing import Any, Dict, Optional

# Use Path for more robust path handling
DATA_PATH = Path(__file__).parent.parent / "data" / "products.json"

with open(DATA_PATH, "r", encoding="utf-8") as f:
    products = json.load(f)


def _enrich_product(product: Dict[str, Any]) -> Dict[str, Any]:
    """Return an isolated, enriched copy of a product record."""
    record = copy.deepcopy(product)
    return_window = int(record.get("return_window_days") or 0)
    returnable = bool(record.get("returnable", False))

    record["refundable"] = returnable
    record["return_window_days"] = return_window

    if not returnable:
        record["refund_policy"] = "none"
    elif return_window <= 30:
        record["refund_policy"] = "standard"
    else:
        record["refund_policy"] = "extended"

    record["high_risk"] = (record.get("risk_level") or "low") == "high"
    return record


def get_product(product_id: str) -> Optional[Dict[str, Any]]:
    """Lookup product by ID without mutating shared data."""
    if not product_id or not isinstance(product_id, str):
        return None

    target = product_id.strip()
    if not target:
        return None

    for product in products:
        if product.get("id") == target or product.get("product_id") == target:
            return _enrich_product(product)

    return None
