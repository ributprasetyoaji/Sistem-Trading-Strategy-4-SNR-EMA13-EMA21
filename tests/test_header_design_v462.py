"""Header v4.62: judul jelas, ornamen statis dan layout adaptif."""
import os, sys
from pathlib import Path
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import pytest
import cc_qtdashboard as Q
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt


def app():return QApplication.instance() or QApplication([])


@pytest.mark.parametrize('width',[1024,1030,1060,1100,1199,1200,1210,1306,1566,1916])
@pytest.mark.parametrize('state',['⚡ ON','⏸ OFF','OFFLINE'])
def test_header_adaptif_tidak_terpotong(width,state,monkeypatch):
    a=app();a.setStyleSheet(Q.QSS);monkeypatch.setattr(Q.Dash,'_poll_loop',lambda s:None)
    d=Q.Dash();d.resize(width,740);d.show();d.btn_halt.setText(state);a.processEvents()
    try:
        assert d.hero_title.isVisible() and d.hero_title.text()=='TRADING ALGO SYSTEM'
        assert isinstance(d.hero_ornament,Q.HeaderOrnament)
        assert d.hero_ornament.testAttribute(Qt.WA_TransparentForMouseEvents)
        items=[d.hero_title,d.btn_session,d.btn_modules,d.btn_system,d.btn_developer,d.btn_settings,d.btn_halt,d.lb_clock]
        assert [b.text() for b in items[1:6]]==['SESION MARKET','MODULS','SISTEM TRADING','DEVELOPER','PENGATURAN']
        prev=-1
        for x in items:
            left=x.mapTo(d,x.rect().topLeft()).x();right=x.mapTo(d,x.rect().bottomRight()).x()
            assert left>prev and right<d.width()
            assert x.width() >= x.sizeHint().width(), (width,state,x.text(),x.width(),x.sizeHint().width())
            prev=right
        assert not d.hero_ornament.isHidden()
        assert d.hero_ornament.width()>40 if width>=1200 else True
    finally:d.close()


def test_transisi_lebar_tidak_mengubah_teks_atau_menus(monkeypatch):
    a=app();a.setStyleSheet(Q.QSS);monkeypatch.setattr(Q.Dash,'_poll_loop',lambda s:None)
    d=Q.Dash();d.show();a.processEvents()
    try:
        menus=[d.btn_session.menu(),d.btn_modules.menu(),d.btn_system.menu(),d.btn_developer.menu()]
        for width in [1566,1024,1100,1306,1024]:
            d.resize(width,740);a.processEvents()
            assert d.hero_title.isVisible() and d.hero_title.text()=='TRADING ALGO SYSTEM'
            assert menus==[d.btn_session.menu(),d.btn_modules.menu(),d.btn_system.menu(),d.btn_developer.menu()]
    finally:d.close()
