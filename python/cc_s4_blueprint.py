# -*- coding: utf-8 -*-
"""Komponen murni persiapan Smart Sniper S4.

BELUM terhubung ke engine, broker atau pengambilan keputusan entry. Fungsi
menolak data tidak lengkap; tidak menulis state dan tidak mengirim order.
Candle terakhir pada array diasumsikan candle berjalan, seperti copy_rates.
"""
from decimal import Decimal, InvalidOperation, ROUND_FLOOR
import math

IDR_PER_USD = Decimal('18000')
RISK_IDR = Decimal('120000')
DAILY_LIMIT_IDR = Decimal('480000')


def _num(value):
    """Jangan ubah nilai hilang/nonfinite menjadi nol fiktif."""
    try:
        n = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError('data angka tidak tersedia')
    if not math.isfinite(n):
        raise ValueError('data angka tidak valid')
    return n


def _decimal(value):
    try:
        n = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError('data angka tidak tersedia')
    if not n.is_finite():
        raise ValueError('data angka tidak valid')
    return n


def candles(bars, min_count):
    """Validasi array ascending OHLC; kembalikan list tuple (t,o,h,l,c)."""
    if not isinstance(bars, dict):
        raise ValueError('candle tidak tersedia')
    try:
        fields = [bars[key] for key in ('time', 'open', 'high', 'low', 'close')]
        if len({len(a) for a in fields}) != 1 or len(fields[0]) < min_count:
            raise ValueError('jumlah candle tidak cukup atau tidak sinkron')
        result = []
        prev = None
        for t, o, h, l, c in zip(*fields):
            ts = _num(t)
            o,h,l,c = map(_num, (o,h,l,c))
            if ts <= 0 or (prev is not None and ts <= prev):
                raise ValueError('waktu candle tidak urut')
            if l <= 0 or l > h or not l <= o <= h or not l <= c <= h:
                raise ValueError('OHLC tidak valid')
            result.append((ts,o,h,l,c)); prev=ts
        return result
    except (KeyError, TypeError):
        raise ValueError('candle tidak lengkap')


def ema_hl2_snapshot(bars, periods, closed=True):
    """EMA HL2 seed SMA seperti chart; snapshot terakhir dan sebelumnya.

    Menghasilkan angka saja, tidak menentukan slope/bias/sinyal trading.
    Untuk closed=True, candle berjalan tidak disertakan.
    """
    if not periods or any(not isinstance(p,int) or isinstance(p,bool) or p<=0 for p in periods):
        raise ValueError('periode EMA tidak valid')
    rows=candles(bars, max(periods)+2+(1 if closed else 0))
    if closed: rows=rows[:-1]
    vals=[(r[2]+r[3])/2 for r in rows]
    result={}
    for p in periods:
        value=sum(vals[:p])/p
        previous=None
        for x in vals[p:]:
            previous=value
            value=value+(2.0/(p+1))*(x-value)
        if previous is None:raise ValueError('EMA sebelumnya belum siap')
        result[p]={'previous':previous,'current':value}
    return result


def candle_color(bars, closed):
    """Warna M5 terakhir sudah tutup atau M1 berjalan; doji netral."""
    rows=candles(bars, 2 if closed else 1)
    _,o,_,_,c=rows[-2 if closed else -1]
    return 'BUY' if c>o else 'SELL' if c<o else None


def last_closed_m5_wick_sweep(bars):
    """Sweep candle M5 tertutup terhadap wick candle sebelumnya.

    BUY: low menembus low sebelumnya dan close kembali di atas level.
    SELL: high menembus high sebelumnya dan close kembali di bawah level.
    Sweep bukan syarat wajib dan fungsi ini tidak memilih entry.
    """
    rows=candles(bars,3)
    reference, sweep=rows[-3],rows[-2]
    buy=sweep[3]<reference[3] and sweep[4]>reference[3]
    sell=sweep[2]>reference[2] and sweep[4]<reference[2]
    return {'buy':buy,'sell':sell,'buy_level':reference[3],
            'sell_level':reference[2],'reference_time':reference[0],
            'sweep_time':sweep[0]}


def daily_loss_idr(realized_net_idr, floating_pnls_idr):
    """Stateless: net realized dikompensasi laba, ditambah floating loss saja.

    Caller bertanggung jawab history bersih termasuk komisi/swap, identitas
    posisi S4, konversi dan memastikan daftar hanya posisi yang masih terbuka.
    Tidak melakukan lock persisten dan tidak mengganti guard lama.
    """
    net=_decimal(realized_net_idr)
    if not isinstance(floating_pnls_idr,(list,tuple)):
        raise ValueError('floating positions tidak tersedia')
    floating_loss=sum((max(Decimal(0),-_decimal(v)) for v in floating_pnls_idr),Decimal(0))
    return max(Decimal(0),-net+floating_loss)


def daily_loss_reaches_limit(realized_net_idr, floating_pnls_idr):
    return daily_loss_idr(realized_net_idr,floating_pnls_idr)>=DAILY_LIMIT_IDR


def trailing_lock_idr(floating_profit_idr):
    """Target lock blueprint dalam rupiah, bukan instruksi modify SL."""
    profit=_decimal(floating_profit_idr)
    if profit < Decimal('120000'):
        return None
    steps=((profit-Decimal('120000'))/Decimal('25000')).to_integral_value(rounding=ROUND_FLOOR)
    return Decimal('25000')+steps*Decimal('25000')


def manual_lot_stop_quote(side, lot, bid, ask, tick_size, min_stop_distance,
                          currency, estimate_profit):
    """Rencanakan SL dari lot manual, memakai fungsi profit broker yang disuntik.

    `estimate_profit(side, lot, entry, sl)` harus memberi profit dalam mata
    uang akun; hanya USD dan IDR tersedia pada konversi tetap blueprint.
    Ini rencana SEBELUM fill, bukan jaminan harga SL, bukan pengiriman order.
    Caller harus mengonfirmasi volume step/min/max, metadata broker, harga,
    nilai dan SL yang benar setelah fill; gagal validasi = tidak entry.
    """
    if side not in ('BUY','SELL') or currency not in ('USD','IDR') or not callable(estimate_profit):
        raise ValueError('side, konversi mata uang, atau kalkulator profit tidak tersedia')
    lot,bid,ask,tick,minimum=map(_decimal,(lot,bid,ask,tick_size,min_stop_distance))
    if lot<=0 or bid<=0 or ask<bid or tick<=0 or minimum<0:
        raise ValueError('parameter lot, harga atau tick tidak valid')
    entry=ask if side=='BUY' else bid
    distance=max(tick,minimum)
    if side=='BUY':
        start=int(((bid-distance)/tick).to_integral_value(rounding=ROUND_FLOOR))
        if start<1:raise ValueError('jarak SL broker tidak memungkinkan')
    else:
        from decimal import ROUND_CEILING
        start=int(((ask+distance)/tick).to_integral_value(rounding=ROUND_CEILING))
    sign=-1 if side=='BUY' else 1
    def loss(index):
        if index<=0:raise ValueError('harga SL tidak valid')
        sl=tick*index
        try:raw=_decimal(estimate_profit(side,float(lot),float(entry),float(sl)))
        except Exception:raise ValueError('kalkulasi profit broker tidak tersedia') from None
        if raw>0:raise ValueError('kalkulasi profit broker tidak sesuai arah SL')
        return -raw*(IDR_PER_USD if currency=='USD' else Decimal(1))
    if loss(start)>RISK_IDR:
        raise ValueError('jarak minimum SL melebihi target risiko')
    good=0; step=1
    # Cari batas risiko menggunakan harga broker. Tidak ada asumsi nilai
    # tick/kontrak seragam antar simbol; kalkulator harus monoton.
    for _ in range(64):
        candidate=start+sign*step
        if candidate<=0:
            step=start-1
            if step<=good:break
            candidate=start-step
        if loss(candidate)>RISK_IDR:
            break
        good=step
        if side=='BUY' and candidate==1:break
        step*=2
    else:raise ValueError('batas SL tidak ditemukan')
    if step>good and (side!='BUY' or start-step>0):
        lo,hi=good,step
        while hi-lo>1:
            mid=(lo+hi)//2
            if loss(start+sign*mid)<=RISK_IDR:lo=mid
            else:hi=mid
        good=lo
    sl=tick*(start+sign*good)
    risk=loss(start+sign*good)
    return {'entry':entry,'sl':sl,'estimated_risk_idr':risk,
            'target_idr':RISK_IDR,'currency':currency}


def h1_closed_direction(bars):
    """Arah EMA H1 pada candle selesai; bukan izin entry.

    Kemiringan matematis = perbandingan dua nilai EMA closed berurutan.
    Arah ini tidak mengesampingkan validasi waktu, broker atau filter lain.
    """
    e=ema_hl2_snapshot(bars,(8,21,120),closed=True)
    a,b,c=e[8],e[21],e[120]
    if (a['current']>b['current']>c['current'] and
        a['current']>a['previous'] and b['current']>b['previous'] and
        c['current']>=c['previous']):return 'BUY'
    if (a['current']<b['current']<c['current'] and
        a['current']<a['previous'] and b['current']<b['previous'] and
        c['current']<=c['previous']):return 'SELL'
    return None


def m15_closed_direction(bars):
    """Keselarasan EMA13/21 M15 pada candle selesai; bukan penolakan/entry."""
    e=ema_hl2_snapshot(bars,(13,21),closed=True)
    a,b=e[13],e[21]
    if a['current']>b['current'] and a['current']>a['previous'] and b['current']>b['previous']:
        return 'BUY'
    if a['current']<b['current'] and a['current']<a['previous'] and b['current']<b['previous']:
        return 'SELL'
    return None
