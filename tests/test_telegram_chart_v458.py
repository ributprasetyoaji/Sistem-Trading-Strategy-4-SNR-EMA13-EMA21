import os, sys, json, threading, time, urllib.request
from pathlib import Path
from types import SimpleNamespace
import pytest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import cc_telegram_s4 as TG
import cc_dashboard as API
import cc_broker as B
import cc_qtdashboard as Q
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer

TOKEN='123456:'+('A'*30)


def test_submit_uji_simpan_restart_tanpa_log_umum(tmp_path):
    path=str(tmp_path/'data'/'telegram_s4_local.json');sent=[]
    def sender(token,chat,text):
        sent.append((token,chat,text));return token==TOKEN and chat=='123456789'
    tg=TG.Telegram(path,sender)
    assert tg.status()['state']=='BELUM TERTAUT'
    assert not tg.submit('salah','123456789')[0] and not os.path.exists(path)
    assert not tg.submit(TOKEN,'999')[0] and not os.path.exists(path)
    assert tg.submit(TOKEN,'123456789')[0]
    assert json.loads(Path(path).read_text())['connections'][0]['token']==TOKEN
    assert TOKEN not in json.dumps(tg.status())
    tg.log('INFO','ready token='+TOKEN);tg._queue.join()
    assert len(sent)==2  # one failed attempt and one successful test; no log
    tg2=TG.Telegram(path,sender);tg2._queue.join()
    assert tg2.status()['configured'] and len(sent)==2  # no restart notification


def test_tidak_blokir_event_saat_telegram_lambat(tmp_path):
    gate=threading.Event(); entered=threading.Event()
    def sender(tok,chat,text):
        if 'pesan uji' not in text:entered.set();gate.wait(2)
        return True
    tg=TG.Telegram(str(tmp_path/'tg.json'),sender)
    assert tg.submit(TOKEN,'123456789')[0]
    t=time.monotonic();tg.event('entry','S4','test')
    assert time.monotonic()-t<0.5
    assert entered.wait(1);gate.set();tg._queue.join()


def test_http_status_submit_dan_cross_origin(tmp_path):
    tg=TG.Telegram(str(tmp_path/'tg.json'), lambda *_:True)
    srv=API.make_server(SimpleNamespace(telegram=tg),0,'')
    assert srv.server_address[0]=='127.0.0.1'
    th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
    url='http://127.0.0.1:%s'%srv.server_port
    try:
        data=json.dumps({'token':TOKEN,'chat_id':'123456789'}).encode()
        req=urllib.request.Request(url+'/api/telegram_submit',data=data,headers={'Content-Type':'application/json','Origin':'https://evil.example'})
        with pytest.raises(urllib.error.HTTPError) as ex:urllib.request.urlopen(req)
        assert ex.value.code==403 and not tg.status()['configured']
        req=urllib.request.Request(url+'/api/telegram_submit',data=data,headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(req) as r:assert json.load(r)['ok']
        with urllib.request.urlopen(url+'/api/telegram_status') as r:
            result=r.read().decode(); assert TOKEN not in result and 'TERTAUT' in result
    finally:srv.shutdown();srv.server_close();th.join()

@pytest.mark.parametrize('tf',['H4','D1','W1','MN1'])
def test_simulasi_riwayat_tf_atas_tersedia_dan_bukan_data_live(tf):
    b=B.SimulationBroker({},log=lambda *_:None,seed=5);b._tick_market()
    bars=b.copy_rates('XAUUSD',tf,500)
    assert b.is_sim and len(bars['close'])>=121
    assert bars['time']==sorted(set(bars['time']))
    if tf=='MN1':
        for t in bars['time']:assert time.gmtime(t).tm_mday==1


def test_qt_menu_settings_submit_ada_dan_berada_di_samping_on(monkeypatch):
    app=QApplication.instance() or QApplication([])
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda self:None)
    d=Q.Dash();d.show();app.processEvents()
    assert d.btn_settings.text().endswith('PENGATURAN')
    assert d.btn_settings.x() < d.btn_halt.x()
    def inspect():
        assert d._tg_submit.text()=='SUBMIT'
        assert d._tg_token.echoMode()==Q.QLineEdit.Password
        assert d._tg_status.text()=='ENGINE S4 OFFLINE'
        d._tg_dlg.close()
    QTimer.singleShot(20,inspect);d.btn_settings.click();d.close()

@pytest.mark.parametrize('tf',['H4','D1','W1','MN'])
def test_simulasi_chart_atas_engine_http_ke_qt(tf):
    app=QApplication.instance() or QApplication([])
    broker=B.SimulationBroker({},log=lambda *_:None,seed=6);broker._tick_market()
    srv=API.make_server(SimpleNamespace(broker=broker,resolved={}),0,'')
    th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
    try:
        d=Q.Dash.__new__(Q.Dash);d.client=Q.EngineClient();d.active_port=srv.server_port;d.tf=tf;d._tf_cache={}
        d.snap={'mode':'SIMULASI','terminal':'SIM','account':{'server':'SIM-SERVER','login':0}}
        class Sink:
            def set_top(self,t):self.top=t
        d.chart=Sink();d._tf_refresh({'symbol':'XAUUSD','digits':2})
        assert len(d.chart.top['ohlc'])>=121
        assert d.chart.top['chart_source_kind']=='SIMULASI'
        assert d.chart.top['chart_notice']==''
        class Label:
            def setText(self,*a):pass
            def setStyleSheet(self,*a):pass
        cd=SimpleNamespace(tf=tf,lb_chsym=Label(),lb_chpx=Label(),lb_chpct=Label(),_aph=False)
        c=Q.Chart(cd);c.resize(800,300);c.set_top(d.chart.top)
        assert not c.grab().isNull()
    finally:srv.shutdown();srv.server_close();th.join()


def test_qt_submit_ke_engine_sampai_log_terkirim(tmp_path,monkeypatch):
    from PySide6.QtTest import QTest
    app=QApplication.instance() or QApplication([])
    msgs=[];tg=TG.Telegram(str(tmp_path/'telegram.json'),lambda tok,chat,text:msgs.append(text) or True)
    srv=API.make_server(SimpleNamespace(telegram=tg),0,'')
    th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda self:None)
    d=Q.Dash();d.active_port=srv.server_port;d._ui_engine_ok=True
    def do_submit():
        d._tg_token.setText(TOKEN);d._tg_chat.setText('123456789');d._tg_submit.click()
        def check():
            if tg.status()['configured']:
                assert 'TERTAUT' in d._tg_status.text()
                d._tg_dlg.close()
            else: QTimer.singleShot(50,check)
        QTimer.singleShot(100,check)
    QTimer.singleShot(50,do_submit)
    QTimer.singleShot(5000,lambda: d._tg_dlg and d._tg_dlg.close())
    try:
        d._open_settings()
        assert tg.status()['configured']
        assert 'berhasil tertaut' in msgs[0]
        tg.log('INFO','TEST S4');tg._queue.join()
        assert not any('TEST S4' in m for m in msgs)
    finally:d.close();srv.shutdown();srv.server_close();th.join()

@pytest.mark.parametrize('payload',['[]','null','{"token":1,"chat_id":2}','{broken'])
def test_konfigurasi_telegram_rusak_tidak_menghentikan_engine(tmp_path,payload):
    path=tmp_path/'tg.json';path.write_text(payload)
    tg=TG.Telegram(str(path),lambda *_:True)
    assert not tg.status()['configured']


def test_chart_timestamp_invalid_aman():
    assert Q._chart_time_label(10**30,'MN','MT5')=='--'
