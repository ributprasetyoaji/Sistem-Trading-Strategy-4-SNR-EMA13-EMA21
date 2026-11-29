"""Experimental MT5 DEMO request pre-check; deliberately NEVER sends orders.

A successful `order_check` is neither an execution nor a guarantee of fill/SL.
No scheduler, daily ledger, strategy, news, ownership or concurrency integration.
Not connected to dashboard/engine; do not use output as permission to trade.
"""
import time
from decimal import Decimal, InvalidOperation
from cc_s4_money import initial_stop_budget
from cc_s4_stop_planning import initial_sl_plan
from cc_s4_mt5_demo_preflight import inspect_mt5
from cc_s4_mt5_snapshot import read_demo_snapshot


def _num(value, *, allow_zero=False, allow_negative=False):
    if isinstance(value, bool):raise ValueError('ANGKA_INVALID')
    try: v=Decimal(str(value))
    except (InvalidOperation, ValueError):raise ValueError('ANGKA_INVALID')
    if not v.is_finite() or (not allow_negative and v < 0) or (not allow_zero and v == 0):
        raise ValueError('ANGKA_INVALID')
    return v


def _constant(mt5,name):
    val=getattr(mt5,name,None)
    if type(val) is not int:raise ValueError('KONSTANTA_MT5_TIDAK_TERSEDIA')
    return val


def inspect_order_demo(mt5, *, symbol, side, lot, cost_estimate, magic, now=None):
    """Construct and check an illustrative MT5 demo request without sending.

    cost_estimate is required in account currency and includes estimated entry +
    exit costs. Returns no order permission. Account/price/position checks are
    not atomic with broker and must never be reused as a live authorization.
    """
    result={'ok':False,'order_sent':False,'entry_enabled':False,'allow_live':False,
            'reason':'PEMERIKSAAN_ORDER_BELUM_LULUS'}
    try:
        if side not in ('BUY','SELL') or type(magic) is not int or not 0 < magic <= 2**31-1:
            raise ValueError('SIDE_ATAU_MAGIC_INVALID')
        cost=_num(cost_estimate,allow_zero=True);volume=_num(lot)
        pre=inspect_mt5(mt5,symbol,lot,now=now)
        account_keys=('connection','demo_only','hedging','terminal_trading','account_trading','currency','equity','positions_snapshot')
        symbol_keys=('symbol','trade_mode_full','volume','quote','stop_spec')
        if not all(pre['account_checks'].get(k,{}).get('ok') is True for k in account_keys) or not all(pre['symbol_checks'].get(k,{}).get('ok') is True for k in symbol_keys):
            raise ValueError('PRECHECK_DEMO_GAGAL')
        snap=read_demo_snapshot(mt5)
        if not snap['ok']:raise ValueError('SNAPSHOT_AKUN_TIDAK_TERSEDIA')
        acc=snap['account'];currency=acc['currency']
        if any(p['symbol'].upper()==symbol.upper() for p in snap['positions']):
            raise ValueError('PAIR_SUDAH_MEMILIKI_POSISI')
        pending=mt5.orders_get()
        if pending is None:raise ValueError('PENDING_ORDER_TIDAK_TERSEDIA')
        for order in pending:
            sym=getattr(order,'symbol',None)
            if not isinstance(sym,str) or not sym:raise ValueError('PENDING_ORDER_INVALID')
            if sym.upper()==symbol.upper():raise ValueError('PAIR_MEMILIKI_PENDING_ORDER')
        si=mt5.symbol_info(symbol);tick=mt5.symbol_info_tick(symbol);a=mt5.account_info()
        if si is None or tick is None or a is None:raise ValueError('DATA_MT5_TIDAK_TERSEDIA')
        # Account must still be the demo account observed in the snapshot.
        if (str(getattr(a,'login',None)) != acc['login'] or getattr(a,'server',None)!=acc['server'] or
            getattr(a,'currency',None)!=currency or getattr(a,'trade_mode',None)!=_constant(mt5,'ACCOUNT_TRADE_MODE_DEMO') or
            getattr(a,'margin_mode',None)!=_constant(mt5,'ACCOUNT_MARGIN_MODE_RETAIL_HEDGING')):
            raise ValueError('IDENTITAS_AKUN_BERUBAH')
        bid=_num(getattr(tick,'bid',None));ask=_num(getattr(tick,'ask',None))
        timestamp=_num(getattr(tick,'time',None));current=_num(now if now is not None else time.time())
        if not Decimal('-2')<=current-timestamp<=Decimal('15'):raise ValueError('TICK_KEDALUWARSA')
        plan=initial_sl_plan(currency=currency,side=side,lot=str(volume),
            lot_min=si.volume_min,lot_max=si.volume_max,lot_step=si.volume_step,
            tick_size=si.trade_tick_size,tick_value=si.trade_tick_value_loss,
            bid=bid,ask=ask,point=si.point,stops_points=si.trade_stops_level,
            freeze_points=si.trade_freeze_level,cost_estimate=cost)
        if not plan['ok']:raise ValueError('SL_ATAU_LOT_TIDAK_VALID')
        order_type=_constant(mt5,'ORDER_TYPE_BUY' if side=='BUY' else 'ORDER_TYPE_SELL')
        price=plan['entry_quote'];stop=plan['sl']
        # Recalculate with MT5's instrument-specific profit model; do not assume
        # uniform contract size or tick value on broker products.
        raw_profit=mt5.order_calc_profit(order_type,symbol,float(volume),float(price),float(stop))
        profit=_num(raw_profit,allow_negative=True)
        if profit>=0 or -profit+cost>initial_stop_budget(currency):
            raise ValueError('ESTIMASI_RISIKO_MELEBIHI_BATAS')
        margin=_num(mt5.order_calc_margin(order_type,symbol,float(volume),float(price)),allow_zero=True)
        free=_num(getattr(a,'margin_free',None),allow_zero=True)
        if margin>free:raise ValueError('MARGIN_TIDAK_CUKUP')
        request={'action':_constant(mt5,'TRADE_ACTION_DEAL'),'symbol':symbol,
                 'volume':float(volume),'type':order_type,'price':float(price),'sl':float(stop),
                 'tp':0.0,'deviation':10,'magic':magic,'comment':'S4 DEMO CHECK ONLY',
                 'type_time':_constant(mt5,'ORDER_TIME_GTC')}
        checked=False
        for name in ('ORDER_FILLING_IOC','ORDER_FILLING_FOK','ORDER_FILLING_RETURN'):
            filling=getattr(mt5,name,None)
            if type(filling) is not int:continue
            trial={**request,'type_filling':filling}
            check=mt5.order_check(trial)
            if check is not None and type(getattr(check,'retcode',None)) is int and check.retcode==0:
                request=trial;checked=True;break
        if not checked:raise ValueError('ORDER_CHECK_DITOLAK')
        # Recheck identity after probing; this is still not an atomic snapshot.
        last=mt5.account_info()
        if last is None or str(getattr(last,'login',None))!=acc['login'] or getattr(last,'server',None)!=acc['server'] or getattr(last,'currency',None)!=currency or getattr(last,'trade_mode',None)!=_constant(mt5,'ACCOUNT_TRADE_MODE_DEMO') or getattr(last,'margin_mode',None)!=_constant(mt5,'ACCOUNT_MARGIN_MODE_RETAIL_HEDGING'):
            raise ValueError('IDENTITAS_AKUN_BERUBAH')
        result.update(ok=True,reason='ORDER_CHECK_SAJA_BUKAN_ENTRY',
                      request_preview=request,estimated_loss=str(-profit+cost),
                      margin=str(margin),currency=currency)
    except ValueError as e:
        result['reason']=str(e)
    except (TypeError,AttributeError,InvalidOperation,ArithmeticError,OverflowError):
        result['reason']='DATA_ATAU_PEMERIKSAAN_ORDER_TIDAK_VALID'
    except Exception:
        result['reason']='MT5_ERROR_PEMERIKSAAN_GAGAL'
    return result
