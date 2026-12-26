from datetime import datetime, timezone, timedelta
import unittest

from active_trade_monitor import evaluate_trade, validate_trade


def executed_trade(**overrides):
    data = {
        "trade_id": "MXI-TEST-001",
        "symbol": "NIFTY",
        "exchange": "NFO",
        "instrument_token": "TEST123",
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


class ActiveTradeMonitorTests(unittest.TestCase):
    def test_validate_executed_trade(self):
        trade = validate_trade(executed_trade())
        self.assertEqual(trade["status"], "EXECUTED")
        self.assertEqual(trade["quantity"], 50)

    def test_buy_stop_level_alerts_exit_review_without_order(self):
        result = evaluate_trade(executed_trade(), quote(89.5))
        self.assertEqual(result["action"], "EXIT_REVIEW")
        self.assertFalse(result["automated_order_placed"])

    def test_buy_target_level_alerts(self):
        result = evaluate_trade(executed_trade(), quote(120.0))
        self.assertEqual(result["action"], "TARGET_HIT")

    def test_stale_quote_is_rejected(self):
        old = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
        result = evaluate_trade(executed_trade(), quote(105, old))
        self.assertEqual(result["action"], "DATA_STALE")

    def test_sell_direction_is_inverted(self):
        trade = executed_trade(side="SELL", entry_price=100, stop_loss=110, target_price=80)
        result = evaluate_trade(trade, quote(111))
        self.assertEqual(result["action"], "EXIT_REVIEW")

    def test_invalid_buy_levels_rejected(self):
        with self.assertRaises(ValueError):
            validate_trade(executed_trade(stop_loss=105))

    def test_fractional_quantity_rejected(self):
        with self.assertRaises(ValueError):
            validate_trade(executed_trade(quantity=50.5))


if __name__ == "__main__":
    unittest.main()
