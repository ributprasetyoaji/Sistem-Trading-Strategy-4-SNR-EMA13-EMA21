"""Experimental runtime integration: fake MT5 only, no broker orders."""
import json,sys,time,threading,urllib.request
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace as N
import pytest
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root),str(root/'python'),str(root/'experimental')]
from cc_monitor_mt5 import Monitor
from cc_s4_schedule import DashboardDraft,ScheduleStore,WIB
from command_center import make_server
from experimental.connected_runtime import ConnectedRuntime
from experimental.mt5_demo_engine import Candidate
from test_generic_mt5_demo_engine import setup as fake_setup


def configured(tmp):
    old,b=fake_setup(tmp)
    b.initialize=lambda **kwargs:True;b.shutdown=lambda:None
    b.account.balance=1000.;b.account.name='';b.account.leverage=100
    b.symbols_get=lambda:[N(name='XAUUSDm',digits=2,spread=20,visible=True)]
    original=b.positions_get
    def positions(**kwargs):
        rows=original(**kwargs)
        for p in rows:p.price_current=2000.;p.profit=0.
        return rows
    b.positions_get=positions
    old_limits=asdict(old.limits)
    old_limits.pop('commission_usd_per_lot');old_limits.pop('position_limit_s4_only')
    cfg={'version':1,'enabled':True,'server':'FAKE','login':'123','magic':8455001,'limits':old_limits}
    (tmp/'s4_demo_runtime.json').write_text(json.dumps(cfg))
    # Existing journal is explicitly provisioned by the test helper.
    (tmp/'demo.sqlite').rename(tmp/'s4_demo_runtime.sqlite')
    b._fake_s4_guard=old.s4_daily_guard
    return Monitor(b,data_dir=str(tmp)),b,cfg


@pytest.fixture(autouse=True)
def install_fake_s4_guard_for_existing_gateway_tests(monkeypatch):
    """Tests only: released worker does not attach any collector/guard."""
    original=ConnectedRuntime._engine
    def fake_engine(self):
        engine=original(self)
        engine.s4_daily_guard=self.monitor.api._fake_s4_guard
        return engine
    monkeypatch.setattr(ConnectedRuntime,'_engine',fake_engine)


def test_missing_configuration_never_creates_or_sends(tmp_path):
    monitor,b,cfg=configured(tmp_path);(tmp_path/'s4_demo_runtime.json').unlink()
    runtime=ConnectedRuntime(monitor);r=runtime.run_once()
    assert r['state']=='MENUNGGU_KONFIGURASI_RISIKO' and not r['engine_attached']
    assert b.send_count==0 and not (tmp_path/'s4_demo_runtime.json').exists()


def test_no_journal_no_automatic_bootstrap_or_sends(tmp_path):
    monitor,b,cfg=configured(tmp_path);(tmp_path/'s4_demo_runtime.sqlite').unlink()
    r=ConnectedRuntime(monitor).run_once()
    assert not r['engine_attached'] and 'JOURNAL' in r['state'] and b.send_count==0
    assert not (tmp_path/'s4_demo_runtime.sqlite').exists()


def test_running_engine_waits_for_new_strategy_without_sending(tmp_path):
    monitor,b,cfg=configured(tmp_path);runtime=ConnectedRuntime(monitor)
    r=runtime.run_once()
    assert r['engine_attached'] and not r['strategy_attached'] and r['state']=='MENUNGGU_LOGIKA_STRATEGI'
    assert b.send_count==0


def test_fake_strategy_to_runtime_to_demo_gateway(tmp_path):
    monitor,b,cfg=configured(tmp_path)
    runtime=ConnectedRuntime(monitor,strategy=lambda snapshot,chart:{'candidate':Candidate('synthetic','XAUUSDm','BUY','1995','2010')})
    r=runtime.run_once()
    assert r['strategy_attached'] and r['state']=='SIKLUS_DEMO_SELESAI' and b.send_count==1
    assert b.positions[0].sl==1995 and b.last_request['symbol']=='XAUUSDm'
    # Subsequent cycles cannot duplicate an existing pair.
    assert runtime.run_once()['state']=='PAIR_SUDAH_MEMILIKI_POSISI' and b.send_count==1


def test_dashboard_switch_edit_is_read_by_connected_runtime(tmp_path,monkeypatch):
    import os
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from PySide6.QtWidgets import QApplication
    import cc_qtdashboard as Q
    app=QApplication.instance() or QApplication([])
    monitor,b,cfg=configured(tmp_path)
    runtime=ConnectedRuntime(monitor,strategy=lambda s,c:{'candidate':Candidate('s','XAUUSDm','BUY','1995','2010')})
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda self:None)
    monkeypatch.setattr(Q,'DashboardDraft',lambda _:DashboardDraft(tmp_path/'dashboard_draft.json'))
    monkeypatch.setattr(Q,'ScheduleStore',lambda _:ScheduleStore(tmp_path/'s4_schedule.json'))
    dash=Q.Dash()
    try:
        dash.cmb_syms.setCurrentText('XAUUSDm');dash._toggle_current_pair()
        assert runtime.run_once()['state']=='PAIR_OFF' and b.send_count==0
        dash._toggle_current_pair();dash.ent_lot.setText('0.02');dash._apply_lot()
        assert runtime.run_once()['state']=='SIKLUS_DEMO_SELESAI' and b.positions[0].volume==.02
    finally:dash.close()


def test_live_mode_is_rejected_before_sending_but_race_remains(tmp_path):
    monitor,b,cfg=configured(tmp_path);b.account.trade_mode=2
    runtime=ConnectedRuntime(monitor,strategy=lambda s,c:{'candidate':Candidate('s','XAUUSDm','BUY','1995','2010')})
    assert runtime.run_once()['state']=='BUKAN_AKUN_DEMO' and b.send_count==0


def test_corrupt_config_and_disabled_config_block_without_trade(tmp_path):
    monitor,b,cfg=configured(tmp_path);p=tmp_path/'s4_demo_runtime.json';p.write_text('corrupt')
    assert ConnectedRuntime(monitor).run_once()['state']=='KONFIGURASI_RUNTIME_INVALID' and b.send_count==0
    cfg['enabled']=False;p.write_text(json.dumps(cfg))
    assert ConnectedRuntime(monitor).run_once()['state']=='RUNTIME_DEMO_NONAKTIF' and b.send_count==0


def test_status_http_and_qt_report_real_runtime_state(tmp_path,monkeypatch):
    import os
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from PySide6.QtWidgets import QApplication
    import cc_qtdashboard as Q
    app=QApplication.instance() or QApplication([])
    monitor,b,cfg=configured(tmp_path);runtime=ConnectedRuntime(monitor);runtime.run_once()
    server=make_server(monitor,0,runtime=runtime);thr=threading.Thread(target=server.serve_forever,daemon=True);thr.start()
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda self:None)
    monkeypatch.setattr(Q,'DashboardDraft',lambda _:DashboardDraft(tmp_path/'dashboard_draft.json'))
    monkeypatch.setattr(Q,'ScheduleStore',lambda _:ScheduleStore(tmp_path/'s4_schedule.json'))
    dash=Q.Dash()
    try:
        with urllib.request.urlopen('http://127.0.0.1:%d/api/status'%server.server_port,timeout=2) as r:status=json.load(r)
        assert status['monitor_only'] is False and status['s4_runtime_protocol']=='S4_RUNTIME_V1'
        assert status['s4_runtime']['state']=='MENUNGGU_LOGIKA_STRATEGI' and not status['s4_runtime']['strategy_attached']
        dash._apply(status)
        assert 'MENUNGGU LOGIKA STRATEGI' in dash.lb_status.text()
    finally:dash.close();server.shutdown();server.server_close();thr.join();monitor.close()


def test_background_worker_starts_and_stops_without_strategy(tmp_path):
    monitor,b,cfg=configured(tmp_path);r=ConnectedRuntime(monitor,interval=.5);r.start()
    deadline=time.monotonic()+3
    while time.monotonic()<deadline and r.latest()['state']!='MENUNGGU_LOGIKA_STRATEGI':time.sleep(.01)
    assert r.latest()['state']=='MENUNGGU_LOGIKA_STRATEGI' and b.send_count==0
    assert r.stop() and not r.latest()['worker_running']
    monitor.close()


def test_runtime_manages_news_before_missing_strategy_fake(tmp_path):
    from datetime import datetime,timedelta
    monitor,b,cfg=configured(tmp_path)
    r=ConnectedRuntime(monitor,strategy=lambda s,c:{'candidate':Candidate('s','XAUUSDm','BUY','1995','2010')})
    assert r.run_once()['state']=='SIKLUS_DEMO_SELESAI' and b.send_count==1
    scheduler=ScheduleStore(tmp_path/'s4_schedule.json');snap=scheduler.snapshot();data=snap['data']
    event=datetime.now(WIB)+timedelta(minutes=29)
    data['news']['events']=[{'date':event.strftime('%Y-%m-%d'),'time':event.strftime('%H:%M'),'currency':'USD','title':'FAKE'}]
    scheduler.save(data,snap['revision'],news_confirmed=True)
    r.strategy=None
    state=r.run_once();assert state['state']=='EXIT_SELESAI_TANPA_ENTRY' and b.send_count==2 and not b.positions


def test_status_marks_unresponsive_worker(tmp_path):
    monitor,b,cfg=configured(tmp_path);runtime=ConnectedRuntime(monitor)
    runtime._latest.update(worker_running=True,engine_attached=True,updated_at=time.time()-100)
    assert not runtime.latest()['worker_running'] and not runtime.latest()['engine_attached']
    assert runtime.latest()['state']=='WORKER_TIDAK_MERESPONS'


def test_strategy_failure_does_not_fabricate_execution(tmp_path):
    monitor,b,cfg=configured(tmp_path)
    def bad(*args):raise RuntimeError('fake strategy failed')
    result=ConnectedRuntime(monitor,strategy=bad).run_once()
    assert result['state']=='RUNTIME_GAGAL_TERTUTUP' and not result['engine_attached'] and b.send_count==0


def test_fake_demo_gateway_does_not_require_telegram_credentials(tmp_path):
    # Fake test of the generic gateway only: not the new Entry-2 automation.
    monitor,b,cfg=configured(tmp_path)
    data=DashboardDraft(tmp_path/'dashboard_draft.json').snapshot()
    assert data['telegram']=={'token':'','chat_id':''}
    runtime=ConnectedRuntime(monitor,strategy=lambda snapshot,chart:{'candidate':Candidate('no-telegram','XAUUSDm','BUY','1995','0')})
    result=runtime.run_once()
    assert result['state']=='SIKLUS_DEMO_SELESAI' and b.send_count==1
