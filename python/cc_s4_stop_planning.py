"""Kalkulator SL untuk pengujian murni. Tidak memanggil broker.

Tick value harus dalam mata uang akun per lot per tick dan disediakan broker.
Ini bukan jaminan risiko/keuntungan nyata: biaya, gap, conversion, stop/freeze
level dan slippage perlu verifikasi/recheck di broker sebelum integrasi.
"""
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_FLOOR
from cc_s4_money import initial_stop_budget, trailing_target


def _number(value, zero=False):
    if isinstance(value,bool):raise ValueError('ANGKA_INVALID')
    try:x=Decimal(str(value))
    except (ValueError,InvalidOperation):raise ValueError('ANGKA_INVALID')
    if not x.is_finite() or x < 0 or (not zero and x == 0):raise ValueError('ANGKA_INVALID')
    return x


def _inputs(*,side,lot,lot_min,lot_max,lot_step,tick_size,tick_value,
            bid,ask,point,stops_points,cost_estimate):
    if side not in ('BUY','SELL'):raise ValueError('SIDE_INVALID')
    d={k:_number(v,zero=k in ('stops_points','cost_estimate')) for k,v in
       dict(lot=lot,lot_min=lot_min,lot_max=lot_max,lot_step=lot_step,tick_size=tick_size,
            tick_value=tick_value,bid=bid,ask=ask,point=point,stops_points=stops_points,
            cost_estimate=cost_estimate).items()}
    if d['lot_min']>d['lot_max'] or not d['lot_min']<=d['lot']<=d['lot_max'] or (d['lot']-d['lot_min'])%d['lot_step']!=0:raise ValueError('LOT_TIDAK_SESUAI_BROKER')
    if d['bid']>d['ask']:raise ValueError('HARGA_INVALID')
    d['side']=side
    return d


def _ceil_tick(value,tick):return (value/tick).to_integral_value(rounding=ROUND_CEILING)*tick
def _floor_tick(value,tick):return (value/tick).to_integral_value(rounding=ROUND_FLOOR)*tick


def _valid_stop(d,stop):
    if stop<=0:return False
    dist=d['point']*d['stops_points']
    if d['side']=='BUY':return stop<d['bid'] and d['bid']-stop>=dist
    return stop>d['ask'] and stop-d['ask']>=dist


def initial_sl_plan(*,currency,side,lot,lot_min,lot_max,lot_step,tick_size,tick_value,
                    bid,ask,point,stops_points,cost_estimate):
    """Hanya rencana harga stop, jangan anggap SL terpasang di broker."""
    try:
        d=_inputs(side=side,lot=lot,lot_min=lot_min,lot_max=lot_max,lot_step=lot_step,
                  tick_size=tick_size,tick_value=tick_value,bid=bid,ask=ask,point=point,
                  stops_points=stops_points,cost_estimate=cost_estimate)
        budget=initial_stop_budget(currency)
        if budget<=d['cost_estimate']:raise ValueError('BIAYA_MELEBIHI_BUDGET')
        entry=d['ask'] if side=='BUY' else d['bid']
        distance=(budget-d['cost_estimate'])*d['tick_size']/(d['tick_value']*d['lot'])
        raw=entry-distance if side=='BUY' else entry+distance
        stop=_ceil_tick(raw,d['tick_size']) if side=='BUY' else _floor_tick(raw,d['tick_size'])
        if not _valid_stop(d,stop):raise ValueError('STOP_TIDAK_VALID_UNTUK_HARGA_ATAU_BROKER')
        expected_loss=abs(entry-stop)/d['tick_size']*d['tick_value']*d['lot']+d['cost_estimate']
        if expected_loss>budget:raise ValueError('BUDGET_TERLEWATI')
        return {'ok':True,'sl':stop,'tp':None,'entry_quote':entry,'expected_loss':expected_loss,'allow_live':False,'reason':'RENCANA_SAJA'}
    except (ValueError,TypeError,InvalidOperation,OverflowError,ZeroDivisionError):
        return {'ok':False,'sl':None,'tp':None,'allow_live':False,'reason':'SL_ATAU_SPESIFIKASI_TIDAK_VALID'}


def trailing_sl_plan(*,currency,side,lot,lot_min,lot_max,lot_step,tick_size,tick_value,
                     bid,ask,point,stops_points,cost_estimate,entry,existing_sl,
                     floating_profit,previous_target=None):
    """Rencana trailing saja. Tidak pernah memperlebar existing_sl."""
    try:
        d=_inputs(side=side,lot=lot,lot_min=lot_min,lot_max=lot_max,lot_step=lot_step,
                  tick_size=tick_size,tick_value=tick_value,bid=bid,ask=ask,point=point,
                  stops_points=stops_points,cost_estimate=cost_estimate)
        entry=_number(entry);existing=_number(existing_sl)
        target=trailing_target(floating_profit,currency,previous_target)
        if target is None:return {'ok':True,'modify':False,'target':None,'sl':existing,'allow_live':False,'reason':'BELUM_TRAILING'}
        offset=(target+d['cost_estimate'])*d['tick_size']/(d['tick_value']*d['lot'])
        raw=entry+offset if side=='BUY' else entry-offset
        stop=_ceil_tick(raw,d['tick_size']) if side=='BUY' else _floor_tick(raw,d['tick_size'])
        if (side=='BUY' and stop<=existing) or (side=='SELL' and stop>=existing):
            return {'ok':True,'modify':False,'target':target,'sl':existing,'allow_live':False,'reason':'STOP_SUDAH_LEBIH_BAIK'}
        if not _valid_stop(d,stop):raise ValueError('STOP_TIDAK_VALID_UNTUK_HARGA_ATAU_BROKER')
        return {'ok':True,'modify':True,'target':target,'sl':stop,'allow_live':False,'reason':'RENCANA_SAJA'}
    except (ValueError,TypeError,InvalidOperation,OverflowError,ZeroDivisionError):
        return {'ok':False,'modify':False,'sl':None,'allow_live':False,'reason':'TRAILING_ATAU_SPESIFIKASI_TIDAK_VALID'}
