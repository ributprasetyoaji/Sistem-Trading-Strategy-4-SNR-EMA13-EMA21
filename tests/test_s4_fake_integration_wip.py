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
    return {'error':False,'revision':1,'data':{'news':{'start':str(d-timedelta(days=1)),'end':str(d+timedelta(days=3)),'events':events or []},
      'weekend':[{'symbol':x,'always_open':True,'close_day':0,'close_time':'00:00','open_day':0,'open_time':'00:00'} for x in symbols]}}

def inputs(symbols):
    out={}
    for sym in symbols:
        h,m5,m1=samples('SELL')
        out[sym]={'currencies':['USD'],'pair_enabled':True,'lot':'0.01','h1':h,'m5':m5,'m1':m1,
          'spec':{'lot_min':'0.01','lot_max':'100','lot_step':'0.01','tick_size':'0.01','tick_value':'18000',
                  'bid':'100','ask':'100.02','point':'0.01','stops_points':10,'cost_estimate':'1260'}}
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
