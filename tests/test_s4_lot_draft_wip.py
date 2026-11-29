from pathlib import Path
import sys,pytest,threading
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
from cc_s4_lot_draft import LotDraftStore


def test_draft_save_restore_delete_and_old_lot_not_read(tmp_path):
    (tmp_path/'pair_lot.json').write_text('{"XAUUSD":0.72}')
    p=tmp_path/'s4_lot_draft.json';s=LotDraftStore(p)
    assert s.snapshot()['lots']=={} and not s.snapshot()['trading_active'] and not s.snapshot()['broker_validated']
    r=s.save_one('XAUUSD','0.0100',0);assert r['lots']=={'XAUUSD':'0.01'}
    assert LotDraftStore(p).snapshot()['lots']=={'XAUUSD':'0.01'}
    assert s.save_one('XAUUSD','',1)['lots']=={}
    assert (tmp_path/'pair_lot.json').read_text()=='{"XAUUSD":0.72}'

@pytest.mark.parametrize('lot',['0','-1','nan','NaN','inf','1e-2','0,01','0.000000001','100001','1.',' 0.01','01',None,True,0.01])
def test_invalid_lot_never_writes(tmp_path,lot):
    p=tmp_path/'s4_lot_draft.json';s=LotDraftStore(p)
    with pytest.raises(ValueError):s.save_one('XAUUSD',lot,0)
    assert not p.exists() and s.snapshot()['lots']=={}


def test_invalid_symbol_stale_revision_corrupt_and_atomic_failure(tmp_path,monkeypatch):
    p=tmp_path/'s4_lot_draft.json';s=LotDraftStore(p);s.save_one('XAUUSD','0.01',0);before=p.read_bytes()
    for sym,rev in [('xauusd',1),('BAD NAME',1),('USTEC',0)]:
        with pytest.raises(ValueError):s.save_one(sym,'0.01',rev)
        assert p.read_bytes()==before
    monkeypatch.setattr('cc_s4_lot_draft.os.replace',lambda *_: (_ for _ in ()).throw(OSError('disk')))
    with pytest.raises(OSError):s.save_one('USTEC','0.01',1)
    assert p.read_bytes()==before and s.snapshot()['lots']=={'XAUUSD':'0.01'}
    p.write_text('{broken');s2=LotDraftStore(p);assert s2.snapshot()['error']
    with pytest.raises(ValueError):s2.save_one('XAUUSD','0.01',0)
    assert p.read_text()=='{broken'


def test_concurrent_revision_one_winner(tmp_path):
    s=LotDraftStore(tmp_path/'s4_lot_draft.json');bar=threading.Barrier(2);out=[]
    def work(sym):
        bar.wait()
        try:s.save_one(sym,'0.01',0);out.append('ok')
        except ValueError:out.append('conflict')
    threads=[threading.Thread(target=work,args=(x,)) for x in ('XAUUSD','USTEC')]
    for t in threads:t.start()
    for t in threads:t.join()
    assert sorted(out)==['conflict','ok'] and len(s.snapshot()['lots'])==1


def test_draft_api_auth_csrf_validation_and_active_lot_unchanged(tmp_path):
    import json,urllib.request,urllib.error
    from types import SimpleNamespace
    import cc_dashboard as API
    s=LotDraftStore(tmp_path/'draft.json');cc=SimpleNamespace(lot_draft=s,wants=['XAUUSD','USTEC'],pair_lot={})
    srv=API.make_server(cc,0,'password');th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
    base='http://127.0.0.1:%d'%srv.server_port
    def call(path,body=None,headers=None):
        req=urllib.request.Request(base+path,data=body,headers=headers or {})
        try:
            with urllib.request.urlopen(req,timeout=2) as r:return r.status,r.read(),r.headers
        except urllib.error.HTTPError as e:return e.code,e.read(),e.headers
    try:
        assert call('/api/s4_lot_draft')[0]==401
        status,_,h=call('/login',b'password=password');assert status==200
        hd={'Cookie':h['Set-Cookie'].split(';')[0],'Content-Type':'application/json'}
        data=lambda sym,lot,rev:json.dumps({'symbol':sym,'lot':lot,'revision':rev}).encode()
        assert call('/api/s4_lot_draft',data('XAUUSD','0.01',0),{**hd,'Origin':'https://evil.invalid'})[0]==403
        assert call('/api/s4_lot_draft',data('UNKNOWN','0.01',0),hd)[0]==400
        assert call('/api/s4_lot_draft',data('XAUUSD','bad',0),hd)[0]==400
        status,body,_=call('/api/s4_lot_draft',data('XAUUSD','0.01',0),hd)
        assert status==200 and json.loads(body)['lots']=={'XAUUSD':'0.01'}
        assert not json.loads(body)['broker_validated'] and not json.loads(body)['trading_active']
        assert call('/api/s4_lot_draft',data('XAUUSD','0.02',0),hd)[0]==400
        assert cc.pair_lot=={}
    finally:srv.shutdown();srv.server_close();th.join()


def test_engine_status_separates_draft_from_disabled_trade(tmp_path,monkeypatch):
    import cc_config as CFG
    import command_center as CC
    monkeypatch.chdir(tmp_path)
    cfg=CFG.CCConfig();cfg._vals.update({'broker_mode':'sim','symbols':['XAUUSD'],'symbols_force_include':[],'hist_cloud':{'enabled':False}})
    engine=CC.CommandCenter(cfg,log=lambda *_:None);engine.connect()
    engine.lot_draft.save_one('XAUUSD','0.01',0)
    status=engine.get_status();row=next(x for x in status['scanner'] if x['symbol']=='XAUUSD')
    assert row['lot_draft']=='0.01' and row['lot']==0 and not status['risk']['trade_on']
    assert status['strategy_empty'] and engine.pair_lot=={}


def test_qt_draft_save_with_fake_local_server(tmp_path,monkeypatch):
    import os,time
    from types import SimpleNamespace
    import cc_dashboard as API
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    import cc_qtdashboard as Q
    from PySide6.QtWidgets import QApplication
    from PySide6.QtTest import QTest
    app=QApplication.instance() or QApplication([])
    store=LotDraftStore(tmp_path/'draft.json');srv=API.make_server(SimpleNamespace(lot_draft=store,wants=['XAUUSD']),0,'')
    th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda self:None)
    d=Q.Dash();d.show();d.active_port=srv.server_port;d._ui_engine_ok=True
    d.snap={'lot_draft_error':False};d._apply_lot_panel({'scanner':[{'symbol':'XAUUSD'}],'lot_draft_error':False})
    try:
        assert d.ent_lot.isEnabled() and d.btn_lot.isEnabled()
        d.cmb_syms.setCurrentText('XAUUSD');d.ent_lot.setText('0.01');d._apply_lot()
        deadline=time.monotonic()+3
        while d._lot_draft_pending and time.monotonic()<deadline:QTest.qWait(20)
        assert not d._lot_draft_pending and store.snapshot()['lots']=={'XAUUSD':'0.01'}
        assert 'ENTRY OFF' in d.lb_lot_info.text()
        d._main_switch_offline();assert not d.ent_lot.isEnabled() and not d.btn_lot.isEnabled()
    finally:d.close();srv.shutdown();srv.server_close();th.join()
