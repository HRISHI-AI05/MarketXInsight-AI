"""MarketXInsight active-trade risk engine.

Research/alert calculations only. This module has no broker order functions.
Live quotes are supplied by the caller after a verified Angel One market-data
request. Persistent trade storage is intentionally delegated to the app layer.
"""
from __future__ import annotations

from datetime import datetime, timezone
from math import isfinite
from typing import Any


ALLOWED_STATUSES = {"EXECUTED", "CLOSED", "CANCELLED"}
ALLOWED_SIDES = {"BUY", "SELL"}


def _number(value: Any, name: str, *, allow_zero: bool = True) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be numeric")
    if not isfinite(result) or (not allow_zero and result <= 0):
        raise ValueError(f"{name} is invalid")
    return result


def validate_trade(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("Trade payload must be an object")
    trade_id = str(payload.get("trade_id", "")).strip()
    if not trade_id or len(trade_id) > 64:
        raise ValueError("trade_id is required (max 64 chars)")
    symbol = str(payload.get("symbol", "")).strip().upper()
    if not symbol or len(symbol) > 80:
        raise ValueError("symbol is required (max 80 chars)")
    status = str(payload.get("status", "EXECUTED")).upper()
    if status not in ALLOWED_STATUSES:
        raise ValueError("status must be EXECUTED, CLOSED or CANCELLED")
    side = str(payload.get("side", "")).upper()
    if side not in ALLOWED_SIDES:
        raise ValueError("side must be BUY or SELL")
    entry = _number(payload.get("entry_price"), "entry_price", allow_zero=False)
    quantity_value = _number(payload.get("quantity"), "quantity", allow_zero=False)
    if not quantity_value.is_integer():
        raise ValueError("quantity must be a whole number")
    quantity = int(quantity_value)
    if quantity <= 0:
        raise ValueError("quantity must be a positive integer")
    stop = _number(payload.get("stop_loss"), "stop_loss", allow_zero=False)
    target = _number(payload.get("target_price"), "target_price", allow_zero=False)
    if side == "BUY" and not stop < entry < target:
        raise ValueError("For BUY, require stop_loss < entry_price < target_price")
    if side == "SELL" and not target < entry < stop:
        raise ValueError("For SELL, require target_price < entry_price < stop_loss")
    executed_at = payload.get("executed_at")
    if status == "EXECUTED":
        if not executed_at:
            raise ValueError("executed_at timestamp is required for executed trades")
        try:
            parsed_execution_time = datetime.fromisoformat(str(executed_at).replace("Z", "+00:00"))
            if parsed_execution_time.tzinfo is None:
                raise ValueError("executed_at must include a timezone, e.g. +05:30 or Z")
        except (TypeError, ValueError) as exc:
            raise ValueError("executed_at must be a timezone-aware ISO timestamp") from exc
    instrument_token = str(payload.get("instrument_token", "")).strip()
    if status == "EXECUTED" and not instrument_token:
        raise ValueError("instrument_token is required for Angel One monitoring")
    exchange = str(payload.get("exchange", "NSE")).upper()
    if exchange not in {"NSE", "NFO", "BSE", "BFO", "MCX", "CDS", "NCDEX"}:
        raise ValueError("Unsupported exchange")
    return {
        "trade_id": trade_id, "symbol": symbol, "side": side,
        "status": status, "entry_price": entry, "quantity": quantity,
        "stop_loss": stop, "target_price": target,
        "instrument_token": instrument_token,
        "exchange": exchange,
        "timeframe": str(payload.get("timeframe", "5m")),
        "executed_at": payload.get("executed_at"),
        "expiry": payload.get("expiry"),
        "notes": str(payload.get("notes", ""))[:1000],
    }


def evaluate_trade(trade: dict, quote: dict, *, stale_after_seconds: int = 90) -> dict:
    """Evaluate one EXECUTED trade using a timestamped quote. Never sends orders."""
    t = validate_trade(trade)
    if t["status"] != "EXECUTED":
        return {"trade_id": t["trade_id"], "status": t["status"],
                "action": "NO_MONITORING", "reason": "Trade is not open/executed."}
    if not isinstance(quote, dict):
        raise ValueError("quote must be an object")
    ltp = _number(quote.get("ltp"), "ltp", allow_zero=False)
    source_time = quote.get("timestamp")
    if not source_time:
        return {"trade_id": t["trade_id"], "action": "DATA_UNAVAILABLE",
                "reason": "Quote timestamp missing; no risk conclusion produced."}
    try:
        ts = datetime.fromisoformat(str(source_time).replace("Z", "+00:00"))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        age = max(0.0, (datetime.now(timezone.utc) - ts.astimezone(timezone.utc)).total_seconds())
    except (TypeError, ValueError):
        return {"trade_id": t["trade_id"], "action": "DATA_UNAVAILABLE",
                "reason": "Quote timestamp is invalid."}
    if age > stale_after_seconds:
        return {"trade_id": t["trade_id"], "action": "DATA_STALE",
                "quote_age_seconds": round(age, 1),
                "reason": "Quote is stale; do not use it for a risk decision."}

    if t["side"] == "BUY":
        pnl = (ltp - t["entry_price"]) * t["quantity"]
        stop_hit = ltp <= t["stop_loss"]
        target_hit = ltp >= t["target_price"]
        stop_distance = ltp - t["stop_loss"]
        target_distance = t["target_price"] - ltp
    else:
        pnl = (t["entry_price"] - ltp) * t["quantity"]
        stop_hit = ltp >= t["stop_loss"]
        target_hit = ltp <= t["target_price"]
        stop_distance = t["stop_loss"] - ltp
        target_distance = ltp - t["target_price"]

    risk_span = abs(t["entry_price"] - t["stop_loss"])
    target_span = abs(t["target_price"] - t["entry_price"])
    proximity = max(1.0, risk_span * 0.20)
    if stop_hit:
        action, reason = "EXIT_REVIEW", "Stop-loss level reached or crossed. Verify executable price and act manually."
    elif target_hit:
        action, reason = "TARGET_HIT", "Target level reached or crossed. Verify executable price and manage manually."
    elif stop_distance <= proximity:
        action, reason = "CAUTION", "Price is within 20% of initial stop distance."
    elif target_distance <= max(1.0, target_span * 0.10):
        action, reason = "TARGET_NEAR", "Price is within 10% of target distance."
    else:
        action, reason = "HOLD_REVIEW", "No configured price level has been reached. This is not a hold instruction."

    return {
        "trade_id": t["trade_id"], "symbol": t["symbol"], "side": t["side"],
        "action": action, "reason": reason, "ltp": ltp,
        "entry_price": t["entry_price"], "stop_loss": t["stop_loss"],
        "target_price": t["target_price"], "quantity": t["quantity"],
        "unrealized_pnl_before_costs": round(pnl, 2),
        "quote_timestamp": source_time, "quote_age_seconds": round(age, 1),
        "source": quote.get("source", "unspecified"),
        "data_quality": "FRESH_WITHIN_CONFIGURED_LIMIT",
        "automated_order_placed": False,
        "disclaimer": "Price-level alert only. It does not assess option Greeks, liquidity, slippage, gaps, or full trend reversal.",
    }
