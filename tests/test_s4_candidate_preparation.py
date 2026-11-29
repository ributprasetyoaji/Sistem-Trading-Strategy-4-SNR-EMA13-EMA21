"""Data sintetis; modul baru BELUM terhubung ke engine/broker."""
import copy, math, os, sys
from decimal import Decimal
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import pytest
import cc_s4_candidate as S
import cc_s4_money as M
import cc_strategy3 as live

F=1_800_000_000//3600*3600
NOW=F+600

def rates(sec, base, slope, n=160):
    end=NOW//sec*sec
    t=[end-(n-i)*sec for i in range(n)]
    mid=[base+i*slope for i in range(n)]
    return {'time':t,'open':mid[:],'high':[x+.1 for x in mid],
            'low':[x-.1 for x in mid],'close':mid[:]}

def samples(side):
    sign=-1 if side=='SELL' else 1
    h=rates(3600,100,sign*.1)
    h['open'][-1]=100+sign*15.8
    h['close'][-1]=100+sign*15.5
    h['high'][-1]=100-15.3 if sign<0 else 100+16.1
    h['low'][-1]=100-16.1 if sign<0 else 100+15.3
    m5=rates(300,100,sign*.1)
    m1=rates(60,100,0)
    if side=='SELL':
        m1['open'][-1]=100.6; m1['high'][-1]=102; m1['low'][-1]=99.8; m1['close'][-1]=100.3
    else:
        m1['open'][-1]=99.4; m1['low'][-1]=98; m1['high'][-1]=100.2; m1['close'][-1]=99.7
    return h,m5,m1

@pytest.mark.parametrize('side',['SELL','BUY'])
def test_h1_m5_m1_kandidat_tertutup(side):
    h,m5,m1=samples(side)
    r=S.evaluate_candidate(h,m5,m1,NOW)
    assert r['signal']==side, r
    assert r['reason']=='KANDIDAT_SAJA_BELUM_BOLEH_ORDER'
    assert r['h1_open']==F-3600 and r['m1_open']==NOW-60
    # Mesin produksi tetap sepenuhnya fail-closed.
    assert live.evaluate('X',{}, {},None)['exec'] is None

@pytest.mark.parametrize('side',['SELL','BUY'])
def test_warna_m1_atau_sisi_m5_salah_skip(side):
    h,m5,m1=samples(side)
    m1['close'][-1]=m1['open'][-1]
    assert S.evaluate_candidate(h,m5,m1,NOW)['signal'] is None
    h,m5,m1=samples(side)
    m5=rates(300,100,.1 if side=='SELL' else -.1)
    assert S.evaluate_candidate(h,m5,m1,NOW)['reason']=='FILTER_M5_TIDAK_VALID'

@pytest.mark.parametrize('side',['SELL','BUY'])
def test_h1_harus_warna_sesuai_dan_tidak_menembus_ema21(side):
    h,m5,m1=samples(side)
    h['close'][-1]=h['open'][-1]
    assert S.evaluate_candidate(h,m5,m1,NOW)['reason']=='SETUP_H1_TIDAK_VALID'
    h,m5,m1=samples(side)
    if side=='SELL':h['high'][-1]=90;h['close'][-1]=89
    else:h['low'][-1]=110;h['close'][-1]=111
    assert S.evaluate_candidate(h,m5,m1,NOW)['signal'] is None

def test_gunakan_data_closed_saja_dan_tolak_stale():
    h,m5,m1=samples('SELL')
    r=S.evaluate_candidate(h,m5,m1,NOW)
    for seq,sec in ((h,3600),(m5,300),(m1,60)):
        for key in ('time','open','high','low','close'):
            seq[key].append((NOW//sec*sec) if key=='time' else seq[key][-1])
    assert S.evaluate_candidate(h,m5,m1,NOW)['signal']==r['signal']
    for key in ('time','open','high','low','close'):
        m1[key]=m1[key][:-2]
    assert S.evaluate_candidate(h,m5,m1,NOW)['signal'] is None

def test_kurang_data_atau_ohlc_rusak_tidak_sinyal():
    h,m5,m1=samples('SELL')
    for key in h:h[key]=h[key][-30:]
    assert S.evaluate_candidate(h,m5,m1,NOW)['signal'] is None
    h,m5,m1=samples('SELL');m5['close'][-1]=float('nan')
    assert S.evaluate_candidate(h,m5,m1,NOW)['signal'] is None
    h,m5,m1=samples('SELL');m1['high'][-1]=90
    assert S.evaluate_candidate(h,m5,m1,NOW)['signal'] is None

def test_h1_baru_tidak_boleh_pakai_m1_sebelum_setup():
    h,m5,m1=samples('SELL')
    boundary=F
    # Pada detik H1 berganti, candle M1 terakhir masih sebelum setup.
    for seq,sec in ((h,3600),(m5,300),(m1,60)):
        keep=[i for i,t in enumerate(seq['time']) if t+sec<=boundary]
        for k in seq:seq[k]=[seq[k][i] for i in keep]
    assert S.evaluate_candidate(h,m5,m1,boundary)['reason']=='M1_DI_LUAR_JENDELA_H1'

def test_nominal_sl_dan_konversi():
    assert M.initial_stop_budget('IDR')==Decimal('270000')
    assert M.initial_stop_budget('USD')==Decimal('15')
    with pytest.raises(ValueError):M.initial_stop_budget('EUR')

@pytest.mark.parametrize('profit,target',[(0,None),(149999,None),(150000,50000),(269999,50000),
 (270000,200000),(344999,200000),(345000,275000),(420000,350000)])
def test_tangga_trailing_idr(profit,target):
    assert M.trailing_target(profit,'IDR') == (None if target is None else Decimal(target))

def test_trailing_tidak_turun_dan_usd():
    assert M.trailing_target(100000,'IDR',275000)==Decimal(275000)
    assert M.trailing_target(15,'USD')==Decimal(200000)/Decimal(18000)
    with pytest.raises(ValueError):M.trailing_target(float('nan'),'USD')

def test_daily_loss_dari_equity_awal_bukan_peak():
    assert not M.daily_loss_hit(5_000_000,5_200_000,'IDR')
    assert not M.daily_loss_hit(5_000_000,4_490_001,'IDR')
    assert M.daily_loss_hit(5_000_000,4_490_000,'IDR')
    assert M.daily_loss_hit(100, Decimal(100)-Decimal(510000)/Decimal(18000),'USD')


@pytest.mark.parametrize('side',['SELL','BUY'])
def test_h1_open_harus_di_sisi_benar_ema8(side):
    h,m5,m1=samples(side)
    if side=='SELL':h['open'][-1]=h['high'][-1]
    else:h['open'][-1]=h['low'][-1]
    assert S.evaluate_candidate(h,m5,m1,NOW)['signal'] is None

@pytest.mark.parametrize('side',['SELL','BUY'])
def test_m5_jika_cross_ema120_terakhir_ditolak(side):
    h,m5,m1=samples(side)
    mid=m5['close'][-1]+(80 if side=='SELL' else -80)
    m5['open'][-1]=m5['close'][-1]=mid
    m5['high'][-1]=mid+.1;m5['low'][-1]=mid-.1
    assert S.evaluate_candidate(h,m5,m1,NOW)['reason']=='FILTER_M5_TIDAK_VALID'

def test_duplikasi_waktu_dan_data_terbalik_ditolak():
    h,m5,m1=samples('SELL')
    m1['time'][-1]=m1['time'][-2]
    assert S.evaluate_candidate(h,m5,m1,NOW)['signal'] is None
