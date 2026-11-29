"""v4.61: pop-up sesi read-only, batas UTC dan perilaku tidak diketahui."""
import calendar, os, sys
from pathlib import Path
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'python'))
import pytest
import cc_qtdashboard as Q
import command_center as C
from PySide6.QtCore import QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QAbstractButton, QLabel
from test_system_on_v456 import make_center


def app(): return QApplication.instance() or QApplication([])


def test_tampilan_sesi_readonly_dan_muat_1024(monkeypatch):
    a=app();a.setStyleSheet(Q.QSS)
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda s:None)
    d=Q.Dash();d.resize(1024,740);d.show();a.processEvents()
    try:
        menu=d.menu_session;menu.popup(d.btn_session.mapToGlobal(QPoint(0,d.btn_session.height())))
        QTest.qWait(80)
        assert menu.isVisible() and menu.width()<500 and menu.height()<650
        panel=menu.actions()[0].defaultWidget()
        assert not panel.findChildren(QAbstractButton)
        assert list(panel.rows)==['SYDNEY','TOKYO','LONDON','NEW YORK']
        assert all(x.text()=='--' and bar.fraction==0 for x,bar in panel.rows.values())
        for label in panel.findChildren(QLabel):
            assert label.width()>0 and label.height()>0
            edge=label.mapTo(menu,label.rect().bottomRight())
            assert edge.x()<menu.width() and edge.y()<menu.height()
        assert any('TANPA DST / LIBUR BROKER' in v.text() for v in panel.findChildren(QLabel))
        assert panel.time_label.text()=='WIB SEKARANG: --:--'
        menu.close()
    finally:d.close()


@pytest.mark.parametrize('hour,minute,expected',[
    (0,0, {'SYDNEY':('OPEN',1/3),'TOKYO':('OPEN',0),'LONDON':('CLOSED',0),'NEW YORK':('CLOSED',0)}),
    (6,0, {'SYDNEY':('CLOSED',0),'TOKYO':('OPEN',2/3),'LONDON':('CLOSED',0),'NEW YORK':('CLOSED',0)}),
    (12,30,{'SYDNEY':('CLOSED',0),'TOKYO':('CLOSED',0),'LONDON':('OPEN',5.5/9),'NEW YORK':('OPEN',0.5/9)}),
    (21,0, {'SYDNEY':('OPEN',0),'TOKYO':('CLOSED',0),'LONDON':('CLOSED',0),'NEW YORK':('CLOSED',0)}),
])
def test_sesi_progres_utc_dan_jam_wib(hour,minute,expected,tmp_path,monkeypatch):
    a=app();c=make_center(tmp_path,monkeypatch);c.connect()
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda s:None)
    d=Q.Dash();d.active_port=8082;d._ui_engine_ok=True;d._tf_refresh=lambda *_:None
    try:
        state=c.get_status();ts=calendar.timegm((2026,9,21,hour,minute,0))
        state['ts_epoch']=ts;state['sessions']=C._session_states(ts)
        d.snap=state;d._apply(state)
        for name,(word,fraction) in expected.items():
            label,bar=d.sessw.rows[name]
            assert label.text()==word
            assert bar.fraction==pytest.approx(fraction)
        assert d.sessw.time_label.text()=='WIB SEKARANG: %02d:%02d' % ((hour+7)%24,minute)
        # Data hilang bukan CLOSED, dan tidak menampilkan progres lama.
        state['sessions'].pop('TOKYO');d._apply(state)
        assert d.sessw.rows['TOKYO'][0].text()=='--' and d.sessw.rows['TOKYO'][1].fraction==0
        # Loop beku maupun engine offline tidak menampilkan sesi seolah segar.
        state['engine_stale']=True;d._apply(state)
        assert all(label.text()=='--' and bar.fraction==0 for label,bar in d.sessw.rows.values())
        d._main_switch_offline()
        assert d.sessw.time_label.text()=='WIB SEKARANG: --:--'
    finally:d.close();c.broker.shutdown()
