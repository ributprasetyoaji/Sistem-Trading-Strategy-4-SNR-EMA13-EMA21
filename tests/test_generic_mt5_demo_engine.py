"""Only fake MT5 objects. No live broker calls are made in tests."""
import copy, sys, time
from datetime import datetime,timedelta
from pathlib import Path
from types import SimpleNamespace as N
import pytest
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root),str(root/'python'),str(root/'experimental')]
from cc_s4_schedule import DashboardDraft,ScheduleStore,WIB
from demo_order_journal import DemoJournal
import mt5_demo_engine as M
from mt5_demo_engine import DemoEngine, DemoWorker, Limits, Candidate
from experimental.entry2_daily_ledger import SimulationLedger,ExperimentalS4DailyGuard

class MT5Fake:
    ACCOUNT_TRADE_MODE_DEMO=0;ACCOUNT_TRADE_MODE_REAL=2;ACCOUNT_MARGIN_MODE_RETAIL_HEDGING=2
    SYMBOL_TRADE_MODE_FULL=4;SYMBOL_TRADE_MODE_CLOSEONLY=3
    ORDER_TYPE_BUY=0;ORDER_TYPE_SELL=1;POSITION_TYPE_BUY=0;POSITION_TYPE_SELL=1
    TRADE_ACTION_DEAL=1;ORDER_TIME_GTC=0;ORDER_FILLING_FOK=0;TRADE_RETCODE_DONE=10009
    DEAL_ENTRY_IN=0;DEAL_ENTRY_OUT=1
    def __init__(self):
        self.account=N(server='FAKE',login=123,currency='USD',trade_mode=0,margin_mode=2,equity=1000.,margin_free=900.,trade_allowed=True,trade_expert=True)
        self.term=N(connected=True,trade_allowed=True,tradeapi_disabled=False)
        self.info=N(volume_min=.01,volume_max=100,volume_step=.01,currency_base='XAU',currency_profit='USD',trade_mode=4,point=.01,trade_tick_size=.01,trade_stops_level=10,trade_freeze_level=0)
        self.tick=N(bid=2000.,ask=2000.2,time=int(time.time()))
        self.positions=[];self.pending=[];self.deals={};self.send_count=0;self.behavior='done'
        self.last_request=None;self.check_allowed=True
        self.s4_realized='0';self.s4_floating='0';self.s4_complete=True
    def terminal_info(self):return copy.copy(self.term)
    def account_info(self):return copy.copy(self.account)
    def positions_get(self,**kw):return tuple(copy.deepcopy(p) for p in self.positions if not kw or p.ticket==kw.get('ticket'))
    def orders_get(self):return tuple(copy.deepcopy(self.pending))
    def symbol_info(self,symbol):return copy.copy(self.info)
    def symbol_info_tick(self,symbol):return copy.copy(self.tick)
    def order_calc_profit(self,kind,symbol,volume,price,stop):return -abs(price-stop)*volume*100
    def order_calc_margin(self,kind,symbol,volume,price):return 10.
    def order_check(self,req):return N(retcode=0 if self.check_allowed else 10006)
    def order_send(self,req):
        self.send_count+=1;self.last_request=copy.deepcopy(req)
        if self.behavior=='reject':return N(retcode=10006,deal=0)
        if 'position' not in req:
            vol=req['volume']/2 if self.behavior=='partial' else req['volume']
            p=N(ticket=42,identifier=77,symbol=req['symbol'],magic=req['magic'],type=req['type'],volume=vol,sl=(0 if self.behavior in ('no_sl','no_sl_timeout_close','no_sl_reject_close') else (1996.0 if self.behavior=='wrong_sl' else req['sl'])),tp=req['tp'],price_open=(2050.0 if self.behavior=='high_slippage' else req['price']),time=int(time.time()))
            self.positions.append(p)
            self.deals[501]=N(position_id=77,symbol=req['symbol'],magic=req['magic'],type=req['type'],entry=0,volume=vol)
            if self.behavior=='timeout':raise TimeoutError('unknown result')
            return N(retcode=10009,deal=501)
        if self.behavior=='no_sl_reject_close':return N(retcode=10006,deal=0)
        p=next(p for p in self.positions if p.ticket==req['position'])
        self.positions.remove(p)
        self.deals[502]=N(position_id=p.identifier,symbol=p.symbol,magic=req['magic'],type=req['type'],entry=1,volume=p.volume)
        if self.behavior in ('timeout_close','no_sl_timeout_close'):raise TimeoutError('unknown close')
        return N(retcode=10009,deal=502)
    def history_deals_get(self,*,ticket):
        if self.behavior=='missing_history':return None
        return [copy.copy(self.deals[ticket])] if ticket in self.deals else []


def setup(tmp, enabled=True):
    d=DashboardDraft(tmp/'dashboard_draft.json');v=d.snapshot();v['power']=True;v['pairs']['XAUUSDM']={'enabled':True,'lot':'0.01'};d.save(v)
    s=ScheduleStore(tmp/'s4_schedule.json');v=s.snapshot()['data'];today=datetime.now(WIB).date()
    v['news']={'start':(today-timedelta(days=2)).isoformat(),'end':(today+timedelta(days=2)).isoformat(),'events':[]}
    v['weekend']=[{'symbol':'XAUUSDm','always_open':True,'close_day':0,'close_time':'00:00','open_day':0,'open_time':'00:00'}]
    s.save(v,0,news_confirmed=True)
    j=DemoJournal.bootstrap_new(tmp/'demo.sqlite','FAKE','123',8455001)
    b=MT5Fake();limits=Limits('20','100','0.5','45',3,15,10)
    ledger=SimulationLedger(tmp/'s4_fake_ledger.sqlite',server='FAKE',login='123',currency='USD',magic=8455001)
    midnight=datetime.now(WIB).replace(hour=0,minute=0,second=0,microsecond=0).timestamp()
    ledger.set_midnight_reference(timestamp=midnight,realized=0,floating=0,complete=True,verified_midnight=True)
    def collector(*,account,journal_identity,now):
        return {'identity':('FAKE','123','USD','8455001'),'timestamp':now,'realized':b.s4_realized,'floating':b.s4_floating,'complete':b.s4_complete}
    guard=ExperimentalS4DailyGuard(ledger,collector)
    engine=DemoEngine(b,data_dir=tmp,journal=j,limits=limits,enabled=enabled,s4_daily_guard=guard)
    return engine,b

SIG=Candidate('new-signal','XAUUSDm','BUY','1995','2010')

@pytest.fixture
def fake_only():
    # Explicit fixture: all test executions use MT5Fake, never real MT5.
    return None


def test_default_disabled_blocks_all_and_worker(tmp_path):
    e,b=setup(tmp_path,enabled=False)
    assert e.enter(SIG)['reason']=='ENGINE_NONAKTIF'
    assert e.close(42,reason='SIGNAL')['reason']=='ENGINE_NONAKTIF'
    assert e.cycle(candidate=SIG)['reason']=='ENGINE_NONAKTIF'
    with pytest.raises(ValueError):DemoWorker(e).start()
    assert b.send_count==0


def test_disabled_blocks_before_reading_mt5(tmp_path):
    e,b=setup(tmp_path,enabled=False)
    e.api=object()
    assert e.enter(SIG)['reason']=='ENGINE_NONAKTIF'


def test_generic_signal_end_to_end_open_and_close_only_fake(tmp_path,fake_only):
    e,b=setup(tmp_path);r=e.enter(SIG)
    assert r['ok'] and r['ticket']==42 and r['attempted'] and not r['allow_live'] and b.send_count==1
    assert b.positions[0].sl==1995 and b.last_request['type_filling']==b.ORDER_FILLING_FOK
    r=e.close(42,reason='SIGNAL');assert r['ok'] and not b.positions and b.send_count==2
    assert not e.enter(SIG)['ok'] and b.send_count==2

@pytest.mark.parametrize('side,sl,tp', [('SELL','2005','1990'),('BUY','1995','0')])
def test_generic_sell_and_no_tp_supported_in_fake(tmp_path,fake_only,side,sl,tp):
    e,b=setup(tmp_path);r=e.enter(Candidate('a','XAUUSDm',side,sl,tp));assert r['ok']
    assert e.close(r['ticket'],reason='SIGNAL')['ok']

@pytest.mark.parametrize('case', ['live','netting','disconnected','auto_off','account_changed','no_positions','no_pending','pending_same','manual_same','tick_old','spread','sl','tp','risk','margin','check','pair_off','lot','news_unknown','weekend_unknown'])
def test_guards_before_sending_on_fake(tmp_path,fake_only,case):
    e,b=setup(tmp_path);sig=SIG
    if case=='live':b.account.trade_mode=2
    if case=='netting':b.account.margin_mode=0
    if case=='disconnected':b.term.connected=False
    if case=='auto_off':b.term.trade_allowed=False
    if case=='account_changed':b.account.login=456
    if case=='no_positions':b.positions_get=lambda **kw:None
    if case=='no_pending':b.orders_get=lambda:None
    if case=='pending_same':b.pending.append(N(ticket=999,symbol='XAUUSDm'))
    if case=='manual_same':b.positions.append(N(ticket=1,identifier=1,symbol='XAUUSDm',magic=0,type=0,volume=.01,sl=0.,tp=0.,time=int(time.time())))
    if case=='tick_old':b.tick.time-=300
    if case=='spread':b.tick.ask=2002.
    if case=='sl':sig=Candidate('a','XAUUSDm','BUY','2001','2010')
    if case=='tp':sig=Candidate('a','XAUUSDm','BUY','1995','1999')
    if case=='risk':sig=Candidate('a','XAUUSDm','BUY','1900','2010')
    if case=='margin':b.account.margin_free=1
    if case=='check':b.check_allowed=False
    if case in ('pair_off','lot'):
        s=DashboardDraft(tmp_path/'dashboard_draft.json');d=s.snapshot();d['pairs']['XAUUSDM']['enabled']=(case!='pair_off');d['pairs']['XAUUSDM']['lot']='0.015' if case=='lot' else '0.01';s.save(d)
    if case in ('news_unknown','weekend_unknown'):
        s=ScheduleStore(tmp_path/'s4_schedule.json');snap=s.snapshot();data=snap['data']
        if case=='weekend_unknown':data['weekend']=[]
        s.save(data,snap['revision'],news_confirmed=(case!='news_unknown'))
    r=e.enter(sig);assert not r['ok'] and not r['attempted'] and b.send_count==0, (case,r)

@pytest.mark.parametrize('behavior',['timeout','reject','partial','missing_history'])
def test_unverified_entry_stays_unresolved_across_restart_no_retry(tmp_path,fake_only,behavior):
    e,b=setup(tmp_path);b.behavior=behavior;r=e.enter(SIG)
    assert not r['ok'] and r['attempted'] and b.send_count==1,(behavior,r)
    b.behavior='done';e=DemoEngine(b,data_dir=tmp_path,journal=DemoJournal(tmp_path/'demo.sqlite','FAKE','123',8455001),limits=e.limits,enabled=True,s4_daily_guard=e.s4_daily_guard)
    r=e.enter(Candidate('new','XAUUSDm','BUY','1995','2010'))
    assert not r['ok'] and b.send_count==1


def test_unverified_exit_stays_unresolved_across_restart_no_retry(tmp_path,fake_only):
    e,b=setup(tmp_path);assert e.enter(SIG)['ok'];b.behavior='timeout_close'
    r=e.close(42,reason='SIGNAL');assert not r['ok'] and r['attempted'] and b.send_count==2
    b.behavior='done';e=DemoEngine(b,data_dir=tmp_path,journal=DemoJournal(tmp_path/'demo.sqlite','FAKE','123',8455001),limits=e.limits,enabled=True,s4_daily_guard=e.s4_daily_guard)
    assert not e.enter(Candidate('next','XAUUSDm','BUY','1995','2010'))['ok'] and b.send_count==2


def test_close_refuses_manual_and_unjournaled_positions(tmp_path,fake_only):
    e,b=setup(tmp_path);b.positions.append(N(ticket=3,identifier=3,symbol='XAUUSDm',magic=0,type=0,volume=.01,sl=0.,tp=0.,time=int(time.time())))
    r=e.close(3,reason='SIGNAL');assert not r['ok'] and b.send_count==0


def test_cycle_closes_news_before_entry_only_owned(tmp_path,fake_only):
    e,b=setup(tmp_path);assert e.enter(SIG)['ok']
    b.positions.append(N(ticket=3,identifier=3,symbol='EURUSDm',magic=0,type=0,volume=.01,sl=0.,tp=0.,time=int(time.time())))
    s=ScheduleStore(tmp_path/'s4_schedule.json');snap=s.snapshot();data=snap['data']
    event=datetime.now(WIB)+timedelta(minutes=29)
    data['news']['events']=[{'date':event.strftime('%Y-%m-%d'),'time':event.strftime('%H:%M'),'currency':'USD','title':'FAKE'}]
    s.save(data,snap['revision'],news_confirmed=True)
    r=e.cycle(candidate=Candidate('next','XAUUSDm','BUY','1995','2010'))
    assert r['ok'] and len(r['exits'])==1 and r['entry'] is None and b.send_count==2
    assert [p.ticket for p in b.positions]==[3]


def test_news_close_ignores_lot_and_power_and_exit_can_use_closeonly(tmp_path,fake_only):
    e,b=setup(tmp_path);assert e.enter(SIG)['ok'];b.info.trade_mode=b.SYMBOL_TRADE_MODE_CLOSEONLY;b.tick.ask=2003
    d=DashboardDraft(tmp_path/'dashboard_draft.json');cfg=d.snapshot();cfg['power']=False;cfg['pairs']['XAUUSDM']['lot']='';d.save(cfg)
    s=ScheduleStore(tmp_path/'s4_schedule.json');snap=s.snapshot();data=snap['data'];event=datetime.now(WIB)+timedelta(minutes=29)
    data['news']['events']=[{'date':event.strftime('%Y-%m-%d'),'time':event.strftime('%H:%M'),'currency':'USD','title':'FAKE'}]
    s.save(data,snap['revision'],news_confirmed=True)
    r=e.cycle();assert r['ok'] and len(r['exits'])==1 and not b.positions


def test_reconnect_after_news_window_closes_existing_s4_fake(tmp_path,fake_only):
    e,b=setup(tmp_path);assert e.enter(SIG)['ok']
    event=datetime.now(WIB)-timedelta(hours=1)
    b.positions[0].time=int((event-timedelta(hours=1)).timestamp())
    s=ScheduleStore(tmp_path/'s4_schedule.json');snap=s.snapshot();data=snap['data']
    data['news']['events']=[{'date':event.strftime('%Y-%m-%d'),'time':event.strftime('%H:%M'),'currency':'USD','title':'FAKE'}]
    s.save(data,snap['revision'],news_confirmed=True)
    r=e.cycle();assert r['ok'] and r['exits'][0]['ok'] and b.send_count==2 and not b.positions


def test_missing_news_history_coverage_blocks_new_entry(tmp_path,fake_only):
    e,b=setup(tmp_path);assert e.enter(SIG)['ok']
    b.positions[0].time=int((datetime.now(WIB)-timedelta(days=10)).timestamp())
    r=e.cycle(candidate=Candidate('next','XAUUSDm','BUY','1995','2010'))
    assert not r['ok'] and r['reason']=='STATUS_NEWS_TIDAK_DIKETAHUI' and b.send_count==1


def test_close_is_allowed_for_explicit_signal_even_if_news_unknown(tmp_path,fake_only):
    e,b=setup(tmp_path);assert e.enter(SIG)['ok']
    s=ScheduleStore(tmp_path/'s4_schedule.json');snap=s.snapshot();s.save(snap['data'],snap['revision'],news_confirmed=False)
    r=e.cycle(exit_tickets=[42]);assert r['ok'] and not b.positions and b.send_count==2


def test_pair_off_does_not_trigger_news_close_fake(tmp_path,fake_only):
    e,b=setup(tmp_path);assert e.enter(SIG)['ok']
    d=DashboardDraft(tmp_path/'dashboard_draft.json');cfg=d.snapshot();cfg['pairs']['XAUUSDM']['enabled']=False;d.save(cfg)
    s=ScheduleStore(tmp_path/'s4_schedule.json');snap=s.snapshot();data=snap['data'];event=datetime.now(WIB)+timedelta(minutes=29)
    data['news']['events']=[{'date':event.strftime('%Y-%m-%d'),'time':event.strftime('%H:%M'),'currency':'USD','title':'FAKE'}];s.save(data,snap['revision'],news_confirmed=True)
    r=e.cycle();assert r['ok'] and r['exits']==[] and len(b.positions)==1 and b.send_count==1


def test_final_filter_change_before_send_blocks_and_leaves_journal_pending(tmp_path,fake_only,monkeypatch):
    e,b=setup(tmp_path)
    real=M.evaluate_pair_controls;calls=[0]
    def change(**kwargs):
        calls[0]+=1
        out=real(**kwargs)
        if calls[0]==2:out['config_ready']=False
        return out
    monkeypatch.setattr(M,'evaluate_pair_controls',change)
    r=e.enter(SIG);assert r['reason']=='FILTER_AKHIR_TIDAK_LULUS' and not r['attempted'] and b.send_count==0
    monkeypatch.setattr(M,'evaluate_pair_controls',real)
    r=e.enter(Candidate('next','XAUUSDm','BUY','1995','2010'))
    assert not r['ok'] and r['reason']=='ORDER_BELUM_TERREKONSILIASI' and b.send_count==0


def test_worker_handles_news_before_consulting_failed_plugin(tmp_path,fake_only):
    e,b=setup(tmp_path);assert e.enter(SIG)['ok']
    s=ScheduleStore(tmp_path/'s4_schedule.json');snap=s.snapshot();data=snap['data'];event=datetime.now(WIB)+timedelta(minutes=29)
    data['news']['events']=[{'date':event.strftime('%Y-%m-%d'),'time':event.strftime('%H:%M'),'currency':'USD','title':'FAKE'}];s.save(data,snap['revision'],news_confirmed=True)
    calls=[]
    def bad():calls.append('called');raise RuntimeError('provider failed')
    worker=DemoWorker(e,interval=.5,provider=bad);worker.start()
    deadline=time.monotonic()+2
    while time.monotonic()<deadline and b.positions:time.sleep(.01)
    assert worker.stop() and not b.positions and b.send_count==2


def test_current_news_close_not_blocked_by_missing_older_history(tmp_path,fake_only):
    e,b=setup(tmp_path);assert e.enter(SIG)['ok'];b.positions[0].time=int((datetime.now(WIB)-timedelta(days=10)).timestamp())
    s=ScheduleStore(tmp_path/'s4_schedule.json');snap=s.snapshot();data=snap['data'];event=datetime.now(WIB)+timedelta(minutes=29)
    data['news']['events']=[{'date':event.strftime('%Y-%m-%d'),'time':event.strftime('%H:%M'),'currency':'USD','title':'FAKE'}];s.save(data,snap['revision'],news_confirmed=True)
    r=e.cycle();assert r['ok'] and r['exits'][0]['ok'] and b.send_count==2


def test_two_engine_instances_one_fake_order_at_most(tmp_path,fake_only):
    import threading
    e,b=setup(tmp_path)
    other=DemoEngine(b,data_dir=tmp_path,journal=DemoJournal(tmp_path/'demo.sqlite','FAKE','123',8455001),limits=e.limits,enabled=True,s4_daily_guard=e.s4_daily_guard)
    barrier=threading.Barrier(2);out=[]
    def run(engine,candidate):barrier.wait();out.append(engine.enter(candidate))
    t1=threading.Thread(target=run,args=(e,SIG));t2=threading.Thread(target=run,args=(other,Candidate('other','XAUUSDm','BUY','1995','2010')))
    t1.start();t2.start();t1.join(5);t2.join(5)
    assert not t1.is_alive() and not t2.is_alive() and sum(r['ok'] for r in out)==1 and b.send_count==1


def test_missing_journal_fails_closed_before_send(tmp_path,fake_only):
    e,b=setup(tmp_path);(tmp_path/'demo.sqlite').unlink()
    r=e.enter(SIG);assert not r['ok'] and not r['attempted'] and b.send_count==0


def test_uncertain_new_entry_does_not_prevent_known_news_close(tmp_path,fake_only):
    e,b=setup(tmp_path);assert e.enter(SIG)['ok']
    con=e.journal._connect()
    con.execute("INSERT INTO intents(signal,symbol,state) VALUES('uncertain','EURUSD','ATTEMPTED')");con.commit();con.close()
    s=ScheduleStore(tmp_path/'s4_schedule.json');snap=s.snapshot();data=snap['data'];event=datetime.now(WIB)+timedelta(minutes=29)
    data['news']['events']=[{'date':event.strftime('%Y-%m-%d'),'time':event.strftime('%H:%M'),'currency':'USD','title':'FAKE'}];s.save(data,snap['revision'],news_confirmed=True)
    r=e.cycle();assert r['ok'] and not b.positions and b.send_count==2
    assert not e.enter(Candidate('new','XAUUSDm','BUY','1995','2010'))['ok'] and b.send_count==2


def test_attempted_exit_does_not_retry_after_close_uncertainty(tmp_path,fake_only):
    e,b=setup(tmp_path);assert e.enter(SIG)['ok'];b.behavior='timeout_close'
    assert e.close(42,reason='SIGNAL')['attempted'] and b.send_count==2
    b.behavior='done'
    r=e.close(42,reason='SIGNAL');assert not r['ok'] and b.send_count==2


def test_daily_limit_blocks_at_boundary_and_survives_restart(tmp_path,fake_only):
    e,b=setup(tmp_path);b.s4_realized='-45'
    r=e.enter(SIG);assert r['reason']=='BATAS_RUGI_S4_TERCAPAI' and not r['attempted'] and b.send_count==0
    e=DemoEngine(b,data_dir=tmp_path,journal=DemoJournal(tmp_path/'demo.sqlite','FAKE','123',8455001),limits=e.limits,enabled=True,s4_daily_guard=e.s4_daily_guard)
    assert e.enter(SIG)['reason']=='BATAS_RUGI_S4_TERCAPAI'


def test_daily_reference_cannot_be_replaced(tmp_path,fake_only):
    e,b=setup(tmp_path);day=datetime.now(WIB).strftime('%Y-%m-%d')
    with pytest.raises(ValueError,match='REFERENSI_EQUITY_BUKAN_PNL_S4'):e.set_daily_reference(day,'900')
    # Entire-account equity is intentionally not used for the S4 guard.
    b.account.equity=950.
    assert e.enter(SIG)['ok'] and b.send_count==1


def test_missing_daily_reference_blocks_entry_not_news_exit(tmp_path,fake_only):
    e,b=setup(tmp_path);assert e.enter(SIG)['ok']
    con=e.s4_daily_guard.ledger._connect();con.execute('DELETE FROM day_state');con.close()
    s=ScheduleStore(tmp_path/'s4_schedule.json');snap=s.snapshot();data=snap['data'];event=datetime.now(WIB)+timedelta(minutes=29)
    data['news']['events']=[{'date':event.strftime('%Y-%m-%d'),'time':event.strftime('%H:%M'),'currency':'USD','title':'FAKE'}];s.save(data,snap['revision'],news_confirmed=True)
    r=e.cycle();assert r['ok'] and r['exits'][0]['ok'] and not b.positions
    r=e.enter(Candidate('new','XAUUSDm','BUY','1995','2010'));assert not r['ok'] and b.send_count==2


def test_missing_daily_reference_fail_closed(tmp_path,fake_only):
    e,b=setup(tmp_path);con=e.s4_daily_guard.ledger._connect();con.execute('DELETE FROM day_state');con.close()
    r=e.enter(SIG);assert r['reason']=='REFERENSI_00_WIB_BELUM_TERSEDIA' and b.send_count==0


def test_daily_loss_latches_until_new_day_even_if_equity_recovers(tmp_path,fake_only):
    e,b=setup(tmp_path);b.s4_realized='-46'
    assert e.enter(SIG)['reason']=='BATAS_RUGI_S4_TERCAPAI'
    b.s4_realized='0'
    e=DemoEngine(b,data_dir=tmp_path,journal=DemoJournal(tmp_path/'demo.sqlite','FAKE','123',8455001),limits=e.limits,enabled=True,s4_daily_guard=e.s4_daily_guard)
    assert e.enter(SIG)['reason']=='BATAS_RUGI_S4_TERCAPAI' and b.send_count==0


def test_cycle_latches_daily_loss_even_without_candidate(tmp_path,fake_only):
    e,b=setup(tmp_path);b.s4_realized='-45'
    r=e.cycle();assert not r['ok'] and r['reason']=='BATAS_RUGI_S4_TERCAPAI'
    b.s4_realized='0'
    assert e.enter(SIG)['reason']=='BATAS_RUGI_S4_TERCAPAI' and b.send_count==0


def test_different_journals_in_same_directory_still_one_fake_order(tmp_path,fake_only):
    import threading
    e,b=setup(tmp_path)
    j=DemoJournal.bootstrap_new(tmp_path/'other.sqlite','FAKE','123',8455001)
    other=DemoEngine(b,data_dir=tmp_path,journal=j,limits=e.limits,enabled=True,s4_daily_guard=e.s4_daily_guard)
    barrier=threading.Barrier(2);out=[]
    def run(engine,candidate):barrier.wait();out.append(engine.enter(candidate))
    t1=threading.Thread(target=run,args=(e,SIG));t2=threading.Thread(target=run,args=(other,Candidate('other','XAUUSDm','BUY','1995','2010')))
    t1.start();t2.start();t1.join(5);t2.join(5)
    assert not t1.is_alive() and not t2.is_alive() and sum(r['ok'] for r in out)==1 and b.send_count==1


def test_daily_rollover_requires_new_reference(tmp_path,fake_only,monkeypatch):
    e,b=setup(tmp_path);b.s4_realized='-45'
    assert e.enter(SIG)['reason']=='BATAS_RUGI_S4_TERCAPAI'
    tomorrow=time.time()+86400;monkeypatch.setattr(M.time,'time',lambda:tomorrow);b.tick.time=int(tomorrow);b.s4_realized='0'
    r=e.enter(SIG);assert r['reason']=='REFERENSI_00_WIB_BELUM_TERSEDIA' and b.send_count==0
    midnight=datetime.fromtimestamp(tomorrow,WIB).replace(hour=0,minute=0,second=0,microsecond=0).timestamp();e.s4_daily_guard.ledger.set_midnight_reference(timestamp=midnight,realized=0,floating=0,complete=True,verified_midnight=True)
    assert e.enter(SIG)['ok'] and b.send_count==1


def test_account_change_in_final_precheck_blocks_before_fake_send(tmp_path,fake_only):
    e,b=setup(tmp_path);original=b.account_info;calls=[0]
    def account():
        calls[0]+=1
        if calls[0]>=5:b.account.trade_mode=2
        return original()
    b.account_info=account
    r=e.enter(SIG);assert not r['ok'] and not r['attempted'] and b.send_count==0


def test_account_switch_inside_send_is_known_unsolved_race_fake_only(tmp_path,fake_only):
    # This intentionally demonstrates a safety LIMITATION, not acceptance.
    e,b=setup(tmp_path);original=b.order_send;observed=[]
    def switched(req):
        b.account.trade_mode=2;observed.append(b.account.trade_mode)
        return original(req)
    b.order_send=switched
    r=e.enter(SIG)
    assert observed==[2] and b.send_count==1 and not r['ok'] and r['attempted']
    # MT5 order_send has no account-ID argument; a post-check cannot undo a fill.


@pytest.mark.parametrize('behavior',['no_sl','wrong_sl','high_slippage'])
def test_detected_bad_protection_attempts_emergency_exit_fake_only(tmp_path,fake_only,behavior):
    e,b=setup(tmp_path);b.behavior=behavior
    r=e.enter(SIG)
    assert not r['ok'] and r['attempted'] and b.send_count==2
    assert r['emergency_exit']['ok'] and not b.positions
    assert not e.enter(SIG)['ok'] and b.send_count==2


def test_qt_pair_and_lot_edits_control_fake_mt5_gateway(tmp_path,fake_only,monkeypatch):
    import os
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from PySide6.QtWidgets import QApplication
    import cc_qtdashboard as Q
    app=QApplication.instance() or QApplication([])
    e,b=setup(tmp_path)
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda self:None)
    monkeypatch.setattr(Q,'DashboardDraft',lambda _:DashboardDraft(tmp_path/'dashboard_draft.json'))
    monkeypatch.setattr(Q,'ScheduleStore',lambda _:ScheduleStore(tmp_path/'s4_schedule.json'))
    dash=Q.Dash()
    try:
        dash.cmb_syms.setCurrentText('XAUUSDm');dash._toggle_current_pair()
        r=e.enter(SIG);assert not r['ok'] and r['reason']=='PAIR_OFF' and b.send_count==0
        dash._toggle_current_pair();dash.ent_lot.setText('0.02');dash._apply_lot()
        r=e.enter(SIG);assert r['ok'] and b.positions[0].volume==.02 and b.send_count==1
    finally:dash.close()


@pytest.mark.parametrize('behavior',['no_sl_timeout_close','no_sl_reject_close'])
def test_emergency_close_uncertainty_never_retries_blindly(tmp_path,fake_only,behavior):
    e,b=setup(tmp_path);b.behavior=behavior
    r=e.enter(SIG)
    assert not r['ok'] and not r['emergency_exit']['ok'] and r['emergency_exit']['attempted'] and b.send_count==2
    b.behavior='done';e=DemoEngine(b,data_dir=tmp_path,journal=DemoJournal(tmp_path/'demo.sqlite','FAKE','123',8455001),limits=e.limits,enabled=True,s4_daily_guard=e.s4_daily_guard)
    assert not e.enter(Candidate('next','XAUUSDm','BUY','1995','2010'))['ok'] and b.send_count==2
    assert not e.close(42,reason='EMERGENCY')['ok'] and b.send_count==2


def test_owned_position_losing_sl_triggers_emergency_even_when_config_corrupt(tmp_path,fake_only):
    e,b=setup(tmp_path);assert e.enter(SIG)['ok'];b.positions[0].sl=0.
    (tmp_path/'dashboard_draft.json').write_text('corrupt')
    r=e.cycle();assert r['ok'] and r['exits'][0]['ok'] and not b.positions and b.send_count==2


def test_entry_stops_if_existing_s4_position_loses_sl_even_before_cycle(tmp_path,fake_only):
    e,b=setup(tmp_path);assert e.enter(SIG)['ok'];b.positions[0].sl=0.
    b.positions[0].symbol='EURUSDm'  # An example different pair; no order may be sent.
    r=e.enter(Candidate('next','XAUUSDm','BUY','1995','2010'))
    assert not r['ok'] and r['reason']=='POSISI_S4_TANPA_SL' and b.send_count==1


def test_engine_constructor_defaults_disabled(tmp_path):
    e,b=setup(tmp_path)
    e=DemoEngine(b,data_dir=tmp_path,journal=e.journal,limits=e.limits)
    assert not e.enabled and e.enter(SIG)['reason']=='ENGINE_NONAKTIF' and b.send_count==0


def test_import_as_package_does_not_start_or_connect_mt5():
    import subprocess
    result=subprocess.run([sys.executable,'-c',"import experimental.mt5_demo_engine as m; assert hasattr(m,'DemoEngine'); print('import-only')"],cwd=root,text=True,capture_output=True,timeout=10)
    assert result.returncode==0 and result.stdout.strip()=='import-only',result.stderr
