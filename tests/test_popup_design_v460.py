"""v4.60: desain popup read-only menggunakan data status engine."""
import os, sys
from pathlib import Path
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import cc_qtdashboard as Q
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication, QPushButton, QCheckBox, QAbstractButton, QLabel
from PySide6.QtTest import QTest
from test_system_on_v456 import make_center


def app(): return QApplication.instance() or QApplication([])


def test_popup_modern_readonly_muatscreen(monkeypatch):
    a=app();a.setStyleSheet(Q.QSS);monkeypatch.setattr(Q.Dash,'_poll_loop',lambda s:None)
    d=Q.Dash();d.resize(1024,740);d.show();a.processEvents()
    try:
        for button in (d.btn_developer,d.btn_system,d.btn_modules):
            menu=button.menu();menu.popup(button.mapToGlobal(QPoint(0,button.height())))
            QTest.qWait(50)
            panel=menu.actions()[0].defaultWidget()
            assert menu.isVisible() and menu.width()<500 and menu.height()<650
            assert not panel.findChildren(QAbstractButton)
            assert not panel.findChildren(QCheckBox)
            assert all(ic.width()>0 and ic.height()>0 for ic in panel.findChildren(Q.InfoIcon))
            for label in panel.findChildren(QLabel):
                assert label.width()>0 and label.height()>0
                assert label.mapTo(menu,label.rect().bottomRight()).x()<menu.width()
                assert label.mapTo(menu,label.rect().bottomRight()).y()<menu.height()
            menu.close();a.processEvents()
        texts=[x.text() for x in d.menu_developer.findChildren(QLabel)]
        for text in ('DEVELOPER','Informasi Pengembang','NAMA','RIBUT PRASETYOAJI',
                     'KONTAK','0811 347 1112','LOKASI','JOMBANG, JAWA TIMUR, IND',
                     'RBT FX · STRATEGY 4'):
            assert text in texts
        assert set(d.lb_mods)=={'SCANNER','STRATEGY','RISK MANAGER','TRADE ENGINE','TRAILING SYSTEM','NEWS FILTER'}
        assert set(d.ch)=={'PYTHON ENGINE','MTS','AKUN','RISK MANAGER','DAILY PROTECTION','WEEKEND GUARD'}
    finally:d.close()


def test_status_popup_dinamis_offline_dan_pulih(tmp_path,monkeypatch):
    a=app();c=make_center(tmp_path,monkeypatch);c.connect()
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda s:None)
    d=Q.Dash();d.active_port=8082;d._ui_engine_ok=True;d._tf_refresh=lambda *_:None
    try:
        s=c.get_status();d.snap=s;d._apply(s)
        assert d.lb_system_footer.text()=='MODE SIMULASI'
        assert 'STRATEGI KOSONG' in d.lb_modules_footer.text()
        assert d.lb_mods['SCANNER'].text()=='[ON]'
        assert all(d.lb_mods[k].text()=='[OFF]' for k in d.lb_mods if k!='SCANNER')
        assert all('OFF' in d.ch[k][1].text() for k in ('RISK MANAGER','DAILY PROTECTION','WEEKEND GUARD'))
        d._main_switch_offline()
        assert 'OFFLINE' in d.lb_system_footer.text() and 'OFFLINE' in d.lb_modules_footer.text()
        assert all(x.text()=='[--]' for x in d.lb_mods.values())
        d._ui_engine_ok=True;s['mode']='LIVE';s['connected']=False;s['engine_stale']=True
        d._apply(s)
        assert 'SIMULASI' not in d.lb_system_footer.text()
        assert 'BEKU' in d.ch['PYTHON ENGINE'][1].text()
        assert d.lb_mods['SCANNER'].text()=='[BEKU]'
        s['engine_stale']=False;d._apply(s)
        assert d.lb_mods['SCANNER'].text()=='[ON]' and 'ONLINE' in d.ch['PYTHON ENGINE'][1].text()
    finally:d.close();c.broker.shutdown()
