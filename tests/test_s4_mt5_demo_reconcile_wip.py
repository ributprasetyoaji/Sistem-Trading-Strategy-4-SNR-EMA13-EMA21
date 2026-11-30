import sys
from pathlib import Path
from types import SimpleNamespace as N
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
from cc_s4_mt5_demo_reconcile import reconcile_missing_demo
from test_s4_mt5_demo_gateway_wip import inputs,Stub

class HistoryStub(Stub):
    DEAL_ENTRY_IN=0;DEAL_ENTRY_OUT=1
    def __init__(self):super().__init__();self.history=[]
    def history_deals_get(self,**kwargs):
        if 'position' in kwargs:return self.history
        return super().history_deals_get(**kwargs)

def opened_then_closed(tmp):
    _,a=inputs(tmp);m=HistoryStub();j=a['journal'];p={'ticket':42,'symbol':'XAUUSD','magic':8455001,'identifier':99}
    assert j.reserve('s','XAUUSD',[])['ok'];assert j.mark_attempted('s')['ok']
    assert j.confirm_open_demo_checked('s',42,[p],position_id=99,open_volume='0.01')['ok']
    m.history=[N(ticket=1,time_msc=1000,entry=0,position_id=99,symbol='XAUUSD',magic=8455001,volume=.01),
               N(ticket=2,time_msc=2000,entry=1,position_id=99,symbol='XAUUSD',magic=0,volume=.01)]
    return m,a

def run(m,a):return reconcile_missing_demo(m,journal=a['journal'],enabled=True)

def test_broker_close_verified_by_full_history_frees_slot_but_not_same_signal(tmp_path):
    m,a=opened_then_closed(tmp_path);r=run(m,a)
    assert r['ok'] and r['closed']==[42] and not r['allow_live']
    assert a['journal'].reserve('s','XAUUSD',[])['reason']=='SINYAL_SUDAH_DIGUNAKAN'
    assert a['journal'].reserve('new','XAUUSD',[])['ok']

@pytest.mark.parametrize('change',[
 lambda h:h.pop(),lambda h:setattr(h[1],'volume',.005),lambda h:setattr(h[0],'magic',0),
 lambda h:setattr(h[1],'position_id',100),lambda h:setattr(h[1],'entry',2),
 lambda h:setattr(h[1],'time_msc',500),lambda h:setattr(h[1],'ticket',1)])
def test_bad_history_never_frees_slot(tmp_path,change):
    m,a=opened_then_closed(tmp_path);change(m.history)
    r=run(m,a);assert not r['ok'] and not r['closed'] and '42' in r['blocked']
    assert not a['journal'].reserve('new','EURUSD',[])['ok']

def test_partial_exits_sum_exactly_and_manual_close_magic_allowed(tmp_path):
    m,a=opened_then_closed(tmp_path);m.history[1].volume=.004
    m.history.append(N(ticket=3,time_msc=3000,entry=1,position_id=99,symbol='XAUUSD',magic=0,volume=.006))
    assert run(m,a)['closed']==[42]

def test_position_identifier_still_active_or_history_missing_blocks(tmp_path):
    m,a=opened_then_closed(tmp_path)
    m.positions=[N(ticket=43,identifier=99,symbol='XAUUSD',magic=8455001)]
    assert not run(m,a)['ok']
    m.positions=[];m.history=[];assert not run(m,a)['ok']

def test_unknown_pending_action_does_not_auto_resolve(tmp_path):
    m,a=opened_then_closed(tmp_path);j=a['journal'];pos=[{'ticket':42,'symbol':'XAUUSD','magic':8455001,'identifier':99}]
    assert j.begin_management('s',42,'CLOSE',pos)['ok']
    r=run(m,a);assert r['blocked']['42']=='AKSI_TICKET_BELUM_TERREKONSILIASI'
    assert not j.reserve('new','EURUSD',[])['ok']

def test_wrong_account_mode_and_disabled_are_closed(tmp_path):
    m,a=opened_then_closed(tmp_path)
    assert reconcile_missing_demo(m,journal=a['journal'])['reason']=='REKONSILIASI_NONAKTIF'
    m.account.trade_mode=2;assert not run(m,a)['ok']
