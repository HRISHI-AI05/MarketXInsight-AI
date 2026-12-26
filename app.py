
from flask import Flask, jsonify, request
import os
import pyotp
from SmartApi import SmartConnect
import json
import urllib.request
import urllib.parse
import threading
import time
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from math import isfinite
from risk_monitor_routes import create_risk_monitor_blueprint
from analysis_engine import (
    build_research_report,
    generate_ai_recommendation,
    credit_spread_analysis,
    calculate_options_payoff,
    calculate_futures_pnl,
    position_risk,
    portfolio_exposure,
    technical_analysis,
    multi_timeframe_analysis,
)
app = Flask(__name__)

# In-memory cache limits repeated Angel One logins. Render Free can restart/sleep,
# so this cache is intentionally temporary and is not a 24x7 data guarantee.
_MARKET_CACHE = {"expires": 0.0, "payload": None}
_MARKET_LOCK = threading.Lock()
_MARKET_CACHE_SECONDS = 60


def _request_json():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError("Request body must be a JSON object.")
    return data


def _finite_number(value, field):
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field} must be a valid number.")
    if not isfinite(number):
        raise ValueError(f"{field} must be finite.")
    return number


HTML = r"""
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>MarketXInsight AI</title>
<style>
:root {
 --bg:#090D0C; --panel:#111816; --card:#151E1A;
 --border:#26352D; --green:#83C995; --green2:#42A86A;
 --red:#E47777; --text:#EDF3EE; --muted:#91A198;
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);
 font-family:Inter,Segoe UI,Arial,sans-serif}
.layout{display:flex;min-height:100vh}
.sidebar{width:245px;background:#0D1311;border-right:1px solid var(--border);
 padding:25px 17px;position:fixed;top:0;bottom:0}
.logo{font-size:19px;font-weight:800;letter-spacing:1px}
.logo span{color:var(--green)}
.sub{font-size:10px;color:var(--muted);letter-spacing:2px;margin-top:7px}
.section{font-size:10px;color:#718078;margin:30px 10px 12px;letter-spacing:2px}
.nav{padding:12px 13px;margin:5px 0;border-radius:9px;color:#AAB8AF;
 cursor:pointer;font-size:13px;transition:.2s}
.nav:hover,.nav.active{background:#1B2B22;color:var(--green)}
.nav.active{border-left:3px solid var(--green)}
.sidebar-bottom{position:absolute;bottom:25px;left:20px;right:20px;
 color:var(--muted);font-size:11px;line-height:1.8}
.main{margin-left:245px;width:calc(100% - 245px);padding:27px 34px}
.top{display:flex;justify-content:space-between;align-items:center;
 border-bottom:1px solid var(--border);padding-bottom:20px}
.eyebrow{font-size:10px;color:var(--green);letter-spacing:2px}
h1{font-size:26px;margin:9px 0 5px}
.muted{color:var(--muted);font-size:12px}
.status{border:1px solid #31543D;border-radius:30px;padding:8px 13px;
 color:var(--green);font-size:11px;background:#14241A}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-top:23px}
.card{background:linear-gradient(145deg,#17211B,#111815);
 border:1px solid var(--border);border-radius:13px;padding:18px}
.card-label{font-size:11px;color:var(--muted)}
.card-value{font-size:22px;font-weight:700;margin:13px 0 7px}
.small{font-size:10px;color:var(--muted)}
.green{color:var(--green)} .red{color:var(--red)}
.section-title{font-size:16px;margin:28px 0 13px}
.content-grid{display:grid;grid-template-columns:1.5fr 1fr;gap:15px}
.chart{height:210px;display:flex;align-items:center;justify-content:center;
 background:repeating-linear-gradient(0deg,transparent,transparent 39px,#26332c 40px),
 repeating-linear-gradient(90deg,transparent,transparent 59px,#26332c 60px);
 border-radius:9px;color:var(--muted);font-size:12px;text-align:center}
.row{display:flex;justify-content:space-between;align-items:center;
 padding:13px 0;border-bottom:1px solid #26332D;font-size:12px}
.pill{font-size:10px;border-radius:20px;padding:5px 9px;
 background:#1C3023;color:var(--green)}
.redpill{background:#352020;color:var(--red)}
button{background:#263D2D;color:#B8E7C1;border:1px solid #456A4D;
 padding:10px 15px;border-radius:8px;cursor:pointer;font-size:11px}
button:hover{background:#34563C}
.page{display:none}.page.active{display:block}
.table{width:100%;border-collapse:collapse;font-size:12px}
th,td{text-align:left;padding:13px 8px;border-bottom:1px solid var(--border)}
th{color:var(--muted);font-weight:500}
.footer{margin-top:35px;color:#637269;font-size:10px;text-align:center}

.chart-toolbar{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:12px 0}
.chart-toolbar select,.chart-toolbar button{background:#142019;color:#dce9df;border:1px solid #385342;border-radius:7px;padding:8px 10px;font-size:12px}
.chart-frame{height:390px;min-height:300px;width:100%;position:relative;background:#0b120e;border:1px solid #263b2e;border-radius:9px;overflow:hidden}
.chart-meta{font-size:11px;color:var(--muted);margin-top:8px;line-height:1.5}
.chart-loading{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;color:var(--muted);font-size:12px;pointer-events:none}
@media(max-width:900px){
 .sidebar{width:70px;padding:20px 8px}
 .logo{font-size:11px;overflow:hidden}.sub,.section,.nav span,.sidebar-bottom{display:none}
 .nav{text-align:center;font-size:17px;padding:14px 5px}
 .main{margin-left:70px;width:calc(100% - 70px);padding:20px 14px}
 .grid{grid-template-columns:repeat(2,1fr)}
 .content-grid{grid-template-columns:1fr}
}
@media(max-width:480px){h1{font-size:20px}.grid{gap:8px}.card{padding:12px}}
</style>
</head>
<body>
<div class="layout">
<aside class="sidebar">
 <div class="logo">MARKET<span>X</span>INSIGHT</div>
 <div class="sub">AI INTELLIGENCE TERMINAL</div>
 <div class="section">WORKSPACE</div>
 <div class="nav active" onclick="showPage('overview',this)">◈ <span>Overview</span></div>
 <div class="nav" onclick="showPage('market',this)">▥ <span>Market Monitor</span></div>
 <div class="nav" onclick="window.location.href='/risk-monitor'">◉ <span>Active Trade Risk Monitor</span></div>
 <div class="nav" onclick="showPage('fo',this)">⌁ <span>F&O Intelligence</span></div>
 <div class="nav" onclick="showPage('research',this)">✧ <span>AI Research</span></div>
 <div class="section">MANAGEMENT</div>
 <div class="nav" onclick="showPage('alerts',this)">◉ <span>Telegram Alerts</span></div>
 <div class="nav" onclick="showPage('portfolio',this)">▤ <span>Portfolio</span></div>
 <div class="sidebar-bottom">SYSTEM VERSION 1.0<br>MarketXInsight AI<br>Manual Trading Only</div>
</aside>

<main class="main">
<header class="top">
 <div>
  <div class="eyebrow">MARKET INTELLIGENCE / INDIA</div>
  <h1 id="pageTitle">Operations Overview</h1>
  <div class="muted">Your intelligent market research workspace</div>
 </div>
 <div class="status">● DEMO MODE</div>
</header>

<section class="page active" id="overview">
 <div class="grid">
  <div class="card"><div class="card-label">NIFTY 50</div><div class="card-value">—</div><div class="small">Live feed not connected</div></div>
  <div class="card"><div class="card-label">BANK NIFTY</div><div class="card-value">—</div><div class="small">Live feed not connected</div></div>
  <div class="card"><div class="card-label">SENSEX</div><div class="card-value">—</div><div class="small">Live feed not connected</div></div>
  <div class="card"><div class="card-label">F&O STATUS</div><div class="card-value">—</div><div class="small">Awaiting data connection</div></div>
 </div>
 <div class="content-grid">
  <div class="card">
   <div class="section-title" style="margin-top:0">Market Performance</div>
   <div class="chart">Interactive candlestick chart is available in Market Monitor.</div>
   <div class="row"><span>Bullish signal</span><span class="pill">GREEN</span></div>
   <div class="row"><span>Bearish signal</span><span class="pill redpill">RED</span></div>
  </div>
  <div class="card">
   <div class="section-title" style="margin-top:0">System Intelligence</div>
   <div class="row"><span>Dashboard</span><span class="pill">ONLINE</span></div>
   <div class="row"><span>Market Data</span><span class="redpill pill">NOT CONNECTED</span></div>
   <div class="row"><span>Telegram</span><span class="pill">TESTED</span></div>
   <div class="row"><span>AI Analysis Engine</span><span class="pill">PENDING</span></div>
  </div>
 </div>
 <div class="card" style="margin-top:15px">
  <div class="section-title" style="margin-top:0">Research & Intelligence Feed</div>
  <div class="muted">No market research generated yet. Connect verified market data before enabling analysis.</div>
 </div>
</section>

<section class="page" id="market">
 <div class="grid">
  <div class="card"><div class="card-label">NIFTY 50</div><div class="card-value">—</div><div class="small">Awaiting feed</div></div>
  <div class="card"><div class="card-label">BANK NIFTY</div><div class="card-value">—</div><div class="small">Awaiting feed</div></div>
  <div class="card"><div class="card-label">SENSEX</div><div class="card-value">—</div><div class="small">Awaiting feed</div></div>
  <div class="card"><div class="card-label">MARKET BREADTH</div><div class="card-value">—</div><div class="small">Awaiting feed</div></div>
 </div>
 <div class="card" style="margin-top:18px">
  <div class="section-title">Interactive Market Chart</div>
  <div class="chart-toolbar">
   <label class="small" for="chartSymbol">Symbol</label>
   <select id="chartSymbol" onchange="loadMarketChart()"><option value="NIFTY">NIFTY 50</option><option value="BANKNIFTY">BANK NIFTY</option><option value="SENSEX">SENSEX</option></select>
   <label class="small" for="chartTimeframe">Timeframe</label>
   <select id="chartTimeframe" onchange="loadMarketChart()"><option value="5m">5 min</option><option value="15m" selected>15 min</option><option value="1h">1 hour</option><option value="1d">Daily</option></select>
   <button onclick="loadMarketChart()" id="chartRefresh">Refresh chart</button>
  </div>
  <div class="chart-frame"><div id="marketCandleChart" style="width:100%;height:100%"></div><div class="chart-loading" id="chartLoading">Loading historical candles…</div></div>
  <div class="chart-meta" id="chartMeta">Source: Angel One SmartAPI Historical API · Historical OHLCV, not streaming live data.</div>
 </div>
</section>

<section class="page" id="fo">
 <div class="grid">
  <div class="card"><div class="card-label">PCR</div><div class="card-value">—</div><div class="small">Not available</div></div>
  <div class="card"><div class="card-label">MAX PAIN</div><div class="card-value">—</div><div class="small">Not available</div></div>
  <div class="card"><div class="card-label">IMPLIED VOLATILITY</div><div class="card-value">—</div><div class="small">Not available</div></div>
  <div class="card"><div class="card-label">OPEN INTEREST</div><div class="card-value">—</div><div class="small">Not available</div></div>
 </div>
 <div class="card" style="margin-top:18px"><div class="section-title">F&O Strategy Engine</div><p class="muted">Bull Put Spread / Bear Call Spread analysis will be enabled after verified option-chain data integration.</p><span class="pill">HEDGED STRATEGIES ONLY</span></div>
</section>

<section class="page" id="research">
 <div class="card">
  <div class="section-title" style="margin-top:0">AI Research Engine</div>
  <div class="row"><span>Technical Analysis</span><span class="pill">PLANNED</span></div>
  <div class="row"><span>Fundamental Research</span><span class="pill">PLANNED</span></div>
  <div class="row"><span>IPO Analysis</span><span class="pill">PLANNED</span></div>
  <div class="row"><span>Mutual Funds & ETFs</span><span class="pill">PLANNED</span></div>
  <div class="row"><span>Bonds & NCDs</span><span class="pill">PLANNED</span></div>
 </div>
</section>

<section class="page" id="alerts">
 <div class="card">
  <div class="section-title" style="margin-top:0">Telegram Alert Centre</div>
  <p class="muted">Send a test message to your connected Telegram chat.</p>
  <button onclick="testTelegram(this)">Send Telegram Test</button>
  <p class="small" id="telegramResult">No new test sent.</p>
 </div>
</section>

<section class="page" id="portfolio">
 <div class="card">
  <div class="section-title" style="margin-top:0">Portfolio Workspace</div>
  <p class="muted">Portfolio holdings and performance tracking will be added in a later module.</p>
 </div>
</section>

<div class="footer">MARKETXINSIGHT AI · RESEARCH & ANALYTICS WORKSPACE · MANUAL EXECUTION ONLY</div>
</main>
</div>
<script src="https://unpkg.com/lightweight-charts@4.2.2/dist/lightweight-charts.standalone.production.js"></script>
<script>
let marketChart=null, candleSeries=null, chartResizeObserver=null;
function showPage(id,el){
 document.querySelectorAll('.page').forEach(p=>p.classList.remove('active'));
 document.getElementById(id).classList.add('active');
 document.querySelectorAll('.nav').forEach(n=>n.classList.remove('active'));
 el.classList.add('active');
 const names={overview:'Operations Overview',market:'Market Monitor',fo:'F&O Intelligence',research:'AI Research Engine',alerts:'Telegram Alert Centre',portfolio:'Portfolio Workspace'};
 document.getElementById('pageTitle').textContent=names[id];
 if(id==='market'){ setTimeout(()=>{ if(!marketChart) initMarketChart(); else marketChart.timeScale().fitContent(); loadMarketChart(); },80); }
}
function initMarketChart(){
 const host=document.getElementById('marketCandleChart');
 if(!host || !window.LightweightCharts) { const m=document.getElementById('chartLoading'); if(m)m.textContent='Chart library could not load. Check internet connection.'; return; }
 marketChart=LightweightCharts.createChart(host,{width:host.clientWidth,height:host.clientHeight,layout:{background:{color:'#0b120e'},textColor:'#aebeb3'},grid:{vertLines:{color:'#1b2b22'},horzLines:{color:'#1b2b22'}},rightPriceScale:{borderColor:'#304338'},timeScale:{borderColor:'#304338',timeVisible:true,secondsVisible:false},crosshair:{mode:LightweightCharts.CrosshairMode.Normal}});
 candleSeries=marketChart.addCandlestickSeries({upColor:'#25b879',downColor:'#e05b61',borderUpColor:'#25b879',borderDownColor:'#e05b61',wickUpColor:'#25b879',wickDownColor:'#e05b61'});
 if(window.ResizeObserver){ chartResizeObserver=new ResizeObserver(entries=>{for(const e of entries){marketChart.applyOptions({width:e.contentRect.width,height:e.contentRect.height});}}); chartResizeObserver.observe(host); }
}
function chartTime(value){ const d=new Date(value); return Math.floor(d.getTime()/1000); }
async function loadMarketChart(){
 const host=document.getElementById('marketCandleChart'); if(!host)return;
 if(!marketChart)initMarketChart();
 const loading=document.getElementById('chartLoading'), meta=document.getElementById('chartMeta');
 const symbol=document.getElementById('chartSymbol').value, tf=document.getElementById('chartTimeframe').value;
 if(loading){loading.style.display='flex';loading.textContent='Loading '+symbol+' '+tf+' historical candles…';}
 try{
  const days=tf==='1d'?365:tf==='1h'?30:tf==='5m'?5:15;
  const response=await fetch(`/api/market/candles?symbol=${encodeURIComponent(symbol)}&timeframe=${encodeURIComponent(tf)}&days=${days}`);
  const result=await response.json();
  if(!response.ok || result.status!=='success' || !Array.isArray(result.candles)) throw new Error(result.message||'Historical candle data unavailable');
  const data=result.candles.map(c=>({time:chartTime(c.timestamp),open:Number(c.open),high:Number(c.high),low:Number(c.low),close:Number(c.close)})).filter(c=>Number.isFinite(c.time)&&Number.isFinite(c.open)&&Number.isFinite(c.high)&&Number.isFinite(c.low)&&Number.isFinite(c.close)).sort((a,b)=>a.time-b.time);
  const unique=[]; data.forEach(c=>{if(!unique.length||unique[unique.length-1].time!==c.time)unique.push(c);});
  if(!unique.length)throw new Error('No valid candles returned');
  candleSeries.setData(unique); marketChart.timeScale().fitContent();
  if(meta)meta.textContent=`${result.source||'Angel One'} · ${unique.length} candles · Last candle: ${result.last_timestamp||'not supplied'} · Retrieved: ${result.retrieved_at||'unknown'} · Historical data, not streaming live.`;
  if(loading)loading.style.display='none';
 }catch(e){ if(loading){loading.style.display='flex';loading.textContent='Chart unavailable: '+e.message;} if(meta)meta.textContent='Data status: unavailable. Check Angel One connection and Render logs.'; }
}
async function testTelegram(btn){
 btn.disabled=true;btn.textContent='Sending...';
 const result=document.getElementById('telegramResult');
 try{
  const r=await fetch('/test-telegram');
  const d=await r.json();
  result.textContent=d.message||d.status;
 }catch(e){result.textContent='Connection error. Please try again.';}
 btn.disabled=false;btn.textContent='Send Telegram Test';
}
async function refreshMarketIndices() {
    const labels = {
        "99926000": "NIFTY 50",
        "99926009": "BANK NIFTY",
        "99919000": "SENSEX"
    };

    try {
        const response = await fetch("/api/market/live");
        const result = await response.json();

        if (!response.ok || result.status !== "success") {
            throw new Error("Live data unavailable");
        }

        const fetched = Array.isArray(result.data?.fetched)
            ? result.data.fetched : [];

        Object.entries(labels).forEach(([token, name]) => {
            const item = fetched.find(x => String(x.symbolToken) === token);
            const cards = [...document.querySelectorAll(".card")].filter(c =>
                c.querySelector(".card-label")?.textContent.trim() === name
            );
            cards.forEach(card => {
                const value = card.querySelector(".card-value");
                const small = card.querySelector(".small");
                const ltp = item ? Number(item.ltp) : NaN;
                if (item && value && Number.isFinite(ltp)) {
                    value.textContent = ltp.toLocaleString("en-IN", {
                        minimumFractionDigits: 2, maximumFractionDigits: 2
                    });
                    if (small) small.textContent = "Live • Angel One";
                } else if (small) {
                    small.textContent = "Data unavailable";
                }
            });
        });

    } catch (error) {
        console.error("Market data error:", error);
    }
}

refreshMarketIndices();
setInterval(refreshMarketIndices, 300000);
// Chart is fetched only when Market Monitor is opened; manual refresh is available.

</script>
</body>
</html>
"""

@app.route("/")
def home():
    return HTML

@app.route("/healthz")
def health():
    return jsonify({"status": "ok"})

@app.route("/test-telegram")
def test_telegram():
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")

    if not token or not chat_id:
        return jsonify({
            "status": "error",
            "message": "Telegram credentials missing"
        }), 500

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    data = urllib.parse.urlencode({
        "chat_id": chat_id,
        "text": "MarketXInsight AI: Telegram test successful!"
    }).encode()

    try:
        req = urllib.request.Request(url, data=data)
        with urllib.request.urlopen(req, timeout=15) as response:
            result = json.loads(response.read().decode())

        if result.get("ok"):
            return jsonify({
                "status": "success",
                "message": "Telegram test message sent successfully!"
            })

        return jsonify({
            "status": "error",
            "message": "Telegram API rejected the message"
        }), 500

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Telegram connection failed. Check Render logs."
        }), 500
@app.route("/api/research", methods=["POST"])
def research_api():
    data = request.get_json(silent=True) or {}

    symbol = data.get("symbol", "NIFTY")
    timeframes = data.get("timeframes", {})
    fundamentals = data.get("fundamentals")
    option_chain = data.get("option_chain")
    news = data.get("news")
    data_source = data.get("data_source")
    data_timestamp = data.get("data_timestamp")

    report = build_research_report(
        symbol=symbol,
        timeframes=timeframes,
        fundamentals=fundamentals,
        option_chain=option_chain,
        news=news,
        data_source=data_source,
        data_timestamp=data_timestamp
    )

    return jsonify(report)
 
@app.route("/api/angelone/auth-test", methods=["POST"])
def angelone_auth_test():
    setup_key = os.environ.get("ANGEL_AUTH_TEST_KEY")
    supplied_key = request.headers.get("X-Setup-Key")

    if not setup_key or supplied_key != setup_key:
        return jsonify({"status": "error", "message": "Unauthorized"}), 401

    required = [
        "ANGEL_API_KEY",
        "ANGEL_CLIENT_CODE",
        "ANGEL_PIN",
        "ANGEL_TOTP_SECRET"
    ]

    if any(not os.environ.get(k) for k in required):
        return jsonify({
            "status": "error",
            "message": "Required environment variables missing"
        }), 400

    try:
        smart_api = SmartConnect(
            api_key=os.environ["ANGEL_API_KEY"]
        )

        totp = pyotp.TOTP(
            os.environ["ANGEL_TOTP_SECRET"]
        ).now()

        result = smart_api.generateSession(
            os.environ["ANGEL_CLIENT_CODE"],
            os.environ["ANGEL_PIN"],
            totp
        )

        if result and result.get("status") is True:
            return jsonify({
                "status": "success",
                "message": "Angel One authentication successful"
            })

        return jsonify({
            "status": "error",
            "message": "Authentication failed. Check credentials and TOTP."
        }), 401

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Authentication request failed"
        }), 502
@app.route("/api/angelone/nifty-ltp", methods=["GET"])
def angelone_nifty_ltp():
    setup_key = os.environ.get("ANGEL_AUTH_TEST_KEY")
    supplied_key = request.headers.get("X-Setup-Key")

    if not setup_key or supplied_key != setup_key:
        return jsonify({"status": "error", "message": "Unauthorized"}), 401

    try:
        smart_api = SmartConnect(
            api_key=os.environ["ANGEL_API_KEY"]
        )

        totp = pyotp.TOTP(
            os.environ["ANGEL_TOTP_SECRET"]
        ).now()

        login = smart_api.generateSession(
            os.environ["ANGEL_CLIENT_CODE"],
            os.environ["ANGEL_PIN"],
            totp
        )

        if not login or login.get("status") is not True:
            return jsonify({
                "status": "error",
                "message": "Angel One login failed"
            }), 401

        result = smart_api.getMarketData(
            "LTP",
            {"NSE": ["99926000"]}
        )

        return jsonify(result)

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Market data request failed"
        }), 502
     

@app.route("/api/market/live", methods=["GET"])
def market_live():
    required = ["ANGEL_API_KEY", "ANGEL_CLIENT_CODE", "ANGEL_PIN", "ANGEL_TOTP_SECRET"]
    if any(not os.environ.get(k) for k in required):
        return jsonify({"status": "error", "message": "Market credentials missing", "data": {"fetched": []}}), 503

    now = time.time()
    if _MARKET_CACHE["payload"] is not None and now < _MARKET_CACHE["expires"]:
        cached = dict(_MARKET_CACHE["payload"])
        cached["cached"] = True
        return jsonify(cached)

    with _MARKET_LOCK:
        now = time.time()
        if _MARKET_CACHE["payload"] is not None and now < _MARKET_CACHE["expires"]:
            cached = dict(_MARKET_CACHE["payload"])
            cached["cached"] = True
            return jsonify(cached)
        try:
            smart_api = SmartConnect(api_key=os.environ["ANGEL_API_KEY"])
            totp = pyotp.TOTP(os.environ["ANGEL_TOTP_SECRET"]).now()
            login = smart_api.generateSession(os.environ["ANGEL_CLIENT_CODE"], os.environ["ANGEL_PIN"], totp)
            if not login or login.get("status") is not True:
                return jsonify({"status": "error", "message": "Angel One authentication failed", "data": {"fetched": []}}), 502

            result = smart_api.getMarketData("LTP", {
                "NSE": ["99926000", "99926009"],
                "BSE": ["99919000"]
            })
            if not result or result.get("status") is not True:
                return jsonify({"status": "error", "message": "Market data unavailable", "data": {"fetched": []}}), 502

            payload = {
                "status": "success",
                "source": "Angel One SmartAPI",
                "data": result.get("data") if isinstance(result.get("data"), dict) else {"fetched": []},
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "cached": False,
                "cache_ttl_seconds": _MARKET_CACHE_SECONDS
            }
            _MARKET_CACHE["payload"] = payload
            _MARKET_CACHE["expires"] = time.time() + _MARKET_CACHE_SECONDS
            return jsonify(payload)
        except Exception:
            app.logger.exception("Live market request failed")
            return jsonify({"status": "error", "message": "Live market request failed; check Render logs", "data": {"fetched": []}}), 502

@app.route("/api/angelone/indices", methods=["GET"])
def angelone_indices():
    setup_key = os.environ.get("ANGEL_AUTH_TEST_KEY")
    supplied_key = request.headers.get("X-Setup-Key")

    if not setup_key or supplied_key != setup_key:
        return jsonify({
            "status": "error",
            "message": "Unauthorized"
        }), 401

    required = [
        "ANGEL_API_KEY",
        "ANGEL_CLIENT_CODE",
        "ANGEL_PIN",
        "ANGEL_TOTP_SECRET"
    ]

    if any(not os.environ.get(k) for k in required):
        return jsonify({
            "status": "error",
            "message": "Required environment variables missing"
        }), 400

    try:
        smart_api = SmartConnect(
            api_key=os.environ["ANGEL_API_KEY"]
        )

        totp = pyotp.TOTP(
            os.environ["ANGEL_TOTP_SECRET"]
        ).now()

        login = smart_api.generateSession(
            os.environ["ANGEL_CLIENT_CODE"],
            os.environ["ANGEL_PIN"],
            totp
        )

        if not login or login.get("status") is not True:
            return jsonify({
                "status": "error",
                "message": "Angel One login failed"
            }), 401

        result = smart_api.getMarketData(
            "LTP",
            {
                "NSE": ["99926009"],
                "BSE": ["99919000"]
            }
        )

        return jsonify(result)

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Index market data request failed"
        }), 502




@app.route("/api/recommendation", methods=["POST"])
def recommendation_api():
    try:
        data = _request_json()
        indicators = data.get("indicators")
        if not isinstance(indicators, dict):
            raise ValueError("indicators must be a JSON object.")
        report = generate_ai_recommendation(
            symbol=str(data.get("symbol", "UNKNOWN"))[:40],
            timeframe=str(data.get("timeframe", "Daily"))[:20],
            indicators=indicators,
            data_timestamp=data.get("data_timestamp")
        )
        # A calculated signal without a source timestamp is never presented as trade-ready.
        if not data.get("data_timestamp"):
            report["signal"] = "NO TRADE"
            report["status"] = "DATA_QUALITY_BLOCK"
            report["reason"] = "Data timestamp missing; provide timestamped, verified inputs."
        report["decision_status"] = "RESEARCH_ONLY"
        return jsonify(report)
    except ValueError as exc:
        return jsonify({"status": "error", "message": str(exc)}), 400


@app.route("/api/options/credit-spread", methods=["POST"])
def credit_spread_api():
    try:
        d = _request_json()
        result = credit_spread_analysis(
            strategy=d.get("strategy"), short_strike=d.get("short_strike"),
            long_strike=d.get("long_strike"), short_premium=d.get("short_premium"),
            long_premium=d.get("long_premium"), lot_size=d.get("lot_size", 1),
            lots=d.get("lots", 1), short_delta=d.get("short_delta"),
            max_width_points=d.get("max_width_points", 150)
        )
        result["costs_note"] = "All values are before brokerage, taxes, fees and slippage. POP is not estimated."
        return jsonify(result)
    except (ValueError, TypeError, AttributeError) as exc:
        return jsonify({"status": "error", "message": str(exc)}), 400


@app.route("/api/options/payoff", methods=["POST"])
def options_payoff_api():
    try:
        d = _request_json()
        result = calculate_options_payoff(
            legs=d.get("legs"), expiry_prices=d.get("expiry_prices"),
            lot_size=d.get("lot_size")
        )
        return jsonify({"status": "success", "pnl_basis": "expiry intrinsic value before charges", "results": result})
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        return jsonify({"status": "error", "message": str(exc)}), 400


@app.route("/api/futures/pnl", methods=["POST"])
def futures_pnl_api():
    try:
        d = _request_json()
        result = calculate_futures_pnl(
            entry_price=d.get("entry_price"), exit_price=d.get("exit_price"),
            lot_size=d.get("lot_size"), lots=d.get("lots"), side=d.get("side")
        )
        return jsonify({"status": "success", **result, "note": "Before brokerage, taxes, exchange fees and slippage."})
    except (ValueError, TypeError, KeyError) as exc:
        return jsonify({"status": "error", "message": str(exc)}), 400


@app.route("/api/risk/position", methods=["POST"])
def position_risk_api():
    try:
        d = _request_json()
        result = position_risk(
            capital=_finite_number(d.get("capital"), "capital"),
            risk_pct=_finite_number(d.get("risk_pct"), "risk_pct"),
            entry=_finite_number(d.get("entry"), "entry"),
            stop=_finite_number(d.get("stop"), "stop"),
            point_value=_finite_number(d.get("point_value", 1), "point_value"),
            lot_size=_finite_number(d.get("lot_size", 1), "lot_size")
        )
        return jsonify(result)
    except (ValueError, TypeError) as exc:
        return jsonify({"status": "error", "message": str(exc)}), 400


@app.route("/api/portfolio/exposure", methods=["POST"])
def portfolio_exposure_api():
    try:
        d = _request_json()
        positions = d.get("positions")
        if not isinstance(positions, list) or any(not isinstance(p, dict) for p in positions):
            raise ValueError("positions must be a list of position objects.")
        return jsonify(portfolio_exposure(positions))
    except (ValueError, TypeError, AttributeError) as exc:
        return jsonify({"status": "error", "message": str(exc)}), 400




# Angel One historical candle integration. Index tokens are verified against
# the existing MarketXInsight index-token configuration.
_CANDLE_SYMBOLS = {
    "NIFTY": ("NSE", "99926000"),
    "BANKNIFTY": ("NSE", "99926009"),
    "SENSEX": ("BSE", "99919000"),
}
_CANDLE_INTERVALS = {
    "1m": ("ONE_MINUTE", 30),
    "3m": ("THREE_MINUTE", 60),
    "5m": ("FIVE_MINUTE", 100),
    "10m": ("TEN_MINUTE", 100),
    "15m": ("FIFTEEN_MINUTE", 200),
    "30m": ("THIRTY_MINUTE", 200),
    "1h": ("ONE_HOUR", 400),
    "1d": ("ONE_DAY", 2000),
}

def _angelone_login():
    required = ["ANGEL_API_KEY", "ANGEL_CLIENT_CODE", "ANGEL_PIN", "ANGEL_TOTP_SECRET"]
    missing = [key for key in required if not os.environ.get(key)]
    if missing:
        raise RuntimeError("Angel One credentials are not fully configured.")
    api = SmartConnect(api_key=os.environ["ANGEL_API_KEY"])
    otp = pyotp.TOTP(os.environ["ANGEL_TOTP_SECRET"]).now()
    login = api.generateSession(os.environ["ANGEL_CLIENT_CODE"], os.environ["ANGEL_PIN"], otp)
    if not login or login.get("status") is not True:
        raise RuntimeError("Angel One authentication failed.")
    return api

def _aggregate_daily(candles, period):
    # Aggregate verified daily OHLCV candles into weekly/monthly bars.
    buckets = {}
    for c in candles:
        try:
            dt = datetime.fromisoformat(str(c["timestamp"]).replace("Z", "+00:00"))
        except Exception:
            continue
        key = (dt.isocalendar().year, dt.isocalendar().week) if period == "1w" else (dt.year, dt.month)
        if key not in buckets:
            buckets[key] = {"timestamp": c["timestamp"], "open": c["open"], "high": c["high"], "low": c["low"], "close": c["close"], "volume": c["volume"]}
        else:
            b = buckets[key]
            b["high"] = max(b["high"], c["high"])
            b["low"] = min(b["low"], c["low"])
            b["close"] = c["close"]
            b["volume"] += c["volume"]
    return list(buckets.values())

@app.route("/api/market/candles", methods=["GET"])
def market_candles_api():
    symbol = (request.args.get("symbol") or "NIFTY").upper().replace(" ", "")
    timeframe = (request.args.get("timeframe") or "15m").lower()
    if symbol not in _CANDLE_SYMBOLS:
        return jsonify({"status": "error", "message": "Supported symbols: NIFTY, BANKNIFTY, SENSEX."}), 400
    if timeframe not in set(_CANDLE_INTERVALS) | {"1w", "1mo"}:
        return jsonify({"status": "error", "message": "Unsupported timeframe."}), 400
    try:
        if timeframe in ("1w", "1mo"):
            interval, max_days = _CANDLE_INTERVALS["1d"]
            days = min(max(int(request.args.get("days", "2000")), 30), max_days)
        else:
            interval, max_days = _CANDLE_INTERVALS[timeframe]
            days = min(max(int(request.args.get("days", str(min(max_days, 30)))), 1), max_days)
        exchange, token = _CANDLE_SYMBOLS[symbol]
        end = datetime.now(ZoneInfo("Asia/Kolkata"))
        start = end - timedelta(days=days)
        api = _angelone_login()
        raw = api.getCandleData({
            "exchange": exchange, "symboltoken": token, "interval": interval,
            "fromdate": start.strftime("%Y-%m-%d %H:%M"),
            "todate": end.strftime("%Y-%m-%d %H:%M")
        })
        if not raw or raw.get("status") is not True or not isinstance(raw.get("data"), list):
            app.logger.warning("Angel One candle response was not successful: %s", (raw or {}).get("message", "unknown"))
            return jsonify({"status": "error", "message": "Historical candle data unavailable from Angel One."}), 502
        candles = []
        for row in raw["data"]:
            if not isinstance(row, (list, tuple)) or len(row) < 6:
                continue
            try:
                candles.append({"timestamp": str(row[0]), "open": float(row[1]), "high": float(row[2]), "low": float(row[3]), "close": float(row[4]), "volume": float(row[5] or 0)})
            except (TypeError, ValueError):
                continue
        if timeframe in ("1w", "1mo"):
            candles = _aggregate_daily(candles, timeframe)
        if not candles:
            return jsonify({"status": "error", "message": "No candles returned for this period."}), 404
        return jsonify({
            "status": "success", "source": "Angel One SmartAPI Historical API",
            "symbol": symbol, "timeframe": timeframe, "candles": candles,
            "count": len(candles), "first_timestamp": candles[0]["timestamp"],
            "last_timestamp": candles[-1]["timestamp"],
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "data_type": "historical_ohlcv",
            "note": "Historical candles; latest candle may be the previous session when market is closed."
        })
    except ValueError as exc:
        return jsonify({"status": "error", "message": str(exc)}), 400
    except Exception as exc:
        app.logger.exception("Historical candle request failed")
        return jsonify({"status": "error", "message": "Candle request failed. Check Render logs and Angel One API access."}), 502

@app.route("/api/technical/live", methods=["GET"])
def live_technical_api():
    symbol = (request.args.get("symbol") or "NIFTY").upper().replace(" ", "")
    timeframe = (request.args.get("timeframe") or "15m").lower()
    # Keep the first integration narrow and transparent: one selected timeframe per request.
    if timeframe not in set(_CANDLE_INTERVALS) | {"1w", "1mo"}:
        return jsonify({"status": "error", "message": "Unsupported timeframe."}), 400
    try:
        # Reuse the same authenticated historical endpoint logic without exposing credentials.
        exchange, token = _CANDLE_SYMBOLS[symbol]
        if timeframe in ("1w", "1mo"):
            interval, max_days = _CANDLE_INTERVALS["1d"]
            days = max_days
        else:
            interval, max_days = _CANDLE_INTERVALS[timeframe]
            days = min(max_days, 60 if timeframe in ("5m", "15m") else 180)
        end = datetime.now(ZoneInfo("Asia/Kolkata")); start = end - timedelta(days=days)
        api = _angelone_login()
        raw = api.getCandleData({"exchange": exchange, "symboltoken": token, "interval": interval, "fromdate": start.strftime("%Y-%m-%d %H:%M"), "todate": end.strftime("%Y-%m-%d %H:%M")})
        if not raw or raw.get("status") is not True or not isinstance(raw.get("data"), list):
            return jsonify({"status": "error", "message": "Historical candle data unavailable."}), 502
        candles = []
        for row in raw["data"]:
            if isinstance(row, (list, tuple)) and len(row) >= 6:
                try:
                    candles.append({"timestamp": str(row[0]), "open": float(row[1]), "high": float(row[2]), "low": float(row[3]), "close": float(row[4]), "volume": float(row[5] or 0)})
                except (TypeError, ValueError):
                    continue
        if timeframe in ("1w", "1mo"):
            candles = _aggregate_daily(candles, timeframe)
        analysis = technical_analysis(candles, timeframe)
        return jsonify({"status": "success" if analysis.get("status") == "OK" else "insufficient_data", "symbol": symbol, "source": "Angel One SmartAPI Historical API", "analysis": analysis, "candles_received": len(candles), "last_candle_timestamp": candles[-1]["timestamp"] if candles else None, "retrieved_at": datetime.now(timezone.utc).isoformat(), "note": "Research only; historical data is not a guaranteed real-time feed."})
    except KeyError:
        return jsonify({"status": "error", "message": "Unsupported symbol. Use NIFTY, BANKNIFTY or SENSEX."}), 400
    except Exception:
        app.logger.exception("Live technical analysis request failed")
        return jsonify({"status": "error", "message": "Technical analysis request failed. Check Render logs."}), 502


@app.route("/api/technical/multi-timeframe", methods=["GET"])
def multi_timeframe_live_api():
    """Fetch daily candles once, derive weekly/monthly bars, then analyze all three."""
    symbol = (request.args.get("symbol") or "NIFTY").upper().replace(" ", "")
    if symbol not in _CANDLE_SYMBOLS:
        return jsonify({"status": "error", "message": "Supported symbols: NIFTY, BANKNIFTY, SENSEX."}), 400
    try:
        exchange, token = _CANDLE_SYMBOLS[symbol]
        end = datetime.now(ZoneInfo("Asia/Kolkata"))
        # Angel One daily history limit is provider-dependent; keep request within
        # the existing configured maximum and report actual returned coverage.
        start = end - timedelta(days=_CANDLE_INTERVALS["1d"][1])
        api = _angelone_login()
        raw = api.getCandleData({
            "exchange": exchange,
            "symboltoken": token,
            "interval": "ONE_DAY",
            "fromdate": start.strftime("%Y-%m-%d %H:%M"),
            "todate": end.strftime("%Y-%m-%d %H:%M")
        })
        if not raw or raw.get("status") is not True or not isinstance(raw.get("data"), list):
            return jsonify({"status": "error", "message": "Daily historical candles unavailable from Angel One."}), 502
        daily = []
        for row in raw["data"]:
            if not isinstance(row, (list, tuple)) or len(row) < 6:
                continue
            try:
                daily.append({"timestamp": str(row[0]), "open": float(row[1]),
                              "high": float(row[2]), "low": float(row[3]),
                              "close": float(row[4]), "volume": float(row[5] or 0)})
            except (TypeError, ValueError):
                continue
        if not daily:
            return jsonify({"status": "error", "message": "No valid daily candles returned."}), 404
        frames = {
            "Daily": daily,
            "Weekly": _aggregate_daily(daily, "1w"),
            "Monthly": _aggregate_daily(daily, "1mo")
        }
        analysis = multi_timeframe_analysis(frames)
        sufficient = [v for v in analysis["timeframes"].values() if v.get("status") == "OK"]
        return jsonify({
            "status": "success" if sufficient else "insufficient_data",
            "symbol": symbol,
            "source": "Angel One SmartAPI daily historical candles; weekly/monthly bars aggregated locally",
            "analysis": analysis,
            "candle_counts": {k: len(v) for k, v in frames.items()},
            "last_daily_candle_timestamp": daily[-1]["timestamp"],
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "data_type": "historical_ohlcv",
            "note": "Weekly and monthly candles are aggregated from daily history. This is research only, not a streaming feed."
        })
    except Exception:
        app.logger.exception("Multi-timeframe analysis request failed")
        return jsonify({"status": "error", "message": "Multi-timeframe request failed. Check Render logs and Angel One API access."}), 502


@app.route("/api/capabilities", methods=["GET"])
def capabilities_api():
    return jsonify({
        "status": "ok",
        "available": ["market_indices", "historical_candles_api", "live_technical_analysis_from_historical_candles", "multi_timeframe_analysis_from_daily_history", "technical_research", "fundamental_analysis_from_input", "option_chain_analysis_from_input", "credit_spread_calculator", "options_expiry_payoff", "futures_pnl", "position_risk", "portfolio_exposure", "active_trade_single_instrument_price_risk_checks", "manual_trade_registration_and_history", "browser_best_effort_five_minute_polling", "chatgpt_copy_export", "telegram_test"],
        "not_connected": ["streaming_live_candles", "automated_chatgpt_push_notifications", "combined_multi_leg_spread_risk", "live_option_chain", "live_greeks", "live_fundamentals", "live_news", "IPO_feed", "mutual_fund_feed", "ETF_feed", "bond_NCD_feed", "historical_backtesting"],
        "note": "Active Trade Risk Monitor v1 uses Angel One FULL quote timestamps for one instrument per trade. Five-minute browser polling is best effort while the page is open. ChatGPT updates require user-initiated copy/paste. No orders are placed."
    })


# Active trade risk routes: protected with RISK_MONITOR_API_KEY.
# The feature only reads Angel One market data and never calls order APIs.
app.register_blueprint(create_risk_monitor_blueprint(_angelone_login))

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
