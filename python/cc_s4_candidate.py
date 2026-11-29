"""S4 baru: evaluator sinyal MURNI untuk pengujian, BELUM terhubung broker.

Tidak ada order, manajemen posisi, akses jaringan atau penyimpanan di sini.
Jadwal news/weekend, kepemilikan posisi, limit risiko, dashboard dan
adaptor transaksi harus diselesaikan sebelum strategi boleh digunakan live.
Semua bar harus timestamp epoch UTC awal candle, urutan menaik.
"""
import math


def _closed(rates, seconds, now):
    if not isinstance(rates, dict):
        raise ValueError('DATA_TIDAK_ADA')
    fields = ('time', 'open', 'high', 'low', 'close')
    if any(not isinstance(rates.get(k), (list, tuple)) for k in fields):
        raise ValueError('DATA_INVALID')
    n = len(rates['time'])
    if any(len(rates[k]) != n for k in fields):
        raise ValueError('DATA_INVALID')
    bars = []
    last_t = None
    for row in zip(*(rates[k] for k in fields)):
        vals = [float(x) for x in row]
        if not all(math.isfinite(x) for x in vals):
            raise ValueError('DATA_INVALID')
        t, op, hi, lo, cl = vals
        if t != int(t) or t < 0 or (last_t is not None and t <= last_t):
            raise ValueError('DATA_INVALID')
        if hi < max(op, cl, lo) or lo > min(op, cl, hi):
            raise ValueError('OHLC_INVALID')
        last_t = t
        if t + seconds <= now:
            bars.append((int(t), op, hi, lo, cl))
    if not bars or bars[-1][0] + seconds != int(now // seconds) * seconds:
        raise ValueError('DATA_TIDAK_TERKINI')
    return bars


def _ema(values, period):
    if len(values) < period:
        raise ValueError('RIWAYAT_TIDAK_CUKUP')
    result = [None] * (period - 1)
    x = sum(values[:period]) / period
    result.append(x)
    alpha = 2.0 / (period + 1)
    for v in values[period:]:
        x = alpha * v + (1 - alpha) * x
        result.append(x)
    return result


def _bb(values):
    if len(values) < 20:
        raise ValueError('RIWAYAT_TIDAK_CUKUP')
    window = values[-20:]
    mean = sum(window) / 20.0
    sd = math.sqrt(sum((v - mean) ** 2 for v in window) / 20.0)
    return [(mean - d * sd, mean + d * sd) for d in (2.1, 3.0)]


def _hl2(bars):
    return [(bar[2] + bar[3]) / 2.0 for bar in bars]


def _h1_setup(bars):
    vals = _hl2(bars)
    e8, e21, e120 = (_ema(vals, x) for x in (8, 21, 120))
    _, op, hi, lo, cl = bars[-1]
    if (e8[-1] < e8[-2] and e21[-1] < e21[-2]
            and e120[-1] > e21[-1] > e8[-1]
            and op < e8[-2] and cl > op and hi >= e8[-1] and cl < e21[-1]):
        return 'SELL'
    if (e8[-1] > e8[-2] and e21[-1] > e21[-2]
            and e120[-1] < e21[-1] < e8[-1]
            and op > e8[-2] and cl < op and lo <= e8[-1] and cl > e21[-1]):
        return 'BUY'
    return None


def _m5_confirm(side, bars):
    vals = _hl2(bars)
    e8, e120 = _ema(vals, 8), _ema(vals, 120)
    if e120[-2] is None:
        raise ValueError('RIWAYAT_TIDAK_CUKUP')
    if side == 'SELL':
        return e8[-2] < e120[-2] and e8[-1] < e120[-1]
    return e8[-2] > e120[-2] and e8[-1] > e120[-1]


def _m1_signal(side, bars):
    lo1, hi1 = bars[-1][3], bars[-1][2]
    op, cl = bars[-1][1], bars[-1][4]
    bands = _bb(_hl2(bars))
    if side == 'SELL' and cl < op:
        return any(hi1 >= upper and cl < upper for lower, upper in bands)
    if side == 'BUY' and cl > op:
        return any(lo1 <= lower and cl > lower for lower, upper in bands)
    return False


def evaluate_candidate(h1, m5, m1, now):
    """Return sinyal indikatif saja, tidak mengizinkan/mengirim transaksi.

    H1 dan M5 memakai candle tutup terbaru; M5 bar sebelumnya dan terbaru
    harus sama-sama di sisi EMA120 yang benar (tanpa cross/touch terakhir).
    M1 harus tutup sesudah H1 setup, dan setup habis di H1 berikutnya.
    """
    try:
        now = float(now)
        if not math.isfinite(now) or now <= 0:
            raise ValueError('WAKTU_INVALID')
        h = _closed(h1, 3600, now)
        m = _closed(m5, 300, now)
        s = _closed(m1, 60, now)
        side = _h1_setup(h)
        if side is None:
            return {'signal': None, 'reason': 'SETUP_H1_TIDAK_VALID'}
        setup_close = h[-1][0] + 3600
        if not setup_close <= s[-1][0] < setup_close + 3600:
            return {'signal': None, 'reason': 'M1_DI_LUAR_JENDELA_H1'}
        if not _m5_confirm(side, m):
            return {'signal': None, 'reason': 'FILTER_M5_TIDAK_VALID'}
        if not _m1_signal(side, s):
            return {'signal': None, 'reason': 'PENOLAKAN_M1_TIDAK_VALID'}
        return {'signal': side, 'reason': 'KANDIDAT_SAJA_BELUM_BOLEH_ORDER',
                'h1_open': h[-1][0], 'm1_open': s[-1][0],
                'signal_id': '%s:%d:%d' % (side, h[-1][0], s[-1][0])}
    except (ValueError, TypeError, OverflowError, IndexError, ZeroDivisionError):
        return {'signal': None, 'reason': 'DATA_TIDAK_VALID_ATAU_TIDAK_CUKUP'}
