# =========================================================
# CARE — Customer Autonomous Resolution Engine
# Module: Product Tool
# Description: Handles product lookup and policy retrieval
# =========================================================

import copy
from pathlib import Path
from typing import Any, Dict, Optional

from utils.runtime_paths import load_json_dataset, resolve_data_file

_LOADED_DATA_PATH: Optional[Path] = None
products: list = []


def _load_products() -> list:
    global products, _LOADED_DATA_PATH
    path = resolve_data_file("products.json")
    if path is None:
        if _LOADED_DATA_PATH is not None:
            products = []
            _LOADED_DATA_PATH = None
        return products
    if _LOADED_DATA_PATH != path:
        products = load_json_dataset("products.json", required=False)
        _LOADED_DATA_PATH = path
    return products


_load_products()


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

    for product in _load_products():
        if product.get("id") == target or product.get("product_id") == target:
            return _enrich_product(product)

    return None
