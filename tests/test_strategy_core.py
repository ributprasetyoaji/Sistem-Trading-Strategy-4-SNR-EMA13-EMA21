"""Regresi rekap dan simbol, tanpa aturan strategi lama."""
import os
import sys
import tempfile
import unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))
import cc_risk
from cc_config import CCConfig


class TestDailyZonaWIB(unittest.TestCase):
    # v3.68: user di Mataram (WIB, UTC+7) -> batas hari = tengah malam
    # WIB = jam 00:00 di HP/VPS user (dulu WIB 7.0 -> reset jam 01:00
    # waktu user, dianggap belum reset).
    def test_default_wib(self):
        self.assertEqual(CCConfig().get("day_tz_offset"), 7.0)

    def test_since_tengah_malam_wib(self):
        class B:
            def account(self):
                return {"balance": 10000.0, "equity": 10000.0,
                        "currency": "USD"}
        g = cc_risk.RiskGuard(CCConfig(), B(),
                              day_file=tempfile.mkstemp()[1])
        g.ensure_day()
        self.assertEqual(g.day_since() % 86400, 17 * 3600)



FOREX_PLAIN = {"EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "NZDUSD",
               "USDCAD", "USDCHF", "EURJPY", "GBPJPY"}


def test_cfg_pair_banyak():
    import cc_config
    c = cc_config.DEFAULTS
    assert len(c["symbols"]) >= 22
    # 13 pair baru wajib ada
    for s in ("AUDUSD", "NZDUSD", "USDCAD", "USDCHF", "EURJPY", "GBPJPY",
              "SOLUSD", "XRPUSD", "LTCUSD", "US30", "GER40", "US500",
              "XPTUSD"):
        assert s in c["symbols"], s
    # semua pair terdaftar harus bisa di-resolve: ada di alternates ATAU
    # forex mayor (nama polos)
    for s in c["symbols"]:
        assert s in c["symbol_alternates"] or s in FOREX_PLAIN, s
        if s in c["symbol_alternates"]:
            assert s in c["symbol_alternates"][s], s  # nama utk ikut di coba
            assert c["symbol_alternates"][s], s
    # v4.53: parameter pagar spread lama dihapus bersama strategi.
    assert "spread_overrides" not in c
