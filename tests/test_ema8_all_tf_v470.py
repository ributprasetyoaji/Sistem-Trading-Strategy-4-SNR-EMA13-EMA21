import os,sys
from pathlib import Path
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import pytest
import cc_qtdashboard as Q
from PySide6.QtWidgets import QApplication

class L:
    def setText(self,*a):pass
    def setStyleSheet(self,*a):pass
class Dash:
    def __init__(self,tf):
        self.tf=tf;self.lb_chsym=L();self.lb_chpx=L();self.lb_chpct=L();self._aph=False

@pytest.mark.parametrize('tf',['M1','M5','M15','M30','H1','H4','D1','W1','MN'])
def test_ema8_ada_di_render_setiap_timeframe(tf,monkeypatch):
    app=QApplication.instance() or QApplication([])
    calls=[];old=Q._ema_series
    def spy(values,period):
        output=old(values,period)
        calls.append((period,len(values),output[-1] if output else None))
        return output
    monkeypatch.setattr(Q,'_ema_series',spy)
    ohlc=[(1700000000+i*60,100+i*.1,101+i*.1,99+i*.1,100.2+i*.1) for i in range(160)]
    chart=Q.Chart(Dash(tf));chart.resize(800,400)
    chart.set_top({'symbol':'XAUUSD','price':116,'digits':2,'ohlc':ohlc})
    assert not chart.grab().isNull()
    assert any(n==8 and length==160 and value is not None for n,length,value in calls)
    assert any(n==21 for n,_,_ in calls)
    assert any(n==120 and length==160 and value is not None for n,length,value in calls)
