"""Filter sintetik; tidak berhubungan ke engine atau broker."""
from datetime import datetime,timezone,timedelta
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import cc_s4_guard_preparation as G
W=timezone(timedelta(hours=7))
def ts(y,m,d,h,mi=0,s=0):return datetime(y,m,d,h,mi,s,tzinfo=W).timestamp()

SCHED={'always_open':False,'close_day':4,'close_time':'22:00','open_day':0,'open_time':'05:00'}

def test_weekend_wib_boundary():
    # Jumat 20:00 sampai Senin 05:00, Waktu Indonesia Barat.
    assert G.weekend_check(ts(2026,9,25,19,59,59),SCHED)['allow_entry']
    assert not G.weekend_check(ts(2026,9,25,20,0),SCHED)['allow_entry']
    assert not G.weekend_check(ts(2026,9,28,4,59,59),SCHED)['allow_entry']
    assert G.weekend_check(ts(2026,9,28,5),SCHED)['allow_entry']

def test_weekend_unknown_fail_closed():
    now=ts(2026,9,25,21)
    assert not G.weekend_check(now,None)['allow_entry']
    assert not G.weekend_check(now,{'always_open':False})['allow_entry']
    assert G.weekend_check(now,{'always_open':True})['allow_entry']
    almost_full_week={'always_open':False,'close_day':4,'close_time':'22:00',
                      'open_day':4,'open_time':'21:00'}
    assert not G.weekend_check(now,almost_full_week)['allow_entry']

def test_news_block_close_dan_resume_batas():
    event=ts(2026,9,25,15)
    data=[{'time':event,'currency':'USD'}]
    def status(t):return G.news_check(t,event-7200,event+7200,data,['USD','EUR'])
    assert status(event-3601)['allow_entry']
    assert not status(event-3600)['allow_entry'] and not status(event-3600)['close_s4_affected']
    assert status(event-1800)['close_s4_affected']
    assert status(event)['close_s4_affected']
    assert not status(event+1)['close_s4_affected']
    assert not status(event+1799)['allow_entry']
    assert status(event+1800)['allow_entry']
    assert G.news_check(event-1800,event-7200,event+7200,data,['JPY'])['allow_entry']

def test_news_hilang_atau_tidak_lengkap_blokir_tanpa_close():
    now=ts(2026,9,25,15)
    for events,start,end,ccy in [(None,now-3600,now+3600,['USD']),
                                 ([],now,now+3600,['USD']),
                                 ([],now-3600,now+3500,['USD']),
                                 ([],now-3600,now+3600,[])]:
        out=G.news_check(now,start,end,events,ccy)
        assert not out['allow_entry'] and not out['close_s4_affected']
    assert G.news_check(now,now-3600,now+3600,[],['USD'])['allow_entry']

def test_single_layer_semua_posisi_dan_data_error():
    assert G.no_open_position('XAUUSDm',[])
    assert not G.no_open_position('XAUUSDm',[{'symbol':'xauusdm','magic':0}])
    assert G.no_open_position('XAUUSDm',[{'symbol':'BTCUSD','magic':123}])
    assert not G.no_open_position('XAUUSDm',None)
    assert not G.no_open_position('XAUUSDm',[{}])
