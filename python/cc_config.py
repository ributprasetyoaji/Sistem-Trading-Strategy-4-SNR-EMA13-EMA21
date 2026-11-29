"""Konfigurasi PYTHON COMMAND CENTER (multi-pair, Python kirim order langsung).

Semua nilai bisa dioverride lewat file JSON (cc_config.json) di root proyek.
Tidak mengubah config.py lama (engine BTC v2.20 tetap utuh).
"""
from __future__ import annotations

import json
import os

CC_VERSION = "4.71"

DEFAULTS = {
    # ---- HISTORY CLOUD (v3.88, permintaan user): backup/restore cache
    #      riwayat ke repo GitHub -> muat ulang/pindah VPS TANPA
    #      download ulang lama.  Token: env RBT_GH_TOKEN (diisi bat)
    #      atau file github_token.txt -- tidak disimpan di repo.
    "hist_cloud": {
        "enabled": False,  # S4: cloud off sampai dipilih secara eksplisit
        "repo": "ributprasetyoaji/Sistem-Trading-Strategy-4-SNR-EMA13-EMA21",
        "branch": "main",
        "dir": "data_hist",              # folder file .json.gz di repo
        "upload_min_new_bars": 1000,     # BASE: upload saat tumbuh ~10 hari M15
        "upload_min_hours": 24.0,        # BASE: maks 1x/hari/pair (repo ramping)
        "download_min_bars": 2000,       # lokal < ini -> restore cloud
        "delta_enabled": True,           # v4.30 (user): backup 2X SEHARI
        "delta_min_new_bars": 20,        #   hanya bar baru (ringan,
                                         #   ~2-4 KB gzip)
        "delta_min_hours": 12.0,         #   delta tiap 12 jam -> muat
                                         #   ulang tak perlu tarik 1
                                         #   tahun ulang dr broker
        "autosync_every_sec": 600.0,     #   cek backup tiap 10 mnt
        "timeout_sec": 30.0,             # v4.17: 20->30 (VPS lambat)
        "restore_retry_sec": 180.0,      # v4.17: retry restore tiap 3 mnt
        "token": "",
    },
    # ---- MARKET GUARD (v3.86, permintaan user -- berlaku S1/S2/S3) ----
    "market_guard": {                # SKIP entry 1 jam sebelum tutup akhir
                                      #   pekan + aktif lg otomatis saat
                                      #   buka; SKIP semua entry 30 mnt
                                      #   sebelum rollover harian
        "enabled": True,
        "weekend_skip_before_min": 60,
        "weekend_close_dow": 4,      # 4 = Jumat
        "weekend_close_utc": "21:00",    # tipikal NY-close; sesuaikan broker
        "weekend_open_dow": 6,       # 6 = Minggu
        "weekend_open_utc": "22:00",
        "rollover_skip_before_min": 30,
        "rollover_after_min": 5,
        "rollover_utc": "21:00",     # tipikal midnight server GMT+2/3
        "always_open_keywords": ["BTC", "ETH", "SOL", "XRP", "LTC",
                                 "DOGE", "ADA", "XLM", "BCH"],
    },
    # ---- DASHBOARD ----
    "auto_update_min": 120.0,      # AUTO-UPDATE: cek GitHub
                                      #   tiap N menit (0=off);
                                      #   ada versi baru -> engine
                                      #   restart OTOMATIS tanpa klik
    "dashboard_port": 8082,          # S4: port lokal terpisah dari strategi lain
    "dashboard_password": "",        # v3.19: SANDI login dashboard. ISI ini
                                      #   (mis. "KunciKuat123") kalau dashboard
                                      #   dibuka ke internet/HP; kosong = tanpa
                                      #   sandi (hanya aman di VPS lokal)
    # ---- KONEKSI / EKSEKUSI ----
    "mt5_terminal_path": "",          # kosong = auto-deteksi folder Program Files
    "mt5_login": 0,                   # opsional: nomor akun utk AUTO-LOGIN (0 = manual)
    "mt5_password": "",               # opsional: password akun (disimpan lokal di VPS Anda)
    "mt5_server": "",                 # opsional: nama server broker, mis "Exness-MT5Trial8"
    "broker_mode": "auto",           # v3.70 SUPPORT MT4 + MT5:
                                      #   auto = MT5 dulu -> MT4 (EA
                                      #   RBT_FX_Bridge) -> SIMULASI;
                                      #   "mt5"/"mt4" = paksa satu;
                                      #   "sim" = simulasi eksplisit
    "mt4_files_dir": "",             #   folder Common MT4 (kosong =
                                      #   auto APPDATA Common Files)
    "mt4_magic": 0,                  #   0 = ikut "magic" di bawah
    "mt4_timeout": 6.0,              #   batas tunggu jawaban EA (dtk)
    "magic": 777003,                  # magic number khusus Command Center (beda dari EA)
    "deviation_points": 50,           # slippage maksimum (points)
    # ---- DAFTAR PAIR (kosongkan list -> auto pakai ALTERNATE names) ----
    "symbols": ["XAUUSD", "XAGUSD", "EURUSD", "GBPUSD", "USDJPY",
                "AUDUSD", "NZDUSD", "USDCAD", "USDCHF", "EURJPY",
                "GBPJPY", "BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD",
                "LTCUSD", "NAS100", "US30", "GER40", "US500",
                "XPTUSD", "USOIL"],
    "symbols_force_include": ["BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD",
                              "LTCUSD", "XAUUSD", "XAGUSD"],
                                      # S4 (user): crypto + gold/silver
                                      #   PAKSA ADA walau cc_config.json
                                      #   di VPS menimpa "symbols"
    "symbol_alternates": {            # nama symbol beda-beda tiap broker;
        # akhiran "m" = akun Standard Exness (mis. USTECm, XAUUSDm)
        "XAUUSD": ["XAUUSD", "GOLD", "XAUUSDm", "GOLDm", "GOLD.a", "XAUUSD.a"],
        "XAGUSD": ["XAGUSD", "SILVER", "XAGUSDm", "XAGUSD.a"],
        "BTCUSD": ["BTCUSD", "BTCUSDM", "BTCUSDm", "BTCUSD.a", "Bitcoin", "BTCUSD.pro"],
        "ETHUSD": ["ETHUSD", "ETHUSDM", "ETHUSDm", "ETHUSD.a", "Ethereum"],
        "NAS100": ["NAS100", "USTEC", "USTECm", "NAS100m", "US100", "UT100", "NDX100"],
        "USOIL":  ["USOIL", "WTI", "USOILm", "XTIUSD", "USOIL.a", "USCRUDE"],
        "AUDUSD": ["AUDUSD", "AUDUSDm", "AUDUSD.a"],
        "NZDUSD": ["NZDUSD", "NZDUSDm", "NZDUSD.a"],
        "USDCAD": ["USDCAD", "USDCADm", "USDCAD.a"],
        "USDCHF": ["USDCHF", "USDCHFm", "USDCHF.a"],
        "EURJPY": ["EURJPY", "EURJPYm", "EURJPY.a"],
        "GBPJPY": ["GBPJPY", "GBPJPYm", "GBPJPY.a"],
        "SOLUSD": ["SOLUSD", "SOLUSDm", "SOLUSDT", "SOLUSD.a", "Solana"],
        "XRPUSD": ["XRPUSD", "XRPUSDm", "XRPUSDT", "XRPUSD.a", "Ripple"],
        "LTCUSD": ["LTCUSD", "LTCUSDm", "LTCUSDT", "LTCUSD.a", "Litecoin"],
        "US30":   ["US30", "US30m", "Dow", "DJI30", "USA30", "WallStreet",
                   "WS30"],
        "GER40":  ["GER40", "GER40m", "DE40", "DAX40", "GER30", "DAX",
                   "DE30"],
        "US500":  ["US500", "US500m", "SPX500", "SP500", "USA500"],
        "XPTUSD": ["XPTUSD", "XPTUSDm", "PLAT", "Platinum", "XPTUSD.a"],
    },
    # ---- KONVERSI DAN REKAP (bukan parameter entry) ----
    "commission_per_lot_usd": 4.0,    # komisi/lot USD -- FALLBACK bila deteksi UNKNOWN; deteksi model akun (SPREAD=0) yg menang
    "usd_rate_manual": 18000.0,       # v3.24: KUNCI 1 USD = Rp18.000 utk
                                      #   konversi komisi/MTRAIL/BASKET di
                                      #   akun IDR. Setel 0 = pakai kurs
                                      #   otomatis dari simbol broker.
    "day_stats_mode": "wib",   # rekap = riwayat aplikasi HP (WIB); "broker" = tengah malam server
    "daily_equity_based": True,       # hanya statistik; exit otomatis OFF
    "daily_soft_pct": 95.0,           # hanya statistik; exit otomatis OFF
    "s3": {},  # v4.53: parameter strategi dihapus; tunggu aturan baru
    "trade_enabled": True,            # kill-switch global (bisa juga dari dashboard)
    "day_tz_offset": 7.0,             # v3.69: KUNCI WIB (UTC+7), permintaan
                                      #   user: reset kartu & stop harian =
                                      #   tengah malam WIB (Jakarta) =
                                      #   pukul 01:00 waktu Mataram (WITA)
    "atr_period": 14,
    "bars_m15": 300,
    "bars_m5": 200,
    "bars_m1": 120,
    "scan_interval_sec": 5.0,
    "rates_refresh_sec": 15.0,         # S2: scan berat tiap 15 dtk (entry M5-close jangan telat 60 dtk)
    # ---- MODE DEMO (hanya jalan kalau MT5 tidak tersedia -> SIMULASI) ----
    "sim_start_balance": 10000.0,
    "sim_account_currency": "USD",
}


class CCConfig:
    """Dict-like config dengan override JSON + env CC_CONFIG."""

    def __init__(self, path: str = None):
        vals = dict(DEFAULTS)
        cands = [path, os.environ.get("CC_CONFIG"), "cc_config.json"]
        for p in cands:
            if p and os.path.exists(p):
                with open(p, "r", encoding="utf-8") as f:
                    vals.update(json.load(f))
                break
        self._vals = vals

    def __getattr__(self, k):
        try:
            return self._vals[k]
        except KeyError:
            raise AttributeError(k)

    def get(self, k, d=None):
        return self._vals.get(k, d)

    def as_dict(self) -> dict:
        return dict(self._vals)

    def keys(self):
        """Hardening: dict(cfg) & iterasi TIDAK crash lagi (bug v3.66
        S1: dict(CCConfig) -> TypeError not iterable -> entry skor
        kuat gagal di early lane)."""
        return list(self._vals.keys())

    def __getitem__(self, k):
        return self._vals[k]

    def __iter__(self):
        return iter(self._vals)

    def __len__(self):
        return len(self._vals)
