import copy, json, os, sys, threading, urllib.request, urllib.error
from pathlib import Path
from types import SimpleNamespace
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import cc_s4_schedule as S
import cc_dashboard as API


def sample():
    return {'news':{'start':'2026-10-01','end':'2026-10-31','events':[{'date':'2026-10-12','time':'19:30','currency':'USD','title':'Data ekonomi'}]},
      'weekend':[{'symbol':'XAUUSDM','always_open':False,'close_day':4,'close_time':'22:00','open_day':0,'open_time':'05:00'}, {'symbol':'BTCUSD','always_open':True,'close_day':0,'close_time':'00:00','open_day':0,'open_time':'00:00'}]}


def test_roundtrip_atomic_revision_and_error(tmp_path):
    p=tmp_path/'data'/'schedule.json';s=S.ScheduleStore(str(p))
    assert s.snapshot()['data']==S.EMPTY and not s.snapshot()['trading_active']
    assert s.save(sample(),0)['revision']==1
    assert S.ScheduleStore(str(p)).snapshot()['data']==sample()
    before=p.read_bytes()
    with pytest.raises(ValueError): s.save(S.EMPTY,0)
    assert p.read_bytes()==before
    p.write_text('{broken');s2=S.ScheduleStore(str(p));assert s2.snapshot()['error']
    with pytest.raises(ValueError): s2.save(S.EMPTY,0)
    assert p.read_text()=='{broken'


@pytest.mark.parametrize('change',[
    lambda d:d['news'].update(start='2026-02-30'),
    lambda d:d['news']['events'][0].update(time='24:00'),
    lambda d:d['news']['events'][0].update(currency='US'),
    lambda d:d['news']['events'][0].update(date='2026-11-01'),
    lambda d:d['weekend'][0].update(close_day=True),
    lambda d:d['weekend'][0].update(open_day=4,open_time='22:00'),
    lambda d:d['weekend'].append(copy.deepcopy(d['weekend'][0])),
    lambda d:d['weekend'][1].update(always_open='true'),
    lambda d:d['weekend'][0].update(symbol='BAD NAME'),
])
def test_invalid_never_overwrites(tmp_path,change):
    p=tmp_path/'data.json';s=S.ScheduleStore(str(p));s.save(sample(),0);before=p.read_bytes()
    bad=sample();change(bad)
    with pytest.raises(ValueError):s.save(bad,1)
    assert p.read_bytes()==before and s.snapshot()['data']==sample()


def test_api_auth_and_csrf(tmp_path):
    s=S.ScheduleStore(str(tmp_path/'s.json'));srv=API.make_server(SimpleNamespace(schedule=s),0,'password')
    th=threading.Thread(target=srv.serve_forever,daemon=True);th.start();url='http://127.0.0.1:%d'%srv.server_port
    def call(path,body=None,headers=None):
        req=urllib.request.Request(url+path,data=body,headers=headers or {})
        try:
            with urllib.request.urlopen(req,timeout=2) as r:return r.code,r.read(),r.headers
        except urllib.error.HTTPError as e:return e.code,e.read(),e.headers
    try:
        assert call('/api/s4_schedule')[0]==401
        code,_,h=call('/login',b'password=password');assert code==200
        cookie=h['Set-Cookie'].split(';')[0]
        headers={'Cookie':cookie,'Content-Type':'application/json'}
        payload=json.dumps({'data':sample(),'revision':0}).encode()
        assert call('/api/s4_schedule',payload,{**headers,'Origin':'https://bad.example'})[0]==403
        assert call('/api/s4_schedule',payload,{'Content-Type':'application/json'})[0]==401
        assert call('/api/s4_schedule',payload,headers)[0]==200
        assert json.loads(call('/api/s4_schedule',headers=headers)[1])['data']==sample()
        assert call('/api/s4_schedule',payload,headers)[0]==400
    finally:srv.shutdown();srv.server_close();th.join()


def test_header_menu_layout(monkeypatch):
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    import cc_qtdashboard as Q
    from PySide6.QtWidgets import QApplication
    app=QApplication.instance() or QApplication([]);app.setStyleSheet(Q.QSS)
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda self:None)
    d=Q.Dash();d.show()
    try:
        for width in (1024,1100,1306,1566,1916):
            d.resize(width,740);app.processEvents()
            for b in (d.btn_news,d.btn_weekend):
                assert b.isVisible() and b.menu() is not None and b.width() >= b.sizeHint().width()
                assert b.mapTo(d,b.rect().bottomRight()).x()<d.width()
            assert d.btn_news.text()=='SCHEDULE NEWS' and d.btn_weekend.text()=='SCHEDULE WEEKEND'
    finally:d.close()


def test_parallel_revision_one_winner(tmp_path):
    s=S.ScheduleStore(str(tmp_path/'s.json'));bar=threading.Barrier(2);results=[]
    def run():
        bar.wait()
        try:s.save(sample(),0);results.append('ok')
        except ValueError:results.append('conflict')
    a=threading.Thread(target=run);b=threading.Thread(target=run);a.start();b.start();a.join();b.join()
    assert sorted(results)==['conflict','ok']


def test_qt_save_and_reload_news_weekend(tmp_path,monkeypatch):
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    import cc_qtdashboard as Q
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication,QDialog,QTextEdit,QLineEdit,QPushButton
    app=QApplication.instance() or QApplication([])
    s=S.ScheduleStore(str(tmp_path/'s.json'));srv=API.make_server(SimpleNamespace(schedule=s),0,'')
    th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda self:None)
    d=Q.Dash();d.active_port=srv.server_port;d._ui_engine_ok=True
    errors=[]
    def fill(kind):
        dlg=next((x for x in d.findChildren(QDialog) if x.isVisible()),None)
        if dlg is None:errors.append('dialog unavailable');return
        if kind=='news':
            edits=dlg.findChildren(QLineEdit);edits[0].setText('2026-10-01');edits[1].setText('2026-10-31')
            dlg.findChild(QTextEdit).setPlainText('2026-10-12 | 19:30 | USD | Data ekonomi')
        else:
            dlg.findChild(QTextEdit).setPlainText('XAUUSDm | JUMAT | 22:00 | SENIN | 05:00\nBTCUSD | 24/7')
        next(x for x in dlg.findChildren(QPushButton) if x.text()=='SIMPAN DRAFT').click()
    try:
        for kind in ('news','weekend'):
            QTimer.singleShot(10,lambda k=kind:fill(k))
            QTimer.singleShot(2000,lambda: [x.close() for x in d.findChildren(QDialog) if x.isVisible()])
            d._edit_schedule(kind)
        assert not errors
        saved=S.ScheduleStore(str(tmp_path/'s.json')).snapshot()['data']
        assert saved['news']['events'][0]['currency']=='USD'
        assert saved['weekend'][0]['symbol']=='XAUUSDm' and saved['weekend'][1]['always_open']
    finally:d.close();srv.shutdown();srv.server_close();th.join()


def test_symbol_preserves_broker_case_and_case_insensitive_duplicates():
    d=sample();d['weekend'][0]['symbol']='XAUUSDm'
    assert S.validate(d)['weekend'][0]['symbol']=='XAUUSDm'
    duplicate=dict(d['weekend'][0],symbol='xauusdm');d['weekend'].append(duplicate)
    with pytest.raises(ValueError):S.validate(d)

def test_header_transitions_one_row_to_two_rows(monkeypatch):
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    import cc_qtdashboard as Q
    from PySide6.QtWidgets import QApplication
    app=QApplication.instance() or QApplication([]);app.setStyleSheet(Q.QSS)
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda s:None)
    d=Q.Dash();d.show()
    try:
        for width in (1566,1480,1479,1306,1024,1566):
            d.resize(width,740);app.processEvents()
            for b in (d.btn_news,d.btn_weekend):
                assert b.isVisible() and b.width()>=b.sizeHint().width()
                assert b.mapTo(d,b.rect().bottomRight()).x()<d.width()
            if width >= 1480:
                assert d.hero.height()==50
                assert d.btn_news.y()==d.btn_modules.y()
                assert d.btn_modules.x()<d.btn_news.x()<d.btn_weekend.x()<d.btn_system.x()
            else:
                assert d.hero.height()==78
                assert d.btn_news.y()>d.btn_modules.y()
    finally:d.close()


def test_confirmation_legacy_migration_invalidation_and_weekend_edit(tmp_path):
    p=tmp_path/'s.json';p.write_text(json.dumps({'revision':5,'data':sample()}))
    s=S.ScheduleStore(str(p));assert not s.snapshot()['news_confirmed']
    assert s.save(sample(),5,True)['news_confirmed']
    assert S.ScheduleStore(str(p)).snapshot()['news_confirmed']
    d=sample();d['weekend'][0]['close_time']='23:00'
    assert s.save(d,6)['news_confirmed']  # Weekend tidak mengubah kalender.
    d['news']['events'][0]['time']='20:00'
    assert not s.save(d,7)['news_confirmed']  # Perubahan news tanpa konfirmasi eksplisit.
    with pytest.raises(ValueError):s.save(d,8,'true')
    assert not s.snapshot()['news_confirmed'] and s.snapshot()['revision']==8


def test_confirmation_requires_dates_and_cannot_repair_corrupt_file(tmp_path):
    p=tmp_path/'s.json';s=S.ScheduleStore(str(p))
    with pytest.raises(ValueError):s.save(S.EMPTY,0,True)
    p.write_text(json.dumps({'revision':0,'data':S.EMPTY,'news_confirmed':True}))
    s=S.ScheduleStore(str(p));assert s.snapshot()['error']
    with pytest.raises(ValueError):s.save(sample(),0,True)


def test_qt_confirmation_cleared_when_editing(tmp_path,monkeypatch):
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    import cc_qtdashboard as Q
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication,QDialog,QCheckBox,QTextEdit,QPushButton
    app=QApplication.instance() or QApplication([])
    s=S.ScheduleStore(str(tmp_path/'s.json'));s.save(sample(),0,True)
    srv=API.make_server(SimpleNamespace(schedule=s),0,'');th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda self:None)
    d=Q.Dash();d.active_port=srv.server_port;d._ui_engine_ok=True
    seen=[]
    def edit():
        dlg=next(x for x in d.findChildren(QDialog) if x.isVisible())
        check=dlg.findChild(QCheckBox,'news_coverage_confirm');seen.append(check.isChecked())
        editor=dlg.findChild(QTextEdit);editor.setPlainText(editor.toPlainText()+' edited')
        seen.append(check.isChecked());next(x for x in dlg.findChildren(QPushButton) if x.text()=='SIMPAN DRAFT').click()
    try:
        QTimer.singleShot(10,edit);QTimer.singleShot(2000,lambda:[x.close() for x in d.findChildren(QDialog) if x.isVisible()])
        d._edit_schedule('news')
        assert seen==[True,False] and not s.snapshot()['news_confirmed']
    finally:d.close();srv.shutdown();srv.server_close();th.join()
