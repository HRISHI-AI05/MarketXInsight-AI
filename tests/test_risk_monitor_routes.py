import os
import tempfile
import unittest
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from flask import Flask

from risk_monitor_routes import create_risk_monitor_blueprint


class FakeSmartApi:
    def getMarketData(self, mode, exchange_tokens):
        exchange, tokens = next(iter(exchange_tokens.items()))
        return {
            "status": True,
            "data": {
                "fetched": [{
                    "exchange": exchange,
                    "symbolToken": tokens[0],
                    "tradingSymbol": "NIFTY-TEST",
                    "ltp": 105.0,
                    "exchFeedTime": datetime.now(timezone.utc).astimezone(ZoneInfo("Asia/Kolkata")).strftime("%d-%b-%Y %H:%M:%S"),
                }]
            }
        }


class RiskMonitorRouteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["RISK_MONITOR_DB"] = os.path.join(self.tmp.name, "risk.sqlite3")
        os.environ["RISK_MONITOR_API_KEY"] = "unit-test-secret"
        app = Flask(__name__)
        app.register_blueprint(create_risk_monitor_blueprint(lambda: FakeSmartApi()))
        self.client = app.test_client()
        self.headers = {"X-Risk-Monitor-Key": "unit-test-secret"}

    def tearDown(self):
        self.tmp.cleanup()
        os.environ.pop("RISK_MONITOR_DB", None)
        os.environ.pop("RISK_MONITOR_API_KEY", None)

    def trade(self):
        return {
            "trade_id": "MXI-ROUTE-001",
            "symbol": "NIFTY-TEST",
            "exchange": "NFO",
            "instrument_token": "12345",
            "side": "BUY",
            "entry_price": 100,
            "quantity": 50,
            "stop_loss": 90,
            "target_price": 120,
            "status": "EXECUTED",
            "executed_at": datetime.now(timezone.utc).isoformat(),
        }

    def test_api_requires_secret(self):
        response = self.client.get("/api/risk/trades")
        self.assertEqual(response.status_code, 401)

    def test_register_trade_then_quote_check(self):
        created = self.client.post("/api/risk/trades", json=self.trade(), headers=self.headers)
        self.assertEqual(created.status_code, 201)
        checked = self.client.post(
            "/api/risk/trades/MXI-ROUTE-001/check", json={}, headers=self.headers
        )
        self.assertEqual(checked.status_code, 200)
        self.assertEqual(checked.json["evaluation"]["action"], "HOLD_REVIEW")
        self.assertFalse(checked.json["evaluation"]["automated_order_placed"])

    def test_duplicate_trade_id_rejected(self):
        self.client.post("/api/risk/trades", json=self.trade(), headers=self.headers)
        duplicate = self.client.post("/api/risk/trades", json=self.trade(), headers=self.headers)
        self.assertEqual(duplicate.status_code, 409)

    def test_closed_trade_is_not_checked(self):
        self.client.post("/api/risk/trades", json=self.trade(), headers=self.headers)
        closed = self.client.post(
            "/api/risk/trades/MXI-ROUTE-001/status",
            json={"status": "CLOSED"},
            headers=self.headers,
        )
        self.assertEqual(closed.status_code, 200)
        checked = self.client.post(
            "/api/risk/trades/MXI-ROUTE-001/check", json={}, headers=self.headers
        )
        self.assertEqual(checked.json["action"], "NO_MONITORING")


if __name__ == "__main__":
    unittest.main()
