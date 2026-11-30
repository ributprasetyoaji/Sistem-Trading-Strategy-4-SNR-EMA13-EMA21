"""Estimate Entry-2 stop prices using a supplied broker-profit calculator.

No MT5 orders, no authorization, and not wired to the runtime. Tests use fake
linear calculators. The caller must supply a contemporaneous verified account,
quote, volume/specification and order_calc_profit; real broker behavior and
slippage can differ. Initial risk uses supplied cost estimates; trailing
targets are gross, excluding fees and swap.
"""
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_FLOOR
from .entry2_rules import amount, stop_budget, trailing_target


def positive(x, *, zero=False):
    n=amount(x)
    if n<0 or (n==0 and not zero):raise ValueError('ANGKA_INVALID')
    return n


def _floor(x):return int(x.to_integral_value(rounding=ROUND_FLOOR))
def _ceil(x):return int(x.to_integral_value(rounding=ROUND_CEILING))


def _quote(side,bid,ask,tick,point,stops,freeze):
    if side not in ('BUY','SELL'):raise ValueError('SIDE_INVALID')
    bid=positive(bid);ask=positive(ask);tick=positive(tick);point=positive(point)
    stops=positive(stops,zero=True);freeze=positive(freeze,zero=True)
    if bid>ask:raise ValueError('QUOTE_INVALID')
    # At least one full tick away even when stops_level is zero.
    distance=max(tick,stops*point)
    bound=_floor((bid-distance)/tick) if side=='BUY' else _ceil((ask+distance)/tick)
    if bound<1:raise ValueError('TIDAK_ADA_HARGA_STOP')
    return bid,ask,tick,point,freeze,bound


def _calc(callback,side,symbol,volume,entry,stop):
    try:
        value=callback(side,symbol,float(volume),float(entry),float(stop))
        if value is None or isinstance(value,bool):raise ValueError()
        return amount(value)
    except Exception:raise ValueError('KALKULASI_PROFIT_TIDAK_TERSEDIA')


def initial_plan(*,side,symbol,currency,volume,bid,ask,tick_size,point,stops_points,estimated_commission,estimated_swap_pnl,calc_profit):
    """Most distant grid SL within estimated NET loss budget, or fail closed.

    estimated_commission is a nonnegative estimate of total opening and closing
    commission in account currency; estimated_swap_pnl is signed (negative is
    a debit). Neither may be missing. These are caller estimates, NOT verified
    broker charges or guaranteed future swap. Spread change, slippage, freeze
    and conversion can make the actual loss exceed the budget. Search assumes
    profit is monotonic as stop moves away from the entry.
    """
    try:
        if not isinstance(symbol,str) or not symbol or not callable(calc_profit):raise ValueError('INPUT_INVALID')
        volume=positive(volume);bid,ask,tick,point,freeze,bound=_quote(side,bid,ask,tick_size,point,stops_points,0)
        entry=ask if side=='BUY' else bid;budget=stop_budget(currency)
        commission=positive(estimated_commission,zero=True);swap=amount(estimated_swap_pnl)
        def gross_loss(distance):
            k=bound-distance if side=='BUY' else bound+distance
            if k<=0:raise ValueError('HARGA_STOP_INVALID')
            pnl=_calc(calc_profit,side,symbol,volume,entry,tick*k)
            if pnl>=0:raise ValueError('STOP_BUKAN_RUGI')
            return -pnl
        def loss(distance):return gross_loss(distance)+commission-swap
        near=loss(0)
        if near>budget:raise ValueError('STOP_MINIMUM_MELEBIHI_BUDGET')
        lo=0;hi=1;max_steps=min(bound-1,2_000_000_000) if side=='BUY' else 2_000_000_000
        while hi<=max_steps and loss(hi)<=budget:
            lo=hi;hi*=2
        if hi>max_steps:
            if loss(max_steps)<=budget:raise ValueError('BATAS_PENCARIAN_STOP')
            hi=max_steps
        while lo+1<hi:
            mid=(lo+hi)//2
            if loss(mid)<=budget:lo=mid
            else:hi=mid
        stop=tick*(bound-lo if side=='BUY' else bound+lo)
        final=loss(lo)
        if final<near or final>budget or loss(hi)<=budget:raise ValueError('KALKULASI_STOP_TIDAK_KONSISTEN')
        return {'ok':True,'sl':stop,'estimated_gross_loss':gross_loss(lo),'estimated_commission':commission,
                'estimated_swap_pnl':swap,'estimated_net_loss':final,'budget':budget,'order_allowed':False,'reason':'RENCANA_SAJA'}
    except (ValueError,TypeError,OverflowError,InvalidOperation,ZeroDivisionError) as e:
        return {'ok':False,'sl':None,'order_allowed':False,'reason':str(e) if isinstance(e,ValueError) else 'PERENCANAAN_SL_GAGAL'}


def trailing_plan(*,side,symbol,currency,volume,bid,ask,entry,existing_sl,tick_size,point,stops_points,freeze_points,floating_profit,calc_profit):
    """Gross target price for an existing position; cannot widen stop.

    Old and new stop must both be outside a conservative freeze range. This is
    a price proposal only; actual modify acceptance is broker-dependent.
    """
    try:
        if not isinstance(symbol,str) or not symbol or not callable(calc_profit):raise ValueError('INPUT_INVALID')
        volume=positive(volume);entry=positive(entry);existing=positive(existing_sl)
        bid,ask,tick,point,freeze,bound=_quote(side,bid,ask,tick_size,point,stops_points,freeze_points)
        target=trailing_target(floating_profit,currency)
        if target is None:return {'ok':True,'modify':False,'sl':existing,'reason':'BELUM_TRAILING','order_allowed':False}
        market=bid if side=='BUY' else ask
        if abs(market-existing)<=freeze*point:raise ValueError('SL_DI_DALAM_FREEZE')
        # At the most favorable legally placed stop, is target attainable?
        max_pnl=_calc(calc_profit,side,symbol,volume,entry,tick*bound)
        if max_pnl<target:raise ValueError('TARGET_DI_LUAR_STOP_LEVEL')
        if abs(market-tick*bound)<=freeze*point:raise ValueError('TARGET_DI_DALAM_FREEZE')
        # Search grid from entry toward current for the first target-achieving
        # stop; round toward better profit, never reduce an existing stop.
        start=_floor(entry/tick) if side=='BUY' else _ceil(entry/tick)
        distance=bound-start if side=='BUY' else start-bound
        if distance<0:raise ValueError('TARGET_TIDAK_TERJANGKAU')
        def pnl(d):return _calc(calc_profit,side,symbol,volume,entry,tick*(start+d if side=='BUY' else start-d))
        lo=0;hi=distance
        if pnl(0)>=target:hi=0
        else:
            while lo+1<hi:
                mid=(lo+hi)//2
                if pnl(mid)>=target:hi=mid
                else:lo=mid
        stop=tick*(start+hi if side=='BUY' else start-hi)
        got=pnl(hi)
        if got<target or got>max_pnl:raise ValueError('KALKULASI_STOP_TIDAK_KONSISTEN')
        if abs(market-stop)<=freeze*point:raise ValueError('TARGET_DI_DALAM_FREEZE')
        if (side=='BUY' and stop<=existing) or (side=='SELL' and stop>=existing):
            return {'ok':True,'modify':False,'sl':existing,'target':target,'reason':'SL_SUDAH_LEBIH_BAIK','order_allowed':False}
        return {'ok':True,'modify':True,'sl':stop,'target':target,'estimated_gross_profit':got,'reason':'RENCANA_SAJA','order_allowed':False}
    except (ValueError,TypeError,OverflowError,InvalidOperation,ZeroDivisionError) as e:
        return {'ok':False,'modify':False,'sl':None,'order_allowed':False,'reason':str(e) if isinstance(e,ValueError) else 'PERENCANAAN_TRAILING_GAGAL'}
