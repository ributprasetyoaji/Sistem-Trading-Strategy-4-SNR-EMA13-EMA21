import sys
from pathlib import Path
from datetime import datetime
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import cc_s4_schedule_guard as G


def ts(s):return datetime.fromisoformat(s).timestamp()
def snapshot():
 return {'error':False,'news_confirmed':True,'revision':1,'data':{'news':{'start':'2026-06-01','end':'2026-06-30','events':[{'date':'2026-06-10','time':'13:30','currency':'USD','title':'FIKTIF'}]},'weekend':[{'symbol':'XAUUSDm','always_open':False,'close_day':4,'close_time':'22:00','open_day':0,'open_time':'05:00'}]}}


def test_schedule_requires_explicit_confirmation_and_exact_symbol():
 assert G.prepare_schedule(snapshot(),'XAUUSDm',['USD'],news_coverage_confirmed=False) is None
 assert G.prepare_schedule(snapshot(),'XAUUSDM',['USD'],news_coverage_confirmed=True) is None
 assert G.prepare_schedule(snapshot(),'XAUUSDm',[],news_coverage_confirmed=True) is None
 assert not G.inspect_guards(None,ts('2026-06-10T11:00:00+07:00'))['allow_entry']


def test_news_open_close_impact_and_coverage():
 p=G.prepare_schedule(snapshot(),'XAUUSDm',['USD'],news_coverage_confirmed=True)
 at=lambda v:G.inspect_guards(p,ts('2026-06-10T'+v+'+07:00'))
 assert at('12:29:59')['allow_entry']
 assert not at('12:30:00')['allow_entry'] and not at('12:30:00')['close_s4_affected']
 assert at('13:00:00')['close_s4_affected'] and not at('13:00:00')['allow_entry']
 assert not at('13:59:59')['allow_entry'] and at('14:00:00')['allow_entry']
 assert not G.inspect_guards(p,ts('2026-07-01T00:00:00+07:00'))['allow_entry']
 p=G.prepare_schedule(snapshot(),'XAUUSDm',['EUR'],news_coverage_confirmed=True)
 assert G.inspect_guards(p,ts('2026-06-10T13:00:00+07:00'))['allow_entry']


def test_weekend_blocks_two_hours_and_reopens():
 p=G.prepare_schedule(snapshot(),'XAUUSDm',['USD'],news_coverage_confirmed=True)
 at=lambda v:G.inspect_guards(p,ts(v))
 assert at('2026-06-12T19:59:59+07:00')['allow_entry']
 assert not at('2026-06-12T20:00:00+07:00')['allow_entry']
 assert not at('2026-06-15T04:59:59+07:00')['allow_entry']
 assert at('2026-06-15T05:00:00+07:00')['allow_entry']


def test_corrupt_data_empty_or_no_coverage_are_not_trusted():
 s=snapshot();s['error']=True
 assert G.prepare_schedule(s,'XAUUSDm',['USD'],news_coverage_confirmed=True) is None
 s=snapshot();s['data']['news']['start']=''
 assert G.prepare_schedule(s,'XAUUSDm',['USD'],news_coverage_confirmed=True) is None
 s=snapshot();s['data']['news']['events']=[]
 assert G.prepare_schedule(s,'XAUUSDm',['USD'],news_coverage_confirmed=False) is None


def test_known_news_close_even_if_coverage_window_incomplete():
 s=snapshot();s['data']['news']['events']=[{'date':'2026-06-01','time':'00:10','currency':'USD','title':'TES'}]
 p=G.prepare_schedule(s,'XAUUSDm',['USD'],news_coverage_confirmed=True)
 r=G.inspect_guards(p,ts('2026-05-31T23:40:00+07:00'))
 assert not r['allow_entry'] and r['close_s4_affected'] and not r['allow_live']


def test_news_close_intent_survives_reconnect_after_event_until_block_end():
 p=G.prepare_schedule(snapshot(),'XAUUSDm',['USD'],news_coverage_confirmed=True)
 at=lambda v:G.inspect_guards(p,ts('2026-06-10T'+v+'+07:00'))
 assert at('13:29:59')['close_s4_affected']
 assert at('13:30:00')['close_s4_affected']
 assert at('13:59:59')['close_s4_affected']
 assert not at('14:00:00')['close_s4_affected']


def test_reconnect_long_after_news_closes_only_positions_open_during_window():
 p=G.prepare_schedule(snapshot(),'XAUUSDm',['USD'],news_coverage_confirmed=True)
 now=ts('2026-06-10T16:00:00+07:00')
 assert G.inspect_guards(p,now,position_opened_at=ts('2026-06-10T12:00:00+07:00'))['close_s4_affected']
 assert not G.inspect_guards(p,now,position_opened_at=ts('2026-06-10T14:00:00+07:00'))['close_s4_affected']
 assert not G.inspect_guards(p,now,position_opened_at=True)['allow_entry']
