"""Tests only synthetic MT5 history; reader never claims verified completeness."""
import copy,sys,time
from pathlib import Path
from types import SimpleNamespace as N
from decimal import Decimal
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from experimental.demo_order_journal import DemoJournal
from experimental.s4_broker_pnl_wip import inspect_s4_pnl

class FakeMT5:
    ACCOUNT_TRADE_MODE_DEMO=0
    DEAL_TYPE_BUY=0;DEAL_TYPE_SELL=1;POSITION_TYPE_BUY=0;POSITION_TYPE_SELL=1
    DEAL_ENTRY_IN=0;DEAL_ENTRY_OUT=1
    def __init__(self):
        self.acc=N(login=123,server='DEMO',currency='USD',trade_mode=0,margin_mode=2)
        self.pos=[];self.deals={};self.queries=[];self.sent=0
    def terminal_info(self):return N(connected=True)
    def account_info(self):return copy.copy(self.acc)
    def positions_get(self):return copy.deepcopy(self.pos)
    def history_deals_get(self,*,position):self.queries.append(position);return copy.deepcopy(self.deals.get(position))
    def order_send(self,*args,**kwargs):self.sent+=1;raise AssertionError('must not send')

def deal(ticket,pid,sym='EURUSD',magic=99,entry=0,type=0,volume='0.1',profit='0',commission='-1',swap='0',fee='-0.1',time_msc=1000):
    return N(ticket=ticket,position_id=pid,symbol=sym,magic=magic,entry=entry,type=type,volume=volume,profit=profit,commission=commission,swap=swap,fee=fee,time_msc=time_msc)

def position(pid=55,ticket=11,sym='EURUSD',magic=99,volume='0.1',type=0,profit='12',swap='-2'):
    return N(identifier=pid,ticket=ticket,symbol=sym,magic=magic,volume=volume,type=type,profit=profit,swap=swap)

def setup(tmp_path):
    j=DemoJournal.bootstrap_new(tmp_path/'journal.sqlite','DEMO','123',99)
    con=j._connect();con.execute("INSERT INTO intents(signal,symbol,state,ticket,position_id,open_volume) VALUES('s','EURUSD','OPEN',11,55,'0.1')");con.commit();con.close()
    b=FakeMT5();b.pos=[position(),position(pid=88,ticket=77,sym='XAUUSD',magic=0,profit='-9999')]
    b.deals[55]=[deal(1,55)]
    return j,b

def inspect(j,b):return inspect_s4_pnl(b,journal=j,currency='USD')

def test_read_s4_excludes_manual_and_includes_costs_but_not_verified(tmp_path):
    j,b=setup(tmp_path);out=inspect(j,b)
    assert out['ok'] and not out['complete'] and not out['order_allowed']
    assert out['realized']==Decimal('-1.1') and out['floating']==Decimal('10')
    assert b.queries==[55] and b.sent==0 and out['positions']==1

def test_partial_close_uses_realized_plus_remaining_floating_once(tmp_path):
    j,b=setup(tmp_path);b.pos[0].volume='0.06';b.pos[0].profit='4';b.pos[0].swap='-0.6'
    b.deals[55].append(deal(2,55,entry=1,type=1,volume='0.04',profit='3',commission='-0.2',swap='-0.4',fee='-0.02',time_msc=2000))
    out=inspect(j,b);assert out['ok'] and out['realized']==Decimal('1.28') and out['floating']==Decimal('3.4')
    assert not out['complete']

def test_closed_s4_profit_includes_exit_deal_commission_and_swap(tmp_path):
    j,b=setup(tmp_path);b.pos=b.pos[1:]
    b.deals[55].append(deal(2,55,magic=0,entry=1,type=1,profit='10',commission='-0.5',swap='-2',fee='-0.1',time_msc=2000))
    con=j._connect();con.execute("UPDATE intents SET state='CLOSED' WHERE signal='s'");con.commit();con.close()
    out=inspect(j,b);assert out['ok'] and out['realized']==Decimal('6.3') and out['floating']==0

@pytest.mark.parametrize('case',['history_missing','unknown_magic','missing_open','wrong_symbol','duplicate_deal','bad_volume','entry_wrong_magic','missing_fee','unsupported_entry','opposite_direction','account_live','account_changed','unresolved','pending_action','emergency'])
def test_unverified_or_inconsistent_data_fails_closed(tmp_path,case):
    j,b=setup(tmp_path)
    if case=='history_missing':b.deals.clear()
    if case=='unknown_magic':b.pos.append(position(pid=99,ticket=99))
    if case=='missing_open':b.pos=b.pos[1:]
    if case=='wrong_symbol':b.deals[55][0].symbol='USDJPY'
    if case=='duplicate_deal':b.deals[55].append(copy.copy(b.deals[55][0]))
    if case=='bad_volume':b.pos[0].volume='0.09'
    if case=='entry_wrong_magic':b.deals[55][0].magic=0
    if case=='missing_fee':del b.deals[55][0].fee
    if case=='unsupported_entry':b.deals[55][0].entry=2
    if case=='opposite_direction':b.deals[55].append(deal(2,55,entry=1,type=0,volume='0.01',time_msc=2000))
    if case=='account_live':b.acc.trade_mode=2
    if case=='account_changed':b.acc.login=999
    if case in ('unresolved','pending_action','emergency'):
        con=j._connect()
        if case=='unresolved':con.execute("INSERT INTO intents(signal,symbol,state) VALUES('x','GBPUSD','ATTEMPTED')")
        if case=='pending_action':con.execute("INSERT INTO actions(signal,ticket,kind,state) VALUES('s',11,'CLOSE','PENDING')")
        if case=='emergency':con.execute("UPDATE intents SET needs_emergency=1 WHERE signal='s'")
        con.commit();con.close()
    out=inspect(j,b);assert not out['ok'] and not out['complete'] and not out['order_allowed'] and b.sent==0,(case,out)

def test_position_or_account_race_blocked(tmp_path):
    j,b=setup(tmp_path);original=b.positions_get;calls=[0]
    def changed():
        calls[0]+=1;v=original()
        if calls[0]==2:v[0].volume='0.05'
        return v
    b.positions_get=changed
    assert not inspect(j,b)['ok'] and b.sent==0

def test_no_s4_positions_is_not_proof_of_complete_history(tmp_path):
    j=DemoJournal.bootstrap_new(tmp_path/'j.sqlite','DEMO','123',99);b=FakeMT5()
    r=inspect(j,b);assert r['ok'] and r['realized']==r['floating']==0 and not r['complete'] and not r['order_allowed']
