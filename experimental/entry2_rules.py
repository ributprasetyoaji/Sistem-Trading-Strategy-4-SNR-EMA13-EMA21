"""Entry-2 rules: deterministic signal analysis and money targets, no orders.

Runs on closed candles only. It does not invoke MT5, select pairs, set SL,
manage a position, send Telegram, or establish whether a broker can trade.
"""
import math
from decimal import Decimal,InvalidOperation,ROUND_FLOOR

RATE=Decimal('18000')


def amount(value):
    if isinstance(value,bool):raise ValueError('NOMINAL_INVALID')
    try:x=Decimal(str(value))
    except (ValueError,TypeError,InvalidOperation):raise ValueError('NOMINAL_INVALID')
    if not x.is_finite():raise ValueError('NOMINAL_INVALID')
    return x


def in_idr(value,currency):
    n=amount(value)
    if currency=='IDR':return n
    if currency=='USD':return n*RATE
    raise ValueError('MATA_UANG_TIDAK_DIDUKUNG')


def from_idr(value,currency):
    n=amount(value)
    if currency=='IDR':return n
    if currency=='USD':return n/RATE
    raise ValueError('MATA_UANG_TIDAK_DIDUKUNG')


def stop_budget(currency):return from_idr('210000',currency)

def daily_limit(currency):return from_idr('810000',currency)


def trailing_target(floating,currency,previous=None):
    """Money target in account currency; does not calculate or modify SL price."""
    p=in_idr(floating,currency)
    if p>=270000:target=Decimal(200000)+((p-270000)/75000).to_integral_value(rounding=ROUND_FLOOR)*75000
    elif p>=150000:target=Decimal(50000)
    else:target=None
    if previous is not None:
        old=in_idr(previous,currency)
        if old<0:raise ValueError('TARGET_INVALID')
        if target is None or old>target:target=old
    return None if target is None else from_idr(target,currency)


def daily_s4_pnl(*, realized_today, floating_now, floating_at_midnight, currency, complete):
    """Pure S4 PnL calculation, not a trusted ledger or execution guard.

    Monetary inputs must be complete and already ownership-verified. Include
    all relevant S4 trades, even if the user switches a pair OFF later, to
    avoid erasing its losses. Broker history/baseline collection not provided.
    """
    if complete is not True:raise ValueError('DATA_PNL_S4_TIDAK_LENGKAP')
    realised=in_idr(realized_today,currency)
    floating=in_idr(floating_now,currency)
    opening=in_idr(floating_at_midnight,currency)
    pnl=realised+floating-opening
    return {'pnl_idr':pnl,'loss_limit_hit':pnl<=-Decimal('810000')}


def ema_series(values,period):
    """SMA-seeded EMA; broker indicator parity must be independently verified."""
    if type(period) is not int or period<2 or len(values)<period:raise ValueError('BAR_EMA_KURANG')
    vals=[float(x) for x in values]
    if any(not math.isfinite(x) or x<=0 for x in vals):raise ValueError('HARGA_INVALID')
    result=[None]*(period-1);e=math.fsum(vals[:period])/period;result.append(e)
    alpha=2.0/(period+1)
    for x in vals[period:]:e=alpha*x+(1-alpha)*e;result.append(e)
    return result


def bands(values,period=20):
    if len(values)<period:raise ValueError('BAR_BOLLINGER_KURANG')
    x=[float(v) for v in values[-period:]]
    if any(not math.isfinite(v) or v<=0 for v in x):raise ValueError('HARGA_INVALID')
    mean=math.fsum(x)/period
    std=math.sqrt(math.fsum((v-mean)**2 for v in x)/period)
    return {'middle':mean,'upper_2_1':mean+2.1*std,'upper_3':mean+3.0*std,
            'lower_2_1':mean-2.1*std,'lower_3':mean-3.0*std}


def closed_bars(rows, *, seconds, now, minimum):
    """Reject stale, malformed, duplicate or out-of-order bars; ignore open bar."""
    if isinstance(now,bool) or not math.isfinite(float(now)) or float(now)<=0:raise ValueError('WAKTU_INVALID')
    now=float(now)
    if not isinstance(rows,(list,tuple)) or type(seconds) is not int or seconds<=0:raise ValueError('BAR_INVALID')
    closed=[];last=-1
    for bar in rows:
        if not isinstance(bar,(list,tuple)) or len(bar)!=5:raise ValueError('FORMAT_BAR_INVALID')
        ts,o,h,l,c=bar
        if type(ts) is not int or ts<=0 or ts<=last:raise ValueError('URUTAN_BAR_INVALID')
        last=ts
        values=[]
        for v in (o,h,l,c):
            if isinstance(v,bool):raise ValueError('HARGA_INVALID')
            try:v=float(v)
            except (ValueError,TypeError,OverflowError):raise ValueError('HARGA_INVALID')
            if not math.isfinite(v) or v<=0:raise ValueError('HARGA_INVALID')
            values.append(v)
        o,h,l,c=values
        if h<max(o,c,l) or l>min(o,c,h):raise ValueError('OHLC_INVALID')
        if ts+seconds<=now:closed.append((ts,o,h,l,c))
    if len(closed)<minimum:raise ValueError('DATA_CANDLE_KURANG')
    # Market sessions may have older gaps, but the latest closed candle must be
    # close in time, not a Friday or disconnected feed masquerading as live.
    age=now-(closed[-1][0]+seconds)
    if age<0 or age>=seconds:raise ValueError('CANDLE_TIDAK_MUTAKHIR')
    if len(closed)>1 and closed[-1][0]-closed[-2][0]!=seconds:raise ValueError('CANDLE_TERAKHIR_TERPUTUS')
    return closed


def evaluate(*,symbol,h1,m5,m1,now):
    """Return a candidate side/timestamps or a no-signal reason, not an order.

    H1 EMA slopes use previous closed bar. M5 intersection on its latest closed
    bar blocks either direction. M1 upper/lower bands include that closed bar.
    The latest valid H1 setup expires when the following H1 bar closes.
    """
    out={'signal':None,'reason':'DATA_STRATEGI_TIDAK_VALID','order_allowed':False}
    try:
        if not isinstance(symbol,str) or not symbol or len(symbol)>32:raise ValueError('SIMBOL_INVALID')
        a=closed_bars(h1,seconds=3600,now=now,minimum=121)
        b=closed_bars(m5,seconds=300,now=now,minimum=121)
        c=closed_bars(m1,seconds=60,now=now,minimum=20)
        ac=[x[4] for x in a];bc=[x[4] for x in b];cc=[x[4] for x in c]
        ae8=ema_series(ac,8);ae21=ema_series(ac,21);ae120=ema_series(ac,120)
        be8=ema_series(bc,8);be120=ema_series(bc,120)
        _,op,hi,lo,cl=a[-1]
        sell=(ae8[-1]<ae8[-2] and ae21[-1]<ae21[-2] and ae120[-1]>ae21[-1]>ae8[-1]
              and cl>op and op<ae8[-1] and hi>=ae8[-1] and cl<ae21[-1])
        buy=(ae8[-1]>ae8[-2] and ae21[-1]>ae21[-2] and ae120[-1]<ae21[-1]<ae8[-1]
             and cl<op and op>ae8[-1] and lo<=ae8[-1] and cl>ae21[-1])
        if not sell and not buy:out['reason']='SETUP_H1_TIDAK_VALID';return out
        if sell and buy:raise ValueError('SETUP_H1_AMBIGU')
        side='SELL' if sell else 'BUY'
        # Treat near-equality as a cross/touch; floating-point rounding must
        # not turn equality into an authorized signal.
        if any(math.isclose(be8[i],be120[i],rel_tol=1e-12,abs_tol=1e-12) for i in (-2,-1)) or (side=='SELL' and not (be8[-2]<be120[-2] and be8[-1]<be120[-1])) or (side=='BUY' and not (be8[-2]>be120[-2] and be8[-1]>be120[-1])):
            out['reason']='M5_EMA120_BLOKIR';return out
        if c[-1][0]<a[-1][0]+3600:
            out['reason']='M1_MENUNGGU_SETUP_H1_TUTUP';return out
        bb=bands(cc);_,op,hi,lo,cl=c[-1]
        if side=='SELL':rejected=cl<op and any(hi>=band and cl<band for band in (bb['upper_2_1'],bb['upper_3']))
        else:rejected=cl>op and any(lo<=band and cl>band for band in (bb['lower_2_1'],bb['lower_3']))
        if not rejected:out['reason']='M1_BOLLINGER_BELUM_ADA_PENOLAKAN';return out
        out.update(signal=side,reason='SINYAL_TERPENUHI_BUKAN_IZIN_ORDER',
                   symbol=symbol,h1_time=a[-1][0],m5_time=b[-1][0],m1_time=c[-1][0],
                   signal_id=f'ENTRY2:{symbol.upper()}:{side}:{a[-1][0]}:{c[-1][0]}')
    except (ValueError,TypeError,OverflowError,InvalidOperation,ZeroDivisionError) as e:
        out['reason']=str(e) if isinstance(e,ValueError) else 'DATA_STRATEGI_TIDAK_VALID'
    return out
