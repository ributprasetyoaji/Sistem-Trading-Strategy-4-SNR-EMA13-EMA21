"""Read-only diagnostic for a logged-in local MT5 terminal. NOT an order gate.

No strategy, credential collection, market-watch changes or trade operations.
Even a pass is not proof of readiness to trade. No account identity is returned.
"""
import argparse
import json
import math
import os
import time
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'python'))
from decimal import Decimal, InvalidOperation
from cc_s4_schedule import DashboardDraft, ScheduleStore, evaluate_pair_controls


def inspect(mt5, symbol, data_dir, now=None):
    """Take a partial, non-atomic diagnostic snapshot. Not a trade authority."""
    result={'diagnostic_only':True,'order_allowed':False,'entry_engine_implemented':False,
            'checks':{},'reason':'PEMERIKSAAN_BACA_SAJA'}
    checks=result['checks']
    try:
        if not isinstance(symbol,str) or not symbol or len(symbol)>32:raise ValueError('SIMBOL_INVALID')
        stamp=time.time() if now is None else now
        if isinstance(stamp,bool) or not math.isfinite(float(stamp)) or float(stamp)<=0:raise ValueError('WAKTU_INVALID')
        term=mt5.terminal_info(); account=mt5.account_info()
        if term is None or account is None:raise ValueError('AKUN_ATAU_TERMINAL_TIDAK_TERSEDIA')
        identity=(getattr(account,'server',None),getattr(account,'login',None),getattr(account,'trade_mode',None))
        checks['connected']=getattr(term,'connected',None) is True
        checks['terminal_trade_permission']=(getattr(term,'trade_allowed',None) is True and getattr(term,'tradeapi_disabled',None) is False)
        checks['account_trade_permission']=(getattr(account,'trade_allowed',None) is True and getattr(account,'trade_expert',None) is True)
        demo=getattr(mt5,'ACCOUNT_TRADE_MODE_DEMO',None);live=getattr(mt5,'ACCOUNT_TRADE_MODE_REAL',None)
        mode=getattr(account,'trade_mode',None)
        checks['account_mode']='DEMO' if type(mode) is int and type(demo) is int and mode==demo else ('LIVE' if type(mode) is int and type(live) is int and mode==live else 'LAIN_ATAU_TIDAK_DIKETAHUI')
        checks['live_explicit_authorization_available']=False
        positions=mt5.positions_get();pending=mt5.orders_get()
        checks['positions_available']=positions is not None
        checks['pending_orders_available']=pending is not None
        checks['pair_free_of_positions']=False if positions is None else not any(str(getattr(p,'symbol','')).upper()==symbol.upper() for p in positions)
        checks['pair_free_of_pending_orders']=False if pending is None else not any(str(getattr(p,'symbol','')).upper()==symbol.upper() for p in pending)
        info=mt5.symbol_info(symbol);tick=mt5.symbol_info_tick(symbol)
        checks['symbol_metadata_available']=info is not None
        full=getattr(mt5,'SYMBOL_TRADE_MODE_FULL',None);trade_mode=getattr(info,'trade_mode',None)
        checks['symbol_full_trade_mode']=type(full) is int and type(trade_mode) is int and full==trade_mode
        try:
            bid=Decimal(str(tick.bid));ask=Decimal(str(tick.ask));tt=Decimal(str(tick.time));current=Decimal(str(stamp))
            checks['tick_fresh_and_valid']=all(v.is_finite() for v in (bid,ask,tt,current)) and 0<bid<=ask and Decimal(0)<=current-tt<=Decimal(15)
        except (AttributeError,InvalidOperation,ValueError,TypeError,ArithmeticError):checks['tick_fresh_and_valid']=False
        try:
            values=[Decimal(str(getattr(info,k))) for k in ('trade_tick_size','point','trade_stops_level','trade_freeze_level')]
            checks['stop_metadata_available']=all(v.is_finite() for v in values) and values[0]>0 and values[1]>0 and values[2]>=0 and values[3]>=0
        except (AttributeError,InvalidOperation,ValueError,TypeError,ArithmeticError):checks['stop_metadata_available']=False
        cfg=DashboardDraft(os.path.join(data_dir,'dashboard_draft.json'))
        try:settings={'error':False,'data':cfg.snapshot()}
        except ValueError:settings={'error':True,'data':{}}
        schedule=ScheduleStore(os.path.join(data_dir,'s4_schedule.json')).snapshot()
        controls=evaluate_pair_controls(symbol=symbol,settings=settings,schedule=schedule,now=stamp,symbol_info=info)
        checks['filter_config_ready']=controls['config_ready']
        checks['filter_reason']=controls['reason']
        last=mt5.account_info();term_last=mt5.terminal_info()
        checks['account_stable_during_read']=(last is not None and term_last is not None and getattr(term_last,'connected',None) is True and identity==(getattr(last,'server',None),getattr(last,'login',None),getattr(last,'trade_mode',None)))
        checks['snapshot_is_atomic']=False
    except Exception as exc:
        result['reason']=str(exc) if isinstance(exc,ValueError) else 'PEMBACAAN_MT5_GAGAL'
    return result


def main():
    ap=argparse.ArgumentParser(description='Diagnostik MT5 baca-saja; tidak mengirim order.')
    ap.add_argument('symbol',help='Nama simbol persis sebagaimana muncul di MT5')
    ap.add_argument('--data-dir',default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),'data'))
    args=ap.parse_args()
    try:import MetaTrader5 as mt5
    except ImportError:
        print(json.dumps({'order_allowed':False,'reason':'MODUL_MT5_TIDAK_TERSEDIA'}));return 2
    if not mt5.initialize():
        print(json.dumps({'order_allowed':False,'reason':'MT5_TIDAK_TERHUBUNG'}));return 2
    try:print(json.dumps(inspect(mt5,args.symbol,args.data_dir),ensure_ascii=False,indent=2));return 0
    finally:mt5.shutdown()

if __name__=='__main__':raise SystemExit(main())
