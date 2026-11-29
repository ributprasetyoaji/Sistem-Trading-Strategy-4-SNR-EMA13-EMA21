import sys,threading
from pathlib import Path
from datetime import datetime,timedelta,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import pytest
from cc_s4_daily_ledger import DailyLedger
from cc_s4_fake_integration import FakeBroker,FakeSession,OWNER
from test_s4_candidate_preparation import samples,NOW

WIB=timezone(timedelta(hours=7))

def schedule(symbols,events=None):
    d=datetime.fromtimestamp(NOW,WIB).date()
    return {'error':False,'news_confirmed':True,'revision':1,'data':{'news':{'start':str(d-timedelta(days=1)),'end':str(d+timedelta(days=3)),'events':events or []},
      'weekend':[{'symbol':x,'always_open':True,'close_day':0,'close_time':'00:00','open_day':0,'open_time':'00:00'} for x in symbols]}}

def inputs(symbols):
    out={}
    for sym in symbols:
        h,m5,m1=samples('SELL')
        out[sym]={'currencies':['USD'],'pair_enabled':True,'lot':'0.01','h1':h,'m5':m5,'m1':m1,
          'spec':{'lot_min':'0.01','lot_max':'100','lot_step':'0.01','tick_size':'0.01','tick_value':'18000',
                  'bid':'100','ask':'100.02','point':'0.01','stops_points':10,'freeze_points':0,'cost_estimate':'1260'}}
    return out

def ctx(symbols):return dict(now=NOW,server='Demo',login='123',currency='IDR',equity=5_000_000,connected=True,schedule=schedule(symbols),news_coverage_confirmed=True,pairs=inputs(symbols))


def test_full_fake_cycle_two_slots_and_no_tp(tmp_path):
 b=FakeBroker();s=FakeSession(b,DailyLedger.bootstrap_new(tmp_path/'risk.sqlite'));c=ctx(['XAUUSDm','USTEC','EURUSD'])
 r=s.cycle(**c)
 assert not r['allow_live'] and len(r['opened'])==2
 assert all(p['owner']==OWNER and p['sl']>0 and p['tp'] is None for p in r['opened'])
 assert [p['symbol'] for p in r['opened']]==['EURUSD','USTEC'] # sama waktu -> tie-break deterministik
 assert len(b.positions())==2


def test_manual_not_slot_but_blocks_same_pair(tmp_path):
 b=FakeBroker();b.seed_other('XAUUSDm');s=FakeSession(b,DailyLedger.bootstrap_new(tmp_path/'risk.sqlite'));c=ctx(['XAUUSDm','USTEC','EURUSD'])
 r=s.cycle(**c);assert len(r['opened'])==2 and r['blocked']['XAUUSDm']=='POSISI_SUDAH_ADA_ATAU_TIDAK_TERSEDIA'
 assert len(b.positions())==3 and len([p for p in b.positions() if p['owner']==OWNER])==2


def test_daily_latch_persists_and_bad_input_fails_closed(tmp_path):
 l=DailyLedger.bootstrap_new(tmp_path/'risk.sqlite');b=FakeBroker();s=FakeSession(b,l);c=ctx(['XAUUSDm'])
 c['news_coverage_confirmed']=False;assert not s.cycle(**c)['opened']
 c['news_coverage_confirmed']=True;c['equity']=4_190_000;assert not s.cycle(**c)['opened']
 c['equity']=6_000_000;assert s.cycle(**c)['error']=='DAILY_LOSS'
 assert not b.positions()


def test_news_close_only_owned_even_when_daily_latched_and_pair_off(tmp_path):
 l=DailyLedger.bootstrap_new(tmp_path/'risk.sqlite');b=FakeBroker();s=FakeSession(b,l);c=ctx(['XAUUSDm']);r=s.cycle(**c)
 assert len(r['opened'])==1;b.seed_other('XAUUSDm')
 news_time=datetime.fromtimestamp(NOW+60+1800,WIB)
 event={'date':news_time.strftime('%Y-%m-%d'),'time':news_time.strftime('%H:%M'),'currency':'USD','title':'FIKTIF'}
 c.update(now=NOW+60,equity=4_190_000,schedule=schedule(['XAUUSDm'],[event]));c['pairs']['XAUUSDm']['pair_enabled']=False
 r=s.cycle(**c)
 assert len(r['news_closed'])==1 and r['error']=='DAILY_LOSS'
 assert len(b.positions())==1 and b.positions()[0]['owner']=='MANUAL_FAKE'


def test_missing_position_snapshot_and_invalid_stop_refuse_entry(tmp_path):
 b=FakeBroker();s=FakeSession(b,DailyLedger.bootstrap_new(tmp_path/'risk.sqlite'));c=ctx(['XAUUSDm'])
 b.snapshot_available=False;assert s.cycle(**c)['error']=='POSISI_TIDAK_LENGKAP'
 b.snapshot_available=True;c['pairs']['XAUUSDm']['spec']['lot_min']='0.05'
 assert not s.cycle(**c)['opened'] and not b.positions()


def test_two_sessions_same_fake_lock_capacity_and_dedup(tmp_path):
 b=FakeBroker();l=DailyLedger.bootstrap_new(tmp_path/'risk.sqlite');sessions=[FakeSession(b,l),FakeSession(b,l)]
 c=ctx(['XAUUSDm','USTEC','EURUSD']);barrier=threading.Barrier(2);out=[]
 def run(s):barrier.wait();out.append(s.cycle(**c))
 threads=[threading.Thread(target=run,args=(s,)) for s in sessions]
 for t in threads:t.start()
 for t in threads:t.join()
 assert sum(len(x['opened']) for x in out)==2 and len(b.positions())==2


def test_cannot_use_real_or_other_broker(tmp_path):
 class Foreign:pass
 with pytest.raises(TypeError):FakeSession(Foreign(),DailyLedger.bootstrap_new(tmp_path/'risk.sqlite'))


def test_trailing_fake_only_never_touch_manual_even_if_pair_off(tmp_path):
 b=FakeBroker();s=FakeSession(b,DailyLedger.bootstrap_new(tmp_path/'risk.sqlite'));c=ctx(['XAUUSDm']);r=s.cycle(**c)
 ticket=r['opened'][0]['ticket'];initial_stop=r['opened'][0]['sl'];b.seed_other('XAUUSDm')
 settings=c['pairs']['XAUUSDm'];settings['pair_enabled']=False;settings['floating_profit']=270_000
 settings['spec']['bid']='80';settings['spec']['ask']='80.02'
 c['now']=NOW+1
 r=s.cycle(**c);assert r['trailed']==[ticket] and not r['allow_live']
 pos=b.positions();owned=next(x for x in pos if x['owner']==OWNER);other=next(x for x in pos if x['owner']!='S4_FAKE_ONLY')
 assert owned['sl']<initial_stop and other=={'ticket':2,'symbol':'XAUUSDm','owner':'MANUAL_FAKE'}
 old=owned['sl'];settings['floating_profit']=0;c['now']=NOW+2;s.cycle(**c)
 assert next(x for x in b.positions() if x['owner']==OWNER)['sl']==old


def test_wrong_account_does_not_manage_any_fake_position(tmp_path):
 b=FakeBroker();s=FakeSession(b,DailyLedger.bootstrap_new(tmp_path/'risk.sqlite'));c=ctx(['XAUUSDm']);r=s.cycle(**c)
 assert len(r['opened'])==1
 c['login']='different';c['pairs']['XAUUSDm']['floating_profit']=270_000;c['pairs']['XAUUSDm']['spec']['bid']='80';c['pairs']['XAUUSDm']['spec']['ask']='80.02'
 r=s.cycle(**c);assert r['error']=='KONEKSI_ATAU_AKUN_ATAU_PAIR_INVALID'
 assert not r['opened'] and not r['trailed'] and not r['news_closed']

def test_used_signal_not_reopened_after_fake_close(tmp_path):
 b=FakeBroker();s=FakeSession(b,DailyLedger.bootstrap_new(tmp_path/'risk.sqlite'));c=ctx(['XAUUSDm']);r=s.cycle(**c)
 assert b._news_close(r['opened'][0]['ticket'])
 r=s.cycle(**c);assert not r['opened'] and r['blocked']['XAUUSDm']=='SINYAL_SUDAH_DIGUNAKAN'


def test_real_draft_stores_feed_fake_cycle_with_explicit_mapping(tmp_path):
 from cc_s4_schedule import ScheduleStore
 from cc_s4_lot_draft import LotDraftStore
 b=FakeBroker();ledger=DailyLedger.bootstrap_new(tmp_path/'daily.sqlite');session=FakeSession(b,ledger)
 sched=ScheduleStore(str(tmp_path/'schedule.json'));saved=sched.save(schedule(['XAUUSDm','USTEC'])['data'],0,True)
 lots=LotDraftStore(tmp_path/'lot.json');lots.save_one('XAUUSD','0.01',0);lots.save_one('USTEC','0.01',1)
 c=ctx(['XAUUSDm','USTEC']);c.pop('schedule');c['pairs']['XAUUSDm']['canonical']='XAUUSD';c['pairs']['USTEC']['canonical']='USTEC'
 pairs=c.pop('pairs');r=session.cycle_from_drafts(lot_snapshot=lots.snapshot(),pairs=pairs,schedule=saved,**c)
 assert len(r['opened'])==2 and all(not p['tp'] and p['sl'] for p in r['opened']) and not r['allow_live']


def test_missing_draft_or_unconfirmed_calendar_prevents_fake_entry(tmp_path):
 from cc_s4_schedule import ScheduleStore
 from cc_s4_lot_draft import LotDraftStore
 b=FakeBroker();session=FakeSession(b,DailyLedger.bootstrap_new(tmp_path/'daily.sqlite'))
 sched=ScheduleStore(str(tmp_path/'schedule.json'));snap=sched.save(schedule(['XAUUSDm'])['data'],0)
 lots=LotDraftStore(tmp_path/'lot.json');lots.save_one('XAUUSD','0.01',0)
 c=ctx(['XAUUSDm']);c.pop('schedule');c['pairs']['XAUUSDm']['canonical']='XAUUSD';pairs=c.pop('pairs')
 r=session.cycle_from_drafts(lot_snapshot=lots.snapshot(),pairs=pairs,schedule=snap,**c)
 assert not r['opened'] and r['blocked']['XAUUSDm']=='JADWAL_BELUM_TERVERIFIKASI'
 sched.save(snap['data'],1,True);pairs['XAUUSDm']['canonical']='MISSING'
 r=session.cycle_from_drafts(lot_snapshot=lots.snapshot(),pairs=pairs,schedule=sched.snapshot(),**c)
 assert not r['opened'] and not b.positions()


def test_qt_schedules_lot_to_fake_entry_then_news_close(tmp_path,monkeypatch):
 import os,time
 from types import SimpleNamespace
 from PySide6.QtCore import QTimer
 from PySide6.QtWidgets import QApplication,QDialog,QTextEdit,QLineEdit,QPushButton,QCheckBox
 from PySide6.QtTest import QTest
 import cc_dashboard as API
 from cc_s4_schedule import ScheduleStore
 from cc_s4_lot_draft import LotDraftStore
 import cc_qtdashboard as Q
 os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
 app=QApplication.instance() or QApplication([])
 sc=ScheduleStore(str(tmp_path/'schedule.json'));lot=LotDraftStore(tmp_path/'lot.json')
 srv=API.make_server(SimpleNamespace(schedule=sc,lot_draft=lot,wants=['XAUUSD']),0,'')
 th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
 monkeypatch.setattr(Q.Dash,'_poll_loop',lambda self:None)
 d=Q.Dash();d.active_port=srv.server_port;d._ui_engine_ok=True
 snap=schedule(['XAUUSDm'])['data'];errors=[]
 def fill(kind):
  try:
   dlg=next(x for x in d.findChildren(QDialog) if x.isVisible());text=dlg.findChild(QTextEdit)
   if kind=='news':
    edits=dlg.findChildren(QLineEdit);edits[0].setText(snap['news']['start']);edits[1].setText(snap['news']['end'])
    text.clear();dlg.findChild(QCheckBox,'news_coverage_confirm').setChecked(True)
   else:text.setPlainText('XAUUSDm | 24/7')
   next(x for x in dlg.findChildren(QPushButton) if x.text()=='SIMPAN DRAFT').click()
  except Exception as e:errors.append(str(e))
 try:
  for kind in ('news','weekend'):
   QTimer.singleShot(10,lambda k=kind:fill(k))
   QTimer.singleShot(2000,lambda:[x.close() for x in d.findChildren(QDialog) if x.isVisible()])
   d._edit_schedule(kind)
  assert not errors and sc.snapshot()['news_confirmed']
  d.snap={'lot_draft_error':False};d._apply_lot_panel({'scanner':[{'symbol':'XAUUSD'}],'lot_draft_error':False})
  d.cmb_syms.setCurrentText('XAUUSD');d.ent_lot.setText('0.01');d._apply_lot()
  deadline=time.monotonic()+3
  while d._lot_draft_pending and time.monotonic()<deadline:QTest.qWait(20)
  assert lot.snapshot()['lots']=={'XAUUSD':'0.01'}
  b=FakeBroker();session=FakeSession(b,DailyLedger.bootstrap_new(tmp_path/'risk.sqlite'))
  c=ctx(['XAUUSDm']);c.pop('schedule');c['pairs']['XAUUSDm']['canonical']='XAUUSD';pairs=c.pop('pairs')
  r=session.cycle_from_drafts(lot_snapshot=lot.snapshot(),pairs=pairs,schedule=sc.snapshot(),**c)
  assert len(r['opened'])==1 and not r['allow_live']
  event_time=datetime.fromtimestamp(NOW+60+1800,WIB)
  edited=sc.snapshot();edited['data']['news']['events']=[{'date':event_time.strftime('%Y-%m-%d'),'time':event_time.strftime('%H:%M'),'currency':'USD','title':'FIKTIF'}]
  sc.save(edited['data'],edited['revision'],True);c['now']=NOW+60
  r=session.cycle_from_drafts(lot_snapshot=lot.snapshot(),pairs=pairs,schedule=sc.snapshot(),**c)
  assert len(r['news_closed'])==1 and not b.positions() and not r['allow_live']
 finally:
  d.close();srv.shutdown();srv.server_close();th.join()


def test_fake_news_reconnect_after_event_still_closes_only_owned(tmp_path):
 b=FakeBroker();s=FakeSession(b,DailyLedger.bootstrap_new(tmp_path/'risk.sqlite'));c=ctx(['XAUUSDm'])
 r=s.cycle(**c);assert len(r['opened'])==1;b.seed_other('XAUUSDm')
 when=datetime.fromtimestamp(NOW+60,WIB)
 event={'date':when.strftime('%Y-%m-%d'),'time':when.strftime('%H:%M'),'currency':'USD','title':'FIKTIF'}
 c.update(now=NOW+120,schedule=schedule(['XAUUSDm'],[event]));c['pairs']['XAUUSDm']['pair_enabled']=False
 r=s.cycle(**c)
 assert len(r['news_closed'])==1 and len(b.positions())==1 and b.positions()[0]['owner']=='MANUAL_FAKE'
 assert not r['allow_live']
