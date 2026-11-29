"""Filter lama dihapus; stub selalu fail-closed, bukan jam pasar."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))
import market_guard as MG

def test_stub_selalu_block_walau_config_lama():
    for cfg in ({}, {"enabled": False}, {"enabled": True}):
        assert MG.entry_blocked("BTCUSD", cfg)[0] is True
    assert not hasattr(MG, "weekend_block")
    assert not hasattr(MG, "rollover_block")
