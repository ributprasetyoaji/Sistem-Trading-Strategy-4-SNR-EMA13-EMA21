"""Risk policy v2 tests with fakes only: no authorization or broker proof."""
import json,time
from decimal import Decimal
from types import SimpleNamespace as N
from dataclasses import replace
import pytest
from test_connected_runtime import configured
from experimental.connected_runtime import ConnectedRuntime
from experimental.mt5_demo_engine import Candidate


def runtime_v2(tmp):
    monitor,b,_=configured(tmp)
    config={'version':2,'enabled':True,'server':'FAKE','login':'123','magic':8455001}
    (tmp/'s4_demo_runtime.json').write_text(json.dumps(config))
    return ConnectedRuntime(monitor),b

@pytest.mark.parametrize('currency,loss,daily', [('USD','15','45'),('IDR','270000','810000')])
def test_v2_limits_are_applied_but_do_not_enable_guard(tmp_path,currency,loss,daily):
    r,b=runtime_v2(tmp_path);b.account.currency=currency;e=r._engine();l=e.limits
    assert (l.max_loss_per_order,l.max_daily_loss)==(loss,daily)
    assert l.max_spread_points is None and l.commission_usd_per_lot=='7'
    assert (l.max_open_positions,l.max_tick_age_seconds,l.deviation_points)==(2,5,20)
    assert l.position_limit_s4_only and e.s4_daily_guard is None
    result=e.enter(Candidate('test','XAUUSDm','BUY','1995','0'))
    assert result['reason']=='GUARD_PNL_S4_BELUM_TERSEDIA' and b.send_count==0

@pytest.mark.parametrize('change,expected', [('live','BUKAN_AKUN_DEMO'),('wrong_account','IDENTITAS_AKUN_BERUBAH'),('currency','MATA_UANG_AKUN_TIDAK_DIDUKUNG')])
def test_v2_rejects_wrong_account(tmp_path,change,expected):
    r,b=runtime_v2(tmp_path)
    if change=='live':b.account.trade_mode=2
    if change=='wrong_account':b.account.login=456
    if change=='currency':b.account.currency='EUR'
    with pytest.raises(ValueError,match=expected):r._engine()
    assert b.send_count==0

def test_no_spread_limit_does_not_skip_tick_freshness_or_quote_validity(tmp_path):
    r,b=runtime_v2(tmp_path);e=r._engine();b.tick.ask=2010
    e._tick('XAUUSDm')
    b.tick.time=int(time.time())-6
    with pytest.raises(ValueError,match='TICK_TIDAK_MUTAKHIR'):e._tick('XAUUSDm')
    b.tick.time=int(time.time());b.tick.ask=1999
    with pytest.raises(ValueError,match='TICK_TIDAK_MUTAKHIR'):e._tick('XAUUSDm')

@pytest.mark.parametrize('currency,gross,expected', [('USD','14.94',False),('USD','14.93',True),('IDR','269000',False),('IDR','268740',True)])
def test_commission_scales_to_lot_and_account_currency(tmp_path,currency,gross,expected):
    r,b=runtime_v2(tmp_path);b.account.currency=currency;e=r._engine()
    # Only this test injects a fake permissive guard; production does not.
    e.s4_daily_guard=N(check=lambda **kw:{'allow_entry':True,'loss_latched':False})
    b.order_calc_profit=lambda *args:-Decimal(gross)
    result=e.enter(Candidate('test','XAUUSDm','BUY','1995','0'))
    assert result['ok'] is expected,(currency,gross,result)
    if not expected:assert result['reason']=='RISIKO_SL_MELEBIHI_BATAS' and b.send_count==0
    else:assert b.send_count==1 and b.last_request['deviation']==20

def pos(ticket,symbol,magic):
    return N(ticket=ticket,identifier=ticket,symbol=symbol,magic=magic,type=0,volume=.01,sl=1.,tp=0.,time=int(time.time()))

def test_max_two_s4_positions_and_manual_same_pair_still_blocks(tmp_path):
    r,b=runtime_v2(tmp_path);e=r._engine()
    b.positions=[pos(1,'EURUSD',8455001),pos(2,'GBPUSD',8455001)]
    assert e.enter(Candidate('test','XAUUSDm','BUY','1995','0'))['reason']=='BATAS_POSISI_TERCAPAI'
    b.positions=[pos(3,'XAUUSDm',0)]
    assert e.enter(Candidate('test','XAUUSDm','BUY','1995','0'))['reason']=='PAIR_SUDAH_MEMILIKI_POSISI'
    assert b.send_count==0

def test_manual_other_pairs_do_not_count_as_s4_positions(tmp_path):
    r,b=runtime_v2(tmp_path);e=r._engine()
    b.positions=[pos(1,'EURUSD',0),pos(2,'GBPUSD',0)]
    assert e.enter(Candidate('test','XAUUSDm','BUY','1995','0'))['reason']=='GUARD_PNL_S4_BELUM_TERSEDIA'
    assert b.send_count==0

def test_v2_requires_existing_journal_and_never_creates_it(tmp_path):
    r,b=runtime_v2(tmp_path);r.journal_path.unlink()
    with pytest.raises(ValueError,match='JOURNAL_HILANG_ATAU_RUSAK'):r._engine()
    assert not r.journal_path.exists() and b.send_count==0
