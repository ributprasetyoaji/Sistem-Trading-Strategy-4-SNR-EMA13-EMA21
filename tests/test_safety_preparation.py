"""Tests of monitor-only improvements; never execute real orders."""
import multiprocessing
import sys
import time
from pathlib import Path
from types import SimpleNamespace as N

import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
from cc_s4_schedule import DashboardDraft, ScheduleStore
from cc_monitor_mt5 import Monitor
from test_monitor import FakeMT5
from test_active_filters import fixture,check


def _writer(kind, path, barrier, result, symbol):
    try:
        if kind=='settings':
            store=DashboardDraft(path); data=store.snapshot()
            data['pairs'][symbol]={'enabled':True,'lot':'0.01'}
            barrier.wait(10)
            store.save(data)
        else:
            store=ScheduleStore(path); snap=store.snapshot();data=snap['data']
            data['weekend']=[{'symbol':symbol,'always_open':True,'close_day':0,'close_time':'00:00','open_day':0,'open_time':'00:00'}]
            barrier.wait(10)
            store.save(data,snap['revision'])
        result.put('saved')
    except ValueError as e:result.put('conflict:'+str(e))
    except Exception as e:result.put('error:'+repr(e))


@pytest.mark.parametrize('kind',['settings','schedule'])
def test_real_parallel_processes_no_lost_update(tmp_path,kind):
    path=str(tmp_path/(kind+'.json'))
    ctx=multiprocessing.get_context('spawn');barrier=ctx.Barrier(2);q=ctx.Queue()
    ps=[ctx.Process(target=_writer,args=(kind,path,barrier,q,s)) for s in ['XAUUSD','BTCUSD']]
    for p in ps:p.start()
    results=[q.get(timeout=20) for _ in ps]
    for p in ps:p.join(20);assert p.exitcode==0
    assert sorted(r.split(':')[0] for r in results)==['conflict','saved'],results
    if kind=='settings': assert len(DashboardDraft(path).snapshot()['pairs'])==1
    else: assert ScheduleStore(path).snapshot()['revision']==1


@pytest.mark.parametrize('kind',['settings','schedule'])
def test_external_edit_and_deletion_are_not_overwritten(tmp_path,kind):
    path=tmp_path/(kind+'.json')
    if kind=='settings':
        store=DashboardDraft(path);data=store.snapshot();store.save(data)
        save=lambda:store.save(data)
    else:
        store=ScheduleStore(path);data=store.snapshot()['data'];store.save(data,0)
        save=lambda:store.save(data,1)
    path.unlink()
    with pytest.raises(ValueError,match='berubah'):save()
    assert not path.exists()


@pytest.mark.parametrize('lot,power,weekend',[('',True,True),('0.005',True,True),('0.01',False,True),('0.01',True,False)])
def test_news_warning_does_not_depend_on_entry_configuration(lot,power,weekend):
    args=fixture();args['settings']['data']['pairs']['XAUUSDM']['lot']=lot
    args['settings']['data']['power']=power
    if not weekend:args['schedule']['data']['weekend']=[]
    r=check(args,'2026-10-09','19:10:00')
    assert r['news_close_intent'] and r['news_close_warning']=='TUTUP_NEWS_PERLU_DITANGANI'
    assert not r['order_allowed']


def test_news_warning_never_implies_close_or_known_state_if_data_missing():
    a=fixture();a['schedule']['news_confirmed']=False
    r=check(a,'2026-10-09','19:10:00')
    assert r['news_close_warning']=='TIDAK_DIKETAHUI' and not r['news_close_intent'] and not r['order_allowed']
    a=fixture();a['settings']['data']['pairs']['XAUUSDM']['enabled']=False
    assert check(a,'2026-10-09','19:10:00')['news_close_warning']=='PAIR_OFF'


def test_live_stale_and_position_are_preliminary_blockers_only(tmp_path):
    api=FakeMT5();api.acc.trade_mode=2
    api.symbol_info=lambda _:N(volume_min=.01,volume_max=100,volume_step=.01,currency_base='XAU',currency_profit='USD')
    api.symbol_info_tick=lambda _:N(bid=2499,time=time.time()-300)
    s=Monitor(api,data_dir=str(tmp_path)).status();r=s['scanner'][0]
    assert {'LIVE_BELUM_DIIJINKAN','HARGA_LAMA_ATAU_TIDAK_TERSEDIA','SUDAH_ADA_POSISI_PAIR','STRATEGI_DAN_EKSEKUSI_BELUM_TERSEDIA'} <= set(r['preliminary_blockers'])
    assert r['controls']['order_allowed'] is False


def test_symbol_read_failure_distinguished_from_empty_list(tmp_path):
    api=FakeMT5();api.symbols_get=lambda:None
    s=Monitor(api,data_dir=str(tmp_path)).status()
    assert s['connected'] and not s['symbols_available'] and s['scanner']==[]
    api.symbols_get=lambda:[]
    s=Monitor(api,data_dir=str(tmp_path)).status()
    assert s['connected'] and s['symbols_available'] and s['scanner']==[]

@pytest.mark.parametrize('mode,expected',[(0,'DEMO'),(1,'CONTEST'),(2,'LIVE'),(99,'UNKNOWN'),(None,'UNKNOWN')])
def test_account_mode_not_misidentified(tmp_path,mode,expected):
    api=FakeMT5();api.acc.trade_mode=mode
    s=Monitor(api,data_dir=str(tmp_path)).status()
    assert s['connected'] and s['mode']==expected

@pytest.mark.parametrize('kind',['settings','schedule'])
def test_failed_atomic_replace_preserves_previous_file(tmp_path,monkeypatch,kind):
    import cc_s4_schedule as mod
    path=tmp_path/(kind+'.json')
    if kind=='settings':
        store=DashboardDraft(path);d=store.snapshot();store.save(d)
        d['power']=True;save=lambda:store.save(d)
    else:
        store=ScheduleStore(path);d=store.snapshot()['data'];store.save(d,0)
        d['weekend']=[{'symbol':'XAUUSD','always_open':True,'close_day':0,'close_time':'00:00','open_day':0,'open_time':'00:00'}]
        save=lambda:store.save(d,1)
    old=path.read_bytes()
    def fail(*_):raise OSError('simulated write failure')
    monkeypatch.setattr(mod.os,'replace',fail)
    with pytest.raises(OSError):save()
    assert path.read_bytes()==old
    assert not list(tmp_path.glob('.draft_*')) and not list(tmp_path.glob('.jadwal_*'))


def test_warning_boundaries_and_mapping_even_with_invalid_lot():
    a=fixture();a['settings']['data']['pairs']['XAUUSDM']['lot']=''
    for clock,expected in [('18:59:59',False),('19:00:00',True),('19:59:59',True),('20:00:00',False)]:
        r=check(a,'2026-10-09',clock)
        assert r['news_close_intent'] is expected and not r['order_allowed']
    a['schedule']['data']['news']['events'][0]['currency']='EUR'
    assert not check(a,'2026-10-09','19:10:00')['news_close_intent']


def test_qt_displays_same_pair_position_warning(tmp_path,monkeypatch):
    import os
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from PySide6.QtWidgets import QApplication
    import cc_qtdashboard as Q
    from datetime import datetime,timedelta
    from test_active_filters import WIB
    app=QApplication.instance() or QApplication([])
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda self:None)
    monkeypatch.setattr(Q,'DashboardDraft',lambda _:DashboardDraft(tmp_path/'dashboard_draft.json'))
    monkeypatch.setattr(Q,'ScheduleStore',lambda _:ScheduleStore(tmp_path/'s4_schedule.json'))
    c=DashboardDraft(tmp_path/'dashboard_draft.json');d=c.snapshot();d['power']=True;d['pairs']['XAUUSDM']={'enabled':True,'lot':'0.01'};c.save(d)
    st=ScheduleStore(tmp_path/'s4_schedule.json');v=st.snapshot()['data'];today=datetime.now(WIB).date()
    v['news']={'start':(today-timedelta(days=2)).isoformat(),'end':(today+timedelta(days=2)).isoformat(),'events':[]}
    v['weekend']=[{'symbol':'XAUUSDm','always_open':True,'close_day':0,'close_time':'00:00','open_day':0,'open_time':'00:00'}];st.save(v,0,news_confirmed=True)
    api=FakeMT5();api.symbol_info=lambda _:N(volume_min=.01,volume_max=100,volume_step=.01,currency_base='XAU',currency_profit='USD')
    api.symbol_info_tick=lambda _:N(bid=2499,time=int(time.time()))
    snap=Monitor(api,data_dir=str(tmp_path)).status()
    dash=Q.Dash()
    try:
        dash._apply(snap)
        assert dash.tv.item(0,8).text()=='POSISI ADA'
        assert 'bukan izin order' in dash.tv.item(0,8).toolTip().lower()
    finally:dash.close()
