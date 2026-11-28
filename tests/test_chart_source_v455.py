"""Pengujian provenance chart, cache cepat, dan transisi sumber."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'python'))
import cc_qtdashboard as Q

class Chart:
    def set_top(self, top): self.top=top
class Client:
    def __init__(self):self.calls=0;self.source='SIMULASI';self.sym='XAUUSDm';self.fail=False
    def chart(self,port,sym,tf):
        self.calls+=1
        if self.fail:return '',0
        return json.dumps({'ok':True,'symbol':sym,'tf':tf,'source':self.source,
                           'broker_symbol':self.sym,
                           'ohlc':[[1000,10,12,9,11],[1900,11,13,10,12]]}),200

def make():
    d=Q.Dash.__new__(Q.Dash);d.client=Client();d.chart=Chart();d.active_port=8082;d.tf='M15';d._tf_cache={}
    d.snap={'mode':'SIMULASI','terminal':'SIM','account':{'login':'demo','server':'demo'}}
    return d

def test_simulasi_live_tidak_tercampur_dan_server_ditampilkan():
    d=make();top={'symbol':'XAUUSD'}
    with patch.object(Q.time,'time',return_value=100): d._tf_refresh(top)
    assert d.client.calls==1 and 'SIMULASI' in d.chart.top['chart_source']
    d.snap={'mode':'LIVE','terminal':'MT5','account':{'login':'real','server':'Broker-Live'}}
    d.client.fail=True
    with patch.object(Q.time,'time',return_value=101):d._tf_refresh(top)
    assert d.client.calls==2 and not d.chart.top['ohlc']
    d.client.fail=False # Endpoint masih simulasi saat status mengaku live: tolak.
    with patch.object(Q.time,'time',return_value=102):d._tf_refresh(top)
    assert not d.chart.top['ohlc']
    d.client.source='MT5'
    with patch.object(Q.time,'time',return_value=103):d._tf_refresh(top)
    assert d.chart.top['ohlc'] and 'XAUUSDm' in d.chart.top['chart_source']
    assert 'Broker-Live' in d.chart.top['chart_source'] and 'WIB' in d.chart.top['chart_source']
    d.snap['account']['server']='Broker-Live-2';d.client.fail=True
    with patch.object(Q.time,'time',return_value=104):d._tf_refresh(top)
    assert not d.chart.top['ohlc']

def test_refresh_lima_detik_dan_age_cache_saat_gagal():
    d=make();top={'symbol':'XAUUSD'}
    with patch.object(Q.time,'time',return_value=100):d._tf_refresh(top)
    with patch.object(Q.time,'time',return_value=104):d._tf_refresh(top)
    assert d.client.calls==1
    with patch.object(Q.time,'time',return_value=105):d._tf_refresh(top)
    assert d.client.calls==2
    d.client.fail=True
    with patch.object(Q.time,'time',return_value=115):d._tf_refresh(top)
    assert d.chart.top['ohlc'] and '10s' in d.chart.top['chart_notice']

def test_tidak_bergantung_zona_waktu_vps():
    # Epoch 0 adalah 00:00 UTC = 07:00 WIB.
    assert Q._chart_time_label(0,'M15')=='07:00'
    assert Q._chart_time_label(0,'M15','MT4')=='00:00'

def test_tandai_offline():
    d=make();d.chart.top={'symbol':'XAUUSD','ohlc':[[1,2,3,1,2]]}
    d._chart_offline_notice('Engine offline; data chart terakhir')
    assert 'offline' in d.chart.top['chart_notice'] and d.chart.top['ohlc']

def test_mt5_copyrates_pakai_broker_symbol_tf_dan_bar_terkini(monkeypatch):
    import cc_broker as B
    import pytest
    class FakeMT5:
        pass
    f=FakeMT5();calls=[]
    for i,tf in enumerate(('M1','M5','M15','M30','H1','H4','D1','W1','MN1')):
        setattr(f,'TIMEFRAME_'+tf,1000+i)
    rows={'time':[100,200], 'open':[10.,11.], 'high':[12.,13.],
          'low':[9.,10.], 'close':[11.,12.], 'tick_volume':[7,8]}
    def copy(sym,tf,pos,count):
        calls.append((sym,tf,pos,count));return rows
    f.copy_rates_from_pos=copy
    monkeypatch.setattr(B,'mt5',f)
    import threading
    b=B.MT5Broker.__new__(B.MT5Broker); b._ipc=threading.RLock()
    for i,tf in enumerate(('M1','M5','M15','M30','H1','H4','D1','W1','MN1')):
        result=b.copy_rates('XAUUSDm',tf,260)
        assert result==rows
        assert calls[-1]==('XAUUSDm',1000+i,0,260)

def test_riwayat_500_dihitung_indikator_sebelum_fit_260(monkeypatch):
    import os, math
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from PySide6.QtWidgets import QApplication
    app=QApplication.instance() or QApplication([])
    class Label:
        def setText(self,*args):pass
        def setStyleSheet(self,*args):pass
    d=SimpleNamespace(tf='H1',lb_chsym=Label(),lb_chpx=Label(),lb_chpct=Label(),_aph=False)
    rows=[[100000+i*3600,100+i*.01,101+i*.01,99+i*.01,100+i*.01] for i in range(500)]
    seen={}; original=Q._chart_geometry
    def geom(ohlc,series,*args,**kwargs):
        seen['ohlc']=ohlc;seen['series']=series
        return original(ohlc,series,*args,**kwargs)
    monkeypatch.setattr(Q,'_chart_geometry',geom)
    chart=Q.Chart(d);chart.resize(900,300);chart.set_top({'symbol':'X','ohlc':rows});chart.grab()
    assert len(seen['ohlc'])==260 and seen['ohlc'][0]==rows[-260]
    ema120=seen['series'][3]
    assert ema120==Q._ema_series(Q._hl2(rows),120)[-260:]
    assert ema120[0] is not None
