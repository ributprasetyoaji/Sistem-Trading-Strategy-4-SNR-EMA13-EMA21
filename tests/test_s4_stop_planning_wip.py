from decimal import Decimal
from pathlib import Path
import sys,pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import cc_s4_stop_planning as S


def gold(side='BUY',**changes):
    data=dict(currency='USD',side=side,lot='0.01',lot_min='0.01',lot_max='100',lot_step='0.01',
      tick_size='0.01',tick_value='1',bid='2000.00',ask='2000.20',point='0.01',stops_points=10,freeze_points=0,cost_estimate='0.07')
    data.update(changes);return data


def test_initial_stop_buy_sell_and_cost():
    b=S.initial_sl_plan(**gold());s=S.initial_sl_plan(**gold('SELL'))
    assert b['ok'] and b['sl']==Decimal('1985.27') and b['tp'] is None
    assert s['ok'] and s['sl']==Decimal('2014.93') and s['tp'] is None
    assert b['expected_loss']==Decimal('15') and s['expected_loss']==Decimal('15')
    assert not b['allow_live'] and not s['allow_live']


def test_index_contract_hypothesis_and_not_exceed_budget():
    d=gold('BUY',bid='20000',ask='20001',tick_size='0.1',tick_value='0.1',point='0.1',stops_points=1,cost_estimate='0')
    r=S.initial_sl_plan(**d)
    assert r['ok'] and r['sl']==Decimal('18501.0') and r['expected_loss']==Decimal('15')

@pytest.mark.parametrize('override',[{'lot':'0.001'}, {'lot':'0.025'}, {'tick_size':0}, {'tick_value':None},
 {'bid':'2001','ask':'2000'}, {'stops_points':100000}, {'cost_estimate':15}, {'currency':'EUR'}, {'lot':True}])
def test_invalid_inputs_fail_closed(override):
    r=S.initial_sl_plan(**gold(**override));assert not r['ok'] and not r['allow_live'] and r['sl'] is None


def test_buy_trailing_stages_and_never_worsen():
    d=gold(bid='2020',ask='2020.2')
    r=S.trailing_sl_plan(**d,entry='2000',existing_sl='1985',floating_profit=15)
    assert r['ok'] and r['modify'] and r['sl']==Decimal('2011.19') and r['target']==Decimal(200000)/18000
    r=S.trailing_sl_plan(**d,entry='2000',existing_sl='2015',floating_profit=15)
    assert r['ok'] and not r['modify'] and r['sl']==Decimal('2015')
    r=S.trailing_sl_plan(**d,entry='2000',existing_sl='1985',floating_profit=1)
    assert r['ok'] and not r['modify'] and r['target'] is None


def test_sell_trailing_and_price_broker_min_distance():
    d=gold('SELL',bid='1980',ask='1980.2')
    r=S.trailing_sl_plan(**d,entry='2000',existing_sl='2015',floating_profit=15)
    assert r['ok'] and r['modify'] and r['sl']==Decimal('1988.81')
    d=gold('SELL',bid='1989',ask='1989.2')
    assert not S.trailing_sl_plan(**d,entry='2000',existing_sl='2015',floating_profit=15)['ok']


def test_previous_trailing_target_preserved_when_profit_falls():
    d=gold(bid='2020',ask='2020.2')
    r=S.trailing_sl_plan(**d,entry='2000',existing_sl='1985',floating_profit=1,previous_target=15)
    assert r['ok'] and r['target']==Decimal(15) and r['sl']==Decimal('2015.07')


def test_freeze_level_requires_known_valid_and_blocks_too_close_modify():
    d=gold(bid='2020',ask='2020.2',freeze_points=900)
    assert not S.trailing_sl_plan(**d,entry='2000',existing_sl='1985',floating_profit=15)['ok']
    d['freeze_points']=0
    assert S.trailing_sl_plan(**d,entry='2000',existing_sl='1985',floating_profit=15)['modify']
    d['freeze_points']=None
    assert not S.initial_sl_plan(**d)['ok']
    assert not S.trailing_sl_plan(**d,entry='2000',existing_sl='1985',floating_profit=15)['ok']


def test_stop_inside_freeze_level_blocks_otherwise_valid_modify():
    d=gold(bid='2020',ask='2020.2',freeze_points=100)
    assert not S.trailing_sl_plan(**d,entry='2000',existing_sl='2019.5',floating_profit='23.34')['ok']
    d['freeze_points']=0
    assert S.trailing_sl_plan(**d,entry='2000',existing_sl='2019.5',floating_profit='23.34')['modify']
