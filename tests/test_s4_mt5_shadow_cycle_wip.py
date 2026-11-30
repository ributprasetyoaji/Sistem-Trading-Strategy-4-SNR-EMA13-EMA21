import sys
from pathlib import Path
from datetime import datetime,timedelta,timezone
from types import SimpleNamespace as N
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
from cc_s4_mt5_shadow_cycle import inspect_shadow_cycle
from cc_s4_daily_ledger import DailyLedger
from cc_s4_demo_order_journal import DemoJournal
from cc_s4_schedule import ScheduleStore
from cc_s4_lot_draft import LotDraftStore
from test_s4_mt5_order_dryrun_wip import Demo
from test_s4_candidate_preparation import samples,NOW
WIB=timezone(timedelta(hours=7))

class Market(Demo):
    TIMEFRAME_H1=16385;TIMEFRAME_M5=5;TIMEFRAME_M1=1
    def __init__(self):
        super().__init__();self.tick.time=NOW
        h,m5,m1=samples('SELL');self.data={self.TIMEFRAME_H1:h,self.TIMEFRAME_M5:m5,self.TIMEFRAME_M1:m1}
    def copy_rates_from_pos(self,s,tf,anchor,count):return self.data[tf]

def setup(tmp):
    m=Market();d=datetime.fromtimestamp(NOW,WIB).date()
    schedule=ScheduleStore(str(tmp/'schedule.json'))
    data={'news':{'start':str(d-timedelta(days=1)),'end':str(d+timedelta(days=2)),'events':[]},
          'weekend':[{'symbol':'XAUUSD','always_open':True,'close_day':0,'close_time':'00:00','open_day':0,'open_time':'00:00'}]}
    schedule.save(data,0,True)
    lot=LotDraftStore(tmp/'lot.json');lot.save_one('XAUUSD','0.01',0)
    ledger=DailyLedger.bootstrap_new(tmp/'daily.sqlite');journal=DemoJournal.bootstrap_new(tmp/'journal.sqlite','Demo','123',8455001)
    args={'now':NOW,'pairs':[{'canonical':'XAUUSD','symbol':'XAUUSD','enabled':True,'currencies':['USD'],'cost_estimate':'0.07'}],
          'schedule_snapshot':schedule.snapshot(),'lot_snapshot':lot.snapshot(),'ledger':ledger,'journal':journal}
    return m,args

def test_integrated_cycle_reads_signals_risk_schedule_and_mt5_ordercheck_without_sending(tmp_path):
    m,a=setup(tmp_path);out=inspect_shadow_cycle(m,**a)
    assert out['error'] is None and len(out['candidates'])==1
    assert out['candidates'][0]['signal']=='SELL' and out['candidates'][0]['tp'] is None
    assert m.requests and not out['order_sent'] and not out['entry_enabled'] and not out['allow_live']

def test_unconfirmed_news_and_missing_lot_block(tmp_path):
    m,a=setup(tmp_path);a['schedule_snapshot']['news_confirmed']=False
    o=inspect_shadow_cycle(m,**a);assert not o['candidates'] and not m.requests
    a['schedule_snapshot']['news_confirmed']=True;a['lot_snapshot']['lots']={}
    o=inspect_shadow_cycle(m,**a);assert o['blocked']['XAUUSD']=='LOT_DRAFT_BELUM_DIISI'

def test_existing_manual_position_blocks_same_symbol(tmp_path):
    m,a=setup(tmp_path);m.positions=[N(ticket=12,identifier=12,symbol='XAUUSD',magic=0)]
    o=inspect_shadow_cycle(m,**a);assert not o['candidates'] and not m.requests

def test_daily_limit_latch_blocks_even_if_equity_recovers(tmp_path):
    m,a=setup(tmp_path);inspect_shadow_cycle(m,**a)
    m.account.equity=232.78 # drop USD 45 = Rp810.000
    a['now']+=1;m.tick.time=a['now'];o=inspect_shadow_cycle(m,**a)
    assert o['error']=='DAILY_LOSS' and not o['candidates']
    m.account.equity=300;a['now']+=1;m.tick.time=a['now']
    assert inspect_shadow_cycle(m,**a)['error']=='DAILY_LOSS'

def test_unresolved_reservation_blocks_all_and_no_orders(tmp_path):
    m,a=setup(tmp_path);assert a['journal'].reserve('old','EURUSD',[])['ok']
    o=inspect_shadow_cycle(m,**a);assert o['error']=='ORDER_BELUM_TERREKONSILIASI' and not m.requests

def test_order_check_rejected_and_positions_unavailable_block(tmp_path):
    m,a=setup(tmp_path);m.order_check=lambda req:N(retcode=10030)
    o=inspect_shadow_cycle(m,**a);assert not o['candidates'] and o['blocked']['XAUUSD']=='ORDER_CHECK_DITOLAK'
    m.positions_get=lambda:None
    assert inspect_shadow_cycle(m,**a)['error']=='SNAPSHOT_DEMO_TIDAK_TERSEDIA'

def test_real_account_pair_mapping_and_stale_bars_fail_closed(tmp_path):
    m,a=setup(tmp_path);m.account.trade_mode=2
    assert inspect_shadow_cycle(m,**a)['error']=='SNAPSHOT_DEMO_TIDAK_TERSEDIA'
    m.account.trade_mode=0;a['pairs'].append(dict(a['pairs'][0]))
    assert inspect_shadow_cycle(m,**a)['error']=='PAIR_ATAU_MAPPING_INVALID'
    a['pairs'].pop();m.data[m.TIMEFRAME_M1]={k:v[:-1] for k,v in m.data[m.TIMEFRAME_M1].items()}
    o=inspect_shadow_cycle(m,**a);assert not o['candidates'] and not o['order_sent']


def test_rejected_order_check_does_not_take_earlier_candidate_slot(tmp_path):
    m,a=setup(tmp_path)
    # Two existing fake-owned S4 positions would consume slots; instead build
    # three candidates and reject the alphabetically first one at order_check.
    d=datetime.fromtimestamp(NOW,WIB).date()
    a['schedule_snapshot']['data']['weekend']=[{'symbol':x,'always_open':True,'close_day':0,'close_time':'00:00','open_day':0,'open_time':'00:00'} for x in ('AAA','BBB','CCC')]
    a['lot_snapshot']['lots']={'AAA':'0.01','BBB':'0.01','CCC':'0.01'}
    a['pairs']=[{'canonical':x,'symbol':x,'enabled':True,'currencies':['USD'],'cost_estimate':'0.07'} for x in ('AAA','BBB','CCC')]
    def check(req):m.requests.append(dict(req));return N(retcode=10030 if req['symbol']=='AAA' else 0)
    m.order_check=check
    r=inspect_shadow_cycle(m,**a)
    assert r['error'] is None and [x['symbol'] for x in r['candidates']]==['BBB','CCC']
    assert r['blocked']['AAA']=='ORDER_CHECK_DITOLAK' and not r['order_sent']
