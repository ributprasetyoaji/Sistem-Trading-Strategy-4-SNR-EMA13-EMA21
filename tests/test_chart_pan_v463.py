"""Chart pan vertikal v4.63; seluruh data menggunakan candle sintetis."""
import os,sys
from pathlib import Path
from types import SimpleNamespace
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import pytest
from PySide6.QtCore import QEvent, QPointF, QPoint, Qt
from PySide6.QtGui import QMouseEvent, QWheelEvent
from PySide6.QtWidgets import QApplication
import cc_qtdashboard as Q
from test_chart_tf_zoom_v454 import candles, Label


@pytest.fixture(scope='module')
def app():return QApplication.instance() or QApplication([])


def chart(app):
    d=SimpleNamespace(tf='M15',lb_chsym=Label(),lb_chpx=Label(),lb_chpct=Label(),_aph=False)
    c=Q.Chart(d);c.resize(900,300);c.set_top({'symbol':'XAUUSD','ohlc':candles(),'digits':2});c.show();app.processEvents()
    return c


def send(c,kind,x,y,button,buttons):
    e=QMouseEvent(kind,QPointF(x,y),QPointF(x,y),QPointF(x,y),button,buttons,Qt.NoModifier)
    QApplication.sendEvent(c,e)


def drag(c,start,end,x=250):
    send(c,QEvent.MouseButtonPress,x,start,Qt.LeftButton,Qt.LeftButton)
    send(c,QEvent.MouseMove,x,end,Qt.NoButton,Qt.LeftButton)
    send(c,QEvent.MouseButtonRelease,x,end,Qt.LeftButton,Qt.NoButton)


def test_actual_drag_both_directions_and_fit(app):
    c=chart(app)
    try:
        drag(c,100,180);assert c.pan_y==0  # FIT tidak bisa tergeser
        c._zoom_step(1);c._zoom_step(1);z=c.zoom
        c.mx=c.my=-1;before=c.grab().toImage()
        drag(c,100,180)
        assert c.pan_y==pytest.approx(80/(c._price_height()-26)) and c.zoom==z
        assert c._drag_y is None
        c.mx=c.my=-1;after=c.grab().toImage();assert before!=after
        drag(c,180,100);assert c.pan_y==pytest.approx(0)
        drag(c,180,100);assert c.pan_y==pytest.approx(-80/(c._price_height()-26))
        drag(c,100,200);assert c.pan_y!=0
        c._zoom_step(0);assert c.zoom==1 and c.pan_y==0
    finally:c.close()


def test_math_pan_no_change_zoom_or_series(app):
    rows=candles();series=(Q._ema_series(Q._hl2(rows),21),*Q._bb_series(Q._hl2(rows),20,2.1))
    fit=Q._chart_geometry(rows,series,1,900)
    assert Q._chart_geometry(rows,series,1,900,pan_y=1)==fit
    a=Q._chart_geometry(rows,series,3,900);b=Q._chart_geometry(rows,series,3,900,pan_y=.5)
    assert b[0]==a[0] and b[3:]==a[3:]
    assert b[2]-b[1]==pytest.approx(a[2]-a[1])
    assert b[1]-a[1]==pytest.approx(.5*(a[2]-a[1]))
    assert b[2]-a[2]==pytest.approx(.5*(a[2]-a[1]))


def test_data_refresh_and_symbol_change(app):
    c=chart(app)
    try:
        c._zoom_step(1);drag(c,90,160);old=c.pan_y
        rows=candles();rows[-1][4]+=0.2
        c.set_top({'symbol':'XAUUSD','ohlc':rows});assert c.pan_y==old
        c.set_top({'symbol':'XAGUSD','ohlc':rows});assert c.pan_y==0 and c.zoom>1
        c.grab()
    finally:c.close()


def test_wheel_preserved_and_fit_by_zoom_out(app):
    c=chart(app)
    try:
        def wheel(delta):
            e=QWheelEvent(QPointF(100,100),QPointF(100,100),QPoint(),QPoint(0,delta),Qt.NoButton,Qt.NoModifier,Qt.NoScrollPhase,False)
            QApplication.sendEvent(c,e)
        wheel(120);assert c.zoom==pytest.approx(1.25)
        drag(c,100,170);assert c.pan_y!=0
        wheel(-120);assert c.zoom==1 and c.pan_y==0
    finally:c.close()


def test_tidak_drag_pada_axis_tombol_kanan_dan_tanpa_data(app):
    c=chart(app)
    try:
        c._zoom_step(1)
        drag(c,100,160,x=875);assert c.pan_y==0
        send(c,QEvent.MouseButtonPress,250,100,Qt.RightButton,Qt.RightButton)
        send(c,QEvent.MouseMove,250,160,Qt.NoButton,Qt.RightButton)
        send(c,QEvent.MouseButtonRelease,250,160,Qt.RightButton,Qt.NoButton)
        assert c.pan_y==0
        c.set_top({'symbol':'XAUUSD','ohlc':[]});drag(c,100,160);assert c.pan_y==0
    finally:c.close()


def test_tf_berubah_reset_pan_dan_zoom(app,monkeypatch):
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda s:None)
    d=Q.Dash();d._apply_cf=lambda *_:None;d.show();app.processEvents()
    try:
        d.chart.set_top({'symbol':'XAUUSD','ohlc':candles()});d.chart._zoom_step(1)
        drag(d.chart,100,150);assert d.chart.pan_y!=0
        d._set_tf('H1');assert d.chart.zoom==1 and d.chart.pan_y==0
    finally:d.close()
