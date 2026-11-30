"""Integration tests of Entry-2 with fake broker only.

Harness explicitly injects a simulation-only S4 P&L collector, simulated
midnight reference, and strategy provider. The RELEASED runtime does not have
this wiring. Results do not prove broker compatibility, ownership, complete
history, realistic quotes, safe account switching, SL modification, or fills.
"""
import sys,time
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from dataclasses import replace
from types import SimpleNamespace as N
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'python'),str(ROOT/'tests')]
from experimental.connected_runtime import ConnectedRuntime
from experimental.mt5_demo_engine import Candidate
from experimental.entry2_rules import evaluate
from experimental.entry2_stop_planner import initial_plan
from experimental.entry2_strategy_wip import Entry2Strategy
from experimental.entry2_daily_ledger import SimulationLedger,ExperimentalS4DailyGuard,WIB
from cc_s4_schedule import DashboardDraft,ScheduleStore
from test_connected_runtime import configured
from test_entry2_rules import frames,series


def prepare(tmp,monkeypatch,*,side='BUY',baseline=True,commission='0.5',swap='-0.5'):
    # Stay in the current hour but use its midpoint to avoid bar-boundary races.
    now=int(time.time()//3600*3600+1800)
    monkeypatch.setattr(time,'time',lambda:now)
    monitor,b,cfg=configured(tmp)
    b.TIMEFRAME_M1=1;b.TIMEFRAME_M5=5;b.TIMEFRAME_H1=60;b.tick.time=now
    data=frames(side,now)
    # Synthetic chart values are illustrations, not calibrated broker data.
    for candle in data['m1']:
        for i in range(1,5):candle[i]+=1900
    def rates(symbol,tf,pos,n):
        frame=data[{1:'m1',5:'m5',60:'h1'}[tf]]
        return [dict(time=x[0],open=x[1],high=x[2],low=x[3],close=x[4]) for x in frame]
    b.copy_rates_from_pos=rates
    def calc_profit(kind,symbol,volume,entry,stop):
        direction=1 if kind==b.ORDER_TYPE_BUY else -1
        return (Decimal(str(stop))-Decimal(str(entry)))*Decimal(str(volume))*100*direction
    b.order_calc_profit=calc_profit
    engine_limits=None
    runtime=ConnectedRuntime(monitor)
    engine=runtime._engine()
    engine.limits=replace(engine.limits,max_loss_per_order='15',estimated_round_trip_cost='1',max_daily_loss='45')
    # FAKE ONLY: all S4 realized/floating values and completeness are injected
    # by tests, not obtained or authenticated from broker history.
    ledger=SimulationLedger(tmp/'fake_s4_ledger.sqlite',server='FAKE',login='123',currency='USD',magic=8455001)
    midnight=datetime.fromtimestamp(now,WIB).replace(hour=0,minute=0,second=0,microsecond=0).timestamp()
    if baseline:ledger.set_midnight_reference(timestamp=midnight,realized=0,floating=0,complete=True,verified_midnight=True)
    pnl={'realized':'0','floating':'0','complete':True}
    def fake_collector(*,account,journal_identity,now):
        return {'identity':('FAKE','123','USD','8455001'),'timestamp':now,'realized':pnl['realized'],'floating':pnl['floating'],'complete':pnl['complete']}
    engine.s4_daily_guard=ExperimentalS4DailyGuard(ledger,fake_collector)
    runtime._engine=lambda:engine
    # Real WIP signal provider, but still explicitly injected only in this fake
    # test: released runtime does not construct or attach it.
    provider=Entry2Strategy(b,fee_estimator=lambda *args:{'commission':commission,'swap_pnl':swap},max_tick_age_seconds=15)
    runtime.strategy=provider
    calls=provider.decisions
    return runtime,b,data,pnl,calls,ledger,now

@pytest.mark.parametrize('side',['BUY','SELL'])
def test_signal_to_order_auto_fake_with_net_stop_and_no_telegram(tmp_path,monkeypatch,side):
    runtime,b,data,pnl,calls,ledger,now=prepare(tmp_path,monkeypatch,side=side)
    assert DashboardDraft(tmp_path/'dashboard_draft.json').snapshot()['telegram']=={'token':'','chat_id':''}
    result=runtime.run_once()
    assert result['state']=='SIKLUS_DEMO_SELESAI' and b.send_count==1 and len(b.positions)==1
    p=b.positions[0];assert p.type==(0 if side=='BUY' else 1) and p.tp==0 and p.volume==.01
    gross=-b.order_calc_profit(p.type,p.symbol,p.volume,p.price_open,p.sl)
    assert gross+Decimal('0.5')-Decimal('-0.5')<=15
    assert calls and calls[-1]['signal']==side
    assert runtime.run_once()['state']=='PAIR_SUDAH_MEMILIKI_POSISI' and b.send_count==1

@pytest.mark.parametrize('side',['BUY','SELL'])
def test_m5_cross_blocks_synthetic_entry(tmp_path,monkeypatch,side):
    runtime,b,data,pnl,calls,ledger,now=prepare(tmp_path,monkeypatch,side=side)
    data['m5']=series(now,300,240,start=100,step=0)
    last=data['m5'][-1];last[4]=99 if side=='SELL' else 101;last[2]=max(last[1],last[4])+.01;last[3]=min(last[1],last[4])-.01
    runtime.run_once();assert calls[-1]['reason']=='M5_EMA120_BLOKIR' and b.send_count==0

def test_missing_midnight_and_incomplete_s4_data_block_fake_entry(tmp_path,monkeypatch):
    runtime,b,data,pnl,calls,ledger,now=prepare(tmp_path,monkeypatch,baseline=False)
    assert runtime.run_once()['state']=='REFERENSI_00_WIB_BELUM_TERSEDIA' and b.send_count==0

def test_daily_loss_latches_across_fake_recovery(tmp_path,monkeypatch):
    runtime,b,data,pnl,calls,ledger,now=prepare(tmp_path,monkeypatch)
    pnl['realized']='-45'
    assert runtime.run_once()['state']=='BATAS_RUGI_S4_TERCAPAI' and b.send_count==0
    pnl['realized']='0'
    assert runtime.run_once()['state']=='BATAS_RUGI_S4_TERCAPAI' and b.send_count==0

def test_account_equity_loss_alone_does_not_count_as_s4_loss_in_fake(tmp_path,monkeypatch):
    runtime,b,data,pnl,calls,ledger,now=prepare(tmp_path,monkeypatch)
    b.account.equity=1
    assert runtime.run_once()['state']=='SIKLUS_DEMO_SELESAI' and b.send_count==1

def test_missing_cost_estimate_prevents_fake_order(tmp_path,monkeypatch):
    runtime,b,data,pnl,calls,ledger,now=prepare(tmp_path,monkeypatch,commission=None)
    assert runtime.run_once()['state']=='SIKLUS_DEMO_SELESAI' and b.send_count==0 and calls[-1]['signal']=='BUY'

@pytest.mark.parametrize('case',['pair_off','lot_wrong','weekend_missing','news_unknown','live'])
def test_controls_reject_fake_entry(tmp_path,monkeypatch,case):
    runtime,b,data,pnl,calls,ledger,now=prepare(tmp_path,monkeypatch)
    if case in ('pair_off','lot_wrong'):
        store=DashboardDraft(tmp_path/'dashboard_draft.json');d=store.snapshot()
        if case=='pair_off':d['pairs']['XAUUSDM']['enabled']=False
        else:d['pairs']['XAUUSDM']['lot']='0.015'
        store.save(d)
    if case in ('weekend_missing','news_unknown'):
        store=ScheduleStore(tmp_path/'s4_schedule.json');snap=store.snapshot();d=snap['data']
        if case=='weekend_missing':d['weekend']=[]
        store.save(d,snap['revision'],news_confirmed=case!='news_unknown')
    if case=='live':b.account.trade_mode=2
    result=runtime.run_once()
    assert b.send_count==0, result


def test_incomplete_s4_history_blocks_entry(tmp_path,monkeypatch):
    runtime,b,data,pnl,calls,ledger,now=prepare(tmp_path,monkeypatch)
    pnl['complete']=False
    assert runtime.run_once()['state']=='DATA_PNL_S4_TIDAK_LENGKAP' and b.send_count==0


def test_injected_news_filter_blocks_and_then_closes_fake_owned_position(tmp_path,monkeypatch):
    from datetime import timedelta
    runtime,b,data,pnl,calls,ledger,now=prepare(tmp_path,monkeypatch)
    assert runtime.run_once()['state']=='SIKLUS_DEMO_SELESAI' and len(b.positions)==1
    store=ScheduleStore(tmp_path/'s4_schedule.json');snap=store.snapshot();d=snap['data']
    event=datetime.fromtimestamp(now,WIB)+timedelta(minutes=20)
    d['news']['events']=[{'date':event.strftime('%Y-%m-%d'),'time':event.strftime('%H:%M'),'currency':'USD','title':'FAKE'}]
    store.save(d,snap['revision'],news_confirmed=True)
    r=runtime.run_once()
    assert r['state']=='EXIT_SELESAI_TANPA_ENTRY' and b.send_count==2 and not b.positions
    assert runtime.run_once()['state']=='SIKLUS_DEMO_SELESAI' and b.send_count==2
    assert runtime.monitor.status()['scanner'][0]['controls']['reason']=='NEWS_BLOKIR'


def test_partial_fill_stays_uncertain_and_cannot_retry_fake(tmp_path,monkeypatch):
    runtime,b,data,pnl,calls,ledger,now=prepare(tmp_path,monkeypatch)
    b.behavior='partial'
    first=runtime.run_once()
    assert first['state']=='DEAL_TIDAK_TERVERIFIKASI' and b.send_count==1
    b.behavior='done'
    second=runtime.run_once()
    assert second['state']!='SIKLUS_DEMO_SELESAI' and b.send_count==1


def test_existing_engine_does_not_yet_move_sl_for_entry2_profit(tmp_path,monkeypatch):
    # Negative acceptance test: the delivered runtime lacks trailing support.
    runtime,b,data,pnl,calls,ledger,now=prepare(tmp_path,monkeypatch)
    assert runtime.run_once()['state']=='SIKLUS_DEMO_SELESAI'
    old=b.positions[0].sl
    original=b.positions_get
    def fake_profit_snapshot(**kw):
        rows=original(**kw)
        for p in rows:p.profit=15.0
        return rows
    b.positions_get=fake_profit_snapshot
    assert runtime.run_once()['state']=='PAIR_SUDAH_MEMILIKI_POSISI'
    assert b.send_count==1 and b.positions[0].sl==old


def test_released_default_runtime_does_not_activate_entry2(tmp_path,monkeypatch):
    injected,b,data,pnl,calls,ledger,now=prepare(tmp_path,monkeypatch)
    # No injected provider or fake S4 ledger: this is the released constructor.
    released=ConnectedRuntime(injected.monitor)
    result=released.run_once()
    assert result['state']=='GUARD_PNL_S4_BELUM_TERSEDIA' and not result['strategy_attached']
    assert b.send_count==0


def test_provider_rejects_stale_tick_before_fake_order(tmp_path,monkeypatch):
    runtime,b,data,pnl,calls,ledger,now=prepare(tmp_path,monkeypatch)
    b.tick.time=now-30  # monitor accepts up to 120 seconds; provider requires 15
    r=runtime.run_once()
    assert r['state']=='SIKLUS_DEMO_SELESAI' and b.send_count==0
    assert calls[-1]['reason']=='RENCANA_ENTRY_BELUM_TERSEDIA'


def test_provider_does_not_send_when_account_switches_during_profit_calc(tmp_path,monkeypatch):
    runtime,b,data,pnl,calls,ledger,now=prepare(tmp_path,monkeypatch)
    original=b.order_calc_profit
    def switch(*args):
        val=original(*args);b.account.trade_mode=2;return val
    b.order_calc_profit=switch
    r=runtime.run_once()
    assert b.send_count==0 and calls[-1]['reason']=='RENCANA_ENTRY_BELUM_TERSEDIA'
    assert r['state']=='BUKAN_AKUN_DEMO'


@pytest.mark.parametrize('side',['BUY','SELL'])
def test_background_worker_automatically_enters_with_fake_broker(tmp_path,monkeypatch,side):
    # Unlike run_once tests, this exercises the polling worker itself.
    runtime,b,data,pnl,calls,ledger,now=prepare(tmp_path,monkeypatch,side=side)
    runtime.interval=.5
    runtime.start()
    try:
        deadline=time.monotonic()+3
        while time.monotonic()<deadline and b.send_count==0:time.sleep(.01)
        assert b.send_count==1 and len(b.positions)==1
        assert b.positions[0].type==(b.ORDER_TYPE_BUY if side=='BUY' else b.ORDER_TYPE_SELL)
    finally:
        assert runtime.stop()
        runtime.monitor.close()
