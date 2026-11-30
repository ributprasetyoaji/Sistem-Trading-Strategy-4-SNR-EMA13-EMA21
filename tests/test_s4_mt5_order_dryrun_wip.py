import sys
from pathlib import Path
from types import SimpleNamespace as N
from copy import deepcopy
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
from cc_s4_mt5_order_dryrun import inspect_order_demo

class Demo:
    ACCOUNT_TRADE_MODE_DEMO=0;ACCOUNT_MARGIN_MODE_RETAIL_HEDGING=2;SYMBOL_TRADE_MODE_FULL=4
    ORDER_TYPE_BUY=0;ORDER_TYPE_SELL=1;TRADE_ACTION_DEAL=1;ORDER_TIME_GTC=0
    ORDER_FILLING_IOC=1;ORDER_FILLING_FOK=0;ORDER_FILLING_RETURN=2
    def __init__(self):
        self.terminal=N(connected=True,trade_allowed=True,tradeapi_disabled=False)
        self.account=N(login=123,server='Demo',currency='USD',equity=277.78,margin_free=250,trade_mode=0,margin_mode=2,trade_allowed=True,trade_expert=True)
        self.info=N(trade_mode=4,volume_min=.01,volume_max=100,volume_step=.01,trade_tick_size=.01,trade_tick_value_loss=1,point=.01,trade_stops_level=10,trade_freeze_level=0)
        self.tick=N(bid=2000.,ask=2000.2,time=1000);self.positions=[];self.orders=[];self.requests=[];self.profit=-14.93;self.margin=20
    def terminal_info(self):return self.terminal
    def account_info(self):return self.account
    def positions_get(self):return self.positions
    def orders_get(self):return self.orders
    def symbol_info(self,s):return self.info
    def symbol_info_tick(self,s):return self.tick
    def order_calc_profit(self,*args):return self.profit
    def order_calc_margin(self,*args):return self.margin
    def order_check(self,req):self.requests.append(deepcopy(req));return N(retcode=0)
    def order_send(self,*args):raise AssertionError('order_send is forbidden')

def run(m,**changes):
    args=dict(symbol='XAUUSD',side='BUY',lot='0.01',cost_estimate='0.07',magic=8455001,now=1001);args.update(changes)
    return inspect_order_demo(m,**args)

@pytest.mark.parametrize('side',['BUY','SELL'])
def test_dryrun_request_has_sl_and_no_tp_but_never_sends(side):
    m=Demo();r=run(m,side=side)
    assert r['ok'] and not r['order_sent'] and not r['allow_live'] and not r['entry_enabled']
    req=m.requests[-1];assert req['sl']>0 and req['tp']==0 and req['symbol']=='XAUUSD'
    assert req['type']==(m.ORDER_TYPE_BUY if side=='BUY' else m.ORDER_TYPE_SELL)
    assert r['estimated_loss']=='15.00'

@pytest.mark.parametrize('change',[lambda m:setattr(m.account,'trade_mode',2),lambda m:setattr(m.account,'margin_mode',0),
 lambda m:setattr(m.terminal,'connected',False),lambda m:setattr(m.info,'volume_min',.05),
 lambda m:setattr(m.tick,'time',900),lambda m:setattr(m.info,'trade_tick_value_loss',0)])
def test_wrong_mode_disconnected_bad_lot_stale_or_unknown_spec_block(change):
    m=Demo();change(m);assert not run(m)['ok'] and not m.requests

def test_existing_position_pending_order_and_unknown_snapshots_block():
    m=Demo();m.positions=[N(ticket=10,identifier=10,symbol='XAUUSD',magic=0)]
    assert not run(m)['ok'] and not m.requests
    m=Demo();m.orders=[N(symbol='xauusd')];assert not run(m)['ok'] and not m.requests
    m=Demo();m.orders_get=lambda:None;assert not run(m)['ok'] and not m.requests
    m=Demo();m.positions_get=lambda:None;assert not run(m)['ok'] and not m.requests

@pytest.mark.parametrize('field,value',[('profit',None),('profit',-16),('profit',1),('profit',float('nan')),('margin',None),('margin',1000)])
def test_unknown_or_excess_risk_margin_fails_closed(field,value):
    m=Demo();setattr(m,field,value);assert not run(m)['ok'] and not m.requests

def test_order_check_rejection_and_success_alternative_filling():
    m=Demo();m.order_check=lambda req:N(retcode=10030)
    assert not run(m)['ok']
    m=Demo()
    def check(req):m.requests.append(deepcopy(req));return N(retcode=0 if req['type_filling']==m.ORDER_FILLING_FOK else 10030)
    m.order_check=check;r=run(m);assert r['ok'] and len(m.requests)==2 and r['request_preview']['type_filling']==m.ORDER_FILLING_FOK

def test_wrong_account_or_permissions_changed_after_precheck_blocks():
    m=Demo();orig=m.account_info;counter=[0]
    def acc():
        counter[0]+=1
        if counter[0]>=4:m.account.login=456
        return orig()
    m.account_info=acc
    assert not run(m)['ok']

def test_invalid_cost_magic_and_side_never_checked():
    for kw in ({'cost_estimate':None},{'cost_estimate':-1},{'cost_estimate':True},{'magic':True},{'side':'HOLD'}):
        m=Demo();assert not run(m,**kw)['ok'] and not m.requests

def test_mt5_exception_and_missing_constant_fail_closed():
    m=Demo();m.order_check=lambda req:(_ for _ in ()).throw(RuntimeError('API error'))
    assert not run(m)['ok']
    m=Demo();m.ORDER_TYPE_BUY=None;assert not run(m)['ok']
