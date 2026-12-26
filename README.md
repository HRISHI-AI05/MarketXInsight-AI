# MarketXInsight AI

Flask-based Indian market research dashboard.

## Deployment

- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn app:app`
- Configure Angel One and Telegram credentials as Render environment variables; never commit secrets.

## Multi-timeframe endpoint

`GET /api/technical/multi-timeframe?symbol=NIFTY`

Fetches daily historical candles from Angel One SmartAPI and derives weekly/monthly candles locally for analysis. The response includes candle counts and the last daily candle timestamp. It is historical-data research, not a streaming real-time feed.

## Important limitations

Live option chain, Greeks, fundamentals, news, IPO, mutual fund, ETF, and bond/NCD feeds are not connected in this version. No data is fabricated. Telegram test messaging is available, but scheduled alerts are not implemented. No automatic order placement is implemented. Render Free may sleep and cannot guarantee continuous monitoring.

## Interactive market chart

The Market Monitor includes an interactive candlestick chart using TradingView Lightweight Charts (loaded from the public CDN). It requests historical OHLCV candles from the existing `/api/market/candles` endpoint for NIFTY, BANKNIFTY, or SENSEX. Supported chart intervals are 5m, 15m, 1h, and 1d.

**Data limitation:** this is an Angel One historical-candles chart, not a streaming real-time chart. The most recent candle may be from the last completed market session. The chart library requires browser internet access to load from its CDN.


## Active Trade Risk Monitor (v1)

Open `/risk-monitor` in the running Flask app. This adds a protected trade-management API and a separate browser UI for manually executed trades.

### What v1 supports

- Record a trade only after the user has manually executed it, including actual fill price, quantity, stop, target, exchange and Angel One instrument token.
- Fetch Angel One SmartAPI **FULL** quote data for that one instrument and use the exchange feed/trade timestamp. Missing or stale timestamps are rejected rather than used to generate a risk conclusion.
- Evaluate a single instrument position (BUY or SELL) against the user's stop and target. It records check history and displays HOLD REVIEW, CAUTION, EXIT REVIEW, TARGET HIT, or data-quality status.
- Best-effort five-minute checks from the browser while the Risk Monitor page remains open. Browser throttling, closed tabs, sleeping computers, server sleeps, network interruptions and provider/API availability can delay or stop checks.
- Copy the latest risk snapshots into a ChatGPT conversation for further interpretation. **This does not send automatic messages or push notifications into ChatGPT.**

### Configure environment variables

The existing Angel One variables used by the app are required:

- `ANGEL_API_KEY`
- `ANGEL_CLIENT_CODE`
- `ANGEL_PIN`
- `ANGEL_TOTP_SECRET`

Add a separate long random key:

- `RISK_MONITOR_API_KEY` — required to access the risk monitor APIs and UI data.
- `RISK_MONITOR_DB` — optional SQLite path; defaults to `instance/active_trades.sqlite3`.

Generate a key locally with Python:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Set these in the host's private environment-variable settings. Do not commit credentials or paste them into ChatGPT. The browser asks for the risk-monitor key and keeps it in session storage for that tab only.

### Use

1. Deploy this branch after reviewing it.
2. Open `https://YOUR-APP-HOST/risk-monitor` (or `http://127.0.0.1:5000/risk-monitor` for local development).
3. Enter the `RISK_MONITOR_API_KEY` and connect.
4. After manually executing a trade, enter the actual fill details. For an option, use the exact option contract's exchange/token and premium-based entry, stop and target.
5. Start five-minute checks while keeping the page open. Use Check now for an immediate manual check.
6. Use Copy update for ChatGPT to copy the timestamped risk snapshots and paste them into the MarketXInsight conversation.
7. Mark the trade closed when it is no longer active.

### Important v1 boundaries

- Single instrument per trade record. A multi-leg option spread is **not** evaluated as a combined position yet; recording one leg does not represent the spread's true P&L or risk.
- The price-level check does not yet independently calculate underlying trend reversal, option Greeks, volatility changes, bid/ask liquidity or slippage. Do not treat HOLD REVIEW as a recommendation to hold or EXIT REVIEW as an order.
- No order placement, modification or cancellation functions are used by this feature.
- SQLite must live on persistent storage to survive host restarts. Render Free's ephemeral filesystem and sleeping behavior make it unsuitable for dependable live risk monitoring. For initial testing, run locally on a PC that remains awake, or configure persistent hosting/storage before relying on the ledger.
- ChatGPT does not accept arbitrary inbound messages from this application. ChatGPT analysis therefore requires a user-initiated paste; automatic ChatGPT alerts are not implemented.
- This is decision-support software, not a substitute for broker-side stop-loss protection. Quotes and checks can fail or be delayed. Do not rely on a five-minute polling loop to protect against fast markets or gaps.

### Tests

Run:

```powershell
python -m unittest discover -s tests -v
```
