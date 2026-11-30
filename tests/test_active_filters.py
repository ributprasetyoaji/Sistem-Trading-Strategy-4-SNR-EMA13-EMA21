import sys
from pathlib import Path
from datetime import datetime,timezone,timedelta
from types import SimpleNamespace as N
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
from cc_s4_schedule import DashboardDraft,ScheduleStore,evaluate_pair_controls
from cc_monitor_mt5 import Monitor
from test_monitor import FakeMT5
WIB=timezone(timedelta(hours=7))

def stamp(date,time):return datetime.strptime(date+' '+time,'%Y-%m-%d %H:%M:%S').replace(tzinfo=WIB).timestamp()
def fixture():
    cfg={'power':True,'pairs':{'XAUUSDM':{'enabled':True,'lot':'0.01'}}}
    schedule={'error':False,'news_confirmed':True,'data':{'news':{'start':'2026-10-08','end':'2026-10-13','events':[{'date':'2026-10-09','time':'19:30','currency':'USD','title':'TEST'}]},
      'weekend':[{'symbol':'XAUUSDm','always_open':False,'close_day':4,'close_time':'23:00','open_day':0,'open_time':'05:00'}]}}
    info=N(volume_min=.01,volume_max=100,volume_step=.01,currency_base='XAU',currency_profit='USD')
    return {'symbol':'XAUUSDm','settings':{'error':False,'data':cfg},'schedule':schedule,'symbol_info':info}

def check(args,date,time):return evaluate_pair_controls(**args,now=stamp(date,time))

def test_news_window_boundaries_and_no_execution():
    a=fixture()
    assert check(a,'2026-10-09','18:29:59')['config_ready']
    r=check(a,'2026-10-09','18:30:00');assert r['reason']=='NEWS_BLOKIR' and not r['news_close_intent']
    r=check(a,'2026-10-09','19:00:00');assert r['reason']=='NEWS_BLOKIR' and r['news_close_intent']
    r=check(a,'2026-10-09','20:00:00');assert r['config_ready'] and not r['news_close_intent'] and not r['order_allowed']

def test_news_only_affects_relevant_currency_and_enabled_pair():
    a=fixture();a['schedule']['data']['news']['events'][0]['currency']='EUR'
    assert check(a,'2026-10-09','19:15:00')['config_ready']
    a['settings']['data']['pairs']['XAUUSDM']['enabled']=False
    r=check(a,'2026-10-09','19:15:00');assert r['reason']=='PAIR_OFF' and not r['config_ready']

def test_weekend_two_hours_before_and_until_open():
    a=fixture()
    assert check(a,'2026-10-09','20:59:59')['config_ready']
    assert check(a,'2026-10-09','21:00:00')['reason']=='WEEKEND_BLOKIR'
    assert check(a,'2026-10-12','04:59:59')['reason']=='WEEKEND_BLOKIR'
    assert check(a,'2026-10-12','05:00:00')['config_ready']
    a['schedule']['data']['weekend']=[{'symbol':'XAUUSDm','always_open':True,'close_day':0,'close_time':'00:00','open_day':0,'open_time':'00:00'}]
    assert check(a,'2026-10-10','22:00:00')['config_ready']

@pytest.mark.parametrize('modify,reason',[
 (lambda x:x['settings']['data'].update(power=False),'SISTEM_OFF'),
 (lambda x:x['settings']['data']['pairs']['XAUUSDM'].update(enabled=False),'PAIR_OFF'),
 (lambda x:x['settings']['data']['pairs']['XAUUSDM'].update(lot='0.005'),'LOT_TIDAK_SESUAI_BROKER'),
 (lambda x:x.update(symbol_info=None),'SPESIFIKASI_LOT_TIDAK_TERSEDIA'),
 (lambda x:x['schedule'].update(news_confirmed=False),'KALENDER_NEWS_BELUM_DIKONFIRMASI'),
 (lambda x:x['schedule']['data'].update(weekend=[]),'JADWAL_WEEKEND_PAIR_BELUM_DIISI'),
 (lambda x:setattr(x['symbol_info'],'currency_base',''),'MATA_UANG_PAIR_TIDAK_TERSEDIA'),
 (lambda x:x['schedule']['data']['news'].update(end='2026-10-08',events=[]),'CAKUPAN_NEWS_KURANG'),
 ])
def test_unknown_incomplete_or_wrong_settings_block(modify,reason):
    a=fixture();modify(a);r=check(a,'2026-10-09','10:00:00')
    assert r['reason']==reason and not r['config_ready'] and not r['order_allowed']


def test_monitor_reads_ui_settings_live_without_restarting(tmp_path):
    p=tmp_path/'dashboard_draft.json';sp=tmp_path/'s4_schedule.json'
    cfg=DashboardDraft(p);d=cfg.snapshot();d['power']=True;d['pairs']['XAUUSDM']={'enabled':True,'lot':'0.01'};cfg.save(d)
    sched=ScheduleStore(sp);data=sched.snapshot()['data']
    now=datetime.now(WIB).date();data['news']={'start':(now-timedelta(days=2)).isoformat(),'end':(now+timedelta(days=2)).isoformat(),'events':[]}
    data['weekend']=[{'symbol':'XAUUSDm','always_open':True,'close_day':0,'close_time':'00:00','open_day':0,'open_time':'00:00'}]
    sched.save(data,0,news_confirmed=True)
    api=FakeMT5();api.symbol_info=lambda sym:N(volume_min=.01,volume_max=100,volume_step=.01,currency_base='XAU',currency_profit='USD')
    m=Monitor(api,data_dir=str(tmp_path));s=m.status();r=s['scanner'][0]['controls']
    assert r['config_ready'] and not r['order_allowed'] and s['controls_status']['news_close_implemented'] is False
    assert 'telegram' not in str(s) and not api.orders
    d['pairs']['XAUUSDM']['enabled']=False;cfg.save(d)
    assert m.status()['scanner'][0]['controls']['reason']=='PAIR_OFF'
    m.close()


def test_legacy_calendar_not_silently_confirmed(tmp_path):
    import json
    p=tmp_path/'s4_schedule.json'
    p.write_text(json.dumps({'revision':1,'data':fixture()['schedule']['data']}))
    s=ScheduleStore(p)
    assert s.snapshot()['news_confirmed'] is False
    assert s.snapshot()['data']['news']['events']


def test_background_updates_without_open_dashboard(tmp_path):
    import time
    cfg=DashboardDraft(tmp_path/'dashboard_draft.json');d=cfg.snapshot()
    d['power']=True;d['pairs']['XAUUSDM']={'enabled':True,'lot':'0.01'};cfg.save(d)
    sched=ScheduleStore(tmp_path/'s4_schedule.json');data=sched.snapshot()['data']
    today=datetime.now(WIB).date();data['news']={'start':(today-timedelta(days=2)).isoformat(),'end':(today+timedelta(days=2)).isoformat(),'events':[]}
    data['weekend']=[{'symbol':'XAUUSDm','always_open':True,'close_day':0,'close_time':'00:00','open_day':0,'open_time':'00:00'}]
    sched.save(data,0,news_confirmed=True)
    api=FakeMT5();api.symbol_info=lambda sym:N(volume_min=.01,volume_max=100,volume_step=.01,currency_base='XAU',currency_profit='USD')
    m=Monitor(api,data_dir=str(tmp_path));m.start_background(interval=.02)
    try:
        deadline=time.monotonic()+2
        while m._latest is None and time.monotonic()<deadline:time.sleep(.01)
        assert m.latest()['scanner'][0]['controls']['config_ready']
        d['pairs']['XAUUSDM']['enabled']=False;cfg.save(d)
        deadline=time.monotonic()+2
        while m.latest()['scanner'][0]['controls']['reason']!='PAIR_OFF' and time.monotonic()<deadline:time.sleep(.01)
        assert m.latest()['scanner'][0]['controls']['reason']=='PAIR_OFF'
        assert not api.orders
    finally:m.close()


def test_qt_to_running_monitor_through_local_status(tmp_path,monkeypatch):
    import os,time,threading,json,urllib.request
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    import cc_qtdashboard as Q
    from command_center import make_server
    app=QApplication.instance() or QApplication([])
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda self:None)
    monkeypatch.setattr(Q.Dash,'_tf_refresh',lambda *_:None)
    monkeypatch.setattr(Q,'DashboardDraft',lambda _:DashboardDraft(tmp_path/'dashboard_draft.json'))
    monkeypatch.setattr(Q,'ScheduleStore',lambda _:ScheduleStore(tmp_path/'s4_schedule.json'))
    sched=ScheduleStore(tmp_path/'s4_schedule.json');sd=sched.snapshot()['data'];today=datetime.now(WIB).date()
    sd['news']={'start':(today-timedelta(days=2)).isoformat(),'end':(today+timedelta(days=2)).isoformat(),'events':[]}
    sd['weekend']=[{'symbol':'XAUUSDm','always_open':True,'close_day':0,'close_time':'00:00','open_day':0,'open_time':'00:00'}]
    sched.save(sd,0,news_confirmed=True)
    api=FakeMT5();api.symbol_info=lambda _s:N(volume_min=.01,volume_max=1,volume_step=.01,currency_base='XAU',currency_profit='USD')
    m=Monitor(api,data_dir=str(tmp_path));m.start_background(.03)
    server=make_server(m,0);thr=threading.Thread(target=server.serve_forever,daemon=True);thr.start()
    def read():
        with urllib.request.urlopen('http://127.0.0.1:%d/api/status'%server.server_port,timeout=2) as r:return json.load(r)
    d=Q.Dash();d.show()
    try:
        d._apply(read());d.cmb_syms.setCurrentText('XAUUSDm');d.ent_lot.setText('0.01');d._apply_lot()
        QTest.mouseClick(d.btn_pair_draft,Qt.LeftButton);QTest.mouseClick(d.btn_halt,Qt.LeftButton)
        deadline=time.monotonic()+2
        while time.monotonic()<deadline:
            state=read()
            if state['scanner'][0]['controls']['config_ready']:break
            time.sleep(.02)
        assert state['scanner'][0]['controls']['config_ready'] and not state['scanner'][0]['controls']['order_allowed']
        assert state['controls_status']['news_close_implemented'] is False
        QTest.mouseClick(d.btn_pair_draft,Qt.LeftButton)
        deadline=time.monotonic()+2
        while time.monotonic()<deadline:
            state=read()
            if state['scanner'][0]['controls']['reason']=='PAIR_OFF':break
            time.sleep(.02)
        assert state['scanner'][0]['controls']['reason']=='PAIR_OFF' and not api.orders
    finally:
        d.close();server.shutdown();server.server_close();thr.join();m.close()


def test_news_editor_clears_confirmation_when_content_changes(tmp_path,monkeypatch):
    import os
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from PySide6.QtWidgets import QApplication,QDialog,QLineEdit,QCheckBox,QPushButton
    import cc_qtdashboard as Q
    app=QApplication.instance() or QApplication([])
    sched=ScheduleStore(tmp_path/'s4_schedule.json');d=sched.snapshot()['data']
    d['news']={'start':'2026-10-01','end':'2026-10-31','events':[]};sched.save(d,0,news_confirmed=True)
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda self:None)
    monkeypatch.setattr(Q,'DashboardDraft',lambda _:DashboardDraft(tmp_path/'dashboard_draft.json'))
    monkeypatch.setattr(Q,'ScheduleStore',lambda _:ScheduleStore(tmp_path/'s4_schedule.json'))
    dash=Q.Dash()
    def edit(dlg):
        cb=dlg.findChild(QCheckBox);assert cb.isChecked()
        dlg.findChildren(QLineEdit)[0].setText('2026-10-02')
        assert not cb.isChecked()
        next(x for x in dlg.findChildren(QPushButton) if x.text()=='SIMPAN JADWAL').click()
        assert dlg.result()==QDialog.Accepted
        return dlg.result()
    monkeypatch.setattr(QDialog,'exec',edit)
    try:
        dash._edit_schedule('news')
        assert ScheduleStore(tmp_path/'s4_schedule.json').snapshot()['news_confirmed'] is False
    finally:dash.close()
