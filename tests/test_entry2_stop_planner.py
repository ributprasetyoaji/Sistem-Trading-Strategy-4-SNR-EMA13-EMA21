import sys
from pathlib import Path
from decimal import Decimal
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from experimental.entry2_stop_planner import initial_plan,trailing_plan

def fake_profit(side,symbol,volume,entry,stop):
    multiplier=1 if side=='BUY' else -1
    return (Decimal(str(stop))-Decimal(str(entry)))*Decimal(str(volume))*100*multiplier

def initial(side='BUY',**kw):
    args=dict(side=side,symbol='XAUUSD',currency='USD',volume='.1',bid='2000',ask='2000.2',tick_size='.01',point='.01',stops_points='10',estimated_commission='0',estimated_swap_pnl='0',calc_profit=fake_profit);args.update(kw)
    return initial_plan(**args)

def trail(side='BUY',**kw):
    args=dict(side=side,symbol='XAUUSD',currency='USD',volume='.1',bid='2002',ask='2002.2',entry='2000',existing_sl='1998',tick_size='.01',point='.01',stops_points='10',freeze_points='0',floating_profit='15',calc_profit=fake_profit)
    if side=='SELL':args.update(bid='1997.8',ask='1998',existing_sl='2002')
    args.update(kw);return trailing_plan(**args)

@pytest.mark.parametrize('side,sl',[('BUY',Decimal('1998.70')),('SELL',Decimal('2001.50'))])
def test_initial_stop_budget_with_spread(side,sl):
    r=initial(side);assert r['ok'] and r['sl']==sl and r['estimated_gross_loss']==Decimal('15') and r['estimated_net_loss']==Decimal('15') and r['budget']==Decimal('15') and not r['order_allowed']

def test_stop_level_and_unavailable_calculation_fail_closed():
    assert initial(stops_points='2000')['reason']=='STOP_MINIMUM_MELEBIHI_BUDGET'
    assert initial(calc_profit=lambda *args:None)['reason']=='KALKULASI_PROFIT_TIDAK_TERSEDIA'
    assert not initial(currency='EUR')['ok']

@pytest.mark.parametrize('side,sl',[('BUY',Decimal('2001.12')),('SELL',Decimal('1998.88'))])
def test_trailing_gross_270000_target_200000(side,sl):
    r=trail(side);assert r['ok'] and r['modify'] and r['sl']==sl
    assert r['estimated_gross_profit']>=Decimal(200000)/18000 and not r['order_allowed']

@pytest.mark.parametrize('side',[ 'BUY','SELL'])
def test_trailing_never_widens_and_waits_before_trigger(side):
    assert trail(side,floating_profit='8')['reason']=='BELUM_TRAILING'
    old='2001.30' if side=='BUY' else '1998.70'
    r=trail(side,existing_sl=old);assert r['ok'] and not r['modify'] and r['sl']==Decimal(old)

@pytest.mark.parametrize('side',['BUY','SELL'])
def test_trailing_blocks_when_target_unavailable_or_freeze_hit(side):
    kw={'bid':'2000.5','ask':'2000.7'} if side=='BUY' else {'bid':'1999.3','ask':'1999.5'}
    assert trail(side,**kw)['reason']=='TARGET_DI_LUAR_STOP_LEVEL'
    assert trail(side,freeze_points='500')['reason']=='SL_DI_DALAM_FREEZE'

def test_zero_cost_no_telegram_or_network_dependency():
    assert initial()['ok'] and trail()['ok']


@pytest.mark.parametrize('side,sl',[('BUY',Decimal('1998.85')),('SELL',Decimal('2001.35'))])
def test_initial_stop_includes_commission_and_negative_swap(side,sl):
    r=initial(side,estimated_commission='1',estimated_swap_pnl='-0.5')
    assert r['ok'] and r['sl']==sl and r['estimated_gross_loss']==Decimal('13.5')
    assert r['estimated_net_loss']==Decimal('15') and r['budget']==Decimal('15')

def test_initial_stop_requires_both_cost_estimates():
    assert not initial(estimated_commission=None)['ok']
    assert not initial(estimated_swap_pnl=None)['ok']
    assert initial(estimated_commission='16')['reason']=='STOP_MINIMUM_MELEBIHI_BUDGET'

def test_initial_stop_signed_swap_credit_affects_estimate():
    r=initial(estimated_commission='1',estimated_swap_pnl='0.5')
    assert r['ok'] and r['sl']==Decimal('1998.75') and r['estimated_net_loss']==Decimal('15')
