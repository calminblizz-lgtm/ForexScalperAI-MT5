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
    assert all("holdout_min_fold_accuracy" in row for row in candidates)\n    assert all(row["walk_forward_validated"] is False for row in candidates)
    assert all("Missing measured spread" in row["qualification_reason"] for row in candidates)

def test_execution_authorization_fails_closed_and_bridge_poll_is_locked():
    from fastapi import HTTPException
    from app.main import AuthorizationRequest, authorize, bridge_next_route, runtime

    runtime["authorized"] = False
    runtime["emergency_stop"] = True
    assert bridge_next_route("test-ea") == {"status": "LOCKED"}

    request = AuthorizationRequest(
        confirm_demo_or_live_account=True,
        risk_percent=0.25,
        daily_loss_percent=2,
        max_spread_points=50,
        stop_loss_points=300,
        take_profit_points=300,
        max_positions_per_symbol=1,
    )
    try:
        authorize(request)
    except HTTPException as exc:
        assert exc.status_code == 423
    else:
        raise AssertionError("Trading authorization must remain locked")
