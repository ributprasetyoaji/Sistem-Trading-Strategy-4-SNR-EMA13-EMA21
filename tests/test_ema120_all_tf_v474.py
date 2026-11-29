"""EMA120 visual only: HL/2 exponential, red/thick on M1..MN."""
import math
import os
import sys
from pathlib import Path
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'python'))
import pytest
from PySide6.QtWidgets import QApplication
import cc_qtdashboard as Q
import cc_strategy3 as strategy

TFS = ['M1','M5','M15','M30','H1','H4','D1','W1','MN']

class Label:
    def setText(self, *a): pass
    def setStyleSheet(self, *a): pass

class Dash:
    def __init__(self, tf):
        self.tf=tf
        self.lb_chsym=self.lb_chpx=self.lb_chpct=Label()
        self._aph=False

@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])

def candles(n):
    # Close berbeda dari median supaya salah basis dapat terdeteksi.
    return [(1700000000+i*60, 100+i*.2, 104+i*.2, 100+i*.2, 100.1+i*.2)
            for i in range(n)]

def test_matematika_ema120_hl2():
    rows=candles(121)
    median=Q._hl2(rows)
    assert median[0]==102 and median[-1]==126
    out=Q._ema_series(median, 120)
    assert out[:119] == [None]*119
    assert math.isclose(out[119], sum(median[:120])/120, abs_tol=1e-12)
    expect=median[120]*(2/121)+out[119]*(119/121)
    assert math.isclose(out[120], expect, abs_tol=1e-12)
    assert out != Q._ema_series([x[4] for x in rows], 120)
    assert Q._ema_series(median[:119],120)==[None]*119

@pytest.mark.parametrize('tf', TFS)
def test_chart_gambar_ema120_hl2_merah_tebal(tf, app, monkeypatch):
    paths=[]; actual=[]; original_ema=Q._ema_series
    original_painter=Q.QPainter
    class PainterSpy(original_painter):
        def drawPath(self, path):
            pen=self.pen()
            paths.append((pen.color().name(),pen.widthF(),path.elementCount()))
            return super().drawPath(path)
    def ema_spy(values, period):
        out=original_ema(values,period)
        if period==120:actual.append((list(values),out))
        return out
    monkeypatch.setattr(Q,'QPainter',PainterSpy)
    monkeypatch.setattr(Q,'_ema_series',ema_spy)
    rows=candles(180)
    chart=Q.Chart(Dash(tf)); chart.resize(850,400)
    chart.set_top({'symbol':'XAUUSD','price':130,'digits':2,'ohlc':rows})
    assert not chart.grab().isNull()
    assert actual and actual[-1][0]==Q._hl2(rows)
    assert actual[-1][1][-1] is not None
    assert any(color==Q.RED and width==3 and count>=2 for color,width,count in paths)
    # Indikator visual ini bukan strategi trading.
    assert strategy.evaluate('XAUUSD',{}, {}, None)['status']=='WAIT'
    assert strategy.validate_execution('XAUUSD',{}, {}, 1,1)[0] is False

@pytest.mark.parametrize('tf', TFS)
def test_riwayat_kurang_menampilkan_peringatan(tf, app, monkeypatch):
    texts=[]; original_painter=Q.QPainter
    class PainterSpy(original_painter):
        def drawText(self, *args):
            texts.extend(a for a in args if isinstance(a,str))
            return super().drawText(*args)
    monkeypatch.setattr(Q,'QPainter',PainterSpy)
    chart=Q.Chart(Dash(tf));chart.resize(850,400)
    chart.set_top({'symbol':'XAUUSD','price':100,'digits':2,'ohlc':candles(119)})
    assert not chart.grab().isNull()
    assert any('EMA120: riwayat belum cukup' in t and '119' in t for t in texts)
