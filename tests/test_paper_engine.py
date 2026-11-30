"""Lifecycle tests on strictly in-memory fake broker, never real MT5."""
import sys, threading
from pathlib import Path
from datetime import datetime
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'experimental'))
from cc_s4_schedule import DashboardDraft, ScheduleStore
from test_active_filters import fixture,WIB
from paper_engine import PaperBroker, PaperEngine, PaperSignal

STAMP=datetime(2026,10,9,10,0,tzinfo=WIB).timestamp()
SIG=PaperSignal('id-001','XAUUSDm','BUY','1995','2010')

def prepare(tmp):
    f=fixture();cfg=DashboardDraft(tmp/'dashboard_draft.json');d=cfg.snapshot();d.update(f['settings']['data']);cfg.save(d)
    sched=ScheduleStore(tmp/'s4_schedule.json');sched.save(f['schedule']['data'],0,news_confirmed=True)
    broker=PaperBroker(now=STAMP)
    engine=PaperEngine.bootstrap_new(broker,tmp,tmp/'paper.sqlite',max_risk='20',contract_size='100')
    return engine,broker

def restart(tmp,broker):return PaperEngine(broker,tmp,tmp/'paper.sqlite',max_risk='20',contract_size='100')

def test_entry_and_exit_strategy_signal_fake(tmp_path):
    e,b=prepare(tmp_path);opened=e.enter(SIG,now=STAMP)
    assert opened['ok'] and opened['paper_only'] and not opened['real_order_sent']
    assert b.positions[opened['ticket']]['sl']=='1995'
    closed=e.exit(opened['ticket'],now=STAMP,reason='SIGNAL')
    assert closed['ok'] and not b.positions and b.actions==2
    assert e.enter(SIG,now=STAMP)['reason']=='SINYAL_SUDAH_DIPAKAI'


def test_news_close_is_executed_in_fake_only_for_own_position(tmp_path):
    e,b=prepare(tmp_path);t=e.enter(SIG,now=STAMP)['ticket']
    news=datetime(2026,10,9,19,0,tzinfo=WIB).timestamp();b.tick_time=news
    res=e.exit(t,now=news,reason='NEWS')
    assert res['ok'] and not b.positions and res['real_order_sent'] is False


def test_news_close_does_not_target_manual_position(tmp_path):
    e,b=prepare(tmp_path);b.positions[99]={'symbol':'XAUUSDm','owner':'MANUAL'}
    news=datetime(2026,10,9,19,10,tzinfo=WIB).timestamp();b.tick_time=news
    r=e.exit(99,now=news,reason='NEWS')
    assert not r['ok'] and 99 in b.positions and b.actions==0


def test_news_close_rejects_when_not_time_or_pair_off(tmp_path):
    e,b=prepare(tmp_path);t=e.enter(SIG,now=STAMP)['ticket']
    assert not e.exit(t,now=STAMP,reason='NEWS')['ok']
    cfg=DashboardDraft(tmp_path/'dashboard_draft.json');v=cfg.snapshot();v['pairs']['XAUUSDM']['enabled']=False;cfg.save(v)
    news=datetime(2026,10,9,19,10,tzinfo=WIB).timestamp();b.tick_time=news
    assert not e.exit(t,now=news,reason='NEWS')['ok'] and t in b.positions

@pytest.mark.parametrize('case', ['pair_off','power_off','lot','calendar','weekend','old_tick','live','disconnected','pending','position','bad_sl','bad_tp','excess_risk','side'])
def test_gate_fail_closed_before_fake_entry(tmp_path,case):
    e,b=prepare(tmp_path);sig=SIG
    if case in ('pair_off','power_off','lot'):
        s=DashboardDraft(tmp_path/'dashboard_draft.json');d=s.snapshot()
        if case=='pair_off':d['pairs']['XAUUSDM']['enabled']=False
        if case=='power_off':d['power']=False
        if case=='lot':d['pairs']['XAUUSDM']['lot']='0.015'
        s.save(d)
    if case in ('calendar','weekend'):
        s=ScheduleStore(tmp_path/'s4_schedule.json');d=s.snapshot()['data']
        if case=='weekend':d['weekend']=[]
        s.save(d,1,news_confirmed=(case!='calendar'))
    if case=='old_tick':b.tick_time=STAMP-16
    if case=='live':b.mode='LIVE'
    if case=='disconnected':b.connected=False
    if case=='pending':b.pending.append('XAUUSDm')
    if case=='position':b.positions[7]={'symbol':'XAUUSDm','owner':'MANUAL'}
    if case=='bad_sl':sig=PaperSignal('x','XAUUSDm','BUY','2001','2010')
    if case=='bad_tp':sig=PaperSignal('x','XAUUSDm','BUY','1995','1999')
    if case=='excess_risk':sig=PaperSignal('x','XAUUSDm','BUY','1900','2010')
    if case=='side':sig=PaperSignal('x','XAUUSDm','WRONG','1995','2010')
    r=e.enter(sig,now=STAMP)
    assert not r['ok'] and b.actions==0 and r['real_order_sent'] is False


def test_sell_fake_and_stop_validation(tmp_path):
    e,b=prepare(tmp_path);sig=PaperSignal('sell','XAUUSDm','SELL','2005','1990')
    r=e.enter(sig,now=STAMP);assert r['ok'] and b.positions[r['ticket']]['side']=='SELL'
    assert e.exit(r['ticket'],now=STAMP,reason='SIGNAL')['ok']


def test_timeout_after_open_blocks_retry_after_engine_restart(tmp_path):
    e,b=prepare(tmp_path);b.behavior='timeout_after_open'
    r=e.enter(SIG,now=STAMP);assert not r['ok'] and len(b.positions)==1
    b.behavior='done';e=restart(tmp_path,b)
    r=e.enter(PaperSignal('new','XAUUSDm','BUY','1995','2010'),now=STAMP)
    assert not r['ok'] and b.actions==1


def test_timeout_after_close_blocks_entry_after_restart(tmp_path):
    e,b=prepare(tmp_path);t=e.enter(SIG,now=STAMP)['ticket'];b.behavior='timeout_after_close'
    r=e.exit(t,now=STAMP,reason='SIGNAL');assert not r['ok'] and not b.positions
    b.behavior='done';e=restart(tmp_path,b)
    r=e.enter(PaperSignal('new','XAUUSDm','BUY','1995','2010'),now=STAMP)
    assert not r['ok'] and r['reason']=='HASIL_FAKE_BELUM_DIREKONSILIASI' and b.actions==2


def test_journal_missing_corrupt_or_account_changed_blocks(tmp_path):
    e,b=prepare(tmp_path);(tmp_path/'paper.sqlite').unlink()
    assert not e.enter(SIG,now=STAMP)['ok'] and b.actions==0
    (tmp_path/'paper.sqlite').write_text('corrupt')
    assert not e.enter(SIG,now=STAMP)['ok'] and b.actions==0


def test_account_change_blocks(tmp_path):
    e,b=prepare(tmp_path);b.account=('FAKE-OTHER','999')
    assert not e.enter(SIG,now=STAMP)['ok'] and b.actions==0


def test_two_threads_do_not_duplicate_same_pair(tmp_path):
    e,b=prepare(tmp_path);out=[];barrier=threading.Barrier(2)
    def run(sig):barrier.wait();out.append(e.enter(sig,now=STAMP))
    a=threading.Thread(target=run,args=(SIG,));c=threading.Thread(target=run,args=(PaperSignal('two','XAUUSDm','BUY','1995','2010'),))
    a.start();c.start();a.join();c.join()
    assert sum(x['ok'] for x in out)==1 and b.actions==1 and len(b.positions)==1


def test_refuses_real_or_mock_mt5_transport(tmp_path):
    with pytest.raises(TypeError):PaperEngine(object(),tmp_path,tmp_path/'p.sqlite',max_risk='20',contract_size='100')
    class Sub(PaperBroker):pass
    with pytest.raises(TypeError):PaperEngine(Sub(now=STAMP),tmp_path,tmp_path/'p.sqlite',max_risk='20',contract_size='100')


def test_full_cycle_automatic_news_close_before_new_entry(tmp_path):
    e,b=prepare(tmp_path);r=e.cycle(now=STAMP,candidate=SIG)
    assert r['ok'] and r['entry']['ok'];ticket=r['entry']['ticket']
    news=datetime(2026,10,9,19,0,tzinfo=WIB).timestamp();b.tick_time=news
    r=e.cycle(now=news,candidate=PaperSignal('next','XAUUSDm','BUY','1995','2010'))
    assert r['ok'] and r['exits'][0]['reason']=='NEWS' and r['exits'][0]['ticket']==ticket
    assert r['entry'] is None and not b.positions and b.actions==2


def test_cycle_signal_exit_before_new_entry(tmp_path):
    e,b=prepare(tmp_path);ticket=e.cycle(now=STAMP,candidate=SIG)['entry']['ticket']
    r=e.cycle(now=STAMP,candidate=PaperSignal('new','XAUUSDm','BUY','1995','2010'),exit_tickets=[ticket])
    assert r['ok'] and r['exits'][0]['reason']=='SIGNAL' and r['entry'] is None and not b.positions


def test_cycle_news_close_does_not_depend_on_invalid_lot_or_power(tmp_path):
    e,b=prepare(tmp_path);ticket=e.enter(SIG,now=STAMP)['ticket']
    s=DashboardDraft(tmp_path/'dashboard_draft.json');d=s.snapshot();d['power']=False;d['pairs']['XAUUSDM']['lot']='';s.save(d)
    news=datetime(2026,10,9,19,10,tzinfo=WIB).timestamp();b.tick_time=news
    r=e.cycle(now=news)
    assert r['ok'] and r['exits'][0]['ticket']==ticket and not b.positions


def test_cycle_unknown_news_blocks_new_entry_and_does_not_close(tmp_path):
    e,b=prepare(tmp_path);ticket=e.enter(SIG,now=STAMP)['ticket']
    s=ScheduleStore(tmp_path/'s4_schedule.json');snap=s.snapshot();s.save(snap['data'],snap['revision'],news_confirmed=False)
    r=e.cycle(now=STAMP,candidate=PaperSignal('new','XAUUSDm','BUY','1995','2010'))
    assert not r['ok'] and r['reason']=='NEWS_FAKE_TIDAK_DIKETAHUI' and ticket in b.positions and b.actions==1


def test_cycle_exit_unknown_ticket_blocked_without_action(tmp_path):
    e,b=prepare(tmp_path);b.positions[99]={'symbol':'XAUUSDm','owner':'MANUAL'}
    r=e.cycle(now=STAMP,exit_tickets=[99]);assert not r['ok'] and 99 in b.positions and b.actions==0


def test_readonly_diagnostic_detects_manual_position_and_does_not_send(tmp_path):
    from types import SimpleNamespace as N
    from mt5_readiness_diagnostic import inspect
    from test_monitor import FakeMT5
    prepare(tmp_path);api=FakeMT5()
    api.terminal_info=lambda:N(connected=True,trade_allowed=True,tradeapi_disabled=False)
    api.acc.trade_allowed=True;api.acc.trade_expert=True
    api.ACCOUNT_TRADE_MODE_REAL=2;api.SYMBOL_TRADE_MODE_FULL=4
    api.orders_get=lambda:[]
    api.symbol_info=lambda _:N(volume_min=.01,volume_max=100,volume_step=.01,currency_base='XAU',currency_profit='USD',trade_mode=4,trade_tick_size=.01,point=.01,trade_stops_level=0,trade_freeze_level=0)
    api.symbol_info_tick=lambda _:N(bid=2000,ask=2000.2,time=STAMP)
    r=inspect(api,'XAUUSDm',str(tmp_path),now=STAMP)
    assert r['diagnostic_only'] and not r['order_allowed'] and not r['entry_engine_implemented']
    assert r['checks']['account_mode']=='DEMO' and r['checks']['filter_config_ready']
    assert not r['checks']['pair_free_of_positions'] and r['checks']['tick_fresh_and_valid']
    assert not r['checks']['snapshot_is_atomic'] and not api.orders
    assert '123' not in str(r)


def test_diagnostic_unknown_pending_and_failed_read_are_not_passed(tmp_path):
    from types import SimpleNamespace as N
    from mt5_readiness_diagnostic import inspect
    from test_monitor import FakeMT5
    prepare(tmp_path);api=FakeMT5();api.orders_get=lambda:None
    api.symbol_info=lambda _:None;api.symbol_info_tick=lambda _:None
    r=inspect(api,'XAUUSDm',str(tmp_path),now=STAMP)
    assert not r['checks']['pending_orders_available'] and not r['checks']['pair_free_of_pending_orders']
    assert not r['checks']['tick_fresh_and_valid'] and not r['order_allowed']
    api.account_info=lambda:None
    assert inspect(api,'XAUUSDm',str(tmp_path),now=STAMP)['reason']=='AKUN_ATAU_TERMINAL_TIDAK_TERSEDIA'


def test_diagnostic_detects_account_change(tmp_path):
    from types import SimpleNamespace as N
    from mt5_readiness_diagnostic import inspect
    from test_monitor import FakeMT5
    prepare(tmp_path);api=FakeMT5();api.orders_get=lambda:[]
    api.symbol_info=lambda _:None;api.symbol_info_tick=lambda _:None
    a=api.acc;counter=[0]
    def account():
        counter[0]+=1
        return a if counter[0]==1 else N(login=999,server=a.server,trade_mode=0)
    api.account_info=account
    r=inspect(api,'XAUUSDm',str(tmp_path),now=STAMP)
    assert not r['checks']['account_stable_during_read'] and not r['order_allowed']
