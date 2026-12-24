"""Guarded automatic MT5 execution loop. Starts only after explicit authorization."""
import asyncio, datetime, json, math
from .research import features
from .storage import get_strategies, audit, db_connect
from .config import settings

def _last_processed(strategy_id):
    with db_connect() as db:
        row=db.execute("SELECT value FROM runtime WHERE key=?",(f"bar:{strategy_id}",)).fetchone()
        return row["value"] if row else None

def _mark_processed(strategy_id, stamp):
    with db_connect() as db:
        db.execute("INSERT OR REPLACE INTO runtime(key,value) VALUES (?,?)",(f"bar:{strategy_id}",str(stamp)))

def _volume_for_risk(mt5, symbol, equity, risk_pct, sl_points):
    info=mt5.symbol_info(symbol)
    if not info or not info.point or not info.trade_tick_size or not info.trade_tick_value:
        raise RuntimeError("Broker symbol tick value/size unavailable; cannot calculate risk-sized volume")
    risk_cash=equity*risk_pct/100.0
    sl_price=sl_points*info.point
    loss_per_lot=(sl_price/info.trade_tick_size)*info.trade_tick_value
    if loss_per_lot<=0: raise RuntimeError("Invalid broker tick value; refusing order")
    raw=risk_cash/loss_per_lot
    step=info.volume_step or 0.01
    volume=math.floor(raw/step)*step
    volume=max(0.0,round(volume,8))
    if volume<info.volume_min: raise RuntimeError("Minimum broker volume exceeds configured risk budget; refusing order")
    return min(volume,info.volume_max)

def _daily_loss_percent(mt5, balance):
    now=datetime.datetime.now()
    start=now.replace(hour=0,minute=0,second=0,microsecond=0)
    deals=mt5.history_deals_get(start,now)
    if deals is None: return 0.0
    pnl=sum(float(d.profit)+float(d.commission)+float(d.swap)+float(d.fee) for d in deals)
    return max(0.0,-pnl/max(balance,1)*100.0)

async def execution_loop(adapter, runtime):
    while True:
        try:
            if runtime.get("authorized") and not runtime.get("emergency_stop") and adapter.connected:
                mt5=adapter.mt5
                account=mt5.account_info()
                terminal=mt5.terminal_info()
                if not account or not terminal or not terminal.trade_allowed or not account.trade_allowed:
                    await asyncio.sleep(2); continue
                if _daily_loss_percent(mt5,float(account.balance)) >= runtime["daily_loss_percent"]:
                    runtime["authorized"]=False
                    audit("daily_loss_lockout",json.dumps({"login":account.login}))
                    await asyncio.sleep(2); continue
                for s in get_strategies():
                    if s["status"]!="ELIGIBLE" or s["historical_accuracy"]<settings.activation_accuracy:
                        continue
                    symbol=s["symbol"]
                    positions=mt5.positions_get(symbol=symbol) or []
                    if len(positions)>=runtime["max_positions_per_symbol"]: continue
                    raw=adapter.history(symbol,s["timeframe"],250)
                    d=features(raw)
                    row=d.iloc[-1]
                    stamp=str(raw.iloc[-1]["time"])
                    if _last_processed(s["id"])==stamp: continue
                    rule=json.loads(s["rule_json"])
                    value=float(row[rule["feature"]])
                    signal=(value>rule["threshold"]) if rule["operator"]==">" else (value<=rule["threshold"])
                    # Mark each completed bar once, even if no signal, to prevent duplicate orders.
                    _mark_processed(s["id"],stamp)
                    if not signal: continue
                    info=mt5.symbol_info(symbol); tick=mt5.symbol_info_tick(symbol)
                    if not info or not tick or not info.point: continue
                    spread=(tick.ask-tick.bid)/info.point
                    if spread>runtime["max_spread_points"]: continue
                    volume=_volume_for_risk(mt5,symbol,float(account.equity),runtime["risk_percent"],runtime["sl_points"])
                    buy=s["direction"]=="BUY"
                    price=tick.ask if buy else tick.bid
                    sl=price-runtime["sl_points"]*info.point if buy else price+runtime["sl_points"]*info.point
                    tp=price+runtime["tp_points"]*info.point if buy else price-runtime["tp_points"]*info.point
                    # Respect broker stop-distance and normalize prices to symbol precision.
                    min_stop=max(float(info.trade_stops_level or 0),0)*info.point
                    if abs(price-sl)<min_stop or abs(tp-price)<min_stop: continue
                    sl=round(sl,info.digits); tp=round(tp,info.digits)
                    result=adapter.order(symbol,s["direction"],volume,sl,tp,settings.magic_number)
                    audit("order_result",json.dumps({"strategy_id":s["id"],"symbol":symbol,"direction":s["direction"],"volume":volume,"result":result},default=str))
                    if result.get("retcode") not in (mt5.TRADE_RETCODE_DONE,mt5.TRADE_RETCODE_PLACED,mt5.TRADE_RETCODE_DONE_PARTIAL):
                        runtime["last_error"]=f"Broker rejected order: {result}"
            await asyncio.sleep(2)
        except Exception as exc:
            runtime["last_error"]=str(exc)
            audit("execution_error",json.dumps({"error":str(exc)}))
            await asyncio.sleep(5)
