from datetime import datetime, timezone, timedelta

import pytest

from active_trade_monitor import evaluate_trade, validate_trade


def executed_trade(**overrides):
    data = {
        "trade_id": "MXI-TEST-001",
        "symbol": "NIFTY",
        "status": "EXECUTED",
        "side": "BUY",
        "entry_price": 100.0,
        "quantity": 50,
        "stop_loss": 90.0,
        "target_price": 120.0,
        "executed_at": datetime.now(timezone.utc).isoformat(),
    }
    data.update(overrides)
    return data


def quote(ltp, timestamp=None):
    return {
        "ltp": ltp,
        "timestamp": timestamp or datetime.now(timezone.utc).isoformat(),
        "source": "unit-test",
    }


def test_validate_executed_trade():
    trade = validate_trade(executed_trade())
    assert trade["status"] == "EXECUTED"
    assert trade["quantity"] == 50


def test_buy_trade_stop_level_alerts_exit_review():
    result = evaluate_trade(executed_trade(), quote(89.5))
    assert result["action"] == "EXIT_REVIEW"
    assert result["automated_order_placed"] is False


def test_buy_trade_target_level_alerts():
    result = evaluate_trade(executed_trade(), quote(120.0))
    assert result["action"] == "TARGET_HIT"


def test_stale_quote_never_produces_hold_or_exit():
    old = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    result = evaluate_trade(executed_trade(), quote(105, old))
    assert result["action"] == "DATA_STALE"


def test_sell_trade_direction_is_inverted():
    trade = executed_trade(side="SELL", entry_price=100, stop_loss=110, target_price=80)
    result = evaluate_trade(trade, quote(111))
    assert result["action"] == "EXIT_REVIEW"


def test_invalid_buy_levels_rejected():
    with pytest.raises(ValueError):
        validate_trade(executed_trade(stop_loss=105))
