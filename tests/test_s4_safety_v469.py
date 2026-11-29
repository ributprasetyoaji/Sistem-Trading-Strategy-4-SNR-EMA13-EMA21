import json, os, sys, threading, time, urllib.error, urllib.request
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import cc_broker as B
import cc_config as CFG
import command_center as C
import cc_dashboard as API


def test_sim_mode_tidak_menghubungi_mt5_mt4_saat_start_dan_reconnect(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path);calls=[]
    class Alarm:
        def __init__(self,*a,**kw):calls.append('construct')
        def connect(self):calls.append('connect');return True
    monkeypatch.setattr(C,'MT5_AVAILABLE',True);monkeypatch.setattr(C,'MT5Broker',Alarm);monkeypatch.setattr(C,'MT4Broker',Alarm)
    cfg=CFG.CCConfig();cfg._vals.update({'broker_mode':'sim','symbols':['XAUUSD'],'symbols_force_include':[]})
    c=C.CommandCenter(cfg,log=lambda *_:None);c.connect();c._try_upgrade_live()
    assert c.broker.is_sim and calls==[]
    assert B.create_broker({'broker_mode':'sim'},log=lambda *_:None).is_sim


def test_pair_off_saat_boot_walau_config_lama_minta_on(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path);Path('data').mkdir();Path('data/pair_switch.json').write_text('{"XAUUSD": true}')
    cfg=CFG.CCConfig();cfg._vals['pairs_start_all_off']=False
    c=C.CommandCenter(cfg,log=lambda *_:None)
    assert not c.pair_on('XAUUSD') and json.loads(Path('data/pair_switch.json').read_text())=={}


def test_market_guard_exception_fail_closed(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path);c=C.CommandCenter(CFG.CCConfig(),log=lambda *_:None)
    def fail(*a,**k):raise RuntimeError()
    monkeypatch.setattr(C.market_guard,'entry_blocked',fail)
    row={};assert c._market_guard_block('XAUUSD',row) and row['status']=='BLOCKED'


def test_mt4_mutation_timeout_tidak_dikirim_ulang(tmp_path):
    for action in ('ORDER','CLOSE','MODIFY'):
        folder=tmp_path/action;folder.mkdir();b=B.MT4Broker({'mt4_files_dir':str(folder),'mt4_timeout':.15})
        start=time.monotonic()
        try:b._cmd(action,'test');assert False
        except B.BridgeError as e:assert 'STATUS TIDAK PASTI' in str(e)
        assert b._seq==1 and time.monotonic()-start<.7


def test_mt4_tidak_menerima_ping_tanpa_akun(tmp_path,monkeypatch):
    b=B.MT4Broker({'mt4_files_dir':str(tmp_path)})
    monkeypatch.setattr(b,'_cmd',lambda action,*a,**kw:'PONG' if action=='PING' else '0|NAMA|USD|500||100|100')
    assert not b.connect() and not b.connected
    monkeypatch.setattr(b,'_cmd',lambda action,*a,**kw:'PONG' if action=='PING' else '12345|NAMA|USD|500|DEMO|100|100')
    assert b.connect() and b.connected


def test_mt5_harus_punya_login_dan_server_connected(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path);monkeypatch.setattr(B,'MT5_AVAILABLE',True);monkeypatch.setattr(B,'build_attempts',lambda *_:[{'src':'attach'}]);monkeypatch.setattr(B,'find_terminal_paths',lambda:[])
    class Fake:
        def __init__(self,connected,login):self.connected=connected;self.login=login
        def initialize(self,**kw):return True
        def account_info(self):return SimpleNamespace(login=self.login,currency='USD',server='DEMO')
        def terminal_info(self):return SimpleNamespace(connected=self.connected,path='')
    for connected,login,expected in [(False,123,False),(True,0,False),(True,123,True)]:
        monkeypatch.setattr(B,'mt5',Fake(connected,login));b=B.MT5Broker({},log=lambda *_:None)
        assert b.connect()==expected


def test_http_no_get_mutasi_dan_cross_origin_ditolak():
    class Fake:
        state={}
        def set_pair_switch(self,sym,on):self.state[sym]=on
        def toggle_halt(self):self.state['halt']=True
    cc=Fake();srv=API.make_server(cc,0,'');th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
    base='http://127.0.0.1:%s'%srv.server_port
    def req(path,data=None,headers={}):
        try:
            with urllib.request.urlopen(urllib.request.Request(base+path,data=data,headers=headers),timeout=2) as r:return r.status
        except urllib.error.HTTPError as e:return e.code
    try:
        assert req('/api/pair_switch?symbol=XAUUSD&on=1')==405
        assert req('/api/pair_lot?symbol=XAUUSD&lot=1')==405
        payload=json.dumps({'symbol':'XAUUSD','on':True}).encode()
        assert req('/api/pair_switch',payload,{'Content-Type':'application/json','Origin':'https://evil.invalid'})==403
        assert req('/api/halt',b'',{'Origin':'https://evil.invalid'})==403
        assert req('/api/pair_switch',payload,{'Content-Type':'text/plain'})==403
        assert req('/api/pair_switch',json.dumps({'symbol':'XAUUSD','on':'false'}).encode(),{'Content-Type':'application/json'})==400
        assert not cc.state
        assert req('/api/pair_switch',payload,{'Content-Type':'application/json'})==200
        assert cc.state['XAUUSD']
    finally:srv.shutdown();srv.server_close();th.join()


def test_pemilihan_auto_prioritas_mt5_lalu_mt4_lalu_simulasi(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path);calls=[]
    class Fake5(B.SimulationBroker):
        kind='MT5';is_sim=False;allow=False
        def connect(self):calls.append('MT5');return self.allow
    class Fake4(B.SimulationBroker):
        kind='MT4';is_sim=False;allow=False
        def connect(self):calls.append('MT4');return self.allow
    monkeypatch.setattr(C,'MT5_AVAILABLE',True);monkeypatch.setattr(C,'MT5Broker',Fake5);monkeypatch.setattr(C,'MT4Broker',Fake4)
    cfg=CFG.CCConfig();cfg._vals.update({'broker_mode':'auto','symbols':[],'symbols_force_include':[]})
    Fake5.allow=True;Fake4.allow=True;c=C.CommandCenter(cfg,log=lambda *_:None);c.connect()
    assert c.broker.kind=='MT5' and calls==['MT5']
    calls.clear();Fake5.allow=False;c=C.CommandCenter(cfg,log=lambda *_:None);c.connect()
    assert c.broker.kind=='MT4' and calls==['MT5','MT4']
    calls.clear();Fake4.allow=False;c=C.CommandCenter(cfg,log=lambda *_:None);c.connect()
    assert c.broker.is_sim and calls==['MT5','MT4']
