# =========================================================
# CARE — Customer Autonomous Resolution Engine
# Module: Order Tool
# Description: Handles order lookup and enrichment
# =========================================================

import copy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from utils.runtime_paths import load_json_dataset, resolve_data_file

_LOADED_DATA_PATH: Optional[Path] = None
orders: list = []


def _load_orders() -> list:
    global orders, _LOADED_DATA_PATH
    path = resolve_data_file("orders.json")
    if path is None:
        if _LOADED_DATA_PATH is not None:
            orders = []
            _LOADED_DATA_PATH = None
        return orders
    if _LOADED_DATA_PATH != path:
        orders = load_json_dataset("orders.json", required=False)
        _LOADED_DATA_PATH = path
    return orders


_load_orders()


def _parse_iso_date(date_value: Any) -> Optional[datetime]:
    """Parse an ISO-8601 date/datetime string to naive UTC datetime safely."""
    if not date_value or not isinstance(date_value, str):
        return None
    try:
        parsed = datetime.fromisoformat(date_value.replace("Z", "+00:00"))
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
        return parsed
    except (ValueError, TypeError):
        return None


def _enrich_order(order: Dict[str, Any]) -> Dict[str, Any]:
    """Return an isolated, enriched copy of an order record."""
    record = copy.deepcopy(order)
    order_date = _parse_iso_date(record.get("order_date"))
    if order_date is not None:
        days_since = max(0, (datetime.utcnow() - order_date).days)
    else:
        days_since = None

    record["days_since_purchase"] = days_since
    record["refund_eligible"] = (days_since is not None and days_since <= 30)
    record["high_value"] = float(record.get("amount") or 0) > 500
    return record


def get_order(order_id: str) -> Optional[Dict[str, Any]]:
    """Lookup order by ID without mutating shared data."""
    if not order_id or not isinstance(order_id, str):
        return None

    target = order_id.strip()
    if not target:
        return None

    for order in _load_orders():
        if order.get("id") == target or order.get("order_id") == target:
            return _enrich_order(order)

    return None
