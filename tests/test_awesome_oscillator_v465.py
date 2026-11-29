"""AO standar HL/2, visual histogram dan sinkronisasi chart; tanpa order."""
import os,sys,math
from pathlib import Path
from types import SimpleNamespace
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import pytest
from PySide6.QtCore import QPointF,QPoint,Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication
import cc_qtdashboard as Q
from test_chart_tf_zoom_v454 import candles,Label


@pytest.fixture(scope='module')
def app():return QApplication.instance() or QApplication([])


def test_ao_formulanya_sma_5_dan_34_hl2():
    rows=candles(100);v=Q._hl2(rows);result=Q._awesome_series(rows)
    assert len(result)==100 and result[:33]==[None]*33
    for i in (33,34,47,99):
        expected=sum(v[i-4:i+1])/5-sum(v[i-33:i+1])/34
        assert result[i]==pytest.approx(expected,abs=1e-12)
    changed=[x[:] for x in rows]
    for row in changed:row[1]+=2000;row[4]-=5000
    assert Q._awesome_series(changed)==result  # harga OPEN/CLOSE tidak dipakai
    assert Q._awesome_series([])==[] and Q._awesome_series(rows[:33])==[None]*33


def test_hasil_constant_dan_arah_warna_bukan_tanda():
    rows=[[i,100,102,98,100] for i in range(60)]
    assert Q._awesome_series(rows)[33:]==pytest.approx([0]*27)
    assert Q._ao_color(-2,-3)==Q.GRN
    assert Q._ao_color(2,3)==Q.RED
    assert Q._ao_color(1,1)==Q.DIM and Q._ao_color(1,None)==Q.DIM


def test_ao_menggunakan_riwayat_penuh_sebelum_zoom(app):
    d=SimpleNamespace(tf='M15',lb_chsym=Label(),lb_chpx=Label(),lb_chpct=Label(),_aph=False)
    c=Q.Chart(d)
    rows=candles(500);c.resize(900,300)
    try:
        c.set_top({'symbol':'XAUUSD','ohlc':rows})
        expected=Q._awesome_series(rows)
        assert c.ao_values==expected and len(c.ao_values)==500
        assert c.ao_values[-260] is not None
        assert Q._awesome_series(rows[-260:])[0] is None
        for zoom in (1.,1.25,2.,6.,12.):
            c.zoom=zoom
            vis,lo,hi,step,cw=Q._chart_geometry(rows[-260:],(),zoom,900)
            vis2,step2,cw2=Q._chart_x_geometry(260,zoom,900)
            assert (vis,step,cw)==(vis2,step2,cw2)
            start=len(rows)-min(260,vis)
            assert c.ao_values[start:]==expected[start:]
            assert not c.grab().isNull()
        assert c.ao_values==expected and c.top['ohlc']==rows
    finally:c.close()


def test_wheel_pan_tf_dan_layout(app,monkeypatch):
    app.setStyleSheet(Q.QSS);monkeypatch.setattr(Q.Dash,'_poll_loop',lambda s:None)
    d=Q.Dash();d._apply_cf=lambda *_:None;d.show();app.processEvents()
    try:
        d.chart.set_top({'symbol':'XAUUSD','ohlc':candles(140)})
        for w,h in ((1024,740),(1306,824),(1566,900)):
            d.resize(w,h);app.processEvents()
            assert not hasattr(d,'ao_chart')
            assert 120 <= d.chart._price_height() < d.chart.height()
            assert 58 <= d.chart.height()-d.chart._price_height() <= 86
            assert d.chart.geometry().bottom() < d.chart.parentWidget().height()
        e=QWheelEvent(QPointF(100,40),QPointF(100,40),QPoint(),QPoint(0,120),Qt.NoButton,Qt.NoModifier,Qt.NoScrollPhase,False)
        QApplication.sendEvent(d.chart,e);assert d.chart.zoom==pytest.approx(1.25)
        vals=list(d.chart.ao_values);d.chart.pan_y=.5;d.chart.update();app.processEvents()
        assert d.chart.ao_values==vals
        d.chart._zoom_step(0);assert d.chart.zoom==1 and d.chart.pan_y==0
        d.chart._zoom_step(1);d._set_tf('H4');assert d.chart.zoom==1
        d.chart.set_top({'symbol':'XAUUSD','ohlc':candles(20)})
        assert len(d.chart.ao_values)==20 and all(x is None for x in d.chart.ao_values)
        assert not d.chart.grab().isNull()
    finally:d.close()
