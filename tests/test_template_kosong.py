
import pytest
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))
import cc_strategy3 as S
from cc_config import DEFAULTS

DATA = {"info": {"bid": 2500.5, "ask": 2500.6, "point": 0.01},
        "m5": {"time": list(range(1, 21)), "open": [1.0]*20,
               "high": [1.0]*20, "low": [1.0]*20, "close": [1.0]*20},
        "m15": {"time": [1], "open": [1.0], "high": [1.0], "low": [1.0],
                "close": [1.0]},
        "m1": {}, "h1": {}}


def test_evaluate_wait_pada_data_netral():
    r = S.evaluate("BTCUSD", DATA, S.s2_cfg({}), None)
    assert r["status"] == "WAIT"
    assert r["exec"] is None




def test_validate_execution_memblokir_semua():
    ok, why, sl, tp, keep = S.validate_execution(
        "BTCUSD", {}, DATA, 1.0, 1.1)
    assert ok is False and keep is False and sl == 0.0 and tp == 0.0


def test_tidak_ada_satu_pun_logika_filter_s3():
    for gone in ("adx_gate", "ml_gate", "ml_features",
                 "msf_gate", "detect_zones", "zone_quality",
                 "nearest_opposing", "structure_state", "h1_regime",
                 "m5_momentum", "m1_trigger", "ema_reversal_block",
                 "ema_cross_state", "fp_database", "fp_match",
                 "fp_match_cached", "candle_feats", "fp_vector",
                 "_zones_of", "_clamp100"):
        assert not hasattr(S, gone), f"{gone} masih ada!"








def test_state_dan_trailing_lama_tidak_ada():
    assert not hasattr(S, "Strategy2State")
    assert not hasattr(S, "ATRTrail")


def test_merge_bars_infra_tetap_jalan():
    older = {"time": [1, 2], "open": [1.0, 1.0], "high": [1.0, 1.0],
             "low": [1.0, 1.0], "close": [1.0, 1.0],
             "tick_volume": [10, 10]}
    newer = {"time": [3], "open": [1.0], "high": [1.0], "low": [1.0],
             "close": [1.0], "tick_volume": [10]}
    m = S.merge_bars(older, newer)
    assert list(m["time"]) == [1, 2, 3]
