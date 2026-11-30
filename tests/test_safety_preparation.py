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


def test_updater_rejects_symlink_experimental_without_touching_data(tmp_path):
    import io,zipfile
    import update_monitor as U
    root=Path(__file__).resolve().parents[1];(tmp_path/'python').mkdir();(tmp_path/'data').mkdir()
    (tmp_path/'data'/'state').write_text('protected')
    (tmp_path/'experimental').symlink_to(tmp_path/'data',target_is_directory=True)
    archive=io.BytesIO()
    with zipfile.ZipFile(archive,'w') as z:
        for rel in U.ALLOWED:z.writestr('project-main/'+rel,(root/rel).read_bytes())
    with pytest.raises(ValueError):U.install_zip(archive.getvalue(),tmp_path)
    assert (tmp_path/'data'/'state').read_text()=='protected'
    assert sorted(x.name for x in (tmp_path/'data').iterdir())==['state']


def test_two_pass_upgrade_from_480_preserves_user_data(tmp_path):
    import io,zipfile,importlib.util
    import update_monitor as new
    repo=Path(__file__).resolve().parents[1]; (tmp_path/'python').mkdir();(tmp_path/'data').mkdir()
    old_path=repo/'tests'/'fixtures'/'update_monitor_480.py'
    spec=importlib.util.spec_from_file_location('test_old_updater',old_path);old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
    (tmp_path/'data'/'state.json').write_text('saved')
    (tmp_path/'TOKEN.txt').write_text('protected')
    (tmp_path/'MULAI_SEMUA.bat').write_text('local')
    archive=io.BytesIO()
    with zipfile.ZipFile(archive,'w') as z:
        for rel in new.ALLOWED:z.writestr('project-main/'+rel,(repo/rel).read_bytes())
    assert old.install_zip(archive.getvalue(),tmp_path)==19
    assert not (tmp_path/'experimental').exists()
    spec=importlib.util.spec_from_file_location('test_installed_updater',tmp_path/'python'/'update_monitor.py');installed=importlib.util.module_from_spec(spec);spec.loader.exec_module(installed)
    assert installed.install_zip(archive.getvalue(),tmp_path)==30
    assert (tmp_path/'experimental'/'paper_engine.py').read_bytes()==(repo/'experimental'/'paper_engine.py').read_bytes()
    assert (tmp_path/'data'/'state.json').read_text()=='saved'
    assert (tmp_path/'TOKEN.txt').read_text()=='protected'
    assert (tmp_path/'MULAI_SEMUA.bat').read_text()=='local'


def test_two_pass_upgrade_from_481_includes_experimental_gateway(tmp_path):
    import io,zipfile,importlib.util
    import update_monitor as new
    repo=Path(__file__).resolve().parents[1];(tmp_path/'python').mkdir();(tmp_path/'data').mkdir()
    (tmp_path/'data'/'state.json').write_text('saved')
    old_path=repo/'tests'/'fixtures'/'update_monitor_481.py'
    spec=importlib.util.spec_from_file_location('test_updater_481',old_path);old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
    archive=io.BytesIO()
    with zipfile.ZipFile(archive,'w') as z:
        for rel in new.ALLOWED:z.writestr('project-main/'+rel,(repo/rel).read_bytes())
    assert old.install_zip(archive.getvalue(),tmp_path)==22
    assert not (tmp_path/'experimental'/'mt5_demo_engine.py').exists()
    spec=importlib.util.spec_from_file_location('test_installed_updater_482',tmp_path/'python'/'update_monitor.py');installed=importlib.util.module_from_spec(spec);spec.loader.exec_module(installed)
    assert installed.install_zip(archive.getvalue(),tmp_path)==30
    assert (tmp_path/'experimental'/'mt5_demo_engine.py').read_bytes()==(repo/'experimental'/'mt5_demo_engine.py').read_bytes()
    assert (tmp_path/'data'/'state.json').read_text()=='saved'


def test_two_pass_upgrade_from_482_includes_connected_runtime(tmp_path):
    import io,zipfile,importlib.util
    import update_monitor as new
    repo=Path(__file__).resolve().parents[1];(tmp_path/'python').mkdir();(tmp_path/'data').mkdir()
    (tmp_path/'data'/'state.json').write_text('saved')
    spec=importlib.util.spec_from_file_location('test_updater_482',repo/'tests'/'fixtures'/'update_monitor_482.py');old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
    archive=io.BytesIO()
    with zipfile.ZipFile(archive,'w') as z:
        for rel in new.ALLOWED:z.writestr('project-main/'+rel,(repo/rel).read_bytes())
    assert old.install_zip(archive.getvalue(),tmp_path)==25
    assert not (tmp_path/'experimental'/'connected_runtime.py').exists()
    spec=importlib.util.spec_from_file_location('test_installed_updater_483',tmp_path/'python'/'update_monitor.py');installed=importlib.util.module_from_spec(spec);spec.loader.exec_module(installed)
    assert installed.install_zip(archive.getvalue(),tmp_path)==30
    assert (tmp_path/'experimental'/'connected_runtime.py').read_bytes()==(repo/'experimental'/'connected_runtime.py').read_bytes()
    assert (tmp_path/'data'/'state.json').read_text()=='saved'


def test_two_pass_upgrade_from_483_adds_entry2_simulation_without_touching_data(tmp_path):
    import io,zipfile,importlib.util
    import update_monitor as new
    repo=Path(__file__).resolve().parents[1];(tmp_path/'python').mkdir();(tmp_path/'data').mkdir()
    (tmp_path/'data'/'state.json').write_text('saved');(tmp_path/'TOKEN.txt').write_text('protected')
    spec=importlib.util.spec_from_file_location('test_updater_483',repo/'tests'/'fixtures'/'update_monitor_483.py');old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
    archive=io.BytesIO()
    with zipfile.ZipFile(archive,'w') as z:
        for rel in new.ALLOWED:z.writestr('project-main/'+rel,(repo/rel).read_bytes())
    assert old.install_zip(archive.getvalue(),tmp_path)==26
    assert not (tmp_path/'experimental'/'entry2_rules.py').exists()
    spec=importlib.util.spec_from_file_location('test_installed_updater_484',tmp_path/'python'/'update_monitor.py');installed=importlib.util.module_from_spec(spec);spec.loader.exec_module(installed)
    assert installed.install_zip(archive.getvalue(),tmp_path)==30
    assert (tmp_path/'experimental'/'entry2_rules.py').read_bytes()==(repo/'experimental'/'entry2_rules.py').read_bytes()
    assert (tmp_path/'experimental'/'entry2_daily_ledger.py').read_bytes()==(repo/'experimental'/'entry2_daily_ledger.py').read_bytes()
    assert (tmp_path/'data'/'state.json').read_text()=='saved' and (tmp_path/'TOKEN.txt').read_text()=='protected'


def test_two_pass_upgrade_from_484_adds_stop_planner(tmp_path):
    import io,zipfile,importlib.util
    import update_monitor as new
    repo=Path(__file__).resolve().parents[1];(tmp_path/'python').mkdir();(tmp_path/'data').mkdir()
    (tmp_path/'data'/'state.json').write_text('saved');(tmp_path/'TOKEN.txt').write_text('protected')
    spec=importlib.util.spec_from_file_location('test_updater_484',repo/'tests'/'fixtures'/'update_monitor_484.py');old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
    archive=io.BytesIO()
    with zipfile.ZipFile(archive,'w') as z:
        for rel in new.ALLOWED:z.writestr('project-main/'+rel,(repo/rel).read_bytes())
    assert old.install_zip(archive.getvalue(),tmp_path)==29
    assert not (tmp_path/'experimental'/'entry2_stop_planner.py').exists()
    spec=importlib.util.spec_from_file_location('test_installed_updater_485',tmp_path/'python'/'update_monitor.py');installed=importlib.util.module_from_spec(spec);spec.loader.exec_module(installed)
    assert installed.install_zip(archive.getvalue(),tmp_path)==30
    assert (tmp_path/'experimental'/'entry2_stop_planner.py').read_bytes()==(repo/'experimental'/'entry2_stop_planner.py').read_bytes()
    assert (tmp_path/'data'/'state.json').read_text()=='saved' and (tmp_path/'TOKEN.txt').read_text()=='protected'
