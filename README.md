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
