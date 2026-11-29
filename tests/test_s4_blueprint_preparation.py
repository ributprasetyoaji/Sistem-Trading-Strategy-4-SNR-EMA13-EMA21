import math,sys
from pathlib import Path
from decimal import Decimal
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import cc_s4_blueprint as S
import cc_qtdashboard as Q


def bars(n=160):
    return {'time':list(range(1,n+1)), 'open':[100.0+i for i in range(n)],
            'high':[102.0+i for i in range(n)],'low':[99.0+i for i in range(n)],
            'close':[101.0+i for i in range(n)]}


def test_ema_hl2_candle_closed_matches_chart_and_excludes_current():
    b=bars();s=S.ema_hl2_snapshot(b,(8,21,120))
    for p in (8,21,120):
        hl2=[(h+l)/2 for h,l in zip(b['high'][:-1],b['low'][:-1])]
        chart=Q._ema_series(hl2,p)
        assert s[p]['current']==pytest.approx(chart[-1])
        assert s[p]['previous']==pytest.approx(chart[-2])
    # Memodifikasi candle berjalan tidak mempengaruhi hasil candle tertutup.
    b['high'][-1]+=100;b['close'][-1]+=10
    assert S.ema_hl2_snapshot(b,(8,21,120))==s


def test_ema_insufficient_or_invalid_fail_closed():
    with pytest.raises(ValueError):S.ema_hl2_snapshot(bars(122),(120,))
    b=bars();b['high'][2]=float('nan')
    with pytest.raises(ValueError):S.ema_hl2_snapshot(b,(8,21,120))
    b=bars();b['time'][10]=b['time'][9]
    with pytest.raises(ValueError):S.ema_hl2_snapshot(b,(8,))


def test_m5_closed_m1_open_and_doji():
    b=bars(4);assert S.candle_color(b,True)=='BUY' and S.candle_color(b,False)=='BUY'
    b['close'][-1]=b['open'][-1]-.5
    assert S.candle_color(b,False)=='SELL' and S.candle_color(b,True)=='BUY'
    b['close'][-1]=b['open'][-1];assert S.candle_color(b,False) is None


def test_wick_sweep_approved_definition_without_open_candle_lookahead():
    b={'time':[1,2,3], 'open':[10,10,10], 'high':[12,11,11],
       'low':[9,8,9], 'close':[11,10,10]}
    r=S.last_closed_m5_wick_sweep(b);assert r['buy'] and not r['sell'] and r['buy_level']==9
    b['low'][-1]=1;assert S.last_closed_m5_wick_sweep(b)==r
    b={'time':[1,2,3], 'open':[10,10,10], 'high':[12,13,11],
       'low':[9,9,9], 'close':[11,10,10]}
    assert S.last_closed_m5_wick_sweep(b)['sell']
    b['close'][-2]=12;assert not S.last_closed_m5_wick_sweep(b)['sell']


@pytest.mark.parametrize('realized, floating, expected',[(-300000,[-180000,1000],480000),
 (-300000,[-179999],479999),(100000,[-200000,200000],100000),(100000,[-50000],0),
 (0,[],0)])
def test_daily_formula_isolated(realized,floating,expected):
    assert S.daily_loss_idr(realized,floating)==Decimal(expected)
    assert S.daily_loss_reaches_limit(realized,floating)==(expected>=480000)


def test_daily_invalid_input_not_silently_treated_as_zero():
    with pytest.raises(ValueError):S.daily_loss_idr(None,[])
    with pytest.raises(ValueError):S.daily_loss_idr(0,[None])
    with pytest.raises(ValueError):S.daily_loss_idr(0,None)


@pytest.mark.parametrize('profit,target',[(119999,None),(120000,25000),(144999,25000),
 (145000,50000),(170000,75000),(195000,100000),(220000,125000),(245000,150000)])
def test_blueprint_trailing_target_only(profit,target):
    assert S.trailing_lock_idr(profit)==target


def _profit(side,lot,entry,sl):
    return (sl-entry if side=='BUY' else entry-sl)*lot*100

@pytest.mark.parametrize('side',['BUY','SELL'])
def test_stop_from_manual_lot_with_profit_broker_fake(side):
    out=S.manual_lot_stop_quote(side,.1,2000,2000.1,.01,.1,'USD',_profit)
    assert out['estimated_risk_idr'] <= Decimal('120000')
    assert out['estimated_risk_idr'] >= Decimal('118000')
    assert (out['sl'] < Decimal('2000') if side=='BUY' else out['sl'] > Decimal('2000.1'))
    next_sl=out['sl']+ (Decimal('-.01') if side=='BUY' else Decimal('.01'))
    assert Decimal(str(-_profit(side,.1,float(out['entry']),float(next_sl))))*Decimal(18000)>Decimal('120000')


def test_stop_fails_closed_when_broker_inputs_unavailable_or_risk_too_large():
    with pytest.raises(ValueError):S.manual_lot_stop_quote('BUY',1,2000,2000.1,.01,100,'USD',_profit)
    with pytest.raises(ValueError):S.manual_lot_stop_quote('BUY',1,2000,2000.1,.01,0,'EUR',_profit)
    with pytest.raises(ValueError):S.manual_lot_stop_quote('BUY',0,2000,2000.1,.01,0,'USD',_profit)
    with pytest.raises(ValueError):S.manual_lot_stop_quote('BUY',1,2000,2000.1,.01,0,'USD',lambda *_:None)


@pytest.mark.parametrize('down,expected',[(False,'BUY'),(True,'SELL')])
def test_blueprint_h1_m15_closed_trend_direction(down,expected):
    b=bars()
    if down:
        for k in ('open','high','low','close'):b[k]=[500-x for x in b[k]]
        b['high'],b['low']=b['low'],b['high']
    assert S.h1_closed_direction(b)==expected
    assert S.m15_closed_direction(b)==expected
    # Perubahan bar berjalan tidak merubah filter closed.
    b['close'][-1]=b['open'][-1]
    assert S.h1_closed_direction(b)==expected
    assert S.m15_closed_direction(b)==expected


def test_trend_flat_or_insufficient_not_signals():
    b=bars()
    for k in ('open','high','low','close'):b[k]=[100.0]*len(b[k])
    assert S.h1_closed_direction(b) is None and S.m15_closed_direction(b) is None
    with pytest.raises(ValueError):S.h1_closed_direction(bars(120))


def test_engine_minta_riwayat_h1_cukup_untuk_ema120():
    from types import SimpleNamespace
    import command_center as CC
    calls=[]
    class Broker:
        def copy_rates(self,sym,tf,n):calls.append((tf,n));return bars(max(n,130))
        def symbol_info(self,sym):return {'point':.01}
        def tick_delta(self,*args):return {}
    ns=SimpleNamespace(broker=Broker(),cfg={},s2_on=True,_s3_deep=lambda *_:None)
    data=CC.CommandCenter._fetch_data(ns,'XAUUSD','XAUUSD')
    assert ('H1',200) in calls and len(data['h1']['close'])>=123


def test_stop_idr_currency_and_stop_distance_constraint():
    def profit(side,lot,entry,sl):
        return (sl-entry if side=='BUY' else entry-sl)*lot*180000
    out=S.manual_lot_stop_quote('BUY',.1,2000,2000.1,.01,.1,'IDR',profit)
    assert out['estimated_risk_idr']<=Decimal('120000')
    assert out['sl']<=Decimal('1999.9')
    with pytest.raises(ValueError):S.manual_lot_stop_quote('SELL',1,2000,1999,.01,0,'IDR',profit)


def test_stop_tingkat_lot_harga_dan_tick_beragam_tanpa_melewati_target():
    for side in ('BUY','SELL'):
        for lot in (.01,.03,.1,.5):
            for tick in (.001,.01,.1):
                for spread in (.01,.05):
                    bid=2000.;ask=bid+spread
                    try:
                        out=S.manual_lot_stop_quote(side,lot,bid,ask,tick,0,'USD',_profit)
                    except ValueError as e:
                        # Jarak minimal bisa lebih besar daripada target pada lot besar.
                        assert 'minimum SL' in str(e);continue
                    assert out['estimated_risk_idr']<=Decimal('120000')
                    assert out['sl']>0
                    next_sl=out['sl']+(Decimal(str(-tick)) if side=='BUY' else Decimal(str(tick)))
                    if next_sl>0:
                        loss=Decimal(str(-_profit(side,lot,float(out['entry']),float(next_sl))))*Decimal('18000')
                        assert loss>Decimal('120000')
