import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import cc_s4_mt5_demo_gateway as G
import cc_s4_mt5_demo_manager as M
from cc_s4_mt5_demo_runtime import ExperimentalDemoRuntime
from test_s4_mt5_demo_manager_wip import ManagedStub,news
from test_s4_mt5_demo_gateway_wip import inputs
from test_s4_candidate_preparation import NOW

@pytest.fixture(autouse=True)
def fake_gates(monkeypatch):
    monkeypatch.setattr(M.time,'time',lambda:NOW)
    monkeypatch.setattr(M,'MANAGEMENT_DEMO_VERIFIED',True)
    monkeypatch.setattr(G,'MT5_DEMO_MANAGEMENT_VERIFIED',True)

def test_demo_stub_full_entry_then_news_close_in_runtime(tmp_path):
    _,a=inputs(tmp_path);m=ManagedStub();r=ExperimentalDemoRuntime(m,enabled=True)
    first=r.cycle(**a);assert first['entry']['ok'] and len(m.positions)==1
    p=m.positions[0];p.profit=0.;p.swap=0.
    news(a);a['pairs'][0]['enabled']=False
    second=r.cycle(**a)
    assert second['management'][0]['ok'] and not m.positions
    assert second['entry']['reason']=='TIDAK_ADA_KANDIDAT_VALID'

def test_runtime_does_not_retry_uncertain_news_close_and_blocks_entry(tmp_path):
    _,a=inputs(tmp_path);m=ManagedStub();r=ExperimentalDemoRuntime(m,enabled=True)
    assert r.cycle(**a)['entry']['ok'];p=m.positions[0];p.profit=0.;p.swap=0.
    news(a);m.manage_behavior='timeout'
    first=r.cycle(**a);assert first['error']=='MANAJEMEN_BELUM_SELESAI'
    assert first['entry'] is None and len(m.actions)==1
    m.manage_behavior='ok';second=r.cycle(**a)
    assert second['error']=='MANAJEMEN_BELUM_SELESAI' and len(m.actions)==1

def test_runtime_defaults_off_and_does_not_mutate(tmp_path):
    _,a=inputs(tmp_path);m=ManagedStub()
    r=ExperimentalDemoRuntime(m).cycle(**a)
    assert r['error']=='DEMO_RUNTIME_NONAKTIF' and m.sent==0 and not m.actions


def test_uncertain_ticket_does_not_prevent_news_close_other_known_ticket(tmp_path):
    from types import SimpleNamespace as N
    _,a=inputs(tmp_path);m=ManagedStub();j=a['journal'];magic=8455001
    first={'ticket':42,'symbol':'XAUUSD','magic':magic,'identifier':99};second={'ticket':43,'symbol':'EURUSD','magic':magic,'identifier':100}
    assert j.reserve('s1','XAUUSD',[])['ok'];assert j.mark_attempted('s1')['ok'];assert j.confirm_open_demo_checked('s1',42,[first],position_id=99,open_volume='0.01')['ok']
    assert j.reserve('s2','EURUSD',[first])['ok'];assert j.mark_attempted('s2')['ok'];assert j.confirm_open_demo_checked('s2',43,[first,second],position_id=100,open_volume='0.01')['ok']
    a['pairs'].append({'canonical':'EURUSD','symbol':'EURUSD','enabled':False,'currencies':['USD'],'cost_estimate':'0.07'})
    a['schedule_snapshot']['data']['weekend'].append({'symbol':'EURUSD','always_open':True,'close_day':0,'close_time':'00:00','open_day':0,'open_time':'00:00'})
    news(a)
    for t,s,i in ((42,'XAUUSD',99),(43,'EURUSD',100)):
        m.positions.append(N(ticket=t,identifier=i,symbol=s,magic=magic,type=1,volume=.01,sl=2014.93,tp=0.,price_open=2000.,profit=0.,swap=0.,time=NOW-3600))
    assert j.begin_management('s1',42,'CLOSE',[first,second])['ok']
    result=ExperimentalDemoRuntime(m,enabled=True).cycle(**a)
    assert result['error']=='MANAJEMEN_BELUM_SELESAI' and result['entry'] is None
    assert result['management'][0]['reason']=='AKSI_TICKET_BELUM_TERREKONSILIASI'
    assert result['management'][1]['reason']=='CLOSE_DEMO_TERVERIFIKASI_TERBATAS'
    assert [p.ticket for p in m.positions]==[42] and [x['position'] for x in m.actions]==[43]
