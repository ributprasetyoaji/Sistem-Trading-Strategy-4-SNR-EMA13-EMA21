import sys
from pathlib import Path
from datetime import datetime,timedelta,timezone
from copy import deepcopy
from types import SimpleNamespace as N
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
from cc_s4_fake_mt5_execution import FakeMT5,execute_fake_cycle
from cc_s4_daily_ledger import DailyLedger
from cc_s4_demo_order_journal import DemoJournal
from cc_s4_schedule import ScheduleStore
from cc_s4_lot_draft import LotDraftStore
from test_s4_candidate_preparation import samples,NOW
WIB=timezone(timedelta(hours=7))

def setup(tmp):
    h,m5,m1=samples('SELL');b=FakeMT5({FakeMT5.TIMEFRAME_H1:h,FakeMT5.TIMEFRAME_M5:m5,FakeMT5.TIMEFRAME_M1:m1},NOW)
    d=datetime.fromtimestamp(NOW,WIB).date();s=ScheduleStore(str(tmp/'schedule.json'))
    data={'news':{'start':str(d-timedelta(days=1)),'end':str(d+timedelta(days=2)),'events':[]},
          'weekend':[{'symbol':x,'always_open':True,'close_day':0,'close_time':'00:00','open_day':0,'open_time':'00:00'} for x in ('XAUUSD','USTEC')]}
    s.save(data,0,True);l=LotDraftStore(tmp/'lot.json');l.save_one('XAUUSD','0.01',0);l.save_one('USTEC','0.01',1)
    ledger=DailyLedger.bootstrap_new(tmp/'daily.sqlite');journal=DemoJournal.bootstrap_new(tmp/'journal.sqlite','Fake-Demo','123',8455001)
    pairs=[{'canonical':x,'symbol':x,'enabled':True,'currencies':['USD'],'cost_estimate':'0.07'} for x in ('XAUUSD','USTEC')]
    args={'now':NOW,'pairs':pairs,'schedule_snapshot':s.snapshot(),'lot_snapshot':l.snapshot(),'ledger':ledger,'journal':journal}
    return b,args

def test_two_fake_s4_entries_then_slot_limit_without_touching_manual(tmp_path):
    b,a=setup(tmp_path);manual=b.seed_manual('EURUSD')
    one=execute_fake_cycle(b,**a);two=execute_fake_cycle(b,**a);three=execute_fake_cycle(b,**a)
    assert len(one['opened_fake'])==len(two['opened_fake'])==1 and not three['opened_fake']
    assert len(b.positions_get())==3 and b.send_count==2
    assert all(x['sl']>0 and x['tp'] is None for x in one['opened_fake']+two['opened_fake'])
    assert next(p for p in b.positions_get() if p.ticket==manual).magic==0
    assert not one['real_order_sent'] and not one['allow_live']

@pytest.mark.parametrize('behavior',['timeout_after_fill','return_none','missing_sl','partial','reject'])
def test_unverified_outcome_never_retries_after_restart(tmp_path,behavior):
    b,a=setup(tmp_path);b.behavior=behavior
    first=execute_fake_cycle(b,**a);assert first['error'] and b.send_count==1 and not first['opened_fake']
    a['journal']=DemoJournal(tmp_path/'journal.sqlite','Fake-Demo','123',8455001)
    b.behavior='done';second=execute_fake_cycle(b,**a)
    assert second['error']=='ORDER_BELUM_TERREKONSILIASI' and b.send_count==1

def test_no_real_mt5_instance_or_subclass_accepted(tmp_path):
    b,a=setup(tmp_path)
    class Foreign:pass
    with pytest.raises(TypeError):execute_fake_cycle(Foreign(),**a)
    class Derived(FakeMT5):pass
    b.__class__=Derived
    with pytest.raises(TypeError):execute_fake_cycle(b,**a)

def test_manual_pair_never_touched_and_news_blocked(tmp_path):
    b,a=setup(tmp_path);manual=b.seed_manual('XAUUSD')
    r=execute_fake_cycle(b,**a);assert r['opened_fake'][0]['symbol']=='USTEC'
    before=next(p for p in b.positions_get() if p.ticket==manual)
    assert before.magic==0 and before.sl==1800
    b2,a2=setup(tmp_path/'other');a2['schedule_snapshot']['news_confirmed']=False
    r=execute_fake_cycle(b2,**a2);assert not r['opened_fake'] and b2.send_count==0

def test_daily_loss_prevents_new_fake_order(tmp_path):
    b,a=setup(tmp_path);a['ledger'].check(server='Fake-Demo',login='123',currency='USD',equity=277.78,now=NOW-1,connected=True)
    b.account.equity=232.78;r=execute_fake_cycle(b,**a)
    assert r['error']=='DAILY_LOSS' and b.send_count==0


def test_trailing_works_when_pair_off_and_never_changes_manual(tmp_path):
    b,a=setup(tmp_path);a['pairs']=a['pairs'][:1]
    first=execute_fake_cycle(b,**a);ticket=first['opened_fake'][0]['ticket']
    manual=b.seed_manual('XAUUSD');pos=next(p for p in b._positions if p.ticket==ticket)
    old=pos.sl;pos.profit=15.0;b.tick.bid=1980.;b.tick.ask=1980.2
    a['pairs'][0]['enabled']=False;a['now']+=1;b.tick.time=a['now']
    out=execute_fake_cycle(b,**a);assert out['trailed_fake']==[ticket]
    assert next(p for p in b._positions if p.ticket==ticket).sl<old
    assert next(p for p in b._positions if p.ticket==manual).sl==1800
    after=next(p for p in b._positions if p.ticket==ticket).sl;pos.profit=0
    a['now']+=1;b.tick.time=a['now'];execute_fake_cycle(b,**a)
    assert next(p for p in b._positions if p.ticket==ticket).sl==after


def test_news_close_only_fake_owned_even_during_daily_latch(tmp_path):
    b,a=setup(tmp_path);a['pairs']=a['pairs'][:1]
    first=execute_fake_cycle(b,**a);ticket=first['opened_fake'][0]['ticket']
    manual=b.seed_manual('XAUUSD')
    event=datetime.fromtimestamp(NOW+1800,WIB)
    a['schedule_snapshot']['data']['news']['events']=[{'date':event.strftime('%Y-%m-%d'),'time':event.strftime('%H:%M'),'currency':'USD','title':'FIKTIF'}]
    a['pairs'][0]['enabled']=False;b.account.equity=232.78
    out=execute_fake_cycle(b,**a)
    assert out['closed_news_fake']==[ticket] and out['error']=='DAILY_LOSS'
    assert [p.ticket for p in b.positions_get()]==[manual] and not out['real_order_sent']


def test_position_magic_changed_never_close_or_modify(tmp_path):
    b,a=setup(tmp_path);a['pairs']=a['pairs'][:1]
    ticket=execute_fake_cycle(b,**a)['opened_fake'][0]['ticket']
    pos=next(p for p in b._positions if p.ticket==ticket);pos.magic=0
    r=execute_fake_cycle(b,**a)
    assert r['error']=='POSISI_FAKE_BELUM_TERREKONSILIASI' and len(b.positions_get())==1
    assert not r['trailed_fake'] and not r['closed_news_fake']


def test_two_fake_threads_do_not_duplicate_signal(tmp_path):
    import threading
    b,a=setup(tmp_path);a['pairs']=a['pairs'][:1];barrier=threading.Barrier(2);results=[]
    def run():
        barrier.wait();results.append(execute_fake_cycle(b,**a))
    workers=[threading.Thread(target=run) for _ in range(2)]
    for t in workers:t.start()
    for t in workers:t.join()
    assert sum(len(r['opened_fake']) for r in results)==1 and b.send_count==1


def test_fake_modify_timeout_after_effect_blocks_new_entries_after_restart(tmp_path):
    b,a=setup(tmp_path);a['pairs']=a['pairs'][:1]
    ticket=execute_fake_cycle(b,**a)['opened_fake'][0]['ticket']
    p=next(x for x in b._positions if x.ticket==ticket);p.profit=15
    b.tick.bid=1980.;b.tick.ask=1980.2;a['pairs'][0]['enabled']=False;a['now']+=1;b.tick.time=a['now']
    original=b._modify_fake
    def timeout(ticket,sl):original(ticket,sl);return False
    b._modify_fake=timeout
    r=execute_fake_cycle(b,**a);assert r['error']=='TRAIL_FAKE_GAGAL' and b.send_count==1
    a['journal']=DemoJournal(tmp_path/'journal.sqlite','Fake-Demo','123',8455001)
    b._modify_fake=original;r=execute_fake_cycle(b,**a)
    assert r['error']=='MANAJEMEN_BELUM_TERREKONSILIASI' and b.send_count==1


def test_fake_close_timeout_after_effect_does_not_retry_other_order(tmp_path):
    b,a=setup(tmp_path);a['pairs']=a['pairs'][:1]
    ticket=execute_fake_cycle(b,**a)['opened_fake'][0]['ticket']
    event=datetime.fromtimestamp(NOW+1800,WIB)
    a['schedule_snapshot']['data']['news']['events']=[{'date':event.strftime('%Y-%m-%d'),'time':event.strftime('%H:%M'),'currency':'USD','title':'FIKTIF'}]
    original=b._close_fake
    def timeout(ticket):original(ticket);return False
    b._close_fake=timeout
    r=execute_fake_cycle(b,**a);assert r['error']=='CLOSE_FAKE_GAGAL' and not b.positions_get()
    b._close_fake=original;r=execute_fake_cycle(b,**a)
    assert r['error']=='POSISI_FAKE_BELUM_TERREKONSILIASI' and b.send_count==1
