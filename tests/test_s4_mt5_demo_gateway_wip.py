import sys
from pathlib import Path
from types import SimpleNamespace as N
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
from cc_s4_mt5_demo_gateway import ExperimentalDemoGateway
from test_s4_mt5_shadow_cycle_wip import setup,Market
from test_s4_candidate_preparation import NOW
import cc_s4_mt5_demo_gateway as G

@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(G.time,'time',lambda:NOW)
    # Only synthetic tests bypass the hard interlock, never production config.
    monkeypatch.setattr(G,'MT5_DEMO_MANAGEMENT_VERIFIED',True)
from cc_s4_demo_order_journal import DemoJournal

class Stub(Market):
    TRADE_RETCODE_DONE=10009
    def __init__(self):
        super().__init__();self.sent=0;self.behavior='ok';self.deals=[]
    def order_send(self,req):
        self.sent+=1
        if self.behavior=='reject':return N(retcode=10006,deal=0)
        ticket=42;sl=0 if self.behavior=='no_sl' else req['sl']
        volume=req['volume']/2 if self.behavior=='partial' else req['volume']
        self.positions.append(N(ticket=ticket,identifier=99,symbol=req['symbol'],magic=req['magic'],type=req['type'],volume=volume,sl=sl,tp=req['tp'],price_open=req['price'],time=NOW))
        self.deals=[N(position_id=99,symbol=req['symbol'],magic=req['magic'],type=req['type'],volume=volume)]
        if self.behavior=='timeout':raise TimeoutError('unknown')
        return N(retcode=self.TRADE_RETCODE_DONE,deal=77)
    def history_deals_get(self,**kw):return self.deals

def inputs(tmp):
    _,a=setup(tmp);return Stub(),a

def test_disabled_by_default_without_any_calls(tmp_path):
    class NoCalls:
        def __getattr__(self,x):raise AssertionError(x)
    _,a=setup(tmp_path);r=ExperimentalDemoGateway(NoCalls()).submit(**a)
    assert r['reason']=='DEMO_GATEWAY_NONAKTIF' and not r['order_attempted']

def test_demo_stub_sends_once_and_verifies_deal_ticket_and_sl(tmp_path):
    m,a=inputs(tmp_path);g=ExperimentalDemoGateway(m,enabled=True);r=g.submit(**a)
    assert r['ok'] and r['ticket']==42 and m.sent==1 and r['order_attempted']
    assert r['symbol']=='XAUUSD' and r['sl']>0 and not r['allow_live']
    assert not g.submit(**a)['ok'] and m.sent==1

@pytest.mark.parametrize('behavior',['timeout','reject','no_sl','partial'])
def test_uncertain_or_unprotected_stops_and_does_not_retry_after_restart(tmp_path,behavior):
    m,a=inputs(tmp_path);m.behavior=behavior;g=ExperimentalDemoGateway(m,enabled=True)
    r=g.submit(**a);assert not r['ok'] and r['order_attempted'] and m.sent==1
    a['journal']=DemoJournal(tmp_path/'journal.sqlite','Demo','123',8455001)
    m.behavior='ok';r2=ExperimentalDemoGateway(m,enabled=True).submit(**a)
    assert not r2['ok'] and r2['reason']=='ORDER_BELUM_TERREKONSILIASI' and m.sent==1

def test_real_account_disconnected_unconfirmed_news_all_block_before_sending(tmp_path):
    m,a=inputs(tmp_path);m.account.trade_mode=2
    assert not ExperimentalDemoGateway(m,enabled=True).submit(**a)['ok'] and m.sent==0
    m.account.trade_mode=0;m.terminal.connected=False
    assert not ExperimentalDemoGateway(m,enabled=True).submit(**a)['ok'] and m.sent==0
    m.terminal.connected=True;a['schedule_snapshot']['news_confirmed']=False
    assert not ExperimentalDemoGateway(m,enabled=True).submit(**a)['ok'] and m.sent==0

def test_manual_same_pair_and_daily_loss_block_before_sending(tmp_path):
    m,a=inputs(tmp_path);m.positions=[N(ticket=1,identifier=1,symbol='XAUUSD',magic=0)]
    assert not ExperimentalDemoGateway(m,enabled=True).submit(**a)['ok'] and m.sent==0
    m.positions=[];a['ledger'].check(server='Demo',login='123',currency='USD',equity=277.78,now=a['now']-1,connected=True)
    m.account.equity=232.78
    assert not ExperimentalDemoGateway(m,enabled=True).submit(**a)['ok'] and m.sent==0

def test_deal_or_position_missing_remains_unresolved(tmp_path):
    m,a=inputs(tmp_path);m.history_deals_get=lambda **kw:None
    r=ExperimentalDemoGateway(m,enabled=True).submit(**a)
    assert r['reason']=='DEAL_TIDAK_TERVERIFIKASI' and r['order_attempted'] and m.sent==1
    assert ExperimentalDemoGateway(m,enabled=True).submit(**a)['reason']=='ORDER_BELUM_TERREKONSILIASI'


def test_noncurrent_clock_and_missing_done_constant_block(tmp_path):
    m,a=inputs(tmp_path);a['now']-=10
    r=ExperimentalDemoGateway(m,enabled=True).submit(**a)
    assert r['reason']=='WAKTU_TIDAK_MUTAKHIR' and m.sent==0
    m,a=inputs(tmp_path/'other');m.TRADE_RETCODE_DONE=None
    r=ExperimentalDemoGateway(m,enabled=True).submit(**a)
    assert not r['ok'] and r['order_attempted'] and m.sent==1


def test_real_mode_switch_after_reservation_stops_before_send(tmp_path):
    m,a=inputs(tmp_path);orig=m.account_info;calls=[0]
    def switch():
        calls[0]+=1
        # Trigger at the final gate, after reservation and prechecks.
        if calls[0]>=10:m.account.trade_mode=2
        return orig()
    m.account_info=switch
    r=ExperimentalDemoGateway(m,enabled=True).submit(**a)
    assert not r['ok'] and m.sent==0


def test_hard_interlock_blocks_even_when_opted_in(tmp_path,monkeypatch):
    m,a=inputs(tmp_path);monkeypatch.setattr(G,'MT5_DEMO_MANAGEMENT_VERIFIED',False)
    r=ExperimentalDemoGateway(m,enabled=True).submit(**a)
    assert not r['ok'] and not r['order_attempted'] and m.sent==0
    assert r['reason']=='MANAJEMEN_MT5_BELUM_SIAP'
