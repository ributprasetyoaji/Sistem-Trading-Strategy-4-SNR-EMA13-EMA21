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


def signal_mt5(side='SELL'):
    from test_s4_candidate_preparation import samples,NOW
    m=FakeMT5();m.TIMEFRAME_H1=16385;m.TIMEFRAME_M5=5;m.TIMEFRAME_M1=1
    m.tick.time=NOW
    h,m5,m1=samples(side);data={m.TIMEFRAME_H1:h,m.TIMEFRAME_M5:m5,m.TIMEFRAME_M1:m1}
    m.rate_calls=[]
    def get(sym,tf,start,count):
        m.rate_calls.append((sym,tf,start,count));return deepcopy(data[tf])
    m.copy_rates_from_pos=get
    return m,NOW

@pytest.mark.parametrize('side',['BUY','SELL'])
def test_signal_shadow_reads_mt5_samples_no_orders(side):
    from cc_s4_mt5_demo_preflight import inspect_demo_signal
    m,now=signal_mt5(side);r=inspect_demo_signal(m,'XAUUSD','0.01',now=now)
    assert r['signal']==side and not r['entry_enabled'] and not r['allow_live']
    assert [x[3] for x in m.rate_calls]==[250,250,160]
    assert r['reason']=='KANDIDAT_SAJA_BELUM_BOLEH_ORDER'

def test_signal_shadow_real_account_and_unknown_positions_do_not_read_rates():
    from cc_s4_mt5_demo_preflight import inspect_demo_signal
    m,now=signal_mt5();m.account.trade_mode=2
    r=inspect_demo_signal(m,'XAUUSD','0.01',now=now)
    assert not m.rate_calls and r['signal'] is None and r['reason']=='PRECHECK_MT5_TIDAK_LULUS'
    m,now=signal_mt5();m.positions_get=lambda:None
    r=inspect_demo_signal(m,'XAUUSD','0.01',now=now)
    assert not m.rate_calls and not r['entry_enabled']

def test_signal_shadow_missing_stale_or_short_history_never_produces_signal():
    from cc_s4_mt5_demo_preflight import inspect_demo_signal
    from test_s4_candidate_preparation import samples
    m,now=signal_mt5();m.copy_rates_from_pos=lambda *args:None
    assert inspect_demo_signal(m,'XAUUSD','0.01',now=now)['reason']=='DATA_MT5_TIDAK_TERSEDIA_ATAU_TIDAK_VALID'
    m,now=signal_mt5();h,m5,m1=samples('SELL')
    for field in m1:m1[field]=m1[field][:-1]
    data={m.TIMEFRAME_H1:h,m.TIMEFRAME_M5:m5,m.TIMEFRAME_M1:m1}
    m.copy_rates_from_pos=lambda sym,tf,start,count:data[tf]
    r=inspect_demo_signal(m,'XAUUSD','0.01',now=now)
    assert r['signal'] is None and not r['entry_enabled']
    for field in h:h[field]=h[field][-100:]
    assert inspect_demo_signal(m,'XAUUSD','0.01',now=now)['signal'] is None
