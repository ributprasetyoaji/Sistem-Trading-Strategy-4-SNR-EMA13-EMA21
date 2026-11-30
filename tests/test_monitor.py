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


def test_monitor_python_files_no_direct_mt5_trade_calls_and_legacy_stubs():
    root=Path(__file__).resolve().parents[1]/'python'
    for path in root.glob('*.py'):
        tree=ast.parse(path.read_text())
        for n in ast.walk(tree):
            if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute):
                assert n.func.attr not in ('order_send','order_check','modify_sl','close_position','symbol_select'),path.name
    for path in root.glob('*.py'):
        if path.name not in ('cc_qtdashboard.py','cc_monitor_mt5.py','command_center.py','update_monitor.py','cc_s4_schedule.py'):
            assert 'raise ImportError' in path.read_text()


def test_qt_controls_enabled_as_drafts_and_offline_no_fake_values(tmp_path,monkeypatch):
    import os
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from PySide6.QtWidgets import QApplication, QPushButton
    import cc_qtdashboard as Q
    app=QApplication.instance() or QApplication([])
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda self:None)
    monkeypatch.setattr(Q.Dash,'_tf_refresh',lambda *_:None)
    from cc_s4_schedule import DashboardDraft,ScheduleStore
    monkeypatch.setattr(Q,'DashboardDraft',lambda _path:DashboardDraft(tmp_path/'draft.json'))
    monkeypatch.setattr(Q,'ScheduleStore',lambda _path:ScheduleStore(tmp_path/'schedule.json'))
    d=Q.Dash();d.active_port=8082;d._ui_engine_ok=True
    try:
        state=Monitor(FakeMT5()).status();d.snap=state;d._apply(state)
        assert 'FILTER DIEVALUASI' in d.lb_status.text()
        assert all(b.isEnabled() for b in (d.btn_settings,d.btn_news,d.btn_weekend,d.btn_halt))
        assert d.tv.cellWidget(0,9).isEnabled() and d.tv.cellWidget(0,10).isEnabled()
        assert d.cards[2][0].text()=='-' and d.cards[0][0].text()!='-'
        state['connected']=False;state['account_available']=False;state['positions_available']=False
        state['positions']=[];d._apply(state)
        assert d.cards[0][0].text()=='-' and 'OFFLINE' in d.lb_status.text()
        d._main_switch_offline()
        assert all(v.text()=='-' for v,_,_ in d.cards)
    finally:d.close()


def test_real_qt_paint_with_chart(tmp_path,monkeypatch):
    import os
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from PySide6.QtWidgets import QApplication
    import cc_qtdashboard as Q
    app=QApplication.instance() or QApplication([])
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda self:None)
    from cc_s4_schedule import DashboardDraft,ScheduleStore
    monkeypatch.setattr(Q,'DashboardDraft',lambda _path:DashboardDraft(tmp_path/'draft.json'))
    monkeypatch.setattr(Q,'ScheduleStore',lambda _path:ScheduleStore(tmp_path/'schedule.json'))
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


def test_draft_store_persistence_validation_and_corrupt_fail_closed(tmp_path):
    import pytest
    from cc_s4_schedule import DashboardDraft
    path=tmp_path/'draft.json';d=DashboardDraft(path);s=d.snapshot()
    s['power']=True;s['pairs']['XAUUSDM']={'enabled':True,'lot':'0.01'}
    s['parameters']='EMA rules will be specified later';s['telegram']={'token':'example','chat_id':'123'}
    d.save(s);assert DashboardDraft(path).snapshot()==s
    s['pairs']['XAUUSDM']['lot']='nan'
    with pytest.raises(ValueError):d.save(s)
    assert DashboardDraft(path).snapshot()['pairs']['XAUUSDM']['lot']=='0.01'
    path.write_text('invalid')
    bad=DashboardDraft(path)
    with pytest.raises(ValueError):bad.save(s)
    assert path.read_text()=='invalid'


def test_schedule_save_and_old_file_reuse_without_entry(tmp_path):
    from cc_s4_schedule import ScheduleStore
    path=tmp_path/'s4_schedule.json';s=ScheduleStore(path);snap=s.snapshot();d=snap['data']
    d['news']={'start':'2026-10-01','end':'2026-10-31','events':[{'date':'2026-10-09','time':'19:30','currency':'USD','title':'Testing'}]}
    d['weekend']=[{'symbol':'XAUUSD','always_open':False,'close_day':4,'close_time':'22:00','open_day':0,'open_time':'05:00'}]
    result=s.save(d,snap['revision']);assert not result['trading_active']
    assert ScheduleStore(path).snapshot()['data']==d


def test_qt_draft_controls_survive_restart_without_orders(tmp_path,monkeypatch):
    import os
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from PySide6.QtWidgets import QApplication
    import cc_qtdashboard as Q
    from cc_s4_schedule import DashboardDraft,ScheduleStore
    app=QApplication.instance() or QApplication([])
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda self:None)
    monkeypatch.setattr(Q.Dash,'_tf_refresh',lambda *_:None)
    monkeypatch.setattr(Q,'DashboardDraft',lambda _:DashboardDraft(tmp_path/'draft.json'))
    monkeypatch.setattr(Q,'ScheduleStore',lambda _:ScheduleStore(tmp_path/'schedule.json'))
    api=FakeMT5();state=Monitor(api).status();d=Q.Dash();d.snap=state;d.active_port=8082;d._ui_engine_ok=True
    try:
        d._apply(state)
        d.tv.cellWidget(0,9).click()
        assert d.draft.snapshot()['pairs']['XAUUSDM']['enabled']
        d.tv.cellWidget(0,9).click()
        assert not d.draft.snapshot()['pairs']['XAUUSDM']['enabled']
        d.tv.cellWidget(0,9).click()
        assert d.draft.snapshot()['pairs']['XAUUSDM']['enabled']
        d.cmb_syms.setCurrentText('XAUUSDm');d.ent_lot.setText('0.01');d._apply_lot()
        assert d.draft.snapshot()['pairs']['XAUUSDM']['lot']=='0.01'
        d.btn_halt.click();assert d.btn_halt.text()=='SISTEM ON'
        d._main_switch_offline();assert d.btn_halt.isEnabled() and d.btn_halt.text()=='SISTEM ON'
        assert not api.orders
    finally:d.close()
    d2=Q.Dash()
    try:
        assert d2.draft.snapshot()['power'] and d2.draft.snapshot()['pairs']['XAUUSDM']['lot']=='0.01'
        d2._all_off();assert not d2.draft.snapshot()['pairs']['XAUUSDM']['enabled']
    finally:d2.close()


def test_qt_schedule_and_settings_editors_save_draft_only(tmp_path,monkeypatch):
    import os
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from PySide6.QtWidgets import QApplication,QDialog,QLineEdit,QTextEdit,QPushButton,QCheckBox
    import cc_qtdashboard as Q
    from cc_s4_schedule import DashboardDraft,ScheduleStore
    app=QApplication.instance() or QApplication([])
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda self:None)
    monkeypatch.setattr(Q,'DashboardDraft',lambda _:DashboardDraft(tmp_path/'draft.json'))
    monkeypatch.setattr(Q,'ScheduleStore',lambda _:ScheduleStore(tmp_path/'schedule.json'))
    d=Q.Dash()
    def auto_save(dlg):
        lines=dlg.findChildren(QLineEdit);text=dlg.findChildren(QTextEdit)
        if 'NEWS' in dlg.windowTitle():
            lines[0].setText('2026-10-01');lines[1].setText('2026-10-31')
            text[0].setPlainText('2026-10-09 | 19:30 | USD | Test')
            dlg.findChild(QCheckBox).setChecked(True)
        elif 'WEEKEND' in dlg.windowTitle():
            text[0].setPlainText('XAUUSD | JUMAT | 22:00 | SENIN | 05:00\nBTCUSD | 24/7')
        else:
            text[0].setPlainText('Catatan untuk strategi mendatang')
            lines[0].setText('example-token');lines[1].setText('123')
        save=next(x for x in dlg.findChildren(QPushButton) if x.text() in ('SIMPAN JADWAL','SIMPAN DRAFT'))
        save.click()
        assert dlg.result()==QDialog.Accepted
        return dlg.result()
    monkeypatch.setattr(QDialog,'exec',auto_save)
    try:
        d._edit_schedule('news');d._edit_schedule('weekend');d._open_settings()
        assert ScheduleStore(tmp_path/'schedule.json').snapshot()['data']['news']['events'][0]['currency']=='USD'
        assert ScheduleStore(tmp_path/'schedule.json').snapshot()['news_confirmed'] is True
        assert len(ScheduleStore(tmp_path/'schedule.json').snapshot()['data']['weekend'])==2
        d2=DashboardDraft(tmp_path/'draft.json').snapshot()
        assert d2['parameters']=='Catatan untuk strategi mendatang' and d2['telegram']['token']=='example-token'
    finally:d.close()


def test_lot_pair_controls_real_qt_clicks_refresh_and_restart(tmp_path,monkeypatch):
    import os
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QInputDialog, QPushButton
    import cc_qtdashboard as Q
    from cc_s4_schedule import DashboardDraft,ScheduleStore
    app=QApplication.instance() or QApplication([])
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda self:None)
    monkeypatch.setattr(Q.Dash,'_tf_refresh',lambda *_:None)
    monkeypatch.setattr(Q,'DashboardDraft',lambda _:DashboardDraft(tmp_path/'draft.json'))
    monkeypatch.setattr(Q,'ScheduleStore',lambda _:ScheduleStore(tmp_path/'schedule.json'))
    api=FakeMT5()
    api.symbols_get=lambda:[N(name='XAUUSDm',digits=2,spread=10,visible=True),N(name='EURUSDm',digits=5,spread=3,visible=True)]
    s=Monitor(api).status();d=Q.Dash();d.snap=s;d.active_port=8082;d._ui_engine_ok=True;d.show()
    try:
        d._apply(s);app.processEvents()
        monkeypatch.setattr(QInputDialog,'getText',lambda *args,**kw:('0.01',True))
        QTest.mouseClick(d.tv.cellWidget(0,10),Qt.LeftButton)
        assert d.draft.snapshot()['pairs']['XAUUSDM']['lot']=='0.01'
        assert d.tv.cellWidget(0,10).text()=='0.01'
        QTest.mouseClick(d.tv.cellWidget(0,9),Qt.LeftButton)
        assert d.tv.cellWidget(0,9).text()=='ON'
        d._apply(s)
        assert d.tv.cellWidget(0,9).text()=='ON' and d.tv.cellWidget(0,10).text()=='0.01'
        d.cmb_syms.setCurrentText('EURUSDm');d.ent_lot.setText('0.02')
        btn=next(b for b in d.findChildren(QPushButton) if b.text()=='ISI LOT LALU ENTER')
        QTest.mouseClick(btn,Qt.LeftButton)
        assert d.draft.snapshot()['pairs']['EURUSDM']['lot']=='0.02'
        QTest.mouseClick(d.btn_pair_draft,Qt.LeftButton)
        assert d.draft.snapshot()['pairs']['EURUSDM']['enabled'] and d.btn_pair_draft.text()=='PAIR ON'
        # Invalid lot must not replace the saved valid lot.
        d.ent_lot.setText('-1');QTest.mouseClick(btn,Qt.LeftButton)
        assert d.draft.snapshot()['pairs']['EURUSDM']['lot']=='0.02' and d.lb_lot_info.text().startswith('GAGAL')
        d.cmb_syms.setCurrentIndex(d.cmb_syms.findText('XAUUSDm'))
        d.cmb_syms.activated.emit(d.cmb_syms.currentIndex())
        assert d.ent_lot.text()=='0.01' and d.btn_pair_draft.text()=='PAIR ON'
        assert not api.orders
    finally:d.close()
    # Draft controls also work offline, including a manually typed broker symbol.
    d2=Q.Dash();d2.show();app.processEvents()
    try:
        assert d2.draft.snapshot()['pairs']['XAUUSDM']=={'enabled':True,'lot':'0.01'}
        d2.cmb_syms.setCurrentText('USTEC_x100');d2.ent_lot.setText('0.01')
        d2._apply_lot();QTest.mouseClick(d2.btn_pair_draft,Qt.LeftButton)
        assert d2.draft.snapshot()['pairs']['USTEC_X100']=={'enabled':True,'lot':'0.01'}
        alloff=next(b for b in d2.findChildren(QPushButton) if b.text()=='SEMUA OFF')
        QTest.mouseClick(alloff,Qt.LeftButton)
        assert all(not x['enabled'] for x in d2.draft.snapshot()['pairs'].values())
        assert d2.btn_pair_draft.text()=='PAIR OFF'
    finally:d2.close();app.processEvents()
