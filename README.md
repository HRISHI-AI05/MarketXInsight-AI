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
