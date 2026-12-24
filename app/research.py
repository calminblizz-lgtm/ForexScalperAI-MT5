"""Rule discovery on genuine historical bars; no holdout split. Next-bar outcome avoids same-bar lookahead."""
import hashlib, json
import numpy as np
import pandas as pd
from .config import settings

FEATURES = ["return_skew", "room_to_high", "room_to_low", "volatility_ratio",
            "sweep", "volume_ratio", "lower_wick", "candle_body", "move_3", "ou_speed"]

def features(raw: pd.DataFrame) -> pd.DataFrame:
    d = raw.copy()
    required = {"open","high","low","close","tick_volume"}
    if not required.issubset(d.columns): raise ValueError("MT5 bars are missing required OHLCV fields")
    o,h,l,c,v = (d[x].astype(float) for x in ["open","high","low","close","tick_volume"])
    ret = c.pct_change()
    roll_hi, roll_lo = h.rolling(20).max(), l.rolling(20).min()
    span = (roll_hi-roll_lo).replace(0,np.nan)
    d["return_skew"] = ret.rolling(20).skew()
    d["room_to_high"] = (roll_hi-c)/span
    d["room_to_low"] = (c-roll_lo)/span
    tr = pd.concat([(h-l),(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    gk = (0.5*np.log((h/l).clip(lower=1e-12))**2 - (2*np.log(2)-1)*np.log((c/o).abs().clip(lower=1e-12))**2).clip(lower=0)
    d["volatility_ratio"] = np.sqrt(gk.rolling(20).mean()) / (tr.rolling(20).mean().replace(0,np.nan))
    d["sweep"] = ((h>roll_hi.shift()) | (l<roll_lo.shift())).astype(float)
    d["volume_ratio"] = v/(v.rolling(20).mean().replace(0,np.nan))
    rng=(h-l).replace(0,np.nan)
    d["lower_wick"] = (np.minimum(o,c)-l)/rng
    d["candle_body"] = (c-o)/rng
    d["move_3"] = c.pct_change(3)
    mean=c.ewm(span=20,adjust=False).mean()
    d["ou_speed"] = (c-mean).diff().abs()/(c-mean).abs().shift().replace(0,np.nan)
    return d

def discover(raw: pd.DataFrame, symbol: str, timeframe: str):
    d=features(raw)
    # Signal at bar t is judged against direction of the following completed bar.
    forward=(d.close.shift(-1)-d.close)
    y=np.where(forward>0,1,np.where(forward<0,-1,0))
    out=[]
    for feature in FEATURES:
        s=d[feature].replace([np.inf,-np.inf],np.nan).dropna()
        if len(s)<100: continue
        # Quantile thresholds provide a compact, deterministic rule search.
        qs=np.unique(np.nanquantile(s,[.1,.2,.3,.4,.5,.6,.7,.8,.9]))
        for threshold in qs:
            for op in (">", "<="):
                mask=(d[feature]>threshold) if op==">" else (d[feature]<=threshold)
                for direction, sign in (("BUY",1),("SELL",-1)):
                    valid=mask & pd.Series(y,index=d.index).ne(0)
                    n=int(valid.sum())
                    if n<settings.min_historical_trades: continue
                    wins=int(((pd.Series(y,index=d.index)==sign)&valid).sum())
                    accuracy=wins/n
                    # Directional hit rate is counted separately from actual next-bar return.
                    forward_return=(d.close.shift(-1)/d.close-1).to_numpy()
                    directional_return=forward_return*sign
                    vals=pd.Series(np.where(valid.to_numpy(),directional_return,np.nan)).dropna()
                    gains=float(vals[vals>0].sum()); losses=float(-vals[vals<0].sum())
                    pf=(gains/losses) if losses>0 else (999.0 if gains>0 else 0.0)
                    expectancy=float(vals.mean()) if len(vals) else 0.0
                    equity=vals.cumsum()
                    dd=float((equity.cummax()-equity).max()) if len(equity) else 0.0
                    rule={"feature":feature,"operator":op,"threshold":float(threshold)}
                    sid=hashlib.sha1(json.dumps([symbol,timeframe,direction,rule],sort_keys=True).encode()).hexdigest()[:16]
                    eligible=accuracy>=settings.activation_accuracy
                    out.append({"id":sid,"symbol":symbol,"timeframe":timeframe,"direction":direction,
                      "feature":feature,"operator":op,"threshold":float(threshold),
                      "historical_accuracy":round(float(accuracy),4),"historical_trades":n,
                      "profit_factor":round(float(pf),4),"expectancy":round(expectancy,6),
                      "max_drawdown":round(dd,6),"status":"ELIGIBLE" if eligible else "TESTING",
                      "rule_json":json.dumps(rule)})
    # Keep highest-quality candidate rules; duplicates across threshold quantiles can remain informative.
    out.sort(key=lambda x:(x["historical_accuracy"],x["profit_factor"],x["historical_trades"]),reverse=True)
    return out[:100]
