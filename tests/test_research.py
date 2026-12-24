import pandas as pd
import numpy as np
from app.research import features

def test_features_are_created():
    n=500
    close=pd.Series(2000+np.cumsum(np.random.default_rng(7).normal(0,1,n)))
    raw=pd.DataFrame({"open":close.shift().fillna(close),"high":close+1,"low":close-1,
                      "close":close,"tick_volume":np.arange(n)+100})
    result=features(raw)
    for col in ["return_skew","room_to_high","room_to_low","volume_ratio","lower_wick","candle_body","move_3"]:
        assert col in result.columns
    assert len(result)==n
