
from flask import Flask, jsonify
import os

app = Flask(__name__)

@app.route("/")
def home():
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>MarketXInsight AI</title>
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <style>
            body {
                background: #101827;
                color: white;
                font-family: Arial;
                padding: 30px;
            }
            .card {
                background: #1e293b;
                padding: 22px;
                border-radius: 12px;
                margin-top: 20px;
            }
            h1 { color: #38bdf8; }
            .status { color: #facc15; }
        </style>
    </head>
    <body>
        <h1>MarketXInsight AI</h1>
        <p>Indian Stock Market Research & Monitoring</p>

        <div class="card">
            <h2>System Status</h2>
            <p class="status">Dashboard Online - Demo Mode</p>
            <p>Live market data: Not Connected</p>
        </div>

        <div class="card">
            <h2>Market Watch</h2>
            <p>NIFTY 50: Awaiting Data</p>
            <p>BANK NIFTY: Awaiting Data</p>
            <p>SENSEX: Awaiting Data</p>
        </div>

        <div class="card">
            <h2>Trading Alerts</h2>
            <p>No active alerts</p>
        </div>
    </body>
    </html>
    """

@app.route("/healthz")
def health():
    return jsonify({"status": "ok"})
    

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
