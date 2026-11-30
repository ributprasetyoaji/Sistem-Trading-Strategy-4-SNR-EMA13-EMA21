import ast, json, sys, threading, urllib.error, urllib.request
from pathlib import Path
from types import SimpleNamespace as N
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
from cc_monitor_mt5 import Monitor
from command_center import make_server

class FakeMT5:
    ACCOUNT_TRADE_MODE_DEMO=0
    POSITION_TYPE_BUY=0
    TIMEFRAME_M1=1
    def __init__(self):
        self.connected=True;self.positions_ok=True;self.orders=[]
        self.acc=N(login=123,server='Demo',currency='IDR',balance=5000000,equity=4999990,trade_mode=0,name='',leverage=100)
    def initialize(self,**kwargs):return True
    def shutdown(self):pass
    def terminal_info(self):return N(connected=self.connected)
    def account_info(self):return self.acc
    def positions_get(self):
        return [N(ticket=2,symbol='XAUUSDm',type=0,volume=.01,price_open=2500,sl=2400,tp=0,price_current=2499,profit=-10)] if self.positions_ok else None
    def symbols_get(self):return [N(name='XAUUSDm',digits=2,spread=10,visible=True),N(name='EURUSDm',visible=False)]
    def symbol_info_tick(self,name):return N(bid=2499)
    def copy_rates_from_pos(self,sym,tf,pos,n):
        return [dict(time=100+i,open=10,high=12,low=9,close=11) for i in range(3)]
    def order_send(self,*a,**k):raise AssertionError('must never send order')


def test_monitor_reads_real_api_shape_only():
    api=FakeMT5();m=Monitor(api);s=m.status()
    assert s['monitor_only'] and s['connected'] and s['mode']=='DEMO'
    assert s['metrics']['balance']==5000000 and s['positions'][0]['sl']==2400
    assert s['scanner'][0]['symbol']=='XAUUSDm'
    assert not s['risk']['trade_on']
    assert m.chart('XAUUSDm','M1',20)['source']=='MT5'
    assert not m.chart('XAUUSDm','INVALID',20)['ok']
    api.positions_ok=False;s=m.status()
    assert not s['connected'] and not s['positions_available'] and not s['account_available']
    api.positions_ok=True;api.connected=False
    assert not m.status()['connected']
    m.close()


def test_http_only_get_on_loopback_and_all_mutations_rejected():
    api=FakeMT5();server=make_server(Monitor(api),0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        base='http://127.0.0.1:'+str(server.server_port)
        with urllib.request.urlopen(base+'/api/status') as r:assert json.load(r)['monitor_only'] is True
        for method in ('POST','PUT','PATCH','DELETE'):
            for path in ('/api/halt','/api/s4_schedule','/api/update','/api/pair_switch','/api/telegram_submit'):
                try:urllib.request.urlopen(urllib.request.Request(base+path,data=b'{}',method=method))
                except urllib.error.HTTPError as e:assert e.code==405
                else:raise AssertionError('mutation allowed')
        assert not api.orders
    finally:server.shutdown();server.server_close();thread.join()


def test_no_mt5_trade_calls_or_strategy_implementation():
    root=Path(__file__).resolve().parents[1]/'python'
    for path in root.glob('*.py'):
        tree=ast.parse(path.read_text())
        for n in ast.walk(tree):
            if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute):
                assert n.func.attr not in ('order_send','order_check','modify_sl','close_position','symbol_select'),path.name
    for path in root.glob('*.py'):
        if path.name not in ('cc_qtdashboard.py','cc_monitor_mt5.py','command_center.py','update_monitor.py'):
            assert 'raise ImportError' in path.read_text()


def test_qt_controls_disabled_and_offline_no_fake_values(monkeypatch):
    import os
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from PySide6.QtWidgets import QApplication, QPushButton
    import cc_qtdashboard as Q
    app=QApplication.instance() or QApplication([])
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda self:None)
    monkeypatch.setattr(Q.Dash,'_tf_refresh',lambda *_:None)
    d=Q.Dash();d.active_port=8082;d._ui_engine_ok=True
    try:
        state=Monitor(FakeMT5()).status();d.snap=state;d._apply(state)
        assert 'MONITOR SAJA' in d.lb_status.text()
        assert all(not b.isEnabled() for b in (d.btn_settings,d.btn_news,d.btn_weekend,d.btn_halt))
        assert not d.tv.cellWidget(0,9).isEnabled() and not d.tv.cellWidget(0,10).isEnabled()
        assert d.cards[2][0].text()=='-' and d.cards[0][0].text()!='-'
        state['connected']=False;state['account_available']=False;state['positions_available']=False
        state['positions']=[];d._apply(state)
        assert d.cards[0][0].text()=='-' and 'OFFLINE' in d.lb_status.text()
        d._main_switch_offline()
        assert all(v.text()=='-' for v,_,_ in d.cards)
    finally:d.close()


def test_real_qt_paint_with_chart(monkeypatch):
    import os
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from PySide6.QtWidgets import QApplication
    import cc_qtdashboard as Q
    app=QApplication.instance() or QApplication([])
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda self:None)
    d=Q.Dash();d.show()
    try:
        s=Monitor(FakeMT5()).status();d.snap=s;d.active_port=8082;d._ui_engine_ok=True
        monkeypatch.setattr(d,'_fetch_chart',lambda *_:[[100+i*60,10,12,9,11] for i in range(20)])
        d._apply(s);app.processEvents()
        assert not d.grab().isNull()
        assert d.chart.top.get('ohlc')
    finally:d.close();app.processEvents()


def test_old_quotes_are_explicitly_marked_stale():
    s=Monitor(FakeMT5()).status()
    assert s['scanner'][0]['status']=='DATA LAMA'


def test_account_change_during_snapshot_never_presents_data():
    api=FakeMT5();count=[0]
    def account():
        count[0]+=1
        if count[0]==3:return N(login=999,server='Other')
        return api.acc
    api.account_info=account
    s=Monitor(api).status()
    assert not s['connected'] and not s['positions_available'] and not s['scanner']


def test_overlay_updater_only_replaces_known_program_and_preserves_data(tmp_path):
    import io,zipfile
    import update_monitor as U
    root=Path(__file__).resolve().parents[1]
    (tmp_path/'python').mkdir();(tmp_path/'data').mkdir()
    (tmp_path/'data'/'state.json').write_text('do-not-touch')
    (tmp_path/'TOKEN.txt').write_text('private')
    (tmp_path/'MULAI_SEMUA.bat').write_text('local-bat')
    bio=io.BytesIO()
    with zipfile.ZipFile(bio,'w') as z:
        for rel in U.ALLOWED:z.writestr('project-main/'+rel,(root/rel).read_bytes())
        z.writestr('project-main/data/state.json','not-safe')
        z.writestr('project-main/TOKEN.txt','not-safe')
    assert U.install_zip(bio.getvalue(),tmp_path)==len(U.ALLOWED)
    assert (tmp_path/'data'/'state.json').read_text()=='do-not-touch'
    assert (tmp_path/'TOKEN.txt').read_text()=='private'
    assert (tmp_path/'MULAI_SEMUA.bat').read_text()=='local-bat'
    assert 'raise ImportError' in (tmp_path/'python'/'cc_broker.py').read_text()


def test_bad_update_package_and_traversal_fail_closed(tmp_path):
    import io,zipfile,pytest
    import update_monitor as U
    (tmp_path/'python').mkdir();old=tmp_path/'python'/'command_center.py';old.write_text('old')
    bio=io.BytesIO()
    with zipfile.ZipFile(bio,'w') as z:z.writestr('project-main/../escape','bad')
    with pytest.raises(ValueError):U.install_zip(bio.getvalue(),tmp_path)
    assert old.read_text()=='old' and not (tmp_path/'escape').exists()
    with pytest.raises((ValueError,zipfile.BadZipFile)):U.install_zip(b'not zip',tmp_path)
