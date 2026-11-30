"""Read-only complete MT5 demo account/position snapshot; experimental.

Not used by engine or order path. Account and positions are read separately and
are NOT atomic; a later real order path must recheck and synchronize in context.
No fallback to SIM or empty positions on errors; no orders or account changes.
"""
import math
from cc_s4_demo_order_journal import _snapshot


def read_demo_snapshot(mt5):
    blocked={'ok':False,'reason':'MT5_DEMO_SNAPSHOT_INVALID','allow_live':False}
    try:
        demo=getattr(mt5,'ACCOUNT_TRADE_MODE_DEMO',None)
        hedge=getattr(mt5,'ACCOUNT_MARGIN_MODE_RETAIL_HEDGING',None)
        term=mt5.terminal_info(); first=mt5.account_info()
        if term is None or first is None or getattr(term,'connected',None) is not True:
            return blocked
        if type(demo) is not int or type(hedge) is not int:
            return blocked
        if type(getattr(first,'trade_mode',None)) is not int or first.trade_mode != demo:
            return blocked
        if type(getattr(first,'margin_mode',None)) is not int or first.margin_mode != hedge:
            return blocked
        if type(getattr(first,'login',None)) is not int or first.login <= 0:
            return blocked
        if not isinstance(getattr(first,'server',None),str) or not first.server.strip():
            return blocked
        if first.currency not in ('IDR','USD'):
            return blocked
        if isinstance(first.equity,bool) or not math.isfinite(float(first.equity)) or float(first.equity)<=0:
            return blocked
        raw=mt5.positions_get()
        if raw is None:
            return blocked
        positions=[]
        for item in raw:
            ticket=getattr(item,'ticket',None);magic=getattr(item,'magic',None);identifier=getattr(item,'identifier',None)
            if type(ticket) is not int or type(magic) is not int or type(identifier) is not int:
                return blocked
            positions.append({'ticket':ticket,'symbol':getattr(item,'symbol',None),'magic':magic,'identifier':identifier})
        _snapshot(positions)
        last=mt5.account_info(); term2=mt5.terminal_info()
        if last is None or term2 is None or getattr(term2,'connected',None) is not True:
            return blocked
        if any(getattr(first,key,None)!=getattr(last,key,None) for key in ('server','login','currency','trade_mode','margin_mode')):
            return blocked
        if isinstance(last.equity,bool) or not math.isfinite(float(last.equity)) or float(last.equity)<=0:
            return blocked
        return {'ok':True,'reason':'SNAPSHOT_DEMO_BACA_SAJA','allow_live':False,
                'account':{'server':first.server.strip(),'login':str(first.login),'currency':first.currency,'equity':last.equity},
                'positions':positions}
    except Exception:
        return blocked
