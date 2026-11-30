"""UI and event-log restoration. MT5 API is faked; no broker trades."""
import math,os,sys,threading,urllib.request,json
from pathlib import Path
from types import SimpleNamespace as N
import pytest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'python'),str(ROOT/'tests')]
from PySide6.QtWidgets import QApplication
import cc_qtdashboard as Q
from cc_monitor_mt5 import Monitor
from cc_s4_schedule import DashboardDraft,ScheduleStore
from experimental.connected_runtime import ConnectedRuntime
from command_center import make_server
from test_monitor import FakeMT5
from test_entry2_full_chain_fake import prepare

TFS=['M1','M5','M15','M30','H1','H4','D1','W1','MN']
class Label:
    def setText(self,*a):pass
    def setStyleSheet(self,*a):pass

def rows(n=300):
    result=[]
    for i in range(n):
        op=100+i*.02+math.sin(i/8);close=op+(.3 if i%2 else -.2)
        result.append([1700000000+i*60,op,max(op,close)+.3,min(op,close)-.2,close])
    return result

@pytest.fixture(scope='module')
def app():return QApplication.instance() or QApplication([])

def test_hl2_ema_and_two_bollinger_band_formulas():
    v=rows();hl=Q._hl2(v)
    assert hl[0]==pytest.approx((v[0][2]+v[0][3])/2) and hl[0]!=v[0][4]
    ema=Q._ema_series(hl,120);assert ema[:119]==[None]*119
    assert ema[119]==pytest.approx(sum(hl[:120])/120)
    middle,upper,lower=Q._bb_series(hl,20,2.1);m3,u3,l3=Q._bb_series(hl,20,3.)
    assert middle[:19]==[None]*19 and middle[-1]==pytest.approx(sum(hl[-20:])/20)
    assert m3[-1]==middle[-1] and u3[-1]>=upper[-1]>=middle[-1]>=lower[-1]>=l3[-1]
    ao=Q._awesome_series(v);assert ao[:33]==[None]*33
    assert ao[-1]==pytest.approx(sum(hl[-5:])/5-sum(hl[-34:])/34)

@pytest.mark.parametrize('tf',TFS)
def test_all_timeframes_render_hl2_ema_bollinger_and_ao(tf,app,monkeypatch):
    e_calls=[];b_calls=[];actual=rows(300)
    orig_e=Q._ema_series;orig_b=Q._bb_series
    paths=[];base_painter=Q.QPainter
    class PainterSpy(base_painter):
        def drawPath(self,path):
            pen=self.pen();paths.append((pen.color().name(),pen.widthF(),path.elementCount()))
            return super().drawPath(path)
    monkeypatch.setattr(Q,'QPainter',PainterSpy)
    def ema(values,period):e_calls.append((list(values),period));return orig_e(values,period)
    def bb(values,period,dev):b_calls.append((list(values),period,dev));return orig_b(values,period,dev)
    monkeypatch.setattr(Q,'_ema_series',ema);monkeypatch.setattr(Q,'_bb_series',bb)
    chart=Q.Chart(N(tf=tf,lb_chsym=Label(),lb_chpx=Label(),lb_chpct=Label(),_aph=False));chart.resize(850,400)
    chart.set_top({'symbol':'XAUUSD','ohlc':actual,'digits':2,'chart_source_kind':'MT5'})
    try:
        assert not chart.grab().isNull()
        assert {x[1] for x in e_calls}==({8,13,21,120} if tf in TFS[:4] else {8,21,120})
        assert {(x[1],x[2]) for x in b_calls}=={(20,2.1),(20,3.0)}
        assert all(x[0]==Q._hl2(actual) for x in e_calls+b_calls)
        assert any(c==Q.RED and w==3 and n>1 for c,w,n in paths)
        assert len([x for x in paths if x[0]==Q._BB_L_C and x[2]>1])>=4
        assert len(chart.ao_values)==len(actual) and chart.ao_values[-1] is not None
        chart._zoom_step(1);assert not chart.grab().isNull()
    finally:chart.close()

def test_indicator_warmup_and_offline_safe(app):
    class L:
        def __init__(self):self.value=''
        def setText(self,s):self.value=s
        def setStyleSheet(self,*_):pass
    sym,px,pct=L(),L(),L();c=Q.Chart(N(tf='H1',lb_chsym=sym,lb_chpx=px,lb_chpct=pct,_aph=False));c.resize(800,360)
    try:
        c.set_top({'symbol':'X','ohlc':rows(20)});assert not c.grab().isNull()
        c.set_top({'symbol':'X','ohlc':[],'chart_message':'MT5 offline'});assert not c.grab().isNull()
        assert px.value=='-' and pct.value=='-'
    finally:c.close()

def test_runtime_logs_real_state_changes_dedupe_and_bounded(tmp_path):
    m=Monitor(FakeMT5(),data_dir=str(tmp_path));rt=ConnectedRuntime(m)
    rt.run_once();rt.run_once()
    events=rt.latest()['log']
    assert sum('MENUNGGU KONFIGURASI RISIKO' in e['msg'] for e in events)==1
    for n in range(150):rt._set(state='TEST_%d'%n)
    assert len(rt.latest()['log'])==100
    rt._set(state='TOKEN=SECRET / bad');assert 'SECRET' not in str(rt.latest()['log'])
    m.close()

def test_status_http_exposes_actual_runtime_log(tmp_path):
    m=Monitor(FakeMT5(),data_dir=str(tmp_path));rt=ConnectedRuntime(m);rt.run_once()
    server=make_server(m,0,runtime=rt);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        with urllib.request.urlopen('http://127.0.0.1:%d/api/status'%server.server_port,timeout=3) as f:s=json.load(f)
        assert s['log']==rt.latest()['log'] and any('MENUNGGU KONFIGURASI' in x['msg'] for x in s['log'])
        assert not m.api.orders
    finally:server.shutdown();server.server_close();thread.join();m.close()

def test_fake_entry_and_news_close_appear_in_execution_log(tmp_path,monkeypatch):
    from datetime import datetime,timedelta
    from cc_s4_schedule import WIB
    rt,b,data,pnl,calls,ledger,now=prepare(tmp_path,monkeypatch)
    assert rt.run_once()['state']=='SIKLUS_DEMO_SELESAI'
    assert any(e['tag']=='BUY' and 'terverifikasi terbatas' in e['msg'] for e in rt.latest()['log'])
    store=ScheduleStore(tmp_path/'s4_schedule.json');snap=store.snapshot();d=snap['data']
    event=datetime.fromtimestamp(now,WIB)+timedelta(minutes=20)
    d['news']['events']=[{'date':event.strftime('%Y-%m-%d'),'time':event.strftime('%H:%M'),'currency':'USD','title':'FAKE'}]
    store.save(d,snap['revision'],news_confirmed=True)
    assert rt.run_once()['state']=='EXIT_SELESAI_TANPA_ENTRY'
    assert any(e['tag']=='CLOSE' and 'terverifikasi terbatas' in e['msg'] for e in rt.latest()['log'])

def test_uncertain_fake_order_is_not_claimed_as_confirmed(tmp_path,monkeypatch):
    rt,b,data,pnl,calls,ledger,now=prepare(tmp_path,monkeypatch)
    b.behavior='partial';rt.run_once()
    log=rt.latest()['log']
    assert any('hasil belum terverifikasi' in e['msg'] for e in log)
    assert not any(e['tag']=='BUY' and 'terverifikasi terbatas' in e['msg'] for e in log)

def test_qt_shows_demo_market_live_account_warning_and_escaped_log(tmp_path,monkeypatch,app):
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda self:None)
    monkeypatch.setattr(Q.Dash,'_tf_refresh',lambda *_:None)
    monkeypatch.setattr(Q,'DashboardDraft',lambda _:DashboardDraft(tmp_path/'dashboard_draft.json'))
    monkeypatch.setattr(Q,'ScheduleStore',lambda _:ScheduleStore(tmp_path/'schedule.json'))
    m=Monitor(FakeMT5(),data_dir=str(tmp_path));rt=ConnectedRuntime(m);rt.run_once();s=m.status()
    s.update(s4_runtime=rt.latest(),s4_runtime_protocol='S4_RUNTIME_V1',monitor_only=False,log=rt.latest()['log'])
    d=Q.Dash();d.active_port=8082;d._ui_engine_ok=True
    try:
        d.snap=s;d._apply(s)
        assert 'AKUN DEMO' in d.lb_status.text() and 'DATA PASAR MT5' in d.lb_status.text()
        assert 'HARGA LAMA' in d.lb_status.text()
        assert 'EKSPERIMENTAL' not in d.lb_status.text() and 'MENUNGGU KONFIGURASI' in d.txt.toPlainText()
        s['mode']='LIVE';s['log']=[{'ts':'12:00','tag':'INFO','msg':'<img src="http://example.invalid/a">'}]
        d._apply(s)
        assert 'AKUN LIVE' in d.lb_status.text() and 'BELUM DIIZINKAN' in d.lb_status.text()
        assert '<img src=' in d.txt.toPlainText() and '<img src="http://example.invalid/a"' not in d.txt.toHtml()
        d._main_switch_offline();assert 'OFFLINE' in d.txt.toPlainText()
    finally:d.close();m.close()


def test_market_label_does_not_claim_fresh_prices_when_missing():
    assert 'BELUM TERSEDIA' in Q._account_market_label('DEMO',True,[])
    assert 'HARGA LAMA' in Q._account_market_label('DEMO',True,[{'status':'DATA LAMA'}])
    assert 'HARGA LAMA' not in Q._account_market_label('DEMO',True,[{'status':'MONITOR'}])
    assert 'LIVE' in Q._account_market_label('LIVE',True,[]) and 'DEMO' not in Q._account_market_label('LIVE',True,[])
    assert Q._account_market_label('DEMO',False,[])=='MT5 OFFLINE'


def test_demo_chart_rejects_simulated_or_missing_source():
    class Client:
        source='SIMULASI'
        def chart(self,*args):
            return json.dumps({'ok':True,'symbol':'X','tf':'M1','source':self.source,'ohlc':rows(30)}),200
    d=N(active_port=8082,client=Client(),snap={'mode':'DEMO','terminal':'MT5'})
    assert Q.Dash._fetch_chart(d,'X','M1') is None
    d.client.source='';assert Q.Dash._fetch_chart(d,'X','M1') is None
    d.client.source='MT5';assert len(Q.Dash._fetch_chart(d,'X','M1'))==30
