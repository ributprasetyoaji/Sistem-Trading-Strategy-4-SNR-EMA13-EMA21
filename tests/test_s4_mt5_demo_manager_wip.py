import sys
from pathlib import Path
from datetime import datetime,timedelta,timezone
from types import SimpleNamespace as N
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
from cc_s4_mt5_demo_manager import ExperimentalDemoManager
from cc_s4_mt5_demo_gateway import ExperimentalDemoGateway
from cc_s4_demo_order_journal import DemoJournal
from test_s4_mt5_demo_gateway_wip import Stub,inputs
from test_s4_candidate_preparation import NOW
import cc_s4_mt5_demo_manager as M
import cc_s4_mt5_demo_gateway as G
WIB=timezone(timedelta(hours=7))

@pytest.fixture(autouse=True)
def gates(monkeypatch):
    monkeypatch.setattr(M.time,'time',lambda:NOW)
    monkeypatch.setattr(M,'MANAGEMENT_DEMO_VERIFIED',True)
    monkeypatch.setattr(G,'MT5_DEMO_MANAGEMENT_VERIFIED',True)

class ManagedStub(Stub):
    TRADE_ACTION_SLTP=6;POSITION_TYPE_BUY=0;POSITION_TYPE_SELL=1
    def __init__(self):
        super().__init__();self.manage_behavior='ok';self.close_deals=[];self.actions=[]
    def positions_get(self,**kwargs):
        return tuple(p for p in self.positions if not kwargs or p.ticket==kwargs.get('ticket'))
    def order_send(self,req):
        if 'position' not in req:return super().order_send(req)
        self.actions.append(dict(req))
        p=next(x for x in self.positions if x.ticket==req['position'])
        if req['action']==self.TRADE_ACTION_SLTP:
            p.sl=req['sl']
        else:
            self.positions.remove(p)
            self.close_deals=[N(position_id=p.identifier,symbol=p.symbol,magic=req['magic'],type=req['type'],volume=p.volume)]
        if self.manage_behavior=='timeout':raise TimeoutError('unknown')
        if self.manage_behavior=='reject':return N(retcode=10006,deal=0)
        return N(retcode=self.TRADE_RETCODE_DONE,deal=88)
    def history_deals_get(self,**kwargs):
        return self.close_deals if kwargs.get('ticket')==88 else self.deals

def opened(tmp):
    _,a=inputs(tmp);m=ManagedStub();r=ExperimentalDemoGateway(m,enabled=True).submit(**a)
    assert r['ok'];p=m.positions[0];p.profit=0.;p.swap=0.
    return m,a,p

def run(m,a,ticket=42):
    return ExperimentalDemoManager(m,enabled=True).manage(now=a['now'],ticket=ticket,pairs=a['pairs'],schedule_snapshot=a['schedule_snapshot'],journal=a['journal'])

def news(a):
    t=datetime.fromtimestamp(NOW+1800,WIB)
    a['schedule_snapshot']['data']['news']['events']=[{'date':t.strftime('%Y-%m-%d'),'time':t.strftime('%H:%M'),'currency':'USD','title':'FIKTIF'}]

def test_manager_default_and_hard_interlock_never_sends(tmp_path,monkeypatch):
    m,a,p=opened(tmp_path)
    r=ExperimentalDemoManager(m).manage(now=a['now'],ticket=42,pairs=a['pairs'],schedule_snapshot=a['schedule_snapshot'],journal=a['journal'])
    assert r['reason']=='MANAGER_NONAKTIF' and not m.actions
    monkeypatch.setattr(M,'MANAGEMENT_DEMO_VERIFIED',False)
    r=run(m,a);assert r['reason']=='MANAJEMEN_MT5_BELUM_SIAP' and not m.actions

def test_demo_stub_trails_verified_s4_only_even_if_pair_off(tmp_path):
    m,a,p=opened(tmp_path);p.profit=15.;m.tick.bid=1980.;m.tick.ask=1980.2;a['pairs'][0]['enabled']=False
    manual=N(ticket=5,identifier=5,symbol='XAUUSD',magic=0,sl=1800.,tp=0.,volume=.01,type=0);m.positions.append(manual)
    old=p.sl;r=run(m,a)
    assert r['ok'] and r['reason']=='TRAIL_DEMO_TERVERIFIKASI_TERBATAS' and p.sl<old
    assert manual.sl==1800 and m.actions[0]['position']==42
    assert run(m,a,ticket=5)['reason']=='KEPEMILIKAN_BELUM_TERVERIFIKASI'

def test_news_close_only_owned_pair_even_if_switch_off_and_daily_not_consulted(tmp_path):
    m,a,p=opened(tmp_path);news(a);a['pairs'][0]['enabled']=False
    manual=N(ticket=5,identifier=5,symbol='XAUUSD',magic=0,sl=1800.,tp=0.,volume=.01,type=0);m.positions.append(manual)
    r=run(m,a);assert r['ok'] and r['reason']=='CLOSE_DEMO_TERVERIFIKASI_TERBATAS'
    assert [p.ticket for p in m.positions]==[5] and m.actions[0]['position']==42
    assert run(m,a,ticket=5)['reason']=='KEPEMILIKAN_BELUM_TERVERIFIKASI'

@pytest.mark.parametrize('action',['trail','close'])
def test_timeout_after_broker_effect_never_retries_same_position(tmp_path,action):
    m,a,p=opened(tmp_path);m.manage_behavior='timeout'
    if action=='trail':p.profit=15.;m.tick.bid=1980.;m.tick.ask=1980.2
    else:news(a)
    r=run(m,a);assert not r['ok'] and r['attempted'] and len(m.actions)==1
    a['journal']=DemoJournal(tmp_path/'journal.sqlite','Demo','123',8455001)
    m.manage_behavior='ok';r=run(m,a)
    assert not r['ok'] and len(m.actions)==1
    assert not ExperimentalDemoGateway(m,enabled=True).submit(**a)['ok']

def test_real_mode_wrong_ticket_and_unknown_snapshot_never_sent(tmp_path):
    m,a,p=opened(tmp_path);news(a)
    m.account.trade_mode=2;assert not run(m,a)['ok'] and not m.actions
    m.account.trade_mode=0;p.magic=0;assert not run(m,a)['ok'] and not m.actions
    p.magic=8455001;original=m.positions_get;m.positions_get=lambda **kwargs:None
    assert not run(m,a)['ok'] and not m.actions;m.positions_get=original

def test_unknown_entry_does_not_prevent_news_close_known_position(tmp_path):
    m,a,p=opened(tmp_path);snap=[{'ticket':42,'symbol':'XAUUSD','magic':8455001,'identifier':99}]
    assert a['journal'].reserve('pending','EURUSD',snap)['ok']
    assert a['journal'].mark_attempted('pending')['ok']
    news(a);r=run(m,a)
    assert r['ok'] and not m.positions and len(m.actions)==1
    assert not ExperimentalDemoGateway(m,enabled=True).submit(**a)['ok']


def test_news_reconnect_after_block_end_closes_old_s4_not_new_position(tmp_path,monkeypatch):
    m,a,p=opened(tmp_path)
    # Broker reconnects long after event; the position existed before news.
    event=datetime.fromtimestamp(NOW+1800,WIB)
    a['schedule_snapshot']['data']['news']['events']=[{'date':event.strftime('%Y-%m-%d'),'time':event.strftime('%H:%M'),'currency':'USD','title':'FIKTIF'}]
    later=NOW+7200;a['now']=later;m.tick.time=later
    monkeypatch.setattr(M.time,'time',lambda:later)
    r=run(m,a);assert r['ok'] and r['reason']=='CLOSE_DEMO_TERVERIFIKASI_TERBATAS'


def test_missing_position_open_time_never_guesses_news_close(tmp_path):
    m,a,p=opened(tmp_path);news(a);p.time=None
    r=run(m,a);assert not r['ok'] and not r['attempted'] and not m.actions
