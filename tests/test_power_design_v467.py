"""Tampilan tombol sistem: status terverifikasi, OFF, offline dan pulih."""
import os,sys
from pathlib import Path
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
from PySide6.QtWidgets import QApplication
import cc_qtdashboard as Q
from test_system_on_v456 import make_center


def test_desain_switch_berdasar_status_dan_offline(tmp_path,monkeypatch):
    app=QApplication.instance() or QApplication([]);app.setStyleSheet(Q.QSS)
    c=make_center(tmp_path,monkeypatch);c.connect()
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda s:None)
    d=Q.Dash();d.resize(1024,740);d.show();app.processEvents()
    d.active_port=8082;d._tf_refresh=lambda *_:None
    try:
        assert d.btn_halt.text()=='OFFLINE' and not d.btn_halt.isEnabled()
        assert d.btn_halt.property('hstate')=='offline' and d.btn_halt.icon().isNull()
        d._ui_engine_ok=True;s=c.get_status();d.snap=s;d._apply(s);app.processEvents()
        assert d.btn_halt.text()=='ON' and d.btn_halt.property('hstate')=='on'
        assert d.btn_halt.isEnabled() and not d.btn_halt.icon().isNull()
        assert d.btn_halt.x()>d.btn_settings.x()
        assert d.btn_halt.mapTo(d,d.btn_halt.rect().bottomRight()).x()<d.lb_clock.mapTo(d,d.lb_clock.rect().topLeft()).x()
        assert d.hero_title.width()>=d.hero_title.sizeHint().width()
        c.toggle_halt();s=c.get_status();d._apply(s);app.processEvents()
        assert d.btn_halt.text()=='OFF' and d.btn_halt.property('hstate')=='off'
        assert not d.btn_halt.icon().isNull()
        d._main_switch_offline();app.processEvents()
        assert d.btn_halt.text()=='OFFLINE' and not d.btn_halt.isEnabled()
        assert d.btn_halt.property('hstate')=='offline' and d.btn_halt.icon().isNull()
        d._ui_engine_ok=True;d._apply(s);app.processEvents()
        assert d.btn_halt.text()=='OFF' and d.btn_halt.property('hstate')=='off'
        c.toggle_halt();s=c.get_status();d._apply(s)
        assert d.btn_halt.text()=='ON' and d.btn_halt.property('hstate')=='on'
        assert s['strategy_empty'] and not s['risk']['trade_on']
    finally:d.close();c.broker.shutdown()
