"""S4: template kosong dan utilitas riwayat chart; tanpa aturan trading."""
import time

def merge_bars(older, newer):
    """Gabung dua array rates ASCENDING, dedupe by time (hist paging)."""
    if not older:
        return newer
    if not newer:
        return older
    cut = float(older["time"][-1])
    out = {kk: list(vv) for kk, vv in older.items()}
    for i, t in enumerate(newer["time"]):
        if float(t) > cut:
            for kk in ("time", "open", "high", "low", "close",
                       "tick_volume"):
                out[kk].append(newer[kk][i])
    return out


def hist_paged(broker, sym, tf="M15", target=35040, batch=1500,
               cur=None, budget_sec=10.0, live_bars=300):
    """HALAMAN RIWAYAT DALAM (blueprint s.3 AUTO): kumpulkan bar lama
    per halaman sampai target / broker kehabisan / anggaran waktu habis.
    `cur` = hasil sebelumnya (lanjutan antar-refresh; konvergen ke target
    tanpa mengarang data).  Anchor: MT4 = epoch bar tertua; MT5 = posisi
    (jumlah bar yang sudah dimiliki)."""
    base = cur
    if base is None:
        try:
            base = broker.copy_rates(sym, tf, min(live_bars, target))
        except Exception:
            base = None
    if not base:
        return None
    t0 = time.time()
    for _ in range(200):
        if time.time() - t0 > float(budget_sec):
            break
        if len(base["close"]) >= int(target):
            break
        try:
            if getattr(broker, "kind", "MT5") == "MT4":
                older = broker.copy_rates_before(sym, tf, int(batch),
                                                 int(base["time"][0]))
            else:
                older = broker.copy_rates_before(sym, tf, int(batch),
                                                 len(base["close"]))
        except Exception:
            break                        # broker tak dukung paging -> berhenti
        if not older:
            break
        nb = merge_bars(older, base)
        if len(nb["close"]) <= len(base["close"]):
            break                      # broker kehabisan riwayat (AUTO)
        base = nb
    return base


def hist_years(n_bars, tf_min=15):
    """Panjang data dlm TAHUN (metadata blueprint s.3)."""
    return round(n_bars * tf_min / (60.0 * 24.0 * 365.0), 2)



_COMP_KEYS = ("structure", "liquidity", "trend", "momentum", "volume",
              "orderflow")


def _result(symbol, data, status="WAIT", why=""):
    info = data.get("info") or {}
    price = float(info.get("bid") or 0.0)
    m5 = data.get("m5") or {}
    t = [int(v) for v in (m5.get("time") or [])]
    o = [float(v) for v in (m5.get("open") or [])]
    h = [float(v) for v in (m5.get("high") or [])]
    l = [float(v) for v in (m5.get("low") or [])]
    c = [float(v) for v in (m5.get("close") or [])]
    spark = [(t[i], o[i], h[i], l[i], c[i])
             for i in range(max(0, len(t) - 60), len(t))]
    zero = dict.fromkeys(_COMP_KEYS, 0.0)
    return {"symbol": symbol, "price": price, "side": "-", "score": 0.0,
            "status": status, "strategy": "S2", "why": why,
            "block_why": "", "sniper_why": "", "sl_price": 0.0,
            "sl_points": 0, "point": float(info.get("point") or 0.0),
            "rej_blocked": None, "exec": None, "mtf": {"final": 0.0},
            "components_buy": dict(zero), "components_sell": dict(zero),
            "spark_ohlc": spark}


# Parameter strategi lama tidak dipakai, termasuk override config lama.
def s2_cfg(cfg):
    return {}



def evaluate(symbol, data, k=None, st=None):
    return _result(symbol, data or {}, status="WAIT",
                   why="Strategi kosong: menunggu aturan baru; entry nonaktif")


def validate_execution(symbol, res, data, bid, ask, k=None, st=None,
                       cooldown_until=0, open_baskets=0, spread_points=0,
                       warmup_left=0):
    return (False, "S4 strategi kosong: entry nonaktif", 0.0, 0.0, False)
