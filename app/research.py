"""Chronological strategy discovery with a strict untouched holdout.

Candidate thresholds are fitted only on the training prefix. The final chronological
holdout is used once for evaluation. Transaction-cost validation is deliberately
separate: this feed does not yet provide per-bar spread, commission, swap and
slippage, so no strategy can be marked ELIGIBLE from this module alone.
"""
import hashlib, json
import numpy as np
import pandas as pd
from .config import settings

FEATURES = ["return_skew", "room_to_high", "room_to_low", "volatility_ratio",
            "sweep", "volume_ratio", "lower_wick", "candle_body", "move_3", "ou_speed"]

def features(raw: pd.DataFrame) -> pd.DataFrame:
    d = raw.copy()
    required = {"open","high","low","close","tick_volume"}
    if not required.issubset(d.columns):
        raise ValueError("MT5 bars are missing required OHLCV fields")
    o,h,l,c,v = (d[x].astype(float) for x in ["open","high","low","close","tick_volume"])
    ret = c.pct_change()
    roll_hi, roll_lo = h.rolling(20).max(), l.rolling(20).min()
    span = (roll_hi-roll_lo).replace(0,np.nan)
    d["return_skew"] = ret.rolling(20).skew()
    d["room_to_high"] = (roll_hi-c)/span
    d["room_to_low"] = (c-roll_lo)/span
    tr = pd.concat([(h-l),(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    gk = (0.5*np.log((h/l).clip(lower=1e-12))**2 -
          (2*np.log(2)-1)*np.log((c/o).abs().clip(lower=1e-12))**2).clip(lower=0)
    d["volatility_ratio"] = np.sqrt(gk.rolling(20).mean()) / tr.rolling(20).mean().replace(0,np.nan)
    d["sweep"] = ((h>roll_hi.shift()) | (l<roll_lo.shift())).astype(float)
    d["volume_ratio"] = v/v.rolling(20).mean().replace(0,np.nan)
    rng=(h-l).replace(0,np.nan)
    d["lower_wick"] = (np.minimum(o,c)-l)/rng
    d["candle_body"] = (c-o)/rng
    d["move_3"] = c.pct_change(3)
    mean=c.ewm(span=20,adjust=False).mean()
    d["ou_speed"] = (c-mean).diff().abs()/(c-mean).abs().shift().replace(0,np.nan)
    return d

def _metrics(values):
    values=np.asarray(values,dtype=float)
    values=values[np.isfinite(values)]
    if not len(values): return 0.0,0.0,0.0,0.0,0
    wins=int((values>0).sum())
    gains=float(values[values>0].sum())
    losses=float(-values[values<0].sum())
    pf=gains/losses if losses>0 else (999.0 if gains>0 else 0.0)
    equity=np.cumsum(values)
    dd=float(np.max(np.maximum.accumulate(equity)-equity)) if len(equity) else 0.0
    return wins/len(values),pf,float(values.mean()),dd,len(values)

def discover(raw: pd.DataFrame, symbol: str, timeframe: str):
    if len(raw)<300:
        raise ValueError("At least 300 genuine chronological bars are required for train/holdout validation")
    d=features(raw).reset_index(drop=True)
    split=int(len(d)*0.70)
    if split<150 or len(d)-split<100:
        raise ValueError("Insufficient bars for the 70/30 chronological train/holdout split")
    forward=d.close.shift(-1)/d.close-1.0
    labels=np.sign(forward.to_numpy())
    train=d.iloc[:split]
    candidates=[]
    for feature in FEATURES:
        train_values=train[feature].replace([np.inf,-np.inf],np.nan).dropna()
        if len(train_values)<100: continue
        thresholds=np.unique(np.nanquantile(train_values,[.1,.2,.3,.4,.5,.6,.7,.8,.9]))
        for threshold in thresholds:
            for op in (">","<="):
                train_mask=(train[feature]>threshold) if op==">" else (train[feature]<=threshold)
                for direction,sign in (("BUY",1),("SELL",-1)):
                    valid=train_mask.to_numpy() & (labels[:split]!=0) & np.isfinite(forward.iloc[:split].to_numpy())
                    n=int(valid.sum())
                    if n<settings.min_historical_trades: continue
                    train_returns=forward.iloc[:split].to_numpy()[valid]*sign
                    train_acc,pf,expectancy,train_dd,train_n=_metrics(train_returns)
                    # Evaluate the frozen rule on the untouched final 30%.
                    hold=d.iloc[split:][feature]
                    hold_mask=(hold>threshold) if op==">" else (hold<=threshold)
                    hold_returns=forward.iloc[split:].to_numpy()*sign
                    hvalid=hold_mask.to_numpy() & (labels[split:]!=0) & np.isfinite(hold_returns)
                    oos_acc,oos_pf,oos_exp,oos_dd,oos_n=_metrics(hold_returns[hvalid])
                    # Three chronological slices of the holdout; report the weakest fold.
                    fold_acc=[]
                    idx=np.arange(len(hold))
                    for fold in np.array_split(idx,3):
                        if not len(fold): continue
                        fv=hvalid[fold]
                        if int(fv.sum())<5:
                            fold_acc.append(0.0)
                        else:
                            fold_acc.append(_metrics(hold_returns[fold][fv])[0])
                    holdout_min=min(fold_acc) if fold_acc else 0.0
                    rule={"feature":feature,"operator":op,"threshold":float(threshold)}
                    sid=hashlib.sha1(json.dumps([symbol,timeframe,direction,rule],sort_keys=True).encode()).hexdigest()[:16]
                    passes=oos_n>=30 and oos_acc>=settings.activation_accuracy and holdout_min>=settings.activation_accuracy
                    # No cost fields exist in the current MT5 history contract. Never qualify on gross returns.
                    status="AWAITING_COST_VALIDATION" if passes else "TESTING"
                    candidates.append({
                      "id":sid,"symbol":symbol,"timeframe":timeframe,"direction":direction,
                      "feature":feature,"operator":op,"threshold":float(threshold),
                      "historical_accuracy":round(float(train_acc),4),"historical_trades":train_n,
                      "profit_factor":round(float(pf),4),"expectancy":round(expectancy,8),
                      "max_drawdown":round(float(train_dd),8),
                      "out_of_sample_accuracy":round(float(oos_acc),4),
                      "out_of_sample_trades":oos_n,"out_of_sample_profit_factor":round(float(oos_pf),4),
                      "out_of_sample_expectancy":round(float(oos_exp),8),
                      "out_of_sample_max_drawdown":round(float(oos_dd),8),
                      "holdout_min_fold_accuracy":round(float(holdout_min),4),\n                      "walk_forward_validated":False,
                      "costs_validated":False,"status":status,
                      "qualification_reason":"Missing measured spread, commission, swap and slippage data; gross results cannot qualify.",
                      "rule_json":json.dumps(rule)
                    })
    candidates.sort(key=lambda x:(x["out_of_sample_accuracy"],x["holdout_min_fold_accuracy"],
                                  x["out_of_sample_profit_factor"],x["out_of_sample_trades"]),reverse=True)
    return candidates[:100]
