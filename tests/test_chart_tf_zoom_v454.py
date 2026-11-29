"""Candle dan indikator tiap TF, endpoint broker, cache dan zoom dua sumbu."""
import json
import math
import os
import sys
import threading
import time
import urllib.request
from pathlib import Path
from types import SimpleNamespace
import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'python'))
import cc_qtdashboard as Q
import cc_dashboard as API
import cc_broker as B
from PySide6.QtWidgets import QApplication

TFS = ('M1', 'M5', 'M15', 'M30', 'H1', 'H4', 'D1', 'W1', 'MN')


def candles(n=260, base=100):
    rows=[]
    for i in range(n):
        op = base + i * .005 + math.sin(i / 8.)
        close = op + (0.2 if i % 2 else -0.2)
        rows.append([1700000000+i*300, op, max(op,close)+.2,
                     min(op,close)-.2, close])
    return rows


@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


class Label:
    def setText(self, *a): pass
    def setStyleSheet(self, *a): pass


@pytest.mark.parametrize('tf', TFS)
def test_paint_asli_pakai_indikator_yang_benar(tf, app, monkeypatch):
    periods, bbs = [], []
    original_ema, original_bb = Q._ema_series, Q._bb_series
    def e(vals, period):
        assert vals[0] == pytest.approx((rows[0][2] + rows[0][3])/2)
        periods.append(period)
        return original_ema(vals, period)
    def bb(vals, period, deviation):
        bbs.append((period, deviation))
        return original_bb(vals, period, deviation)
    monkeypatch.setattr(Q, '_ema_series', e)
    monkeypatch.setattr(Q, '_bb_series', bb)
    rows=candles()
    d=SimpleNamespace(tf=tf, lb_chsym=Label(), lb_chpx=Label(), lb_chpct=Label(), _aph=False)
    c=Q.Chart(d); c.resize(900,300); c.set_top({'symbol':'XAUUSD','ohlc':rows,'digits':2})
    c.grab()
    assert set(periods) == ({8,13,21,120} if tf in TFS[:4] else {8,21,120})
    assert set(bbs) == {(20,2.1),(20,3.0)}
    assert c.top['ohlc'] == rows


def test_zoom_dua_sumbu_dan_fit():
    rows=candles()
    vals=Q._hl2(rows)
    series=(Q._ema_series(vals,21),Q._ema_series(vals,120),*Q._bb_series(vals,20,3.0))
    fit=Q._chart_geometry(rows,series,1.0,900)
    z2=Q._chart_geometry(rows,series,2.0,900)
    z4=Q._chart_geometry(rows,series,4.0,900)
    assert fit[0] > z2[0] > z4[0]
    assert fit[4] < z2[4] < z4[4]  # tubuh candle bukan cuma jarak
    assert fit[2]-fit[1] > z2[2]-z2[1] > z4[2]-z4[1]
    for z in (z2,z4):
        assert (z[1]+z[2])/2 == pytest.approx(rows[-1][4])
    assert Q._chart_geometry(rows,series,1.,900) == fit


@pytest.mark.parametrize('tf',TFS)
def test_api_ambil_candle_broker_tf_yang_tepat(tf):
    class Broker:
        def copy_rates(self, symbol, timeframe, count):
            self.call=(symbol,timeframe,count)
            rows=candles(30,100+TFS.index(tf)*10)
            return {key:[r[i] for r in rows] for i,key in enumerate(('time','open','high','low','close'))}
    b=Broker(); srv=API.make_server(SimpleNamespace(broker=b,resolved={'XAUUSD':'GOLD.m'}),0,'')
    thread=threading.Thread(target=srv.serve_forever,daemon=True);thread.start()
    try:
        with urllib.request.urlopen('http://127.0.0.1:%d/api/chart?sym=XAUUSD&tf=%s&n=260' % (srv.server_port,tf)) as r:
            body=json.load(r)
        assert body['tf']==tf and body['symbol']=='XAUUSD' and len(body['ohlc'])==30
        assert body['broker_symbol']=='GOLD.m' and body['source']=='UNKNOWN'
        assert b.call == ('GOLD.m', 'MN1' if tf=='MN' else tf,260)
        assert body['ohlc'] == candles(30,100+TFS.index(tf)*10)
    finally:
        srv.shutdown();srv.server_close();thread.join()


def test_mt4_w1_mn1_bridge_and_mapping(monkeypatch):
    b=B.MT4Broker.__new__(B.MT4Broker); calls=[]
    b._cmd=lambda action,payload: calls.append((action,payload)) or '1,10,11,9,10,1;2,10,11,9,10,1'
    for tf in ('W1','MN1'):
        assert b.copy_rates('GOLD',tf,260)['time']==[1,2]
        assert calls[-1]==('RATES','GOLD|%s|260'%tf)
    mq4=(Path(__file__).resolve().parents[1]/'RBT_FX_Bridge.mq4').read_text()
    assert 'return(PERIOD_W1)' in mq4 and 'return(PERIOD_MN1)' in mq4
    assert 'if(t <= 0) continue;' in mq4


def test_gagal_dan_cache_tidak_bocor_tf():
    class Client:
        mode='ok'
        def chart(self,port,sym,tf):
            if self.mode == 'fail': raise OSError('offline')
            response={'ok': True,'symbol': sym, 'tf': tf,'ohlc': candles(30,100+TFS.index(tf)*10)}
            if self.mode == 'wrong': response['tf']='M5'
            return json.dumps(response),200
    class Chart:
        def set_top(self,v): self.top=v
    d=Q.Dash.__new__(Q.Dash);d.client=Client();d.active_port=8082;d._tf_cache={};d.chart=Chart()
    source={'symbol':'XAUUSD','ohlc':candles(30,999)}
    for tf in TFS:
        d.tf=tf;d._tf_refresh(source)
        assert d.chart.top['ohlc']==candles(30,100+TFS.index(tf)*10)
    d.tf='M15';d.client.mode='fail'; key=(8082,'XAUUSD','M15',None,None,None,None)
    d._tf_cache[key]=(candles(30,120),time.time()-31, {})
    d._tf_refresh(source);assert 'tersimpan' in d.chart.top['chart_notice']
    d._tf_cache.clear();d._tf_refresh(source);assert d.chart.top['ohlc']==[]
    assert 'belum tersedia' in d.chart.top['chart_message']
    d.client.mode='wrong'; d._tf_refresh(source);assert d.chart.top['ohlc']==[]


def test_data_rusak_dan_duplikat_ditolak():
    class Client:
        def chart(self,p,s,tf):
            r=candles(3);r[-1][0]=r[-2][0]
            return json.dumps({'ok':True,'tf':tf,'symbol':s,'ohlc':r}),200
    d=Q.Dash.__new__(Q.Dash); d.client=Client();d.active_port=8082
    assert d._fetch_chart('XAUUSD','M15') is None


def test_zoom_dengan_sl_tp_sangat_jauh_tetap_memperbesar_candle():
    rows=candles(); series=(Q._ema_series(Q._hl2(rows),21),)
    fit=Q._chart_geometry(rows,series,1.,900,sl=1.,tp=10000.)
    zi=Q._chart_geometry(rows,series,1.25,900,sl=1.,tp=10000.)
    zz=Q._chart_geometry(rows,series,2.,900,sl=1.,tp=10000.)
    assert fit[1] <= 1 and fit[2] >= 10000
    assert zi[2]-zi[1] < 20  # stop jauh tidak membuat chart terjepit saat zoom
    assert zi[2]-zi[1] > zz[2]-zz[1]
    assert zi[4] < zz[4]


def test_mt4_ea_mempertahankan_semua_bagian_payload():
    src=(Path(__file__).resolve().parents[1]/'RBT_FX_Bridge.mq4').read_text()
    assert 'if(act == "RATES")' in src
    assert 'for(int pi = 3; pi < ArraySize(parts); pi++)' in src
    assert 'pay += "|" + parts[pi];' in src


def test_zoom_tinggi_lebar_tubuh_dan_wick_dalam_piksel(app):
    d=SimpleNamespace(tf='M15', lb_chsym=Label(),lb_chpx=Label(),lb_chpct=Label(),_aph=False)
    c=Q.Chart(d);c.resize(900,300); rows=candles();c.set_top({'symbol':'XAUUSD','ohlc':rows,'digits':2})
    series=(Q._ema_series(Q._hl2(rows),21),)
    def ukuran():
        _,lo,hi,step,cw=Q._chart_geometry(rows,series,c.zoom,c.width())
        last=rows[-1]
        return cw, (last[2]-last[3])*(c.height()-26)/(hi-lo), (abs(last[4]-last[1]))*(c.height()-26)/(hi-lo)
    fit=ukuran();c._zoom_step(1); a=ukuran();c._zoom_step(1);b=ukuran()
    assert all(a[i]>fit[i] and b[i]>a[i] for i in range(3))
    c._zoom_step(-1); assert ukuran()==pytest.approx(a)
    c._zoom_step(0); assert ukuran()==pytest.approx(fit)
    # Real paint offscreen for clipped indicator and candle paths.
    for zoom in (1., 2., 6., 12.):
        c.zoom=zoom
        assert not c.grab().isNull()


def test_cache_dipisahkan_berdasarkan_port_pair_dan_tf():
    class Client:
        fail=False
        def chart(self,p,s,t):
            if self.fail: return '',0
            return json.dumps({'ok':True,'symbol':s,'tf':t,'ohlc':candles(30, p/100.)}),200
    class Chart:
        def set_top(self,v):self.top=v
    d=Q.Dash.__new__(Q.Dash);d.client=Client();d.active_port=8082;d._tf_cache={};d.tf='M1';d.chart=Chart()
    d._tf_refresh({'symbol':'XAUUSD'})
    d.client.fail=True
    d.active_port=8081; d._tf_refresh({'symbol':'XAUUSD'});assert d.chart.top['ohlc']==[]
    d.active_port=8082; d._tf_refresh({'symbol':'EURUSD'});assert d.chart.top['ohlc']==[]
    d.tf='M5';d._tf_refresh({'symbol':'XAUUSD'});assert d.chart.top['ohlc']==[]
    d.tf='M1';d._tf_refresh({'symbol':'XAUUSD'});assert d.chart.top['ohlc']==candles(30,80.82)


def test_warmup_ema_bb_and_values():
    rows=candles(121); vals=Q._hl2(rows)
    for per in (8,13,21,120):
        ema=Q._ema_series(vals,per)
        assert all(v is None for v in ema[:per-1])
        assert ema[per-1]==pytest.approx(sum(vals[:per])/per)
        assert ema[per]==pytest.approx(vals[per]*2/(per+1)+ema[per-1]*(1-2/(per+1)))
    for dev in (2.1,3.):
        middle,upper,lower=Q._bb_series(vals,20,dev)
        assert all(v is None for v in middle[:19])
        avg=sum(vals[:20])/20
        sd=(sum((v-avg)**2 for v in vals[:20])/20)**.5
        assert (middle[19],upper[19],lower[19])==pytest.approx((avg,avg+dev*sd,avg-dev*sd))
