"""S4 v4.59 UI dan isolasi; tidak ada order/akses broker hidup."""
import calendar, os, sys
from pathlib import Path
from types import SimpleNamespace
import pytest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import cc_qtdashboard as Q
import command_center as C
import github_hist as H
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from test_system_on_v456 import make_center


def app(): return QApplication.instance() or QApplication([])


def test_menu_order_ikon_popup_tanpa_panel_lama(monkeypatch):
    a=app();monkeypatch.setattr(Q.Dash,'_poll_loop',lambda s:None)
    d=Q.Dash();d.show();a.processEvents()
    try:
        buttons=[d.btn_session,d.btn_modules,d.btn_system,d.btn_developer,d.btn_settings,d.btn_halt]
        assert [b.text() for b in buttons[:-1]]==['SESION MARKET','MODULS','SISTEM TRADING','DEVELOPER','PENGATURAN']
        assert all(not b.icon().isNull() for b in buttons[:-1])
        assert [b.x() for b in buttons]==sorted(b.x() for b in buttons)
        for b in buttons[:4]:
            menu=b.menu(); assert menu and len(menu.actions())==1
            menu.popup(b.mapToGlobal(QPoint(0,b.height())))
            QTest.qWait(30);assert menu.isVisible()
            menu.close();a.processEvents()
        assert all(d.sessw is not x for x in d.findChildren(Q.SessionCompact) if x.parent() is d)
        # ruang log di kolom kanan digunakan setelah sesi/modul dipindah.
        assert d.log_panel.height() > 250
        d.resize(1024,740);a.processEvents()
        assert not d.hero_title.isVisible()
        assert d.btn_halt.mapTo(d,d.btn_halt.rect().bottomRight()).x() < d.width()
        assert d.lb_clock.mapTo(d,d.lb_clock.rect().bottomRight()).x() < d.width()
    finally:d.close()


def test_popup_status_dan_offline_tidak_menampilkan_status_lama(tmp_path,monkeypatch):
    a=app(); c=make_center(tmp_path,monkeypatch);c.connect()
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda s:None)
    d=Q.Dash();d.active_port=8082;d._ui_engine_ok=True;d._tf_refresh=lambda *_:None
    try:
        state=c.get_status();d.snap=state;d._apply(state)
        assert state['strategy_empty'] and not state['risk']['trade_on']
        assert 'OFF' in d.ch['RISK MANAGER'][1].text()
        assert 'OFF' in d.ch['DAILY PROTECTION'][1].text()
        assert 'OFF' in d.ch['WEEKEND GUARD'][1].text()
        assert d.lb_mods['STRATEGY'].text()=='[OFF]'
        d._main_switch_offline()
        assert not d.btn_halt.isEnabled()
        assert all('OFFLINE' in item[1].text() for item in d.ch.values())
        assert all(v.text()=='[--]' for v in d.lb_mods.values())
        assert all(v[0] is None for v in d.sess_info.values())
    finally:d.close();c.broker.shutdown()

@pytest.mark.parametrize('hour,expected',[(0,(True,True,False,False)),(6,(False,True,False,False)),(9,(False,False,True,False)),(12,(False,False,True,True)),(16,(False,False,False,True)),(21,(True,False,False,False))])
def test_batas_sesi_utc(hour,expected):
    ts=calendar.timegm((2026,9,21,hour,0,0))
    data=C._session_states(ts)
    assert tuple(data[k]['open'] for k in ('SYDNEY','TOKYO','LONDON','NEW YORK'))==expected


def test_default_history_modul_hanya_s4_dan_nonaktif():
    assert H.DEFAULTS['enabled'] is False
    assert H.DEFAULTS['repo']==C.S4_HISTORY_REPO


def test_referensi_legacy_btc_tidak_ada_di_repo_s4():
    root=Path(__file__).resolve().parents[1]
    for filename in ('main.py','ml_train.py','ml_model.json','signal_engine.py','binance_ws.py'):
        assert not (root/'python'/filename).exists()
    assert not (root/'S3_BLUEPRINT_COMPLIANCE.md').exists()
    assert (root/'python'/'cc_strategy3.py').exists() # masih diperlukan engine


def test_watchdog_restart_tidak_memakai_heartbeat_lama_tetapi_tetap_fail_closed(tmp_path,monkeypatch):
    import json,time
    monkeypatch.chdir(tmp_path);Path('data').mkdir();now=time.time()
    Path('data/cc_heartbeat.json').write_text(json.dumps({'ts':now-1800}))
    messages=[]
    state=SimpleNamespace(started=now-1,_stale_alert_ts=0,emit_log=lambda *a:messages.append(a))
    age,stale=C.CommandCenter._watchdog_check(state)
    assert 0<=age<3 and not stale and not messages
    state.started=now-700
    age,stale=C.CommandCenter._watchdog_check(state)
    assert stale and age>600 and messages
    Path('data/cc_heartbeat.json').write_text(json.dumps({'ts':time.time()}))
    age,stale=C.CommandCenter._watchdog_check(state)
    assert not stale and age<3


def test_engine_beku_tidak_ditampilkan_online(tmp_path,monkeypatch):
    a=app();c=make_center(tmp_path,monkeypatch);c.connect()
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda s:None)
    d=Q.Dash();d.active_port=8082;d._ui_engine_ok=True;d._tf_refresh=lambda *_:None
    try:
        state=c.get_status();state['engine_stale']=True;d.snap=state;d._apply(state)
        assert 'BEKU' in d.ch['PYTHON ENGINE'][1].text()
        assert 'BEKU' in d.lb_status.text()
        assert d.lb_mods['SCANNER'].text()=='[BEKU]'
    finally:d.close();c.broker.shutdown()
