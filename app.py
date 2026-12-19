from flask import Flask, jsonify
import os
import urllib.request
import urllib.parse
import json

app = Flask(__name__)

@app.route("/")
def home():
    return """
    <h1>MarketXInsight AI</h1>
    <p>Dashboard Online</p>
    <p>Telegram connection test available.</p>
    <a href="/test-telegram">Test Telegram Alert</a>
    """

@app.route("/healthz")
def health():
    return jsonify({"status": "ok"})

@app.route("/test-telegram")
def test_telegram():
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")

    if not token or not chat_id:
        return jsonify({"status": "error", "message": "Telegram credentials missing"}), 500

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    data = urllib.parse.urlencode({
        "chat_id": chat_id,
        "text": "MarketXInsight AI: Telegram connection successful!"
    }).encode()

    try:
        request = urllib.request.Request(url, data=data)
        with urllib.request.urlopen(request, timeout=15) as response:
            result = json.loads(response.read().decode())

        if result.get("ok"):
            return jsonify({"status": "success", "message": "Telegram alert sent!"})

        return jsonify({"status": "error", "details": result}), 500

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
