"""Generate one-shot command queue entries from EA-uploaded completed bars."""
import asyncio, json, uuid
import pandas as pd
from .bridge import status, load_bars, queue_command
from .research import features
from .storage import get_strategies, audit
from .config import settings

async def bridge_signal_loop(runtime):
    seen={}
    while True:
        try:
            if runtime.get("authorized") and not runtime.get("emergency_stop"):
                for ea in status():
                    if not ea["connected"]: continue
                    ea_id=ea["ea_id"]
                    for s in get_strategies():
                        if s["status"]!="ELIGIBLE" or s["historical_accuracy"]<settings.activation_accuracy: continue
                        rows=load_bars(ea_id,s["symbol"],s["timeframe"])
                        if len(rows)<100: continue
                        stamp=str(rows[-1]["time"])
                        key=(ea_id,s["id"])
                        if seen.get(key)==stamp: continue
                        d=features(pd.DataFrame(rows))
                        value=float(d.iloc[-1][s["feature"]])
                        rule=json.loads(s["rule_json"])
                        signal=(value>rule["threshold"]) if rule["operator"]==">" else (value<=rule["threshold"])
                        seen[key]=stamp
                        if not signal: continue
                        command={"id":uuid.uuid4().hex,"symbol":s["symbol"],"direction":s["direction"],
                                 "sl_points":runtime["sl_points"],"tp_points":runtime["tp_points"],
                                 "risk_percent":runtime["risk_percent"],"max_spread_points":runtime["max_spread_points"],"daily_loss_percent":runtime["daily_loss_percent"],"max_positions_per_symbol":runtime["max_positions_per_symbol"],"strategy_id":s["id"],
                                 "historical_accuracy":s["historical_accuracy"],"bar_time":stamp}
                        queue_command(ea_id,command)
                        audit("bridge_command_queued",json.dumps(command))
            await asyncio.sleep(2)
        except Exception as exc:
            runtime["last_error"]=str(exc)
            audit("bridge_worker_error",str(exc))
            await asyncio.sleep(5)
