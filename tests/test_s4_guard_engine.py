"""S4 daily guard wiring with explicitly fake snapshots, never a real broker."""
import sys,time
from pathlib import Path
from dataclasses import replace
from datetime import datetime,timedelta
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'python'),str(ROOT/'experimental'),str(ROOT/'tests')]
from mt5_demo_engine import DemoEngine,Candidate
from cc_s4_schedule import ScheduleStore,WIB
from test_generic_mt5_demo_engine import setup,SIG


def test_default_engine_never_falls_back_to_account_equity(tmp_path):
    fake,b=setup(tmp_path)
    engine=DemoEngine(b,data_dir=tmp_path,journal=fake.journal,limits=fake.limits,enabled=True)
    r=engine.enter(SIG)
    assert r['reason']=='GUARD_PNL_S4_BELUM_TERSEDIA' and not r['attempted'] and b.send_count==0
    assert not engine.cycle()['ok'] and engine.cycle()['reason']=='GUARD_PNL_S4_BELUM_TERSEDIA'


def test_existing_equity_table_cannot_enable_s4_entry(tmp_path):
    fake,b=setup(tmp_path)
    con=fake.journal._connect();con.execute('INSERT INTO daily_reference VALUES(?,?,0)',(datetime.now(WIB).strftime('%Y-%m-%d'),'1000'));con.commit();con.close()
    engine=DemoEngine(b,data_dir=tmp_path,journal=fake.journal,limits=fake.limits,enabled=True)
    assert engine.enter(SIG)['reason']=='GUARD_PNL_S4_BELUM_TERSEDIA' and b.send_count==0


def test_fake_s4_loss_triggers_despite_unchanged_account_equity(tmp_path):
    engine,b=setup(tmp_path);b.s4_realized='-45'
    assert b.account.equity==1000
    assert engine.enter(SIG)['reason']=='BATAS_RUGI_S4_TERCAPAI' and b.send_count==0
    b.s4_realized='0'
    assert engine.enter(SIG)['reason']=='BATAS_RUGI_S4_TERCAPAI' and b.send_count==0


def test_fake_manual_equity_loss_does_not_trigger_s4_guard(tmp_path):
    engine,b=setup(tmp_path);b.account.equity=100
    assert engine.enter(SIG)['ok'] and b.send_count==1


def test_fixed_810k_limit_cannot_be_relaxed_via_configuration(tmp_path):
    engine,b=setup(tmp_path);engine.limits=replace(engine.limits,max_daily_loss='46')
    assert engine.enter(SIG)['reason']=='BATAS_HARIAN_S4_TIDAK_SESUAI' and b.send_count==0


def test_identity_incomplete_and_stale_source_block_entry(tmp_path):
    engine,b=setup(tmp_path);guard=engine.s4_daily_guard;original=guard.collector
    def altered(**kw):
        data=original(**kw);data['identity']=('FAKE','999','USD','8455001');return data
    guard.collector=altered
    assert engine.enter(SIG)['reason']=='IDENTITAS_GUARD_S4_TIDAK_COCOK' and b.send_count==0
    def stale(**kw):
        data=original(**kw);data['timestamp']-=6;return data
    guard.collector=stale
    assert engine.enter(SIG)['reason']=='DATA_PNL_S4_TIDAK_MUTAKHIR' and b.send_count==0
    guard.collector=original;b.s4_complete=False
    assert engine.enter(SIG)['reason']=='DATA_PNL_S4_TIDAK_LENGKAP' and b.send_count==0


def test_missing_s4_guard_does_not_block_verified_fake_news_close(tmp_path):
    fake,b=setup(tmp_path);assert fake.enter(SIG)['ok']
    s=ScheduleStore(tmp_path/'s4_schedule.json');snap=s.snapshot();data=snap['data'];event=datetime.now(WIB)+timedelta(minutes=29)
    data['news']['events']=[{'date':event.strftime('%Y-%m-%d'),'time':event.strftime('%H:%M'),'currency':'USD','title':'FAKE'}]
    s.save(data,snap['revision'],news_confirmed=True)
    engine=DemoEngine(b,data_dir=tmp_path,journal=fake.journal,limits=fake.limits,enabled=True)
    r=engine.cycle();assert r['ok'] and len(r['exits'])==1 and not b.positions and b.send_count==2
    assert engine.enter(Candidate('next','XAUUSDm','BUY','1995','0'))['reason'] in ('NEWS_BLOKIR','GUARD_PNL_S4_BELUM_TERSEDIA')
    assert b.send_count==2
