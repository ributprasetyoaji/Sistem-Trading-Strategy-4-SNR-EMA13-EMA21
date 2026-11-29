import json, os, sys, threading, time, urllib.request
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import cc_telegram_s4 as TG
import cc_dashboard as API

T1='234567:'+('B'*30)
T2='345678:'+('C'*30)

def test_multibot_enable_disable_delete_reload(tmp_path):
    sent=[];p=tmp_path/'tg.json'
    tg=TG.Telegram(str(p),lambda t,c,m:sent.append((c,m)) or True)
    assert tg.submit(T1,'1010101','Bot satu')[0]
    assert tg.submit(T2,'2020202','Bot dua')[0]
    assert not tg.submit(T1,'1010101','Duplikat')[0]
    assert T1 not in json.dumps(tg.status()) and '1010101' not in json.dumps(tg.status())
    links=tg.status()['connections'];assert len(links)==2
    assert tg.event('entry','S4','e1',{'name':'AKUN'}, {'symbol':'XAUUSD'})
    tg._queue.join();assert [x[0] for x in sent[2:]]==['1010101','2020202']
    assert tg.change(links[0]['id'],'disable')[0]
    assert tg.event('closed','S4','c1',{}, {'pnl':-10},{'balance':100}, timestamp=0)
    tg._queue.join();assert sent[-1][0]=='2020202' and 'DETAIL PORTOFOLIO' in sent[-1][1]
    assert not tg.event('closed','MANUAL','m1')
    assert not tg.event('closed','S3','m2')
    assert not tg.event('log','S4','m3')
    assert tg.change(links[0]['id'],'enable')[0]
    assert tg.change(links[1]['id'],'delete')[0]
    restored=TG.Telegram(str(p),lambda *_:True)
    assert len(restored.status()['connections'])==1 and restored.status()['connections'][0]['enabled']
    if os.name!='nt':assert os.stat(p).st_mode & 0o077 == 0

def test_legacy_migration_atomic_and_no_restart_message(tmp_path):
    p=tmp_path/'tg.json';old=json.dumps({'token':T1,'chat_id':'123456789'});p.write_text(old)
    sent=[];tg=TG.Telegram(str(p),lambda t,c,m:sent.append(m) or True)
    assert tg.status()['connections'][0]['name']=='Sambungan lama'
    assert p.read_text()==old and sent==[]
    assert tg.submit(T2,'456789123','Bot baru')[0]
    disk=json.loads(p.read_text());assert disk['version']==2 and len(disk['connections'])==2
    assert disk['connections'][0]['token']==T1

def test_failed_save_and_unreadable_config_not_destroyed(tmp_path,monkeypatch):
    p=tmp_path/'tg.json';tg=TG.Telegram(str(p),lambda *_:True)
    assert tg.submit(T1,'123456789')[0];before=p.read_bytes();ident=tg.status()['connections'][0]['id']
    monkeypatch.setattr(tg,'_save',lambda *_: (_ for _ in ()).throw(OSError()))
    assert not tg.change(ident,'delete')[0] and p.read_bytes()==before and tg.status()['configured']
    p.write_text('{rusak');tg2=TG.Telegram(str(p),lambda *_:True)
    assert not tg2.submit(T2,'987654321')[0] and p.read_text()=='{rusak'

def test_blocked_once_and_complete_template(tmp_path):
    sent=[];tg=TG.Telegram(str(tmp_path/'t'),lambda t,c,m:sent.append(m) or True)
    assert tg.submit(T1,'123456789')[0]
    a={'name':'Akun','server':'Broker','kind':'DEMO','balance':100}
    o={'symbol':'BTCUSD','side':'SELL','price':10,'lot':0.01,'sl':11,'reason':'Filter berita'}
    assert tg.event('blocked','S4','setup-1',a,o)
    assert not tg.event('blocked','S4','setup-1',a,o)
    assert tg.event('blocked','S4','setup-2',a,o)
    tg._queue.join();assert len(sent)==3 and 'Filter berita' in sent[-1]
    text=TG.format_event('closed',a,{'symbol':'XAUUSD','side':'BUY','pnl':-2},{'balance':98,'daily_profit':4,'daily_loss':2},timestamp=0)
    assert 'KAMIS, 01/01/1970 07:00 WIB' in text and 'KOMISI : —' in text
    assert 'PROFIT HARI INI : 4' in text and 'LOSS HARI INI : 2' in text
    assert 'NAMA AKUN : Akun' in text and 'PNL : -2' in text
    assert '[TOKEN DIHAPUS]' in TG.format_event('blocked',{}, {'reason':T1})
    assert not tg.submit(T2,'998877','Nama '+T1)[0]

def test_disabled_queued_message_never_sent(tmp_path):
    gate=threading.Event();entered=threading.Event();sent=[]
    def sender(t,c,m):
        if 'pesan uji' not in m:
            sent.append(c)
            if c=='123456789':entered.set();gate.wait(3)
        return True
    tg=TG.Telegram(str(tmp_path/'t'),sender)
    assert tg.submit(T1,'123456789')[0] and tg.submit(T2,'987654321')[0]
    assert tg.event('entry','S4','1') and entered.wait(2)
    ident=tg.status()['connections'][1]['id'];assert tg.change(ident,'disable')[0]
    gate.set();tg._queue.join();assert sent==['123456789']

def test_management_api_local_and_cross_origin(tmp_path):
    tg=TG.Telegram(str(tmp_path/'t'),lambda *_:True)
    assert tg.submit(T1,'123456789')[0]
    srv=API.make_server(SimpleNamespace(telegram=tg),0,'');th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
    try:
        url='http://127.0.0.1:%d/api/telegram_change'%srv.server_port
        ident=tg.status()['connections'][0]['id'];data=json.dumps({'id':ident,'action':'disable'}).encode()
        req=urllib.request.Request(url,data=data,headers={'Content-Type':'application/json','Origin':'https://evil.example'})
        try:urllib.request.urlopen(req);assert False
        except urllib.error.HTTPError as e:assert e.code==403
        req=urllib.request.Request(url,data=data,headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(req) as r:assert json.load(r)['ok']
        assert not tg.status()['connections'][0]['enabled']
    finally:srv.shutdown();srv.server_close();th.join()

def test_qt_buttons_change_live_list_without_real_telegram(tmp_path,monkeypatch):
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from PySide6.QtWidgets import QApplication, QPushButton
    from PySide6.QtCore import QTimer
    import cc_qtdashboard as Q
    app=QApplication.instance() or QApplication([])
    tg=TG.Telegram(str(tmp_path/'t'),lambda *_:True)
    assert tg.submit(T1,'123456789','Bot pertama')[0]
    srv=API.make_server(SimpleNamespace(telegram=tg),0,'');th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda self:None)
    d=Q.Dash();d.active_port=srv.server_port;d._ui_engine_ok=True
    outcome=[]
    def click_off():
        buttons=d._tg_dlg.findChildren(QPushButton)
        matches=[b for b in buttons if b.text()=='MATIKAN' and b.isVisible()]
        if not matches:QTimer.singleShot(30,click_off);return
        matches[0].click();QTimer.singleShot(50,verify_off)
    def verify_off():
        buttons=d._tg_dlg.findChildren(QPushButton)
        matches=[b for b in buttons if b.text()=='AKTIFKAN' and b.isVisible()]
        if not matches:QTimer.singleShot(30,verify_off);return
        assert not tg.status()['connections'][0]['enabled']
        matches[0].click();QTimer.singleShot(50,verify_on)
    def verify_on():
        if not tg.status()['connections'][0]['enabled']:QTimer.singleShot(30,verify_on);return
        outcome.append('ok');d._tg_dlg.close()
    QTimer.singleShot(50,click_off)
    QTimer.singleShot(5000,lambda: d._tg_dlg and d._tg_dlg.close())
    try:d._open_settings();assert outcome==['ok']
    finally:d.close();srv.shutdown();srv.server_close();th.join()
