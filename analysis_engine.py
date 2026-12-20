"""
MarketXInsight Professional Analysis Engine
Data-in / analysis-out. Live data connectors must be added separately.
No fabricated live prices, trade guarantees, or unsupported POP estimates.
"""

from datetime import datetime, timezone
from math import isfinite


def num(x, default=None):
    try:
        y = float(x)
        return y if isfinite(y) else default
    except (TypeError, ValueError):
        return default


def clean_candles(candles):
    out = []
    for x in candles or []:
        o, h, l, c = [num(x.get(k)) for k in ("open", "high", "low", "close")]
        v = num(x.get("volume"), 0)
        if None in (o, h, l, c) or min(o, h, l, c) < 0 or h < max(o, c, l) or l > min(o, c, h):
            continue
        out.append({"open": o, "high": h, "low": l, "close": c, "volume": max(v, 0)})
    return out


def ema_series(values, period):
    if period <= 0:
        raise ValueError("period must be positive")
    out = [None] * len(values)
    if len(values) < period:
        return out
    prev = sum(values[:period]) / period
    out[period - 1] = prev
    alpha = 2 / (period + 1)
    for i in range(period, len(values)):
        prev = values[i] * alpha + prev * (1 - alpha)
        out[i] = prev
    return out


def ema(values, period=20):
    s = ema_series(list(values), period)
    return s[-1] if s else None


def sma(values, period=20):
    return sum(values[-period:]) / period if period > 0 and len(values) >= period else None


def rsi(values, period=14):
    if len(values) <= period:
        return None
    changes = [values[i] - values[i-1] for i in range(1, len(values))]
    gains = [max(x, 0) for x in changes]
    losses = [max(-x, 0) for x in changes]
    ag, al = sum(gains[:period])/period, sum(losses[:period])/period
    for i in range(period, len(changes)):
        ag = (ag*(period-1) + gains[i])/period
        al = (al*(period-1) + losses[i])/period
    if al == 0:
        return 100.0 if ag else 50.0
    return 100 - 100/(1 + ag/al)


def macd(values, fast=12, slow=26, signal=9):
    if fast >= slow:
        raise ValueError("fast must be less than slow")
    a, b = ema_series(list(values), fast), ema_series(list(values), slow)
    line = [x-y if x is not None and y is not None else None for x, y in zip(a, b)]
    valid = [x for x in line if x is not None]
    sig = ema(valid, signal) if valid else None
    current = line[-1] if line else None
    return {"macd": current, "signal": sig,
            "histogram": current-sig if current is not None and sig is not None else None}


def atr(candles, period=14):
    rows = clean_candles(candles)
    if len(rows) <= period:
        return None
    tr = []
    for i, x in enumerate(rows):
        pc = rows[i-1]["close"] if i else x["close"]
        tr.append(max(x["high"]-x["low"], abs(x["high"]-pc), abs(x["low"]-pc)))
    value = sum(tr[:period])/period
    for x in tr[period:]:
        value = (value*(period-1)+x)/period
    return value


def vwap(candles):
    rows = clean_candles(candles)
    vol = sum(x["volume"] for x in rows)
    return (sum(((x["high"]+x["low"]+x["close"])/3)*x["volume"] for x in rows)/vol
            if vol else None)


def bollinger(values, period=20, mult=2):
    x = list(values)[-period:]
    if len(x) < period or period < 2:
        return {"middle": None, "upper": None, "lower": None}
    mid = sum(x)/period
    sd = (sum((v-mid)**2 for v in x)/period)**0.5
    return {"middle": mid, "upper": mid+mult*sd, "lower": mid-mult*sd}


def swings(candles, left=3, right=3):
    x = clean_candles(candles)
    hi, lo = [], []
    for i in range(left, len(x)-right):
        if all(x[i]["high"] > x[j]["high"] for j in range(i-left, i)) and all(
            x[i]["high"] >= x[j]["high"] for j in range(i+1, i+right+1)):
            hi.append({"index": i, "price": x[i]["high"]})
        if all(x[i]["low"] < x[j]["low"] for j in range(i-left, i)) and all(
            x[i]["low"] <= x[j]["low"] for j in range(i+1, i+right+1)):
            lo.append({"index": i, "price": x[i]["low"]})
    return {"swing_highs": hi, "swing_lows": lo}


def structure(candles):
    x = clean_candles(candles)
    s = swings(x)
    h, l = s["swing_highs"], s["swing_lows"]
    if len(h) < 2 or len(l) < 2:
        return {"trend": "INSUFFICIENT_DATA", **s, "bos": None, "choch": None}
    hh, hl = h[-1]["price"] > h[-2]["price"], l[-1]["price"] > l[-2]["price"]
    lh, ll = h[-1]["price"] < h[-2]["price"], l[-1]["price"] < l[-2]["price"]
    trend = "HH_HL_UPTREND" if hh and hl else "LH_LL_DOWNTREND" if lh and ll else "RANGE_OR_MIXED"
    close = x[-1]["close"]
    bos = "BULLISH_BOS" if close > h[-1]["price"] else "BEARISH_BOS" if close < l[-1]["price"] else None
    return {"trend": trend, **s, "bos": bos, "choch": None}


def technical_analysis(candles, timeframe="unspecified"):
    x = clean_candles(candles)
    if len(x) < 30:
        return {"status": "INSUFFICIENT_DATA", "received": len(x), "minimum": 30}
    c = [r["close"] for r in x]
    e = {str(p): ema(c, p) for p in (9, 21, 50, 100, 200)}
    m, r, w = macd(c), rsi(c), vwap(x)
    bull = sum([e["9"] is not None and e["21"] is not None and e["9"] > e["21"],
                e["50"] is not None and e["200"] is not None and e["50"] > e["200"],
                m["histogram"] is not None and m["histogram"] > 0,
                r is not None and r > 55, w is not None and c[-1] > w])
    bear = sum([e["9"] is not None and e["21"] is not None and e["9"] < e["21"],
                e["50"] is not None and e["200"] is not None and e["50"] < e["200"],
                m["histogram"] is not None and m["histogram"] < 0,
                r is not None and r < 45, w is not None and c[-1] < w])
    bias = "BULLISH" if bull >= 4 else "BEARISH" if bear >= 4 else "NEUTRAL_OR_MIXED"
    return {"status": "OK", "timeframe": timeframe, "candles_used": len(x),
            "last_close": c[-1], "ema": e, "rsi_14": r, "macd": m,
            "atr_14": atr(x), "vwap": w, "bollinger": bollinger(c),
            "structure": structure(x), "support_lookback": min(z["low"] for z in x[-50:]),
            "resistance_lookback": max(z["high"] for z in x[-50:]),
            "bias": bias, "bullish_votes": bull, "bearish_votes": bear,
            "note": "Indicator votes are descriptive, not a standalone trade signal."}


def multi_timeframe_analysis(frames):
    result = {tf: technical_analysis(data, tf) for tf, data in (frames or {}).items()}
    biases = [v["bias"] for v in result.values() if v.get("status") == "OK"]
    up, down = biases.count("BULLISH"), biases.count("BEARISH")
    consensus = ("BULLISH_ALIGNMENT" if up >= 2 and down == 0 else
                 "BEARISH_ALIGNMENT" if down >= 2 and up == 0 else "MIXED_OR_INSUFFICIENT")
    return {"timeframes": result, "consensus": consensus}


def fundamental_analysis(m):
    keys = ("revenue_growth_pct", "profit_growth_pct", "operating_margin_pct", "roe_pct",
            "roce_pct", "debt_to_equity", "interest_coverage", "pe", "sector_pe",
            "promoter_pledge_pct", "operating_cash_flow", "free_cash_flow")
    d = {k: num((m or {}).get(k)) for k in keys}
    checks = {
        "revenue_growing": d["revenue_growth_pct"] is not None and d["revenue_growth_pct"] > 0,
        "profit_growing": d["profit_growth_pct"] is not None and d["profit_growth_pct"] > 0,
        "ROE_at_least_15pct": d["roe_pct"] is not None and d["roe_pct"] >= 15,
        "ROCE_at_least_15pct": d["roce_pct"] is not None and d["roce_pct"] >= 15,
        "debt_equity_at_most_1": d["debt_to_equity"] is not None and d["debt_to_equity"] <= 1,
        "interest_cover_at_least_2": d["interest_coverage"] is not None and d["interest_coverage"] >= 2,
        "positive_operating_cashflow": d["operating_cash_flow"] is not None and d["operating_cash_flow"] > 0,
        "positive_free_cashflow": d["free_cash_flow"] is not None and d["free_cash_flow"] > 0,
        "pledge_at_most_5pct": d["promoter_pledge_pct"] is not None and d["promoter_pledge_pct"] <= 5,
        "PE_below_sector_PE": d["pe"] is not None and d["sector_pe"] is not None and 0 < d["pe"] < d["sector_pe"]
    }
    return {"status": "PARTIAL" if any(v is None for v in d.values()) else "OK",
            "metrics": d, "checks": checks,
            "missing_metrics": [k for k, v in d.items() if v is None],
            "warning": "Screening checks only. Also review multi-year results, peers, auditor notes, governance, related parties, contingent liabilities and industry cycles."}


def option_chain_analysis(options):
    rows = []
    for r in options or []:
        t, k, oi = str(r.get("option_type", "")).upper(), num(r.get("strike")), num(r.get("oi"))
        if t in ("CE", "PE") and k is not None and k > 0 and oi is not None and oi >= 0:
            rows.append({**r, "option_type": t, "strike": k, "oi": oi})
    if not rows:
        return {"status": "NO_VALID_DATA"}
    ce = sum(r["oi"] for r in rows if r["option_type"] == "CE")
    pe = sum(r["oi"] for r in rows if r["option_type"] == "PE")
    strikes = sorted({r["strike"] for r in rows})
    pain = {}
    for expiry_price in strikes:
        pain[expiry_price] = sum(
            (max(expiry_price-r["strike"], 0) if r["option_type"] == "CE"
             else max(r["strike"]-expiry_price, 0))*r["oi"] for r in rows)
    def top(t, field):
        a = [r for r in rows if r["option_type"] == t]
        a.sort(key=lambda r: num(r.get(field), 0) or 0, reverse=True)
        return [{"strike": r["strike"], field: num(r.get(field), 0)} for r in a[:5]]
    return {"status": "OK", "call_oi": ce, "put_oi": pe,
            "pcr": pe/ce if ce else None, "max_pain_estimate": min(pain, key=pain.get),
            "top_call_oi": top("CE", "oi"), "top_put_oi": top("PE", "oi"),
            "call_oi_build_up": top("CE", "change_oi"), "put_oi_build_up": top("PE", "change_oi"),
            "warning": "OI/PCR/max pain are context only; they do not reveal intent or guarantee support/resistance."}


def option_chain_quality(options):
    issues = []
    if not options:
        issues.append("Option chain empty.")
    for i, r in enumerate(options or []):
        bid, ask = num(r.get("bid")), num(r.get("ask"))
        if bid is not None and ask is not None and (bid < 0 or ask < bid):
            issues.append(f"Row {i}: invalid bid/ask.")
        if not r.get("expiry"):
            issues.append(f"Row {i}: expiry missing.")
        if not r.get("timestamp"):
            issues.append(f"Row {i}: timestamp missing.")
    return {"rows": len(options or []), "issues": issues, "pass": bool(options) and not issues}


def credit_spread_analysis(strategy, short_strike, long_strike, short_premium,
                            long_premium, lot_size=1, lots=1, short_delta=None,
                            max_width_points=None):
    strategy = strategy.upper()
    if strategy not in ("BULL_PUT_SPREAD", "BEAR_CALL_SPREAD"):
        raise ValueError("Use BULL_PUT_SPREAD or BEAR_CALL_SPREAD.")
    vals = [num(v) for v in (short_strike, long_strike, short_premium, long_premium)]
    if any(v is None or v < 0 for v in vals) or lot_size <= 0 or lots <= 0:
        raise ValueError("Invalid strike, premium, lot size or lots.")
    ss, ls, sp, lp = vals
    if strategy == "BULL_PUT_SPREAD" and not ls < ss:
        raise ValueError("Bull Put: protective long put strike must be below short put.")
    if strategy == "BEAR_CALL_SPREAD" and not ls > ss:
        raise ValueError("Bear Call: protective long call strike must be above short call.")
    width, credit = abs(ss-ls), sp-lp
    if credit <= 0:
        raise ValueError("Net credit must be positive.")
    qty = lot_size*lots
    profit, loss = credit*qty, (width-credit)*qty
    return {"strategy": strategy, "width_points": width, "net_credit_per_unit": credit,
            "quantity": qty, "max_profit_before_costs": profit,
            "max_loss_at_expiry_before_costs": loss,
            "breakeven": ss-credit if strategy == "BULL_PUT_SPREAD" else ss+credit,
            "reward_to_risk": profit/loss if loss > 0 else None,
            "short_delta": short_delta,
            "short_delta_in_0.05_0.15_band": 0.05 <= abs(short_delta) <= 0.15 if short_delta is not None else None,
            "width_limit_warning": bool(max_width_points is not None and width > max_width_points),
            "POP": None, "POP_note": "Not estimated without a validated volatility/probability model.",
            "costs_excluded": ["brokerage", "exchange fees", "GST", "STT", "stamp duty", "slippage"]}


POSITIVE_NEWS = {"beats estimates": 2, "profit rises": 2, "order win": 2, "large order": 2,
                 "upgrade": 1, "dividend": 1, "debt reduced": 2, "strong results": 2}
NEGATIVE_NEWS = {"misses estimates": -2, "profit falls": -2, "fraud": -3, "investigation": -2,
                 "downgrade": -1, "default": -3, "debt rises": -2, "regulatory action": -2,
                 "weak results": -2, "loss widens": -2, "insolvency": -3}


def news_analysis(articles):
    out = []
    for a in articles or []:
        text = (str(a.get("headline", ""))+" "+str(a.get("summary", ""))).lower()
        hits = {k: v for k, v in {**POSITIVE_NEWS, **NEGATIVE_NEWS}.items() if k in text}
        score = sum(hits.values())
        out.append({"headline": a.get("headline"), "source": a.get("source"),
                    "published_at": a.get("published_at"), "url": a.get("url"),
                    "keyword_score": score,
                    "label": "POSITIVE_KEYWORDS" if score > 0 else "NEGATIVE_KEYWORDS" if score < 0 else "UNCLASSIFIED",
                    "matched_terms": hits, "human_verification_required": True})
    return {"articles": out, "warning": "Keyword heuristic only; it can miss context, negation and material facts. Verify original articles."}


def position_risk(capital, risk_pct, entry, stop, point_value=1, lot_size=1):
    if capital <= 0 or not 0 < risk_pct <= 100 or entry <= 0 or stop < 0 or point_value <= 0 or lot_size <= 0:
        raise ValueError("Invalid risk inputs.")
    budget = capital*risk_pct/100
    per_lot = abs(entry-stop)*point_value*lot_size
    lots = int(budget//per_lot) if per_lot else 0
    return {"risk_budget": budget, "risk_per_lot": per_lot,
            "maximum_lots_by_risk": lots, "quantity": lots*lot_size,
            "note": "Reduce for gaps, slippage, liquidity and correlated exposure."}


def portfolio_exposure(positions):
    total, symbols, sectors = 0, {}, {}
    for p in positions or []:
        value = num(p.get("market_value"), 0) or 0
        total += value
        s, sec = p.get("symbol", "UNKNOWN"), p.get("sector", "UNCLASSIFIED")
        symbols[s] = symbols.get(s, 0)+value
        sectors[sec] = sectors.get(sec, 0)+value
    return {"total_market_value": total, "by_symbol": symbols, "by_sector": sectors}


def data_quality_report(candles=None, options=None, source=None, timestamp=None):
    issues = []
    if not source: issues.append("Data source missing.")
    if not timestamp: issues.append("Data timestamp missing; freshness unknown.")
    if candles is not None and len(clean_candles(candles)) != len(candles):
        issues.append("One or more OHLC rows invalid.")
    if options is not None:
        issues.extend(option_chain_quality(options)["issues"])
    return {"source": source, "timestamp": timestamp, "issues": issues,
            "status": "PASS" if not issues else "CHECK_REQUIRED",
            "trade_decision_allowed": not issues}


def build_research_report(symbol, timeframes=None, fundamentals=None, option_chain=None,
                          news=None, data_source=None, data_timestamp=None):
    primary = (timeframes or {}).get("Daily", (timeframes or {}).get("1D", []))
    quality = data_quality_report(primary, option_chain, data_source, data_timestamp)
    return {
        "engine": "MarketXInsight Professional Analysis Engine",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "symbol": symbol, "data_quality": quality,
        "technical": multi_timeframe_analysis(timeframes or {}) if timeframes else {"status": "NO_DATA"},
        "fundamental": fundamental_analysis(fundamentals) if fundamentals is not None else {"status": "NO_DATA"},
        "options": option_chain_analysis(option_chain) if option_chain is not None else {"status": "NO_DATA"},
        "news": news_analysis(news) if news is not None else {"status": "NO_DATA"},
        "decision_status": "RESEARCH_ONLY",
        "trade_gate": "BLOCKED" if not quality["trade_decision_allowed"] else "MANUAL_REVIEW_REQUIRED",
        "limitations": ["This module does not connect to live providers.",
                        "No automatic order placement.", "No guaranteed signals or POP.",
                        "Verify expiry, lot size, liquidity, bid/ask, events and all costs."]
    }



    
def generate_ai_recommendation(symbol, timeframe, indicators, data_timestamp=None):
    """
    Rule-based recommendation engine.
    AI confidence is NOT historical win probability.
    Expected indicator keys:
    close, ema21, ema50, rsi
    Optional: ema9, ema100, ema200, macd, macd_signal, vwap, atr
    """
    required = ["close", "ema21", "ema50", "rsi"]

    if not isinstance(indicators, dict) or any(
        indicators.get(key) is None for key in required
    ):
        return {
            "symbol": symbol,
            "timeframe": timeframe,
            "signal": "NO TRADE",
            "status": "NO_DATA",
            "reason": "Required indicator data unavailable",
            "win_probability": "NOT AVAILABLE"
        }

    try:
        close = float(indicators["close"])
        ema21 = float(indicators["ema21"])
        ema50 = float(indicators["ema50"])
        rsi_value = float(indicators["rsi"])
        atr_value = float(indicators.get("atr") or 0)

        if close <= 0 or atr_value < 0 or not 0 <= rsi_value <= 100:
            raise ValueError("Invalid market indicators")

        score = 0
        reasons = []

        if close > ema21:
            score += 1
            reasons.append("Price above EMA21")
        else:
            score -= 1
            reasons.append("Price below EMA21")

        if ema21 > ema50:
            score += 1
            reasons.append("EMA21 above EMA50")
        else:
            score -= 1
            reasons.append("EMA21 below EMA50")

        if rsi_value >= 55:
            score += 1
            reasons.append("RSI bullish")
        elif rsi_value <= 45:
            score -= 1
            reasons.append("RSI bearish")
        else:
            reasons.append("RSI neutral")

        if indicators.get("ema9") is not None:
            if close > float(indicators["ema9"]):
                score += 1
            else:
                score -= 1

        if (
            indicators.get("macd") is not None
            and indicators.get("macd_signal") is not None
        ):
            if float(indicators["macd"]) > float(indicators["macd_signal"]):
                score += 1
                reasons.append("MACD bullish crossover bias")
            else:
                score -= 1
                reasons.append("MACD bearish crossover bias")

        if indicators.get("vwap") is not None:
            if close > float(indicators["vwap"]):
                score += 1
                reasons.append("Price above VWAP")
            else:
                score -= 1
                reasons.append("Price below VWAP")

        if score >= 3:
            signal = "BUY"
            direction = "BULLISH"
        elif score <= -3:
            signal = "SELL"
            direction = "BEARISH"
        else:
            signal = "NO TRADE"
            direction = "SIDEWAYS / MIXED"

        confidence = min(90, 50 + abs(score) * 7)

        if signal == "NO TRADE" or atr_value <= 0:
            entry = stop_loss = target_1 = target_2 = None
            risk_reward = "NOT AVAILABLE"
        else:
            entry = round(close, 2)

            if signal == "BUY":
                stop_loss = round(close - atr_value * 1.5, 2)
                target_1 = round(close + atr_value * 1.5, 2)
                target_2 = round(close + atr_value * 2.5, 2)
            else:
                stop_loss = round(close + atr_value * 1.5, 2)
                target_1 = round(close - atr_value * 1.5, 2)
                target_2 = round(close - atr_value * 2.5, 2)

            risk_reward = "1:1 / 1:1.67 (ATR-based)"

        return {
            "symbol": symbol,
            "timeframe": timeframe,
            "signal": signal,
            "direction": direction,
            "ai_confidence_percent": confidence,
            "win_probability": "NOT AVAILABLE - Backtest required",
            "entry_reference": entry,
            "stop_loss": stop_loss,
            "target_1": target_1,
            "target_2": target_2,
            "risk_reward": risk_reward,
            "score": score,
            "reasons": reasons,
            "data_timestamp": data_timestamp,
            "disclaimer": "Rule-based research signal. Not a guaranteed prediction."
        }

    except (TypeError, ValueError, ZeroDivisionError):
        return {
            "symbol": symbol,
            "timeframe": timeframe,
            "signal": "NO TRADE",
            "status": "INVALID_DATA",
            "win_probability": "NOT AVAILABLE"
        }


def calculate_options_payoff(legs, expiry_prices, lot_size):
    """
    legs example:
    [{"type":"CE","action":"BUY","strike":25000,
      "premium":150,"lots":1}]
    expiry_prices: list of possible underlying prices.
    """
    if not isinstance(legs, list) or not legs or lot_size <= 0:
        raise ValueError("Valid option legs and lot size required")

    results = []

    for price in expiry_prices:
        total_pnl = 0

        for leg in legs:
            option_type = str(leg["type"]).upper()
            action = str(leg["action"]).upper()
            strike = float(leg["strike"])
            premium = float(leg["premium"])
            lots = int(leg.get("lots", 1))

            if option_type not in ("CE", "PE"):
                raise ValueError("Option type must be CE or PE")

            if action not in ("BUY", "SELL"):
                raise ValueError("Action must be BUY or SELL")

            if strike <= 0 or premium < 0 or lots <= 0:
                raise ValueError("Invalid strike, premium or lots")

            intrinsic = (
                max(float(price) - strike, 0)
                if option_type == "CE"
                else max(strike - float(price), 0)
            )

            unit_pnl = intrinsic - premium

            if action == "SELL":
                unit_pnl = -unit_pnl

            total_pnl += unit_pnl * lot_size * lots

        results.append({
            "expiry_price": float(price),
            "pnl_before_charges": round(total_pnl, 2)
        })

    return results


def calculate_futures_pnl(entry_price, exit_price, lot_size, lots, side):
    """Calculate futures P&L before brokerage and other charges."""

    entry_price = float(entry_price)
    exit_price = float(exit_price)
    quantity = int(lot_size) * int(lots)
    side = str(side).upper()

    if entry_price <= 0 or quantity <= 0:
        raise ValueError("Invalid entry price or quantity")

    if side not in ("LONG", "SHORT"):
        raise ValueError("Side must be LONG or SHORT")

    points = (
        exit_price - entry_price
        if side == "LONG"
        else entry_price - exit_price
    )

    return {
        "side": side,
        "quantity": quantity,
        "pnl_before_charges": round(points * quantity, 2)
    }

   if __name__ == "__main__":
    sample = [{"open": 100+i, "high": 102+i, "low": 99+i, "close": 101+i, "volume": 1000}
              for i in range(1, 41)]
    assert technical_analysis(sample, "TEST")["status"] == "OK"
    print("MarketXInsight engine smoke test: PASS (sample data only)")
