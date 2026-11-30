"""Synthetic candles, signals and monetary targets; no MT5 orders."""
import copy, math, sys
from decimal import Decimal
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'experimental'))
import entry2_rules as R

NOW=1800000000//3600*3600+1800

def series(now,seconds,n,start=2000.,step=-.1):
    last_open=int(now//seconds)*seconds-seconds
    return [[last_open-(n-1-i)*seconds,start+i*step,start+i*step+.05,start+i*step-.05,start+i*step] for i in range(n)]

def frames(side='SELL',now=NOW):
    direction=-1 if side=='SELL' else 1
    h1=series(now,3600,240,step=.1*direction)
    prev=h1[-2][4];last_close=prev+direction*.02
    open_=last_close+direction*.05
    h1[-1][1]=open_;h1[-1][4]=last_close
    e8=R.ema_series([b[4] for b in h1],8)[-1]
    if side=='SELL':h1[-1][2]=max(open_,last_close,e8+.01);h1[-1][3]=min(open_,last_close)-.01
    else:h1[-1][2]=max(open_,last_close)+.01;h1[-1][3]=min(open_,last_close,e8-.01)
    m5=series(now,300,240,step=.1*direction)
    m1=series(now,60,30,start=100,step=0)
    if side=='SELL':m1[-1][1:]=[100.2,100.3,99.8,99.9]
    else:m1[-1][1:]=[99.8,100.2,99.7,100.1]
    return {'symbol':'XAUUSDm','h1':h1,'m5':m5,'m1':m1,'now':now}

@pytest.mark.parametrize('side',['BUY','SELL'])
def test_valid_multitimeframe_signal_is_not_order_authorization(side):
    d=frames(side);r=R.evaluate(**d)
    assert r['signal']==side and r['reason']=='SINYAL_TERPENUHI_BUKAN_IZIN_ORDER'
    assert r['h1_time']==d['h1'][-1][0] and r['m1_time']==d['m1'][-1][0]
    assert r['order_allowed'] is False and r['signal_id'].startswith('ENTRY2:XAUUSDM:')

@pytest.mark.parametrize('side',['BUY','SELL'])
def test_unclosed_candles_do_not_change_signal(side):
    d=frames(side);expected=R.evaluate(**d)
    for key,seconds in [('h1',3600),('m5',300),('m1',60)]:
        last=d[key][-1];d[key].append([last[0]+seconds,100,110,90,99])
    assert R.evaluate(**d)==expected

@pytest.mark.parametrize('side',['BUY','SELL'])
def test_h1_requires_approved_candle_colour_and_wick(side):
    d=frames(side);d['h1'][-1][1]=d['h1'][-1][4]
    assert R.evaluate(**d)['reason']=='SETUP_H1_TIDAK_VALID'
    d=frames(side)
    if side=='SELL':d['h1'][-1][2]=max(d['h1'][-1][1],d['h1'][-1][4])
    else:d['h1'][-1][3]=min(d['h1'][-1][1],d['h1'][-1][4])
    assert R.evaluate(**d)['reason']=='SETUP_H1_TIDAK_VALID'

@pytest.mark.parametrize('side',['BUY','SELL'])
def test_m5_wrong_side_or_current_cross_blocks(side):
    d=frames(side);d['m5']=series(d['now'],300,240,step=.1*(1 if side=='SELL' else -1))
    assert R.evaluate(**d)['reason']=='M5_EMA120_BLOKIR'
    d=frames(side);d['m5']=series(d['now'],300,240,start=100,step=0)
    last=d['m5'][-1];last[4]=99 if side=='SELL' else 101;last[2]=max(last[1],last[4])+.01;last[3]=min(last[1],last[4])-.01
    assert R.evaluate(**d)['reason']=='M5_EMA120_BLOKIR'

@pytest.mark.parametrize('side',['BUY','SELL'])
def test_m1_wrong_color_or_no_rejection_blocks(side):
    d=frames(side);d['m1'][-1][1]=d['m1'][-1][4]
    assert R.evaluate(**d)['reason']=='M1_BOLLINGER_BELUM_ADA_PENOLAKAN'
    d=frames(side)
    # Zero-range last candle cannot touch the correct outer band.
    close=d['m1'][-1][4];d['m1'][-1][1:]=[close,close,close,close]
    assert R.evaluate(**d)['reason']=='M1_BOLLINGER_BELUM_ADA_PENOLAKAN'

@pytest.mark.parametrize('key,seconds',[('h1',3600),('m5',300),('m1',60)])
def test_stale_or_missing_candles_fail_closed(key,seconds):
    d=frames();d[key]=d[key][:-1]
    r=R.evaluate(**d);assert not r['signal'] and r['reason']=='CANDLE_TIDAK_MUTAKHIR'
    d=frames();d[key][-2][0]=d[key][-1][0]-seconds*2
    assert R.evaluate(**d)['signal'] is None


def test_expired_setup_does_not_reuse_previous_h1():
    d=frames();assert R.evaluate(**d)['signal']=='SELL'
    d2=frames('SELL',NOW+3600);d2['h1'][-1][1]=d2['h1'][-1][4] # new H1 is not a setup
    assert R.evaluate(**d2)['reason']=='SETUP_H1_TIDAK_VALID'


def test_invalid_and_insufficient_data_fail_closed():
    d=frames();d['h1']=d['h1'][-100:];assert R.evaluate(**d)['reason']=='DATA_CANDLE_KURANG'
    d=frames();d['m1'][-1][2]=float('nan');assert R.evaluate(**d)['reason']=='HARGA_INVALID'
    d=frames();d['m1'][-1][2]=1;assert R.evaluate(**d)['reason']=='OHLC_INVALID'
    d=frames();d['m5'][-1][0]=d['m5'][-2][0];assert R.evaluate(**d)['reason']=='URUTAN_BAR_INVALID'


def test_bollinger_population_deviation_20():
    xs=list(range(1,21));out=R.bands(xs)
    mean=sum(xs)/20;std=(sum((v-mean)**2 for v in xs)/20)**.5
    assert out['middle']==mean and out['upper_2_1']==pytest.approx(mean+2.1*std)
    assert out['lower_3']==pytest.approx(mean-3*std)


def test_ema_sma_seed_and_recursive_formula():
    assert R.ema_series([1,2,3,4,5],3)==[None,None,2,3,4]

@pytest.mark.parametrize('profit,target',[('149999',None),('150000','50000'),('269999','50000'),('270000','200000'),('344999','200000'),('345000','275000'),('420000','350000')])
def test_idr_trailing_thresholds(profit,target):
    v=R.trailing_target(profit,'IDR');assert v==(None if target is None else Decimal(target))


def test_usd_rate_initial_sl_daily_and_trailing():
    assert R.stop_budget('USD')==Decimal(210000)/Decimal(18000) and R.stop_budget('IDR')==Decimal(210000)
    assert R.daily_limit('USD')==Decimal(45) and R.daily_limit('IDR')==Decimal(810000)
    assert R.trailing_target('15','USD')==Decimal(200000)/18000
    assert R.trailing_target(Decimal(345000)/18000,'USD')==Decimal(275000)/18000
    assert R.trailing_target('1','USD',previous='20')==Decimal(20)
    with pytest.raises(ValueError):R.trailing_target(10,'EUR')


def test_s4_daily_pnl_includes_change_in_floating_since_midnight():
    # Previous floating profit 200k, now flat after closing for 500k: today +300k.
    r=R.daily_s4_pnl(realized_today=500000,floating_now=0,floating_at_midnight=200000,currency='IDR',complete=True)
    assert r['pnl_idr']==Decimal(300000) and not r['loss_limit_hit']
    # Inclusive -810k threshold, regardless of any unrelated account activity.
    r=R.daily_s4_pnl(realized_today=-300000,floating_now=-410000,floating_at_midnight=100000,currency='IDR',complete=True)
    assert r['pnl_idr']==Decimal(-810000) and r['loss_limit_hit']
    with pytest.raises(ValueError):R.daily_s4_pnl(realized_today=0,floating_now=0,floating_at_midnight=0,currency='IDR',complete=False)


def test_m1_must_start_after_setup_h1_closes():
    d=frames(now=NOW//3600*3600)
    assert R.evaluate(**d)['reason']=='M1_MENUNGGU_SETUP_H1_TUTUP'
