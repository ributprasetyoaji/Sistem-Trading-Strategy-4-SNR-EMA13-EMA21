import sys
from pathlib import Path
from types import SimpleNamespace as N
from copy import deepcopy
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'python'))
from cc_s4_mt5_demo_preflight import inspect_mt5


class FakeMT5:
    ACCOUNT_TRADE_MODE_DEMO = 0
    ACCOUNT_MARGIN_MODE_RETAIL_HEDGING = 2
    SYMBOL_TRADE_MODE_FULL = 4
    def __init__(self):
        self.terminal=N(connected=True,trade_allowed=True,tradeapi_disabled=False)
        self.account=N(trade_mode=0,margin_mode=2,trade_allowed=True,trade_expert=True,currency='USD',equity=277.78,login=12345678)
        self.info=N(trade_mode=4,volume_min=0.01,volume_max=10,volume_step=0.01,trade_tick_size=0.01,trade_tick_value_loss=1,point=0.01,trade_stops_level=0,trade_freeze_level=0)
        self.tick=N(bid=2300,ask=2300.1,time=1000)
        self.calls=[]
    def terminal_info(self):self.calls.append('terminal_info');return self.terminal
    def account_info(self):self.calls.append('account_info');return self.account
    def positions_get(self):self.calls.append('positions_get');return ()
    def symbol_info(self,s):self.calls.append('symbol_info');return self.info
    def symbol_info_tick(self,s):self.calls.append('symbol_info_tick');return self.tick
    def order_send(self,*a,**k):raise AssertionError('must never trade')


def inspect(mt5):return inspect_mt5(mt5,'XAUUSD','0.01',now=1001)

def test_demo_readonly_no_account_identity_or_trade_enable():
    mt5=FakeMT5();r=inspect(mt5)
    assert all(c['ok'] for c in [*r['account_checks'].values(),*r['symbol_checks'].values()])
    assert not r['entry_enabled'] and not r['ready_to_trade'] and '12345678' not in str(r)
    assert mt5.calls==['terminal_info','account_info','positions_get','symbol_info','symbol_info_tick']

@pytest.mark.parametrize('object_name,field,value,check',[
    ('account','trade_mode',2,'demo_only'),('account','trade_mode',None,'demo_only'),
    ('account','trade_mode',False,'demo_only'),('account','margin_mode',0,'hedging'),
    ('account','trade_allowed',False,'account_trading'),('account','trade_expert',False,'account_trading'),
    ('account','currency','EUR','currency'),('account','equity',0,'equity'),('account','equity',float('nan'),'equity'),
    ('terminal','connected',False,'connection'),('terminal','tradeapi_disabled',True,'terminal_trading'),
    ('terminal','tradeapi_disabled',None,'terminal_trading')])
def test_demo_gates_fail_closed(object_name,field,value,check):
    m=FakeMT5();setattr(getattr(m,object_name),field,value);r=inspect(m)
    assert not r['account_checks'][check]['ok'] and not r['entry_enabled']

@pytest.mark.parametrize('object_name,field,value,check',[
    ('info','volume_min',0.05,'volume'),('info','volume_step',0,'volume'),
    ('info','trade_mode',1,'trade_mode_full'),('info','trade_tick_value_loss',0,'stop_spec'),
    ('info','trade_freeze_level',None,'stop_spec'),('tick','time',900,'quote'),
    ('tick','time',1010,'quote'),('tick','ask',2299,'quote')])
def test_symbol_checks(object_name,field,value,check):
    m=FakeMT5();setattr(getattr(m,object_name),field,value);r=inspect(m)
    assert not r['symbol_checks'][check]['ok'] and not r['entry_enabled']

def test_unknown_position_and_api_failure_not_empty_list():
    m=FakeMT5();m.positions_get=lambda:None
    assert not inspect(m)['account_checks']['positions_snapshot']['ok']
    m.account_info=lambda: (_ for _ in ()).throw(RuntimeError('bad'))
    assert not inspect(m)['account_checks']['mt5_api']['ok']

def test_missing_mt5_data_or_constants_block():
    m=FakeMT5();m.terminal=None
    assert not inspect(m)['account_checks']['connection']['ok']
    m=FakeMT5();m.SYMBOL_TRADE_MODE_FULL=None;m.ACCOUNT_TRADE_MODE_DEMO=None
    r=inspect(m);assert not r['account_checks']['demo_only']['ok'] and not r['symbol_checks']['trade_mode_full']['ok']
