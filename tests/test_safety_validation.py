import numpy as np
import pandas as pd

from app.research import discover

def test_candidates_are_not_qualified_without_measured_costs():
    rng = np.random.default_rng(20261224)
    n = 1800
    close = 2000 + np.cumsum(rng.normal(0.02, 1.0, n))
    raw = pd.DataFrame({
        "open": np.r_[close[0], close[:-1]],
        "high": close + rng.uniform(0.2, 1.5, n),
        "low": close - rng.uniform(0.2, 1.5, n),
        "close": close,
        "tick_volume": rng.integers(100, 2000, n),
    })

    candidates = discover(raw, "XAUUSDm", "M5")

    assert candidates
    assert all(row["status"] != "ELIGIBLE" for row in candidates)
    assert all(row["costs_validated"] is False for row in candidates)
    assert all("out_of_sample_accuracy" in row for row in candidates)
    assert all("walk_forward_min_accuracy" in row for row in candidates)
    assert all("Missing measured spread" in row["qualification_reason"] for row in candidates)
