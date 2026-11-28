"""Tombol sistem ON saat mulai, dengan S4 tetap tanpa entry/exit."""
import json
import os
import sys
import threading
from pathlib import Path
import pytest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'python'))
import cc_config
import command_center as CC
import cc_dashboard as API
import cc_qtdashboard as Q
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication


def make_center(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path('data').mkdir(exist_ok=True)
    Path('data/cc_state.json').write_text('{"manual_halt": true}')
    monkeypatch.setattr(CC,'MT5_AVAILABLE',False)
    class NoBridge:
        def __init__(self,*a,**kw):pass
        def connect(self):return False
    monkeypatch.setattr(CC,'MT4Broker',NoBridge)
    c=CC.CommandCenter(cc_config.CCConfig(), log=lambda *args:None)
    return c


def test_default_on_meskipun_state_off_sebelumnya(tmp_path,monkeypatch):
    c=make_center(tmp_path,monkeypatch)
    assert not c.manual_halt
    assert c.toggle_halt() is True
    assert json.loads(Path('data/cc_state.json').read_text())['manual_halt'] is True
    c2=CC.CommandCenter(cc_config.CCConfig(),log=lambda *args:None)
    assert c2.manual_halt is False
    assert c2.pair_sw=={}
    assert c2.toggle_halt() is True
    assert c2.toggle_halt() is False


def test_qt_tombol_on_off_asli_ke_server_dan_strategi_tetap_kosong(tmp_path,monkeypatch):
    app=QApplication.instance() or QApplication([])
    c=make_center(tmp_path,monkeypatch); c.connect()
    server=API.make_server(c,0,'')
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda self:None)
    d=Q.Dash(ports=[server.server_port]);d.active_port=server.server_port
    d._tf_refresh=lambda top:None;d._ui_engine_ok=True
    try:
        state=c.get_status();d.snap=state;d._apply(state)
        assert state['strategy_empty'] is True and state['risk']['trade_on'] is False
        assert state['risk']['manual_halt'] is False
        assert 'ON' in d.btn_halt.text() and d.btn_halt.isEnabled()
        assert 'entry dan exit otomatis tetap OFF' in d.btn_halt.toolTip()
        d.btn_halt.click()
        for _ in range(100):
            QTest.qWait(20)
            if c.manual_halt and not d._halt_pending: break
        assert c.manual_halt is True
        state=c.get_status(); d.snap=state;d._apply(state)
        assert 'OFF' in d.btn_halt.text() and state['risk']['trade_on'] is False
        d.btn_halt.click()
        for _ in range(100):
            QTest.qWait(20)
            if not c.manual_halt and not d._halt_pending: break
        assert c.manual_halt is False
        state=c.get_status();d.snap=state;d._apply(state)
        assert 'ON' in d.btn_halt.text() and state['risk']['trade_on'] is False
        d._on_data({'error':'offline'})
        assert d.btn_halt.text() == 'OFFLINE' and not d.btn_halt.isEnabled()
        d._apply(state)  # snapshot lama tak boleh menyalakan tombol offline
        assert d.btn_halt.text() == 'OFFLINE' and not d.btn_halt.isEnabled()
        d._on_data(state)
        assert 'ON' in d.btn_halt.text() and d.btn_halt.isEnabled()
    finally:
        d.close();server.shutdown();server.server_close();thread.join()


def test_halt_tanpa_port_tidak_dikirim_dan_gagal_tidak_diulang():
    class Client:
        calls=[]
        def halt(self,port):self.calls.append(port);return False
    class Signal:
        def emit(self,v):self.value=v
    d=Q.Dash.__new__(Q.Dash); d.client=Client();d.sig=type('S',(),{'halt_done':Signal()})();
    d._halt_bg(8082)
    assert d.client.calls == [8082] and d.sig.halt_done.value is False
