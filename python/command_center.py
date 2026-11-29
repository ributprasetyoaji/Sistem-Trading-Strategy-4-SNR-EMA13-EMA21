"""S4 v4.53: koneksi dan dashboard aktif; strategi trading kosong.

Tidak membuka order atau mengelola SL/TP/exit otomatis. SL/TP broker yang
sudah terpasang tidak diubah. Jangan mengandalkan TP virtual lama.
"""
from __future__ import annotations

import csv
import json
import os
import signal
import sys
import threading
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cc_config import CCConfig, CC_VERSION            # noqa: E402

S4_HISTORY_REPO = "ributprasetyoaji/Sistem-Trading-Strategy-4-SNR-EMA13-EMA21"


def _session_states(now=None):
    """Jam sesi indikatif UTC tetap; bukan kalender pasar/DST broker."""
    t = time.gmtime(time.time() if now is None else now)
    sess = {"SYDNEY": (21, 6), "TOKYO": (0, 9), "LONDON": (7, 16), "NEW YORK": (12, 21)}
    return {k: {"open": bool((a <= t.tm_hour < z) if a <= z else
                              (t.tm_hour >= a or t.tm_hour < z)),
                "hour": "%02d:00" % t.tm_hour} for k, (a, z) in sess.items()}


def _s4_cloud_allowed(hc):
    """Cloud S4 hanya boleh ke repo S4; config lama S3 ditolak."""
    return bool(hc.get("enabled", False)) and str(hc.get("repo") or "").lower() == S4_HISTORY_REPO.lower()


def _eff_comm_usd(broker, cfg, usd_rate):
    """v3.x: komisi efektif USD/lot dgn DETEKSI model akun.
    Broker MT5 mendukung -> hasil deteksi (SPREAD=0, KOMISI=aktual).
    Broker stub / MT4 / simulasi (tanpa method) -> fallback config.
    Defensif sengaja: harness backtest & SIM memakai broker fake."""
    f = getattr(broker, "eff_comm_usd_per_lot", None)
    if callable(f):
        try:
            return float(f(cfg, usd_rate))
        except Exception:
            pass
    return float((cfg or {}).get("commission_per_lot_usd", 0.0))

from cc_broker import (MT5Broker, SimulationBroker, MT4Broker,
                        MT5_AVAILABLE, create_broker)  # noqa: E402
from cc_risk import RiskGuard                         # noqa: E402
import cc_scanner                                     # noqa: E402
import cc_strategy3 as cc_strategy2                   # noqa: E402  (S3 TEMPLATE)
import market_guard                                   # noqa: E402
import github_hist                                    # noqa: E402
from cc_telegram_s4 import Telegram                  # noqa: E402


def _disk_free_mb(path="."):
    """Sisa ruang disk dlm MB (-1 = tak bisa dicek).  v3.85: entry butuh
    tulis state/sinyal -- disk penuh harus terdeteksi & dihindari."""
    try:
        import shutil
        return int(shutil.disk_usage(path).free / (1024 * 1024))
    except Exception:
        return -1


def _trim_csv(path, max_bytes=5 * 1024 * 1024, keep=2000):
    """Jaga file log CSV agar tak tumbuh tanpa batas (disk VPS aman)."""
    try:
        if os.path.exists(path) and os.path.getsize(path) > max_bytes:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                lines = f.readlines()
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8", newline="") as f:
                f.writelines(lines[-keep:])
            os.replace(tmp, path)
    except Exception:
        pass


def _merge_symbols(wants, force):
    """S4 (user): gabung daftar simbol dgn PAKSA-INCLUDED (crypto +
    gold/silver) -- walau cc_config.json di VPS menimpa "symbols"
    dgn daftar lama, pair penting ini TETAP discan.
    Urutan: daftar config dulu, tambahan dibelakang, tanpa duplikat."""
    out = list(wants or [])
    for s in (force or []):
        if s and s not in out:
            out.append(s)
    return out


def _no_data_row(want):
    """S4 (user): baris scanner utk pair yang BELUM ada data (nama
    broker tidak match / terminal belum siap) - WAJIB tetap tampil
    di dashboard (gold/silver tidak boleh 'hilang' dari panel)."""
    return {"symbol": want, "price": 0.0, "digits": 2, "spread": 0,
            "regime": "-", "regime_dir": "-", "side": "-",
            "signal": "-", "score": 0.0, "trend_pct": 0.0,
            "status": "NO-DATA", "sniper_why": "menunggu data pair ini",
            "block_why": "", "sl": 0.0, "tp": 0.0, "sl_points": 0,
            "sl_price": 0.0, "tp_price": 0.0,
            "components": {}, "components_buy": {}, "components_sell": {},
            "ohlc": []}


def _pair_sw_path():
    return os.path.join("data", "pair_switch.json")


def _load_pair_sw():
    """v4.34: switch ON/OFF per pair (persisten). DEFAULT = SEMUA OFF --
    pair hanya dianalisa/ditradingkan setelah user menyalakan switchnya."""
    try:
        with open(_pair_sw_path(), encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            return {str(k).upper(): True for k, v in d.items() if v}
    except Exception:
        pass
    return {}


def _pair_lot_path():
    return os.path.join("data", "pair_lot.json")


def _load_pair_lot():
    """v4.37: lot MANUAL per pair (persisten). {} / 0 = AUTO (kalkulasi
    risiko); nilai > 0 = lot tetap dari user untuk pair itu."""
    try:
        with open(_pair_lot_path(), encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            out = {}
            for k, v in d.items():
                try:
                    fv = float(v)
                except (TypeError, ValueError):
                    continue
                if fv > 0:
                    out[str(k).upper()] = fv
            return out
    except Exception:
        pass
    return {}


def _spark_from_bars(bars, n=60):
    """v4.41: candle utk chart dari bars mentah (format sama dgn
    spark_ohlc strategy: [(t,o,h,l,c),...]) -- chart TETAP HIDUP walau
    pair OFF / menunggu analisa (tampilan saja, bukan sinyal)."""
    try:
        t = [int(v) for v in (bars.get("time") or [])]
        o = [float(v) for v in (bars.get("open") or [])]
        h = [float(v) for v in (bars.get("high") or [])]
        l = [float(v) for v in (bars.get("low") or [])]
        c = [float(v) for v in (bars.get("close") or [])]
        k = min(len(t), len(o), len(h), len(l), len(c))
        if k < 2:
            return []
        return [(t[i], o[i], h[i], l[i], c[i])
                for i in range(max(0, k - int(n)), k)]
    except Exception:
        return []


def _min_lot(info):
    """v4.42 (user): lot TERKECIL pair = volume_min broker (fallback
    0.01).  Mode AUTO (tanpa lot manual) memakai ini."""
    try:
        vm = float((info or {}).get("volume_min", 0) or 0)
    except (TypeError, ValueError):
        vm = 0.0
    return vm if vm > 0 else 0.01


def _off_row(want, data=None):
    """v4.34 (user): baris scanner utk pair yang di-OFF-kan lewat switch
    kolom SW -- tidak dianalisa, tidak di-tradingkan, tetap tampil."""
    r = _no_data_row(want)
    r["status"] = "OFF"
    r["sniper_why"] = "switch OFF -- pair tidak dianalisa/ditradingkan"
    info = (data or {}).get("info") or {}
    try:
        r["price"] = float(info.get("bid") or 0.0)
        r["digits"] = int(info.get("digits", 2) or 2)
        r["spread"] = int(info.get("spread", 0) or 0)
    except Exception:
        pass
    # v4.41: chart tetap hidup utk pair OFF (candle live, tanpa sinyal)
    r["ohlc"] = _spark_from_bars((data or {}).get("m5") or {})
    return r


class CommandCenter:
    def __init__(self, cfg: CCConfig, log=print):
        self.cfg = cfg
        self.log = log
        self.running = True
        # v4.56: tombol utama sistem selalu mulai ON sesuai permintaan.
        # Ini bukan izin trading: strategi S4 masih kosong dan seluruh jalur
        # entry/exit tetap diblokir. OFF manual berlaku sampai restart.
        self.manual_halt = False
        self.loop_ms = 0
        self.started = time.time()

        self.broker = None
        self.resolved = {}        # want -> broker symbol
        self.risk = None
        self.scan = {}            # symbol -> hasil analyze
        self.log_lines = []       # [{ts,tag,msg}]
        self.status_lock = threading.Lock()
        self.telegram = Telegram()
        self._last_mt5_try = 0.0
        self._last_close_ts = 0.0
        self._rate_ts = 0.0
        self._rate_val = 0.0
        # ---- v4.19 ANTI-BENGONG (watchdog + prewarm) ----
        self._prewarm_need = set()   # pair riwayat tipis -> thread prewarm
        self._paged_try = {}         # anti-spam paging broker per pair
        self._scan_fail = {}         # hitung gagal ambil data per pair
        self.pair_sw = _load_pair_sw()   # v4.34: switch ON/OFF per pair
        # v4.43 (user): START = SEMUA OFF -- file state yang tersisa
        # (mis. BTCUSD nyala dari sesi lama) dibersihkan saat boot.
        # Selalu OFF saat start, termasuk bila config lama berisi override.
        if self.pair_sw:
            _sisa = sorted(self.pair_sw.keys())
            self.pair_sw.clear()
            try:
                os.makedirs("data", exist_ok=True)
                _tmp = _pair_sw_path() + ".tmp"
                with open(_tmp, "w", encoding="utf-8") as _f:
                    json.dump({}, _f)
                os.replace(_tmp, _pair_sw_path())
                self.log("INFO", "START BERSIH: SEMUA OFF -- state lama "
                         "dibersihkan (%s)" % ", ".join(_sisa))
            except Exception as _e:
                self.log("WARN", "start bersih gagal: %s" % _e)
        self.pair_lot = _load_pair_lot()  # v4.37: lot manual per pair
        _on = sorted(self.pair_sw.keys())
        self.log("INFO", "SWITCH PAIR: %d ON dari %d (default OFF)" %
                 (len(_on), len(getattr(self, "wants", []) or [])))
        if _on:   # v4.42: daftar eksplisit -- tak ada pair "misterius"
            self.log("INFO", "SWITCH ON: %s" % ", ".join(_on))
        self._scan_warn_ts = {}      # anti-spam WARN per pair (5 mnt)
        self._scan_allfail = 0       # scan gagal TOTAL berurutan
        self._scan_last_ok = 0.0     # scan terakhir yang berhasil
        self._reconnect_ts = 0.0     # anti-spam reconnect (2 mnt)
        self._stale_alert_ts = 0.0   # anti-spam TG bengong (10 mnt)
        self._tpmode_warned = False  # v4.20 guard tangga 1x per run
        self.candidates = {}   # want -> {'t','side','score'}: sinyal M15 yang
                               #   MASIH BERLAKU; M1 menahan sampai momen pas
        # ---- STRATEGY 2 (port EA v6.05): state pending HOLD + ATR trail ----
        # S4 (user): template KOSONG -> selalu dievaluasi (selalu WAIT)
        # sampai user mengisi logic entry baru di cc_strategy3.py.
        self.s2_on = True
        self.s2k = cc_strategy2.s2_cfg(self.cfg) if self.s2_on else {}
        self.s2state = cc_strategy2.Strategy2State(
            os.path.join("data", "s3_state.json"))
        # v3.81 RIWAYAT DALAM (blueprint s.3): cache bar lama per pair
        self._s3_hist = {}
        self._s3_hist_ts = {}
        self._s3_hist_try = {}
        self._s3_cloud_try = {}
        self.s2_started = time.time()
        self.emit_log("ENGINE", "STRATEGY 4 KOSONG: entry dan exit otomatis "
                      "NONAKTIF; periksa SL/TP posisi terbuka di broker")
        self._signal_csv_init()

    # ------------------------------------------------------------------ log --
    def _signal_csv_init(self):
        os.makedirs("data", exist_ok=True)
        p = "data/CC_SIGNAL.csv"
        if not os.path.exists(p):
            with open(p, "w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow(["ts", "symbol", "side", "score", "lot",
                                        "entry", "sl", "tp", "action", "why"])

    def _disk_warn(self, ctx="", force=False):
        """Peringatan disk SESEKALI (1x/10 mnt, bukan spam): Errno 28 =
        disk penuh -> entry bisa gagal.  v3.85."""
        now = time.time()
        if not force and now - getattr(self, "_disk_warn_ts", 0.0) < 600.0:
            return
        self._disk_warn_ts = now
        free = _disk_free_mb(".")
        self.emit_log("PROTECT", "DISK VPS KRITIS (sisa %s MB): bersihkan "
                      "ruang -- entry bisa GAGAL karena state tak bisa "
                      "ditulis!  %s" % (free if free >= 0 else "?", ctx))

    def emit_log(self, tag, msg):
        with self.status_lock:
            self.log_lines.append({"ts": time.strftime("%H:%M:%S"), "tag": tag,
                                   "msg": msg})
            if len(self.log_lines) > 220:
                self.log_lines = self.log_lines[-200:]
        self.telegram.log(tag, msg)
    def _adapt_log(self, m):
        """Adapter: modul lama memanggil log("[TAG] pesan") satu argumen."""
        try:
            if m.startswith("["):
                tag = m[1:m.index("]")]
                self.emit_log(tag, m[m.index("]") + 1:].strip())
                return
        except Exception:
            pass
        self.emit_log("INFO", str(m))

    def _write_signal(self, sym, side, score, lot, entry, sl, tp, action, why):
        try:   # v3.85: disk penuh -> CATATAN bolong, TRADING JALAN TERUS
            _trim_csv(os.path.join("data", "CC_SIGNAL.csv"),
                      max_bytes=5 * 1024 * 1024, keep=2000)
            with open("data/CC_SIGNAL.csv", "a", newline="",
                      encoding="utf-8") as f:
                csv.writer(f).writerow([time.strftime("%Y-%m-%d %H:%M:%S"),
                                        sym, side, round(score, 1), lot,
                                        entry, sl, tp, action, why])
        except OSError:
            self._disk_warn("CC_SIGNAL gagal ditulis")

    # -------------------------------------------------------------- connect --
    def connect(self):
        self.emit_log("INFO", "PYTHON COMMAND CENTER v%s mulai..." % CC_VERSION)
        _bmode = str(self.cfg.get("broker_mode", "auto") or "auto").lower()
        if _bmode not in ("mt4", "sim") and MT5_AVAILABLE:
            b = MT5Broker(self.cfg, log=self._adapt_log)
            if b.connect():
                self.broker = b
            else:
                self.emit_log("WARN", "MT5 ada tapi tidak bisa konek (terminal jalan? "
                                      "login?)")
        # v3.63/v3.70 SUPPORT MT4: auto = coba MT4 kalau MT5 tidak jalan
        if self.broker is None and _bmode in ("auto", "mt4"):
            b4 = MT4Broker(self.cfg, log=self._adapt_log)
            if b4.connect():
                self.broker = b4
                self.emit_log("BROKER", ">>> METATRADER 4 tersambung via "
                              "jembatan file (EA RBT_FX_Bridge) <<<")
            else:
                self.emit_log("WARN", "MT4 bridge tidak merespons (EA terpasang "
                              "di chart + AutoTrading ON? lihat MT4_SETUP.md)")
        if self.broker is None:
            self.broker = SimulationBroker(self.cfg, log=self._adapt_log)
            self.broker.connect()
        self.risk = RiskGuard(self.cfg, self.broker, log=self._adapt_log)
        self._last_close_ts = time.time()   # riwayat sebelum start tidak dihitung
        # S4 (user): SATU daftar simbol gabungan utk SEMUA pemakai
        # (resolver, scanner-panel dashboard, dsb) - force include
        # crypto + gold/silver selalu masuk walau cc_config.json VPS
        # menimpa "symbols" dgn daftar lama.
        self.wants = _merge_symbols(self.cfg.get("symbols", []),
                                    self.cfg.get("symbols_force_include"))
        self._resolve_symbols()
        _cr = ",".join(s for s in self.resolved
                       if s.startswith(("BTC", "ETH", "SOL", "XRP", "LTC"))) or "-"
        _mt = ",".join(s for s in self.resolved
                       if s.startswith(("XAU", "XAG", "XPT"))) or "-"
        self.emit_log("INFO", "PAIR AKTIF %d | crypto: %s | gold/silver: %s"
                      % (len(self.resolved), _cr, _mt))
        if self.broker.is_sim and self.cfg.get("sim_force_signals", True):
            if not self.s2_on:
                self.broker.seed_demo_positions()
                self.emit_log("INFO", "Posisi demo di-seed untuk tampilan simulasi")
            else:
                self.emit_log("INFO", "posisi demo TIDAK di-seed (slot pair "
                              "dipakai sinyal asli engine)")

    def _resolve_symbols(self):
        self.resolved = {}
        for want in self.wants:
            got = self.broker.resolve_symbol(want)
            if got:
                self.resolved[want] = got
                self.emit_log("INFO", "Symbol %s -> %s" % (want, got))
            else:
                self.emit_log("WARN", "Symbol %s tidak ditemukan di broker, dilewati" % want)

    def _try_upgrade_live(self):
        """Mode SIM + paket MT5 ada -> coba konek ulang tiap 30 dtk.
        Berguna saat user membuka/login MT5 setelah engine start."""
        if not MT5_AVAILABLE or not self.broker.is_sim:
            return
        if time.time() - self._last_mt5_try < 30:
            return
        if str(self.cfg.get("broker_mode", "auto") or "auto").lower() in ("mt4", "sim"):
            return  # MT4 dan simulasi eksplisit tidak boleh naik ke MT5
        self._last_mt5_try = time.time()
        b = MT5Broker(self.cfg, log=self._adapt_log)
        if b.connect():
            self.broker = b
            self.risk = RiskGuard(self.cfg, self.broker, log=self._adapt_log)
            self._resolve_symbols()
            self.emit_log("BROKER", ">>> UPGRADE: MT5 tersambung -> mode LIVE <<<")

    # ------------------------------------------------------------- scanning --
    def _cache_save(self, want, bars, ts):
        """v4.17: cache GZ (3.5x lebih kecil dr JSON, baca ~5x cepat);
        file .json lama otomatis diganti."""
        try:
            os.makedirs("data", exist_ok=True)
            import gzip as _gz
            cfgz = os.path.join("data", "s3_hist_%s_M15.json.gz" % want)
            tmp = cfgz + ".tmp"
            # level 1: tulis secepat JSON, baca jauh lebih cepat
            with _gz.open(tmp, "wt", compresslevel=1) as f:
                json.dump({"ts": ts, "bars": bars}, f,
                          separators=(",", ":"))
            os.replace(tmp, cfgz)
            cf = os.path.join("data", "s3_hist_%s_M15.json" % want)
            try:
                if os.path.exists(cf):
                    os.remove(cf)
            except Exception:
                pass
        except Exception:
            pass

    def _s3_deep(self, want, sym):
        """Riwayat M15 dalam utk fingerprint DB (v3.81).

        v4.19 ANTI-BENGONG: method ini TIDAK BOLEH menyentuh jaringan.
        Dulu restore GitHub + paging broker dijalankan DI SINI (tengah
        loop scan): GitHub/terminal lambat = SEMUA pair momentum 0%
        belasan menit = keluhan 'bengong'.  Kini scan hanya pakai cache
        (memori/disk) + ekor live; cache tipis -> ditandai utk thread
        prewarm (di belakang)."""
        try:
            hc = self.cfg.get("hist_cloud") or {}
            need_min = int(hc.get("download_min_bars", 2000) or 0)
            cur = self._s3_hist.get(want)
            if cur is None:
                cf = os.path.join("data", "s3_hist_%s_M15.json" % want)
                cfgz = os.path.join("data", "s3_hist_%s_M15.json.gz"
                                    % want)
                if os.path.exists(cfgz) or os.path.exists(cf):
                    try:
                        if os.path.exists(cfgz):
                            import gzip as _gz
                            with _gz.open(cfgz, "rt") as f:
                                d = json.load(f)
                        else:
                            with open(cf) as f:
                                d = json.load(f)
                        b = d.get("bars") if isinstance(d, dict) else None
                        if b and len(b.get("close") or []) >= need_min:
                            cur = b
                            self._s3_hist[want] = cur
                            self._s3_hist_ts[want] = float(d.get("ts")
                                                           or 0.0)
                    except Exception:
                        pass
            if cur is None or len(cur.get("close") or []) < need_min:
                # cache tipis/absen -> JANGAN download di jalur scan;
                # thread prewarm yang mengisi (cloud -> paging broker)
                self._prewarm_need.add(want)
                return None
            live = self.broker.copy_rates(sym, "M15", 300)
            if not live:
                return cur
            base = cc_strategy2.merge_bars(cur, live)
            self._s3_hist[want] = base
            return base
        except Exception:
            return self._s3_hist.get(want)

    # ---------------------------------------------- prewarm riwayat ----
    def _prewarm_loop(self):
        """v4.19 ANTI-BENGONG: SEMUA download riwayat (restore cloud
        GitHub + paging broker) pindah ke thread belakang ini.  Loop scan
        TIDAK PERNAH menunggu jaringan -> momentum tidak bisa 0% gegara
        restore lambat (akar 'muat ulang lama' & 'bengong 0%')."""
        while self.running:
            try:
                # v4.23: 4 pair/tick @2 dtk -> 22 pair cloud selesai
                # ~11 dtk; pair siap BISA ENTRY tanpa nunggu yang lain
                for want in sorted(self._prewarm_need)[:4]:
                    self._prewarm_one(want)
                time.sleep(2.0)
            except Exception:
                time.sleep(2.0)

    def _prewarm_one(self, want):
        sym = self.resolved.get(want, want)
        hc = self.cfg.get("hist_cloud") or {}
        now = time.time()
        need_min = int(hc.get("download_min_bars", 2000) or 0)
        have = self._s3_hist.get(want)
        if have is not None and len(have.get("close") or []) >= need_min:
            self._prewarm_need.discard(want)
            return
        # ---- sumber 1: RESTORE CLOUD (GitHub) -- TTL anti-spam ----
        if _s4_cloud_allowed(hc) and now - self._s3_cloud_try.get(want, 0.0) >= \
                float(hc.get("restore_retry_sec", 180.0)):
            self._s3_cloud_try[want] = now
            _t0 = time.time()
            try:
                tok = github_hist.resolve_token(hc)
                if tok and _s4_cloud_allowed(hc):
                    repo = hc.get("repo",
                                  github_hist.DEFAULTS["repo"])
                    branch = hc.get("branch", "main")
                    raw = github_hist.download_gz(
                        repo, github_hist.cloud_path(want, hc),
                        branch, tok)
                    rst = github_hist.unpack_bars(raw) if raw else None
                    ndl = 0
                    if rst:
                        for dp in github_hist.list_deltas(repo, want,
                                                          hc, tok):
                            try:
                                db = github_hist.unpack_bars(
                                    github_hist.download_gz(
                                        repo, dp, branch, tok))
                                if db:
                                    rst = cc_strategy2.merge_bars(rst,
                                                                  db)
                                    ndl += 1
                            except Exception:
                                pass
                    if rst:
                        live = self.broker.copy_rates(sym, "M15", 300)
                        base_r = cc_strategy2.merge_bars(rst, live) \
                            if live else rst
                        if len(base_r.get("close") or []) > \
                                len((live or {}).get("close") or []):
                            self._s3_hist[want] = base_r
                            self._s3_hist_ts[want] = now
                            self._prewarm_need.discard(want)
                            self._cache_save(want, base_r, now)
                            self.emit_log(
                                "HIST", "%s: RESTORE dari cloud %d bar "
                                "(+%d delta, +ekor live) dalam %.1fs "
                                "-- tanpa download ulang"
                                % (want, len(rst.get("close") or []),
                                   ndl, time.time() - _t0))
                            return
                    else:
                        self.emit_log(
                            "HIST", "%s: restore cloud TIDAK ada/valid "
                            "(base kosong/rusak?) -- coba %d dtk lagi"
                            % (want, int(hc.get("restore_retry_sec",
                                                180.0))))
                else:
                    self.emit_log(
                        "HIST", "%s: restore cloud DILEWATI (%s) -- "
                        "coba %d dtk lagi"
                        % (want, "token GitHub tidak ada" if not tok
                           else "fitur hist_cloud off",
                           int(hc.get("restore_retry_sec", 180.0))))
            except Exception as e:
                self.emit_log("WARN", "%s: restore cloud ERROR: %s -- "
                              "coba %d dtk lagi"
                              % (want, str(e)[:90],
                                 int(hc.get("restore_retry_sec",
                                            180.0))))
        # ---- sumber 2: PAGING BROKER (di belakang; dulu di jalur scan
        # = sumber 'muat ulang belasan menit') ----
        if now - self._paged_try.get(want, 0.0) >= 600.0:
            self._paged_try[want] = now
            try:
                base = cc_strategy2.hist_paged(self.broker, sym, "M15",
                                               target=35040,
                                               budget_sec=10.0)
                if base and len(base.get("close") or []) >= need_min:
                    live = self.broker.copy_rates(sym, "M15", 300)
                    base_r = cc_strategy2.merge_bars(base, live) \
                        if live else base
                    self._s3_hist[want] = base_r
                    self._s3_hist_ts[want] = now
                    self._prewarm_need.discard(want)
                    if _disk_free_mb(".") >= 250:
                        self._cache_save(want, base_r, now)
                    self.emit_log("HIST", "%s: riwayat M15 %d bar "
                                  "(%.1f tahun) via broker (prewarm)"
                                  % (want, len(base_r["close"]),
                                     cc_strategy2.hist_years(
                                         len(base_r["close"]))))
                    if hc.get("enabled", True):
                        self._cloud_maybe_upload(want, base_r, hc, now)
            except Exception as e:
                self.emit_log("WARN", "%s: paging riwayat gagal: %s"
                              % (want, str(e)[:90]))

    def _broker_reconnect(self, why):
        """v4.19: sesi MT5 mati (terminal restart/update/crash) ->
        sambung ulang TANPA restart engine; max 1x/2 menit."""
        now = time.time()
        if now - self._reconnect_ts < 120.0:
            return
        self._reconnect_ts = now
        rc = getattr(self.broker, "reconnect", None)
        if rc is None or getattr(self.broker, "is_sim", False):
            return
        self.emit_log("WARN", "RECONNECT broker: %s" % why)
        try:
            ok = bool(rc())
        except Exception as e:
            ok = False
            self.emit_log("WARN", "reconnect error: %s" % str(e)[:90])
        self.emit_log("BROKER", "reconnect %s" %
                      ("SUKSES" if ok else
                       "GAGAL (terminal MT5 jalan?)"))
    def _cloud_autosync_tick(self, now):
        """v4.30 (permintaan user): PASTIKAN data di-backup 2X SEHARI ke
        GitHub -- cek berkala (default tiap 10 mnt, di thread) semua
        pair: delta terakhir >= delta_min_hours (12 jam) & ada bar baru
        -> upload delta ringan.  TIDAK tergantung reload/start: engine
        hidup terus punsa backup tetap jalan."""
        hc = self.cfg.get("hist_cloud") or {}
        if not _s4_cloud_allowed(hc):
            return
        every = float(hc.get("autosync_every_sec", 600.0) or 0.0)
        if every <= 0:
            return
        if not github_hist.resolve_token(hc):
            return
        if now - float(getattr(self, "_cloud_sync_ts", 0.0) or 0.0) \
                < every:
            return
        self._cloud_sync_ts = now
        if getattr(self, "_cloud_sync_busy", False):
            return
        self._cloud_sync_busy = True

        def _work():
            try:
                stf = os.path.join("data", "s3_hist_cloud.json")
                try:
                    st = json.load(open(stf))
                except Exception:
                    st = {}
                dmh = float(hc.get("delta_min_hours", 12.0) or 0.0)
                for want in list(self.resolved.keys()):
                    bars = self._s3_hist.get(want)
                    if not bars or not (bars.get("close")):
                        continue
                    rec = st.get(want) or {}
                    dts = float(rec.get("delta_ts") or 0.0)
                    if dts and (now - dts) < dmh * 3600.0:
                        continue          # belum jatuh tempo 12 jam
                    try:
                        self._cloud_maybe_upload(want, bars, hc, now)
                    except Exception:
                        pass
            except Exception:
                pass
            finally:
                self._cloud_sync_busy = False
        threading.Thread(target=_work, daemon=True).start()

    def _cloud_maybe_upload(self, want, bars, hc, now):
        """v3.90: backup cloud 2 tingkat di THREAD (tak menahan loop):
        - DELTA harian RINGAN: hanya bar sejak backup terakhir
          (1 hari M15 ~ 96 bar ~ 2-4 KB) -> cloud selalu segar.
        - BASE penuh: jarang (tumbuh >= upload_min_new_bars & >=
          upload_min_hours) -> lalu delta lama dibersihkan."""
        try:
            tok = github_hist.resolve_token(hc)
            if not tok or not _s4_cloud_allowed(hc):
                return
            stf = os.path.join("data", "s3_hist_cloud.json")
            try:
                st = json.load(open(stf)) if os.path.exists(stf) else {}
            except Exception:
                st = {}
            rec = dict(st.get(want) or {})
            nb = len(bars.get("close") or [])
            repo = hc.get("repo", github_hist.DEFAULTS["repo"])
            branch = hc.get("branch", "main")
            cloud_time = float(rec.get("cloud_time") or 0)
            minh = float(hc.get("upload_min_hours", 24.0) or 0)

            base = (not cloud_time) or \
                github_hist.should_upload(nb, rec, hc, now)[0]
            if base:
                payload = bars
                path = github_hist.cloud_path(want, hc)
                date_s = time.strftime("%Y%m%d", time.gmtime(now))
                cmsg = "RBT S3 history %s (%d bar)" % (want, nb)
            else:
                if not hc.get("delta_enabled", True):
                    return
                nd = len(github_hist.slice_after(bars, cloud_time)
                         .get("close") or [])
                dmh = float(hc.get("delta_min_hours", minh) or 0.0)
                if nd < int(hc.get("delta_min_new_bars", 20) or 0) or \
                        (dmh > 0 and now - float(
                            rec.get("delta_ts") or 0) < dmh * 3600.0):
                    return
                payload = github_hist.slice_after(bars, cloud_time)
                date_s = time.strftime("%Y%m%d", time.gmtime(now))
                path = github_hist.delta_path(want, hc, date_s)
                cmsg = "RBT S3 delta %s %s (+%d bar)" % (want, date_s, nd)
            data = github_hist.pack_bars(payload)
            if len(data) > 40 * 1024 * 1024:
                return                      # pengaman ukuran
            npl = len(payload.get("close") or [])
            lt = github_hist.last_time(payload)

            def _up():
                try:
                    ok2 = github_hist.upload_bytes(repo, path, branch,
                                                   tok, data, cmsg)
                    if ok2:
                        if base:
                            st[want] = {"bars": nb, "ts": now,
                                        "cloud_time": lt, "delta_ts": now}
                        else:
                            r2 = dict(st.get(want) or {})
                            r2["cloud_time"] = max(
                                float(r2.get("cloud_time") or 0), lt)
                            r2["delta_ts"] = now
                            st[want] = r2
                        try:
                            tmp = stf + ".tmp"
                            with open(tmp, "w") as f:
                                json.dump(st, f)
                            os.replace(tmp, stf)
                        except Exception:
                            pass
                        if base:
                            self.emit_log("HIST", "%s: backup cloud OK "
                                          "(BASE %d bar, %.1f KB gzip)"
                                          % (want, npl,
                                             len(data) / 1024.0))
                            # delta lama sudah tercakup base -> bersihkan
                            for dp in github_hist.list_deltas(
                                    repo, want, hc, tok):
                                try:
                                    github_hist.delete_file(repo, dp,
                                                            branch, tok)
                                except Exception:
                                    pass
                        else:
                            self.emit_log("HIST", "%s: delta cloud OK "
                                          "(+%d bar, %.1f KB gzip)"
                                          % (want, npl,
                                             len(data) / 1024.0))
                except Exception:
                    pass
            import threading
            threading.Thread(target=_up, daemon=True).start()
        except Exception:
            pass

    def _fetch_data(self, want, sym):
        b = self.broker
        m15 = b.copy_rates(sym, "M15", self.cfg.get("bars_m15", 300))
        if not m15 or len(m15["close"]) < 60:
            return None
        m5 = b.copy_rates(sym, "M5", self.cfg.get("bars_m5", 200))
        m1 = b.copy_rates(sym, "M1", self.cfg.get("bars_m1", 120))
        info = b.symbol_info(sym)
        delta = b.tick_delta(sym, 300)
        out = {"m15": m15, "m5": m5, "m1": m1, "delta": delta,
               "info": info, "point": info.get("point") if info else None}
        if self.s2_on:
            # WPR 6 TF (H4,H1,M30,M15,M5,M1) + ADX/ATR M5 -- cc_strategy2
            out["m30"] = b.copy_rates(sym, "M30", 100)
            out["h1"] = b.copy_rates(sym, "H1", 200)  # EMA120 HL2 + warmup
            out["h4"] = b.copy_rates(sym, "H4", 60)
            # v3.81 RIWAYAT DALAM: ganti m15 dgn cache deep (fingerprint
            # DB memakai window besar; pipeline live tetap pakai ekor)
            hist = self._s3_deep(want, sym)
            if hist and len(hist.get("close") or []) >= len(
                    m15.get("close") or []):
                out["m15"] = hist
        return out

    def pair_on(self, want):
        return bool(self.pair_sw.get(str(want or "").upper(), False))

    def set_pair_switch(self, want, on):
        """v4.34 (user): switch per pair -- ON = dianalisa & ditradingkan;
        OFF (default) = skip total. Persist di data/pair_switch.json."""
        want = str(want or "").upper()
        if on:
            self.pair_sw[want] = True
        else:
            self.pair_sw.pop(want, None)
        # v4.41: minta loop scan jalan SEKARANG -- pair ON langsung
        # dianalisa (dulu nunggu tick berikut -- chart kesan "off")
        self._scan_kick = True
        try:
            os.makedirs("data", exist_ok=True)
            _tmp = _pair_sw_path() + ".tmp"
            with open(_tmp, "w", encoding="utf-8") as _f:
                json.dump({k: True for k in self.pair_sw}, _f)
            os.replace(_tmp, _pair_sw_path())
            self.emit_log("INFO", "SWITCH %s -> %s"
                          % (want, "ON" if on else "OFF"))
        except Exception as e:
            self.emit_log("WARN", "pair_switch save gagal: %s" % e)

    def pairs_reset_all_off(self):
        """v4.42 (user): matikan SEMUA switch -- kembali default OFF."""
        n = len(self.pair_sw)
        self.pair_sw.clear()
        try:
            os.makedirs("data", exist_ok=True)
            _tmp = _pair_sw_path() + ".tmp"
            with open(_tmp, "w", encoding="utf-8") as _f:
                json.dump({}, _f)
            os.replace(_tmp, _pair_sw_path())
        except Exception as e:
            self.emit_log("WARN", "pairs_reset save gagal: %s" % e)
        self.emit_log("INFO", "SEMUA SWITCH DIMATIKAN (%d pair)" % n)
        return n

    def pair_lot_of(self, want):
        """v4.37: lot manual utk pair ini -- 0/None = AUTO."""
        try:
            v = float(self.pair_lot.get(str(want or "").upper(), 0) or 0)
        except (TypeError, ValueError):
            return 0.0
        return v if v > 0 else 0.0

    def set_pair_lot(self, want, lot):
        """v4.37 (user): isi lot manual per pair. lot<=0 = AUTO lagi.
        Persist di data/pair_lot.json (dilindungi robocopy /XF)."""
        want = str(want or "").upper()
        try:
            lot = float(lot)
        except (TypeError, ValueError):
            lot = 0.0
        if lot > 0:
            lot = max(0.01, min(lot, 500.0))
            self.pair_lot[want] = lot
        else:
            lot = 0.0
            self.pair_lot.pop(want, None)
        try:
            os.makedirs("data", exist_ok=True)
            _tmp = _pair_lot_path() + ".tmp"
            with open(_tmp, "w", encoding="utf-8") as _f:
                json.dump(self.pair_lot, _f)
            os.replace(_tmp, _pair_lot_path())
            self.emit_log("INFO", "LOT %s = %s"
                          % (want, ("%.2f MANUAL" % lot) if lot else "AUTO"))
        except Exception as e:
            self.emit_log("WARN", "pair_lot save gagal: %s" % e)
        return lot

    def scan_all(self):
        n_ok = 0
        for want, sym in list(self.resolved.items()):
            try:
                data = self._fetch_data(want, sym)
                if not data and (getattr(self, "pair_sw", {}) or {})\
                        .get(want, False):
                    # v4.41: pair ON -- 1x retry cepat (MT5 kadang
                    # gagal sesaat; dulu langsung dianggap no-data ->
                    # chart kosong & user toggle berulang)
                    data = self._fetch_data(want, sym)
                if not data:
                    # v4.19: JANGAN SENYAP -- data None = terminal MT5
                    # putus/simbol hilang; inilah 'momentum 0% semua
                    # pair' TANPA jejak log.  Catat max 1x/5 mnt/pair.
                    self._scan_fail[want] = \
                        self._scan_fail.get(want, 0) + 1
                    if time.time() - self._scan_warn_ts.get(want,
                                                            0.0) > 300.0:
                        self._scan_warn_ts[want] = time.time()
                        self.emit_log(
                            "WARN", "%s: data pasar tidak tersedia "
                            "(terminal MT5 putus?) x%d"
                            % (want, self._scan_fail[want]))
                    continue
                self._scan_fail.pop(want, None)
                n_ok += 1
                if not self.pair_sw.get(want, False):
                    # v4.34 (user): switch OFF -> TIDAK dianalisa &
                    # TIDAK diberi sinyal; tetap tampil dgn status OFF
                    self.scan[want] = _off_row(want, data)
                    self.candidates.pop(want, None)
                    continue
                if self.s2_on:
                    # STRATEGY 2: momentum M1 -> MTF WPR 6TF -> presisi ->
                    # HOLD tunggu close M5 (cc_strategy2.evaluate)
                    res = cc_strategy2.evaluate(want, data, self.s2k,
                                                self.s2state)
                    res["info"] = data["info"]
                    res["ohlc"] = res.pop("spark_ohlc", [])
                    res.setdefault("regime", "MOMENTUM")
                    res.setdefault("regime_dir", "")
                    self.scan[want] = res
                    if res.get("exec"):
                        # M5 konfirmasi sudah close -> kandidat eksekusi
                        self.candidates[want] = {
                            "t": time.time(), "born": time.time(),
                            "side": res["exec"]["sig"],
                            "score": float(res.get("score", 0)),
                            "s2_exec": True}
                    else:
                        self.candidates.pop(want, None)
                    continue
                res = cc_scanner.analyze(want, data, self.cfg)
                if res:
                    res["info"] = data["info"]
                    res["ohlc"] = res.pop("spark_ohlc", [])
                    self.scan[want] = res
            except Exception as e:
                self.emit_log("WARN", "scan %s error: %s" % (want, e))
        # v4.19 WATCHDOG SCAN: SEMUA pair tanpa data = sesi MT5 bermasalah
        # -> reconnect otomatis (dulu: diam terus sampai user restart BAT)
        if self.resolved and n_ok == 0:
            self._scan_allfail += 1
            self.emit_log("WARN", "SCAN GAGAL TOTAL x%d (%d pair tanpa "
                          "data) -- cek terminal MT5"
                          % (self._scan_allfail, len(self.resolved)))
            if self._scan_allfail >= 3:
                self._scan_allfail = 0
                self._broker_reconnect("3x scan gagal total")
        elif n_ok:
            self._scan_allfail = 0
            self._scan_last_ok = time.time()

    # ------------------------------------------------------------ eksekusi ---
    def account_usd_rate(self):
        cur = self.broker.account().get("currency", "USD")
        # v3.24: kurs manual (default 18.000 utk akun IDR user). Setel 0 di
        # cc_config.json utk kembali ke kurs otomatis dari simbol broker.
        man = float(self.cfg.get("usd_rate_manual", 0.0) or 0.0)
        if man > 0 and cur != "USD":
            return cur, man
        rate = self.broker.usd_to_account_rate(cur)
        if rate == 0 and cur != "USD":
            self.emit_log("WARN", "Kurs USD->%s tidak ketemu; pakai kurs "
                          "manual %s" % (cur,
                          self.cfg.get("usd_rate_manual", 0.0)))
            man2 = float(self.cfg.get("usd_rate_manual", 0.0) or 0.0)
            if man2 > 0:
                return cur, man2
        return cur, rate

    def try_execute(self, res, positions):
        """Fail-closed: tidak ada pengiriman order hingga strategi baru siap."""
        if isinstance(res, dict):
            res["status"] = "BLOCKED"
            res["block_why"] = "S4 strategi kosong: entry nonaktif"
            getattr(self, "candidates", {}).pop(res.get("symbol"), None)
        return None

    def _try_execute_s2(self, res, positions):
        """Jalur lama juga ditutup, termasuk pemanggilan langsung."""
        return CommandCenter.try_execute(self, res, positions)

    def _market_guard_block(self, want, res):
        """v3.86 MARKET GUARD (permintaan user, KETIGA strategy): SKIP
        entry 1 jam sebelum PENUTUPAN akhir pekan (auto AKTIF LAGI saat
        pembukaan) + SKIP semua entry 30 mnt sebelum daily ROLLOVER/
        market break (cegah entry nyangkut).  Pair 24/7 (kripto) bebas
        guard akhir pekan.  Reason: SKIP_SESSION / SKIP_ROLLOVER."""
        try:
            blk, _code, why = market_guard.entry_blocked(
                want, self.cfg.get("market_guard") or {})
        except Exception:
            res["status"] = "BLOCKED"
            res["block_why"] = "MARKET GUARD TIDAK TERSEDIA"
            self.emit_log("PROTECT", "%s market guard tidak tersedia" % want)
            return True
        if blk:
            res["status"] = "BLOCKED"
            res["block_why"] = why
            self.emit_log("PROTECT", "%s %s" % (want, why))
        return blk

    def _want_of(self, sym):
        """Peta symbol broker (mis. XAUUSDm) -> nama want (XAUUSD).

        State S2 (trail/cooldown) disimpan per nama want; posisi broker
        memakai nama symbol broker. Tanpa peta ini trailing S2 tidak jalan
        di broker bersuffix (bug audit)."""
        for w, s in (self.resolved or {}).items():
            if s == sym:
                return w
        return sym

    def _s2_manage_exits(self):
        """Exit lama dinonaktifkan. Tidak mengubah posisi atau SL/TP broker."""
        return None

    def _watchdog_check(self):
        """v4.19 ANTI-BENGONG: heartbeat ditulis loop utama tiap siklus;
        method ini dipanggil dari THREAD DASHBOARD (tetap hidup walau
        loop utama gantung) -> banner merah + alert TG anti-spam 10 mnt.
        Inilah pengganti 'seolah aktif padahal bengong'."""
        now = time.time()
        started = float(getattr(self, "started", 0.0) or 0.0)
        hb_age = max(0.0, now - started) if started > 0 else -1.0
        try:
            with open(os.path.join("data", "cc_heartbeat.json")) as _f:
                heartbeat = float(json.load(_f).get("ts") or 0.0)
            # Heartbeat dari proses sebelumnya tidak membuktikan proses baru
            # macet, tetapi umur sejak startup tetap dihitung sebagai batas.
            if heartbeat > 0 and (not started or heartbeat >= started):
                hb_age = max(0.0, now - heartbeat)
        except (OSError, ValueError, TypeError):
            pass
        stale = hb_age > 45.0
        if hb_age > 600.0 and \
                time.time() - self._stale_alert_ts > 600.0:
            self._stale_alert_ts = time.time()
            self.emit_log("WARN", "ENGINE BENGONG: loop utama tidak "
                          "aktif %.0f menit (heartbeat beku) -- cek "
                          "terminal MT5/VPS" % (hb_age / 60.0))
        return hb_age, stale

    def get_status(self) -> dict:
        with self.status_lock:
            log_lines = list(self.log_lines[-40:])
        hb_age, hb_stale = self._watchdog_check()
        b = self.broker
        acc = b.account() if b else {}
        pos = b.positions() if b else []
        balance = float(acc.get("balance", 0.0))
        equity = float(acc.get("equity", balance))
        ccy = (acc.get("currency") or "USD").upper()
        try:
            self.risk.ensure_day()   # v3.58/3.66: reset harian WIB selalu
        except Exception:            #   segar SEBELUM kartu dihitung
            pass
        since0 = self.risk.day_since() if self.risk else 0
        # statistik posisi TERTUTUP hari ini (riwayat deal nyata / simulasi)
        closed = {"realized": 0.0, "wins": 0, "losses": 0, "lots": 0.0,
                  "commission": 0.0}
        usd_rate = 0.0
        rekap_since = 0
        if b is not None:
            # v3.57: jendela rekap mengikuti APLIKASI HP user = tengah
            # malam WIB (day_stats_mode "wib", default). "broker" = hari
            # server broker (opsional di cc_config).
            if str(self.cfg.get("day_stats_mode", "wib")).lower() == \
                    "broker" and b is not None:
                try:
                    since_stats = b.broker_day_since()
                except Exception:
                    since_stats = None
                since_stats = since_stats or since0
            else:
                since_stats = since0
            try:
                closed = b.closed_stats(since_stats)
            except Exception:
                pass
            rekap_since = int(since_stats or 0)
            try:
                usd_rate = float(b.usd_to_account_rate(ccy) or 0.0)
            except Exception:
                usd_rate = 0.0
        floating = equity - balance
        # v3.51 komisi: pakai komisi ASLI broker dari riwayat deal closed
        # (account ccy). Fallback estimasi lots x tarif x kurs bila broker
        # tidak menyediakan (mis. simulasi).
        real_comm = closed.get("commission")
        if real_comm is not None:
            # v3.98 FIX PENCATATAN: data ASLI broker menang
            # TERMASUK nilainya 0 (akun 0-komisi/spread) -- dulu 0
            # dianggap "tak ada" -> tercatat estimasi $4/lot (phantom)
            commission = round(float(real_comm), 2)
        else:
            commission = round(float(closed.get("lots", 0.0))
                               * _eff_comm_usd(self.broker, self.cfg,
                                               usd_rate)
                               * usd_rate, 2) if usd_rate else 0.0
        # v3.37: realized SUDAH memakai komisi ASLI broker (dalam mata uang
        # akun) -> TIDAK dikurangi estimasi lagi (dulu dobel -> salah catat)
        realized_ccy = round(float(closed.get("realized", 0.0)), 2)
        # v3.53: PROFIT & LOSS TERCATAT = bruto per order close
        gw = round(float(closed.get("gross_win", 0.0) or 0.0), 2)
        gl = round(float(closed.get("gross_loss", 0.0) or 0.0), 2)
        # v3.58: operasi balance asli (deposit/WD) dari riwayat deal
        bal_ops = round(float(closed.get("bal_ops", 0.0) or 0.0), 2)
        # v3.55: deteksi otomatis akun KOMISI vs SPREAD
        _cmm = ("KOMISI" if abs(commission) > 0.004
                else ("SPREAD" if float(closed.get("lots", 0.0) or 0.0) > 0
                      else "-"))
        # v3.51: daily_status dgn realized+balance -> kartu harian basis
        # CLOSED-ONLY (loss/dd dari order close), guard tetap sesuai mode.
        daily = self.risk.daily_status(equity, realized=realized_ccy,
                                       balance=balance) \
            if self.risk else {}
        # v3.58: day_start KARTU = self-correcting, bebas drift/restart:
        # balance sekarang - P/L hari ini - deposit/WD hari ini
        day_start_live = (round(balance - realized_ccy - bal_ops, 2)
                          if balance > 0 else
                          float(daily.get("day_start") or 0.0))
        # heartbeat berkala, alert market news -- semua anti-blokir.
        scanner = []
        for want in self.wants:            # S4: pakai daftar gabungan
                                           #   (XAUUSD/XAGUSD/crypto selalu ada)

            res = self.scan.get(want)
            if not res:
                # TIDAK di-skip: pair wajib TAMPIL walau belum ada data
                scanner.append(_no_data_row(want))
                continue
            if res.get("status") == "OFF":
                # v4.35: baris OFF sudah bentuk tampilan lengkap --
                # JANGAN masuk cabang normal (akses kunci langsung -> crash)
                scanner.append(dict(res))
                continue
            info = res.get("info") or {}
            has_pos = any(p["symbol"] == self.resolved.get(want, want) for p in pos)
            if res.get("strategy") == "S2":
                # ---- tampilan STRATEGY 2 (bentuk sama, logika sinyal S2) --
                st2 = res.get("status", "WAIT")
                if has_pos:
                    status = "TRADING"
                elif st2 == "HOLD":
                    status = "HOLD"
                elif st2 in ("BLOCKED", "EXPIRED"):
                    status = "BLOCKED"
                else:
                    status = "WAIT"
                mtf_fin = float((res.get("mtf") or {}).get("final", 0.0))
                comps = {kk: round((float(res.get("components_buy", {}).get(kk, 0.0))
                                    + float(res.get("components_sell", {}).get(kk, 0.0))) / 2.0, 1)
                         for kk in ("structure", "liquidity", "trend", "momentum",
                                    "volume", "orderflow")}
                scanner.append({
                    "symbol": want, "price": res["price"],
                    "digits": info.get("digits", 2),
                    "spread": info.get("spread_points", 0),
                    "regime": "MOMENTUM",
                    "signal": res.get("side") or "-",
                    "score": mtf_fin,
                    "trend_pct": mtf_fin,
                    "status": status,
                    "sniper_why": res.get("why", ""),
                    "block_why": res.get("block_why", ""),
                    "sl": res.get("sl_price", 0.0), "tp": 0.0,
                    "sl_points": int(res.get("sl_points", 0)),
                    "components": comps,
                    "components_buy": res.get("components_buy", {}),
                    "components_sell": res.get("components_sell", {}),
                    "ohlc": res.get("ohlc", [])[-60:],
                })
                continue
            if has_pos:
                status = "TRADING"
            elif res.get("status") == "SNIPER_WAIT":
                status = "SNIPER_WAIT"
            elif res.get("status") == "BLOCKED":
                status = "BLOCKED"
            elif res["score"] >= self.cfg.get("min_score", 70):
                status = "READY"
            else:
                status = "WAIT"
            scanner.append({
                "symbol": want, "price": res["price"],
                "digits": info.get("digits", 2),
                "spread": info.get("spread_points", 0),
                "regime": str(res.get("regime", "-")) +
                          ("" if res.get("regime_dir", "-") == "-"
                           else " " + str(res.get("regime_dir", "-"))),
                "signal": res.get("side", "-")
                          if res.get("score", 0) >=
                          self.cfg.get("min_score", 70) * 0.85 else "-",
                "score": res["score"], "trend_pct": res["components"].get("trend", 50),
                "status": status,
                "sniper_why": res.get("sniper_why", ""),
                "block_why": res.get("block_why", ""),
                "sl": res.get("sl_price", 0.0),
                "tp": res.get("tp_price", 0.0),
                "sl_points": int(res.get("sl_points", 0)),
                "components": res.get("components", {}),
                "components_buy": res["components_buy"],
                "components_sell": res["components_sell"],
                "ohlc": res.get("ohlc", [])[-60:],
            })
        scanner.sort(key=lambda r: -r["score"])

        top = next((r for r in scanner
                    if r["status"] in ("READY", "TRADING",
                                       "SNIPER_WAIT", "HOLD")), None)
        # v4.41: jangan jatuh ke baris TANPA candle (OFF/NO-DATA) --
        # pilih baris ber-candle supaya panel & chart tak kosong
        if top is None:
            top = next((r for r in scanner if r.get("ohlc")), None)
        if top is None:
            top = scanner[0] if scanner else None
        confluence = None
        if top:
            comps = [{"name": n, "key": k,
                      "value": float(top.get("components_buy", {})
                                     .get(k, 0.0) or 0.0),
                      "value_sell": float(top.get("components_sell", {})
                                          .get(k, 0.0) or 0.0)}
                     for k, n in cc_scanner.COMPONENT_NAMES]
            confluence = {"symbol": top["symbol"], "side": top["signal"],
                          "score": top["score"], "components": comps,
                          "sniper_why": top.get("sniper_why", ""),
                          "status": top["status"], "ohlc": top["ohlc"],
                          "sl": top["sl"], "tp": top["tp"],
                          "digits": top["digits"], "price": top["price"]}

        trade_on = False  # v4.53: tidak ada jalur trading saat template kosong
        sessions = _session_states()
        return {
            "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
            "ts_epoch": time.time(),
            # v4.00: jam utk dashboard = WIB (UTC+7)
            # eksplisit -- tidak tergantung setting jam VPS.
            # PENTING: "ts" lama sengaja tidak diubah (dipakai
            # deteksi data beku, localtime mesin).
            "ts_wib": time.strftime("%Y-%m-%d %H:%M:%S",
                                    time.gmtime(time.time() + 7 * 3600)),
            "version": CC_VERSION,
            "strategy_id": "S4",
            "strategy_empty": True,
            "terminal": (getattr(b, "kind", "MT5")
                     if (b and not b.is_sim) else "SIM"),
        "mode": "SIMULASI" if (b and b.is_sim) else "LIVE",
            "connected": bool(b and b.connected),
            "ping_ms": getattr(b, "last_ping_ms", 0),
            "uptime_min": int((time.time() - self.started) / 60),
            "account": {"login": acc.get("login", ""),
                        "name": acc.get("name", ""), "currency": acc.get("currency", "USD"),
                        "leverage": acc.get("leverage", 0), "server": acc.get("server", "")},
            "metrics": {"balance": round(balance, 2),
                        "equity": round(equity, 2),
                        "floating": round(floating, 2),
                        "realized_today": realized_ccy,
                        "commission_today": commission,
                        # v3.98: model akun terdeteksi
                        "account_model": ((getattr(
                            self.broker, "account_model", dict)()
                            or {}).get("model") or "N/A"),
                        "usd_rate": round(usd_rate, 4),
                        "account_currency": ccy,
                        "wins": int(closed["wins"]), "losses": int(closed["losses"]),
                        "daily_profit": gw,
                        "floating_open": round(floating, 2),
                        "daily_loss": round(
                            gl / day_start_live * 100.0, 2)
                        if day_start_live > 0 else 0.0,
                        "daily_loss_abs": gl,
                        "gross_win": gw,
                        "gross_loss": gl,
                        "comm_mode": _cmm,
                        "rekap_deals": int(closed.get("deals", 0) or 0),
                        "rekap_since": rekap_since,
                        "drawdown_pct": daily.get(
                            "dd_bal_pct", daily.get("dd_pct", 0.0)),
                        "day_start": day_start_live,
                        "day_peak": daily.get(
                            "peak_bal", daily.get("peak", 0.0)),
                        "bal_ops": bal_ops,
                        "day_limit": daily.get("limit", 0.0),
                        "limit_used_pct": daily.get("limit_used_pct", 0.0),
                        "daily_loss_limit": 0.0},   # v4.31: dihapus
            "risk": {"halted": daily.get("halted", False),
                     "reason": daily.get("reason", ""),
                     "day_start": daily.get("day_start", 0.0),
                     "limit": daily.get("limit", 0.0),
                     "manual_halt": self.manual_halt,
                     "consec_losses": self.risk.consec_losses,
                     "pause_until": self.risk.pause_until,
                     "trade_on": trade_on},
            "scanner": [dict(r0,
                             sw=self.pair_on(r0.get("symbol")),
                             lot=float(self.pair_lot.get(
                                 str(r0.get("symbol", "")).upper(),
                                 0) or 0))
                        for r0 in scanner],
            "confluence": confluence,
            "positions": [{"ticket": p["ticket"], "symbol": p["symbol"],
                        "type": p["type"], "manual": bool(p.get("manual")),
                           "lot": p["lot"], "entry": p["entry"], "sl": p["sl"],
                           "tp": p["tp"], "price": p["price"], "pl": round(p["pl"], 2),
                           "trailing": p.get("trailing", False)} for p in pos],
            "log": log_lines,
            "sessions": sessions,
            "modules": {"scanner": True, "strategy": False, "risk": False,
                        "trade": False, "trailing": False, "news": False},
            "loop_ms": self.loop_ms,
            "hb_age": int(min(max(hb_age, 0.0), 86399)),
            "engine_stale": bool(hb_stale),
            "nscan": len(self.scan),
        }

    # ----------------------------------------------------------------- loop --
    def request_restart(self, delay=1.2):
        """v4.43 FIX FATAL: docstring lama memakai %% ver -> NameError
        SAAT DIPANGGIL, dan pemanggilnya AUTO-UPDATE -> update terunduh
        tapi engine TIDAK PERNAH restart (exception ditelan) -> VPS
        terus jalan kode lama.  Sekarang bersih: restart jalan lagi."""
        try:
            self.emit_log("UPDATE", "engine dimulai ulang dalam %.1f dtk "
                          "(jendela ini tetap jalan)..." % float(delay))
        except Exception:
            pass
        def _go():
            try:
                time.sleep(max(0.2, float(delay)))
                exe = sys.executable or "python"
                _r = os.path.dirname(os.path.dirname(
                    os.path.abspath(__file__)))
                os.execv(exe, [exe, "-u",
                               os.path.join(_r, "python",
                                            "command_center.py")])
            except Exception as e:
                try:
                    self.emit_log("WARN", "restart gagal: %s "
                                  "(jalankan ulang bat utk update)" % e)
                except Exception:
                    pass
        threading.Thread(target=_go, daemon=True).start()

    def toggle_halt(self):
        self.manual_halt = not self.manual_halt
        try:
            os.makedirs("data", exist_ok=True)
            with open(os.path.join("data", "cc_state.json"), "w",
                      encoding="utf-8") as _f:
                json.dump({"manual_halt": self.manual_halt}, _f)
        except Exception:
            pass
        self.emit_log("PROTECT", "KILL SWITCH -> %s"
                      % ("HALT (tidak ada order baru)" if self.manual_halt else "LANJUT"))
        return self.manual_halt

    def run(self):
        self.connect()
        # v3.85: cek ruang disk saat mulai -- entry butuh tulis state
        free0 = _disk_free_mb(".")
        if 0 <= free0 < 500:
            self._disk_warn("sisa %d MB saat mulai" % free0, force=True)
        last_heavy = 0.0
        last_force = time.time()
        # v4.19: thread prewarm riwayat -- restore cloud & paging broker
        # kini di BELAKANG; loop scan bebas jaringan (anti-bengong)
        threading.Thread(target=self._prewarm_loop, daemon=True,
                         name="prewarm").start()
        while self.running:
            t0 = time.time()
            try:
                self.broker._tick_market() if hasattr(self.broker, "_tick_market") else None
                # S2: begitu candle M5 berganti -> scan SEGERA (eksekusi HOLD
                # di awal candle baru, bukan menunggu siklus 15 dtk)
                m5_bound = int(t0 // 300)
                if m5_bound != getattr(self, "_s2_m5_bound", m5_bound):
                    self._s2_m5_bound = m5_bound
                    if self.s2_on:
                        last_heavy = 0.0
                if t0 - last_heavy >= self.cfg.get("rates_refresh_sec", 60.0) or not self.scan:
                    self.scan_all()
                    last_heavy = t0
                    self.emit_log("SCANNER", "Scan %d pair selesai | top: %s (%s %.0f%%)"
                                  % (len(self.scan),
                                     self._top()[0] if self._top() else "-",
                                     (self._top()[1].get("side") if self._top() else ""),
                                     (self._top()[1].get("score") if self._top() else 0)))
                # harga terbaru + status per loop
                for want, sym in list(self.resolved.items()):
                    res = self.scan.get(want)
                    if not res:
                        continue
                    info = self.broker.symbol_info(sym)
                    if info:
                        res["info"] = info
                        res["price"] = info.get("bid", res["price"])

                # Strategi kosong: jangan mempertahankan kandidat lama.
                self.candidates.clear()

                positions = self.broker.positions()
                # deteksi posisi tertutup -> catat ke pelindung (cooldown/streak)
                try:
                    for t in self.broker.closed_trades_since(self._last_close_ts):
                        if t["time"] > self._last_close_ts:
                            self._last_close_ts = t["time"]
                            self.risk.note_closed(t["symbol"], t["pl"], now=t["time"])
                            if self.s2_on:
                                # S2: cooldown exit 10 mnt + lepas baseline
                                # trail (key = nama want, bukan symbol broker)
                                w2 = self._want_of(t["symbol"])
                                # S3 JOURNAL (blueprint s.41): close yang
                                # DILAKUKAN BROKER (SL kena) tetap dicatat
                                # dgn kode exit + R/MAE/MFE dari baseline
                                try:
                                    _tr3 = self.s2state.get_trail(w2)
                                    if _tr3 is not None:
                                        cc_strategy2.journal_exit(
                                            os.path.join(
                                                "data", "s3_journal.jsonl"),
                                            w2, _tr3,
                                            pl_money=float(t.get("pl", 0.0)
                                                           or 0.0),
                                            lot=float(t.get("lot", 0.0)
                                                      or 0.0))
                                        self.emit_log(
                                            "CLOSE", "%s %s | R %.2f "
                                            "(MAE %.2f MFE %.2f)"
                                            % (w2, _tr3.phase,
                                               _tr3.floor, _tr3.mae,
                                               _tr3.mfe))
                                except Exception:
                                    pass
                                self.s2state.del_trail(w2)
                                self.s2state.save()
                            self.emit_log("CLOSE", "%s ditutup P/L %+.2f (%s) | streak L%d"
                                          % (t["symbol"], t["pl"],
                                             "WIN" if t["pl"] > 0 else "LOSS",
                                             self.risk.consec_losses))
                except Exception:
                    pass
                # trailing BE + v3.21: MTRAIL profit-bersih (start 2 USD ->
                # kunci 1 USD, geser tiap +1 USD); kurs di-cache 60 dtk
                now_t = time.time()
                if now_t - self._rate_ts > 60:
                    self._rate_ccy, self._rate_val = self.account_usd_rate()
                    self._rate_ts = now_t
                # Tidak ada modifikasi SL/TP, trailing, atau exit otomatis
                # selama strategi kosong. SL/TP broker yang sudah ada tetap.
                # daily guard v3.25: realized-only (floating & deposit/WD
                # tidak tercampur daily loss/profit). Realized dihitung dari
                # SEMUA posisi ditutup hari ini (bot + manual).
                acc = self.broker.account()
                try:
                    _since = self.risk.day_since()   # v3.40: tengah malam WIB
                    _cs = self.broker.closed_stats(_since)
                    _real_now = float(_cs.get("realized", 0.0))
                except Exception:
                    _real_now = 0.0
                daily = self.risk.daily_status(
                    float(acc.get("equity", 0.0)),
                    realized=_real_now,
                    balance=float(acc.get("balance", 0.0)))
                self._try_upgrade_live()
                # Tidak mengirim order atau menutup posisi secara otomatis.
                # daily tetap dihitung sebagai informasi dashboard saja.

                # tulis status utk dashboard (default= pengaman numpy)
                # v3.85: tulis status = try TERPISAH -- disk penuh di
                # sini BUKAN "loop error" (dulu menyesatkan: sinyal ok
                # tapi log bilang error)
                try:
                    with open("data/cc_status.json", "w",
                              encoding="utf-8") as f:
                        import json
                        from cc_dashboard import json_default
                        json.dump(self.get_status(), f, default=json_default)
                except OSError as e:
                    self._disk_warn("cc_status: %s" % e)
            except Exception as e:
                now = time.time()   # v3.85: pesan sama max 1x/60 dtk
                if now - getattr(self, "_loop_err_ts", 0.0) > 60.0:
                    self._loop_err_ts = now
                    self.emit_log("WARN", "loop error: %s"
                                  % traceback.format_exc(limit=1)[-160:])
            self.loop_ms = int((time.time() - t0) * 1000)
            try:   # v4.19 HEARTBEAT: bukti loop hidup utk watchdog
                _hb = os.path.join("data", "cc_heartbeat.json.tmp")
                with open(_hb, "w") as _f:
                    json.dump({"ts": time.time(),
                               "cycle_ms": self.loop_ms,
                               "nscan": len(self.scan)}, _f)
                os.replace(_hb, os.path.join("data",
                                             "cc_heartbeat.json"))
            except Exception:
                pass
            try:   # v4.30 (user): backup otomatis 2x/hari ke GitHub
                self._cloud_autosync_tick(time.time())
            except Exception:
                pass
            # v4.41: kick dari set_pair_switch -> scan langsung (max 1x)
            if bool(getattr(self, "_scan_kick", False)):
                self._scan_kick = False
            else:
                time.sleep(max(0.5,
                               self.cfg.get("scan_interval_sec", 5.0)))

    def _top(self):
        if not self.scan:
            return None
        s = max(self.scan.values(), key=lambda r: r["score"])
        return (s["symbol"], s)

    def _sim_force_signal(self, positions):
        # Tidak ada sinyal paksa, termasuk dalam simulasi.
        return None

    def stop(self, *a):
        self.running = False


def main():
    cfg = CCConfig()
    cc = CommandCenter(cfg)
    signal.signal(signal.SIGINT, cc.stop)
    signal.signal(signal.SIGTERM, cc.stop)

    # dashboard web di thread terpisah
    from cc_dashboard import make_server
    port = int(cfg.get("dashboard_port", 8081))  # S2: port terpisah
    pw = str(cfg.get("dashboard_password", "") or "")
    srv = make_server(cc, port, pw)
    cc.log("[WEB] Dashboard lokal: http://127.0.0.1:%d | Password: %s" %
           (port, "AKTIF" if pw else "KOSONG (akses hanya dari VPS lokal)"))
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    print("Dashboard: http://localhost:%d  (biarkan jendela ini terbuka)" % port)
    # ---- AUTO-UPDATE OTOMATIS (tanpa klik apa pun): engine cek
    # GitHub berkala (cc_selfupdate: hanya file python/, state/data/
    # bat TIDAK pernah disentuh) dan restart sendiri bila ada versi baru.
    def _auto_update_loop():
        try:
            import cc_selfupdate as _su
        except Exception:
            return
        mins = float(cfg.get("auto_update_min", 120.0) or 0.0)
        if mins <= 0:
            return
        time.sleep(90)                 # biarkan engine stabil dulu
        while cc.running:
            try:
                files, err = _su.run()
                if files:
                    cc.log("UPDATE", "AUTO-UPDATE: %d file baru dari "
                           "GitHub -- engine di-restart otomatis"
                           % len(files))
                    time.sleep(2.0)
                    cc.request_restart(delay=1.0)
                    return
                # err (tanpa token/offline) -> diam, coba lagi nanti
            except Exception:
                pass
            for _ in range(int(mins * 12)):
                if not cc.running:
                    return
                time.sleep(5.0)
    threading.Thread(target=_auto_update_loop, daemon=True).start()

    try:
        cc.run()
    finally:
        srv.shutdown()
        if cc.broker:
            cc.broker.shutdown()


if __name__ == "__main__":
    main()
