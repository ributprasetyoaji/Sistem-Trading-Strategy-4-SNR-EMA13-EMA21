"""AO berada di dalam satu widget chart; interaksi chart tetap aman."""
import os,sys
from pathlib import Path
from types import SimpleNamespace
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import pytest
from PySide6.QtCore import QEvent,QPoint,QPointF,Qt
from PySide6.QtGui import QMouseEvent,QWheelEvent
from PySide6.QtWidgets import QApplication
import cc_qtdashboard as Q
from test_chart_tf_zoom_v454 import candles,Label


@pytest.fixture(scope='module')
def app():return QApplication.instance() or QApplication([])


def event(chart,kind,x,y,button,buttons):
    pt=QPointF(x,y);ev=QMouseEvent(kind,pt,pt,pt,button,buttons,Qt.NoModifier)
    QApplication.sendEvent(chart,ev)


def test_satu_widget_paint_ao_di_bawah_chart(app,monkeypatch):
    app.setStyleSheet(Q.QSS);monkeypatch.setattr(Q.Dash,'_poll_loop',lambda s:None)
    d=Q.Dash();d.show();app.processEvents()
    try:
        assert not hasattr(d,'ao_chart') and not hasattr(Q,'AwesomePanel')
        d.chart.set_top({'symbol':'XAUUSD','ohlc':candles(260)})
        for w,h in ((1024,740),(1306,824),(1566,900),(1920,1080)):
            d.resize(w,h);app.processEvents();c=d.chart
            assert c.parentWidget().layout().indexOf(c)>=0
            assert c.geometry().bottom()<c.parentWidget().height()
            cut=c._price_height()
            assert 120 <= cut < c.height() and 58 <= c.height()-cut<=86
            image=c.grab().toImage()
            reds=greens=0
            for y in range(cut+20,c.height()-7):
                for x in range(4,c.width()-56):
                    col=image.pixelColor(x,y)
                    if col.red()>180 and col.green()<130 and col.blue()<150:reds+=1
                    if col.green()>150 and col.red()<100 and col.blue()<200:greens+=1
            assert reds>5 and greens>5
    finally:d.close()


def test_drag_di_ao_tidak_menggeser_harga_tapi_wheel_berfungsi(app):
    d=SimpleNamespace(tf='M15',lb_chsym=Label(),lb_chpx=Label(),lb_chpct=Label(),_aph=False)
    c=Q.Chart(d);c.resize(900,300);c.set_top({'symbol':'XAUUSD','ohlc':candles()});c.show();app.processEvents()
    try:
        c._zoom_step(1); y=c._price_height()+20
        event(c,QEvent.MouseButtonPress,100,y,Qt.LeftButton,Qt.LeftButton)
        event(c,QEvent.MouseMove,100,y+20,Qt.NoButton,Qt.LeftButton)
        event(c,QEvent.MouseButtonRelease,100,y+20,Qt.LeftButton,Qt.NoButton)
        assert c.pan_y==0
        pos=QPointF(100,y);ev=QWheelEvent(pos,pos,QPoint(),QPoint(0,120),Qt.NoButton,Qt.NoModifier,Qt.NoScrollPhase,False)
        QApplication.sendEvent(c,ev);assert c.zoom==pytest.approx(1.25**2)
        y=80
        event(c,QEvent.MouseButtonPress,100,y,Qt.LeftButton,Qt.LeftButton)
        event(c,QEvent.MouseMove,100,y+30,Qt.NoButton,Qt.LeftButton)
        event(c,QEvent.MouseButtonRelease,100,y+30,Qt.LeftButton,Qt.NoButton)
        assert c.pan_y==pytest.approx(30/(c._price_height()-26))
        c._zoom_step(0);assert c.pan_y==0 and c.zoom==1
    finally:c.close()
