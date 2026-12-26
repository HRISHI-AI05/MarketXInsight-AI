"""Protected Active Trade Risk Monitor routes for MarketXInsight.

The routes use Angel One FULL quote mode and never call order APIs.
The UI performs best-effort 5-minute checks only while its browser is open.
"""
from __future__ import annotations

import json
import os
import sqlite3
import hmac
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from flask import Blueprint, jsonify, request, Response

from active_trade_monitor import evaluate_trade, validate_trade


def _db_path() -> Path:
    configured = os.environ.get("RISK_MONITOR_DB", "instance/active_trades.sqlite3")
    path = Path(configured)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _connect():
    conn = sqlite3.connect(_db_path(), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE IF NOT EXISTS active_trades (
            trade_id TEXT PRIMARY KEY,
            status TEXT NOT NULL,
            trade_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS risk_checks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            trade_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            quote_json TEXT NOT NULL,
            evaluation_json TEXT NOT NULL
        )
    """)
    conn.commit()
    return conn


def _authorized():
    expected = os.environ.get("RISK_MONITOR_API_KEY", "")
    supplied = request.headers.get("X-Risk-Monitor-Key", "")
    return bool(expected) and bool(supplied) and hmac.compare_digest(supplied, expected)


def _parse_exchange_time(value):
    if not value:
        return None
    text = str(value).strip()
    for fmt in ("%d-%b-%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S",
                "%d-%b-%Y %H:%M", "%Y-%m-%dT%H:%M:%S%z"):
        try:
            dt = datetime.strptime(text, fmt)
            if dt.tzinfo is None:
                # Angel One exchange timestamps are interpreted as India time.
                from zoneinfo import ZoneInfo
                dt = dt.replace(tzinfo=ZoneInfo("Asia/Kolkata"))
            return dt.astimezone(timezone.utc).isoformat()
        except ValueError:
            continue
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            from zoneinfo import ZoneInfo
            dt = dt.replace(tzinfo=ZoneInfo("Asia/Kolkata"))
        return dt.astimezone(timezone.utc).isoformat()
    except ValueError:
        return None


def create_risk_monitor_blueprint(angelone_login: Callable):
    bp = Blueprint("active_trade_risk", __name__)

    @bp.get("/risk-monitor")
    def risk_monitor_page():
        return Response(_RISK_MONITOR_HTML, mimetype="text/html")

    @bp.get("/api/risk/trades")
    def list_trades():
        if not _authorized():
            return jsonify({"status": "error", "message": "Unauthorized or RISK_MONITOR_API_KEY is not configured."}), 401
        with _connect() as conn:
            rows = conn.execute(
                "SELECT trade_json FROM active_trades ORDER BY created_at DESC"
            ).fetchall()
        return jsonify({"status": "success", "trades": [json.loads(r["trade_json"]) for r in rows]})

    @bp.post("/api/risk/trades")
    def create_trade():
        if not _authorized():
            return jsonify({"status": "error", "message": "Unauthorized or RISK_MONITOR_API_KEY is not configured."}), 401
        try:
            payload = request.get_json(silent=True)
            trade = validate_trade(payload)
            if trade["status"] != "EXECUTED":
                raise ValueError("Create only after you manually execute the trade; status must be EXECUTED.")
            now = datetime.now(timezone.utc).isoformat()
            with _connect() as conn:
                conn.execute(
                    "INSERT INTO active_trades(trade_id,status,trade_json,created_at,updated_at) VALUES(?,?,?,?,?)",
                    (trade["trade_id"], trade["status"], json.dumps(trade), now, now),
                )
            return jsonify({"status": "success", "trade": trade, "note": "Trade recorded as manually EXECUTED. No broker order was placed."}), 201
        except sqlite3.IntegrityError:
            return jsonify({"status": "error", "message": "Trade ID already exists."}), 409
        except ValueError as exc:
            return jsonify({"status": "error", "message": str(exc)}), 400

    @bp.post("/api/risk/trades/<trade_id>/status")
    def update_trade_status(trade_id):
        if not _authorized():
            return jsonify({"status": "error", "message": "Unauthorized or RISK_MONITOR_API_KEY is not configured."}), 401
        payload = request.get_json(silent=True) or {}
        status = str(payload.get("status", "")).upper()
        if status not in {"CLOSED", "CANCELLED"}:
            return jsonify({"status": "error", "message": "Status must be CLOSED or CANCELLED."}), 400
        with _connect() as conn:
            row = conn.execute("SELECT trade_json FROM active_trades WHERE trade_id=?", (trade_id,)).fetchone()
            if not row:
                return jsonify({"status": "error", "message": "Trade not found."}), 404
            trade = json.loads(row["trade_json"])
            trade["status"] = status
            trade["closed_at"] = datetime.now(timezone.utc).isoformat()
            conn.execute(
                "UPDATE active_trades SET status=?,trade_json=?,updated_at=? WHERE trade_id=?",
                (status, json.dumps(trade), trade["closed_at"], trade_id),
            )
        return jsonify({"status": "success", "trade": trade, "note": "Monitoring disabled for this trade."})

    @bp.post("/api/risk/trades/<trade_id>/check")
    def check_trade(trade_id):
        if not _authorized():
            return jsonify({"status": "error", "message": "Unauthorized or RISK_MONITOR_API_KEY is not configured."}), 401
        with _connect() as conn:
            row = conn.execute("SELECT trade_json FROM active_trades WHERE trade_id=?", (trade_id,)).fetchone()
        if not row:
            return jsonify({"status": "error", "message": "Trade not found."}), 404
        trade = json.loads(row["trade_json"])
        if trade.get("status") != "EXECUTED":
            return jsonify({"status": "success", "action": "NO_MONITORING", "reason": "Trade is not open."})
        if not trade.get("instrument_token"):
            return jsonify({"status": "error", "message": "instrument_token is required for Angel One quote lookup."}), 400
        try:
            api = angelone_login()
            result = api.getMarketData("FULL", {trade["exchange"]: [trade["instrument_token"]]})
            if not result or result.get("status") is not True:
                return jsonify({"status": "error", "message": "Angel One FULL quote request failed; no risk conclusion produced."}), 502
            fetched = ((result.get("data") or {}).get("fetched") or [])
            item = next((x for x in fetched
                         if str(x.get("symbolToken")) == trade["instrument_token"]
                         and str(x.get("exchange", "")).upper() == trade["exchange"]), None)
            if not item:
                return jsonify({"status": "error", "message": "Angel One did not return this instrument. Verify exchange and token."}), 502
            stamp = _parse_exchange_time(item.get("exchFeedTime") or item.get("exchTradeTime"))
            if not stamp:
                return jsonify({"status": "error", "message": "Exchange timestamp missing or unrecognized; data rejected as unsafe."}), 502
            quote = {
                "ltp": item.get("ltp"),
                "timestamp": stamp,
                "source": "Angel One SmartAPI FULL quote",
                "exchange_feed_time": item.get("exchFeedTime"),
                "exchange_trade_time": item.get("exchTradeTime"),
                "trading_symbol": item.get("tradingSymbol"),
            }
            evaluation = evaluate_trade(trade, quote)
            now = datetime.now(timezone.utc).isoformat()
            with _connect() as conn:
                conn.execute(
                    "INSERT INTO risk_checks(trade_id,created_at,quote_json,evaluation_json) VALUES(?,?,?,?)",
                    (trade_id, now, json.dumps(quote), json.dumps(evaluation)),
                )
            return jsonify({"status": "success", "evaluation": evaluation, "checked_at": now})
        except Exception:
            # Do not expose credentials, authentication payloads, or provider internals.
            return jsonify({"status": "error", "message": "Risk check failed. Verify Angel One API access and server logs; no action recommendation generated."}), 502

    @bp.get("/api/risk/trades/<trade_id>/history")
    def trade_history(trade_id):
        if not _authorized():
            return jsonify({"status": "error", "message": "Unauthorized or RISK_MONITOR_API_KEY is not configured."}), 401
        with _connect() as conn:
            rows = conn.execute(
                "SELECT created_at,evaluation_json FROM risk_checks WHERE trade_id=? ORDER BY id DESC LIMIT 50",
                (trade_id,),
            ).fetchall()
        return jsonify({"status": "success", "history": [
            {"checked_at": r["created_at"], "evaluation": json.loads(r["evaluation_json"])} for r in rows
        ]})

    return bp


_RISK_MONITOR_HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>MarketXInsight Active Trade Risk Monitor</title>
<style>
:root{color-scheme:dark;--bg:#090d0c;--card:#121b16;--border:#293a30;--text:#edf4ee;--muted:#9aa99e;--green:#8bd19c;--red:#f08d8d}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px Segoe UI,Arial,sans-serif}
main{max-width:1100px;margin:auto;padding:24px}h1{font-size:25px;margin:4px 0 8px}.muted{color:var(--muted);font-size:12px}
.card{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:18px;margin:16px 0}
.grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px}
input,select{width:100%;padding:10px;border-radius:7px;border:1px solid var(--border);background:#0b120e;color:var(--text)}
label{display:block;color:var(--muted);font-size:11px;margin:9px 0 5px}
button{background:#23412e;border:1px solid #477353;color:#d9f5df;border-radius:7px;padding:10px 13px;cursor:pointer;margin:8px 6px 0 0}
button.secondary{background:#222b26;border-color:#48554c}button.danger{background:#472727;border-color:#754040}
.row{display:flex;justify-content:space-between;gap:12px;border-bottom:1px solid var(--border);padding:10px 0;align-items:center}
.tag{font-size:11px;padding:4px 8px;border-radius:20px;background:#1e3525;color:var(--green)}
.alert{white-space:pre-wrap;background:#0b120e;border:1px solid var(--border);padding:12px;border-radius:8px;margin-top:10px}
#tradeList{margin-top:10px}.wide{grid-column:span 2}
@media(max-width:700px){main{padding:14px}.grid{grid-template-columns:repeat(2,minmax(0,1fr))}.wide{grid-column:span 2}}
</style></head><body><main>
<div class="muted">MARKETXINSIGHT AI / MANUAL EXECUTION ONLY</div>
<h1>Active Trade Risk Monitor</h1>
<p class="muted">Angel One SmartAPI • Timestamp-checked FULL quotes • Five-minute browser polling (best effort)</p>
<div class="card">
<h3>Secure connection</h3>
<label>Risk Monitor API Key</label><input id="apiKey" type="password" autocomplete="off" placeholder="Enter RISK_MONITOR_API_KEY">
<p class="muted">The key is kept in this browser tab's session only. It is not sent to ChatGPT.</p>
<button onclick="saveKey()">Connect</button><span id="connectionStatus" class="muted">Not connected</span>
</div>
<div class="card">
<h3>Record an executed trade</h3>
<p class="muted">Fill this only after you manually execute the trade. For v1, monitor one instrument/option contract per trade record. Multi-leg spreads are not supported as a combined payoff yet.</p>
<div class="grid">
<div><label>Trade ID</label><input id="tradeId" placeholder="MXI-20261226-001"></div>
<div><label>Trading symbol</label><input id="symbol" placeholder="NIFTY26DEC..."></div>
<div><label>Exchange</label><select id="exchange"><option>NFO</option><option>NSE</option><option>BFO</option><option>BSE</option><option>MCX</option></select></div>
<div><label>Angel One instrument token</label><input id="token" placeholder="Symbol token"></div>
<div><label>Position side</label><select id="side"><option>BUY</option><option>SELL</option></select></div>
<div><label>Actual entry premium/price</label><input id="entry" type="number" step="any"></div>
<div><label>Executed quantity (units)</label><input id="qty" type="number" step="1"></div>
<div><label>Stop-loss price</label><input id="stop" type="number" step="any"></div>
<div><label>Target price</label><input id="target" type="number" step="any"></div>
<div><label>Executed at (ISO timestamp)</label><input id="executedAt" placeholder="2026-12-26T10:30:00+05:30"></div>
<div class="wide"><label>Notes (optional)</label><input id="notes" placeholder="Setup reason, expiry, strategy note"></div>
</div>
<button onclick="createTrade()">Save EXECUTED trade</button><span id="saveStatus" class="muted"></span>
</div>
<div class="card">
<h3>Open trades</h3>
<div class="muted">Start monitoring only while this page remains open. Background tabs, sleeping devices and hosting pauses can delay or stop checks.</div>
<button onclick="loadTrades()">Refresh trades</button>
<button onclick="startMonitor()" id="monitorButton">Start 5-minute checks</button>
<button class="secondary" onclick="stopMonitor()">Pause checks</button>
<button class="secondary" onclick="copyChatGPT()">Copy update for ChatGPT</button>
<div id="monitorStatus" class="muted">Monitoring paused.</div><div id="tradeList"></div>
<div id="latestAlerts"></div>
</div>
<div class="card">
<h3>Safety and data limitations</h3>
<p class="muted">This v1 monitors a single instrument's LTP against your manually entered entry, stop and target. It does not calculate combined multi-leg spread P&amp;L, option Greeks, slippage, liquidity or underlying reversal confirmation. Stale/missing exchange timestamps are rejected. Alerts are decision support, not orders or guarantees. No order placement, modification or cancellation code is present.</p>
</div>
</main>
<script>
let trades=[],timer=null,lastEvaluations=[];
function key(){return sessionStorage.getItem('mxiRiskKey')||''}
function headers(){return {'Content-Type':'application/json','X-Risk-Monitor-Key':key()}}
function saveKey(){const k=document.getElementById('apiKey').value.trim();if(!k){alert('Enter API key');return}sessionStorage.setItem('mxiRiskKey',k);document.getElementById('connectionStatus').textContent='Key stored for this tab. Testing…';loadTrades()}
async function call(path,opts={}){const r=await fetch(path,{...opts,headers:{...headers(),...(opts.headers||{})}});const d=await r.json();if(!r.ok)throw new Error(d.message||'Request failed');return d}
async function createTrade(){
 try{
 const t={trade_id:val('tradeId'),symbol:val('symbol'),exchange:val('exchange'),instrument_token:val('token'),side:val('side'),entry_price:Number(val('entry')),quantity:Number(val('qty')),stop_loss:Number(val('stop')),target_price:Number(val('target')),executed_at:val('executedAt'),status:'EXECUTED',notes:val('notes')};
 const d=await call('/api/risk/trades',{method:'POST',body:JSON.stringify(t)});
 document.getElementById('saveStatus').textContent='Saved. No broker order placed.';await loadTrades();
 }catch(e){document.getElementById('saveStatus').textContent=e.message}
}
function val(id){return document.getElementById(id).value.trim()}
async function loadTrades(){
 try{const d=await call('/api/risk/trades');trades=d.trades||[];document.getElementById('connectionStatus').textContent='Connected • '+trades.length+' trade records';renderTrades()}
 catch(e){document.getElementById('connectionStatus').textContent=e.message}
}
function renderTrades(){
 const host=document.getElementById('tradeList');host.innerHTML='';
 const open=trades.filter(t=>t.status==='EXECUTED');
 if(!trades.length){host.textContent='No trade records.';return}
 for(const t of trades){
 const row=document.createElement('div');row.className='row';
 const desc=document.createElement('div');desc.innerHTML='<strong>'+esc(t.trade_id)+' · '+esc(t.symbol)+'</strong><div class="muted">'+esc(t.side)+' · Entry '+t.entry_price+' · Qty '+t.quantity+' · SL '+t.stop_loss+' · Target '+t.target_price+'</div>';
 const status=document.createElement('span');status.className='tag';status.textContent=t.status;
 row.append(desc,status);
 if(t.status==='EXECUTED'){
 const check=document.createElement('button');check.textContent='Check now';check.onclick=()=>checkTrade(t.trade_id);row.append(check);
 const close=document.createElement('button');close.className='danger';close.textContent='Mark closed';close.onclick=()=>closeTrade(t.trade_id);row.append(close);
 }
 host.append(row);
 }
}
function esc(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
async function checkTrade(id){
 try{const d=await call('/api/risk/trades/'+encodeURIComponent(id)+'/check',{method:'POST',body:'{}'});lastEvaluations.unshift(d.evaluation);lastEvaluations=lastEvaluations.slice(0,30);renderAlerts();return d.evaluation}
 catch(e){const fail={trade_id:id,action:'DATA_UNAVAILABLE',reason:e.message};lastEvaluations.unshift(fail);renderAlerts();return fail}
}
function renderAlerts(){
 const box=document.getElementById('latestAlerts');box.innerHTML='';
 for(const e of lastEvaluations.slice(0,10)){const p=document.createElement('div');p.className='alert';p.textContent=JSON.stringify(e,null,2);box.append(p)}
}
async function runChecks(){
 await loadTrades();
 const open=trades.filter(t=>t.status==='EXECUTED');
 for(const t of open){await checkTrade(t.trade_id);await new Promise(r=>setTimeout(r,1100))}
 document.getElementById('monitorStatus').textContent='Last completed check: '+new Date().toLocaleString()+' • '+open.length+' active trade(s).';
}
function startMonitor(){if(timer)clearInterval(timer);runChecks();timer=setInterval(runChecks,300000);document.getElementById('monitorStatus').textContent='5-minute best-effort browser monitoring active.';document.getElementById('monitorButton').textContent='Monitoring active'}
function stopMonitor(){if(timer)clearInterval(timer);timer=null;document.getElementById('monitorStatus').textContent='Monitoring paused.';document.getElementById('monitorButton').textContent='Start 5-minute checks'}
async function closeTrade(id){if(!confirm('Mark '+id+' as CLOSED? This only stops monitoring; no order will be placed.'))return;try{await call('/api/risk/trades/'+encodeURIComponent(id)+'/status',{method:'POST',body:JSON.stringify({status:'CLOSED'})});await loadTrades()}catch(e){alert(e.message)}}
function copyChatGPT(){
 const active=lastEvaluations.filter(x=>x);const text='Please analyze these MarketXInsight active trade risk updates. Distinguish source facts from interpretation. Do not assume orders were placed.\n\n'+JSON.stringify(active,null,2);
 navigator.clipboard.writeText(text).then(()=>alert('Copied. Paste this into the MarketXInsight ChatGPT conversation.')).catch(()=>alert('Clipboard unavailable; copy the visible latest update manually.'));
}
document.getElementById('executedAt').value=new Date().toISOString();
// One-click login: read token from URL fragment (not sent in HTTP request), store for this tab,
// then remove it from the browser address bar.
(function bootstrapPrivateSession(){
 const marker='#mxi=';
 if(window.location.hash.startsWith(marker)){
  const token=decodeURIComponent(window.location.hash.slice(marker.length));
  if(token){
   sessionStorage.setItem('mxiRiskKey',token);
   history.replaceState(null,document.title,window.location.pathname+window.location.search);
   document.getElementById('connectionStatus').textContent='Secure session established. Connecting…';
   loadTrades();
  }
 }
})();
</script></body></html>"""
