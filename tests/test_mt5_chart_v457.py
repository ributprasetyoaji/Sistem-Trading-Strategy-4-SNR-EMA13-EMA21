"""Regresi: MT5 real class -> HTTP chart -> dashboard LIVE, tanpa terminal."""
import math
import os
import sys
import threading
from pathlib import Path
from types import SimpleNamespace
import pytest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import cc_broker as B
import cc_dashboard as API
import cc_qtdashboard as Q
from PySide6.QtWidgets import QApplication

TFS=('M1','M5','M15','M30','H1','H4','D1','W1','MN')

class FakeMetaTrader5:
    def __init__(self):
        self.calls=[]
        for i,tf in enumerate(TFS):
            setattr(self,'TIMEFRAME_'+('MN1' if tf=='MN' else tf), 100+i)
    def copy_rates_from_pos(self,symbol,tf,pos,count):
        self.calls.append((symbol,tf,pos,count))
        r=[]
        for i in range(300):
            op=100+tf+i*.001+math.sin(i/10)*.1
            r.append((1700000000+i*900,op,op+.4,op-.3,op+.2,1))
        return {name:[x[k] for x in r] for k,name in enumerate(('time','open','high','low','close','tick_volume'))}

class Label:
    def setText(self,*_):pass
    def setStyleSheet(self,*_):pass

@pytest.mark.parametrize('tf',TFS)
def test_mt5_sumber_harus_diterima_dashboard_dan_tf_benar(tf,monkeypatch):
    app=QApplication.instance() or QApplication([])
    fake=FakeMetaTrader5();monkeypatch.setattr(B,'mt5',fake)
    broker=B.MT5Broker({},log=lambda *a:None)
    srv=API.make_server(SimpleNamespace(broker=broker,resolved={'XAUUSD':'XAUUSDm'}),0,'')
    thread=threading.Thread(target=srv.serve_forever,daemon=True);thread.start()
    try:
        d=Q.Dash.__new__(Q.Dash);d.client=Q.EngineClient();d.active_port=srv.server_port;d.tf=tf;d._tf_cache={}
        d.snap={'mode':'LIVE','terminal':'MT5','account':{'server':'Test-Server','login':123}}
        class Sink:
            def set_top(self,t):self.top=t
        d.chart=Sink();d._tf_refresh({'symbol':'XAUUSD','digits':2})
        top=d.chart.top
        assert len(top['ohlc'])==300, top.get('chart_notice')
        assert not top['chart_notice']
        assert 'MT5 | XAUUSDm | Test-Server' in top['chart_source']
        assert fake.calls[-1]==('XAUUSDm',100+TFS.index(tf),0,500)
        assert top['ohlc'][-1][0]==1700000000+299*900
        cd=SimpleNamespace(tf=tf,lb_chsym=Label(),lb_chpx=Label(),lb_chpct=Label(),_aph=False)
        chart=Q.Chart(cd);chart.resize(800,300);chart.set_top(top)
        assert not chart.grab().isNull()
    finally:
        srv.shutdown();srv.server_close();thread.join()


def test_sumber_benar_bukan_menonaktifkan_validasi_sumber():
    assert B.MT5Broker.kind=='MT5'
    assert B.MT4Broker.kind=='MT4'

def test_reproduksi_v455_unknown_ditolak_lalu_jadi_kosong(monkeypatch):
    """Memastikan akar regresi: sumber UNKNOWN bukan data MT5 yang salah."""
    monkeypatch.delattr(B.MT5Broker,'kind')
    monkeypatch.setattr(B,'mt5',FakeMetaTrader5())
    broker=B.MT5Broker({},log=lambda *a:None)
    srv=API.make_server(SimpleNamespace(broker=broker,resolved={'XAUUSD':'XAUUSDm'}),0,'')
    thread=threading.Thread(target=srv.serve_forever,daemon=True);thread.start()
    try:
        d=Q.Dash.__new__(Q.Dash);d.client=Q.EngineClient();d.active_port=srv.server_port
        d.snap={'mode':'LIVE','terminal':'MT5'}
        body,code=d.client.chart(srv.server_port,'XAUUSD','M15')
        import json
        assert code==200 and json.loads(body)['source']=='UNKNOWN'
        assert d._fetch_chart('XAUUSD','M15') is None
    finally:
        srv.shutdown();srv.server_close();thread.join()
