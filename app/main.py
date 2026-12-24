from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from .config import settings
from .storage import init_db, audit, save_strategy, get_strategies
from .mt5 import MT5Adapter
from .research import discover
import json, asyncio
from .execution import execution_loop
from .bridge import init_bridge, heartbeat as bridge_heartbeat, status as bridge_status, save_bars, load_bars, next_command, acknowledge, cancel_pending_commands
from .bridge_execution import bridge_signal_loop
import pandas as pd

app=FastAPI(title="ForexScalperAI-MT5",version="0.1.0")
mt5=MT5Adapter()
runtime={"emergency_stop":False,"authorized":False,"last_error":None}
init_db()
init_bridge()
_worker_task=None
_bridge_worker_task=None

@app.on_event("startup")
async def start_execution_worker():
    global _worker_task, _bridge_worker_task
    if _worker_task is None:
        _worker_task=asyncio.create_task(execution_loop(mt5,runtime))
    if _bridge_worker_task is None:
        _bridge_worker_task=asyncio.create_task(bridge_signal_loop(runtime))

class HistoryRequest(BaseModel):
    symbol:str=Field(min_length=1)
    timeframe:str=Field(min_length=2)
    bars:int=Field(default=10000,ge=100,le=100000)

class AuthorizationRequest(BaseModel):
    confirm_demo_or_live_account:bool
    risk_percent:float=Field(gt=0,le=1)
    daily_loss_percent:float=Field(gt=0,le=10)
    max_spread_points:float=Field(gt=0)
    stop_loss_points:int=Field(gt=0)
    take_profit_points:int=Field(gt=0)
    max_positions_per_symbol:int=Field(default=1,ge=1,le=10)

@app.get("/",response_class=HTMLResponse)
def home():
    return HTMLResponse("""<!doctype html><html><head><meta name='viewport' content='width=device-width,initial-scale=1'><title>ForexScalperAI</title><style>
    body{margin:0;background:#0b1220;color:#e8eef8;font:16px system-ui}header{padding:22px;background:#111c30;border-bottom:1px solid #26364e}main{padding:18px;max-width:1000px;margin:auto}h1{margin:0;color:#55d6c2}section{background:#111c30;border:1px solid #2b3b53;border-radius:14px;padding:16px;margin:14px 0}button,input,select{padding:11px;margin:5px;border-radius:8px;border:1px solid #40516a;background:#17243a;color:white}button{background:#0b8f79;font-weight:700}pre{white-space:pre-wrap;overflow-wrap:anywhere;color:#c6d5e8}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px}.muted{color:#9aabc2}</style></head><body><header><h1>ForexScalperAI</h1><div class='muted'>Historical strategy discovery · 80% activation · MT5 desktop</div></header><main>
    <section><h2>MT5 connection</h2><button onclick='post("/api/mt5/connect",{}).then(refresh)'>Connect to MT5 desktop</button><button onclick='get("/api/mt5/status").then(show)'>Refresh status</button><pre id='mt5'>Not connected</pre></section>
    <section><h2>Historical research</h2><div class='grid'><label>Symbol<br><input id='symbol' placeholder='Exact MT5 symbol'></label><label>Timeframe<br><select id='tf'><option>M1</option><option>M5</option><option>M15</option><option>H1</option><option>H4</option><option>D1</option></select></label><label>Bars<br><input id='bars' type='number' value='10000' min='100'></label></div><button onclick='discover()'>Load history & discover strategies</button><pre id='research'>Choose your broker symbol and timeframe.</pre></section>
    <section><h2>Strategies</h2><div id='strategies' class='muted'>No strategies discovered yet.</div></section>
    <section><h2>Automatic execution authorization</h2><p class='muted'>The engine trades eligible strategies automatically after explicit authorization. All risk interlocks remain mandatory. Start on demo.</p><div class='grid'><label>Risk per trade %<input id='risk' type='number' value='0.25' min='0.01' max='1' step='0.01'></label><label>Daily loss limit %<input id='daily' type='number' value='2' min='0.1' max='10' step='0.1'></label><label>Max spread points<input id='spread' type='number' value='50' min='1'></label><label>Stop loss points<input id='sl' type='number' value='300' min='1'></label><label>Take profit points<input id='tp' type='number' value='300' min='1'></label><label>Max positions per symbol<input id='maxpos' type='number' value='1' min='1' max='10'></label></div><label><input id='confirm' type='checkbox'> I have verified the connected MT5 account and authorize automatic order execution.</label><br><button onclick='authorize()'>Authorize automatic execution</button><button onclick='post("/api/trading/emergency-stop",{}).then(refresh)' style='background:#b33'>EMERGENCY STOP</button><pre id='execution'>Not authorized</pre></section>
    </main><script>
    async function get(p){let r=await fetch(p);let j=await r.json();if(!r.ok)throw Error(j.detail||r.statusText);return j}
    async function post(p,b){let r=await fetch(p,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)});let j=await r.json();if(!r.ok)throw Error(j.detail||r.statusText);return j}
    function show(x){document.querySelector('#mt5').textContent=JSON.stringify(x,null,2)}
    async function refresh(){try{show(await get('/api/mt5/status'));document.querySelector('#execution').textContent=JSON.stringify(await get('/api/trading/status'),null,2);let s=await get('/api/strategies');document.querySelector('#strategies').innerHTML=s.map(x=>'<section><b>'+x.direction+' · '+x.symbol+' '+x.timeframe+'</b><br>Historical hit rate: '+(x.historical_accuracy*100).toFixed(1)+'% · signals: '+x.historical_trades+'<br>Profit factor: '+x.profit_factor+' · '+x.status+'</section>').join('')||'No strategies yet'}catch(e){alert(e)}}
    async function discover(){try{let x=await post('/api/research/discover',{symbol:document.querySelector('#symbol').value,timeframe:document.querySelector('#tf').value,bars:+document.querySelector('#bars').value});document.querySelector('#research').textContent=JSON.stringify(x,null,2);await refresh()}catch(e){alert(e)}}
    async function authorize(){try{let x=await post('/api/trading/authorize',{confirm_demo_or_live_account:document.querySelector('#confirm').checked,risk_percent:+document.querySelector('#risk').value,daily_loss_percent:+document.querySelector('#daily').value,max_spread_points:+document.querySelector('#spread').value,stop_loss_points:+document.querySelector('#sl').value,take_profit_points:+document.querySelector('#tp').value,max_positions_per_symbol:+document.querySelector('#maxpos').value});document.querySelector('#execution').textContent=JSON.stringify(x,null,2)}catch(e){alert(e)}}
    refresh();setInterval(refresh,10000)
    </script></body></html>""")

@app.get("/api/health")
def health(): return {"ok":True,"version":"0.1.0","mt5_connected":mt5.connected,"execution_authorized":runtime["authorized"],"emergency_stop":runtime["emergency_stop"]}
@app.post("/api/mt5/connect")
def connect():
    try:return mt5.connect()
    except Exception as e: raise HTTPException(503,str(e))
@app.get("/api/mt5/status")
def mt5_status(): return {"native_python_connector":mt5.status(),"winlator_eas":bridge_status()}
@app.get("/api/mt5/symbols")
def symbols():
    try:return {"symbols":mt5.symbols()}
    except Exception as e: raise HTTPException(503,str(e))
@app.post("/api/research/discover")
def research(req:HistoryRequest):
    try:
        connected_eas=[x for x in bridge_status() if x["connected"]]
        if connected_eas:
            bars=pd.DataFrame(load_bars(connected_eas[0]["ea_id"],req.symbol,req.timeframe))
        else:
            bars=mt5.history(req.symbol,req.timeframe,req.bars)
        if len(bars)<100: raise RuntimeError("No uploaded MT5 history for this exact symbol/timeframe. Attach the bridge EA and wait for history upload.")
        found=discover(bars,req.symbol,req.timeframe)
        for row in found: save_strategy(row)
        audit("research_complete",json.dumps({"symbol":req.symbol,"timeframe":req.timeframe,"bars":len(bars),"strategies":len(found)}))
        return {"symbol":req.symbol,"timeframe":req.timeframe,"bars":len(bars),"unseen_split":True,"split_method":"chronological 70/30; candidate thresholds fitted on first 70% only","cost_validation_available":False,"activation_accuracy":settings.activation_accuracy,"strategies_found":len(found),"eligible":sum(x["status"]=="ELIGIBLE" for x in found),"strategies":found}
    except Exception as e: raise HTTPException(400,str(e))
@app.get("/api/strategies")
def strategies(): return get_strategies()
@app.get("/api/settings")
def get_settings():
    return {"activation_accuracy":settings.activation_accuracy,"minimum_historical_trades":settings.min_historical_trades,"live_execution_authorized":runtime["authorized"],"emergency_stop":runtime["emergency_stop"]}
@app.put("/api/settings")
def update_settings(): return {"detail":"Settings are managed in .env and the authorization panel in this initial build."}
@app.get("/api/trading/status")
def trading_status(): return {"authorized":runtime["authorized"],"emergency_stop":runtime["emergency_stop"],"execution_locked":True,"lock_reason":"Demo attestation, measured trading costs, walk-forward evidence and broker reconciliation are not yet complete.","mode":"execution disabled pending safety validation"}
@app.post("/api/bridge/heartbeat")
def bridge_heartbeat_route(ea_id:str, payload:dict):
    bridge_heartbeat(ea_id,payload)
    return {"ok":True,"ea_id":ea_id}
@app.post("/api/bridge/history")
def bridge_history_route(ea_id:str,symbol:str,timeframe:str,payload:dict):
    tf=timeframe.replace("PERIOD_","")
    save_bars(ea_id,symbol,tf,payload.get("bars",[]))
    return {"ok":True,"bars":len(payload.get("bars",[])),"timeframe":tf}
@app.get("/api/bridge/next")
def bridge_next_route(ea_id:str):
    if not runtime["authorized"] or runtime["emergency_stop"]:
        return {"status":"LOCKED"}
    return next_command(ea_id) or {"status":"NONE"}
@app.post("/api/bridge/ack")
def bridge_ack_route(ea_id:str,command_id:str,payload:dict):
    acknowledge(command_id,payload)
    return {"ok":True}
@app.get("/api/bridge/status")
def bridge_status_route():
    return {"eas":bridge_status()}
@app.post("/api/trading/authorize")
def authorize(req:AuthorizationRequest):
    raise HTTPException(423,"Execution authorization is locked pending verified demo-account attestation, end-to-end risk tests, command expiry/idempotency, broker acknowledgement reconciliation, and measured trading-cost validation.")
    if not req.confirm_demo_or_live_account: raise HTTPException(400,"Confirm the MT5 account before authorization")
    try:
        status=mt5.status()
        connected_eas=[x for x in bridge_status() if x["connected"]]
        if connected_eas:
            account=connected_eas[0]["terminal"]
            if not account.get("terminal_connected") or not account.get("trade_allowed") or not account.get("account_trade_allowed"):
                raise HTTPException(409,"Winlator MT5 terminal is disconnected or Algo Trading is disabled")
            if not account.get("login") or not account.get("server"):
                raise HTTPException(409,"EA has not reported a valid MT5 account")
        else:
            account=status.get("account")
            if not status["connected"] or not account: raise HTTPException(409,"Neither native MT5 nor Winlator EA bridge is connected")
            if not status["terminal"].get("trade_allowed",False) or not account.get("trade_allowed",False):
                raise HTTPException(409,"MT5 terminal/account does not permit algorithmic trading")
        if req.risk_percent>1: raise HTTPException(400,"Risk per trade cannot exceed 1% in this build")
        runtime["risk_percent"]=req.risk_percent;runtime["daily_loss_percent"]=req.daily_loss_percent
        runtime["max_spread_points"]=req.max_spread_points;runtime["sl_points"]=req.stop_loss_points;runtime["tp_points"]=req.take_profit_points
        runtime["max_positions_per_symbol"]=req.max_positions_per_symbol
        runtime["authorized"]=True;runtime["emergency_stop"]=False
        audit("execution_authorized",json.dumps({"login":account.get("login"),"server":account.get("server"),"risk_percent":req.risk_percent}))
        return {"authorized":True,"message":"Automatic execution armed. The Winlator EA bridge will receive qualifying strategy commands when connected; use demo first."}
    except HTTPException: raise
    except Exception as e: raise HTTPException(409,str(e))
@app.post("/api/trading/emergency-stop")
def emergency_stop():
    runtime["emergency_stop"]=True;runtime["authorized"]=False
    cancelled=cancel_pending_commands("operator emergency stop")
    audit("emergency_stop",json.dumps({"message":"Execution disarmed by operator","pending_commands_cancelled":cancelled}))
    return {"emergency_stop":True,"authorized":False}
@app.post("/api/trading/resume")
def resume(): raise HTTPException(409,"Re-authorize explicitly after reviewing account and risk settings.")
