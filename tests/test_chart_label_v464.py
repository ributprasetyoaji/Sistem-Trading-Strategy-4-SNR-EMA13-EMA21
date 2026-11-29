"""Hilangkan label SIMULASI di chart tanpa mengubah sumber/status data."""
import os,sys
from pathlib import Path
from types import SimpleNamespace
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
from PySide6.QtWidgets import QApplication
import cc_qtdashboard as Q
from test_chart_tf_zoom_v454 import candles,Label
from test_chart_source_v455 import make


def test_hanya_hapus_label_simulasi_di_chart():
    assert Q._chart_source_display('SIMULASI | XAUUSD | SIM-SERVER | WIB')=='XAUUSD | SIM-SERVER | WIB'
    assert Q._chart_source_display(' simulasi | XAUUSD | WIB')=='XAUUSD | WIB'
    assert Q._chart_source_display('MT5 | XAUUSDm | Broker-Live | WIB')=='MT5 | XAUUSDm | Broker-Live | WIB'
    assert Q._chart_source_display('MT4 | GOLD | SERVER MT4')=='MT4 | GOLD | SERVER MT4'
    assert Q._chart_source_display('')==''
    assert Q._chart_source_display('SIMULASI-TEST | X')=='SIMULASI-TEST | X'


def test_metadata_sumber_tetap_ada_dan_render_memakai_formatter(monkeypatch):
    app=QApplication.instance() or QApplication([])
    d=make();d._tf_refresh({'symbol':'XAUUSD'})
    assert d.chart.top['chart_source_kind']=='SIMULASI' and 'SIMULASI' in d.chart.top['chart_source']
    assert 'SIMULASI' not in Q._chart_source_display(d.chart.top['chart_source'])
    ui=SimpleNamespace(tf='M15',lb_chsym=Label(),lb_chpx=Label(),lb_chpct=Label(),_aph=False)
    c=Q.Chart(ui);c.resize(900,300);c.set_top({'symbol':'XAUUSD','ohlc':candles(),'chart_source_kind':'SIMULASI',
                                              'chart_source':'SIMULASI | XAUUSD | SIM-SERVER | WIB'})
    calls=[];old=Q._chart_source_display
    monkeypatch.setattr(Q,'_chart_source_display',lambda x:calls.append(old(x)) or old(x))
    c.grab();assert calls and calls[-1]=='XAUUSD | SIM-SERVER | WIB'
    assert c.top['chart_source_kind']=='SIMULASI' and 'SIMULASI' in c.top['chart_source']
    c.close()
